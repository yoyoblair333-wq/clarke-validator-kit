"""Pre-registered evaluation (data/prereg.json) -> data/results.json.

Everything that decides FINALIZE / ABSTAIN goes through dfin/core.py (integers only); floats are used only for
summary statistics (confidence intervals, bootstrap, the secondary learned score M2).
"""
import hashlib
import json
import os

import numpy as np
from scipy.stats import beta as beta_dist

from . import DATA, core, data

S = core.S
ALPHAS = (50_000, 100_000)
DELTA = 100_000
SEED = 20261205


# ------------------------------------------------------------------ splits and features
def splits(rows):
    by_t = sorted(rows, key=lambda r: (r["ts"], r["round_id"]))
    half = len(by_t) // 2
    t_cal = {r["round_id"] for r in by_t[:half]}
    s_cal = {r["round_id"] for r in rows if r["source"] in ("jbr", "pmr", "mlc")}
    ids = {r["round_id"] for r in rows}
    return {"S_time": (t_cal, ids - t_cal), "S_study": (s_cal, ids - s_cal)}


def random_split(rows, i):
    fams = sorted({r["family"] for r in rows})
    cal_f = {f for f in fams if hashlib.sha256(("dfin-split|%d|%s" % (i, f)).encode()).digest()[0] & 1}
    cal = {r["round_id"] for r in rows if r["family"] in cal_f}
    return cal, {r["round_id"] for r in rows} - cal


def reruns(rows, ids):
    """round_id -> (k, j) using only rounds inside `ids` (one data half)."""
    by_f = {}
    for r in rows:
        if r["round_id"] in ids:
            by_f.setdefault(r["family"], []).append(r)
    out = {}
    for r in rows:
        if r["round_id"] not in ids:
            continue
        peers = [q for q in by_f[r["family"]] if q["tx"] != r["tx"]]
        out[r["round_id"]] = (len(peers), sum(1 for q in peers if q["label"] != r["label"]))
    return out


def accepted(r):
    return r["a"] > r["d"]


def featurize(rows, ids):
    rr = reruns(rows, ids)
    out = []
    for r in rows:
        if r["round_id"] in ids and accepted(r):
            k, j = rr[r["round_id"]]
            x = dict(r)
            x["k"], x["j"] = k, j
            x["appeal"] = 1 if r["round"] > 0 else 0
            x["m1"] = core.score_m1(r["a"], r["d"], k, j, r["abstain"], x["appeal"])
            x["b1"] = core.score_b1(r["a"], r["d"])
            out.append(x)
    return out


# ------------------------------------------------------------------ metrics
def cp(k, n, conf=0.95):
    if n == 0:
        return [None, None]
    a = (1 - conf) / 2
    lo = 0.0 if k == 0 else float(beta_dist.ppf(a, k, n - k + 1))
    hi = 1.0 if k == n else float(beta_dist.ppf(1 - a, k + 1, n - k))
    return [lo, hi]


def apply(test, key, thr):
    fin = [x for x in test if core.decide(x[key], thr)]
    n, f, w = len(test), len(fin), sum(x["err"] for x in fin)
    return {"n_test": n, "finalized": f, "wrong_finalized": w, "coverage": f / n if n else None,
            "error_finalized": w / f if f else None, "error_finalized_cp95": cp(w, f),
            "base_error": sum(x["err"] for x in test) / n if n else None}


def rule_unanimity(test):
    fin = [x for x in test if x["d"] == 0]
    w = sum(x["err"] for x in fin)
    return {"n_test": len(test), "finalized": len(fin), "wrong_finalized": w, "coverage": len(fin) / len(test),
            "error_finalized": w / len(fin) if fin else None, "error_finalized_cp95": cp(w, len(fin))}


def rule_all(test):
    w = sum(x["err"] for x in test)
    return {"n_test": len(test), "finalized": len(test), "wrong_finalized": w, "coverage": 1.0,
            "error_finalized": w / len(test), "error_finalized_cp95": cp(w, len(test))}


def calibrate(cal, key, alpha, grid=core.GRID):
    thr, trace = core.ltt_threshold([(x[key], x["err"]) for x in cal], alpha, DELTA, grid)
    return thr, trace


