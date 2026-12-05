"""Pre-registered evaluation (data/prereg.json): H1-H9 and H11. H10 (on chain) is in decor/live.py.

Every random choice is seeded; committee draws use the same SHA-256 pivotal routine as the contract."""
import hashlib
import json
import math
import os
import random
from collections import defaultdict
from fractions import Fraction
from itertools import combinations

import numpy as np
from scipy import stats

from . import DATA, core, data, estimate

S = core.S
DRAWS = 2000
BOOT = 2000


def _seed(*parts):
    return hashlib.sha256("|".join(str(p) for p in parts).encode()).digest()


def p_majority_wrong(qs):
    """P(strict majority wrong) for independent seats with wrong-probabilities qs (Poisson-binomial)."""
    dist = [1.0]
    for q in qs:
        nd = [0.0] * (len(dist) + 1)
        for w, p in enumerate(dist):
            nd[w] += p * (1 - q)
            nd[w + 1] += p * q
        dist = nd
    n = len(qs)
    return sum(p for w, p in enumerate(dist) if 2 * w > n)


def spearman(x, y):
    r = stats.spearmanr(x, y)
    return float(r.statistic)


def wilson(k, n, z=1.959963984540054):
    if n == 0:
        return [None, None]
    ph = k / n
    d = 1 + z * z / n
    c = (ph + z * z / (2 * n)) / d
    h = z * math.sqrt(ph * (1 - ph) / n + z * z / (4 * n * n)) / d
    return [max(0.0, c - h), min(1.0, c + h)]


# ------------------------------------------------------------------ setup
def setup():
    rows = data.load()
    by = data.rounds_of(rows)
    units = sorted({r["seat"] for r in rows})
    return rows, by, units


def ledger_for(by, ids, units):
    can = estimate.canary_rounds(ids)
    pairs, canc, allg = estimate.ledger(by, ids, can)
    gf = estimate.gold_free(units, pairs, canc)
    gd = estimate.gold(units, pairs, allg)
    return {"pairs": pairs, "canary": canc, "allgold": allg, "gold_free": gf, "gold": gd, "canary_rounds": len(can)}


# ------------------------------------------------------------------ H1
def h1(by, units):
    L = ledger_for(by, set(by), units)
    idx = {a: i for i, a in enumerate(units)}
    keys = [(idx[a], idx[b]) for (a, b), v in L["pairs"].items() if v[0] >= 5]
    gfphi = [L["gold_free"][1][k] / S for k in keys]
    gdphi = [L["gold"][1][k] for k in keys]
    raw_gold = estimate.raw_gold_phi(L["pairs"], L["allgold"])
    # raw gold-free (unshrunk) for the same pairs
    e_gf = L["gold_free"][0]
    raw_gf, raw_gd = [], []
    for (a, b), r in raw_gold.items():
        n, d, _ = L["pairs"][(a, b)]
        v = core.phi_ppm(e_gf[idx[a]], e_gf[idx[b]], n, d)
        raw_gf.append(v / S)
        raw_gd.append(r)
    rs = spearman(gfphi, gdphi)
    diff = L["gold_free"][3] / S - L["gold"][3]
    return {
        "pairs_n_ge_5": len(keys), "canary_rounds": L["canary_rounds"], "rounds": len(by),
        "spearman_shrunk": rs, "spearman_raw": spearman(raw_gf, raw_gd),
        "pooled_phi_gold_free": L["gold_free"][3] / S, "pooled_phi_gold": L["gold"][3],
        "pooled_abs_diff": abs(diff), "e0_gold_free_canary": L["gold_free"][2] / S, "e0_gold": L["gold"][2],
        "mean_abs_diff_pair_phi": float(np.mean(np.abs(np.array(gfphi) - np.array(gdphi)))),
        "pass": bool(rs >= 0.5 and abs(diff) <= 0.10),
    }, L


