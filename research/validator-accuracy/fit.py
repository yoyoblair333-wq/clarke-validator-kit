#!/usr/bin/env python3
"""Shared-rate two-class latent-class model (the equal-rater special case of Dawid-Skene,
i.e. a two-component binomial mixture) fitted to aggregate five-seat vote-split counts
already in this repository, and committee-size calculations under that model.

Usage: python3 fit.py        (stdlib + numpy; fixed seeds; about a minute)
Reads : ../vote-independence/data/stats.json, ../vote-independence/data/contested.json,
        ../speed-vs-dissent/data/against_majority_{bradbury,retired}.csv,
        ../full-history/data/stats.json (appeal counts, context only)
Writes: data/*.csv, data/summary.json

The repository holds no per-round, per-validator vote table, so the full Dawid-Skene
model (one sensitivity and one specificity per validator) cannot be fitted. What is
fitted is stated next to each block below and in the README.
"""
import csv, json, math, os
import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, "data")
os.makedirs(OUT, exist_ok=True)
SEED = 20261203
N5 = 5
SIZES = [3, 5, 7, 9, 11, 13]
BIG = [21, 51, 101, 1001]
B_BOOT = 2000
B_BOOT_3 = 500
B_PB = 1000
N_RESTART = 50

def rj(*p):
    return os.path.join(HERE, *p)

def wcsv(name, header, rows):
    with open(os.path.join(OUT, name), "w", newline="") as f:
        w = csv.writer(f); w.writerow(header); w.writerows(rows)

def r(x, n=6):
    if x is None: return None
    x = float(x)
    if x != x or abs(x) == float("inf"): return None
    return float(f"{x:.{n}g}")

# ---------------------------------------------------------------- small numerics
def comb(n, k): return math.comb(n, k)
def expit(x): return 1.0 / (1.0 + math.exp(-x)) if x > -700 else 0.0
def logit(p): return math.log(p / (1 - p))

def binom_pmf(n, p):
    if n <= 60: return np.array([comb(n, k) * p**k * (1 - p)**(n - k) for k in range(n + 1)])
    lg = math.lgamma; lp, lq = math.log(p), math.log(1 - p)
    return np.array([math.exp(lg(n + 1) - lg(k + 1) - lg(n - k + 1) + k * lp + (n - k) * lq) for k in range(n + 1)])

def bb_pmf(n, mu, rho):
    """Beta-binomial(n) with mean mu and intraclass (pairwise) correlation rho."""
    if rho < 1e-9: return binom_pmf(n, mu)
    a = mu * (1 - rho) / rho; b = (1 - mu) * (1 - rho) / rho
    lg = math.lgamma
    return np.array([math.exp(lg(n + 1) - lg(k + 1) - lg(n - k + 1) + lg(k + a) + lg(n - k + b)
                              - lg(n + a + b) - lg(a) - lg(b) + lg(a + b)) for k in range(n + 1)])

def gammq(a, x):
    """Regularised upper incomplete gamma Q(a,x) (series / continued fraction)."""
    if x <= 0: return 1.0
    gln = math.lgamma(a)
    if x < a + 1:
        ap, s, d = a, 1.0 / a, 1.0 / a
        for _ in range(1000):
            ap += 1; d *= x / ap; s += d
            if abs(d) < abs(s) * 1e-15: break
        return max(0.0, 1.0 - s * math.exp(-x + a * math.log(x) - gln))
    b = x + 1 - a; c = 1e300; d = 1 / b; h = d
    for i in range(1, 1000):
        an = -i * (i - a); b += 2
        d = an * d + b; d = 1e-300 if abs(d) < 1e-300 else d
        c = b + an / c; c = 1e-300 if abs(c) < 1e-300 else c
        d = 1 / d; de = d * c; h *= de
        if abs(de - 1) < 1e-15: break
    return math.exp(-x + a * math.log(x) - gln) * h

def chi2_sf(x, df): return gammq(df / 2.0, x / 2.0) if df > 0 else None

def nelder_mead(f, x0, step=0.5, iters=2000, tol=1e-11):
    n = len(x0); sim = [np.array(x0, float)]
    for i in range(n):
        y = np.array(x0, float); y[i] += step; sim.append(y)
    fs = [f(s) for s in sim]
    for _ in range(iters):
        o = np.argsort(fs); sim = [sim[i] for i in o]; fs = [fs[i] for i in o]
        if abs(fs[-1] - fs[0]) < tol: break
        c = np.mean(sim[:-1], axis=0)
        xr = c + (c - sim[-1]); fr = f(xr)
        if fr < fs[0]:
            xe = c + 2 * (c - sim[-1]); fe = f(xe)
            sim[-1], fs[-1] = (xe, fe) if fe < fr else (xr, fr)
        elif fr < fs[-2]:
            sim[-1], fs[-1] = xr, fr
        else:
            xc = c + 0.5 * (sim[-1] - c); fc = f(xc)
            if fc < fs[-1]: sim[-1], fs[-1] = xc, fc
            else:
                sim = [sim[0]] + [sim[0] + 0.5 * (s - sim[0]) for s in sim[1:]]
                fs = [fs[0]] + [f(s) for s in sim[1:]]
    i = int(np.argmin(fs)); return sim[i], fs[i]

def mll(counts, probs):
    """Multinomial log-likelihood kernel sum n_k log p_k."""
    p = np.clip(np.asarray(probs, float), 1e-300, 1.0)
    return float(np.sum(np.asarray(counts) * np.log(p)))

def g2(counts, probs):
    c = np.asarray(counts, float); n = c.sum(); e = n * np.asarray(probs)
    m = c > 0
    return float(2 * np.sum(c[m] * np.log(c[m] / e[m])))

# ---------------------------------------------------------------- inputs
VI = json.load(open(rj("..", "vote-independence", "data", "stats.json")))
CON = json.load(open(rj("..", "vote-independence", "data", "contested.json")))
DEPS = [("bradbury", "bradbury", "Bradbury"), ("d3", "retired", "Retired third deployment (d3)")]

def split_counts(net):
    """Rounds by number of disagree votes, separately for rounds with no timeout
    (complete: five agree/disagree votes) and rounds with at least one timeout."""
    d = VI[net]; dis = d["disagree"]["rounds_by_count_0_to_5"]; to = d["timeout"]["rounds_by_count_0_to_5"]
    sp = d["splits"]
    comp = [0, sp["4-1"], sp["3-2"], sp["2-3"], sp["1-4"], d["unanimous_disagree"]]
    comp[0] = to[0] - sum(comp[1:])
    with_to = [dis[k] - comp[k] for k in range(6)]
    assert min(with_to) >= 0 and sum(with_to) == sum(to[1:]) and sum(comp) + sum(with_to) == d["rounds"]
    assert with_to[5] == 0
    return np.array(comp), np.array(with_to), np.array(to)

# ---------------------------------------------------------------- two-class model, shared rates
def mix_probs(pi, pA, pN, n=N5):
    """pi = share of class A ('acceptable'); pA, pN = P(disagree | class)."""
    return pi * binom_pmf(n, pA) + (1 - pi) * binom_pmf(n, pN)

