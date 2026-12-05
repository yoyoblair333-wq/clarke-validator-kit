"""Score both arms from the saved receipts: data/results.csv, data/seats.csv, data/summary.json, data/claims.csv,
and the evidence archive evidence/sha256/<sha256>.txt (+ .json manifest). python -m gms.analysis

Committed = transaction ACCEPTED or FINALIZED with MAJORITY_AGREE and a returned outcome of YES or NO.
Per-seat evidence failure (E4), as pre-registered = an executed seat with no model call (no `llm` entry in its
execution_stats) (`E4_literal`, the registered verdict). Validators never walk when the leader's record is rejected
(NO_EVIDENCE or inconsistent), so the registered count includes seats that never fetched; the corrected metric
(`E4_walked`, decided after seeing the data) keeps only seats that walked. Both are reported.
"""
import csv
import hashlib
import json
import math
import os
import random

from . import DATA, ROOT
from .chain import decode_result, plain
from .lib import gms

TX = os.path.join(DATA, "tx")
ARCH = os.path.join(ROOT, "evidence", "sha256")
OK_STATUS = ("ACCEPTED", "FINALIZED")


def wilson(k, n, z=1.959964):
    if n == 0:
        return [None, None]
    p = k / n
    d = 1 + z * z / n
    c = (p + z * z / (2 * n)) / d
    h = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / d
    return [round(c - h, 4), round(c + h, 4)]


def load():
    run = json.load(open(os.path.join(DATA, "run_log.json")))
    src = json.load(open(os.path.join(DATA, "sources.json")))["markets"]
    return run, src


def rounds_of(tx):
    """[(round index, leader dict, [validator dicts])] from consensus_history."""
    out = []
    for i, cr in enumerate((tx.get("consensus_history") or {}).get("consensus_results") or []):
        lr = cr.get("leader_result")
        lr = [x for x in (lr if isinstance(lr, list) else [lr]) if isinstance(x, dict)]
        out.append((i, lr[0] if lr else None, [v for v in cr.get("validator_results") or [] if isinstance(v, dict)]))
    return out


def model_of(side):
    nc = side.get("node_config") or {}
    toks = ((side.get("execution_stats") or {}).get("llm") or {}).get("tokens") or {}
    if toks:
        return sorted(toks)[0].split("/", 1)[-1]
    return str((nc.get("primary_model") or nc).get("model") or "")


def has_llm(side):
    return bool(((side.get("execution_stats") or {}).get("llm") or {}).get("tokens"))


def final_value(tx):
    lead = (tx.get("consensus_data") or {}).get("leader_receipt") or []
    lead = lead if isinstance(lead, list) else [lead]
    for l in lead:
        if isinstance(l, dict):
            v = decode_result(l.get("result"))
            if v is not None:
                return plain(v)
    return None


def seats_of(tx, arm, qid, src):
    """One row per executed seat per round."""
    rows = []
    m = src[qid]
    for i, lead, vals in rounds_of(tx):
        lv = plain(decode_result(lead.get("result"))) if lead else None
        leader_ok = isinstance(lv, dict) and gms.gms_leader_ok(lv, qid, arm, m["sources"], m["cutoff"])
        if lead and lead.get("execution_result"):
            rows.append({"arm": arm, "qid": qid, "tx": tx["hash"], "round": i, "role": "leader",
                         "vote": "", "walked": True, "llm": has_llm(lead), "model": model_of(lead),
                         "leader_status": (lv or {}).get("status", "") if isinstance(lv, dict) else ""})
        for v in vals:
            if v.get("vote") not in ("agree", "disagree"):
                continue
            rows.append({"arm": arm, "qid": qid, "tx": tx["hash"], "round": i, "role": "validator",
                         "vote": v.get("vote"), "walked": bool(leader_ok), "llm": has_llm(v), "model": model_of(v),
                         "leader_status": (lv or {}).get("status", "") if isinstance(lv, dict) else ""})
    return rows