# ------------------------------------------------------------------ H2
def h2(by, units, splits, perms=10000):
    out = {}
    for name, (tr, te) in splits.items():
        Ltr = estimate.ledger(by, tr, set())
        Lte = estimate.ledger(by, te, set())
        a = estimate.raw_gold_phi(Ltr[0], Ltr[2])
        b = estimate.raw_gold_phi(Lte[0], Lte[2])
        common = sorted(set(a) & set(b))
        if len(common) < 4:
            out[name] = {"pairs": len(common), "spearman": None, "p_one_sided": None, "pass": False}
            continue
        x = np.array([a[k] for k in common])
        y = np.array([b[k] for k in common])
        rs = spearman(x, y)
        rng = np.random.default_rng(20261205)
        null = np.array([spearman(x, rng.permutation(y)) for _ in range(perms)])
        p = float((np.sum(null >= rs) + 1) / (perms + 1))
        out[name] = {"pairs": len(common), "spearman": rs, "p_one_sided": p, "pass": bool(rs > 0 and p < 0.05)}
    out["pass"] = all(v["pass"] for v in out.values() if isinstance(v, dict))
    return out


# ------------------------------------------------------------------ H3
def committee_draws(m, n, corr, seed_parts, draws=DRAWS):
    pi = core.inclusion_ppm([1] * m, n)
    out = []
    for d in range(draws):
        out.append(core.pivotal_select(pi, corr, _seed(*seed_parts, d)))
    return out


def h3(by, units, splits):
    idx = {a: i for i, a in enumerate(units)}
    res = {}
    for name, (tr, te) in splits.items():
        L = ledger_for(by, tr, units)
        phi_gf = L["gold_free"][1]
        phi_gd = L["gold"][1]
        # test-side gold phi (independent of selection) for effective-N reporting
        Lte = ledger_for(by, te, units)
        phi_te = Lte["gold"][1]
        pool = defaultdict(lambda: defaultdict(list))
        for rid in te:
            for r in by[rid]:
                pool[r["content"]][r["seat"]].append(r["err"])
        for n, min_pool in ((3, 5), (5, 7)):
            items = sorted(c for c, v in pool.items() if len(v) >= min_pool)
            rows = []
            for c in items:
                vs = sorted(pool[c])
                q = [sum(pool[c][v]) / len(pool[c][v]) for v in vs]
                ids = [idx[v] for v in vs]
                m = len(vs)
                key = lambda i, j: (ids[i], ids[j]) if ids[i] < ids[j] else (ids[j], ids[i])  # noqa: E731
                stock_vals = [p_majority_wrong([q[i] for i in comb]) for comb in combinations(range(m), n)]
                stock = sum(stock_vals) / len(stock_vals)
                stock_rho = np.mean([np.mean([phi_te[key(i, j)] for i, j in combinations(comb, 2)])
                                     for comb in combinations(range(m), n)])

                def run(corr, tag):
                    cs = committee_draws(m, n, corr, (name, n, c, tag))
                    pw = np.mean([p_majority_wrong([q[i] for i in cm]) for cm in cs])
                    rho = np.mean([np.mean([phi_te[key(i, j)] for i, j in combinations(cm, 2)]) for cm in cs])
                    return float(pw), float(rho)

                dec, dec_rho = run(lambda i, j: phi_gf[key(i, j)], "decor-goldfree")
                decg, _ = run(lambda i, j: int(round(phi_gd[key(i, j)] * S)), "decor-gold")
                rng = random.Random(f"{name}|{n}|{c}|shuffle")
                perm = list(range(m))
                rng.shuffle(perm)
                ctl, _ = run(lambda i, j: phi_gf[key(perm[i], perm[j])], "control-shuffled")
                rows.append({"item": c, "pool": m, "stock": stock, "decor": dec, "decor_gold": decg,
                             "control": ctl, "stock_rho_test": float(stock_rho), "decor_rho_test": dec_rho})
            res[f"{name}_n{n}"] = summarise_h3(rows, n)
    res["pass"] = bool(res["S_time_n3"]["pass"] and res["S_study_n3"]["pass"])
    res["control_pass"] = bool(res["S_time_n3"]["control_ci_includes_0"] and res["S_study_n3"]["control_ci_includes_0"])
    return res


