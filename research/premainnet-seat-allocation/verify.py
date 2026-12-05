"""Independent check of data/results.json. Imports nothing from seats/.

Re-derives from the seed spec in prereg.json and from first principles:
  1. baseline stake draws, the one-wallet and free-split leaderboards (heap-based
     D'Hondt instead of cutoff bisection), the per-entity cap, top-10 share,
     Nakamoto coefficient, Gini (mean-absolute-difference form)
  2. every committee probability, with exact integer combinatorics (math.comb, Fraction)
  3. the uniform-lottery split ratio (exact), the accrual arithmetic, the late-entry arithmetic
  4. the proportional-lottery split effect, by a different sampler (numpy successive draws)
Writes data/verify_report.json; exits non-zero on any mismatch.
"""
import heapq
import json
import math
import os
import sys
from fractions import Fraction

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
P = json.load(open(os.path.join(HERE, "prereg.json")))
RES = json.load(open(os.path.join(HERE, "data", "results.json")))
T = P["assumptions"]["days_T"]
checks = []


def check(name, ok, detail):
    checks.append({"check": name, "ok": bool(ok), "detail": detail})
    print(("PASS " if ok else "FAIL ") + name + "  " + str(detail))


# ---------------------------------------------------------------- 1. allocations
def dhondt(points, seats, cap):
    heap = [(-p, i, 1) for i, p in enumerate(points)]
    heapq.heapify(heap)
    got = [0] * len(points)
    for _ in range(seats):
        negq, i, d = heapq.heappop(heap)
        got[i] += 1
        if got[i] < cap:
            heapq.heappush(heap, (-points[i] / (d + 1), i, d + 1))
    return got


def gini_mad(v):
    v = [x for x in v if x > 0]
    n = len(v)
    if n == 0:
        return 0.0
    mu = sum(v) / n
    s = np.sort(np.array(v, float))
    # sum_{i,j} |xi - xj| = 2 * sum_i (2i - n - 1) x_(i)
    mad = 2.0 * float(((2 * np.arange(1, n + 1) - n - 1) * s).sum())
    return mad / (2.0 * n * n * mu)


def nakamoto(v, frac):
    tot = sum(v)
    acc = 0
    for j, x in enumerate(sorted(v, reverse=True), 1):
        acc += x
        if acc > frac * tot:
            return j
    return len(v)


base = RES["summary"]["pareto_a1.3_N50000"]["config"]
S = base["S"]
per = RES["baseline_per_replicate"]
n_check = 20
for r in range(n_check):
    rng = np.random.default_rng([P["seed_root"], base["index"], r])
    x = base["x_min"] * (1.0 + rng.pareto(base["alpha"], base["N"]))
    pts = (x * T).tolist()
    top = sorted(x, reverse=True)
    if abs(sum(top[:10]) / sum(x) - per["stake_top10_share"][r]) > 1e-12:
        check(f"stake draw r{r}", False, "stake draw differs")
    for rule, cap in (("R1h", 1), ("R1s", S), ("R4cap3", 3)):
        alloc = dhondt(pts, S, cap)
        t10 = sum(sorted(alloc, reverse=True)[:10]) / S
        nk = nakamoto(alloc, 1 / 3)
        g = gini_mad(alloc)
        ok = (abs(t10 - per[rule]["top10_share"][r]) < 1e-12 and nk == per[rule]["nakamoto_third"][r]
              and abs(g - per[rule]["gini_holders"][r]) < 1e-9)
        if not ok:
            check(f"{rule} r{r}", False, {"top10": [t10, per[rule]["top10_share"][r]], "nak": [nk, per[rule]["nakamoto_third"][r]],
                                          "gini": [g, per[rule]["gini_holders"][r]]})
check("baseline allocations (R1h, R1s, R4cap3) for replicates 0-19 match", all(c["ok"] for c in checks) or not checks,
      f"{n_check} replicates x 3 rules, heap D'Hondt vs cutoff bisection")


# ------------------------------------------------------- 2. committee probabilities
def p_maj(N, m, n):
    need = n // 2 + 1
    tot = Fraction(0)
    for k in range(need, min(n, m) + 1):
        tot += Fraction(math.comb(m, k) * math.comb(N - m, n - k), math.comb(N, n))
    return tot


