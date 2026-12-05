"""Build the frozen run plan (plan.json) from the pre-registered rules.

Stdlib only. Every expected verdict in plan.json is computed here from the
closed-form rules in PREREG.md, before any TLC run. Usage: python3 plan.py
"""
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent

GREEN = dict(Population=5, BootstrapThreshold=3, InitialCompetent=3, EpochLength=4,
             MaxEpochs=2, MinPreservationTasks=1, MinCorrectionTasks=1,
             CostSavingPerTask=25, CapabilityCostPerEpoch=50, TurnoverBound=1,
             StrictPayoffResponse=True, PreservationSpread=400, CorrectionSpread=200,
             NoMajorityPreservation=0, NoMajorityCorrection=0)
FULL_INV = ["TypeOK", "FeeKernelLinked", "RewardCorridor", "CorrectionReserveFunded",
            "BoundaryMarginRealized", "GoodBasin", "CompetenceNeverFalls", "ConvergedByHorizon"]
BEHAV_INV = ["TypeOK", "FeeKernelLinked", "BoundaryMarginRealized", "GoodBasin",
             "CompetenceNeverFalls", "ConvergedByHorizon"]
PROP = ["EventuallyStableFullCompetence"]

REPRO = [
    ("green", "EndogenousEvaluatorAttraction.cfg", "holds", None, 0),
    ("no_effective_diagnostics", "EndogenousEvaluatorAttraction_no_effective_diagnostics_expected_red.cfg",
     "violated", "GoodBasin", 12),
    ("no_vindication", "EndogenousEvaluatorAttraction_no_vindication_expected_red.cfg",
     "violated", "GoodBasin", 12),
    ("weak_response", "EndogenousEvaluatorAttraction_weak_response_expected_red.cfg",
     "violated", "EventuallyStableFullCompetence", 13),
    ("bad_bootstrap", "EndogenousEvaluatorAttraction_bad_bootstrap_expected_red.cfg",
     "violated", "EventuallyStableFullCompetence", 13),
]


def margins(m, c, s, k):
    M = 400 * m + 200 * c - 4 * s - k          # README closed form (GuaranteedEpochMargin)
    R = 200 * c - 4 * s - k                    # CorrectionReserveMargin
    return M, R


def predict(kind, m, c, s, k):
    """kind B = behavioural property set, F = the published green set."""
    M, R = margins(m, c, s, k)
    if kind == "F":
        if M <= 0:
            return "violated", "RewardCorridor", 12
        if R <= 0:
            return "violated", "CorrectionReserveFunded", 12
        return "holds", None, 0
    if M < 0:
        return "violated", "GoodBasin", 12
    if M == 0:
        return "violated", "ConvergedByHorizon", 12
    return "holds", None, 0


def margin_run(group, kind, m, c, s, k):
    consts = dict(GREEN, MinPreservationTasks=m, MinCorrectionTasks=c,
                  CostSavingPerTask=s, CapabilityCostPerEpoch=k)
    exp, prop, code = predict(kind, m, c, s, k)
    M, R = margins(m, c, s, k)
    return {"run": f"{group}_{kind}_m{m}c{c}_s{s}_k{k}", "group": group, "model": "labs",
            "kind": kind, "m": m, "c": c, "s": s, "k": k, "closed_form_M": M, "reserve_R": R,
            "constants": consts, "invariants": FULL_INV if kind == "F" else BEHAV_INV,
            "properties": PROP, "expected": exp, "expected_property": prop, "expected_exit": code}


def first_red(f, lo=0, hi=10000):
    """Smallest x in [lo, hi] with f(x) false (f monotone decreasing in x)."""
    for x in range(lo, hi + 1):
        if not f(x):
            return x
    return None