def co_failure(seat_rows, key="walked", txs=None):
    """(covariance, phi, p, pairs) for within-round seat pairs; seats filtered by `key` (None = all executed)."""
    by = {}
    for r in seat_rows:
        if key and not r[key]:
            continue
        if txs is not None and r["tx"] not in txs:
            continue
        by.setdefault((r["tx"], r["round"]), []).append(0 if r["llm"] else 1)
    allf = [f for fs in by.values() for f in fs]
    if not allf:
        return None
    p = sum(allf) / len(allf)
    per_round, npairs = [], 0
    for fs in by.values():
        n = len(fs)
        if n < 2:
            continue
        k = sum(fs)
        pairs = n * (n - 1) / 2
        per_round.append((k * (k - 1) / 2) / pairs)
        npairs += pairs
    if not per_round:
        return None
    both = sum(per_round) / len(per_round)
    cov = both - p * p
    phi = cov / (p * (1 - p)) if 0 < p < 1 else None
    return {"cov": cov, "phi": phi, "p_fail": p, "p_both": both, "seats": len(allf), "rounds": len(per_round),
            "pairs": int(npairs)}


def bootstrap_diff(seat_rows, key, n=2000, seed=7):
    ms = sorted({r["qid"] for r in seat_rows})
    tx_of = {(r["arm"], r["qid"]): r["tx"] for r in seat_rows}
    rng = random.Random(seed)
    diffs = []
    for _ in range(n):
        pick = [rng.choice(ms) for _ in ms]
        out = {}
        for arm in ("multi", "single"):
            rows = []
            for j, q in enumerate(pick):
                t = tx_of.get((arm, q))
                rows += [dict(r, tx=f"{t}#{j}") for r in seat_rows if r["arm"] == arm and r["tx"] == t]
            c = co_failure(rows, key)
            out[arm] = c["cov"] if c else 0.0
        diffs.append(out["single"] - out["multi"])
    diffs.sort()
    return [round(diffs[int(0.025 * n)], 5), round(diffs[int(0.975 * n) - 1], 5)]


def archive(v, tx_hash, arm, qid):
    ev = v.get("evidence") if isinstance(v, dict) else None
    if not ev:
        return ""
    b = ev.encode("utf-8")
    sha = hashlib.sha256(b).hexdigest()
    assert sha == v.get("evidence_sha256"), "returned evidence does not hash to its recorded sha256"
    os.makedirs(ARCH, exist_ok=True)
    with open(os.path.join(ARCH, sha + ".txt"), "wb") as f:
        f.write(b)
    meta = {"sha256": sha, "cid": v.get("evidence_cid"), "size": len(b), "arm": arm, "qid": qid, "tx": tx_hash,
            "source": v.get("source"), "ts": v.get("ts"), "cutoff": v.get("cutoff"), "trail": v.get("trail"),
            "outcome": v.get("outcome")}
    with open(os.path.join(ARCH, sha + ".json"), "w") as f:
        json.dump(meta, f, indent=1, sort_keys=True, ensure_ascii=False)
    return sha