def em_two_class(counts, pi, pA, pN, fix_pN=None, tied=False, iters=5000, tol=1e-12):
    c = np.asarray(counts, float); k = np.arange(len(c)); n = len(c) - 1; ll_old = -1e300
    if fix_pN is not None: pN = fix_pN
    for _ in range(iters):
        fa = pi * binom_pmf(n, pA); fn = (1 - pi) * binom_pmf(n, pN); tot = np.clip(fa + fn, 1e-300, None)
        ll = float(np.sum(c * np.log(tot)))
        wa = fa / tot; wn = 1 - wa
        pi = float(np.sum(c * wa) / c.sum()); pi = min(max(pi, 1e-9), 1 - 1e-9)
        dA = np.sum(c * wa * k); tA = n * np.sum(c * wa); dN = np.sum(c * wn * k); tN = n * np.sum(c * wn)
        if tied:   # one accuracy: P(disagree|A) = 1 - acc, P(disagree|N) = acc
            acc = float((tA - dA + dN) / (tA + tN)); pA, pN = 1 - acc, acc
        else:
            pA = float(dA / max(tA, 1e-300))
            if fix_pN is None: pN = float(dN / max(tN, 1e-300))
        pA = min(max(pA, 1e-9), 1 - 1e-9); pN = min(max(pN, 1e-9), 1 - 1e-9)
        if abs(ll - ll_old) < tol: break
        ll_old = ll
    return dict(pi=pi, pA=pA, pN=pN, ll=mll(c, mix_probs(pi, pA, pN, n)))

def canon(f):
    """Label convention: class A is the class with the lower disagree probability."""
    if f["pA"] > f["pN"]:
        return dict(pi=1 - f["pi"], pA=f["pN"], pN=f["pA"], ll=f["ll"]), True
    return dict(f), False

def fit_m1(counts, rng, restarts=N_RESTART, log=None):
    best = None
    for i in range(restarts):
        st = (rng.uniform(0.02, 0.98), rng.uniform(0.001, 0.999), rng.uniform(0.001, 0.999))
        f = em_two_class(counts, *st); cf, sw = canon(f)
        if log is not None:
            log.append([i, r(st[0]), r(st[1]), r(st[2]), r(f["pi"]), r(f["pA"]), r(f["pN"]), r(f["ll"], 10), int(sw),
                        r(cf["pi"]), r(1 - cf["pA"]), r(cf["pN"])])
        if best is None or cf["ll"] > best["ll"] + 1e-9: best = cf
    return best

def em_k(counts, w, p, iters=20000, tol=1e-12):
    """K-class binomial mixture by EM. w = class shares, p = P(disagree | class)."""
    c = np.asarray(counts, float); n = len(c) - 1; k = np.arange(n + 1); w = np.array(w, float); p = np.array(p, float); old = -1e300
    for _ in range(iters):
        f = np.array([w[j] * binom_pmf(n, p[j]) for j in range(len(w))]); tot = np.clip(f.sum(axis=0), 1e-300, None)
        ll = float(np.sum(c * np.log(tot))); z = f / tot
        w = np.clip((z * c).sum(axis=1) / c.sum(), 1e-12, None); w /= w.sum()
        p = np.clip((z * c * k).sum(axis=1) / np.clip(n * (z * c).sum(axis=1), 1e-300, None), 1e-9, 1 - 1e-9)
        if abs(ll - old) < tol: break
        old = ll
    o = np.argsort(p); w, p = w[o], p[o]
    probs = sum(w[j] * binom_pmf(n, p[j]) for j in range(len(w)))
    return dict(w=w, p=p, ll=mll(c, probs), probs=probs)

def fit_m3(counts, rng, restarts=N_RESTART):
    best = None; lls = []
    for _ in range(restarts):
        f = em_k(counts, rng.dirichlet([1, 1, 1]), np.sort(rng.uniform(0.001, 0.999, 3)))
        lls.append(f["ll"])
        if best is None or f["ll"] > best["ll"] + 1e-9: best = f
    return best, lls

def post3(f, n=N5):
    g = np.array([f["w"][j] * binom_pmf(n, f["p"][j]) for j in range(3)]); return g / g.sum(axis=0)

def post_N(f, n=N5, bb=None):
    fa = f["pi"] * binom_pmf(n, f["pA"])
    fn = (1 - f["pi"]) * (bb_pmf(n, f["pN"], bb) if bb else binom_pmf(n, f["pN"]))
    return fn / (fa + fn)

def mismatch(counts, pn):
    """Share of rounds whose simple-majority outcome differs from the model's class."""
    c = np.asarray(counts, float); k = np.arange(len(c)); maj_rej = k > (len(c) - 1) / 2
    exp = np.where(maj_rej, 1 - pn, pn)                  # P(class != majority outcome | split)
    hard = np.where(maj_rej, pn < 0.5, pn >= 0.5)        # MAP class != majority outcome
    return float(np.sum(c * exp) / c.sum()), int(np.sum(c * hard)), float(np.sum(c * hard) / c.sum())

def fit_bb1(counts):
    def nll(x): return -mll(counts, bb_pmf(N5, expit(x[0]), expit(x[1])))
    best = None
    for s in ([-4, -1], [-3, 0], [-5, 1]):
        x, v = nelder_mead(nll, s)
        if best is None or v < best[1]: best = (x, v)
    return dict(mu=expit(best[0][0]), rho=expit(best[0][1]), ll=-best[1])

# ---------------------------------------------------------------- committee error
def maj_err(n, pA, pN, rhoN=0.0, rhoA=0.0, thr=None):
    """(false reject | A, false accept | N) for 'reject when disagree votes >= thr'."""
    if thr is None: thr = n // 2 + 1
    fa_ = bb_pmf(n, pA, rhoA); fn_ = bb_pmf(n, pN, rhoN)
    return float(fa_[thr:].sum()), float(fn_[:thr].sum())

def best_threshold(n, pi, pA, pN, rhoN=0.0):
    best = None
    for t in range(1, n + 1):
        fr, fa_ = maj_err(n, pA, pN, rhoN, thr=t); e = pi * fr + (1 - pi) * fa_
        if best is None or e < best[1]: best = (t, e, fr, fa_)
    return best

def beta_cdf_half(mu, rho, m=200001):
    """P(theta < 1/2) for theta ~ Beta with mean mu, correlation rho: the limit of the
    false-accept rate of a simple majority as the committee grows (numerical integral)."""
    if rho < 1e-9: return 0.0 if mu > 0.5 else 1.0
    a = mu * (1 - rho) / rho; b = (1 - mu) * (1 - rho) / rho
    # integrate t^(a-1)(1-t)^(b-1) on (0, 1/2) with substitution t = u^(1/a) to tame the endpoint
    u = (np.arange(m) + 0.5) / m * (0.5 ** a)
    t = u ** (1.0 / a)
    val = np.sum((1 - t) ** (b - 1)) * (0.5 ** a) / m / a
    lgB = math.lgamma(a) + math.lgamma(b) - math.lgamma(a + b)
    return float(val / math.exp(lgB))

# ---------------------------------------------------------------- run per deployment
summary = {"generated_by": "fit.py", "seed": SEED,
           "inputs": {
               "vote-independence/data/stats.json": "round counts by number of disagree votes and by number of timeouts, contested splits, five-seat rounds",
               "vote-independence/data/contested.json": {"rows_bradbury": len(CON["bradbury"]), "rows_d3": len(CON["d3"])},
               "speed-vs-dissent/data/against_majority_bradbury.csv": None,
               "speed-vs-dissent/data/against_majority_retired.csv": None},
           "version_fitted": "two-class latent-class model with sensitivity and specificity shared by all validators, fitted to round split counts; per-validator strictness shift from contested-round counts; per-address specificity proxy. No per-round per-validator table exists in the repository, so per-validator sensitivity and specificity are not separately estimated.",
           "deployments": {}}

