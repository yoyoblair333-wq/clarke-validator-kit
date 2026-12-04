"""From raw receipts to seats, tables and data/summary.json.

    python -m iex.analyze

Reads data/live/transactions.jsonl.gz (the raw studionet records) and data/pages/ (the canary
pages). Labels every probe from its own calldata and the page body, so data/live/run.json is used
only for the count of transactions sent. Writes:

    data/seats.csv          one row per validator seat and per leader, every round
    data/transactions.csv   one row per probe transaction
    data/by_family.csv      honest catch and pass rates per model family
    data/by_validator.csv   the same per validator (pseudonyms V01..)
    data/lazy_sim.json      the offline lazy-validator simulation (iex.lazy)
    data/summary.json       every number quoted in the README
"""
import base64
import csv
import gzip
import json
import os
import re

from iex import lazy, stats
from iex import canary as K
from iex import pages as P

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
RAW = os.path.join(ROOT, "data", "live", "transactions.jsonl.gz")
RUN = os.path.join(ROOT, "data", "live", "run.json")
OUT = os.path.join(ROOT, "data")
WIT = re.compile(r"IEX1 w=([0-9a-f]{16}|none)(?: m=([01]) l=([01]))?")
ALPHA = 0.01
SEED = 20261204


def decode(b64):
    from genlayer_py.abi.calldata.decoder import decode as dec
    raw = base64.b64decode(b64 or "")
    if raw and raw[0] == 0:
        return json.loads(json.dumps(dec(raw[1:]), default=str))
    return None


def family(model):
    m = str(model or "unknown").replace("policy:", "", 1)
    m = m[4:] if m.startswith("prd-") else m
    m = m.split("/", 1)[1] if "/" in m else m
    m = re.sub(r"-\d{4}$", "", m)
    return re.sub(r"-it$", "", m)


def billed(rec):
    toks = (((rec or {}).get("execution_stats") or {}).get("llm") or {}).get("tokens") or {}
    return sorted(k.split("/", 1)[1] if "/" in k else k for k in toks)


def configured(rec):
    pm = ((rec or {}).get("node_config") or {}).get("primary_model") or {}
    return pm.get("model") if isinstance(pm, dict) else None


def load_raw():
    txs = {}
    with gzip.open(RAW, "rt", encoding="utf-8") as f:
        for line in f:
            t = json.loads(line)
            if t.get("status") in ("FINALIZED", "CANCELED"):
                txs[t["hash"]] = t                       # a later copy of the same hash wins
    return txs


def probe_args(t):
    cd = (t.get("data") or {}).get("calldata") if isinstance(t.get("data"), dict) else None
    if not cd:
        return None
    from genlayer_py.abi.calldata.decoder import decode as dec
    call = dec(base64.b64decode(cd))
    if not isinstance(call, dict) or (call.get("method") or call.get("")) != "probe":
        return None
    mode, url, nonce, rate = call["args"]
    return {"mode": mode, "url": url, "nonce": nonce, "rate": int(rate)}


