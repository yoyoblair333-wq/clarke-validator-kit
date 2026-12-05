#!/usr/bin/env python3
"""Calibration study: which receipt signals predict that a GenLayer verdict will not survive a
fresh re-adjudication, and how well calibrated is the tier table the contract prices with?

    python calibrate.py     -> data/verdicts.csv, data/calibration.json

Event. For verdict i of question g, each OTHER decision j of g is one "appeal": y_ij = 1 if it
differs from i. q_i = mean_j y_ij is the verdict's empirical overturn rate. Each verdict has
weight 1, split evenly over its pairs.
Split. By question (group), never by transaction: group g is TEST if
sha256("verdictbond/split/v1|" + g) mod 10 < 4. No randomness, no tuning on test.
Models compared on TEST: the train base rate (no signals), the pre-registered tier table
(verdictbond.vb_tier, rates fitted on train), and a 7-feature logistic regression (train).
Scores: pairwise Brier, Brier skill score vs base rate, weighted ROC AUC, expected calibration
error; 95% intervals from 2,000 bootstrap resamples of TEST questions (seed 20261204).
Standard library only."""
import csv
import hashlib
import json
import math
import os
import random
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import verdictbond as vb  # noqa: E402
from vbtools.corpus import input_files, load, overturn_label  # noqa: E402

DATA = os.path.join(HERE, "data")
PRIOR = 2.0            # tier rates shrink toward the train base rate with this many pseudo-verdicts
BOOT, SEED = 2000, 20261204
PLACEBO = 200
FEATURES = ("log_disagree", "any_rotation", "undetermined", "leader_only", "any_timeout", "families", "rounds")


def is_test(group: str) -> bool:
    return int(hashlib.sha256(("verdictbond/split/v1|" + group).encode()).hexdigest(), 16) % 10 < 4


def sig_of(r):
    return {k: int(r[k]) for k in vb.VB_SIGNALS}


def feats(r):
    return [math.log1p(r["disagree"]), 1.0 if r["rotations"] else 0.0, float(r["undetermined"]),
            float(r["leader_only"]), 1.0 if r["timeouts"] else 0.0, float(r["families"]), float(r["rounds"])]


# ------------------------------------------------------------------ models

def fit_tiers(rows):
    base = sum(r["q"] for r in rows) / len(rows)
    table = {}
    for t in vb.VB_TIERS:
        sub = [r for r in rows if r["tier"] == t]
        n, s = len(sub), sum(r["q"] for r in sub)
        p = (s + PRIOR * base) / (n + PRIOR)
        sd = math.sqrt(p * (1 - p) / (n + PRIOR + 1))
        table[t] = {"n_train": n, "observed_train": (s / n) if n else None, "p": p, "sd": sd,
                    "risk_bps": int(round(p * 10000)), "load_bps": int(round(sd * 10000))}
    return base, table


def _solve(A, b):
    n = len(b)
    M = [A[i][:] + [b[i]] for i in range(n)]
    for c in range(n):
        piv = max(range(c, n), key=lambda r: abs(M[r][c]))
        M[c], M[piv] = M[piv], M[c]
        for r in range(n):
            if r != c and M[c][c] != 0:
                f = M[r][c] / M[c][c]
                M[r] = [a - f * x for a, x in zip(M[r], M[c])]
    return [M[i][n] / M[i][i] if M[i][i] else 0.0 for i in range(n)]


def fit_logistic(rows, ridge=1.0, iters=50):
    """Newton-Raphson on fractional targets q with a small L2 ridge (intercept unpenalised)."""
    X = [[1.0] + feats(r) for r in rows]
    mu = [sum(x[j] for x in X) / len(X) for j in range(len(X[0]))]
    sdv = [max(1e-9, math.sqrt(sum((x[j] - mu[j]) ** 2 for x in X) / len(X))) for j in range(len(X[0]))]
    mu[0], sdv[0] = 0.0, 1.0
    Z = [[(x[j] - mu[j]) / sdv[j] for j in range(len(x))] for x in X]
    y = [r["q"] for r in rows]
    w = [0.0] * len(Z[0])
    for _ in range(iters):
        g = [0.0] * len(w)
        H = [[0.0] * len(w) for _ in w]
        for z, t in zip(Z, y):
            p = 1 / (1 + math.exp(-max(-30, min(30, sum(a * b for a, b in zip(w, z))))))
            for a in range(len(w)):
                g[a] += (p - t) * z[a]
                for b in range(len(w)):
                    H[a][b] += p * (1 - p) * z[a] * z[b]
        for a in range(1, len(w)):
            g[a] += ridge * w[a]
            H[a][a] += ridge
        step = _solve(H, g)
        w = [a - b for a, b in zip(w, step)]
        if max(abs(s) for s in step) < 1e-10:
            break

    def predict(r):
        z = [1.0] + [(v - mu[j + 1]) / sdv[j + 1] for j, v in enumerate(feats(r))]
        return 1 / (1 + math.exp(-max(-30, min(30, sum(a * b for a, b in zip(w, z))))))
    coef = {"intercept": w[0], **{f: w[i + 1] for i, f in enumerate(FEATURES)}}
    return predict, coef


