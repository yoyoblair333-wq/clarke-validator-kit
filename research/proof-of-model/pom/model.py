"""Transparent classifier, held-out evaluation, and evidence pooling over k answers.

The classifier is multinomial logistic regression on standardised named features
(pom.features.FEATURES). It is small enough to read: every family gets one weight per
feature, and chart/coefficient tables show which features carry the attribution.
"""
import math
import random
from collections import Counter, defaultdict

import numpy as np
from sklearn.linear_model import LogisticRegression
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

SEED = 20261204


def make_clf(C=0.5):
    return make_pipeline(StandardScaler(),
                         LogisticRegression(C=C, max_iter=5000, random_state=SEED))


def grouped_folds(groups, k=5, seed=SEED):
    """Assign whole groups (transactions) to k folds, so a transaction's seats never
    sit on both sides of a split (the leader's own validator run is the same model)."""
    uniq = sorted(set(groups))
    rnd = random.Random(seed)
    rnd.shuffle(uniq)
    fold_of = {g: i % k for i, g in enumerate(uniq)}
    return np.array([fold_of[g] for g in groups])


def cross_val_proba(X, y, folds, classes, C=0.5):
    """Held-out class probabilities for every row (columns in `classes` order).
    A class missing from a training fold gets probability 0 for that fold's rows."""
    X, y = np.asarray(X, float), np.asarray(y)
    P = np.zeros((len(y), len(classes)))
    col = {c: i for i, c in enumerate(classes)}
    for f in sorted(set(folds)):
        tr, te = folds != f, folds == f
        if te.sum() == 0:
            continue
        clf = make_clf(C).fit(X[tr], y[tr])
        p = clf.predict_proba(X[te])
        for j, c in enumerate(clf.classes_):
            P[te, col[c]] = p[:, j]
    return P


def wilson(k, n, z=1.96):
    if n == 0:
        return (float("nan"), float("nan"))
    p = k / n
    d = 1 + z * z / n
    c = (p + z * z / (2 * n)) / d
    h = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / d
    return (c - h, c + h)


def cluster_bootstrap_acc(correct, groups, B=2000, seed=SEED):
    """95% interval for accuracy, resampling transactions (clusters) with replacement."""
    by = defaultdict(list)
    for c, g in zip(correct, groups):
        by[g].append(c)
    keys = list(by)
    rng = np.random.default_rng(seed)
    accs = []
    for _ in range(B):
        pick = rng.integers(0, len(keys), len(keys))
        s = n = 0
        for i in pick:
            v = by[keys[i]]
            s += sum(v); n += len(v)
        accs.append(s / n)
    return float(np.percentile(accs, 2.5)), float(np.percentile(accs, 97.5))


def confusion(y_true, y_pred, classes):
    idx = {c: i for i, c in enumerate(classes)}
    M = np.zeros((len(classes), len(classes)), int)
    for t, p in zip(y_true, y_pred):
        M[idx[t], idx[p]] += 1
    return M


def pooled_posterior(logp_rows):
    """Sum of held-out log-probabilities over several answers (naive-Bayes pooling,
    uniform prior), normalised. Rows are per-answer log-probability vectors."""
    s = np.sum(logp_rows, axis=0)
    s = s - s.max()
    e = np.exp(s)
    return e / e.sum()


def accuracy_vs_k(P, y, units, classes, ks, draws=400, seed=SEED, eps=1e-4):
    """Attribution accuracy when k held-out answers from the same validator are pooled.

    For each validator (unit) with at least k answers, draw k of its answers without
    replacement `draws` times and pool them. Returns {k: (accuracy, n_draws, units)}."""
    rng = np.random.default_rng(seed)
    L = np.log(np.clip(P, eps, 1.0))
    by = defaultdict(list)
    for i, u in enumerate(units):
        by[u].append(i)
    col = {c: i for i, c in enumerate(classes)}
    out = {}
    for k in ks:
        hits = n = 0
        used = 0
        for u, rows in by.items():
            if len(rows) < k:
                continue
            used += 1
            truth = col[y[rows[0]]]
            for _ in range(draws):
                pick = rng.choice(rows, k, replace=False)
                post = pooled_posterior(L[pick])
                hits += int(np.argmax(post) == truth)
                n += 1
        out[k] = (hits / n if n else float("nan"), n, used)
    return out
