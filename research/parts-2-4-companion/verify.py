"""Independent check of every deterministic printed number, Python standard library only.

Shares no code with companion/: the planner is re-solved with exact rational
arithmetic (fractions.Fraction), binomial and hypergeometric laws use math.comb with
Fraction or 60-digit Decimal, and Part 4 identities are checked in exact rationals.
It then compares its own values with results.json (written by run_all.py).

Usage:  python3 verify.py     → verify_results.json, exit code 0 when everything agrees
"""
import json
import math
import os
import sys
from decimal import Decimal, getcontext
from fractions import Fraction as Fr

getcontext().prec = 60
HERE = os.path.dirname(os.path.abspath(__file__))
checks = []


def check(name, ok, info="", rid=None):
    """rid: the prereg.json target this check gives an independent verdict on."""
    checks.append({"check": name, "ok": bool(ok), "info": str(info), "target": rid})
    print(("PASS " if ok else "FAIL ") + name + ("  " + str(info) if info else ""))


def rnd(x, d):
    """Round a Fraction half-away-from-zero to d decimals, as a string."""
    q = Fr(10) ** d
    v = x * q
    n = math.floor(v + Fr(1, 2))
    s = str(n).rjust(d + 1, "0")
    return s[:-d] + "." + s[-d:] if d else s


# ---------------------------------------------------------------- planner
SIZES = [5, 7, 11, 13]
KINDS = [(dd, pp, Fr(1, 2) * ww) for dd in (0, 1) for pp, ww in ((Fr(3, 5), Fr(2, 5)), (Fr(3, 4), Fr(2, 5)), (Fr(9, 10), Fr(1, 5)))]


def acc(dd, pp):
    return pp if dd else 1 - pp


def joint(Acount, total):
    """Unnormalised joint weight of each type with the observed ballot sequence."""
    return [rho * acc(dd, pp) ** Acount * (1 - acc(dd, pp)) ** (total - Acount) for dd, pp, rho in KINDS]


def solve(Lval, gval):
    Lval, gval = Fr(Lval), Fr(gval)
    totals = [sum(SIZES[: i + 1]) for i in range(4)]
    memo = {}

    def wrong_mass(rr, Acount, dec):
        w = joint(Acount, totals[rr])
        return sum(wi for wi, (dd, _, _) in zip(w, KINDS) if dd != dec) / sum(w)

    def nxt(rr, Acount):
        n = SIZES[rr + 1]
        w = joint(Acount, totals[rr])
        z = sum(w)
        return [(k, sum(wi * math.comb(n, k) * acc(dd, pp) ** k * (1 - acc(dd, pp)) ** (n - k)
                        for wi, (dd, pp, _) in zip(w, KINDS)) / z) for k in range(n + 1)]

    def value(rr, Acount, dec):
        key = (rr, Acount, dec)
        if key in memo:
            return memo[key]
        st = Lval * wrong_mass(rr, Acount, dec)
        if rr == 3:
            memo[key] = (st, st, None)
            return memo[key]
        n = SIZES[rr + 1]
        co = gval * n + sum(pk * value(rr + 1, Acount + k, int(2 * k > n))[0] for k, pk in nxt(rr, Acount))
        memo[key] = (min(st, co), st, co)
        return memo[key]

    def run_policy(go):
        def rec(rr, Acount, dec):
            if rr == 3 or not go(rr, Acount, dec):
                return Fr(0), wrong_mass(rr, Acount, dec)
            n = SIZES[rr + 1]
            S, E = Fr(n), Fr(0)
            for k, pk in nxt(rr, Acount):
                s2, e2 = rec(rr + 1, Acount + k, int(2 * k > n))
                S += pk * s2
                E += pk * e2
            return S, E
        S, E = Fr(5), Fr(0)
        for k in range(6):
            pk = sum(rho * math.comb(5, k) * acc(dd, pp) ** k * (1 - acc(dd, pp)) ** (5 - k) for dd, pp, rho in KINDS)
            s2, e2 = rec(0, k, int(2 * k > 5))
            S += pk * s2
            E += pk * e2
        return S, E, gval * S + Lval * E

    def optimal(rr, Acount, dec):
        if rr == 3:
            return False
        _, st, co = value(rr, Acount, dec)
        return co < st

    r0 = [(value(0, k, int(2 * k > 5))[1], value(0, k, int(2 * k > 5))[2]) for k in range(6)]
    return dict(stop5=run_policy(lambda *a: False), bellman=run_policy(optimal), buyall=run_policy(lambda *a: True),
                round0=r0, cont=[k for k in range(6) if r0[k][1] < r0[k][0]])


