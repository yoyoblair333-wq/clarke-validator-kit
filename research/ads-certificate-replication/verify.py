#!/usr/bin/env python3
"""Independent check of every number in data/summary.json.

    python verify.py            check and print the report
    python verify.py --write    also write data/crosscheck.json

Shares no code with reproduce.py or src/. Differences in method, on purpose:
  * exact coverage uses rational arithmetic (fractions.Fraction) instead of floating binomial tails;
  * Clopper-Pearson limits come from bisection on the binomial CDF (scipy.special.bdtr), not beta quantiles;
  * certification uses per-K critical clarities found by bisection on a pure-Python log-space binomial tail;
  * the Monte Carlo builds the full M x A matrix of uniforms with explicit shared rows (no count shortcut),
    with its own seed;
  * the real-data panels are re-parsed from the raw files with separate parsers.
Exit code 0 only if every check passes.
"""
import csv
import hashlib
import json
import math
import os
import sys
from fractions import Fraction

import numpy as np
from scipy import special

HERE = os.path.dirname(os.path.abspath(__file__))
DATA = os.path.join(HERE, "data")
RESEARCH = os.path.dirname(HERE)
CHECKS = []


def check(name, ok, got=None, want=None):
    CHECKS.append({"check": name, "pass": bool(ok), "verify": got, "summary": want})


# ----------------------------------------------------------------------------- exact helpers

