#!/usr/bin/env python3
"""Independent re-derivation of the headline numbers. Python standard library only.

Shares no code with fpb.py / run_all.py. It reads the stake snapshot and the outputs
(data/cells.csv, results.json) and re-derives:

  V1  Remark C.7 table, both coefficient readings (stdlib optimiser)
  V2  CG (uniform, N=42): exact error in exact rational arithmetic for all 30 H1 cells,
      C.4 optimised bound, the H1 verdict and its ratio range
  V3  inclusion probabilities pi_i(n) for CS and BR by a different quadrature
      (composite Simpson + Richardson in u = ln t, leave-one-out polynomial division)
      -> gamma_w for every primary cell, C.6 (and C6alt) bounds, the H2 verdict,
      and the informative-share score of every bound on every primary pool
  V4  successive-PPSWOR exact error on headline cells by the same Simpson quadrature
  V5  brute force by enumerating ordered draws in exact rationals (9-validator sub-pool)
  V6  the Monte Carlo gate counts from the recorded event counts
Exit code 0 iff every check passes.
"""
import csv
import json
import math
import sys
from fractions import Fraction

HERE = __file__.rsplit("/", 1)[0] if "/" in __file__ else "."
checks = []


def check(name, ok, detail):
    checks.append(dict(check=name, ok=bool(ok), detail=detail))
    print(("PASS " if ok else "FAIL ") + name + ": " + detail, flush=True)


def close(a, b, rel, ab=0.0):
    return abs(a - b) <= max(ab, rel * max(abs(a), abs(b)))


# ------------------------------------------------------------------ inputs
rows = list(csv.DictReader(open(HERE + "/data/inputs/validators_block811932.csv", encoding="utf-8")))
cells = list(csv.DictReader(open(HERE + "/data/cells.csv")))
res = json.load(open(HERE + "/results.json"))


def W(r):
    return math.sqrt(0.6 * float(r["self_stake_gen"]) + 0.4 * float(r["delegated_stake_gen"]))


def build(sel):
    s = sorted(((W(r), r["validator_wallet"].lower()) for r in sel))
    return [x[0] for x in s]


tot = lambda r: float(r["self_stake_gen"]) + float(r["delegated_stake_gen"])
POOLS = {
    "CG": [1.0] * 42,
    "CS": build([r for r in rows if r["network"] == "clarke" and tot(r) >= 42000]),
    "BR": build([r for r in rows if r["network"] == "bradbury" and r["selectable"] == "1"]),
}
check("pool sizes", [len(v) for v in POOLS.values()] == [42, 33, 48],
      f"CG {len(POOLS['CG'])}, CS {len(POOLS['CS'])}, BR {len(POOLS['BR'])}")


def prof(shape, pbar, N):
    """Exact rational agreement profile in weight-ascending order."""
    pb = Fraction(pbar)
    if shape == "HOM":
        return [pb] * N
    if shape.startswith("TWO"):
        k = N // 4
        lo = Fraction(9, 20)
        ph = (N * pb - lo * k) / (N - k)
        p = [lo] * k + [ph] * (N - k)
    else:
        p = [pb + Fraction(3, 20) * (Fraction(2 * r, N - 1) - 1) for r in range(N)]
    return p if shape.endswith("A") else p[::-1]


SHAPES = ["HOM", "TWO-A", "TWO-D", "LIN-A", "LIN-D"]
MEANS = ["0.6", "0.7", "0.8"]


def gss(f, lo, hi):
    """Minimise on (lo, hi): 4000-point scan, then golden section."""
    best_i, best = 1, float("inf")
    M = 4000
    for i in range(1, M):
        v = f(lo + (hi - lo) * i / M)
        if v < best:
            best, best_i = v, i
    a, b = lo + (hi - lo) * (best_i - 1) / M, lo + (hi - lo) * (best_i + 1) / M
    g = (math.sqrt(5) - 1) / 2
    for _ in range(120):
        c, d = b - g * (b - a), a + g * (b - a)
        if f(c) <= f(d):
            b = d
        else:
            a = c
    return min(best, f((a + b) / 2))


def c4(n, N, gam):
    fpc = 1 - (n - 1) / N
    return gss(lambda t: math.exp(-2 * n * (gam - t) ** 2) + math.exp(-2 * n * t * t / fpc), 0.0, gam)


def c6(n, N, al, D, gw, alt=False):
    if gw <= 0:
        return None
    if D == 0:
        return math.exp(-2 * n * gw * gw)
    coef = (1 + 4 * al) if alt else (1 + 4 * al * al)
    v = min(4 * D * D * n, coef / (al * (1 - al)) * D * D * N * ((N - n) / N) ** al)
    return gss(lambda t: math.exp(-n * n * t * t / (2 * v)) + math.exp(-2 * n * (gw - t) ** 2), 0.0, gw)