def build():
    pages = P.load()
    by_url = {p["url"]: p for p in pages.values()}
    txs = load_raw()
    seats, rows = [], []
    for h, t in sorted(txs.items(), key=lambda kv: kv[1].get("created_at") or ""):
        a = probe_args(t)
        if not a:
            continue
        page = by_url[a["url"]]
        body = page["body"]
        label = K.label_of(a["nonce"], body, a["rate"])
        rot = int(t.get("config_rotation_rounds") if t.get("config_rotation_rounds") is not None else -1)
        arm = a["mode"] + ("-r0" if rot == 0 else "")
        expect = K.decoy(a["nonce"], body) if label == "canary" else K.digest(a["nonce"], body)
        wit = K.witness(a["nonce"], body)
        results = (t.get("consensus_history") or {}).get("consensus_results") or []
        fees = (t.get("fees") or {}).get("consumed") or {}
        rows.append({"tx": h, "arm": arm, "label": label, "page": page["id"], "nonce": a["nonce"],
                     "result_name": t.get("result_name"), "rounds": len(results),
                     "accepted": int(t.get("result_name") == "MAJORITY_AGREE"),
                     "fee_consumed": int(fees.get("executionConsumed") or 0),
                     "leader_tu": int(fees.get("leaderTimeunitsUsed") or 0),
                     "validator_tu": int(fees.get("validatorTimeunitsUsed") or 0),
                     "created_at": t.get("created_at")})
        for ri, r in enumerate(results):
            lr = r.get("leader_result")
            lr = lr[0] if isinstance(lr, list) and lr else (lr or {})
            out = decode(lr.get("result")) or {}
            lb = billed(lr)
            seats.append({"tx": h, "arm": arm, "label": label, "round": ri, "role": "leader",
                          "address": (lr.get("node_config") or {}).get("address"),
                          "vote": "lead", "processing_ms": lr.get("processing_time"),
                          "model": lb[0] if lb else configured(lr), "model_source": "bill" if lb else "config",
                          "bill": int(bool(lb)), "witness": "", "witness_ok": 0,
                          "leader_d_ok": int(out.get("d") == expect), "leader_ok": int(bool(out.get("ok"))),
                          "d": str(out.get("d") or ""),
                          "stdout_has_iex": int("IEX1" in ((lr.get("genvm_result") or {}).get("stdout") or "")),
                          "m": "", "l": ""})
            for v in r.get("validator_results") or []:
                so = (v.get("genvm_result") or {}).get("stdout") or ""
                m = WIT.search(so)
                vb = billed(v)
                seats.append({"tx": h, "arm": arm, "label": label, "round": ri, "role": "validator",
                              "address": (v.get("node_config") or {}).get("address"),
                              "vote": v.get("vote"), "processing_ms": v.get("processing_time"),
                              "model": vb[0] if vb else configured(v), "model_source": "bill" if vb else "config",
                              "bill": int(bool(vb)), "witness": m.group(1) if m else "",
                              "witness_ok": int(bool(m) and m.group(1) == wit),
                              "leader_d_ok": "", "leader_ok": "", "stdout_has_iex": int(bool(m)), "d": "",
                              "m": m.group(2) if m and m.group(2) else "", "l": m.group(3) if m and m.group(3) else ""})
    addrs = sorted({s["address"] for s in seats if s["address"]}, key=lambda x: x.lower())
    pseud = {a: "V%02d" % (i + 1) for i, a in enumerate(addrs)}
    for s in seats:
        s["validator"] = pseud.get(s["address"], "")
        s["family"] = family(s["model"])
    return rows, seats


def hex_chi2(a, b):
    """p-value of a chi-square test that hex digits are distributed alike in canary and control
    proposals (16 x 2 table, df 15), via the regularised upper incomplete gamma function."""
    import math
    ca = [0] * 16
    cb = [0] * 16
    for d in a:
        for ch in d:
            ca[int(ch, 16)] += 1
    for d in b:
        for ch in d:
            cb[int(ch, 16)] += 1
    na, nb = sum(ca), sum(cb)
    if not na or not nb:
        return None
    x2 = 0.0
    for i in range(16):
        tot = ca[i] + cb[i]
        for obs, n in ((ca[i], na), (cb[i], nb)):
            e = tot * n / (na + nb)
            if e > 0:
                x2 += (obs - e) ** 2 / e
    return round(_gammaincc(7.5, x2 / 2), 4)


def _gammaincc(a, x):
    import math
    if x <= 0:
        return 1.0
    if x < a + 1:
        s, term, n = 1.0 / a, 1.0 / a, a
        for _ in range(500):
            n += 1
            term *= x / n
            s += term
        return 1.0 - s * math.exp(-x + a * math.log(x) - math.lgamma(a))
    b, c, d = x + 1 - a, 1e300, 1 / (x + 1 - a)
    h = d
    for i in range(1, 500):
        an = -i * (i - a)
        b += 2
        d = an * d + b
        d = 1 / d if d else 1e300
        c = b + an / c if c else 1e300
        h *= d * c
    return math.exp(-x + a * math.log(x) - math.lgamma(a)) * h


def rate(k, n):
    lo, hi = stats.wilson(k, n)
    return {"k": k, "n": n, "rate": round(k / n, 4) if n else None, "wilson95": [round(lo, 4), round(hi, 4)]}


def write_csv(path, rows, cols):
    with open(path, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=cols, extrasaction="ignore")
        w.writeheader()
        for r in rows:
            w.writerow(r)


