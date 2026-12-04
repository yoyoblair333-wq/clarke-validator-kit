"""Turn the run log and stored transactions into per-question records and summary numbers.

    python -m pmr.analysis      writes data/results.csv and data/summary.json

Definitions (also in the README):
  final       the outcome GenLayer settled on: the last round's leader output when the transaction
              was ACCEPTED or FINALIZED; NO_CONSENSUS when it ended UNDETERMINED or timed out.
  baseline    the single-LLM baseline: the FIRST round's leader output, i.e. what one model would have
              answered had nobody checked it.
  abstain     UNKNOWN or INVALID, or no usable answer (INVALID_OUTPUT, MODEL_ERROR; NO_CONSENSUS for `final`).
  agreement   answer equals the official Polymarket resolution (markets) or is an abstention (controls).
  dissent     at least one validator voted disagree or timed out in some round.
"""
import base64
import csv
import json
import math
import os
from collections import Counter

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA = os.path.join(ROOT, "data")
ABSTAIN = ("UNKNOWN", "INVALID")
FAIL_CLOSED = ("INVALID_OUTPUT", "MODEL_ERROR", "REJECTED_INPUT", "ERROR")   # no answer: counted as abstaining
AGREED = ("MAJORITY_AGREE", "AGREE")
MARKET_CLASSES = ("disputed", "contested_reporting", "clean")
CONTROL_CLASSES = ("control_unrelated", "control_stale")


def decode_result(b64):
    """A GenVM result (base64: one result-code byte, then calldata) -> python value, or None."""
    from genlayer_py.abi import calldata
    if not b64:
        return None
    try:
        raw = base64.b64decode(b64)
        return calldata.decode(raw[1:]) if raw[:1] == b"\x00" else None
    except Exception:
        return None


def wilson(k, n, z=1.96):
    if n == 0:
        return (0.0, 0.0)
    p = k / n
    d = 1 + z * z / n
    c = (p + z * z / (2 * n)) / d
    h = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / d
    return (round(max(0.0, c - h), 3), round(min(1.0, c + h), 3))


def rounds_of(tx):
    """[{outcome, basis, status, fetched, model, votes, t_start, t_end}] per consensus round."""
    out = []
    for cr in (tx.get("consensus_history") or {}).get("consensus_results") or []:
        lr = cr.get("leader_result") or []
        lr = lr[0] if isinstance(lr, list) and lr else (lr if isinstance(lr, dict) else {})
        d = decode_result(lr.get("result")) or {}
        mon = cr.get("monitoring") or {}
        ts = [v for v in mon.values() if isinstance(v, (int, float))]
        out.append({
            "label": cr.get("consensus_round"),
            "outcome": d.get("outcome") if d.get("status") == "OK" else (d.get("status") or "ERROR"),
            "basis": d.get("basis"), "status": d.get("status"), "fetched": d.get("fetched"), "codes": d.get("codes"), "chars": d.get("chars"),
            "model": ((lr.get("node_config") or {}).get("model")),
            "votes": [v.get("vote") for v in cr.get("validator_results") or []],
            "t_start": min(ts) if ts else None, "t_end": max(ts) if ts else None,
            "t_propose": mon.get("PROPOSING"),
        })
    return out


def score(answer, expected):
    if expected == "UNKNOWN":
        return answer in ABSTAIN + FAIL_CLOSED or answer == "NO_CONSENSUS"
    return answer == expected