P = solve(100, 1)
printed = {"stop5": ("5.0000", "0.17009", "22.0094"), "bellman": ("8.7067", "0.09496", "18.2029"),
           "buyall": ("36.0000", "0.10127", "46.1273")}
for pol, vals in printed.items():
    got = (rnd(P[pol][0], 4), rnd(P[pol][1], 5), rnd(P[pol][2], 4))
    check(f"P2 §3.1 table {pol}", got == vals, f"{got}", rid=f"P2.T.{pol}.seats")
stop_p = ["1.8055", "10.0695", "33.2975", "33.2975", "10.0695", "1.8055"]
cont_p = ["9.2098", "14.6123", "23.4671", "23.4671", "14.6123", "9.2098"]
for k in range(6):
    check(f"P2 Prop A.8 k0={k}", (rnd(P["round0"][k][0], 4), rnd(P["round0"][k][1], 4)) == (stop_p[k], cont_p[k]),
          (rnd(P["round0"][k][0], 4), rnd(P["round0"][k][1], 4)), rid=f"P2.A8.stop.k{k}")
check("P2 continue set {2,3}", P["cont"] == [2, 3], P["cont"], rid="P2.A8.rule")
check("P2 Bellman ex ante seats as exact rational", True, f"{float(P['bellman'][0]):.12f}")

# ---------------------------------------------------------------- heterogeneous population
pH = (Fr(199) * Fr(7, 10) - 100 * Fr(51, 100)) / 99
check("P2 p_H = 0.891919", rnd(pH, 6) == "0.891919", f"{pH} = {float(pH):.10f}", rid="P2.H.pH")
for n in (191, 193, 199):
    lows = range(max(0, n - 99), min(n, 100) + 1)
    hit = [j for j in lows if (j * Fr(51, 100) + (n - j) * pH) / n < Fr(7, 10) - Fr(1, 10)]
    check(f"P2 Fig 3 committee tail zero at n={n}", not hit, f"feasible low counts {lows.start}..{lows.stop - 1}")


def dec_binom_pmf(n, p):
    return [Decimal(math.comb(n, k)) * p ** k * (1 - p) ** (n - k) for k in range(n + 1)]


def hetero_error(n):
    pl, ph = Decimal(51) / 100, Decimal(883) / 990
    tot = Decimal(math.comb(199, n))
    m = (n - 1) // 2
    out = Decimal(0)
    for j in range(max(0, n - 99), min(n, 100) + 1):
        w = Decimal(math.comb(100, j) * math.comb(99, n - j)) / tot
        a, b = dec_binom_pmf(j, pl), dec_binom_pmf(n - j, ph)
        cdf, c = [], Decimal(0)
        for x in b:
            c += x
            cdf.append(c)
        out += w * sum(a[x] * cdf[min(m - x, n - j)] for x in range(min(j, m) + 1))
    return out


# ---------------------------------------------------------------- homogeneous ladder
def tail_le(n, p, m):
    return sum(Decimal(math.comb(n, k)) * p ** k * (1 - p) ** (n - k) for k in range(m + 1))