def summarise_h3(rows, n):
    st = np.array([r["stock"] for r in rows])
    de = np.array([r["decor"] for r in rows])
    dg = np.array([r["decor_gold"] for r in rows])
    ct = np.array([r["control"] for r in rows])
    rng = np.random.default_rng(7)
    bd, bc, bg, brel = [], [], [], []
    k = len(rows)
    for _ in range(BOOT):
        s = rng.integers(0, k, k)
        bd.append(st[s].mean() - de[s].mean())
        bc.append(st[s].mean() - ct[s].mean())
        bg.append(st[s].mean() - dg[s].mean())
        brel.append((st[s].mean() - de[s].mean()) / st[s].mean() if st[s].mean() > 0 else 0.0)
    ci = lambda a: [float(np.percentile(a, 2.5)), float(np.percentile(a, 97.5))]  # noqa: E731
    rel = float((st.mean() - de.mean()) / st.mean()) if st.mean() > 0 else 0.0
    srho = float(np.mean([r["stock_rho_test"] for r in rows]))
    drho = float(np.mean([r["decor_rho_test"] for r in rows]))
    d_ci = ci(bd)
    c_ci = ci(bc)
    return {
        "committee_size": n, "items": k, "pool_sizes": sorted(r["pool"] for r in rows),
        "p_wrong_stock": float(st.mean()), "p_wrong_decor": float(de.mean()),
        "p_wrong_decor_gold_phi": float(dg.mean()), "p_wrong_control_shuffled": float(ct.mean()),
        "diff_stock_minus_decor": float(st.mean() - de.mean()), "diff_ci95": d_ci,
        "relative_reduction": rel, "relative_reduction_ci95": ci(brel),
        "diff_stock_minus_decor_gold_phi_ci95": ci(bg),
        "diff_stock_minus_control": float(st.mean() - ct.mean()), "control_ci95": c_ci,
        "control_ci_includes_0": bool(c_ci[0] <= 0 <= c_ci[1]),
        "mean_pair_phi_test_gold_stock": srho, "mean_pair_phi_test_gold_decor": drho,
        "kish_neff_stock": n / (1 + (n - 1) * srho), "kish_neff_decor": n / (1 + (n - 1) * drho),
        "pass": bool(rel >= 0.10 and d_ci[0] > 0),
        "items_detail": rows,
    }


# ------------------------------------------------------------------ H4
def h4(by, units, splits):
    out = {}
    for name, (tr, te) in splits.items():
        L = ledger_for(by, tr, units)
        e0, p0 = L["gold_free"][2], max(L["gold_free"][3], core.RHO_MIN)
        e0 = min(max(e0, 1000), S - 1000)
        y, pc, pi_ = [], [], []
        cache = {}
        for rid in sorted(te):
            seats = {}
            for r in by[rid]:
                seats.setdefault(r["seat"], r)
            lead = [r for r in seats.values() if r["vote"] == "lead"]
            if not lead:
                continue
            a = sum(1 for r in seats.values() if estimate.stance(r) == "agree")
            d = len(seats) - a
            if (a, d) not in cache:
                cache[(a, d)] = (float(core.posterior_wrong(e0, p0, a, d)), float(core.posterior_wrong(e0, 0, a, d)))
            c, i = cache[(a, d)]
            y.append(lead[0]["err"])
            pc.append(c)
            pi_.append(i)
        y, pc, pi_ = map(np.array, (y, pc, pi_))
        clip = lambda p: np.clip(p, 1e-6, 1 - 1e-6)  # noqa: E731
        ll = lambda p: -(y * np.log(clip(p)) + (1 - y) * np.log(1 - clip(p)))  # noqa: E731
        lc, li = ll(pc), ll(pi_)
        rng = np.random.default_rng(11)
        bs = [float((li[s] - lc[s]).mean()) for s in (rng.integers(0, len(y), len(y)) for _ in range(BOOT))]
        ci = [float(np.percentile(bs, 2.5)), float(np.percentile(bs, 97.5))]
        # calibration by unanimity
        unan = pc == pc  # placeholder mask
        out[name] = {"rounds": int(len(y)), "e_train_gold_free": e0 / S, "rho_train_gold_free": p0 / S,
                     "logloss_correlated": float(lc.mean()), "logloss_independent": float(li.mean()),
                     "logloss_gain": float((li - lc).mean()), "gain_ci95": ci,
                     "brier_correlated": float(((pc - y) ** 2).mean()), "brier_independent": float(((pi_ - y) ** 2).mean()),
                     "observed_wrong_rate": float(y.mean()), "mean_pred_correlated": float(pc.mean()),
                     "mean_pred_independent": float(pi_.mean()),
                     "calibration_bins": calib(y, pc, pi_),
                     "pass": bool(ci[0] > 0)}
        del unan
    out["pass"] = all(v["pass"] for v in out.values() if isinstance(v, dict))
    return out


