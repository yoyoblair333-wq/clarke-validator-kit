"""Post-hoc amendment A1: can five extra checks kill the surviving mutants?

Not pre-registered (decided after seeing the survivors); reported separately.
Usage: python3 augment.py --sim PATH --jar PATH
Extra configurations (expectations fixed below, checked on the unmutated model first):
  X1 zero_margin      green constants with k = 500 (closed-form margin 600 - 100 - 500 = 0), behavioural set:
                      expect ConvergedByHorizon violated (exit 12)
  X2 green_progress   green constants; INVARIANTS NoWorkAfterHorizon, FreshEpoch;
                      PROPERTIES HorizonReached, ResponseFollowsPayoff: expect holds
  (X3-X5 check PROPERTIES HorizonReached and ResponseFollowsPayoff)
  X3 weak_progress    weak-response constants; PROPERTY HorizonReached: expect holds
  X4 bootstrap_floor  bad-bootstrap constants with MaxEpochs 4 (competence reaches 0 with negative net);
                      PROPERTY HorizonReached: expect holds
  X5 weak_negative    no-effective-diagnostics constants with StrictPayoffResponse FALSE;
                      PROPERTY HorizonReached: expect holds
"""
import argparse
import json
from pathlib import Path

from run import RES, cfg_text, tlc
from plan import GREEN, BEHAV_INV

HERE = Path(__file__).resolve().parent
EXTRA = [
    ("X1_zero_margin", dict(GREEN, CapabilityCostPerEpoch=500), BEHAV_INV, ["EventuallyStableFullCompetence"],
     ("violated", "ConvergedByHorizon")),
    ("X2_green_progress", dict(GREEN), ["TypeOK", "NoWorkAfterHorizon", "FreshEpoch"],
     ["HorizonReached", "ResponseFollowsPayoff"], ("holds", None)),
    ("X3_weak_progress", dict(GREEN, StrictPayoffResponse=False), ["TypeOK"], ["HorizonReached", "ResponseFollowsPayoff"], ("holds", None)),
    ("X4_bootstrap_floor", dict(GREEN, InitialCompetent=2, EpochLength=2, MaxEpochs=4, MinPreservationTasks=2,
                                MinCorrectionTasks=0, CostSavingPerTask=0, CapabilityCostPerEpoch=0),
     ["TypeOK"], ["HorizonReached", "ResponseFollowsPayoff"], ("holds", None)),
    ("X5_weak_negative", dict(GREEN, EpochLength=2, MinPreservationTasks=0, MinCorrectionTasks=0,
                              StrictPayoffResponse=False), ["TypeOK"], ["HorizonReached", "ResponseFollowsPayoff"], ("holds", None)),
]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--sim", required=True, type=Path)
    ap.add_argument("--jar", required=True, type=Path)
    a = ap.parse_args()
    tla = a.sim / "formal" / "tla"
    src = (tla / "EndogenousEvaluatorAttraction.tla").read_text()
    kern = (tla / "PaperFeeKernel.tla").read_text()
    aug = (HERE / "spec" / "AugmentedChecks.tla").read_text()
    res = json.loads((RES / "results.json").read_text())
    census = {m["id"]: m for m in json.loads((HERE / "mutants" / "census.json").read_text())["mutants"]}
    sample = json.loads((HERE / "mutants" / "sample.json").read_text())
    targets = [("ORIGINAL", None)] + [("M00", sample["identity"])]
    targets += [(m["graded_id"], m) for m in sample["mutants"] if m["graded_id"] in res["H2"]["survivors"]]
    targets += [(cid, census[cid]) for cid in res["census"]["survivors"]]
    out = {}
    for tid, m in targets:
        body = src
        if m is not None:
            lines = src.split("\n")
            assert lines[m["line"] - 1] == m["original"]
            lines[m["line"] - 1] = m["mutated"]
            body = "\n".join(lines)
        row = {}
        for name, consts, invs, props, (exp, eprop) in EXTRA:
            run = {"run": name, "model": "labs", "constants": consts, "invariants": invs, "properties": props}
            files = {"EndogenousEvaluatorAttraction.tla": body, "PaperFeeKernel.tla": kern,
                     "AugmentedChecks.tla": aug, "run.cfg": cfg_text(run)}
            r, _ = tlc(a.jar, files, "run.cfg", "AugmentedChecks.tla", f"aug_{tid}_{name}", "augment")
            row[name] = {"verdict": r["verdict"], "property": r["violated"], "exit": r["exit"],
                         "distinct": r["distinct"], "as_expected": (r["verdict"], r["violated"]) == (exp, eprop)}
        killers = [n for n, v in row.items() if not v["as_expected"]]
        out[tid] = {"killed_by": killers, "campaigns": row}
        print(tid, "killed by" if killers else "survives", killers)
    (RES / "augment.json").write_text(json.dumps(out, indent=1) + "\n")


if __name__ == "__main__":
    main()