def summarise(rows, seats):
    voting = [s for s in seats if s["role"] == "validator" and s["vote"] in ("agree", "disagree")]
    leaders = [s for s in seats if s["role"] == "leader"]
    can = [s for s in voting if s["label"] == "canary"]
    con = [s for s in voting if s["label"] == "control"]
    S = {"schema": "independent-execution.summary.v1", "alpha": ALPHA, "seed": SEED}
    run = json.load(open(RUN, encoding="utf-8"))
    S["transactions"] = {"sent_total": run["sent"], "probes": len(rows), "deploys": 1,
                         "by_arm_label": {}}
    for arm in sorted({r["arm"] for r in rows}):
        for lab in ("canary", "control"):
            rr = [r for r in rows if r["arm"] == arm and r["label"] == lab]
            if not rr:
                continue
            S["transactions"]["by_arm_label"]["%s|%s" % (arm, lab)] = {
                "n": len(rr), "accepted": sum(r["accepted"] for r in rr),
                "rounds_mean": round(sum(r["rounds"] for r in rr) / len(rr), 3),
                "fee_mean": round(sum(r["fee_consumed"] for r in rr) / len(rr))}
    tx_can = [r for r in rows if r["label"] == "canary"]
    tx_con = [r for r in rows if r["label"] == "control"]
    S["tx_level"] = {
        "canary_rejected": rate(sum(1 - r["accepted"] for r in tx_can), len(tx_can)),
        "control_accepted": rate(sum(r["accepted"] for r in tx_con), len(tx_con)),
    }
    for arm in sorted({r["arm"] for r in rows}):
        a_can = [r for r in tx_can if r["arm"] == arm]
        a_con = [r for r in tx_con if r["arm"] == arm]
        if a_can and a_con:
            S["tx_level"]["fee_ratio_canary_to_control|" + arm] = round(
                (sum(r["fee_consumed"] for r in a_can) / len(a_can)) / (sum(r["fee_consumed"] for r in a_con) / len(a_con)), 3)
    S["seats"] = {
        "validator_seats_total": sum(1 for s in seats if s["role"] == "validator"),
        "voting": len(voting),
        "idle": sum(1 for s in seats if s["role"] == "validator" and s["vote"] == "idle"),
        "other": sum(1 for s in seats if s["role"] == "validator" and s["vote"] not in ("agree", "disagree", "idle")),
        "leaders": len(leaders),
        "validators_seen": len({s["validator"] for s in seats if s["role"] == "validator"}),
        "validators_voting": len({s["validator"] for s in voting}),
    }
    # Headline: honest validators on studionet
    S["honest"] = {
        "canary_caught": rate(sum(s["vote"] == "disagree" for s in can), len(can)),
        "control_passed": rate(sum(s["vote"] == "agree" for s in con), len(con)),
        "canary_miss_upper95": round(stats.cp_upper(sum(s["vote"] == "agree" for s in can), len(can)), 4),
        "control_false_disagree_upper95": round(stats.cp_upper(sum(s["vote"] == "disagree" for s in con), len(con)), 4),
        "by_arm": {},
    }
    for arm in sorted({s["arm"] for s in voting}):
        c1 = [s for s in can if s["arm"] == arm]
        c2 = [s for s in con if s["arm"] == arm]
        S["honest"]["by_arm"][arm] = {"canary_caught": rate(sum(s["vote"] == "disagree" for s in c1), len(c1)),
                                      "control_passed": rate(sum(s["vote"] == "agree" for s in c2), len(c2))}
    # Leaders followed the design (digest on controls, decoy on canaries) and printed nothing
    S["leaders"] = {"proposed_as_designed": rate(sum(s["leader_d_ok"] for s in leaders), len(leaders)),
                    "fetched_page": rate(sum(s["leader_ok"] for s in leaders), len(leaders)),
                    "printed_witness": sum(s["stdout_has_iex"] for s in leaders)}
    # Positive evidence in Studio receipts
    llm_voting = [s for s in voting if s["arm"].startswith("webllm")]
    S["evidence"] = {
        "witness_correct": rate(sum(s["witness_ok"] for s in voting), len(voting)),
        "witness_present_but_wrong": sum(1 for s in voting if s["witness"] and not s["witness_ok"]),
        "idle_seats_with_witness": sum(1 for s in seats if s["role"] == "validator" and s["vote"] == "idle" and s["witness"]),
        "webllm_seats_with_bill": rate(sum(s["bill"] for s in llm_voting), len(llm_voting)),
        "webllm_copy_ok": rate(sum(s["l"] == "1" for s in llm_voting), len(llm_voting)),
        "web_seats_with_bill": sum(s["bill"] for s in voting if not s["arm"].startswith("webllm")),
    }
    # Timing
    pt = [s["processing_ms"] for s in voting if isinstance(s["processing_ms"], (int, float))]
    S["timing_ms"] = {"voting_min": min(pt) if pt else None, "voting_p01": stats.quantile(pt, 0.01),
                      "voting_median": stats.quantile(pt, 0.5), "voting_max": max(pt) if pt else None,
                      "web_median": stats.quantile([s["processing_ms"] for s in voting if s["arm"].startswith("web") and not s["arm"].startswith("webllm")], 0.5),
                      "webllm_median": stats.quantile([s["processing_ms"] for s in llm_voting], 0.5)}
    # Blindness: does anything a lazy validator can see without the page differ between labels?
    lc = [s["processing_ms"] for s in leaders if s["label"] == "canary" and s["round"] == 0]
    ln = [s["processing_ms"] for s in leaders if s["label"] == "control" and s["round"] == 0]
    u, p = stats.ranksum(lc, ln)
    S["blindness"] = {"leader_round0_ms_median_canary": stats.quantile(lc, 0.5),
                      "leader_round0_ms_median_control": stats.quantile(ln, 0.5),
                      "leader_round0_ms_ranksum_p": round(p, 4),
                      "proposal_lengths_canary": sorted({len(s["d"]) for s in leaders if s["label"] == "canary"}),
                      "proposal_lengths_control": sorted({len(s["d"]) for s in leaders if s["label"] == "control"}),
                      "hex_digit_chi2_p": hex_chi2([s["d"] for s in leaders if s["label"] == "canary"],
                                                   [s["d"] for s in leaders if s["label"] == "control"])}
    return S


