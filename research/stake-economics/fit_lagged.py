"""Fit Bradbury's selection rule with reconstructed per-epoch stakes.
Model: in epoch e, each proposal seats 5 distinct validators, weight = stake[e - lag] ** beta.
Scans lag in {0,1,2} epochs and beta; reports Pearson chi-square summed over epochs 5-9.
Usage: python3 fit_lagged.py  (numpy, scipy)"""
import json, numpy as np
from scipy.stats import chi2
d = json.load(open("data/bradbury_epochs.json")); rows = d["rows"]; ep = d["epochs"]
rng = np.random.default_rng(11)

def inclusion(w, trials=20000):
    p = w / w.sum(); n = len(w); cnt = np.zeros(n)
    for _ in range(trials): cnt[rng.choice(n, 5, replace=False, p=p)] += 1
    return cnt / cnt.sum()

def score(lag, beta, verbose=False):
    tot = 0.0; dof = 0
    for i in range(2, 7):                                   # epochs 5..9 (full epochs)
        sel = [r for r in rows if r[2][i] >= 15 and r[1][i - lag] >= 40000]
        s = np.array([r[1][i - lag] for r in sel], float); obs = np.array([r[2][i] for r in sel], float)
        e = inclusion(s ** beta) * obs.sum(); c = float(((obs - e) ** 2 / e).sum()); tot += c; dof += len(sel) - 1
    return tot, dof

best = None
for lag in (0, 1, 2):
    for beta in (0.3, 0.4, 0.5, 0.6, 0.7, 1.0):
        c, dof = score(lag, beta); p = chi2.sf(c, dof)
        print(f"lag={lag} beta={beta:.1f} chi2={c:8.1f} df={dof} p={p:.4f}")
        if best is None or c < best[0]: best = (c, lag, beta, dof)
print("best:", best)