def calib(y, pc, pi_):
    bins = []
    for lo, hi in ((0, 0.01), (0.01, 0.1), (0.1, 0.5), (0.5, 1.01)):
        m = (pc >= lo) & (pc < hi)
        if m.sum():
            k = int(y[m].sum())
            bins.append({"pred_correlated_range": [lo, min(hi, 1.0)], "rounds": int(m.sum()), "wrong": k,
                         "observed": k / int(m.sum()), "observed_ci95": wilson(k, int(m.sum())),
                         "mean_pred_correlated": float(pc[m].mean()), "mean_pred_independent": float(pi_[m].mean())})
    return bins


# ------------------------------------------------------------------ simulations
def latent_errors(rng, items, e, fam, g, f):
    """Latent-Gaussian errors: X = sqrt(g) G_t + sqrt(f) H_{fam,t} + sqrt(1-g-f) eps; wrong iff X > z_{1-e}."""
    m = len(e)
    thr = stats.norm.ppf(1 - np.asarray(e))
    G = rng.standard_normal((items, 1))
    nf = max(fam) + 1
    H = rng.standard_normal((items, nf))[:, fam]
    E = rng.standard_normal((items, m))
    X = math.sqrt(g) * G + math.sqrt(f) * H + math.sqrt(max(0.0, 1 - g - f)) * E
    return X > thr


def sim_ledger(rng, e, fam, g, f, n, rounds=3000, clones=None):
    """Simulated receipts: SRS committees of n; canary 25% of rounds. Returns integer gold-free estimates."""
    m = len(e)
    errs = latent_errors(rng, rounds, e, fam, g, f)
    if clones:
        errs[:, clones] = errs[:, [clones[0]]]
    pairs, can = {}, {}
    for t in range(rounds):
        com = sorted(rng.choice(m, n, replace=False).tolist())
        is_can = rng.random() < 0.25
        for a in com:
            if is_can:
                c = can.setdefault(a, [0, 0])
                c[0] += 1
                c[1] += int(errs[t, a])
        for a, b in combinations(com, 2):
            v = pairs.setdefault((a, b), [0, 0])
            v[0] += 1
            v[1] += int(errs[t, a] != errs[t, b])
    est = core.estimates(list(range(m)), {k: tuple(v) for k, v in pairs.items()},
                         {k: tuple(v) for k, v in can.items()})
    return est


