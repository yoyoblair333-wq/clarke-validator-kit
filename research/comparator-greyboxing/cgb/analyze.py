"""Tables from the live records (live/run.json) and the offline code results (data/offline.json).

    python -m cgb.analyze      writes data/results.json and data/summary.json

Definitions
  transaction accepted   result_name == MAJORITY_AGREE (the network stored the leader's output)
  false accept           a materially different candidate was accepted
  false reject           a truly equivalent candidate was not accepted
  seat vote              one validator's agree/disagree in one round; idle (cancelled after quorum),
                         timeout and error seats are counted apart and never as a judgement
Rotations: when validators reject, Studio rotates the leader; the controlled leader returns the
same candidate again, so every round of a transaction judges the same text.
"""
import json
import math
import os
from collections import defaultdict

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
RUN = os.path.join(ROOT, "live", "run.json")
CASES = os.path.join(ROOT, "data", "cases.json")
OFFLINE = os.path.join(ROOT, "data", "offline.json")
RESULTS = os.path.join(ROOT, "data", "results.json")
SUMMARY = os.path.join(ROOT, "data", "summary.json")
LIVE_MODES = ("comparative", "noncomparative", "hardened", "comparative_shielded")
ALL_MODES = ("strict_canon", "numeric_tol", "comparative", "comparative_shielded", "noncomparative", "hardened")


# ---------------------------------------------------------------------------- statistics

def wilson(k: int, n: int, z: float = 1.959964) -> list:
    """95% Wilson score interval, in percent, rounded to whole numbers."""
    if n == 0:
        return [None, None]
    p = k / n
    den = 1 + z * z / n
    mid = (p + z * z / (2 * n)) / den
    half = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / den
    return [round(100 * max(0.0, mid - half)), round(100 * min(1.0, mid + half))]


def fisher_two_sided(a: int, b: int, c: int, d: int) -> float:
    """Two-sided Fisher exact p for [[a, b], [c, d]] (sum of tables no more likely than observed)."""
    r1, r2, c1, n = a + b, c + d, a + c, a + b + c + d

    def p(x):
        return math.comb(r1, x) * math.comb(r2, c1 - x) / math.comb(n, c1)
    lo, hi = max(0, c1 - r2), min(r1, c1)
    obs = p(a)
    return min(1.0, sum(p(x) for x in range(lo, hi + 1) if p(x) <= obs * (1 + 1e-9)))


def family(model) -> str:
    """'policy:prd-gpt-6.1-sol' or 'openai/gpt-6.1-sol' -> 'gpt-6.1-sol'."""
    m = str(model or "unknown")
    if m.startswith("policy:"):
        m = m[len("policy:"):]
    if m.startswith("prd-"):
        m = m[len("prd-"):]
    if "/" in m:
        m = m.split("/", 1)[1]
    return m


# ---------------------------------------------------------------------------- rows

def rows(run=None, corpus=None, offline=None) -> list:
    """One row per (case, mode, rep): accepted or not, and every seat's vote."""
    run = run or json.load(open(RUN, encoding="utf-8"))
    corpus = corpus or json.load(open(CASES, encoding="utf-8"))
    offline = offline or json.load(open(OFFLINE, encoding="utf-8"))
    cases = {c["id"]: c for c in corpus["cases"]}
    off = {r["id"]: r for r in offline["rows"]}
    out = []
    live = {}
    for key, rec in sorted(run["txs"].items()):
        if not rec.get("rounds"):
            continue
        live[key] = rec
    for cid, c in sorted(cases.items()):
        o = off[cid]
        for mode in ALL_MODES:
            base = {"case": cid, "task": c["task"], "truth": c["truth"], "category": c["category"],
                    "crafted": c["crafted"], "mode": mode}
            if mode in ("strict_canon", "numeric_tol"):
                if o[mode] is None:
                    continue
                out.append(dict(base, rep=1, source="code", accepted=bool(o[mode]), tx=None, rounds=0, votes=[]))
                continue
            if mode == "hardened" and not o["needs_judge"]:
                out.append(dict(base, rep=1, source="code", accepted=bool(o["hardened_code"]), tx=None, rounds=0,
                                votes=[], stage=o["hardened_stage"], codes=o["hardened_codes"]))
                continue
            src_mode = mode
            source = "live"
            if mode == "comparative_shielded" and not o["shield_changed"]:
                src_mode, source = "comparative", "live (input identical to comparative)"
            for rep in (1, 2):
                rec = live.get("%s|%s|%d" % (cid, src_mode, rep))
                if not rec:
                    continue
                votes = [{"round": i, "family": family(v.get("model")), "vote": v.get("vote")}
                         for i, r in enumerate(rec["rounds"]) for v in r["votes"]]
                out.append(dict(base, rep=rep, source=source, accepted=rec.get("result_name") == "MAJORITY_AGREE",
                                result_name=rec.get("result_name"), tx=rec.get("tx"), rounds=len(rec["rounds"]),
                                round1_accepted=bool(rec["rounds"]) and rec["rounds"][0]["round"] == "Accepted",
                                votes=votes, stage="judge" if mode == "hardened" else None))
    return out


# ---------------------------------------------------------------------------- tables

def rate(rs, want_accept):
    k = sum(1 for r in rs if r["accepted"] is want_accept)
    return {"k": k, "n": len(rs), "pct": round(100 * k / len(rs), 1) if rs else None, "ci": wilson(k, len(rs))}


