#!/usr/bin/env python3
"""Exact panel error and the Part 2 bounds for one pool and one agreement profile.

  python3 size_committee.py --pool CS --pbar 0.7 --shape LIN-A [--delta 0.01]
  python3 size_committee.py --pool CS --p-file my_p.csv     # one p_i per line, weight-ascending order

Prints, for every odd n < N: the exact error (uniform DP for CG, successive-PPSWOR quadrature
otherwise), C4opt, C6opt and NU, and the smallest n whose exact error / bound is <= delta.
numpy + scipy; offline."""
import argparse

import numpy as np

import fpb

ap = argparse.ArgumentParser()
ap.add_argument("--snapshot", default="data/inputs/validators_block811932.csv")
ap.add_argument("--pool", default="CS", choices=["CG", "CS", "BR", "CA"])
ap.add_argument("--pbar", type=float, default=0.7)
ap.add_argument("--shape", default="LIN-A", choices=list(fpb.SHAPES))
ap.add_argument("--p-file")
ap.add_argument("--delta", type=float, default=0.01)
a = ap.parse_args()

pool = fpb.load_pools(a.snapshot)[a.pool]
N, w, alpha = pool["N"], pool["w"], pool["alpha"]
p = [float(x) for x in open(a.p_file).read().split()] if a.p_file else fpb.profile(a.shape, a.pbar, N)
assert len(p) == N, f"need {N} values"
pa = np.array(p)
gamma, Delta = pa.mean() - 0.5, pa.max() - pa.min()
if pool["design"] == "uniform":
    ex, pi = fpb.exact_uniform_all(p), None
else:
    ex, _ = fpb.exact_ppswor_all(w, p)
    pi = fpb.inclusion_probs(w)
print(f"pool {a.pool}: N={N}, alpha={alpha:.4f}, design={pool['design']}, mean p={pa.mean():.4f}, Delta={Delta:.3f}")
print(f"{'n':>3} {'exact':>11} {'C4opt':>9} {'C6opt':>9} {'NU':>9}")
first = {}
for n in range(3, N, 2):
    gw = float(pi[:, n] @ pa) / n - 0.5 if pi is not None else gamma
    row = dict(exact=ex[n], C4opt=min(1, fpb.c4_opt(n, N, gamma)))
    if pi is not None:
        c6 = fpb.c6_opt(n, N, alpha, Delta, gw)
        row["C6opt"] = None if c6 is None else min(1, c6)
        row["NU"] = min(1, fpb.nu_bound(n, N, alpha, gamma))
    for k, v in row.items():
        if v is not None and v <= a.delta and k not in first:
            first[k] = n
    f = lambda k: "-" if row.get(k) is None else f"{row[k]:.3g}"
    print(f"{n:>3} {ex[n]:>11.4g} {f('C4opt'):>9} {f('C6opt'):>9} {f('NU'):>9}")
print(f"smallest odd n with value <= {a.delta}: " + ", ".join(f"{k} {v}" for k, v in first.items()) if first else "none below N")
print("C4opt is a theorem only for the uniform design (CG); on weighted pools use NU (or C6opt).")