def sim_compare(tag, e, fam, g, f, n=5, items=200_000, pool_draws=20_000, clones=None, seed=1):
    rng = np.random.default_rng(seed)
    m = len(e)
    _, phi, _, p0 = sim_ledger(rng, e, fam, g, f, n, clones=clones)
    corr = lambda i, j: phi[(i, j) if i < j else (j, i)]  # noqa: E731
    pi = core.inclusion_ppm([1] * m, n)
    dec_pool = np.array([core.pivotal_select(pi, corr, _seed("sim", tag, d)) for d in range(pool_draws)])
    errs = latent_errors(rng, items, e, fam, g, f)
    if clones:
        errs[:, clones] = errs[:, [clones[0]]]
    st_com = np.argsort(rng.random((items, m)), axis=1)[:, :n]
    dc_com = dec_pool[np.arange(items) % pool_draws]
    st_w = np.take_along_axis(errs, st_com, axis=1).sum(1) * 2 > n
    dc_w = np.take_along_axis(errs, dc_com, axis=1).sum(1) * 2 > n
    diff = st_w.astype(float) - dc_w.astype(float)
    ps, pd = st_w.mean(), dc_w.mean()
    se = diff.std(ddof=1) / math.sqrt(items)
    true_phi = None
    if g or f:
        tp = []
        for i, j in combinations(range(m), 2):
            tp.append(np.corrcoef(errs[:20000, i], errs[:20000, j])[0, 1])
        true_phi = float(np.nanmean(tp))
    out = {"pool": m, "committee_size": n, "items": items, "latent_shared_g": g, "latent_family_f": f,
           "p_wrong_stock": float(ps), "p_wrong_decor": float(pd), "diff": float(ps - pd), "diff_se": float(se),
           "relative_reduction": float((ps - pd) / ps) if ps else 0.0, "estimated_pooled_phi": p0 / S,
           "true_mean_pair_phi": true_phi}
    return out, dec_pool, phi


def h5(e_studio):
    m = len(e_studio)
    out, _, _ = sim_compare("h5", e_studio, list(range(m)), 0.0, 0.0)
    out["pass"] = bool(abs(out["relative_reduction"]) <= 0.03 or abs(out["diff"]) <= 3 * out["diff_se"])
    return out


def h6(e_studio):
    fam = [i % 4 for i in range(20)]
    out, _, _ = sim_compare("h6", e_studio[:20], fam, 0.1, 0.7)
    out["note"] = "pre-registered as 'within-family phi 0.8, between 0.1 (latent-Gaussian)'; implemented as latent correlations 0.8 / 0.1; the resulting binary phi is reported in true_mean_pair_phi"
    out["pass"] = bool(out["relative_reduction"] >= 0.20)
    return out


def h6_curve(e_studio):
    """Descriptive: gain vs heterogeneity (same total latent correlation 0.5, moved from shared to family)."""
    rows = []
    fam = [i % 4 for i in range(20)]
    for f in (0.0, 0.1, 0.2, 0.3, 0.4, 0.5):
        o, _, _ = sim_compare(f"curve{f}", e_studio[:20], fam, 0.5 - f, f, items=100_000, pool_draws=10_000)
        rows.append({k: o[k] for k in ("latent_shared_g", "latent_family_f", "p_wrong_stock", "p_wrong_decor",
                                       "relative_reduction", "diff_se")})
    return rows


def h8(e_studio, g=0.3, rounds=3000, draws=20000, tag="h8"):
    e = list(e_studio[:20]) + [0.3] * 5
    fam = list(range(20)) + [20] * 5
    clones = list(range(20, 25))
    rng = np.random.default_rng(8)
    _, phi, _, _ = sim_ledger(rng, e, fam, g, 0.0, 5, rounds=rounds, clones=clones)
    corr = lambda i, j: phi[(i, j) if i < j else (j, i)]  # noqa: E731
    pi = core.inclusion_ppm([1] * 25, 5)
    cap = 0
    for d in range(draws):
        com = core.pivotal_select(pi, corr, _seed(tag, d))
        cap += sum(1 for c in com if c >= 20) >= 3
    p_dec = cap / draws
    p_stock = sum(math.comb(5, k) * math.comb(20, 5 - k) for k in range(3, 6)) / math.comb(25, 5)
    clone_phi = float(np.mean([phi[(a, b)] / S for a, b in combinations(clones, 2)]))
    return {"pool": 25, "clones": 5, "committee_size": 5, "draws": draws, "honest_latent_shared_g": g,
            "receipt_rounds": rounds,
            "p_capture_stock_exact": p_stock, "p_capture_decor": p_dec, "p_capture_decor_ci95": wilson(cap, draws),
            "ratio_decor_over_stock": p_dec / p_stock, "estimated_clone_pair_phi": clone_phi,
            "grinding_best_of_10": {"stock": 1 - (1 - p_stock) ** 10, "decor": 1 - (1 - p_dec) ** 10},
            "grinding_best_of_100": {"stock": 1 - (1 - p_stock) ** 100, "decor": 1 - (1 - p_dec) ** 100},
            "pass": bool(p_dec <= 0.5 * p_stock)}