def run():
    run_log, src = load()
    steps = {s["name"]: s for s in run_log["steps"]}
    rows, seat_rows = [], []
    audit = {"leader_records": 0, "timestamps_checked": 0, "after_cutoff": 0, "trail_after_cutoff_rejections": 0}
    for arm in ("multi", "single"):
        for qid in sorted(src):
            s = steps.get(f"resolve_{arm}_{qid}")
            if not s or not s.get("tx") or not os.path.exists(os.path.join(TX, s["tx"] + ".json")):
                continue
            tx = json.load(open(os.path.join(TX, s["tx"] + ".json")))
            v = final_value(tx) or {}
            status = tx.get("status")
            committed = (status in OK_STATUS and tx.get("result_name") == "MAJORITY_AGREE"
                         and v.get("status") == "OK" and v.get("outcome") in ("YES", "NO"))
            out = v.get("outcome") if committed else "ABSTAIN"
            rs = rounds_of(tx)
            votes = [x.get("vote") for _, _, vs in rs for x in vs]
            for _, lead, _ in rs:
                lv = plain(decode_result(lead.get("result"))) if lead else None
                if isinstance(lv, dict):
                    audit["leader_records"] += 1
                    for t in lv.get("ts") or []:
                        audit["timestamps_checked"] += 1
                        audit["after_cutoff"] += int(t > src[qid]["cutoff"])
                    audit["trail_after_cutoff_rejections"] += sum(
                        1 for a in lv.get("trail") or [] if a.get("fail") == "AFTER_CUTOFF")
                    if lv.get("evidence"):
                        archive(lv, tx["hash"], arm, qid)
            sha = archive(v, tx["hash"], arm, qid) if committed else ""
            rows.append({
                "arm": arm, "qid": qid, "cls": src[qid]["cls"], "contested": src[qid]["cls"] != "clean",
                "official": src[qid]["official"], "status": status, "result_name": tx.get("result_name"),
                "leader_status": v.get("status", ""), "leader_outcome": v.get("outcome", ""), "final": out,
                "committed": committed, "correct": committed and out == src[qid]["official"],
                "wrong": committed and out != src[qid]["official"], "source": v.get("source", "") if committed else "",
                "rounds": len(rs), "agree": votes.count("agree"), "disagree": votes.count("disagree"),
                "timeout": votes.count("timeout"), "first_choice": (v.get("order") or [""])[0],
                "trail": "|".join("%s:%s" % (a.get("ch"), a.get("fail", "OK")) for a in v.get("trail") or []),
                "evidence_sha256": sha, "tx": tx["hash"]})
            seat_rows += seats_of(tx, arm, qid, src)
    with open(os.path.join(DATA, "results.csv"), "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)
    with open(os.path.join(DATA, "seats.csv"), "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(seat_rows[0]))
        w.writeheader()
        w.writerows(seat_rows)

    fetch = {}
    for arm in ("multi", "single"):
        for qid in sorted(src):
            st = steps.get(f"resolve_{arm}_{qid}")
            tx = json.load(open(os.path.join(TX, st["tx"] + ".json")))
            for _, lead, _ in rounds_of(tx):
                lv = plain(decode_result(lead.get("result"))) if lead else None
                for a in (lv or {}).get("trail") or [] if isinstance(lv, dict) else []:
                    for f in a.get("fetches") or []:
                        k = "%s/%s/%s" % (arm, a["ch"], f["code"])
                        fetch[k] = fetch.get(k, 0) + 1
    summ = {"leader_fetch_codes": dict(sorted(fetch.items())), "n_markets": len(src), "transactions": sum(1 for s in run_log["steps"] if s.get("tx")),
            "date_filter_audit": audit, "arms": {}}
    for arm in ("multi", "single"):
        a = [r for r in rows if r["arm"] == arm]
        c = [r for r in a if r["committed"]]
        k_ok = sum(r["correct"] for r in c)
        con = [r for r in a if r["contested"]]
        summ["arms"][arm] = {
            "n": len(a), "committed": len(c), "coverage": round(len(c) / len(a), 4) if a else None,
            "coverage_ci95": wilson(len(c), len(a)), "correct": k_ok, "wrong": len(c) - k_ok,
            "precision": round(k_ok / len(c), 4) if c else None, "precision_ci95": wilson(k_ok, len(c)),
            "contested_n": len(con), "contested_committed": sum(r["committed"] for r in con),
            "contested_wrong": sum(r["wrong"] for r in con),
            "clean_committed": sum(r["committed"] for r in a if not r["contested"]),
            "outcomes": {k: sum(1 for r in a if r["final"] == k) for k in ("YES", "NO", "ABSTAIN")},
            "end_states": {k: sum(1 for r in a if f"{r['status']}/{r['result_name']}/{r['leader_status']}" == k)
                           for k in sorted({f"{r['status']}/{r['result_name']}/{r['leader_status']}" for r in a})},
            "decisive_source": {k: sum(1 for r in c if r["source"] == k) for k in gms.GMS_CHANNELS},
            "rounds_mean": round(sum(r["rounds"] for r in a) / len(a), 3) if a else None,
            "votes": {k: sum(r[k] for r in a) for k in ("agree", "disagree", "timeout")},
            "E4_walked": co_failure([r for r in seat_rows if r["arm"] == arm], "walked"),
            "E4_literal": co_failure([r for r in seat_rows if r["arm"] == arm], None),
        }
    m, s = summ["arms"]["multi"], summ["arms"]["single"]
    ci = bootstrap_diff(seat_rows, "walked")
    ci_lit = bootstrap_diff(seat_rows, None)
    summ["E4_diff_single_minus_multi"] = {
        "walked": {"diff": round(s["E4_walked"]["cov"] - m["E4_walked"]["cov"], 5), "ci95": ci},
        "literal": {"diff": round(s["E4_literal"]["cov"] - m["E4_literal"]["cov"], 5), "ci95": ci_lit}}
    single_fail = s["E4_literal"]["p_fail"] > 0
    summ["hypotheses"] = {
        "E1": {"observed": m["coverage"], "rule": ">= 0.70", "met": m["coverage"] >= 0.70},
        "E2": {"observed": [m["precision"], m["precision_ci95"][0]], "rule": "precision >= 0.90 and Wilson low >= 0.75",
               "met": bool(m["precision"] is not None and m["precision"] >= 0.90 and m["precision_ci95"][0] >= 0.75)},
        "E3": {"observed": m["contested_wrong"], "rule": "<= 1", "met": m["contested_wrong"] <= 1},
        "E4": {"observed": summ["E4_diff_single_minus_multi"]["literal"],
               "rule": "cov_multi < cov_single and bootstrap CI of (single - multi) excludes 0",
               "testable": single_fail,
               "met": bool(single_fail and m["E4_literal"]["cov"] < s["E4_literal"]["cov"] and ci_lit[0] > 0),
               "corrected_walked_only": dict(summ["E4_diff_single_minus_multi"]["walked"],
                                             met=bool(m["E4_walked"]["cov"] < s["E4_walked"]["cov"] and ci[0] > 0))},
    }
    with open(os.path.join(DATA, "summary.json"), "w") as f:
        json.dump(summ, f, indent=1, sort_keys=True)
    with open(os.path.join(DATA, "claims.csv"), "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["id", "claim", "rule", "observed", "n", "verdict"])
        h = summ["hypotheses"]
        w.writerow(["E1", "multi-arm committed coverage", ">= 70%", m["coverage"], m["n"], "met" if h["E1"]["met"] else "not met"])
        w.writerow(["E2", "multi-arm precision", ">= 90%, Wilson low >= 75%", "%s (low %s)" % tuple(h["E2"]["observed"]),
                    m["committed"], "met" if h["E2"]["met"] else "not met"])
        w.writerow(["E3", "wrong committed answers, 13 contested", "<= 1", m["contested_wrong"], m["contested_n"],
                    "met" if h["E3"]["met"] else "not met"])
        w.writerow(["E4", "seat evidence-failure covariance, single - multi (as registered)", "> 0, CI excludes 0",
                    "%s CI %s" % (h["E4"]["observed"]["diff"], h["E4"]["observed"]["ci95"]),
                    "%d/%d seats" % (m["E4_literal"]["seats"], s["E4_literal"]["seats"]),
                    "met" if h["E4"]["met"] else ("not testable" if not h["E4"]["testable"] else "not met")])
        c = h["E4"]["corrected_walked_only"]
        w.writerow(["E4c", "same, only seats that actually fetched (post hoc correction)", "> 0, CI excludes 0",
                    "%s CI %s" % (c["diff"], c["ci95"]), "%d/%d seats" % (m["E4_walked"]["seats"], s["E4_walked"]["seats"]),
                    "met" if c["met"] else "not met"])
    return summ


if __name__ == "__main__":
    print(json.dumps(run()["hypotheses"], indent=1))