# ------------------------------------------------------------------ V1 Remark C.7
printed = {95: (1.0, 1.0, 1.0), 383: (0.981, 0.981, 0.981), 767: (0.791, 0.791, 0.791), 1535: (0.007, 0.045, 0.453)}
ok_p = ok_a = 0
for n, row in printed.items():
    for al, pv in zip((0.9, 0.5, 0.1), row):
        ok_p += abs(min(1, c6(n, 1543, al, 1.0, 0.1)) - pv) <= 0.0005
        ok_a += abs(min(1, c6(n, 1543, al, 1.0, 0.1, alt=True)) - pv) <= 0.0005
g0 = res["gates"]["G0"]["rows"]
check("V1 Remark C.7 as printed (1+4a^2)", ok_p == sum(r["ok"] for r in g0), f"{ok_p}/12 reproduce (run_all: {sum(r['ok'] for r in g0)}/12)")
check("V1 Remark C.7 reading (1+4a)", ok_a == sum(r["ok_alt"] for r in g0), f"{ok_a}/12 reproduce (run_all: {sum(r['ok_alt'] for r in g0)}/12)")

# ------------------------------------------------------------------ V2 CG exact rationals
cellmap = {(c["pool"], c["pbar"][:3], c["shape"], int(c["n"])): c for c in cells}


def uniform_exact(p, n):
    N = len(p)
    co = [[Fraction(0)] * (n + 1) for _ in range(n + 1)]
    co[0][0] = Fraction(1)
    for pi in p:
        for k in range(n, 0, -1):
            row, prev = co[k], co[k - 1]
            for v in range(k, -1, -1):
                row[v] = row[v] + prev[v] * (1 - pi) + (prev[v - 1] * pi if v else 0)
    m = (n - 1) // 2
    return sum(co[n][: m + 1]) / math.comb(N, n)


h1_ratios, worst_rel = [], 0.0
for pb in MEANS:
    for sh in SHAPES:
        p = prof(sh, pb, 42)
        gam = float(sum(p) / 42) - 0.5
        for n in (23, 25):
            ex = uniform_exact(p, n)
            c = cellmap[("CG", pb, sh, n)]
            worst_rel = max(worst_rel, abs(float(ex) - float(c["exact"])) / float(ex))
            h1_ratios.append(c4(n, 42, gam) / float(ex))
check("V2 CG exact error (rationals) vs run_all", worst_rel <= 1e-9, f"30 cells, max relative difference {worst_rel:.2e}")
H1 = all(r <= 10 for r in h1_ratios)
rH1 = res["hypotheses"]["H1"]
check("V2 H1 verdict", H1 == rH1["holds"] and close(min(h1_ratios), rH1["ratio_min"], 1e-6) and close(max(h1_ratios), rH1["ratio_max"], 1e-6),
      f"H1 {'holds' if H1 else 'does not hold'}: {sum(r <= 10 for r in h1_ratios)}/30 within 10x, ratio {min(h1_ratios):.4g} to {max(h1_ratios):.4g}")


# ------------------------------------------------------------------ V3 inclusion probabilities (Simpson)
def simpson_nodes(w, M):
    wn = [x / max(w) for x in w]
    lo, hi = math.log(1e-18 / sum(wn)), math.log(80.0 / min(wn))
    h = (hi - lo) / M
    out = []
    for j in range(M + 1):
        u = lo + j * h
        cw = 1 if j in (0, M) else (4 if j % 2 else 2)
        out.append((math.exp(u), cw * h / 3 * math.exp(u)))
    return wn, out


def incl(w, M):
    wn, nodes = simpson_nodes(w, M)
    N = len(wn)
    pi = [[0.0] * (N + 1) for _ in range(N)]
    for t, q in nodes:
        a = [-math.expm1(-x * t) for x in wn]
        b = [math.exp(-x * t) for x in wn]
        c = [1.0]
        for k in range(N):
            nc = [0.0] * (len(c) + 1)
            for j, v in enumerate(c):
                nc[j] += v * b[k]
                nc[j + 1] += v * a[k]
            c = nc
        for i in range(N):
            if b[i] >= a[i]:
                qq = [0.0] * N
                qq[0] = c[0] / b[i]
                for j in range(1, N):
                    qq[j] = (c[j] - a[i] * qq[j - 1]) / b[i]
            else:
                qq = [0.0] * N
                qq[N - 1] = c[N] / a[i]
                for j in range(N - 1, 0, -1):
                    qq[j - 1] = (c[j] - b[i] * qq[j]) / a[i]
            dens = wn[i] * b[i] * q
            run = 0.0
            for n in range(1, N + 1):
                run += max(qq[n - 1], 0.0)
                pi[i][n] += min(run, 1.0) * dens
    return pi