def auroc(scores, errs):
    s, e = np.asarray(scores, float), np.asarray(errs, int)
    pos, neg = s[e == 1], s[e == 0]
    if len(pos) == 0 or len(neg) == 0:
        return None
    gt = (pos[:, None] > neg[None, :]).sum() + 0.5 * (pos[:, None] == neg[None, :]).sum()
    return float(gt / (len(pos) * len(neg)))


# ------------------------------------------------------------------ secondary learned score M2
def fit_fold(cal):
    return [x for x in cal if hashlib.sha256(("dfin-fit|" + x["family"]).encode()).digest()[0] % 5 in (0, 1)]


def priors(fit, key, m=5):
    e0 = sum(x["err"] for x in fit) / len(fit)
    g = {}
    for x in fit:
        g.setdefault(x[key], []).append(x["err"])
    return {k: (sum(v) + m * e0) / (len(v) + m) for k, v in g.items()}, e0


def m2_features(x, tp, lp, e0):
    v = x["d"] / (x["a"] + x["d"])
    r = x["j"] / x["k"] if x["k"] else 0.0
    return [v, r, 1.0 if x["k"] == 0 else 0.0, float(x["abstain"]), float(x["appeal"]),
            tp.get(x["task"], e0), lp.get(x["leader"], e0)]


def fit_m2(cal):
    fit = fit_fold(cal)
    fit_ids = {x["round_id"] for x in fit}
    tp, e0 = priors(fit, "task")
    lp, _ = priors(fit, "leader")
    X = np.array([m2_features(x, tp, lp, e0) for x in fit])
    y = np.array([x["err"] for x in fit], float)
    mu, sd = X.mean(0), X.std(0)
    sd[sd == 0] = 1.0
    Z = np.hstack([np.ones((len(X), 1)), (X - mu) / sd])
    w = np.zeros(Z.shape[1])
    lam = np.eye(Z.shape[1]) * 1.0
    lam[0, 0] = 0.0
    for _ in range(100):
        p = 1 / (1 + np.exp(-Z @ w))
        g = Z.T @ (p - y) + lam @ w
        H = Z.T @ (Z * (p * (1 - p))[:, None]) + lam
        step = np.linalg.solve(H, g)
        w -= step
        if np.abs(step).max() < 1e-10:
            break

    def score(x):
        z = np.concatenate([[1.0], (np.array(m2_features(x, tp, lp, e0)) - mu) / sd])
        return 1 / (1 + np.exp(-z @ w))

    fit_scores = sorted(int(score(x) * S) for x in fit)
    grid = sorted({fit_scores[min(len(fit_scores) - 1, int(np.ceil(q / 100 * len(fit_scores))) - 1)]
                   for q in range(30, 101, 5)})
    return score, grid, fit_ids, e0, w.tolist()


