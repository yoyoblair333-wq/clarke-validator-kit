"""Do validators differ in how often they disagree on contested rounds? Chi-square test of homogeneity.
Usage: python3 analyze.py (scipy)"""
import json
from scipy.stats import chi2_contingency
d = json.load(open("data/contested.json"))
for net, minn in (("bradbury", 9), ("d3", 40)):
    rows = [r for r in d[net] if r[1] >= minn]
    tab = [[r[2], r[1] - r[2]] for r in rows]
    c, p, df, _ = chi2_contingency(tab)
    rates = sorted((r[2] / r[1], r[0], r[1]) for r in rows)
    tot = sum(r[1] for r in rows); dis = sum(r[2] for r in rows)
    print(f"{net}: validators={len(rows)} votes={tot} disagree share={dis/tot:.3f} chi2={c:.1f} df={df} p={p:.2e}")
    print("  least strict:", [(n, f"{x:.2f}", k) for x, n, k in rates[:3]]); print("  most strict:", [(n, f"{x:.2f}", k) for x, n, k in rates[-3:]])