def p_maj_then(N, m, a=5, b=7):
    tot = Fraction(0)
    for k in range(a // 2 + 1, min(a, m) + 1):
        p1 = Fraction(math.comb(m, k) * math.comb(N - m, a - k), math.comb(N, a))
        if p1 == 0:
            continue
        tot += p1 * p_maj(N - a, m - k, b)
    return tot


ok = True
for rule in ("R1s", "R1h", "R4cap3"):
    seats10 = [round(s * S) for s in per[rule]["top10_share"]]
    meds = float(np.median([float(p_maj(S, m, 5)) for m in seats10]))
    got = RES["summary"]["pareto_a1.3_N50000"][rule]["p_maj5_top10"]["median"]
    ok &= abs(meds - got) < 1e-12
check("p(top-10 coalition holds 3 of 5) medians, exact rational", ok, "R1s/R1h/R4cap3 baseline")

ok = True
for row in RES["attacker"]:
    for rule, v in row.items():
        if rule == "stake_fraction":
            continue
        m = v["seats_median"]
        ok &= abs(float(p_maj(S, m, 5)) - v["p_maj5"]) < 1e-12
        ok &= abs(float(p_maj_then(S, m)) - v["p_maj5then7"]) < 1e-12
check("attacker committee probabilities (5, and 5 then 7)", ok, f"{len(RES['attacker'])} stake fractions x 4 rules")

# ------------------------------------------------------- 3. exact arithmetic
m = S - base["A"]
ok = True
for u in RES["split_controls"]["uniform"]:
    n = u["other_wallets"]

    def p_any(k):
        # 1 - C(n, m) / C(n + k, m) computed as a product
        q = Fraction(1)
        for j in range(k):
            q *= Fraction(n - m + 1 + j, n + 1 + j)
        return 1 - q
    r = float(p_any(10) / p_any(1))
    ok &= abs(r - u["ratio"]) < 1e-9
check("uniform-lottery split ratio (k = 10), exact", ok, [round(u["ratio"], 4) for u in RES["split_controls"]["uniform"]])

acc = RES["accrual"]
flash = {"continuous": 1 / 24, "snapshot": 1.0, "daily_min": 0.0}
ok = all(abs(acc["flash_1h_points"][k] - v) < 1e-12 for k, v in flash.items())
ok &= abs(acc["flash_efficiency_vs_continuous"]["snapshot"] - 24.0) < 1e-12
ok &= all(abs(l["gen_days"] - 1.0e6) < 1e-6 for l in acc["late_entry_continuous"])
check("accrual: 1-hour deposit across the daily read; late entry GEN-days", ok,
      {"snapshot_efficiency": acc["flash_efficiency_vs_continuous"]["snapshot"]})

W = RES["fairness"]["median_pool_points"]
ok = all(abs(-math.log(1 - p) * W / (T * m) - RES["fairness"]["naive_proportional"][f"gen_for_{int(p*100)}pct_naive"]) < 1e-6
         for p in (0.01, 0.10, 0.50))
check("fairness naive stake-for-odds formula", ok, "")

# ------------------------------------------- 4. proportional lottery, different sampler
rng = np.random.default_rng([P["seed_root"], 7777])
rng0 = np.random.default_rng([P["seed_root"], base["index"], 0])
x = base["x_min"] * (1.0 + rng0.pareto(base["alpha"], base["N"]))
pts = x * T
share = 1e-3
hp = share * pts.sum()
draws = 400
res = {}
for k in (1, 10):
    w = np.concatenate([pts, np.full(k, hp / k)])
    p = w / w.sum()
    seats = []
    for _ in range(draws):
        won = rng.choice(w.size, size=m, replace=False, p=p)
        seats.append(int((won >= pts.size).sum()))
    res[k] = float(np.mean(seats))
ratio = res[10] / res[1]
lin = [r for r in RES["split_controls"]["linear"] if r["holder_points_share"] == share][0]
ok = abs(ratio - lin["ratio"]) < 0.08
check("proportional lottery split gain at 0.1% of points, independent sampler", ok,
      {"independent": round(ratio, 3), "results": round(lin["ratio"], 3), "draws_per_arm": draws})

json.dump({"checks": checks, "all_ok": all(c["ok"] for c in checks)}, open(os.path.join(HERE, "data", "verify_report.json"), "w"), indent=1)
sys.exit(0 if all(c["ok"] for c in checks) else 1)
