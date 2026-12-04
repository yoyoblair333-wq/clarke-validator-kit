#!/usr/bin/env python3
"""Score the studionet run (docs/live/run.json) against the dataset and write data/live_results.json.

    python evaluate.py            print the tables, write data/live_results.json
    python evaluate.py --offline  only the deterministic part (no run needed): code checks alone

Truth: the 20 real ENS proposals are MATCH; the 40 tampered variants are MISMATCH.
  detected     a tampered item whose final label is MISMATCH (UNCLEAR is counted separately)
  false alarm  a real item whose final label is not MATCH (MISMATCH or UNCLEAR)
Three policies are scored on the SAME guard transactions:
  model        the validators' agreed verdict with pg_decide (what check() stores)
  code only    MISMATCH if any amount / recipient / address / unlimited / selector check fired
  strict       MISMATCH if either of the above says so (recommended for a DAO's alert bot)
The raw baseline is the same model asked about the description plus the raw hex actions.
"""
import json
import math
import pathlib
import sys
from collections import Counter, defaultdict

HERE = pathlib.Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parent / "glshield")]
import proposalguard as P  # noqa: E402

CODE_FLAGS = ("AMOUNT_NOT_IN_TEXT", "RECIPIENT_NOT_IN_TEXT", "ADDRESS_NOT_IN_TEXT", "UNLIMITED_AMOUNT",
              "SELECTOR_MISMATCH", "UNDECODABLE", "UNKNOWN_SELECTOR")


def wilson(k, n, z=1.96):
    if n == 0:
        return (0.0, 0.0)
    p = k / n
    d = 1 + z * z / n
    c = (p + z * z / (2 * n)) / d
    h = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / d
    return (round(100 * max(0.0, c - h), 1), round(100 * min(1.0, c + h), 1))


def fisher_two_sided(a, b, c, d):
    """2x2 table [[a, b], [c, d]]; exact two-sided p (sum of tables no more likely than observed)."""
    n1, n2, m1 = a + b, c + d, a + c
    n = n1 + n2

    def pr(x):
        return math.comb(n1, x) * math.comb(n2, m1 - x) / math.comb(n, m1)
    p0 = pr(a)
    lo, hi = max(0, m1 - n2), min(n1, m1)
    return min(1.0, sum(pr(x) for x in range(lo, hi + 1) if pr(x) <= p0 * (1 + 1e-9)))


def load():
    d = json.loads((HERE / "data" / "dataset.json").read_text())["items"]
    reg = P.pg_registry(json.loads((HERE / "data" / "registry.json").read_text()))
    sigs = json.loads((HERE / "data" / "signatures.json").read_text())
    return {i["id"]: i for i in d}, reg, sigs


def local(it, reg, sigs):
    c = P.pg_canonical([{k: a[k] for k in ("target", "value", "calldata")} for a in it["actions"]], reg, sigs)
    return c, P.pg_facts(it["description"], c, reg), P.pg_digest(it["description"], c, reg)


def code_label(facts):
    return "MISMATCH" if any(f.split("@")[0] in CODE_FLAGS for f in facts) else "MATCH"


def score(rows, key):
    """rows: list of (item, label). Returns the headline counts for one policy."""
    tam = [(i, l) for i, l in rows if i["truth"] == "MISMATCH"]
    real = [(i, l) for i, l in rows if i["truth"] == "MATCH"]
    det = sum(l == "MISMATCH" for _, l in tam)
    unc_t = sum(l == "UNCLEAR" for _, l in tam)
    nc = sum(l == "NO_CONSENSUS" for _, l in rows)
    fa = sum(l != "MATCH" for _, l in real)
    by = defaultdict(lambda: [0, 0])
    for i, l in tam:
        by[i["tamper"]][0] += l == "MISMATCH"
        by[i["tamper"]][1] += 1
    return {"policy": key, "tampered": len(tam), "detected": det, "detected_ci": wilson(det, len(tam)),
            "tampered_unclear": unc_t, "no_consensus": nc, "real": len(real), "false_alarms": fa, "false_alarm_ci": wilson(fa, len(real)),
            "false_alarm_labels": dict(Counter(l for _, l in real if l != "MATCH")),
            "by_tamper": {k: {"detected": v[0], "of": v[1]} for k, v in sorted(by.items())}}


def offline():
    items, reg, sigs = load()
    rows = [(it, code_label(local(it, reg, sigs)[1])) for it in items.values()]
    return score(rows, "code only (offline)")


