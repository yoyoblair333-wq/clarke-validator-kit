"""Regenerate every table, figure and check, and score them against prereg.json.

Usage:  python3 run_all.py        (about a minute, offline)
Writes: results.json, RESULTS.md, figures/*.png, run_log.txt
"""
import io
import json
import math
import os
import re
import sys
import time
import unittest

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from companion import figures as F  # noqa: E402
from companion import part2_hetero as H  # noqa: E402
from companion import part2_ladder as LD  # noqa: E402
from companion import part2_planner as PL  # noqa: E402
from companion import part4_games as G4  # noqa: E402

LOG = []


def log(*a):
    s = " ".join(str(x) for x in a)
    print(s)
    LOG.append(s)


def first_number(s):
    return float(re.search(r"-?\d+(?:\.\d+)?(?:e-?\d+)?", str(s)).group(0))


def classify_numeric(target, derived):
    tol = target["tolerance"]
    printed = target["printed"]
    m = re.search(r"exact at (\d+) printed decimal", tol)
    if m:
        d = int(m.group(1))
        ok = round(derived, d) == round(float(printed), d)
        if ok:
            return "reproduced exactly", f"{derived:.{d + 3}f} rounds to {float(printed):.{d}f}"
        off_one = abs(round(derived, d) - round(float(printed), d)) <= 10 ** -d * 1.0001
        return ("not reproduced (one unit in last digit)" if off_one else "not reproduced"), f"{derived:.{d + 3}f}"
    p = first_number(printed)
    if "decade" in tol:
        t = first_number(tol.replace("±", ""))
        gap = abs(math.log10(max(derived, 1e-300)) - math.log10(p))
        return ("within tolerance" if gap <= t else "not reproduced"), f"{derived:.3g} vs read {p:g} ({gap:.2f} decade)"
    if "%" in tol and tol.startswith("±"):
        t = first_number(tol.replace("±", "")) / 100
        rel = abs(derived - p) / p
        return ("within tolerance" if rel <= t else "not reproduced"), f"{derived:.4g} vs read {p:g} ({100 * rel:.1f}%)"
    t = first_number(tol.replace("±", ""))
    gap = abs(derived - p)
    return ("within tolerance" if gap <= t else "not reproduced"), f"{derived:.4f} vs read {p:g} (gap {gap:.4f})"


def run_tests():
    out = {}
    suite = unittest.defaultTestLoader.discover(os.path.join(HERE, "tests"), pattern="test_part4.py", top_level_dir=HERE)
    for group in suite:
        for case_group in group:
            for case in case_group:
                fam = type(case).__name__[:2]
                r = unittest.TestResult()
                case.run(r)
                ok = r.wasSuccessful()
                out[fam] = out.get(fam, True) and ok
    return out