# ------------------------------------------------------------------ one split
def run_split(rows, cal_ids, test_ids, full=True):
    cal, test = featurize(rows, cal_ids), featurize(rows, test_ids)
    out = {"n_cal_accepted": len(cal), "n_test_accepted": len(test),
           "cal_base_error": sum(x["err"] for x in cal) / len(cal), "test_base_error": sum(x["err"] for x in test) / len(test)}
    for alpha in ALPHAS:
        a = "a%d" % (alpha // 1000)
        for key in ("m1", "b1"):
            thr, trace = calibrate(cal, key, alpha)
            out["%s_%s" % (key.upper(), a)] = dict(apply(test, key, thr), threshold=thr, trace=trace)
    out["B0_unanimity"] = rule_unanimity(test)
    out["B2_finalize_all"] = rule_all(test)
    if not full:
        return out, cal, test
    out["auroc"] = {"M1": auroc([x["m1"] for x in test], [x["err"] for x in test]),
                    "B1": auroc([x["b1"] for x in test], [x["err"] for x in test])}
    # Mondrian per source
    for alpha in ALPHAS:
        a = "a%d" % (alpha // 1000)
        thr_by = {}
        for src in sorted({x["source"] for x in test}):
            c = [x for x in cal if x["source"] == src]
            thr_by[src] = calibrate(c, "m1", alpha)[0] if c else -1
        for x in test:
            x["thr_mon_" + a] = thr_by[x["source"]]
        fin = [x for x in test if core.decide(x["m1"], x["thr_mon_" + a])]
        w = sum(x["err"] for x in fin)
        out["M1_mondrian_" + a] = {"thresholds": thr_by, "n_test": len(test), "finalized": len(fin),
                                   "wrong_finalized": w, "coverage": len(fin) / len(test),
                                   "error_finalized": w / len(fin) if fin else None, "error_finalized_cp95": cp(w, len(fin))}
    # M2 learned (secondary)
    score, grid, fit_ids, e0, wts = fit_m2(cal)
    calib = [x for x in cal if x["round_id"] not in fit_ids]
    for x in cal + test:
        x["p_m2"] = float(score(x))
        x["m2"] = int(x["p_m2"] * S)
    for alpha in ALPHAS:
        a = "a%d" % (alpha // 1000)
        thr, trace = calibrate(calib, "m2", alpha, grid)
        out["M2_" + a] = dict(apply(test, "m2", thr), threshold=thr, trace=trace, n_calibration=len(calib),
                              n_fit=len(fit_ids))
    yb = np.array([x["err"] for x in test], float)
    pm = np.array([x["p_m2"] for x in test])
    brier = float(np.mean((pm - yb) ** 2))
    brier0 = float(np.mean((e0 - yb) ** 2))
    out["auroc"]["M2"] = auroc(pm, yb)
    out["M2_calibration"] = {"brier": brier, "brier_base_rate": brier0, "brier_skill": 1 - brier / brier0,
                             "fit_base_rate": e0, "weights_standardized": wts,
                             "reliability": reliability(pm, yb)}
    # tertiles of M1 by rank (ties broken by round_id)
    srt = sorted(test, key=lambda x: (x["m1"], x["round_id"]))
    n = len(srt)
    cuts = [0, n // 3, 2 * n // 3, n]
    out["M1_tertiles"] = [{"n": cuts[i + 1] - cuts[i], "wrong": sum(x["err"] for x in srt[cuts[i]:cuts[i + 1]]),
                           "error": sum(x["err"] for x in srt[cuts[i]:cuts[i + 1]]) / (cuts[i + 1] - cuts[i]),
                           "score_range": [srt[cuts[i]]["m1"], srt[cuts[i + 1] - 1]["m1"]]} for i in range(3)]
    return out, cal, test


def reliability(p, y, bins=5):
    edges = np.quantile(p, np.linspace(0, 1, bins + 1))
    out = []
    for i in range(bins):
        m = (p >= edges[i]) & ((p <= edges[i + 1]) if i == bins - 1 else (p < edges[i + 1]))
        if m.sum():
            out.append({"n": int(m.sum()), "mean_pred": float(p[m].mean()), "observed": float(y[m].mean())})
    return out


# ------------------------------------------------------------------ H2 bootstrap, C1 null, H1b random splits
def cluster_boot_diff(test, thr_a, key_a, thr_b, key_b, n_boot=2000, seed=SEED):
    fams = sorted({x["family"] for x in test})
    by = {f: [x for x in test if x["family"] == f] for f in fams}
    stat = {f: (len(v), sum(core.decide(x[key_a], thr_a) for x in v), sum(core.decide(x[key_b], thr_b) for x in v),
                sum(x["err"] * core.decide(x[key_a], thr_a) for x in v)) for f, v in by.items()}
    arr = np.array([stat[f] for f in fams], float)
    rng = np.random.default_rng(seed)
    diffs, errs = [], []
    for _ in range(n_boot):
        s = arr[rng.integers(0, len(fams), len(fams))].sum(0)
        diffs.append((s[1] - s[2]) / s[0])
        errs.append(s[3] / s[1] if s[1] else np.nan)
    tot = arr.sum(0)
    return {"diff": float((tot[1] - tot[2]) / tot[0]), "ci95": [float(np.percentile(diffs, 2.5)), float(np.percentile(diffs, 97.5))],
            "error_a_ci95_bootstrap": ([float(np.nanpercentile(errs, 2.5)), float(np.nanpercentile(errs, 97.5))]
                                       if not np.all(np.isnan(errs)) else None),
            "families": len(fams), "resamples": n_boot}


def shuffled_null(cal, test, b1_cov, n=200, seed=SEED + 1):
    rng = np.random.default_rng(seed)
    covs, errs = [], []
    cs = np.array([x["m1"] for x in cal])
    ts = np.array([x["m1"] for x in test])
    for _ in range(n):
        c2 = [dict(x, m1n=int(s)) for x, s in zip(cal, rng.permutation(cs))]
        t2 = [dict(x, m1n=int(s)) for x, s in zip(test, rng.permutation(ts))]
        thr, _ = calibrate(c2, "m1n", ALPHAS[0])
        r = apply(t2, "m1n", thr)
        covs.append(r["coverage"])
        if r["finalized"]:
            errs.append(r["error_finalized"])
    return {"shuffles": n, "mean_coverage": float(np.mean(covs)), "share_finalizing_anything": len(errs) / n,
            "mean_error_when_finalizing": float(np.mean(errs)) if errs else None,
            "coverage_gain_over_B1": float(np.mean(covs) - b1_cov)}


def random_splits(rows, n=500):
    rec = {a: [] for a in ALPHAS}
    for i in range(n):
        c, t = random_split(rows, i)
        out, _, _ = run_split(rows, c, t, full=False)
        for alpha in ALPHAS:
            r = out["M1_a%d" % (alpha // 1000)]
            rec[alpha].append((r["coverage"], r["finalized"], r["wrong_finalized"], out["B1_a%d" % (alpha // 1000)]["coverage"]))
    res = {}
    for alpha, v in rec.items():
        v = np.array(v, float)
        fin = v[:, 1] > 0
        err = np.where(fin, v[:, 2] / np.maximum(v[:, 1], 1), np.nan)
        res["a%d" % (alpha // 1000)] = {
            "splits": n, "splits_finalizing": int(fin.sum()), "mean_coverage": float(v[:, 0].mean()),
            "mean_coverage_B1": float(v[:, 3].mean()),
            "mean_error_finalized": float(np.nanmean(err)) if fin.any() else None,
            "pooled_error_finalized": float(v[:, 2].sum() / v[:, 1].sum()) if fin.any() else None,
            "share_splits_error_above_alpha": float(np.mean(err[fin] > alpha / S)) if fin.any() else None,
            "p90_error_finalized": float(np.percentile(err[fin], 90)) if fin.any() else None}
    return res


# ------------------------------------------------------------------ post-hoc exploration (NOT pre-registered)
def one_per_family(xs, tag):
    by = {}
    for x in xs:
        by.setdefault(x["family"], []).append(x)
    out = []
    for f, v in sorted(by.items()):
        v = sorted(v, key=lambda x: x["round_id"])
        out.append(v[int(hashlib.sha256(("dfin-pick|%s|%s" % (tag, f)).encode()).hexdigest(), 16) % len(v)])
    return out


def exploratory(rows):
    allf = featurize(rows, {r["round_id"] for r in rows})
    safe = [x for x in allf if x["d"] == 0 and x["abstain"] == 0 and x["appeal"] == 0 and x["k"] > 0 and x["j"] == 0]
    wrong = [x for x in allf if x["err"]]
    X = {"X1_invisible_errors": {
        "definition": "accepted verdict that looks safe on every signal: unanimous (d = 0), substantive, first round, >= 1 re-run and all re-runs agree",
        "wrong_accepted": len(wrong), "wrong_and_safe_looking": sum(x["err"] for x in safe),
        "share_of_wrong": sum(x["err"] for x in safe) / len(wrong),
        "safe_looking": len(safe), "error_among_safe_looking": sum(x["err"] for x in safe) / len(safe),
        "error_among_safe_looking_cp95": cp(sum(x["err"] for x in safe), len(safe)),
        "by_source": {s: {"n": sum(1 for x in safe if x["source"] == s), "wrong": sum(x["err"] for x in safe if x["source"] == s)}
                      for s in sorted({x["source"] for x in safe})}}}
    ys = [x["err"] for x in allf]
    X["X6_signal_auroc_all_accepted"] = {
        "vote_split": auroc([x["d"] / (x["a"] + x["d"]) for x in allf], ys),
        "rerun_disagreement_k_gt_0": auroc([x["j"] / x["k"] for x in allf if x["k"]], [x["err"] for x in allf if x["k"]]),
        "abstain": auroc([x["abstain"] for x in allf], ys), "appeal": auroc([x["appeal"] for x in allf], ys),
        "M1": auroc([x["m1"] for x in allf], ys), "n": len(allf), "n_k_gt_0": sum(1 for x in allf if x["k"])}
    X["X4_min_calibration_rounds"] = {
        "a%d" % (a // 1000): {"errors_%d" % z: next(m for m in range(1, 2000) if core.passes(m, z, a, DELTA)) for z in range(4)}
        for a in (50_000, 100_000, 200_000)}
    curve = {}
    for a in (50_000, 100_000, 150_000, 200_000, 250_000):
        rec = {"rounds": [], "family": [], "B1": []}
        for i in range(300):
            c, t = random_split(rows, i)
            cal, test = featurize(rows, c), featurize(rows, t)
            thr_r = calibrate(cal, "m1", a)[0]
            thr_f = calibrate(one_per_family(cal, i), "m1", a)[0]
            thr_b = calibrate(cal, "b1", a)[0]
            for k, thr, key in (("rounds", thr_r, "m1"), ("family", thr_f, "m1"), ("B1", thr_b, "b1")):
                r = apply(test, key, thr)
                rec[k].append((r["coverage"], r["finalized"], r["wrong_finalized"]))
        cv = {}
        for k, v in rec.items():
            v = np.array(v, float)
            f = v[:, 1] > 0
            e = v[f, 2] / v[f, 1]
            cv[k] = {"mean_coverage": float(v[:, 0].mean()), "splits_finalizing": int(f.sum()),
                     "mean_error_finalized": float(e.mean()) if f.any() else None,
                     "share_splits_error_above_alpha": float((e > a / S).mean()) if f.any() else None}
        curve["a%d" % (a // 1000)] = cv
    X["X3_operating_curve_random_splits"] = {"splits": 300, "calibration": "rounds = every accepted round; family = one hash-chosen round per family", "by_alpha": curve}
    ids = {r["round_id"] for r in rows}
    c = {r["round_id"] for r in rows if r["source"] in ("jbr", "pmr", "mlc")}
    t = {r["round_id"] for r in rows if r["source"] == "jvs"}
    cal, test = featurize(rows, c), featurize(rows, t)
    thr = calibrate(cal, "m1", ALPHAS[0])[0]
    X["X5_study_split_without_odsec"] = dict(apply(test, "m1", thr), threshold=thr,
                                             note="odsec items were chosen because a jury got them wrong (selection bias)")
    return X


def run():
    rows = data.load()
    res = {"data": {"rounds": len(rows), "accepted": sum(accepted(r) for r in rows),
                    "accepted_wrong": sum(r["err"] for r in rows if accepted(r)),
                    "families": len({r["family"] for r in rows}),
                    "by_source": {s: {"accepted": sum(1 for r in rows if r["source"] == s and accepted(r)),
                                      "wrong": sum(r["err"] for r in rows if r["source"] == s and accepted(r))}
                                  for s in sorted({r["source"] for r in rows})}}}
    keep = {}
    for name, (c, t) in splits(rows).items():
        out, cal, test = run_split(rows, c, t)
        res[name] = out
        keep[name] = (cal, test)
        res[name]["finalized_wrong_rounds"] = [{"round_id": x["round_id"], "source": x["source"], "family": x["family"],
                                                "a": x["a"], "d": x["d"], "k": x["k"], "j": x["j"], "m1": x["m1"]}
                                               for x in test if x["err"] and core.decide(x["m1"], out["M1_a50"]["threshold"])]
    cal, test = keep["S_time"]
    st = res["S_time"]
    res["H2_bootstrap"] = cluster_boot_diff(test, st["M1_a50"]["threshold"], "m1", st["B1_a50"]["threshold"], "b1")
    res["C1_null"] = shuffled_null(cal, test, st["B1_a50"]["coverage"])
    res["H1b_random"] = random_splits(rows)
    res["exploratory_not_preregistered"] = exploratory(rows)
    res["features_test"] = {name: [{k: x[k] for k in ("round_id", "source", "family", "a", "d", "k", "j", "abstain",
                                                      "appeal", "err", "m1", "b1")} for x in keep[name][1]]
                            for name in keep}
    res["features_cal"] = {name: [{k: x[k] for k in ("round_id", "a", "d", "k", "j", "abstain", "appeal", "err",
                                                     "m1", "b1")} for x in keep[name][0]] for name in keep}
    json.dump(res, open(os.path.join(DATA, "results.json"), "w"), indent=1, sort_keys=True)
    return res


if __name__ == "__main__":
    run()