rows_inputs, rows_fits, rows_restart, rows_boot, rows_prof, rows_post = [], [], [], [], [], []
rows_resid, rows_three, rows_tmarg, rows_comm, rows_thr, rows_big, rows_strict, rows_spec, rows_w = ([] for _ in range(9))
rows_thr2 = []
rows_alt = []

for net, spd, label in DEPS:
    rng = np.random.default_rng(SEED + (0 if net == "bradbury" else 1))
    comp, with_to, to_marg = split_counts(net)
    R = int(comp.sum()); S = {"label": label}
    for k in range(6):
        rows_inputs.append([net, k, int(comp[k]), int(with_to[k])])
    S["rounds_five_seat"] = int(VI[net]["rounds"]); S["rounds_complete_no_timeout"] = R
    S["rounds_with_timeout"] = int(with_to.sum()); S["complete_split_counts_0_to_5_disagree"] = comp.tolist()
    S["votes_in_complete_rounds"] = 5 * R
    S["unanimous_agree_share"] = r(comp[0] / R); S["unanimous_either_share"] = r((comp[0] + comp[5]) / R)

    # ---- models on complete rounds
    p_hat = float(np.sum(comp * np.arange(6)) / (5 * R))
    ll_sat = mll(comp, comp / R)
    ll0 = mll(comp, binom_pmf(5, p_hat))
    log = []
    m1 = fit_m1(comp, rng, log=log)
    for row in log: rows_restart.append([net] + row)
    lls = np.array([row[7] for row in log]); at_max = int(np.sum(lls > m1["ll"] - 1e-4))
    swapped = int(sum(row[8] for row in log if row[7] > m1["ll"] - 1e-4))
    # one-accuracy model (sensitivity = specificity)
    mt = None
    for i in range(N_RESTART):
        f = em_two_class(comp, rng.uniform(0.02, 0.98), *(lambda a: (1 - a, a))(rng.uniform(0.5, 0.999)), tied=True)
        f, _ = canon(f)
        if mt is None or f["ll"] > mt["ll"]: mt = f
    m3, lls3 = fit_m3(comp, rng)
    b1 = fit_bb1(comp)

    def add_fit(name, npar, ll, probs, desc, par):
        G = 2 * (ll_sat - ll); df = 5 - npar
        rows_fits.append([net, name, desc, npar, r(ll, 10), r(-2 * ll + 2 * npar, 9), r(-2 * ll + npar * math.log(R), 9),
                          r(G, 6), df, r(chi2_sf(G, df), 4) if df > 0 else None, json.dumps(par)]
                         + [r(R * x, 6) for x in probs])
        return {"n_params": npar, "loglik": r(ll, 10), "G2_vs_saturated": r(G, 6), "df": df,
                "p_value": (r(chi2_sf(G, df), 4) if df > 0 else None), "AIC": r(-2 * ll + 2 * npar, 9),
                "BIC": r(-2 * ll + npar * math.log(R), 9), "expected_counts": [r(R * x, 5) for x in probs]}
    F = {}
    F["one_class_binomial"] = add_fit("one_class_binomial", 1, ll0, binom_pmf(5, p_hat),
                                      "no latent class; every vote disagrees with one probability", {"p_disagree": r(p_hat)})
    F["two_class_one_accuracy"] = add_fit("two_class_one_accuracy", 2, mt["ll"], mix_probs(mt["pi"], mt["pA"], mt["pN"]),
                                          "two classes; sensitivity = specificity", {"share_acceptable": r(mt["pi"]), "accuracy": r(mt["pN"])})
    F["two_class_shared"] = add_fit("two_class_shared", 3, m1["ll"], mix_probs(m1["pi"], m1["pA"], m1["pN"]),
                                    "two classes, one sensitivity and one specificity shared by all validators (equal-rater special case of Dawid-Skene)",
                                    {"share_acceptable": r(m1["pi"]), "sensitivity": r(1 - m1["pA"]), "specificity": r(m1["pN"])})
    F["three_class"] = add_fit("three_class", 5, m3["ll"], m3["probs"],
                               "three classes (acceptable, split, rejected), shared rates; 5 parameters for 5 degrees of freedom (where a class rate sits at the 0/1 boundary the fit falls short of exact)",
                               {"shares": [r(x) for x in m3["w"]], "p_disagree": [r(x) for x in m3["p"]]})
    F["one_class_beta_binomial"] = add_fit("one_class_beta_binomial", 2, b1["ll"], bb_pmf(5, b1["mu"], b1["rho"]),
                                           "no latent class; a continuous per-round disagree propensity", {"mean": r(b1["mu"]), "rho": r(b1["rho"])})
    S["fits"] = F
    S["lr_tests"] = {
        "sens_spec_vs_one_accuracy": {"LR": r(2 * (m1["ll"] - mt["ll"])), "df": 1, "p": r(chi2_sf(2 * (m1["ll"] - mt["ll"]), 1), 4)},
        "two_class_vs_one_class": {"LR": r(2 * (m1["ll"] - ll0)), "df": 2},
        "three_class_vs_two_class": {"LR": r(2 * (m3["ll"] - m1["ll"])), "df": 2, "p": r(chi2_sf(max(2 * (m3["ll"] - m1["ll"]), 0), 2), 4)}}
    S["em_restarts"] = {"n": N_RESTART, "reached_max_loglik": at_max, "of_those_label_switched": swapped,
                        "distinct_loglik_values": sorted({round(float(x), 3) for x in lls}, reverse=True)[:5],
                        "three_class_restarts_within_0.01_of_max": int(np.sum(np.array(lls3) > m3["ll"] - 0.01)),
                        "three_class_restarts": N_RESTART}

    # ---- parametric-bootstrap calibration of G2 for the two-class model (separate seed; rounds simulated as independent)
    rng_pb = np.random.default_rng(SEED + 200 + (0 if net == "bradbury" else 1))
    p_fit = mix_probs(m1["pi"], m1["pA"], m1["pN"]); G_obs = 2 * (ll_sat - m1["ll"]); G_sim = []
    for cb in rng_pb.multinomial(R, p_fit, size=B_PB):
        best = None
        for st in ((m1["pi"], m1["pA"], m1["pN"]), (0.95, 0.01, 0.6), (0.98, 0.002, 0.9)):
            f = em_two_class(cb, *st, iters=2000, tol=1e-10)
            if best is None or f["ll"] > best["ll"]: best = f
        m = cb > 0
        G_sim.append(2 * (float(np.sum(cb[m] * np.log(cb[m] / R))) - best["ll"]))
    G_sim = np.array(G_sim)
    S["g2_parametric_bootstrap"] = {"replicates": B_PB, "G2_observed": r(G_obs), "simulated_G2_at_or_above_observed": int(np.sum(G_sim >= G_obs)),
                                    "p_value_upper_bound": r((np.sum(G_sim >= G_obs) + 1) / (B_PB + 1), 3), "simulated_G2_95th_percentile": r(np.percentile(G_sim, 95), 4),
                                    "simulated_G2_max": r(G_sim.max(), 4), "chi2_2df_95th_percentile": 5.991,
                                    "note": "rounds simulated as independent draws from the fitted model; clustering of rounds by contract or time is not addressed"}
    S["always_agree_rule_accuracy_against_model_class"] = r(m1["pi"])

    # ---- posterior, mismatch
    pn1 = post_N(m1); z3 = post3(m3); pnb = 1 - z3[0]
    for k in range(6):
        rows_post.append([net, k, int(comp[k]), "reject" if k >= 3 else "accept", r(pn1[k]), r(z3[0][k]), r(z3[1][k]), r(z3[2][k])])
    mm1 = mismatch(comp, pn1); mmb = mismatch(comp, pnb)
    S["two_class_shared"] = {"share_acceptable": r(m1["pi"]), "sensitivity": r(1 - m1["pA"]), "specificity": r(m1["pN"]),
                             "overall_accuracy": r(m1["pi"] * (1 - m1["pA"]) + (1 - m1["pi"]) * m1["pN"]),
                             "expected_rounds_not_acceptable": r((1 - m1["pi"]) * R, 4),
                             "likelihood_ratio_of_one_agree_vote": r((1 - m1["pA"]) / (1 - m1["pN"])),
                             "likelihood_ratio_of_one_disagree_vote": r(m1["pN"] / m1["pA"]),
                             "p_two_or_more_of_five_disagree_given_acceptable": r(maj_err(5, m1["pA"], m1["pN"], thr=2)[0]),
                             "p_majority_of_seven_rejects_given_not_acceptable": r(1 - maj_err(7, m1["pA"], m1["pN"])[1]),
                             "posterior_not_acceptable_by_disagree_count": [r(x) for x in pn1],
                             "majority_vs_posterior_expected_share": r(mm1[0]), "majority_vs_MAP_rounds": mm1[1], "majority_vs_MAP_share": r(mm1[2])}
    wN3 = m3["w"][1] + m3["w"][2]
    S["three_class"] = {"share_acceptable": r(m3["w"][0]), "share_split": r(m3["w"][1]), "share_rejected": r(m3["w"][2]),
                        "p_disagree_acceptable": r(m3["p"][0]), "p_disagree_split": r(m3["p"][1]), "p_disagree_rejected": r(m3["p"][2]),
                        "sensitivity": r(1 - m3["p"][0]),
                        "expected_rounds": {"acceptable": r(R * m3["w"][0], 5), "split": r(R * m3["w"][1], 5), "rejected": r(R * m3["w"][2], 5)},
                        "posterior_by_disagree_count": {"acceptable": [r(x) for x in z3[0]], "split": [r(x) for x in z3[1]], "rejected": [r(x) for x in z3[2]]},
                        "majority_vs_posterior_expected_share_if_split_counts_as_not_acceptable": r(mmb[0]),
                        "majority_vs_MAP_rounds_if_split_counts_as_not_acceptable": mmb[1],
                        "implied_pairwise_correlation_within_not_acceptable": r(
                            ((m3["w"][1] * m3["p"][1] ** 2 + m3["w"][2] * m3["p"][2] ** 2) / wN3 - ((m3["w"][1] * m3["p"][1] + m3["w"][2] * m3["p"][2]) / wN3) ** 2)
                            / (((m3["w"][1] * m3["p"][1] + m3["w"][2] * m3["p"][2]) / wN3) * (1 - (m3["w"][1] * m3["p"][1] + m3["w"][2] * m3["p"][2]) / wN3))),
                        "mean_specificity_if_split_counts_as_not_acceptable": r((m3["w"][1] * m3["p"][1] + m3["w"][2] * m3["p"][2]) / wN3)}
    S["three_class"]["rate_at_boundary"] = bool(min(m3["p"]) < 1e-6 or max(m3["p"]) > 1 - 1e-6)
    S["one_accuracy"] = {"share_acceptable": r(mt["pi"]), "accuracy": r(mt["pN"])}

    # ---- residual pairwise correlation given the latent class (posterior-weighted)
    k = np.arange(6)
    def resid(w):
        W = np.sum(comp * w); p = np.sum(comp * w * k) / (5 * W); pp = np.sum(comp * w * k * (k - 1)) / (20 * W)
        return float(p), float(pp), float((pp - p * p) / (p * (1 - p)))
    raw = resid(np.ones(6)); ra = resid(1 - pn1); rn = resid(pn1)
    # model-implied pair co-disagreement
    pair_obs = float(np.sum(comp * k * (k - 1) / 2)); pair_ind = 10 * R * raw[0] ** 2
    pair_m1 = 10 * R * (m1["pi"] * m1["pA"] ** 2 + (1 - m1["pi"]) * m1["pN"] ** 2)
    S["conditional_independence"] = {
        "raw_pairwise_correlation": r(raw[2]), "within_A_residual_correlation": r(ra[2]), "within_N_residual_correlation": r(rn[2]),
        "pair_co_disagreements_observed": r(pair_obs), "expected_if_fully_independent": r(pair_ind), "expected_under_two_class_shared": r(pair_m1),
        "G2_two_class_shared": F["two_class_shared"]["G2_vs_saturated"], "df": 2, "p": F["two_class_shared"]["p_value"],
        "rho_within_not_acceptable_three_class": S["three_class"]["implied_pairwise_correlation_within_not_acceptable"]}
    rows_resid += [[net, "all rounds, no conditioning", r(raw[0]), r(raw[2])],
                   [net, "class A (posterior-weighted)", r(ra[0]), r(ra[2])],
                   [net, "class N (posterior-weighted)", r(rn[0]), r(rn[2])],
                   [net, "not acceptable = split + rejected (three-class fit)", S["three_class"]["mean_specificity_if_split_counts_as_not_acceptable"],
                    S["three_class"]["implied_pairwise_correlation_within_not_acceptable"]]]

    # ---- likelihood profile over specificity
    grid = [round(0.30 + 0.01 * i, 2) for i in range(70)]
    prof = []
    for cfix in grid:
        best = None
        for st in ((m1["pi"], m1["pA"]), (0.9, 0.05), (0.99, 0.001), (0.5, 0.01)):
            f = em_two_class(comp, st[0], st[1], cfix, fix_pN=cfix)
            if best is None or f["ll"] > best["ll"]: best = f
        prof.append((cfix, best))
        rows_prof.append([net, cfix, r(best["ll"], 10), r(2 * (m1["ll"] - best["ll"]), 6), r(best["pi"]), r(1 - best["pA"])])
    inside = [c for c, f in prof if 2 * (m1["ll"] - f["ll"]) < 3.841]
    S["profile_specificity"] = {"grid": [grid[0], grid[-1]], "interval_95": [min(inside), max(inside)] if inside else None,
                                "drop_2dLL_at_0.50": r(2 * (m1["ll"] - dict(prof)[0.5]["ll"])),
                                "drop_2dLL_at_0.95": r(2 * (m1["ll"] - dict(prof)[0.95]["ll"]))}

    # ---- bootstrap over rounds (multinomial resampling of the six split cells)
    bs = rng.multinomial(R, comp / R, size=B_BOOT)
    keep = {q: [] for q in ("pi", "sens", "spec", "acc", "mis_exp", "mis_map", "fa5", "fr5", "err5", "fa5_thr2", "fa7", "fa11", "fa13")}
    for cb in bs:
        best = None
        for st in ((m1["pi"], m1["pA"], m1["pN"]), (0.95, 0.01, 0.6), (0.98, 0.002, 0.9)):
            f, _ = canon(em_two_class(cb, *st, iters=2000, tol=1e-10))
            if best is None or f["ll"] > best["ll"]: best = f
        mm = mismatch(cb, post_N(best)); fr, fa_ = maj_err(5, best["pA"], best["pN"])
        for q, v in zip(keep, (best["pi"], 1 - best["pA"], best["pN"], best["pi"] * (1 - best["pA"]) + (1 - best["pi"]) * best["pN"],
                               mm[0], mm[2], fa_, fr, best["pi"] * fr + (1 - best["pi"]) * fa_, maj_err(5, best["pA"], best["pN"], thr=2)[1],
                               maj_err(7, best["pA"], best["pN"])[1], maj_err(11, best["pA"], best["pN"])[1], maj_err(13, best["pA"], best["pN"])[1])):
            keep[q].append(v)
    ci = {q: [r(np.percentile(v, 2.5)), r(np.percentile(v, 97.5))] for q, v in keep.items()}
    for q in keep: rows_boot.append([net, "two_class_shared", q, B_BOOT, ci[q][0], ci[q][1]])
    S["two_class_shared"]["bootstrap_95"] = ci
    # bootstrap for the three-class model (EM restarted from the fit and two other starts)
    keepb = {q: [] for q in ("share_acceptable", "share_split", "share_rejected", "p_split", "p_rejected", "sens")}
    for cb in bs[:B_BOOT_3]:
        best = None
        for st in ((m3["w"], m3["p"]), ([0.98, 0.012, 0.008], [0.002, 0.3, 0.9]), ([0.97, 0.02, 0.01], [0.003, 0.5, 0.97])):
            f = em_k(cb, st[0], st[1], iters=3000, tol=1e-9)
            if best is None or f["ll"] > best["ll"]: best = f
        for q, v in zip(keepb, (best["w"][0], best["w"][1], best["w"][2], best["p"][1], best["p"][2], 1 - best["p"][0])): keepb[q].append(v)
    cib = {q: [r(np.percentile(v, 2.5)), r(np.percentile(v, 97.5))] for q, v in keepb.items()}
    for q in keepb: rows_boot.append([net, "three_class", q, B_BOOT_3, cib[q][0], cib[q][1]])
    S["three_class"]["bootstrap_95"] = cib

    # ---- timeouts as a third response (all five-seat rounds; 11-cell partition)
    cells = np.concatenate([comp, with_to[:5]]).astype(float); RT = int(cells.sum())
    def three_probs(pi, dA, tA, dN, tN):
        """dX, tX = P(disagree), P(timeout) per seat in class X; agree = 1 - dX - tX."""
        out = np.zeros(11)
        for w, d, t in ((pi, dA, tA), (1 - pi, dN, tN)):
            a = 1 - d - t
            p0 = np.array([comb(5, k) * d**k * a**(5 - k) for k in range(6)])      # t = 0 and k disagree
            pm = binom_pmf(5, d)                                                   # k disagree, any t
            out[:6] += w * p0; out[6:] += w * (pm[:5] - p0[:5])
        return np.clip(out, 1e-300, None)
    def unpack(x, tied):
        pi = expit(x[0])
        def cls(u, v):
            e1, e2 = math.exp(u), math.exp(v); z = 1 + e1 + e2; return e1 / z, e2 / z
        dA, tA = cls(x[1], x[2])
        if tied:   # timeout probability the same in both classes and unrelated to the vote
            tau = expit(x[2]); dA = (1 - tau) * expit(x[1]); dN = (1 - tau) * expit(x[3]); return pi, dA, tau, dN, tau
        dN, tN = cls(x[3], x[4]); return pi, dA, tA, dN, tN
    def fit3(tied):
        best = None
        f = lambda x: -mll(cells, three_probs(*unpack(x, tied)))
        tau0 = VI[net]["timeout"]["rate"]
        sts = ([[logit(m1["pi"]), logit(m1["pA"]), logit(tau0), logit(m1["pN"])],
                [3.0, -6.0, -4.0, 0.5], [4.0, -5.0, -3.0, 1.5]] if tied else
               [[logit(m1["pi"]), math.log(m1["pA"]), math.log(tau0), math.log(m1["pN"] / (1 - m1["pN"])), math.log(tau0 / (1 - m1["pN"]))],
                [3.0, -6.0, -4.0, 0.5, -1.0], [4.0, -6.0, -5.0, 1.0, 0.0], [3.5, -5.0, -3.5, 0.0, 0.0]])
        for s in sts:
            x, v = nelder_mead(f, s, iters=6000); x, v = nelder_mead(f, x, step=0.1, iters=6000)
            if best is None or v < best[1]: best = (x, v)
        return unpack(best[0], tied), -best[1]
    (p3, ll3), (p3t, ll3t) = fit3(False), fit3(True)
    if p3[1] + 0 > p3[3]:  # keep label convention
        p3 = (1 - p3[0], p3[3], p3[4], p3[1], p3[2])
    def tmarg(pi, dA, tA, dN, tN): return RT * (pi * binom_pmf(5, tA) + (1 - pi) * binom_pmf(5, tN))
    ll3_sat = mll(cells, cells / RT)
    def d3desc(p, ll, npar):
        pi, dA, tA, dN, tN = p
        return {"share_acceptable": r(pi), "A_agree": r(1 - dA - tA), "A_disagree": r(dA), "A_timeout": r(tA),
                "N_agree": r(1 - dN - tN), "N_disagree": r(dN), "N_timeout": r(tN),
                "sensitivity_among_votes_cast": r((1 - dA - tA) / (1 - tA)), "specificity_among_votes_cast": r(dN / (1 - tN)),
                "specificity_counting_timeout_as_not_rejecting": r(dN),
                "loglik": r(ll, 10), "n_params": npar, "G2_vs_saturated": r(2 * (ll3_sat - ll)), "df": 10 - npar,
                "p_value": r(chi2_sf(2 * (ll3_sat - ll), 10 - npar), 4),
                "predicted_rounds_by_timeout_count": [r(x, 5) for x in tmarg(*p)],
                "predicted_rounds_with_two_or_more_timeouts": r(float(tmarg(*p)[2:].sum()), 5),
                "observed_rounds_with_two_or_more_timeouts": int(to_marg[2:].sum())}
    S["timeouts"] = {"rounds": RT, "cells": cells.astype(int).tolist(),
                     "missing_at_random_model": d3desc(p3t, ll3t, 4), "third_response_model": d3desc(p3, ll3, 5),
                     "LR_timeouts_depend_on_class": r(2 * (ll3 - ll3t)), "p": r(chi2_sf(max(2 * (ll3 - ll3t), 0), 1), 4),
                     "observed_rounds_by_timeout_count": to_marg.tolist(),
                     "complete_case": {"sensitivity": r(1 - m1["pA"]), "specificity": r(m1["pN"])}}
    for nm, p, ll in (("timeouts_missing_at_random", p3t, ll3t), ("timeouts_third_response", p3, ll3)):
        d = d3desc(p, ll, 4 if "random" in nm else 5)
        rows_three.append([net, nm] + [d[q] for q in ("share_acceptable", "A_agree", "A_disagree", "A_timeout", "N_agree", "N_disagree", "N_timeout",
                                                      "sensitivity_among_votes_cast", "specificity_among_votes_cast", "loglik", "n_params", "G2_vs_saturated", "df", "p_value")])
        for t in range(6): rows_tmarg.append([net, nm, t, int(to_marg[t]), d["predicted_rounds_by_timeout_count"][t]])

    # ---- per-validator strictness (by name) from contested-round counts
    s_, c_, pi_ = 1 - m1["pA"], m1["pN"], m1["pi"]
    dgrid = np.arange(-6, 6.0001, 0.02)
    pAg = 1 / (1 + np.exp(-(logit(m1["pA"]) + dgrid))); pNg = 1 / (1 + np.exp(-(logit(c_) + dgrid)))
    num = pi_ * pAg * (1 - (1 - s_) ** 4) + (1 - pi_) * pNg * (1 - c_ ** 4)
    den = num + pi_ * (1 - pAg) * (1 - s_ ** 4) + (1 - pi_) * (1 - pNg) * (1 - (1 - c_) ** 4)
    qg = np.clip(num / den, 1e-12, 1 - 1e-12)
    vals = [(nm, n, x) for nm, n, x in CON[net] if n > 0]
    L = np.array([[x * math.log(q) + (n - x) * math.log(1 - q) for q in qg] for _, n, x in vals])   # validators x grid
    def marg(mu, sg):
        if sg < 1e-6:
            i = int(np.argmin(np.abs(dgrid - mu))); return float(L[:, i].sum())
        w = np.exp(-0.5 * ((dgrid - mu) / sg) ** 2); w /= w.sum()
        m = L.max(axis=1, keepdims=True)
        return float(np.sum(m[:, 0] + np.log(np.sum(np.exp(L - m) * w, axis=1))))
    mus = np.arange(-3, 3.0001, 0.02)
    b0 = max((marg(mu, 0), mu) for mu in mus)
    bh = max((marg(mu, sg), mu, sg) for mu in np.arange(b0[1] - 1, b0[1] + 1.0001, 0.02) for sg in np.arange(0.02, 2.5001, 0.02))
    mu_h, sg_h = bh[1], bh[2]; LRh = 2 * (bh[0] - b0[0])
    w = np.exp(-0.5 * ((dgrid - mu_h) / sg_h) ** 2)
    P = np.exp(L - L.max(axis=1, keepdims=True)) * w; P /= P.sum(axis=1, keepdims=True); C = np.cumsum(P, axis=1)
    tot_n = sum(n for _, n, _ in vals); tot_x = sum(x for _, _, x in vals)
    for j, (nm, n, x) in enumerate(vals):
        pm = float(np.sum(P[j] * dgrid)) - mu_h
        lo = dgrid[int(np.searchsorted(C[j], 0.025))] - mu_h; hi = dgrid[int(np.searchsorted(C[j], 0.975))] - mu_h
        f = lambda d: (1 - expit(logit(m1["pA"]) + d), expit(logit(c_) + d))
        sj, cj = f(pm); slo, clo = f(lo); shi, chi_ = f(hi)
        rows_strict.append([net, nm, n, x, r(x / n, 4), r(pm, 4), r(lo, 4), r(hi, 4),
                            r(sj), r(shi), r(slo), r(cj), r(clo), r(chi_)])
    S["strictness"] = {"validators": len(vals), "contested_votes": tot_n, "disagree_votes": tot_x,
                       "pooled_disagree_share": r(tot_x / tot_n), "sigma_logit": r(sg_h), "mu_offset": r(mu_h),
                       "LR_heterogeneity_vs_one_shared_accuracy": r(LRh), "p_boundary_halved": r(0.5 * chi2_sf(max(LRh, 0), 1), 4),
                       "note": "threshold-shift constraint: logit P(disagree | class) = class baseline + shift_j"}
    S["strictness"]["implied_sensitivity_range"] = [r(min(row[8] for row in rows_strict if row[0] == net)), r(max(row[8] for row in rows_strict if row[0] == net))]
    S["strictness"]["implied_specificity_range"] = [r(min(row[11] for row in rows_strict if row[0] == net)), r(max(row[11] for row in rows_strict if row[0] == net))]

    # ---- per-address specificity proxy (speed-vs-dissent): P(dissent | most other seats dissent)
    am = list(csv.DictReader(open(rj("..", "speed-vs-dissent", "data", f"against_majority_{spd}.csv"))))
    summary["inputs"][f"speed-vs-dissent/data/against_majority_{spd}.csv"] = {"rows": len(am)}
    ta = sum(int(x["agreed"]) for x in am); td = sum(int(x["dissented"]) for x in am)
    def wilson(x, n, z=1.959964):
        if n == 0: return (None, None)
        p = x / n; d = 1 + z * z / n; c0 = (p + z * z / (2 * n)) / d; h = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / d
        return (max(0.0, c0 - h), min(1.0, c0 + h))
    n15 = 0; rates15 = []
    for x in am:
        a, d_ = int(x["agreed"]), int(x["dissented"]); n = a + d_; lo, hi = wilson(d_, n)
        rows_spec.append([net, x["validator"], int(x["seats_where_majority_of_others_dissent"]), a, d_, int(x["timeout_or_other"]),
                          r(d_ / n, 4) if n else None, r(lo, 4), r(hi, 4)])
        if n >= 15: n15 += 1; rates15.append(d_ / n)
    S["specificity_proxy"] = {"addresses": len(am), "votes_cast": ta + td, "dissented": td, "pooled": r(td / (ta + td)),
                              "pooled_wilson_95": [r(v, 4) for v in wilson(td, ta + td)],
                              "addresses_with_15plus_votes": n15,
                              "range_15plus": [r(min(rates15), 4), r(max(rates15), 4)] if rates15 else None,
                              "median_15plus": r(float(np.median(rates15)), 4) if rates15 else None}

    # ---- committee size
    def table(model, pA, pN, rhoN, pi):
        prev = None; out = {}
        for n in SIZES + BIG:
            fr, fa_ = maj_err(n, pA, pN, rhoN); e = pi * fr + (1 - pi) * fa_
            t, et, frt, fat = best_threshold(n, pi, pA, pN, rhoN)
            if n in SIZES:
                rows_comm.append([net, model, n, r(fa_), r(fr), r(e), r(prev[0] - fa_) if prev else None, r(prev[1] - e) if prev else None,
                                  r((prev[0] - fa_) / 2) if prev else None])
                rows_thr.append([net, model, n, n // 2 + 1, r(e), t, r(et), r(fat), r(frt)])
                prev = (fa_, e)
            else:
                rows_big.append([net, model, n, r(fa_), r(fr), r(e)])
            out[n] = {"false_accept": r(fa_), "false_reject": r(fr), "overall": r(e), "best_threshold": t, "overall_at_best_threshold": r(et),
                      "false_accept_at_best_threshold": r(fat), "false_reject_at_best_threshold": r(frt)}
        return out
    Cm = {}
    Cm["independent"] = table("independent_shared", m1["pA"], m1["pN"], 0.0, m1["pi"])
    rhoN_c, rhoA_c = max(rn[2], 0.0), max(ra[2], 0.0)
    def table_c(n_list):
        prev = None; out = {}
        for n in n_list:
            fr, fa_ = maj_err(n, m1["pA"], m1["pN"], rhoN_c, rhoA_c); e = m1["pi"] * fr + (1 - m1["pi"]) * fa_
            if n in SIZES:
                rows_comm.append([net, "common_shock_calibrated", n, r(fa_), r(fr), r(e), r(prev[0] - fa_) if prev else None, r(prev[1] - e) if prev else None,
                                  r((prev[0] - fa_) / 2) if prev else None]); prev = (fa_, e)
            else: rows_big.append([net, "common_shock_calibrated", n, r(fa_), r(fr), r(e)])
            out[n] = {"false_accept": r(fa_), "false_reject": r(fr), "overall": r(e)}
        return out
    Cm["common_shock_calibrated"] = table_c(SIZES + BIG)
    Cm["common_shock_calibrated"]["rho_N"] = r(rhoN_c); Cm["common_shock_calibrated"]["rho_A"] = r(rhoA_c)
    Cm["common_shock_calibrated"]["false_accept_floor_large_n"] = r(beta_cdf_half(m1["pN"], rhoN_c))
    def three(n, t=None):
        if t is None: t = n // 2 + 1
        acc_split = float(binom_pmf(n, m3["p"][1])[:t].sum()); acc_rej = float(binom_pmf(n, m3["p"][2])[:t].sum())
        fr = float(binom_pmf(n, m3["p"][0])[t:].sum())
        fa_ = (m3["w"][1] * acc_split + m3["w"][2] * acc_rej) / wN3
        return fr, fa_, acc_split, acc_rej
    prev = None; Cm["three_class"] = {}
    for n in SIZES + BIG:
        fr, fa_, a_s, a_r = three(n); e = m3["w"][0] * fr + wN3 * fa_
        if n in SIZES:
            rows_comm.append([net, "three_class_split_counted_not_acceptable", n, r(fa_), r(fr), r(e), r(prev[0] - fa_) if prev else None,
                              r(prev[1] - e) if prev else None, r((prev[0] - fa_) / 2) if prev else None]); prev = (fa_, e)
        else: rows_big.append([net, "three_class_split_counted_not_acceptable", n, r(fa_), r(fr), r(e)])
        Cm["three_class"][n] = {"false_accept": r(fa_), "false_reject": r(fr), "overall": r(e), "p_accept_split_round": r(a_s), "p_accept_rejected_round": r(a_r)}
    Cm["three_class"]["false_accept_floor_large_n"] = r(m3["w"][1] / wN3 if m3["p"][1] < 0.5 else 0.0)
    def fb_generic(fn, lim, which):
        for n in range(1, 502, 2):
            fr, fa_, e = fn(n)
            if (fa_ if which == "fa" else e) < lim: return n
        return None
    f_ind = lambda n: (lambda fr, fa_: (fr, fa_, m1["pi"] * fr + (1 - m1["pi"]) * fa_))(*maj_err(n, m1["pA"], m1["pN"]))
    f_cs = lambda n: (lambda fr, fa_: (fr, fa_, m1["pi"] * fr + (1 - m1["pi"]) * fa_))(*maj_err(n, m1["pA"], m1["pN"], rhoN_c, rhoA_c))
    f_3 = lambda n: (lambda fr, fa_, a, b: (fr, fa_, m3["w"][0] * fr + wN3 * fa_))(*three(n))
    Cm["size_needed"] = {nm: {f"{w}_below_{lim}": fb_generic(fn, lim, w) for w in ("fa", "overall") for lim in (0.01, 0.001)}
                         for nm, fn in (("independent", f_ind), ("common_shock_calibrated", f_cs), ("three_class", f_3))}
    Cm["size_needed"]["search_limit_seats"] = 501
    Cm["single_validator_overall_error"] = r(1 - (m1["pi"] * (1 - m1["pA"]) + (1 - m1["pi"]) * m1["pN"]))
    # size needed under independence at the ends of the bootstrap interval for specificity (false accept depends on specificity only)
    def need_fa(pN, lim=0.01):
        for n in range(1, 502, 2):
            if float(binom_pmf(n, pN)[:n // 2 + 1].sum()) < lim: return n
        return None
    Cm["size_needed"]["independent_fa_below_0.01_at_specificity_interval_ends"] = {
        "specificity_lo": ci["spec"][0], "seats_at_lo": need_fa(ci["spec"][0]), "specificity_hi": ci["spec"][1], "seats_at_hi": need_fa(ci["spec"][1])}
    # the common-shock model is calibrated by moments, not fitted; check it against the five-seat table it was calibrated on
    p_cs = m1["pi"] * bb_pmf(5, m1["pA"], rhoA_c) + (1 - m1["pi"]) * bb_pmf(5, m1["pN"], rhoN_c)
    Cm["common_shock_calibrated"]["five_seat_check"] = {
        "G2_vs_observed": r(g2(comp, p_cs)), "expected_counts": [r(R * x, 5) for x in p_cs],
        "note": "parameters are calibrated by moments, not maximum likelihood, so G2 has no exact reference distribution"}
    # alternative common shock with the same mean and pairwise correlation: two equally likely values mu +/- sd (class N only)
    sd2 = math.sqrt(rhoN_c * m1["pN"] * (1 - m1["pN"])); lo2, hi2 = m1["pN"] - sd2, m1["pN"] + sd2
    assert 0 < lo2 and hi2 < 1
    def fa_two_point(n, t=None):
        if t is None: t = n // 2 + 1
        return 0.5 * float(binom_pmf(n, lo2)[:t].sum()) + 0.5 * float(binom_pmf(n, hi2)[:t].sum())
    lim2 = 0.5 * (lo2 < 0.5) + 0.5 * (hi2 < 0.5)
    Cm["common_shock_two_point"] = {"p_disagree_low": r(lo2), "p_disagree_high": r(hi2), "weight_each": 0.5,
                                    "false_accept": {n: r(fa_two_point(n)) for n in SIZES + BIG}, "false_accept_limit_large_n": r(lim2),
                                    "false_accept_five_seats_threshold_two": r(fa_two_point(5, 2)),
                                    "note": "same mean and pairwise correlation within class N as the beta common shock; only the shape differs"}
    for n in SIZES + BIG:
        rows_alt.append([net, "common_shock_beta", n, r(maj_err(n, m1["pA"], m1["pN"], rhoN_c, rhoA_c)[1])])
        rows_alt.append([net, "common_shock_two_point", n, r(fa_two_point(n))])
    rows_alt.append([net, "common_shock_beta", "limit", Cm["common_shock_calibrated"]["false_accept_floor_large_n"]])
    rows_alt.append([net, "common_shock_two_point", "limit", r(lim2)])
    # 'reject at two or more disagree votes' under each model, and what it would have changed in the observed table
    T2 = {}
    for n in (5, 7, 9, 11, 13):
        fr_m, fa_m = maj_err(n, m1["pA"], m1["pN"]); fr_t, fa_t = maj_err(n, m1["pA"], m1["pN"], thr=2)
        trip = {"independent_shared": (fa_m, fa_t, fr_t)}
        fr_m, fa_m = maj_err(n, m1["pA"], m1["pN"], rhoN_c, rhoA_c); fr_t, fa_t = maj_err(n, m1["pA"], m1["pN"], rhoN_c, rhoA_c, thr=2)
        trip["common_shock_calibrated"] = (fa_m, fa_t, fr_t)
        fr_m, fa_m, _, _ = three(n); fr_t, fa_t, _, _ = three(n, 2)
        trip["three_class_split_counted_not_acceptable"] = (fa_m, fa_t, fr_t)
        for mdl, (a_, b_, c2) in trip.items():
            rows_thr2.append([net, mdl, n, r(a_), r(b_), r(c2)])
            T2.setdefault(mdl, {})[n] = {"false_accept_majority": r(a_), "false_accept_threshold_two": r(b_), "false_reject_threshold_two": r(c2)}
    T2["observed_five_seat"] = {
        "complete_rounds_with_two_or_more_disagree": int(comp[2:].sum()), "of_those_accepted_3_2": int(comp[2]),
        "share_accepted": r(comp[2] / comp[2:].sum(), 4), "extra_rejections_share_of_complete_rounds": r(comp[2] / R, 4),
        "timeout_rounds_with_exactly_two_disagree_outcome_unknown": int(with_to[2])}
    Cm["threshold_two"] = T2
    S["committee"] = Cm

    # ---- heterogeneous validators: equal-weight majority vs log-odds weights (independent votes, shift model)
    rngh = np.random.default_rng(SEED + 100 + (0 if net == "bradbury" else 1))
    DRAWS = 1500
    for n in SIZES:
        bits = ((np.arange(2 ** n)[:, None] >> np.arange(n)) & 1).astype(float)      # 1 = disagree
        kk = bits.sum(axis=1)
        acc = {q: [0.0, 0.0] for q in ("majority", "nitzan_paroush", "bayes")}
        for _ in range(DRAWS):
            d = rngh.normal(0, sg_h, n)
            pAj = 1 / (1 + np.exp(-(logit(m1["pA"]) + d))); pNj = 1 / (1 + np.exp(-(logit(c_) + d)))
            lA = bits @ np.log(pAj) + (1 - bits) @ np.log(1 - pAj); lN = bits @ np.log(pNj) + (1 - bits) @ np.log(1 - pNj)
            PA, PN = np.exp(lA), np.exp(lN)
            accj = pi_ * (1 - pAj) + (1 - pi_) * pNj; wj = np.log(accj / (1 - accj))
            rules = {"majority": kk > n / 2,
                     "nitzan_paroush": (bits * 2 - 1) @ wj > 0,
                     "bayes": lN + math.log(1 - pi_) > lA + math.log(pi_)}
            for q, rej in rules.items():
                acc[q][0] += PA[rej].sum(); acc[q][1] += PN[~rej].sum()
        for q in acc:
            fr, fa_ = acc[q][0] / DRAWS, acc[q][1] / DRAWS
            rows_w.append([net, n, q, r(fa_), r(fr), r(pi_ * fr + (1 - pi_) * fa_), DRAWS])
            S.setdefault("weighted_voting", {}).setdefault(str(n), {})[q] = {"false_accept": r(fa_), "false_reject": r(fr), "overall": r(pi_ * fr + (1 - pi_) * fa_)}
    summary["deployments"][net] = S

summary["genlayer"] = {"first_round_seats": 5, "appeal_seats": 7, "recomputation_seats": 11,
                       "source": "docs.genlayer.com appeal-process page (read 2026-12-03) and ../committee-capture",
                       "bradbury_appeals": json.load(open(rj("..", "full-history", "data", "stats.json")))["bradbury"]["appeals"]["count"],
                       "bradbury_appeals_overturned": json.load(open(rj("..", "full-history", "data", "stats.json")))["bradbury"]["appeals"]["overturned"],
                       "d3_seven_seat_appeals": json.load(open(rj("..", "full-history", "data", "stats.json")))["d3"]["appeals"]["outcomes_7"]}

wcsv("inputs_split_counts.csv", ["deployment", "disagree_votes", "rounds_no_timeout", "rounds_with_timeout"], rows_inputs)
wcsv("model_fits.csv", ["deployment", "model", "description", "n_params", "loglik", "AIC", "BIC", "G2_vs_saturated", "df", "p_value", "parameters"]
     + [f"expected_rounds_{k}_disagree" for k in range(6)], rows_fits)
wcsv("em_restarts.csv", ["deployment", "restart", "start_pi", "start_pA", "start_pN", "end_pi_raw", "end_pA_raw", "end_pN_raw", "loglik",
                         "label_switched", "share_acceptable", "sensitivity", "specificity"], rows_restart)
wcsv("bootstrap_ci.csv", ["deployment", "model", "quantity", "replicates", "ci_2.5", "ci_97.5"], rows_boot)
wcsv("profile_specificity.csv", ["deployment", "specificity_fixed", "loglik", "two_delta_loglik", "share_acceptable", "sensitivity"], rows_prof)
wcsv("posterior_by_split.csv", ["deployment", "disagree_votes", "rounds", "majority_outcome", "p_not_acceptable_two_class", "p_acceptable_three_class", "p_split_three_class", "p_rejected_three_class"], rows_post)
wcsv("residual_correlation.csv", ["deployment", "conditioning", "p_disagree", "pairwise_correlation"], rows_resid)
wcsv("timeouts_three_response.csv", ["deployment", "model", "share_acceptable", "A_agree", "A_disagree", "A_timeout", "N_agree", "N_disagree", "N_timeout",
                                     "sensitivity_among_votes_cast", "specificity_among_votes_cast", "loglik", "n_params", "G2_vs_saturated", "df", "p_value"], rows_three)
wcsv("timeouts_margin_check.csv", ["deployment", "model", "timeouts_in_round", "observed_rounds", "predicted_rounds"], rows_tmarg)
wcsv("validator_strictness.csv", ["deployment", "validator", "contested_votes", "disagree_votes", "raw_disagree_share", "shift_logit", "shift_lo", "shift_hi",
                                  "constraint_implied_sensitivity", "constraint_implied_sensitivity_lo", "constraint_implied_sensitivity_hi",
                                  "constraint_implied_specificity", "constraint_implied_specificity_lo", "constraint_implied_specificity_hi"], rows_strict)
wcsv("validator_specificity_proxy.csv", ["deployment", "validator_address", "seats_where_majority_of_others_dissent", "agreed", "dissented", "timeout_or_other",
                                         "dissent_share_of_votes_cast", "wilson_lo", "wilson_hi"], rows_spec)
wcsv("committee_error.csv", ["deployment", "model", "seats", "false_accept_given_not_acceptable", "false_reject_given_acceptable", "overall_wrong",
                             "gain_false_accept_vs_previous_size", "gain_overall_vs_previous_size", "gain_false_accept_per_added_seat"], rows_comm)
wcsv("committee_error_large.csv", ["deployment", "model", "seats", "false_accept_given_not_acceptable", "false_reject_given_acceptable", "overall_wrong"], rows_big)
wcsv("threshold_rules.csv", ["deployment", "model", "seats", "majority_threshold", "overall_wrong_majority", "best_threshold_disagree_votes",
                             "overall_wrong_best", "false_accept_best", "false_reject_best"], rows_thr)
wcsv("threshold_two_by_model.csv", ["deployment", "model", "seats", "false_accept_majority", "false_accept_threshold_two", "false_reject_threshold_two"], rows_thr2)
wcsv("common_shock_shapes.csv", ["deployment", "model", "seats", "false_accept_given_not_acceptable"], rows_alt)
wcsv("weighted_vs_equal.csv", ["deployment", "seats", "rule", "false_accept", "false_reject", "overall_wrong", "committee_draws"], rows_w)
json.dump(summary, open(os.path.join(OUT, "summary.json"), "w"), indent=1)
print("wrote", OUT)
for net in ("bradbury", "d3"):
    S = summary["deployments"][net]
    print(net, json.dumps({k: S[k] for k in ("rounds_complete_no_timeout", "complete_split_counts_0_to_5_disagree", "two_class_shared", "three_class", "one_accuracy", "lr_tests", "em_restarts", "conditional_independence", "profile_specificity", "strictness", "specificity_proxy")}, indent=None))
    print(json.dumps(S["fits"])); print(json.dumps(S["timeouts"])); print(json.dumps(S["committee"])); print(json.dumps(S["weighted_voting"]))