def h9(phi_full):
    m = 20
    phi = dict(phi_full)
    phi[(0, 1)] = -500_000
    corr = lambda i, j: phi[(i, j) if i < j else (j, i)]  # noqa: E731
    pi = core.inclusion_ppm([1] * m, 5)
    draws = 20000
    both = 0
    pair_counts = defaultdict(int)
    for d in range(draws):
        com = core.pivotal_select(pi, corr, _seed("h9", d))
        both += (0 in com and 1 in com)
        for a, b in combinations(com, 2):
            pair_counts[(a, b)] += 1
    p_stock = 5 * 4 / (m * (m - 1))
    lifts = sorted(v / draws / p_stock for v in pair_counts.values())
    return {"draws": draws, "p_both_decor": both / draws, "p_both_decor_ci95": wilson(both, draws),
            "p_both_stock": p_stock, "lift": both / draws / p_stock,
            "max_lift_any_pair": lifts[-1], "min_lift_any_pair": lifts[0],
            "pass": bool(both / draws / p_stock <= 1.2)}


def h7():
    src = json.load(open(os.path.join(DATA, "inputs", "bradbury_stake_epoch9.json")))
    stakes = [int(v["self_stake_gen"]) + int(v.get("delegated_gen") or 0) for v in src["validators"]]
    m = len(stakes)
    rng = np.random.default_rng(48)
    fam = rng.integers(0, 8, m)
    phi = {}
    for i, j in combinations(range(m), 2):
        base = 600_000 if fam[i] == fam[j] else 100_000
        phi[(i, j)] = int(base + rng.integers(-50_000, 50_000))
    corr = lambda i, j: phi[(i, j) if i < j else (j, i)]  # noqa: E731
    out = {"validators": m, "committee_size": 5}
    draws = 20000
    for name, w in (("linear", stakes), ("sqrt", [math.isqrt(s * 10 ** 6) for s in stakes])):
        pi = core.inclusion_ppm(w, 5)
        cnt = np.zeros(m)
        for d in range(draws):
            for c in core.pivotal_select(pi, corr, _seed("h7", name, d)):
                cnt[c] += 1
        p = np.array(pi) / S
        mask = (p > 0) & (p < 1)
        exp = draws * p
        chi2 = float(np.sum((cnt[mask] - exp[mask]) ** 2 / (exp[mask] * (1 - p[mask]))))
        df = int(mask.sum()) - 1
        out[name] = {"chi2": chi2, "df": df, "p": float(stats.chi2.sf(chi2, df)), "draws": draws,
                     "capped_at_1": int((p >= 1).sum()), "max_abs_dev_seats": float(np.max(np.abs(cnt - exp))),
                     "pass": bool(stats.chi2.sf(chi2, df) > 0.01)}
    out["pass"] = out["linear"]["pass"] and out["sqrt"]["pass"]
    return out