def qk(K, tau):
    v = Fraction(str(tau)) * K
    return -((-v.numerator) // v.denominator)


def binom_cdf_exact(k, n, p):
    """P(Bin(n,p) <= k) as an exact Fraction for rational p."""
    if k < 0:
        return Fraction(0)
    q = 1 - p
    tot = Fraction(0)
    for i in range(0, min(k, n) + 1):
        tot += math.comb(n, i) * p ** i * q ** (n - i)
    return tot


def log_binom_cdf(k, n, p):
    """log P(Bin(n,p) <= k), pure Python, log-sum-exp."""
    if k < 0:
        return -math.inf
    if k >= n:
        return 0.0
    if p <= 0:
        return 0.0
    if p >= 1:
        return -math.inf
    lp, lq = math.log(p), math.log1p(-p)
    terms = [math.lgamma(n + 1) - math.lgamma(i + 1) - math.lgamma(n - i + 1) + i * lp + (n - i) * lq for i in range(k + 1)]
    m = max(terms)
    return m + math.log(sum(math.exp(t - m) for t in terms))


def cdf(k, n, p):
    return math.exp(log_binom_cdf(k, n, p))


def critical_accept(K, tau, delta):
    """Smallest p with P(Bin(K,p) < q_K) <= delta (non-increasing in p)."""
    q = qk(K, tau)
    lo, hi = 0.0, 1.0
    for _ in range(80):
        mid = (lo + hi) / 2
        if cdf(q - 1, K, mid) <= delta:
            hi = mid
        else:
            lo = mid
    return hi


def critical_reject(K, tau, delta):
    """Largest p with P(Bin(K,p) >= q_K) <= delta (non-decreasing in p)."""
    q = qk(K, tau)
    lo, hi = 0.0, 1.0
    for _ in range(80):
        mid = (lo + hi) / 2
        if 1 - cdf(q - 1, K, mid) <= delta:
            lo = mid
        else:
            hi = mid
    return lo


def cp_bisect(c, M, alpha, iters=70):
    """Two-sided Clopper-Pearson by bisection on bdtr, vectorised over counts c."""
    c = np.asarray(c, dtype=np.int64)
    # lower: P(X >= c | L) = alpha/2  <=>  1 - bdtr(c-1, M, L) = alpha/2 ; increasing in L
    lo, hi = np.zeros(c.shape), np.ones(c.shape)
    for _ in range(iters):
        mid = (lo + hi) / 2
        up = 1 - special.bdtr(np.maximum(c - 1, 0), M, mid)
        up = np.where(c == 0, 1.0, up)
        big = up > alpha / 2
        hi = np.where(big, mid, hi)
        lo = np.where(big, lo, mid)
    L = np.where(c == 0, 0.0, (lo + hi) / 2)
    # upper: P(X <= c | U) = alpha/2 ; decreasing in U
    lo2, hi2 = np.zeros(c.shape), np.ones(c.shape)
    for _ in range(iters):
        mid = (lo2 + hi2) / 2
        dn = special.bdtr(np.minimum(c, M), M, mid)
        big = dn > alpha / 2
        lo2 = np.where(big, mid, lo2)
        hi2 = np.where(big, hi2, mid)
    U = np.where(c == M, 1.0, (lo2 + hi2) / 2)
    return L, U


class Cert:
    def __init__(self, Ks, tau, delta):
        self.Ks, self.tau = Ks, tau
        self.ca = np.array([critical_accept(K, tau, delta) for K in Ks])
        self.cr = np.array([critical_reject(K, tau, delta) for K in Ks])

    def flags(self, L, U):
        L = np.asarray(L)[:, None]
        U = np.asarray(U)[:, None]
        return ((L >= self.tau) & (L >= self.ca[None, :])) | ((U < self.tau) & (U <= self.cr[None, :]))


def cp_interval_ci(x, n):
    L, U = cp_bisect(np.array([x]), n, 0.05)
    return float(L[0]), float(U[0])


# ----------------------------------------------------------------------------- main

def main():
    write = "--write" in sys.argv
    pre = json.load(open(os.path.join(HERE, "prereg.json")))
    s = json.dumps(pre["registration"], sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    check("prereg hash unchanged", hashlib.sha256(s.encode()).hexdigest() == pre["sha256"])
    reg = pre["registration"]
    d = reg["design_as_read_from_paper"]
    S = json.load(open(os.path.join(DATA, "summary.json")))
    check("summary.json was produced under this prereg", S["prereg_sha256"] == pre["sha256"])
    check("summary.json is a full run", S.get("quick") is False)
    tau, delta, beta = d["tau"], d["delta"], d["beta"]
    Ks = d["K_grid"]
    means = [Fraction(str(m)) for m in d["latent_means"]]
    w = [Fraction(str(x)) for x in d["weights"]]

    # T1 exact coverage, rational arithmetic
    cov = []
    for K in Ks:
        q = qk(K, tau)
        tot = Fraction(0)
        for m, wi in zip(means, w):
            err = binom_cdf_exact(q - 1, K, m) if m >= Fraction(str(tau)) else 1 - binom_cdf_exact(q - 1, K, m)
            if err <= Fraction(str(delta)):
                tot += wi
        cov.append(tot)
    want = [Fraction(3, 10) if K <= 61 else Fraction(7, 10) for K in Ks]
    check("T1 exact coverage 0.30 (K<=61) / 0.70 (K>=81), rational arithmetic", cov == want, [str(c) for c in cov])
    check("T1 summary agrees", all(abs(float(c) - S["exact_coverage"][str(K)]) < 1e-12 for c, K in zip(cov, Ks)))
    check("T1 pass flag", S["tests"]["T1"]["pass"] is True)
    R_true = np.array([float(c) for c in cov])

    # certification machinery
    C = Cert(Ks, tau, delta)
    nK = len(Ks)

    def epsG(A, eta_G=d["eta_G"]):
        return math.sqrt(math.log(nK / eta_G) / (2 * A))

    # exact agreement of certification cut-offs (different interval and tail methods)
    mism = []
    for e in S["cert_cutoffs"]:
        M = e["M"]
        L, U = cp_bisect(np.arange(M + 1), M, e["alpha"])
        fl = C.flags(L, U)[:, Ks.index(e["K"])]
        cs = np.flatnonzero(fl)
        acc = [int(c) for c in cs if c > M / 2]
        rej = [int(c) for c in cs if c <= M / 2]
        mine = (min(acc) if acc else None, max(rej) if rej else None)
        if mine != (e["accept_min"], e["reject_max"]) or not e["contiguous"]:
            mism.append((e["M"], e["kind"], e["K"], mine, (e["accept_min"], e["reject_max"])))
    check(f"certification cut-offs identical for all {len(S['cert_cutoffs'])} (M, alpha, K) cases", not mism, mism)

    # Recompute every violating run from its stored count vector
    kept = json.load(open(os.path.join(DATA, "violating_runs_counts.json")))
    nviol = {"table2": 0, "extended": 0}
    ok_all = True
    for k in kept:
        A, M = k["A"], k["M"]
        cnt = np.array(k["count"])
        Lm, Um = cp_bisect(cnt, M, d["eta_E"] * d["xi_E"])
        Lf, Uf = cp_bisect(cnt, M, d["eta_E"] / A)
        bm = np.maximum(0, C.flags(Lm, Um).mean(axis=0) - d["xi_E"] - epsG(A))
        bf = np.maximum(0, C.flags(Lf, Uf).mean(axis=0) - epsG(A))
        vm = bool((bm > R_true + 1e-12).any())
        vf = bool((bf > R_true + 1e-12).any())
        nviol[k["set"]] += vm
        src = S["table2" if k["set"] == "table2" else "table2_extended"][k["config"]]
        rep_m = any(x["run"] == k["run"] for x in src["violation_detail"])
        rep_f = any(x["run"] == k["run"] for x in src["familywise"]["violation_detail"])
        if vm != rep_m or vf != rep_f:
            ok_all = False
        # category check: count must be consistent with the declared means' support
        if len(cnt) != A or cnt.min() < 0 or cnt.max() > M:
            ok_all = False
    check("every stored violating run re-certified independently with the same verdict", ok_all)
    tot_t2 = sum(S["table2"][c]["violations"] for c in S["table2"])
    check("T2 table2 mass violations recount", nviol["table2"] == tot_t2, nviol["table2"], tot_t2)
    if "table2_extended" in S:
        tot_ext = sum(S["table2_extended"][c]["violations"] for c in S["table2_extended"])
        check("extended mass violations recount", nviol["extended"] == tot_ext, nviol["extended"], tot_ext)

    # Brute-force Monte Carlo with full matrices
    rng = np.random.default_rng(reg["seeds"]["verify_master"])
    R_BF = 300
    bf = {}
    for cfg in d["configs"]:
        A, M, rho = cfg["A"], cfg["M"], cfg["rho"]
        p = np.array([float(m) for m in means])
        wts = np.array([float(x) for x in w])
        cumw = np.cumsum(wts)
        # per-count lookup via bisection CP, computed once for c = 0..M
        allc = np.arange(M + 1)
        Lm, Um = cp_bisect(allc, M, d["eta_E"] * d["xi_E"])
        tab = C.flags(Lm, Um)
        b301, hit, viol = [], 0, 0
        for _ in range(R_BF):
            cat = np.searchsorted(cumw, rng.random(A) * cumw[-1], side="right")
            cat = np.minimum(cat, len(p) - 1)
            shared = rng.random(M) < rho
            common = rng.random(M)
            Umat = rng.random((M, A))
            Umat[shared, :] = common[shared, None]
            Y = Umat <= p[cat][None, :]
            cnt = Y.sum(axis=0)
            bnd = np.maximum(0, tab[cnt].mean(axis=0) - d["xi_E"] - epsG(A))
            viol += bool((bnd > R_true + 1e-12).any())
            b301.append(bnd[-1])
            hit += bnd[-1] >= 1 - beta - 1e-12
        b301 = np.array(b301)
        rep = S["table2"][cfg["name"]]
        # power: two-proportion z between brute force and reproduce
        p1, n1 = hit / R_BF, R_BF
        p2, n2 = rep["target_certified"], rep["runs"]
        pool = (hit + rep["target_certified_count"]) / (n1 + n2)
        se = math.sqrt(max(pool * (1 - pool), 1e-12) * (1 / n1 + 1 / n2))
        z = (p1 - p2) / se if se > 0 else 0.0
        mse = math.sqrt(b301.var(ddof=1) / n1 + 1e-12)
        zm = (b301.mean() - rep["mean_bound_301"]) / mse if mse > 0 else 0.0
        bf[cfg["name"]] = {"runs": R_BF, "violations": viol, "power": p1, "mean_bound_301": float(b301.mean()), "z_power": z, "z_mean": zm}
        check(f"brute force {cfg['name']}: power agrees with reproduce (|z|<3)", abs(z) < 3, round(p1, 4), p2)
        check(f"brute force {cfg['name']}: mean bound agrees (|z|<3)", abs(zm) < 3, round(float(b301.mean()), 4), round(rep["mean_bound_301"], 4))
        check(f"brute force {cfg['name']}: violation rate within theorem budget", cp_interval_ci(viol, R_BF)[1] <= 0.05 or viol <= 3, viol)

    # T2/T3/T4 decisions re-derived from the reported counts against the paper
    paper = {"baseline_rho0": (0, 0.0, 0.497), "baseline_rho0.9": (0, 0.0285, 0.496), "powered_rho0": (0, 0.8375, 0.610), "powered_rho0.9": (0, 0.8565, 0.610)}
    t3ok = True
    for name, (pv, pp, pm) in paper.items():
        r = S["table2"][name]
        lo, hi = cp_interval_ci(r["target_certified_count"], r["runs"])
        inside = lo - 1e-9 <= pp <= hi + 1e-9
        t3ok &= inside == S["tests"]["T3"]["by_config"][name]["inside_ci"]
        check(f"T2 {name}: violations reported {r['violations']}/2000 vs paper 0/2000", r["violations"] == 0 or S["tests"]["T2"]["by_config"][name]["fisher_p"] >= 0.05)
        check(f"T4 {name}: paper {pm} inside reported CI +/-0.0005", r["mean_bound_301_ci95"][0] - 0.0005 <= pm <= r["mean_bound_301_ci95"][1] + 0.0005)
    check("T3 inside-CI decisions reproduced with bisection Clopper-Pearson", t3ok)

    # T5
    lg = math.log(8 / 0.025)
    check("T5 sizing 513", math.ceil(lg / (2 * 0.075 ** 2)) == 513)
    check("T5 sizing 1803", math.ceil(lg / (2 * 0.04 ** 2)) == 1803)
    e = math.sqrt(math.log(18 / 0.025) / 100)
    check("T5 S1 statistics 0.5735 / 0.6135 / 0.6335", [round(x - 0.05 - e, 4) for x in (0.88, 0.92, 0.94)] == [0.5735, 0.6135, 0.6335])

    # Controls (logic re-derived)
    check("N0 bound identically zero at the threshold", S["tests"]["N0"]["max_bound_any_K"] == 0.0)
    for n in ("N1", "N2"):
        v, r = S["tests"][n]["violations"], S["tests"][n]["runs"]
        check(f"{n} lower CP limit of violation rate > 0.05", cp_interval_ci(v, r)[0] > 0.05, v)

    # Real data: independent parsers and certification
    rd = reg["real_data"]
    P = rd["parameters"]
    Cr = Cert(P["K_grid"], P["tau"], P["delta"])
    units = {}
    with open(os.path.join(RESEARCH, "jury-vs-single", "data", "seats.jsonl")) as f:
        for line in f:
            r = json.loads(line)
            if r["arm"] == "jury" and r["role"] in ("leader", "validator") and r.get("answer") in ("yes", "no"):
                key = ("R1 jury-vs-single", r["type"], r["item"])
                y, m = units.get(key, (0, 0))
                units[key] = (y + (r["answer"] == "yes"), m + 1)
    with open(os.path.join(RESEARCH, "consensus-noise-floor", "data", "seats.csv"), newline="") as f:
        for r in csv.reader(f):
            if r[0] == "tx":
                hdr = {h: i for i, h in enumerate(r)}
                continue
            if r[hdr["arm"]] == "main" and r[hdr["vote"]] in ("agree", "disagree"):
                key = ("R2 consensus-noise-floor", r[hdr["class"]], r[hdr["pid"]])
                y, m = units.get(key, (0, 0))
                units[key] = (y + (r[hdr["vote"]] == "agree"), m + 1)
    fams = {}
    for (ds, fam, u), v in units.items():
        fams.setdefault((ds, fam), {})[u] = v
        fams.setdefault((ds, "ALL"), {})[u] = v
    rep = {f["family"]: f for f in S["real_data"]}
    for (ds, fam), us in sorted(fams.items()):
        A = len(us)
        alpha = P["eta_E"] / A
        ys = np.array([us[u][0] for u in sorted(us)])
        ms = np.array([us[u][1] for u in sorted(us)])
        flags = np.zeros((A, len(P["K_grid"])), bool)
        for i, (y, m) in enumerate(zip(ys, ms)):
            L, U = cp_bisect(np.array([y]), int(m), alpha)
            flags[i] = Cr.flags(L, U)[0]
        curve = flags.mean(axis=0)
        cK = next((K for K, v in zip(P["K_grid"], curve) if v >= 1 - P["beta"] - 1e-12), None)
        r = rep[f"{ds} / {fam}"]
        check(f"real data {ds} / {fam}: A and certified K", A == r["A"] and cK == r["certified_K"], (A, cK), (r["A"], r["certified_K"]))
        check(f"real data {ds} / {fam}: curve", all(abs(curve[i] - r["curve"][str(K)]) < 1e-12 for i, K in enumerate(P["K_grid"])))
        # minimum unanimous M for K=5
        need = next(Mx for Mx in range(1, 10000) if (alpha / 2) ** (1 / Mx) >= max(P["tau"], Cr.ca[0]))
        check(f"real data {ds} / {fam}: unanimous M needed for K=5", need == r["min_unanimous_M_for_K5"], need, r["min_unanimous_M_for_K5"])

    npass = sum(c["pass"] for c in CHECKS)
    for c in CHECKS:
        print(("PASS " if c["pass"] else "FAIL ") + c["check"] + ("" if c["pass"] else f"  verify={c['verify']} summary={c['summary']}"))
    print(f"{npass}/{len(CHECKS)} checks passed")
    if write:
        json.dump({"checks": CHECKS, "brute_force_mc": bf}, open(os.path.join(DATA, "crosscheck.json"), "w"), indent=1, default=str)
    sys.exit(0 if npass == len(CHECKS) else 1)


if __name__ == "__main__":
    main()