def main():
    t0 = time.time()
    os.makedirs(os.path.join(HERE, "figures"), exist_ok=True)
    pre = json.load(open(os.path.join(HERE, "prereg.json")))
    R = {}

    # ---------------- Part 2 planner ----------------
    tab = PL.table()
    R["planner"] = {k: tab[k] for k in ("stop5", "bellman", "buyall")}
    R["planner"]["round0"] = [list(map(float, r)) for r in tab["round0"]]
    R["planner"]["continue_set"] = tab["continue_set"]
    Ls = np.arange(0, 501, 2.0)
    curves = {"L": Ls.tolist(), "bellman": [], "stop5": [], "buyall": []}
    for L in Ls:
        pl = PL.Planner(L, 1.0)
        curves["bellman"].append(pl.evaluate(pl.bellman_continues)[2])
    e5, e13 = tab["stop5"][1], tab["buyall"][1]
    curves["stop5"] = (5 + e5 * Ls).tolist()
    curves["buyall"] = (36 + e13 * Ls).tolist()
    R["planner"]["fig1_curves"] = curves
    R["planner"]["stop5_buyall_crossing_L"] = 31 / (e5 - e13)
    F.p2_fig1(os.path.join(HERE, "figures/p2_fig1_planner.png"), curves)
    F.p2_fig2(os.path.join(HERE, "figures/p2_fig2_competitiveness.png"))
    log("planner", {k: [round(float(x), 6) for x in R["planner"][k]] for k in ("stop5", "bellman", "buyall")})

    # ---------------- Part 2 heterogeneous ----------------
    het = H.run()
    R["hetero"] = het
    F.p2_fig3(os.path.join(HERE, "figures/p2_fig3_heterogeneous.png"), het)
    # diagnostic only (not pre-registered): a 10x larger run with a different seed
    big = H.monte_carlo(sizes=(5, 49), draws=2_000_000, seed=1)
    R["hetero"]["diagnostic_large_mc_seed1"] = {n: dict(v, draws=2_000_000) for n, v in big.items()}
    log("hetero p_H", het["p_high"])

    # ---------------- Part 2 homogeneous ladder ----------------
    mc1 = LD.mc_round_errors()
    rows = []
    for g in LD.GRID:
        w, p = LD.watcher(g), LD.perfect(g)
        rows.append(dict(gamma=float(g), noappeal=float(LD.round_errors(g)[0]), watcher_error=w["error"],
                         watcher_seats=w["seats"], perfect_error=p["error"], perfect_seats=p["seats"],
                         union=LD.union_benchmark(g)))
    mcpol = LD.mc_policies()
    mc0 = LD.mc_round0()
    R["ladder"] = dict(schedule=LD.SCHED, grid=rows, mc_round_errors={str(k): v for k, v in mc1.items()},
                       mc_policies=mcpol, mc_round0=mc0,
                       watcher_gamma_0_2=LD.watcher(0.2), plug_in_3_2=LD.plug_in_score(2))
    F.p2_figS1(os.path.join(HERE, "figures/p2_figS1_round_errors.png"), mc1)
    F.p2_figS2_S5(os.path.join(HERE, "figures/p2_figS2_end_to_end.png"), os.path.join(HERE, "figures/p2_figS5_cost.png"), rows, mcpol)
    F.p2_figS3(os.path.join(HERE, "figures/p2_figS3_flip.png"))
    F.p2_figS4(os.path.join(HERE, "figures/p2_figS4_round0.png"), mc0)
    F.p2_figS6(os.path.join(HERE, "figures/p2_figS6_margins.png"))

    # ---------------- Part 4 ----------------
    F.p4_fig1(os.path.join(HERE, "figures/p4_fig1_threshold_preemption.png"))
    F.p4_fig2(os.path.join(HERE, "figures/p4_fig2_bonds_capital.png"))
    tests = run_tests()
    R["part4_tests"] = tests
    log("part4 test families", tests)

    # ---------------- scoring ----------------
    def grid_at(gv):
        return min(rows, key=lambda r: abs(r["gamma"] - gv))

    het_by_n = {r["n"]: r for r in het["rows"]}
    matrix = []
    for t in pre["targets"]:
        i = t["id"]
        verdict, detail = None, ""
        try:
            if i.startswith("P2.T."):
                _, _, pol, q = i.split(".")
                v = R["planner"][pol][{"seats": 0, "error": 1, "objective": 2}[q]]
                verdict, detail = classify_numeric(t, v)
            elif i.startswith("P2.A8.stop") or i.startswith("P2.A8.cont"):
                k = int(i[-1])
                v = R["planner"]["round0"][k][1 if ".stop." in i else 2]
                verdict, detail = classify_numeric(t, v)
            elif i == "P2.A8.rule":
                ok = R["planner"]["continue_set"] == [2, 3]
                verdict, detail = ("reproduced exactly" if ok else "not reproduced"), f"continue set {R['planner']['continue_set']}"
            elif i.startswith("P2.F1R."):
                if i == "P2.F1R.cross":
                    verdict, detail = classify_numeric(t, R["planner"]["stop5_buyall_crossing_L"])
                else:
                    pol, L = i.split(".")[2], float(i.split(".L")[-1])
                    pl = PL.Planner(L, 1.0)
                    v = {"bellman": pl.evaluate(pl.bellman_continues)[2], "stop5": 5 + e5 * L, "buyall": 36 + e13 * L}[pol]
                    verdict, detail = classify_numeric(t, v)
            elif i == "P2.H.pH":
                verdict, detail = classify_numeric(t, het["p_high"])
            elif i.startswith("P2.F3L.exact") or i.startswith("P2.F3R.exact"):
                n = int(i.split(".n")[-1])
                v = het_by_n[n]["exact_error" if "F3L" in i else "exact_tail"]
                verdict, detail = classify_numeric(t, v)
            elif i == "P2.F3L.opt.n199":
                verdict, detail = classify_numeric(t, het_by_n[199]["optimized_bound"])
            elif i == "P2.F3L.coarse.n199":
                verdict, detail = classify_numeric(t, het_by_n[199]["coarse_bound"])
            elif i == "P2.F3.limit":
                verdict, detail = classify_numeric(t, 0.5 / H.DRAWS)
            elif i == "P2.F3R.zero":
                z = [het_by_n[n]["exact_tail"] for n in (191, 193, 199)]
                verdict, detail = ("reproduced exactly" if z == [0.0, 0.0, 0.0] else "not reproduced"), f"{z}"
            elif i == "P2.F3.MC":
                miss95, miss999, tot = [], [], 0
                for r in het["rows"]:
                    for ex, ci, ci9, lab in [(r["exact_error"], r["mc_error_ci95"], r["mc_error_ci999"], "error"),
                                             (r["exact_tail"], r["mc_tail_ci95"], r["mc_tail_ci999"], "tail")]:
                        tot += 1
                        if not ci[0] <= ex <= ci[1]:
                            miss95.append(f"{lab} n={r['n']}")
                            if not ci9[0] <= ex <= ci9[1]:
                                miss999.append(f"{lab} n={r['n']}")
                if not miss95:
                    verdict = "reproduced exactly"
                elif not miss999:
                    verdict = "within tolerance"
                else:
                    verdict = "not reproduced"
                detail = f"{tot - len(miss95)}/{tot} inside 95% (outside: {', '.join(miss95) or 'none'}; expected ≈{0.05 * tot:.1f} by chance); {tot - len(miss999)}/{tot} inside 99.9%"
            elif i.startswith("P2.S1.g"):
                g, r = i.split(".g")[1].split(".r")
                verdict, detail = classify_numeric(t, LD.round_errors(float(g))[int(r)])
            elif i == "P2.S1.MC":
                inside, inside9, tot = 0, 0, 0
                for g, counts in mc1.items():
                    eps = LD.round_errors(g)
                    for e, c in zip(eps, counts):
                        tot += 1
                        lo, hi = H.wilson(c, 400_000)
                        lo9, hi9 = H.wilson(c, 400_000, H.Z999)
                        inside += lo <= e <= hi
                        inside9 += lo9 <= e <= hi9
                ok = inside / tot >= 0.95 and inside9 == tot
                verdict = "within tolerance" if ok else "not reproduced"
                detail = f"{inside}/{tot} inside 95%, {inside9}/{tot} inside 99.9%"
            elif i.startswith("P2.S2."):
                if i == "P2.S2.text":
                    v = LD.watcher(0.2)["error"]
                    ok = 0.0195 <= v < 0.0205
                    verdict, detail = ("reproduced exactly" if ok else "not reproduced"), f"{100 * v:.3f}% (exact recursion)"
                else:
                    kind, gv = i.split(".")[2], float(i.split(".g")[-1])
                    r = grid_at(gv)
                    v = {"watcher": r["watcher_error"], "noappeal": r["noappeal"], "union": r["union"]}[kind]
                    verdict, detail = classify_numeric(t, v)
                    detail += f" at grid γ={r['gamma']:.4f}"
            elif i.startswith("P2.S5."):
                kind, gv = i.split(".")[2], float(i.split(".g")[-1])
                r = grid_at(gv)
                verdict, detail = classify_numeric(t, r["watcher_seats" if kind == "watcher" else "perfect_seats"])
                detail += f" at grid γ={r['gamma']:.4f}"
            elif i.startswith("P2.S3.plugin"):
                verdict, detail = classify_numeric(t, LD.plug_in_score(int(i[-1])))
            elif i.startswith("P2.S3.g"):
                g, k = i.split(".g")[1].split(".k")
                verdict, detail = classify_numeric(t, LD.flip_probability(float(g), int(k)))
            elif i == "P2.K17":
                v = LD.plug_in_score(2)
                ok = 0.295 <= v < 0.305
                verdict, detail = ("reproduced exactly" if ok else "not reproduced"), f"{100 * v:.2f}%"
            elif i == "P4.F2A.ladder":
                ok = G4.appeal_ladder() == t["printed"]
                verdict, detail = ("reproduced exactly" if ok else "not reproduced"), str(G4.appeal_ladder())
            elif i == "P4.F2A.ratio":
                verdict, detail = classify_numeric(t, 769 / 7)
            elif i == "P4.C3.threshold":
                v = G4.private_threshold()
                verdict, detail = ("reproduced exactly" if str(v) == "2/3" else "not reproduced"), str(v)
            elif i == "P4.C3.cost":
                from fractions import Fraction
                ok = all(G4.private_threshold(Fraction(3, 2), m, B) == Fraction(2, 3) + Fraction(2) * m / (3 * B)
                         for B in (1, 7, 25, 769) for m in (0, 1, Fraction(5, 2)))
                verdict, detail = ("reproduced exactly" if ok else "not reproduced"), "identity holds on 12 rational grid points"
            elif i == "P4.F1B.allsubmit":
                a = G4.entry_equilibrium(10, 1, 0.3, 0.03) == 1.0 and G4.entry_equilibrium(10, 1, 0.3, 0.0301) < 1
                verdict, detail = ("reproduced exactly" if a else "not reproduced"), "s/N = 0.03"
            elif i == "P4.F1B.nonesubmit":
                a = G4.entry_equilibrium(10, 1, 0.3, 1.3) == 0.0 and G4.entry_equilibrium(10, 1, 0.3, 1.2999) > 0
                verdict, detail = ("reproduced exactly" if a else "not reproduced"), "v + s = 1.3"
            elif i == "P4.F1B.fullredundant":
                v = G4.entry_outcomes(10, 1, 0.3, 0.01)["redundant"]
                verdict, detail = ("reproduced exactly" if v == 9 else "not reproduced"), f"{v}"
            elif i.startswith("P4.F1B."):
                _, _, kind, gs = i.split(".", 3)
                o = G4.entry_outcomes(10, 1.0, 0.3, float(gs[1:]))
                v = {"p": o["p"], "noappeal": o["no_appeal"], "redundantN": o["redundant_over_N"]}[kind]
                verdict, detail = classify_numeric(t, v)
            elif i == "P4.F2B.median":
                v = G4.availability(100, 1)
                verdict, detail = ("reproduced exactly" if v == 0.5 else "not reproduced"), f"{v}"
            elif i.startswith("P4.F2B."):
                _, _, Ns, Bs = i.split(".")
                verdict, detail = classify_numeric(t, G4.availability(float(Bs[1:]), int(Ns[1:])))
            elif i.startswith("P4.S2.test"):
                ok = tests.get(f"T{i[-1]}", False)
                verdict, detail = ("reproduced exactly" if ok else "not reproduced"), "passes" if ok else "FAILS"
        except Exception as ex:  # a scoring bug must surface, not hide
            verdict, detail = "not reproduced", f"scoring error: {ex!r}"
        if verdict is None:
            verdict, detail = "not reproduced", "no scorer"
        matrix.append(dict(id=i, claim=t["claim"], source=t["source"], printed=t["printed"], tolerance=t["tolerance"],
                           kind=t["kind"], verdict=verdict, detail=detail))
    R["matrix"] = matrix
    counts = {}
    for m in matrix:
        counts[m["verdict"]] = counts.get(m["verdict"], 0) + 1
    R["summary"] = counts
    runtime = round(time.time() - t0, 1)  # logged only, so results.json is byte-identical across runs
    json.dump(R, open(os.path.join(HERE, "results.json"), "w"), indent=1, default=float)
    with open(os.path.join(HERE, "RESULTS.md"), "w") as f:
        f.write("# Results matrix\n\nGenerated by `run_all.py`; every row is a target fixed in `prereg.json` before any code ran.\n\n")
        f.write("Summary: " + ", ".join(f"{v} {k}" for k, v in sorted(counts.items())) + f" (of {len(matrix)}).\n\n")
        f.write("| id | claim | source | printed / read | tolerance | verdict | derived |\n|---|---|---|---|---|---|---|\n")
        for m in matrix:
            pr = m["printed"] if not isinstance(m["printed"], list) else ", ".join(map(str, m["printed"]))
            f.write(f"| {m['id']} | {m['claim']} | {m['source']} | {pr} | {m['tolerance']} | {m['verdict']} | {m['detail']} |\n")
    log("summary", counts)
    print("runtime", runtime, "s")
    for m in matrix:
        if m["verdict"] != "reproduced exactly":
            log(f"  {m['id']}: {m['verdict']} — {m['detail']}")
    open(os.path.join(HERE, "run_log.txt"), "w").write("\n".join(LOG) + "\n")


if __name__ == "__main__":
    main()