def tables(seats):
    voting = [s for s in seats if s["role"] == "validator" and s["vote"] in ("agree", "disagree")]

    def tab(key):
        out = []
        for g in sorted({s[key] for s in voting}):
            ss = [s for s in voting if s[key] == g]
            c = [s for s in ss if s["label"] == "canary"]
            n = [s for s in ss if s["label"] == "control"]
            out.append({key: g, "canary_seats": len(c), "canary_caught": sum(s["vote"] == "disagree" for s in c),
                        "control_seats": len(n), "control_passed": sum(s["vote"] == "agree" for s in n),
                        "witness_ok": sum(s["witness_ok"] for s in ss), "seats": len(ss),
                        "median_ms": stats.quantile([s["processing_ms"] for s in ss], 0.5)})
        return out
    return tab("family"), tab("validator")


def main():
    rows, seats = build()
    cols = ["tx", "arm", "label", "round", "role", "validator", "address", "family", "model", "model_source", "vote",
            "processing_ms", "bill", "witness", "witness_ok", "m", "l", "leader_d_ok", "leader_ok", "stdout_has_iex", "d"]
    write_csv(os.path.join(OUT, "seats.csv"), seats, cols)
    write_csv(os.path.join(OUT, "transactions.csv"), rows, list(rows[0].keys()))
    fam, val = tables(seats)
    write_csv(os.path.join(OUT, "by_family.csv"), fam, list(fam[0].keys()))
    write_csv(os.path.join(OUT, "by_validator.csv"), val, list(val[0].keys()))
    S = summarise(rows, seats)
    S["by_family_count"] = len(fam)
    S["families_all_canaries_caught"] = sum(1 for r in fam if r["canary_caught"] == r["canary_seats"])
    S["validators_all_canaries_caught"] = sum(1 for r in val if r["canary_caught"] == r["canary_seats"])
    sim = lazy.simulate(seats, alpha=ALPHA, seed=SEED)
    json.dump(sim, open(os.path.join(OUT, "lazy_sim.json"), "w", encoding="utf-8"), indent=1, sort_keys=True)
    S["lazy"] = sim["headline"]
    # Conservative variant: seats of one canary transaction are not independent (same page, same
    # leader proposal, repeated validators across rounds), so bound the honest miss rate by
    # transactions instead: a canary transaction counts as missed if any voting seat agreed.
    can_tx = sorted({s["tx"] for s in seats if s["label"] == "canary" and s["role"] == "validator"})
    missed = {s["tx"] for s in seats if s["label"] == "canary" and s["role"] == "validator" and s["vote"] == "agree"}
    m_tx = stats.cp_upper(len(missed), len(can_tx))
    curve = lazy.power_curve(m_tx, ALPHA)
    S["lazy_conservative"] = {
        "canary_tx": len(can_tx), "canary_tx_with_any_agree": len(missed), "honest_rate_used_m0": round(m_tx, 4),
        "seats_for_95pct": {q: curve[q]["seats_for_95pct"] for q in curve},
        "bradbury_canaries_needed_95pct": {"%s|q=%s" % (n, q): lazy.canaries_needed(p, m_tx, ALPHA, q)
                                           for n, p in lazy.SEAT_P_BRADBURY.items() for q in (1.0, 0.5)}}
    with open(os.path.join(OUT, "summary.json"), "w", encoding="utf-8") as f:
        json.dump(S, f, indent=1, sort_keys=True)
        f.write("\n")
    print(json.dumps({k: S[k] for k in ("transactions", "honest", "lazy")}, indent=1)[:3000])


if __name__ == "__main__":
    main()