# ------------------------------------------------------------------ scores

def brier(rows, pred):
    """Pairwise Brier: mean over verdicts of mean_j (p_i - y_ij)^2 = (p-q)^2 + q(1-q)."""
    return sum((pred(r) - r["q"]) ** 2 + r["q"] * (1 - r["q"]) for r in rows) / len(rows)


def auc(rows, pred):
    """Weighted ROC AUC over pair-events: verdict i contributes q_i positive and (1-q_i) negative weight."""
    s = [(pred(r), r["q"]) for r in rows]
    num = den_p = den_n = 0.0
    for si, qi in s:
        den_p += qi
        den_n += 1 - qi
    for si, qi in s:
        if qi == 0:
            continue
        for sk, qk in s:
            if qk == 1:
                continue
            num += qi * (1 - qk) * (1.0 if si > sk else 0.5 if si == sk else 0.0)
    return num / (den_p * den_n) if den_p and den_n else None


def ece(rows, pred):
    """Expected calibration error over the distinct predicted values (tiers) or deciles."""
    bins = {}
    for r in rows:
        p = pred(r)
        bins.setdefault(round(p, 6), []).append(r)
    if len(bins) > 10:
        bins = {}
        for r in rows:
            bins.setdefault(min(9, int(pred(r) * 10)), []).append(r)
    return sum(abs(sum(pred(r) for r in b) / len(b) - sum(r["q"] for r in b) / len(b)) * len(b)
               for b in bins.values()) / len(rows)


def bootstrap(test, preds, seed=SEED, reps=BOOT):
    by = {}
    for r in test:
        by.setdefault(r["group"], []).append(r)
    groups = sorted(by)
    rng = random.Random(seed)
    out = {k: [] for k in preds}
    out["bss_tier"] = []
    out["bss_logistic"] = []
    for _ in range(reps):
        rows = [r for g in (rng.choice(groups) for _ in groups) for r in by[g]]
        b = {k: brier(rows, f) for k, f in preds.items()}
        for k in preds:
            out[k].append(b[k])
        out["bss_tier"].append(1 - b["tier"] / b["base"] if b["base"] else 0.0)
        out["bss_logistic"].append(1 - b["logistic"] / b["base"] if b["base"] else 0.0)

    def ci(v):
        v = sorted(v)
        return [v[int(0.025 * len(v))], v[int(0.975 * len(v)) - 1]]
    return {k: ci(v) for k, v in out.items()}


def signal_table(rows):
    conds = [
        ("no disagree vote, one round, decided, validators voted", lambda r: r["disagree"] == 0 and r["rounds"] == 1 and not r["undetermined"] and not r["leader_only"]),
        ("any disagree vote (decided)", lambda r: r["disagree"] >= 1 and not r["undetermined"]),
        ("1-2 disagree votes (decided)", lambda r: 1 <= r["disagree"] <= 2 and not r["undetermined"]),
        ("3+ disagree votes (decided)", lambda r: r["disagree"] >= 3 and not r["undetermined"]),
        ("any leader rotation (decided)", lambda r: r["rotations"] >= 1 and not r["undetermined"]),
        ("undetermined (no majority)", lambda r: r["undetermined"] == 1),
        ("leader-only run", lambda r: r["leader_only"] == 1),
        ("any timeout vote", lambda r: r["timeouts"] >= 1),
        ("no timeout vote", lambda r: r["timeouts"] == 0),
        ("1-2 model families in last round", lambda r: 1 <= r["families"] <= 2 and not r["leader_only"]),
        ("3 model families", lambda r: r["families"] == 3),
        ("4+ model families", lambda r: r["families"] >= 4),
        ("4+ families, no disagree vote", lambda r: r["families"] >= 4 and r["disagree"] == 0),
    ]
    out = []
    for name, f in conds:
        sub = [r for r in rows if f(r)]
        out.append({"signal": name, "n": len(sub), "groups": len({r["group"] for r in sub}),
                    "overturn_rate": (sum(r["q"] for r in sub) / len(sub)) if sub else None})
    return out