ROT_PRED = {
    # (R, timing, I): (P1 GoodBasin, P2 EpochFloor, P3 BoundaryMarginRealized, P4 EventuallyStableFullCompetence)
    # derived by hand from the spec text; True = holds
    (0, "boundary", 3): (True, True, True, True), (0, "boundary", 4): (True, True, True, True),
    (0, "boundary", 5): (True, True, True, True), (0, "anytime", 3): (True, True, True, True),
    (0, "anytime", 4): (True, True, True, True), (0, "anytime", 5): (True, True, True, True),
    (1, "boundary", 3): (True, True, True, False), (1, "boundary", 4): (True, True, True, False),
    (1, "boundary", 5): (True, False, True, False),
    (2, "boundary", 3): (False, False, True, False), (2, "boundary", 4): (False, False, True, False),
    (2, "boundary", 5): (False, False, True, False),
    (1, "anytime", 3): (False, False, True, False), (1, "anytime", 4): (True, True, True, False),
    (1, "anytime", 5): (True, True, True, True),
    (2, "anytime", 3): (False, False, False, False), (2, "anytime", 4): (False, False, True, False),
    (2, "anytime", 5): (True, False, True, False),
}
ROT_PROPS = [("P1", "GoodBasin", "inv"), ("P2", "EpochFloor", "inv"),
             ("P3", "BoundaryMarginRealized", "inv"), ("P4", "EventuallyStableFullCompetence", "temporal")]


def main():
    runs = []
    for name, cfg, exp, prop, code in REPRO:
        runs.append({"run": "repro_" + name, "group": "REPRO", "model": "labs", "cfg_file": cfg,
                     "expected": exp, "expected_property": prop, "expected_exit": code})
    # G1: 2-D grid at the README's (m, c) = (1, 1)
    for s in range(0, 161, 10):
        for k in range(0, 701, 50):
            for kind in ("B", "F"):
                runs.append(margin_run("G1", kind, 1, 1, s, k))
    # G2: exact frontier scans for every (m, c) with m + c <= 4, along s (k = 50) and k (s = 25)
    for m in range(5):
        for c in range(5 - m):
            for kind in ("B", "F"):
                ok = (lambda s, k: margins(m, c, s, k)[0] > 0) if kind == "B" else \
                     (lambda s, k: min(margins(m, c, s, k)) > 0)
                s_star = first_red(lambda s: ok(s, 50))
                k_star = first_red(lambda k: ok(25, k))
                for s in sorted({x for x in (s_star - 1, s_star, s_star + 1) if x >= 0}):
                    runs.append(margin_run("G2s", kind, m, c, s, 50))
                for k in sorted({x for x in (k_star - 1, k_star, k_star + 1) if x >= 0}):
                    runs.append(margin_run("G2k", kind, m, c, 25, k))
    # Rotation extension
    runs.append({"run": "rot_control_R0", "group": "ROT_CONTROL", "model": "rot",
                 "constants": dict(GREEN, RotationPerEpoch=0, RotationTiming="boundary"),
                 "invariants": ["RTypeOK"] + FULL_INV[1:], "properties": PROP,
                 "expected": "holds", "expected_property": None, "expected_exit": 0,
                 "expected_distinct_equals_run": "repro_green"})
    for (R, timing, I), preds in sorted(ROT_PRED.items()):
        for (pid, prop, typ), holds in zip(ROT_PROPS, preds):
            consts = dict(GREEN, InitialCompetent=I, MaxEpochs=3,
                          RotationPerEpoch=R, RotationTiming=timing)
            runs.append({"run": f"rot_R{R}_{timing}_I{I}_{pid}", "group": "ROT", "model": "rot",
                         "R": R, "timing": timing, "I": I, "pid": pid, "constants": consts,
                         "invariants": ["RTypeOK", "FeeKernelLinked"] + ([prop] if typ == "inv" else []),
                         "properties": [prop] if typ == "temporal" else [],
                         "expected": "holds" if holds else "violated",
                         "expected_property": None if holds else prop,
                         "expected_exit": 0 if holds else (12 if typ == "inv" else 13)})
    seen = set()
    for r in runs:
        assert r["run"] not in seen, r["run"]
        seen.add(r["run"])
    (HERE / "plan.json").write_text(json.dumps({"runs": runs}, indent=1) + "\n")
    by = {}
    for r in runs:
        by[r["group"]] = by.get(r["group"], 0) + 1
    print(len(runs), by)


if __name__ == "__main__":
    main()
