"""Fit the validator-selection exponent on Bradbury from full-history seat counts.
Model: each proposal seats 5 distinct validators drawn without replacement with weight stake**beta.
Expected seats are simulated; fit = Pearson chi-square. Also tests leader and activator rules.
Usage: python3 fit.py   (needs numpy, scipy)"""
import json, numpy as np
from scipy.stats import chi2
d = json.load(open("data/bradbury_stable.json"))
rows = [r for r in d["rows"] if r[1] >= 100000]          # validators present for the whole window
stake = np.array([r[1] for r in rows], float); seats = np.array([r[2] for r in rows], float)
lead = np.array([r[3] for r in rows], float); act = np.array([r[4] for r in rows], float)
rng = np.random.default_rng(7); n = len(rows); df = n - 1

def expected(beta, trials=60000):
    w = stake ** beta; p = w / w.sum(); cnt = np.zeros(n); lcnt = {"lin": np.zeros(n), "w": np.zeros(n), "uni": np.zeros(n)}
    for _ in range(trials):
        c = rng.choice(n, 5, replace=False, p=p); cnt[c] += 1
        lcnt["uni"][rng.choice(c)] += 1
        lcnt["w"][rng.choice(c, p=w[c] / w[c].sum())] += 1
        lcnt["lin"][rng.choice(c, p=stake[c] / stake[c].sum())] += 1
    return cnt / cnt.sum(), {k: v / v.sum() for k, v in lcnt.items()}

def chi(obs, share):
    e = share * obs.sum(); return float(((obs - e) ** 2 / e).sum())

print(f"validators={n} seats={int(seats.sum())} leaders={int(lead.sum())} activations={int(act.sum())}")
best = None
for beta in [0.3, 0.4, 0.45, 0.5, 0.55, 0.6, 0.65, 0.7, 0.8, 1.0]:
    s, l = expected(beta); c = chi(seats, s)
    print(f"beta={beta:4.2f} seats chi2={c:7.1f} p={chi2.sf(c, df):.4f}")
    if best is None or c < best[1]: best = (beta, c, l)
print("best beta", best[0])
s, l = expected(0.5)
for k, name in [("uni", "leader uniform within committee"), ("w", "leader ~ stake^0.5 within committee"), ("lin", "leader ~ stake within committee")]:
    c = chi(lead, l[k]); print(f"{name:38s} chi2={c:6.1f} p={chi2.sf(c, df):.4f}")
c = chi(act, np.ones(n) / n); print(f"activator uniform                      chi2={c:6.1f} p={chi2.sf(c, df):.4f}")
w = stake ** 0.5; c = chi(act, w / w.sum()); print(f"activator ~ stake^0.5                  chi2={c:6.1f} p={chi2.sf(c, df):.4f}")