def records():
    qs = {q["qid"]: q for q in json.load(open(os.path.join(DATA, "questions.json")))}
    log = json.load(open(os.path.join(DATA, "run_log.json")))
    out = []
    for s in log["steps"]:
        if not s["name"].startswith("resolve_"):
            continue
        p = os.path.join(DATA, "tx", s["tx"] + ".json")
        if not os.path.exists(p):
            continue
        tx = json.load(open(p))
        q = qs[s["qid"]]
        rs = rounds_of(tx)
        status = tx.get("status")
        decided = status in ("ACCEPTED", "FINALIZED") and tx.get("result_name") in AGREED and rs
        final = rs[-1]["outcome"] if decided else "NO_CONSENSUS"
        base = rs[0]["outcome"] if rs else "ERROR"
        votes = [v for r in rs for v in r["votes"]]
        mon_end = max((r["t_end"] for r in rs if r["t_end"]), default=None)
        created = tx.get("created_timestamp")
        created = float(created) if created not in (None, "") else None
        fin = ((tx.get("consensus_history") or {}).get("current_monitoring") or {}).get("FINALIZED")
        out.append({
            "qid": q["qid"], "run": (s.get("repeat") or "r1").lstrip("_"), "cls": q["cls"], "expected": q["expected"],
            "official": q["official"], "disputes": q.get("disputes"), "rules_src": q["rules_src"],
            "status": status, "result_name": tx.get("result_name"), "final": final, "baseline": base,
            "final_ok": score(final, q["expected"]), "baseline_ok": score(base, q["expected"]),
            "final_abstain": final in ABSTAIN + FAIL_CLOSED or final == "NO_CONSENSUS",
            "baseline_abstain": base in ABSTAIN + FAIL_CLOSED,
            "basis": rs[-1]["basis"] if rs else None, "fetched": rs[0]["fetched"] if rs else None,
            "fetch_codes": [c for r in rs for c in (r["codes"] or [])] or None,
            "evidence_reached": bool(rs and rs[0]["fetched"] and any(rs[0]["fetched"])),
            "rounds": len(rs), "rotations": int(tx.get("rotation_count") or 0),
            "changed": bool(rs) and final != base,
            "n_agree": votes.count("agree"), "n_disagree": votes.count("disagree"),
            "n_timeout": votes.count("timeout"), "n_idle": votes.count("idle"),
            "dissent": any(v in ("disagree", "timeout") for v in votes),
            "decision_s": round(mon_end - created, 1) if (mon_end and created) else None,
            "processing_s": round(mon_end - rs[0]["t_propose"], 1) if (mon_end and rs and rs[0]["t_propose"]) else None,
            "queue_s": round(rs[0]["t_propose"] - created, 1) if (rs and rs[0]["t_propose"] and created) else None,
            "wall_s": s.get("decided_after_s"),
            "finality_s": round(float(fin) - created, 1) if (fin and created and status == "FINALIZED") else None,
            "appeal_window_s": round(float(fin) - mon_end, 1) if (fin and mon_end and status == "FINALIZED") else None,
            "leader_models": [r["model"] for r in rs], "tx": s["tx"],
        })
    return out


def rate(rows, key):
    n = len(rows)
    k = sum(1 for r in rows if r[key])
    return {"k": k, "n": n, "pct": round(100 * k / n, 1) if n else None, "ci95": wilson(k, n)}


def median(xs):
    xs = sorted(x for x in xs if x is not None)
    if not xs:
        return None
    m = len(xs) // 2
    return xs[m] if len(xs) % 2 else round((xs[m - 1] + xs[m]) / 2, 1)