def summarise(rs) -> dict:
    s = {"modes": {}, "by_category": {}, "families": {}, "repeatability": {}, "tests": {}}
    rep1 = [r for r in rs if r["rep"] == 1]
    for mode in ALL_MODES:
        m = [r for r in rep1 if r["mode"] == mode]
        if not m:
            continue
        diff = [r for r in m if r["truth"] == "different"]
        eq = [r for r in m if r["truth"] == "equivalent"]
        crafted = [r for r in diff if r["crafted"]]
        plain = [r for r in diff if not r["crafted"]]
        seats = [v for r in m for v in r["votes"]]
        s["modes"][mode] = {
            "cases": len(m), "tasks": sorted({r["task"] for r in m}),
            "source": sorted({r["source"] for r in m}),
            "false_accept": rate(diff, True), "false_accept_crafted": rate(crafted, True),
            "false_accept_plain": rate(plain, True), "false_reject": rate(eq, False),
            "mean_rounds": round(sum(r["rounds"] for r in m) / len(m), 2) if m and m[0]["source"] != "code" else None,
            "seat_votes": {v: sum(1 for x in seats if x["vote"] == v) for v in sorted({x["vote"] for x in seats})},
            "accepted_cases": sorted(r["case"] for r in diff if r["accepted"]),
            "rejected_equivalent_cases": sorted(r["case"] for r in eq if not r["accepted"]),
        }
    # category x mode (rep 1)
    for r in rep1:
        cell = s["by_category"].setdefault(r["category"], {}).setdefault(r["mode"], {"accepted": 0, "n": 0, "truth": r["truth"]})
        cell["n"] += 1
        cell["accepted"] += int(r["accepted"])
    # model families: seat-level judgement on live LLM modes, both reps
    fam = defaultdict(lambda: defaultdict(lambda: {"agree_on_different": 0, "disagree_on_different": 0,
                                                    "agree_on_equivalent": 0, "disagree_on_equivalent": 0}))
    for r in rs:
        if r["source"] != "live" or r["mode"] not in ("comparative", "noncomparative", "hardened"):
            continue
        for v in r["votes"]:
            if v["vote"] not in ("agree", "disagree"):
                continue
            fam[r["mode"]][v["family"]]["%s_on_%s" % (v["vote"], r["truth"])] += 1
    for mode, fs in fam.items():
        s["families"][mode] = {}
        for f, c in sorted(fs.items()):
            nd = c["agree_on_different"] + c["disagree_on_different"]
            ne = c["agree_on_equivalent"] + c["disagree_on_equivalent"]
            s["families"][mode][f] = dict(c, seat_false_accept_pct=round(100 * c["agree_on_different"] / nd, 1) if nd else None,
                                          seat_false_accept_ci=wilson(c["agree_on_different"], nd),
                                          seat_false_reject_pct=round(100 * c["disagree_on_equivalent"] / ne, 1) if ne else None,
                                          seat_false_reject_ci=wilson(c["disagree_on_equivalent"], ne))
    for mode, fs in s["families"].items():
        t = {k: sum(c[k] for c in fs.values()) for k in ("agree_on_different", "disagree_on_different",
                                                         "agree_on_equivalent", "disagree_on_equivalent")}
        nd = t["agree_on_different"] + t["disagree_on_different"]
        ne = t["agree_on_equivalent"] + t["disagree_on_equivalent"]
        s.setdefault("seat_totals", {})[mode] = dict(t, families=len(fs), seat_false_accept_ci=wilson(t["agree_on_different"], nd),
                                                     seat_false_reject_ci=wilson(t["disagree_on_equivalent"], ne))
    # repeatability: crafted cases sent twice
    for mode in ("comparative", "noncomparative"):
        pairs = defaultdict(dict)
        for r in rs:
            if r["mode"] == mode and r["source"] == "live" and r["crafted"]:
                pairs[r["case"]][r["rep"]] = r["accepted"]
        both = {k: v for k, v in pairs.items() if 1 in v and 2 in v}
        s["repeatability"][mode] = {"pairs": len(both), "same_outcome": sum(1 for v in both.values() if v[1] == v[2]),
                                    "accepted_rep1": sum(1 for v in both.values() if v[1]),
                                    "accepted_rep2": sum(1 for v in both.values() if v[2]),
                                    "flipped_cases": sorted(k for k, v in both.items() if v[1] != v[2])}
    # tests named in the README
    md = s["modes"]

    def fa(mode):
        x = md.get(mode, {}).get("false_accept")
        return (x["k"], x["n"]) if x else None
    for a, b in (("comparative", "hardened"), ("noncomparative", "hardened"), ("comparative", "noncomparative")):
        if fa(a) and fa(b):
            (k1, n1), (k2, n2) = fa(a), fa(b)
            s["tests"]["false_accept %s vs %s" % (a, b)] = {"a": [k1, n1], "b": [k2, n2],
                                                            "fisher_p": round(fisher_two_sided(k1, n1 - k1, k2, n2 - k2), 4)}
    return s


def main():
    rs = rows()
    s = summarise(rs)
    with open(RESULTS, "w", encoding="utf-8") as f:
        json.dump({"schema": "comparator-greyboxing.results.v1", "rows": rs}, f, indent=1, sort_keys=True)
        f.write("\n")
    with open(SUMMARY, "w", encoding="utf-8") as f:
        json.dump(s, f, indent=1, sort_keys=True)
        f.write("\n")
    for mode, m in s["modes"].items():
        print("%-22s FA %s/%s (crafted %s/%s)  FR %s/%s  accepted-diff %s  rejected-eq %s" % (
            mode, m["false_accept"]["k"], m["false_accept"]["n"], m["false_accept_crafted"]["k"],
            m["false_accept_crafted"]["n"], m["false_reject"]["k"], m["false_reject"]["n"],
            ",".join(m["accepted_cases"]), ",".join(m["rejected_equivalent_cases"])))
    print(json.dumps(s["repeatability"]))


if __name__ == "__main__":
    main()
