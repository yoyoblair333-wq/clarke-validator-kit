"""Re-derive the selection-fairness numbers in README.md from data/validators.json.

validators.json rows: [name, stake_GEN, stake_share_pct, seats, expected_seats_linear,
leader_count, expected_leads_linear, timeouts, not_voted, disagree].
Usage: python3 analyze.py   (needs scipy)
"""
import json, math, random
from scipy.stats import chi2

rows = json.load(open("data/validators.json"))
act = [r for r in rows if r[3] > 0]
SEATS = sum(r[3] for r in act)
LEADS = sum(r[5] for r in act)
DF = len(act) - 1


def chi(obs, weights, total):
    W = sum(weights)
    return sum((o - total * w / W) ** 2 / (total * w / W) for o, w in zip(obs, weights))


def without_replacement(weights, txs=238, k=5, trials=4000, seed=1):
    rnd = random.Random(seed)
    cnt = [0] * len(weights)
    for _ in range(trials):
        idx, ww = list(range(len(weights))), list(weights)
        for _ in range(k):
            i = rnd.choices(range(len(idx)), weights=ww)[0]
            cnt[idx.pop(i)] += 1
            ww.pop(i)
    return [c / trials * txs for c in cnt]


stake = [r[1] for r in act]
models = {"linear": stake, "sqrt": [math.sqrt(s) for s in stake], "equal": [1] * len(stake)}
for name, w in models.items():
    cs, cl = chi([r[3] for r in act], w, SEATS), chi([r[5] for r in act], w, LEADS)
    print(f"{name:7s} seats chi2={cs:6.1f} p={chi2.sf(cs, DF):.4f}   leaders chi2={cl:6.1f} p={chi2.sf(cl, DF):.4f}")
for name in ("linear", "sqrt"):
    E = without_replacement(models[name])
    c = sum((r[3] - e) ** 2 / e for r, e in zip(act, E))
    print(f"{name} (5 seats drawn without replacement) chi2={c:.1f} p={chi2.sf(c, DF):.3f}")