score_v = {}
h2_cells = []
for pk in ("CS", "BR"):
    w = POOLS[pk]
    N = len(w)
    al = min(w) / max(w)
    p1, p2 = incl(w, 600), incl(w, 1200)
    pi = [[(16 * p2[i][n] - p1[i][n]) / 15 for n in range(N + 1)] for i in range(N)]
    sums = max(abs(sum(pi[i][n] for i in range(N)) - n) for n in range(1, N + 1))
    check(f"V3 {pk} sum_i pi_i(n) = n", sums <= 1e-8, f"max |sum - n| = {sums:.2e}")
    worst_g = 0.0
    tally = {b: [0, 0] for b in ("C4opt", "C4coarse", "C6opt", "C6alt", "NU")}
    for pb in MEANS:
        for sh in SHAPES:
            p = [float(x) for x in prof(sh, pb, N)]
            D = max(p) - min(p)
            D = 0.0 if D < 1e-12 else D
            gam = sum(p) / N - 0.5
            for n in (5, 7, 11, 13, 23, 25, 47):
                if n >= N:
                    continue
                gw = sum(pi[i][n] * p[i] for i in range(N)) / n - 0.5
                c = cellmap[(pk, pb, sh, n)]
                worst_g = max(worst_g, abs(gw - float(c["gamma_w"])))
                c4v = c4(n, N, gam)
                bounds = dict(C4opt=c4v, C4coarse=2 * math.exp(-n * gam * gam / 2), C6opt=c6(n, N, al, D, gw),
                              C6alt=c6(n, N, al, D, gw, alt=True), NU=c4v * al ** (-n))
                for b, v in bounds.items():
                    if v is None:
                        continue
                    tally[b][1] += 1
                    tally[b][0] += min(1.0, v) < 0.5
                if pk == "BR" and n <= 13:
                    h2_cells.append(bounds["C6opt"])
    check(f"V3 {pk} gamma_w vs run_all", worst_g <= 1e-8, f"max |diff| = {worst_g:.2e} over all primary cells")
    for b, (k, m) in tally.items():
        rs = res["score"][f"{pk}:{b}"]
        check(f"V3 {pk} score {b}", (k, m) == (rs["informative"], rs["cells"]), f"informative {k}/{m} (run_all {rs['informative']}/{rs['cells']})")
app = [v for v in h2_cells if v is not None]
H2 = all(min(1.0, v) >= 1 for v in app)
rH2 = res["hypotheses"]["H2"]
check("V3 H2 verdict", H2 == rH2["holds"] and len(app) == rH2["applicable"],
      f"H2 {'holds' if H2 else 'does not hold'}: vacuous {sum(min(1.0, v) >= 1 for v in app)}/{len(app)} applicable, min bound {min(app):.4g}")
tcg = [0, 0, 0]
for pb in MEANS:
    for sh in SHAPES:
        p = prof(sh, pb, 42)
        gam = float(sum(p) / 42) - 0.5
        for n in (5, 7, 11, 13, 23, 25):
            tcg[0] += 1
            tcg[1] += min(1.0, c4(n, 42, gam)) < 0.5
            tcg[2] += min(1.0, 2 * math.exp(-n * gam * gam / 2)) < 0.5
check("V3 CG scores", (tcg[1], tcg[0]) == (res["score"]["CG:C4opt"]["informative"], res["score"]["CG:C4opt"]["cells"]) and
      tcg[2] == res["score"]["CG:C4coarse"]["informative"], f"C4opt {tcg[1]}/{tcg[0]}, C4coarse {tcg[2]}/{tcg[0]} (all CG bounds re-derived)")


# ------------------------------------------------------------------ V4 PPSWOR exact error, headline cells
def ppswor_err(w, p, n, M):
    wn, nodes = simpson_nodes(w, M)
    m = (n - 1) // 2
    V = m + 2  # agree count capped at m+1
    tot = 0.0
    for t, q in nodes:
        # S[d][k][v]
        S = [[[0.0] * V for _ in range(n + 1)] for _ in range(2)]
        S[0][0][0] = 1.0
        for wi, pi in zip(wn, p):
            b = math.exp(-wi * t)
            a = -math.expm1(-wi * t)
            c = wi * b
            for k in range(n, 0, -1):
                for d in (1, 0):
                    cur, prv = S[d][k], S[d][k - 1]
                    prv0 = S[0][k - 1]
                    for v in range(V - 1, -1, -1):
                        add_from = prv[v] * (1 - pi) + (prv[v - 1] * pi if v else 0.0)
                        if v == V - 1:
                            add_from += prv[v] * pi
                        val = cur[v] * b + a * add_from
                        if d == 1:
                            mk = prv0[v] * (1 - pi) + (prv0[v - 1] * pi if v else 0.0)
                            if v == V - 1:
                                mk += prv0[v] * pi
                            val += c * mk
                        cur[v] = val
            S[0][0][0] *= b
        tot += sum(S[1][n][: m + 1]) * q
    return tot