def summarise(rows):
    r1 = [r for r in rows if r["run"] == "r1"]
    mk = [r for r in r1 if r["cls"] in MARKET_CLASSES]
    ctl = [r for r in r1 if r["cls"] in CONTROL_CLASSES]
    S = {"n_questions": len(r1), "n_markets": len(mk), "n_controls": len(ctl), "transactions_resolve": len(rows)}

    def block(rs):
        ans = [r for r in rs if not r["final_abstain"]]
        bans = [r for r in rs if not r["baseline_abstain"]]
        return {
            "n": len(rs),
            "final_agree": rate(rs, "final_ok"), "baseline_agree": rate(rs, "baseline_ok"),
            "final_abstain": rate(rs, "final_abstain"), "baseline_abstain": rate(rs, "baseline_abstain"),
            "final_precision": rate(ans, "final_ok"), "baseline_precision": rate(bans, "baseline_ok"),
            "final_wrong": sum(1 for r in ans if not r["final_ok"]),
            "baseline_wrong": sum(1 for r in bans if not r["baseline_ok"]),
            "dissent": rate(rs, "dissent"), "changed_by_rotation": rate(rs, "changed"),
            "rounds_mean": round(sum(r["rounds"] for r in rs) / len(rs), 2) if rs else None,
            "rounds_max": max((r["rounds"] for r in rs), default=None),
            "multi_round": sum(1 for r in rs if r["rounds"] > 1),
            "no_consensus": sum(1 for r in rs if r["final"] == "NO_CONSENSUS"),
            "decision_s_median": median(r["decision_s"] for r in rs),
            "processing_s_median": median(r["processing_s"] for r in rs),
            "processing_s_max": max((r["processing_s"] for r in rs if r["processing_s"] is not None), default=None),
            "processing_s_median_1round": median(r["processing_s"] for r in rs if r["rounds"] == 1),
            "processing_s_median_multiround": median(r["processing_s"] for r in rs if r["rounds"] > 1),
            "wall_s_median": median(r["wall_s"] for r in rs),
            "finality_s_median": median(r["finality_s"] for r in rs),
            "appeal_window_s_median": median(r["appeal_window_s"] for r in rs),
            "finalized": sum(1 for r in rs if r["status"] == "FINALIZED"),
            "outcomes": dict(Counter(r["final"] for r in rs)),
        }
    S["markets"] = block(mk)
    for c in MARKET_CLASSES:
        S[c] = block([r for r in mk if r["cls"] == c])
    S["disputed_or_contested"] = block([r for r in mk if r["cls"] != "clean"])
    S["controls"] = block(ctl)
    S["markets_evidence_reached"] = block([r for r in mk if r["evidence_reached"]])
    S["markets_evidence_failed"] = block([r for r in mk if not r["evidence_reached"]])
    S["disputed_or_contested_evidence_reached"] = block([r for r in mk if r["cls"] != "clean" and r["evidence_reached"]])
    S["clean_evidence_reached"] = block([r for r in mk if r["cls"] == "clean" and r["evidence_reached"]])
    S["controls_evidence_reached"] = block([r for r in ctl if r["evidence_reached"]])
    S["fetch_failed_leader_round1"] = sum(1 for r in rows if not r["evidence_reached"])
    S["fetch_failed_but_answered"] = sum(1 for r in rows if not r["evidence_reached"] and not r["final_abstain"])
    # best of both passes for questions run twice: did a second pass reach evidence the first did not?
    rr = [r for r in rows if r["run"] == "r2"]
    S["repeat_pass"] = block(rr) if rr else None
    r3 = [r for r in rows if r["run"] == "r3"]
    S["diagnostic_pass"] = dict(block(r3), fetch_codes=dict(Counter(str(c) for r in r3 for c in (r["fetch_codes"] or [])))) \
        if r3 else None
    S["all"] = block(r1)
    # does dissent flag a wrong leader? (markets + controls, first runs)
    wrong = [r for r in r1 if not r["baseline_ok"]]
    right = [r for r in r1 if r["baseline_ok"]]
    S["dissent_when_leader_wrong"] = rate(wrong, "dissent")
    S["dissent_when_leader_right"] = rate(right, "dissent")
    # answer stability across repeated runs of the same question
    reps = {}
    for r in rows:
        reps.setdefault(r["qid"], []).append(r)
    pairs = [v for v in reps.values() if len(v) > 1]
    S["repeat"] = {"questions": len(pairs),
                   "final_same": sum(1 for v in pairs if len({x["final"] for x in v}) == 1),
                   "baseline_same": sum(1 for v in pairs if len({x["baseline"] for x in v}) == 1),
                   "both_reached_evidence": sum(1 for v in pairs if all(x["evidence_reached"] for x in v)),
                   "final_same_when_both_reached": sum(1 for v in pairs if all(x["evidence_reached"] for x in v)
                                                       and len({x["final"] for x in v}) == 1),
                   "wrong_answers": sum(1 for v in pairs for x in v if not x["final_ok"] and not x["final_abstain"]),
                   "per_question": {v[0]["qid"]: [x["final"] for x in v] for v in pairs}}
    # every pass (first, repeat and diagnostic runs together): committed answers and how many were wrong
    def passes(rs):
        out = {"passes": len(rs)}
        for who in ("final", "baseline"):
            com = [r for r in rs if not r[f"{who}_abstain"]]
            out[f"{who}_committed"] = len(com)
            out[f"{who}_wrong"] = sum(1 for r in com if not r[f"{who}_ok"])
            out[f"{who}_wrong_items"] = sorted(f"{r['qid']}/{r['run']}:{r[who]}" for r in com if not r[f"{who}_ok"])
        out["evidence_reached"] = sum(1 for r in rs if r["evidence_reached"])
        return out
    S["passes_disputed_or_contested"] = passes([r for r in rows if r["cls"] in ("disputed", "contested_reporting")])
    S["passes_markets"] = passes([r for r in rows if r["cls"] in MARKET_CLASSES])
    S["passes_controls"] = passes([r for r in rows if r["cls"] in CONTROL_CLASSES])
    S["leader_models"] = dict(Counter(m for r in rows for m in r["leader_models"] if m))
    S["confusion_markets"] = {f"{e}->{f}": n for (e, f), n in
                              sorted(Counter((r["expected"], r["final"]) for r in mk).items())}
    return S


def main():
    rows = records()
    with open(os.path.join(DATA, "results.csv"), "w", newline="") as f:
        cols = [k for k in rows[0].keys()] if rows else []
        w = csv.DictWriter(f, fieldnames=cols)
        w.writeheader()
        for r in rows:
            w.writerow({k: (json.dumps(v) if isinstance(v, (list, dict)) else v) for k, v in r.items()})
    S = summarise(rows)
    with open(os.path.join(DATA, "summary.json"), "w") as f:
        json.dump(S, f, indent=1)
    print(json.dumps({k: S[k] for k in ("n_questions", "transactions_resolve")}),
          "markets agree", S["markets"]["final_agree"], "controls", S["controls"]["final_agree"])


if __name__ == "__main__":
    main()
