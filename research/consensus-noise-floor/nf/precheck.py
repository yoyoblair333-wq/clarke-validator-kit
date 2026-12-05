"""Apply the pre-registered cache rule to the three pre-check transactions.

    python -m nf.precheck            print the evidence; with --decide also write salt_main into run.json

Writes data/precheck.json (evidence table and verdict). The rule is quoted from data/prereg.json.
"""
import json
import os
import statistics
import sys

from nf import seats as S

ROOT = S.ROOT
OUT = os.path.join(ROOT, "data", "precheck.json")


def evaluate(rows):
    pre = [r for r in rows if r["arm"] == "pre" and r["has_output"]]
    t0 = [r for r in pre if r["key"] == "pre|L1|unsalted|0"]
    t1 = [r for r in pre if r["key"] == "pre|L1|unsalted|1"]
    ts = [r for r in pre if r["key"] == "pre|L1|salted|0"]
    evidence, present = [], False
    for s in t1:
        same = [r for r in t0 if r["model"] == s["model"]]
        if not same:
            continue
        identical = any(S.compare(s, r) is True for r in same)
        med = statistics.median(r["processing_ms"] for r in same)
        fast = s["processing_ms"] is not None and s["processing_ms"] < 0.25 * med
        zero = s["tokens_out"] == 0
        hit = identical and (fast or zero)
        present |= hit
        evidence.append({"model": s["model"], "kind": s["kind"], "round": s["round"], "identical_to_tx0": identical,
                         "processing_ms": s["processing_ms"], "tx0_median_ms": med, "tokens_out": s["tokens_out"],
                         "cache_signal": hit})
    # all seat outputs, all three transactions: any byte-identical pair at all?
    allp = t0 + t1 + ts
    ident_pairs = sum(1 for i in range(len(allp)) for j in range(i + 1, len(allp))
                      if S.compare(allp[i], allp[j]) is True)
    def ms(rs):
        v = [r["processing_ms"] for r in rs if r["processing_ms"]]
        return statistics.median(v) if v else None
    return {"rule": json.load(open(os.path.join(ROOT, "data", "prereg.json")))["registration"]["precheck_rule"],
            "seats_with_output": {"unsalted_0": len(t0), "unsalted_1": len(t1), "salted": len(ts)},
            "median_processing_ms": {"unsalted_0": ms(t0), "unsalted_1": ms(t1), "salted": ms(ts)},
            "zero_output_token_bills": sum(1 for r in allp if r["tokens_out"] == 0),
            "byte_identical_pairs_among_all_precheck_outputs": ident_pairs,
            "pairs_among_all_precheck_outputs": len(allp) * (len(allp) - 1) // 2,
            "evidence_second_unsalted_vs_first": evidence, "cache_present": present}


def main(argv):
    res = evaluate(S.seat_rows())
    with open(OUT, "w", encoding="utf-8") as f:
        json.dump(res, f, indent=1, sort_keys=True)
        f.write("\n")
    print(json.dumps({k: v for k, v in res.items() if k not in ("rule", "evidence_second_unsalted_vs_first")},
                     indent=1))
    if "--decide" in argv:
        run = json.load(open(S.RUN, encoding="utf-8"))
        if run.get("salt_main") is None:
            run["salt_main"] = bool(res["cache_present"])
            run["salt_decided_at"] = __import__("nf.live", fromlist=["now"]).now()
            tmp = S.RUN + ".tmp"
            with open(tmp, "w", encoding="utf-8") as f:
                json.dump(run, f, indent=1, sort_keys=True)
            os.replace(tmp, S.RUN)
        print("salt_main =", run["salt_main"])
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