worst = 0.0
heads = [("BR", "0.7", sh, 13) for sh in SHAPES] + [("CS", "0.7", sh, 25) for sh in ("LIN-A", "TWO-D")]
for pk, pb, sh, n in heads:
    w = POOLS[pk]
    p = [float(x) for x in prof(sh, pb, len(w))]
    e1, e2 = ppswor_err(w, p, n, 1500), ppswor_err(w, p, n, 3000)
    e = (16 * e2 - e1) / 15
    rel = abs(e - float(cellmap[(pk, pb, sh, n)]["exact"])) / e
    worst = max(worst, rel)
check("V4 PPSWOR exact error vs run_all", worst <= 1e-7, f"{len(heads)} headline cells, max relative difference {worst:.2e}")


# ------------------------------------------------------------------ V5 ordered enumeration
br = POOLS["BR"]
sub = [Fraction(br[i]) for i in (0, 5, 10, 15, 20, 25, 30, 35, len(br) - 1)]


def enum_err(w, p, n):
    tot_w = sum(w)
    m = (n - 1) // 2
    out = Fraction(0)

    def rec(chosen, prob, rem):
        nonlocal out
        if len(chosen) == n:
            dist = [Fraction(1)]
            for i in chosen:
                nd = [Fraction(0)] * (len(dist) + 1)
                for v, q in enumerate(dist):
                    nd[v] += q * (1 - p[i])
                    nd[v + 1] += q * p[i]
                dist = nd
            out += prob * sum(dist[: m + 1])
            return
        for i in range(len(w)):
            if i not in chosen:
                rec(chosen + [i], prob * w[i] / rem, rem - w[i])

    rec([], Fraction(1), tot_w)
    return out


g3 = {}
worst = 0.0
for sh in ("LIN-A", "TWO-D"):
    p = prof(sh, "0.7", 9)
    for n in (3, 5):
        e = enum_err(sub, p, n)
        g3[(sh, n)] = e
        # compare with a Simpson-quadrature evaluation of the same sub-pool
        q = (16 * ppswor_err([float(x) for x in sub], [float(x) for x in p], n, 600) - ppswor_err([float(x) for x in sub], [float(x) for x in p], n, 300)) / 15
        worst = max(worst, abs(float(e) - q))
check("V5 ordered enumeration (rationals) vs quadrature, 9-validator sub-pool", worst <= 1e-10 and res["gates"]["G3"]["passed"],
      f"4 cells, max |diff| = {worst:.2e}; run_all G3 passed = {res['gates']['G3']['passed']}")


# ------------------------------------------------------------------ V6 Monte Carlo gate counts
def wilson(k, n, z):
    ph = k / n
    d = 1 + z * z / n
    c = (ph + z * z / (2 * n)) / d
    h = z * math.sqrt(ph * (1 - ph) / n + z * z / (4 * n * n)) / d
    return c - h, c + h


def inv_norm(p):
    lo, hi = -10.0, 10.0
    for _ in range(200):
        mid = (lo + hi) / 2
        if 0.5 * math.erfc(-mid / math.sqrt(2)) < p:
            lo = mid
        else:
            hi = mid
    return lo


prim = [c for c in cells if c["role"] == "primary"]
K = len(prim)
z95, zb = inv_norm(0.975), inv_norm(1 - 0.025 / K)
out95 = sum(not (wilson(int(c["mc_err"]), int(c["mc_draws"]), z95)[0] <= float(c["exact"]) <= wilson(int(c["mc_err"]), int(c["mc_draws"]), z95)[1]) for c in prim)
outb = sum(not (wilson(int(c["mc_err"]), int(c["mc_draws"]), zb)[0] <= float(c["exact"]) <= wilson(int(c["mc_err"]), int(c["mc_draws"]), zb)[1]) for c in prim)
# 99th percentile of Binomial(K, 0.05)
cdf, k99 = 0.0, None
for k in range(K + 1):
    cdf += math.comb(K, k) * 0.05 ** k * 0.95 ** (K - k)
    if cdf >= 0.99:
        k99 = k
        break
g1 = res["gates"]["G1"]
check("V6 Monte Carlo gate", (out95, outb, k99) == (g1["outside95"], g1["outside_bonferroni"], g1["allowed"]),
      f"K={K}: outside 95% {out95} (allowed {k99}), outside Bonferroni {outb}; gate {'passes' if out95 <= k99 and outb == 0 else 'fails'}")

ok = all(c["ok"] for c in checks)
json.dump(dict(all_pass=ok, checks=checks), open(HERE + "/verify_results.json", "w"), indent=1)
print(f"\n{sum(c['ok'] for c in checks)}/{len(checks)} checks pass")
sys.exit(0 if ok else 1)