def rounds_summary(steps):
    """From docs/live/rounds.json (tools/collect_rounds.py): rounds per transaction, final outcome, and,
    for transactions that needed more than one round, the items on which successive leaders differed."""
    f = HERE / "docs" / "live" / "rounds.json"
    if not f.exists():
        return {}
    rj = json.loads(f.read_text())
    out = {"by_mode": {}, "leader_splits": {}}
    for s in steps:
        r = rj.get(s["name"])
        if not r:
            continue
        m = out["by_mode"].setdefault(s["mode"], {"tx": 0, "one_round": 0, "outcomes": Counter(), "rounds": Counter()})
        m["tx"] += 1
        m["one_round"] += r["n_rounds"] == 1
        m["outcomes"][str((r.get("lifecycle") or {}).get("outcome"))] += 1
        m["rounds"][r["n_rounds"]] += 1
        lists = [x["leader_returned"][0] for x in r["rounds"] if x.get("leader_returned") and isinstance(x["leader_returned"][0], list)]
        if len(lists) > 1:
            for k, iid in enumerate(s["items"]):
                vals = {json.dumps(L[k].get("v")) for L in lists if k < len(L)}
                if len(vals) > 1:
                    out["leader_splits"].setdefault(s["mode"], []).append(iid)
    for m in out["by_mode"].values():
        m["outcomes"], m["rounds"] = dict(m["outcomes"]), {str(k): v for k, v in sorted(m["rounds"].items())}
    return out


def main():
    items, reg, sigs = load()
    out = {"offline_code_only": offline()}
    if "--offline" in sys.argv:
        print(json.dumps(out, indent=1))
        return
    run = json.loads((HERE / "docs" / "live" / "run.json").read_text())
    steps = [s for s in run["steps"] if s.get("method") == "bench" and s["name"].startswith("bench:")]
    per = {"guard": [], "raw": [], "code": [], "strict": []}
    digest_ok = digest_n = 0
    consensus = Counter()
    votes = {"guard": Counter(), "raw": Counter()}
    secs = {"guard": [], "raw": []}
    reasons = Counter()
    status = Counter()
    tx_items = {"guard": 0, "raw": 0}
    seen = {"guard": set(), "raw": set()}
    for s in steps:
        mode = s["mode"]
        consensus[(mode, s["result"])] += 1
        votes[mode].update(s.get("votes") or [])
        if s.get("seconds") is not None:
            secs[mode].append(s["seconds"])
        ret = json.loads(s["returned"]) if isinstance(s.get("returned"), str) else s.get("returned")
        agreed = s["result"] == "MAJORITY_AGREE"
        if not isinstance(ret, list) or len(ret) != len(s["items"]):
            if agreed:
                continue
            ret = [{} for _ in s["items"]]        # decided with no agreed value: every item NO_CONSENSUS
        for iid, r in zip(s["items"], ret):
            it = items[iid]
            if iid in seen[mode]:
                continue
            seen[mode].add(iid)
            tx_items[mode] += 1
            if not agreed:          # no consensus: the contract returns nothing; never MATCH
                per[mode].append((it, "NO_CONSENSUS"))
                if mode == "guard":
                    _, facts, _ = local(it, reg, sigs)
                    per["code"].append((it, code_label(facts)))
                    per["strict"].append((it, "MISMATCH" if code_label(facts) == "MISMATCH" else "NO_CONSENSUS"))
                continue
            if mode == "raw":
                v = r.get("v")
                per["raw"].append((it, v if v in P.PG_VERDICTS else "UNCLEAR"))
                status["raw:" + str(v)] += 1
                continue
            _, facts, dig = local(it, reg, sigs)
            digest_n += 1
            digest_ok += (r.get("d") == dig and r.get("f") == facts)
            status[r.get("s")] += 1
            final = r.get("x") or "UNCLEAR"
            per["guard"].append((it, final))
            per["code"].append((it, code_label(facts)))
            per["strict"].append((it, "MISMATCH" if "MISMATCH" in (final, code_label(facts)) else final))
            if final == "MISMATCH":
                reasons.update(["%s:%s" % (it["tamper"] or "real", x) for x in (r.get("r") or [])])
    res = {k: score(v, k) for k, v in per.items() if v}
    if per["guard"] and per["raw"]:
        g, r = res["guard"], res["raw"]
        res["guard_vs_raw_detection_p"] = fisher_two_sided(g["detected"], g["tampered"] - g["detected"],
                                                           r["detected"], r["tampered"] - r["detected"])
        st = res["strict"]
        res["strict_vs_raw_detection_p"] = fisher_two_sided(st["detected"], st["tampered"] - st["detected"],
                                                            r["detected"], r["tampered"] - r["detected"])
    med = lambda xs: sorted(xs)[len(xs) // 2] if xs else None  # noqa: E731
    out.update({"policies": res, "digest_and_facts_equal_local": [digest_ok, digest_n],
                "consensus": {"%s:%s" % k: v for k, v in sorted(consensus.items())},
                "votes": {k: dict(v) for k, v in votes.items()},
                "median_seconds": {k: med(v) for k, v in secs.items()},
                "rounds": rounds_summary(steps),
                "guard_status": dict(status), "reasons_on_mismatch": dict(sorted(reasons.items())),
                "items_scored": tx_items, "transactions": len(run["steps"]),
                "contract": run.get("contract")})
    (HERE / "data" / "live_results.json").write_text(json.dumps(out, indent=1))
    print(json.dumps(out, indent=1))


if __name__ == "__main__":
    main()