# ------------------------------------------------------------------ H11
def h11(e_ppm, rho_stock_ppm, rho_decor_ppm, eps_ppm=10_000, n0=5, K=12):
    out = {"e": e_ppm / S, "n0": n0, "eps": eps_ppm / S, "ladder": "N+2 fresh seats per appeal, every wrong result appealed"}
    for name, rho in (("stock", rho_stock_ppm), ("decor", rho_decor_ppm), ("independent", 0)):
        k, ps = core.appeals_needed(e_ppm, rho, n0, eps_ppm, K)
        al, be = (core.beta_params(e_ppm, rho) if rho >= core.RHO_MIN else (None, None))
        floor = float(stats.beta.sf(0.5, float(al), float(be))) if al is not None else 0.0
        out[name] = {"rho": rho / S, "appeals_needed": k, "p_wrong_final": [float(p) for p in ps],
                     "floor_infinite_jury": floor,
                     "kish_neff_5": n0 / (1 + (n0 - 1) * rho / S)}
        for eps in (50_000, 100_000):
            out[name][f"appeals_needed_eps_{eps / S:g}"] = core.appeals_needed(e_ppm, rho, n0, eps, K)[0]
    return out


def mean_selected_phi(phi, m, n, draws=5000, tag="msp"):
    corr = lambda i, j: phi[(i, j) if i < j else (j, i)]  # noqa: E731
    pi = core.inclusion_ppm([1] * m, n)
    vals = []
    for d in range(draws):
        com = core.pivotal_select(pi, corr, _seed(tag, d))
        vals.append(np.mean([phi[(a, b)] for a, b in combinations(com, 2)]))
    stock = np.mean([phi[k] for k in phi])
    return float(stock), float(np.mean(vals))


def run():
    rows, by, units = setup()
    splits = data.splits(rows)
    out = {"inputs": {"seats": len(rows), "rounds": len(by), "validators": len(units),
                      "by_source_rounds": {s: sum(1 for v in by.values() if v[0]["source"] == s)
                                           for s in ("jvs", "jbr", "pmr", "mlc", "odsec")},
                      "splits": {k: [len(a), len(b)] for k, (a, b) in splits.items()}}}
    out["pooled_icc_all"] = estimate.pooled_icc(by, set(by))
    out["pooled_icc_by_source"] = {s: estimate.pooled_icc(by, {i for i in by if by[i][0]["source"] == s})
                                   for s in ("jvs", "jbr", "pmr", "mlc", "odsec")}
    out["H1"], L = h1(by, units)
    out["H2"] = h2(by, units, splits)
    out["H3"] = h3(by, units, splits)
    out["H4"] = h4(by, units, splits)
    e_studio = [min(max(L["gold"][0][i], 0.05), 0.5) for i in range(len(units))]
    out["sim_validator_error_rates"] = e_studio
    out["H5"] = h5(e_studio)
    out["H6"] = h6(e_studio)
    out["H6_curve"] = h6_curve(e_studio)
    out["H7"] = h7()
    out["H8"] = h8(e_studio)
    out["H8_sensitivity"] = [
        {k: v for k, v in h8(e_studio, g, r, 5000, f"h8s{g}{r}").items() if k in (
            "honest_latent_shared_g", "receipt_rounds", "p_capture_stock_exact", "p_capture_decor",
            "p_capture_decor_ci95", "ratio_decor_over_stock", "estimated_clone_pair_phi")}
        for g, r in ((0.65, 3000), (0.3, 300), (0.65, 300))]
    out["H9"] = h9(L["gold_free"][1])
    st, dc = mean_selected_phi(L["gold_free"][1], len(units), 5)
    out["full_pool_mean_pair_phi"] = {"stock": st / S, "decor": dc / S}
    e0 = L["gold_free"][2]
    out["H11"] = h11(e0, max(int(st), core.RHO_MIN), max(int(dc), core.RHO_MIN))
    out["H11_jvs_reference"] = h11(int(out["pooled_icc_by_source"]["jvs"]["seat_error"] * S),
                                   int(out["pooled_icc_by_source"]["jvs"]["icc"] * S),
                                   int(out["pooled_icc_by_source"]["jvs"]["icc"] * S))
    json.dump(out, open(os.path.join(DATA, "results.json"), "w"), indent=1, sort_keys=True, default=float)
    return out


if __name__ == "__main__":
    run()
