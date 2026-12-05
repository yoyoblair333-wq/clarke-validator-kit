"""Calibration gate (PREREG section 6). Writes results/calibration.json; exits 1 if it fails."""
import json
import os
import sys
from math import comb, sqrt

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import model  # noqa: E402

KIT = os.path.abspath(os.path.join(model.ROOT, "..", ".."))
sys.path.insert(0, os.path.join(KIT, "research", "parts-2-4-companion"))
from companion import part4_games as p4  # noqa: E402  (cited clean-room closed forms)

Z95, Z999 = 1.959963984540054, 3.290526731491926
out = {"G1": {}, "G2": {}, "G3": {"checks": []}, "G4": {}}

# G1: Theorem D.2 at Figure 1 parameters vs companion, plus printed boundaries
N, v, s = 10, 1.0, 0.3
gs = [i * 0.01 for i in range(141)]


def d2_exact(N, v, s, g):
    """Our own Theorem D.2 solver (independent of the companion)."""
    def D(p):
        r = 1.0 if p == 0 else (1 - (1 - p) ** N) / (N * p)
        return v * (1 - p) ** (N - 1) - g + s * r
    if g >= v + s:
        p = 0.0
    elif g <= s / N:
        p = 1.0
    else:
        lo, hi = 0.0, 1.0
        for _ in range(200):
            mid = (lo + hi) / 2
            lo, hi = (mid, hi) if D(mid) > 0 else (lo, mid)
        p = (lo + hi) / 2
    none = (1 - p) ** N
    return p, none, N * p - (1 - none)


maxdiff = 0.0
for g in gs:
    ours = d2_exact(N, v, s, g)
    ref = p4.entry_outcomes(N, v, s, g)
    maxdiff = max(maxdiff, abs(ours[0] - ref["p"]), abs(ours[1] - ref["no_appeal"]),
                  abs(ours[2] - ref["redundant"]))
b_none = all(d2_exact(N, v, s, g)[0] == 0.0 for g in gs if g >= 1.3 - 1e-12)
b_full = all(d2_exact(N, v, s, g)[0] == 1.0 and abs(d2_exact(N, v, s, g)[2] - 9) < 1e-12
             for g in gs if g <= 0.03 + 1e-12)
# brute-force definition check
bf = max(abs(p4.entry_advantage(p, N, v, s, g) - p4.entry_advantage_bruteforce(p, N, v, s, g))
         for p in (0.1, 0.3, 0.7) for g in (0.1, 0.5, 1.0))
out["G1"] = dict(points=len(gs), max_abs_diff_vs_companion=maxdiff, no_entry_g_ge_1_3=b_none,
                 full_entry_9_redundant_g_le_0_03=b_full, definition_bruteforce_diff=bf,
                 passed=maxdiff < 1e-9 and b_none and b_full and bf < 1e-12)

# G2: heterogeneous solver with point-mass types
M = 1000
vv, ss, ff = np.full(M, v), np.full(M, s), np.ones(M, bool)
m2 = 0.0
for g in gs:
    if g in (0.0,):
        pass
    roots = model.equilibria(vv, ss, ff, g, N)
    ref = d2_exact(N, v, s, g)[0]
    # point-mass types make P(submit|p) a step; the fixed point is where D crosses 0
    m2 = max(m2, abs(min(roots) - ref))
out["G2"] = dict(max_abs_diff=m2, passed=m2 < 1e-6)

# G3: Monte Carlo checks
rng = np.random.default_rng(model.cell_seed("calibration"))
n = 40000


def check(name, est, se, target):
    inside95 = abs(est - target) <= Z95 * se + 1e-12
    inside999 = abs(est - target) <= Z999 * se + 1e-12
    out["G3"]["checks"].append(dict(name=name, estimate=est, target=target, se=se,
                                    in95=bool(inside95), in999=bool(inside999)))


for g in (0.05, 0.1, 0.2, 0.4, 0.6, 0.8, 1.0, 1.2):
    p, none, red = d2_exact(N, v, s, g)
    sub = rng.random((n, N)) < p
    k = sub.sum(1)
    est_none = float(np.mean(k == 0))
    check(f"fig1_noappeal_g{g}", est_none, sqrt(max(none * (1 - none), 1e-12) / n), none)
    r = np.maximum(k - 1, 0)
    check(f"fig1_redundant_g{g}", float(r.mean()), float(r.std(ddof=1)) / sqrt(n) + 1e-12, red)
for Nn in (1, 5, 20):
    for B in (7, 25, 97, 385, 769):
        K = np.exp(np.log(100) + rng.standard_normal((n, Nn)))
        est = float(np.mean((K >= B).any(1)))
        tgt = p4.availability(B, Nn, 100.0, 1.0)
        check(f"fig2_A_N{Nn}_B{B}", est, sqrt(max(tgt * (1 - tgt), 1e-12) / n), tgt)
for Nn in (2, 5, 10):
    u = rng.random(n)
    bids = u ** (Nn - 1)  # inverse of F(b) = b^{1/(N-1)}, s = 1
    check(f"D3_mean_spend_N{Nn}", float(bids.mean()), float(bids.std(ddof=1)) / sqrt(n), 1 / Nn)
c = out["G3"]["checks"]
f95 = sum(x["in95"] for x in c) / len(c)
out["G3"].update(n_checks=len(c), share_in95=f95, all_in999=all(x["in999"] for x in c),
                 passed=f95 >= 0.90 and all(x["in999"] for x in c))

# G4: printed numbers
lad = model.RUNGS[:8]
out["G4"] = dict(
    ladder=lad, ladder_matches=lad == list(p4.LADDER) == [7, 13, 25, 49, 97, 193, 385, 769],
    ratio_769_7=769 / 7, ratio_about_110=round(769 / 7) == 110,
    A_at_median={Nn: p4.availability(100, Nn) for Nn in (1, 5, 20)},
    A_at_median_ok=all(abs(p4.availability(100, Nn) - (1 - 0.5 ** Nn)) < 1e-12 for Nn in (1, 5, 20)),
    threshold_zeta_half=str(p4.private_threshold()),
    threshold_ok=str(p4.private_threshold()) == "2/3",
    cross_ref="docs/should-i-appeal (commit fbcf156) for the break-even rule",
)
out["G4"]["passed"] = out["G4"]["ladder_matches"] and out["G4"]["ratio_about_110"] and \
    out["G4"]["A_at_median_ok"] and out["G4"]["threshold_ok"]
out["passed"] = all(out[x]["passed"] for x in ("G1", "G2", "G3", "G4"))
json.dump(out, open(os.path.join(model.ROOT, "results/calibration.json"), "w"), indent=1, default=lambda o: o.item())
print({x: out[x]["passed"] for x in ("G1", "G2", "G3", "G4")}, "share95", f95, "maxdiff", maxdiff, m2)
sys.exit(0 if out["passed"] else 1)