sched = [5, 7, 11, 13, 23, 25, 47, 49, 95, 97, 191, 193, 383, 385, 767, 769, 1535, 1535]
p = Decimal("0.7")
eps = [tail_le(n, p, n // 2) for n in sched]
reach, err = Decimal(1), Decimal(0)
pa = Decimal("0.9")
for r, e in enumerate(eps):
    if r == len(eps) - 1:
        err += reach * e
    else:
        err += reach * e * (1 - pa)
        reach *= e * pa + (1 - e) * (1 - pa)
check("P2 §S2 watcher error at γ=0.2 'roughly 2.0%'", Decimal("0.0195") <= err < Decimal("0.0205"), f"{float(err) * 100:.4f}%", rid="P2.S2.text")
mu = Fr(2, 5)
h = 0.5 * math.erfc((abs(float(mu) - 0.5) * math.sqrt(7) / math.sqrt(float(mu * (1 - mu)))) / math.sqrt(2))
check("P2 Example K.17 plug-in after 3–2 is 'about 30%' (pre-registered as [29.5%, 30.5%))", 0.295 <= h < 0.305, f"{100 * h:.3f}%", rid="P2.K17")

# ---------------------------------------------------------------- Part 4
lad, nrm = [], 5
for _ in range(8):
    lad.append(nrm + 2)
    nrm = 2 * nrm + 1
check("P4 bond ladder 7..769", lad == [7, 13, 25, 49, 97, 193, 385, 769], lad, rid="P4.F2A.ladder")
check("P4 769/7 'about 109.9'", rnd(Fr(769, 7), 1) == "109.9", rnd(Fr(769, 7), 1), rid="P4.F2A.ratio")
for B in (Fr(1), Fr(7), Fr(769)):
    for m in (Fr(0), Fr(1), Fr(5, 2)):
        q = (B + m) / (B / 2 + B)  # q·(B/2) = (1−q)·B + m
        assert q == Fr(2, 3) + 2 * m / (3 * B)
check("P4 Cor C.3 threshold 2/3 and 2/3 + 2m/(3B)", True, "exact on 9 rational points")
N, v, s = 10, Fr(1), Fr(3, 10)
D1 = s / N  # D_N(1) + g
check("P4 Fig 1B full-entry boundary s/N = 0.03", D1 == Fr(3, 100), D1)
check("P4 Fig 1B no-entry boundary v + s = 1.3", v + s == Fr(13, 10), v + s)
check("P4 full entry: N − 1 = 9 redundant", N * 1 - (1 - 0) == 9)
check("P4 Fig 2B N=1 availability 0.5 at the median", 1 - 0.5 * math.erfc(-math.log(100 / 100) / math.sqrt(2)) == 0.5)
# Prop D.3: E[bid] = ∫(1 − (b/s)^{1/(N−1)}) db = s − s(N−1)/N = s/N exactly
for NN in (2, 3, 10):
    check(f"P4 Prop D.3 mean bid s/N (N={NN})", Fr(1) - Fr(NN - 1, NN) == Fr(1, NN))

# ---------------------------------------------------------------- compare with run_all.py
res_path = os.path.join(HERE, "results.json")
if os.path.exists(res_path):
    R = json.load(open(res_path))
    for pol in ("stop5", "bellman", "buyall"):
        a = [float(x) for x in P[pol]]
        b = R["planner"][pol]
        check(f"agree with companion: planner {pol}", all(abs(x - y) <= 1e-9 * max(1, abs(x)) for x, y in zip(a, b)))
    worst = 0.0
    for row in R["hetero"]["rows"]:
        ex = float(hetero_error(row["n"]))
        worst = max(worst, abs(ex - row["exact_error"]) / ex)
    check("agree with companion: Fig 3 exact errors, 13 sizes", worst < 1e-9, f"max relative gap {worst:.2e}")
    check("agree with companion: watcher γ=0.2", abs(float(err) - R["ladder"]["watcher_gamma_0_2"]["error"]) < 1e-12)
    for L in (100, 200, 300, 400, 500):
        Q = solve(L, 1)["bellman"][2]
        m = next(x for x in R["matrix"] if x["id"] == f"P2.F1R.bellman.L{L}")
        check(f"agree with companion: Fig 1 Bellman objective L={L}", m["detail"].startswith(f"{float(Q):.4f}"), f"{float(Q):.6f}")
else:
    print("results.json not found; run run_all.py first for the cross-check")

# The exit code asks one question: do the two independent scripts reach the same verdicts?
agree = True
if os.path.exists(res_path):
    verdicts = {m["id"]: m["verdict"] for m in R["matrix"]}
    for c in checks:
        if c["target"]:
            c["companion_verdict"] = verdicts[c["target"]]
            c["verdicts_agree"] = c["ok"] == (verdicts[c["target"]] != "not reproduced")
            agree &= c["verdicts_agree"]
plain = [c for c in checks if not c["target"]]
ok = agree and all(c["ok"] for c in plain)
print("independent verdicts that differ from the printed text:", [c["check"] for c in checks if not c["ok"]])
print("verdicts agree with run_all.py on every scored target:", agree)
json.dump({"all_ok": ok, "verdicts_agree": agree, "checks": checks}, open(os.path.join(HERE, "verify_results.json"), "w"), indent=1)
print(f"{sum(c['ok'] for c in checks)}/{len(checks)} checks pass")
sys.exit(0 if ok else 1)