def main():
    rows = overturn_label(load())
    for r in rows:
        r["tier"] = vb.vb_tier(sig_of(r))
        r["split"] = "test" if is_test(r["group"]) else "train"
    train = [r for r in rows if r["split"] == "train"]
    test = [r for r in rows if r["split"] == "test"]
    base, table = fit_tiers(train)
    logit, coef = fit_logistic(train)
    preds = {"base": lambda r: base, "tier": lambda r: table[r["tier"]]["p"], "logistic": logit}
    scores = {k: {"brier": brier(test, f), "auc": auc(test, f), "ece": ece(test, f)} for k, f in preds.items()}
    for k in ("tier", "logistic"):
        scores[k]["bss"] = 1 - scores[k]["brier"] / scores["base"]["brier"]
    ci = bootstrap(test, preds)

    curve = []
    for t in vb.VB_TIERS:
        sub = [r for r in test if r["tier"] == t]
        curve.append({"tier": t, "predicted": table[t]["p"], "n_test": len(sub),
                      "groups_test": len({r["group"] for r in sub}),
                      "pairs_test": sum(r["n_others"] for r in sub),
                      "observed_test": (sum(r["q"] for r in sub) / len(sub)) if sub else None})

    # actuarial check: had every TEST verdict carried a 1-unit bond priced from the train table,
    # what share of premiums would claims have used? (expected claims = sum of q; premium = tier rate)
    book = []
    for t in list(vb.VB_TIERS) + ["ALL"]:
        sub = [r for r in test if t == "ALL" or r["tier"] == t]
        if not sub:
            continue
        rate = lambda r: min(10000, table[r["tier"]]["risk_bps"] + table[r["tier"]]["load_bps"] + vb.VB_MARGIN_BPS) / 10000
        prem = sum(rate(r) for r in sub)
        claims = sum(r["q"] for r in sub)
        book.append({"tier": t, "bonds": len(sub), "premium_rate": (prem / len(sub)), "expected_claims_rate": claims / len(sub),
                     "loss_ratio": claims / prem if prem else None})

    # sensitivity: one question (the largest share of TEST overturn mass) dominates the test set
    mass = {}
    for r in test:
        mass[r["group"]] = mass.get(r["group"], 0.0) + r["q"]
    top = max(sorted(mass), key=lambda g: mass[g])
    rest = [r for r in test if r["group"] != top]
    bb, bt = brier(rest, preds["base"]), brier(rest, preds["tier"])
    rate = lambda r: min(10000, table[r["tier"]]["risk_bps"] + table[r["tier"]]["load_bps"] + vb.VB_MARGIN_BPS) / 10000
    sens = {"dropped_question": top, "dropped_verdicts": len(test) - len(rest),
            "dropped_share_of_test_overturn_mass": mass[top] / sum(mass.values()),
            "verdicts": len(rest), "overturn_rate": sum(r["q"] for r in rest) / len(rest),
            "brier_base": bb, "brier_tier": bt, "bss_tier": 1 - bt / bb, "auc_tier": auc(rest, preds["tier"]),
            "loss_ratio": sum(r["q"] for r in rest) / sum(rate(r) for r in rest)}

    # uncertainty: question-level bootstrap intervals for the three headline signal rates
    def rate_ci(cond, reps=BOOT, seed=SEED + 1):
        by = {}
        for r in rows:
            by.setdefault(r["group"], []).append(r)
        gs = sorted(by)
        rng = random.Random(seed)
        vals = []
        for _ in range(reps):
            sub = [r for g in (rng.choice(gs) for _ in gs) for r in by[g] if cond(r)]
            if sub:
                vals.append(sum(r["q"] for r in sub) / len(sub))
        vals.sort()
        return [vals[int(0.025 * len(vals))], vals[int(0.975 * len(vals)) - 1]]
    signal_ci = {
        "calm": rate_ci(lambda r: r["disagree"] == 0 and r["rounds"] == 1 and not r["undetermined"] and not r["leader_only"]),
        "any_disagree": rate_ci(lambda r: r["disagree"] >= 1 and not r["undetermined"]),
        "undetermined": rate_ci(lambda r: r["undetermined"] == 1),
    }

    # null control (placebo): shuffle the receipts among verdicts (seeded), refit the tiers on train,
    # score on test. If the signal were not real, this is what the tier table would score.
    placebo = []
    rng = random.Random(SEED + 2)
    for _ in range(PLACEBO):
        tiers = [r["tier"] for r in rows]
        rng.shuffle(tiers)
        sh = [dict(r, tier=t) for r, t in zip(rows, tiers)]
        tr = [r for r in sh if r["split"] == "train"]
        te = [r for r in sh if r["split"] == "test"]
        b, tb = fit_tiers(tr)
        bb, bt = brier(te, lambda r: b), brier(te, lambda r: tb[r["tier"]]["p"])
        placebo.append({"bss": 1 - bt / bb, "auc": auc(te, lambda r: tb[r["tier"]]["p"])})
    pb = sorted(x["bss"] for x in placebo)
    pa = sorted(x["auc"] for x in placebo if x["auc"] is not None)
    placebo_out = {"runs": PLACEBO, "seed": SEED + 2, "bss_mean": sum(pb) / len(pb), "bss_p95": pb[int(0.95 * len(pb)) - 1],
                   "bss_max": pb[-1], "auc_mean": sum(pa) / len(pa), "auc_p95": pa[int(0.95 * len(pa)) - 1],
                   "runs_with_bss_at_least_real": sum(1 for x in pb if x >= scores["tier"]["bss"])}

    # robustness: leave one corpus out (fit tiers on the other four, score the held-out one)
    loco = []
    for c in sorted({r["corpus"] for r in rows}):
        tr = [r for r in rows if r["corpus"] != c]
        te = [r for r in rows if r["corpus"] == c]
        b, tb = fit_tiers(tr)
        bb = brier(te, lambda r: b)
        bt = brier(te, lambda r: tb[r["tier"]]["p"])
        loco.append({"held_out": c, "n": len(te), "groups": len({r["group"] for r in te}),
                     "observed": sum(r["q"] for r in te) / len(te), "brier_base": bb, "brier_tier": bt,
                     "bss_tier": (1 - bt / bb) if bb else None})

    os.makedirs(DATA, exist_ok=True)
    with open(os.path.join(DATA, "corpus_inputs.json"), "w") as f:
        json.dump(input_files(), f, indent=0)
        f.write("\n")
    cols = ["corpus", "group", "hash", "split", "value", "tier", "q", "n_others", "n_flip", "rounds", "rotations",
            "disagree", "disagree_last", "agree_last", "timeouts", "idle", "families", "leader_family", "leader_only",
            "undetermined", "result_name", "group_size"]
    with open(os.path.join(DATA, "verdicts.csv"), "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=cols)
        w.writeheader()
        for r in rows:
            w.writerow({k: (round(r[k], 6) if isinstance(r[k], float) else r[k]) for k in cols})

    out = {
        "event": "one fresh re-adjudication of the same question disagrees with the verdict",
        "n_verdicts": len(rows), "n_groups": len({r["group"] for r in rows}),
        "n_pairs": sum(r["n_others"] for r in rows),
        "by_corpus": {c: {"verdicts": sum(1 for r in rows if r["corpus"] == c),
                          "groups": len({r["group"] for r in rows if r["corpus"] == c})}
                      for c in sorted({r["corpus"] for r in rows})},
        "overall_overturn_rate": sum(r["q"] for r in rows) / len(rows),
        "split": {"rule": "sha256('verdictbond/split/v1|'+group) mod 10 < 4 -> test",
                  "train_verdicts": len(train), "test_verdicts": len(test),
                  "train_groups": len({r["group"] for r in train}), "test_groups": len({r["group"] for r in test})},
        "train_base_rate": base,
        "tier_table": table,
        "tier_table_bps": {t: [table[t]["risk_bps"], table[t]["load_bps"]] for t in vb.VB_TIERS},
        "tier_table_all_data_reference": {t: [v["risk_bps"], v["load_bps"], v["n_train"]]
                                          for t, v in fit_tiers(rows)[1].items()},
        "logistic": {"features": list(FEATURES), "coef_standardised": coef, "ridge": 1.0},
        "test_scores": scores, "test_book": book, "test_without_top_question": sens, "signal_rate_ci95": signal_ci, "placebo": placebo_out, "test_ci95": ci, "calibration_curve_test": curve,
        "signals_train": signal_table(train), "signals_all": signal_table(rows),
        "leave_one_corpus_out": loco, "prior_pseudo_verdicts": PRIOR, "bootstrap": {"reps": BOOT, "seed": SEED},
    }
    with open(os.path.join(DATA, "calibration.json"), "w") as f:
        json.dump(out, f, indent=1, sort_keys=True)
        f.write("\n")
    print(json.dumps({"n": out["n_verdicts"], "groups": out["n_groups"], "split": out["split"],
                      "table_bps": out["tier_table_bps"], "scores": scores, "ci": ci, "curve": curve,
                      "loco": loco, "book": book, "sens": sens, "ci": signal_ci, "placebo": placebo_out}, indent=1))


if __name__ == "__main__":
    main()
