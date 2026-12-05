"""Small statistics helpers (producer side)."""
import random

from scipy.stats import beta


def auroc(pos, neg):
    """P(score_pos > score_neg) + 1/2 P(tie). None if a group is empty."""
    if not pos or not neg:
        return None
    s = 0.0
    for p in pos:
        for q in neg:
            s += 1.0 if p > q else 0.5 if p == q else 0.0
    return s / (len(pos) * len(neg))


def boot_auroc(pos, neg, n=2000, seed=20261207):
    if not pos or not neg:
        return [None, None]
    rng = random.Random(seed)
    vals = []
    for _ in range(n):
        a = [rng.choice(pos) for _ in pos]
        b = [rng.choice(neg) for _ in neg]
        vals.append(auroc(a, b))
    vals.sort()
    return [vals[int(0.025 * n)], vals[int(0.975 * n) - 1]]


def perm_auroc(scores, labels, n=10000, seed=20261205):
    """One-sided p-value: share of label shuffles whose AUROC >= observed (with +1 smoothing)."""
    pos = [s for s, l in zip(scores, labels) if l]
    neg = [s for s, l in zip(scores, labels) if not l]
    obs = auroc(pos, neg)
    if obs is None:
        return None, None
    rng = random.Random(seed)
    lab = list(labels)
    ge = 0
    null = []
    for _ in range(n):
        rng.shuffle(lab)
        a = auroc([s for s, l in zip(scores, lab) if l], [s for s, l in zip(scores, lab) if not l])
        null.append(a)
        ge += a >= obs - 1e-12
    null.sort()
    return (ge + 1) / (n + 1), {"mean": sum(null) / n, "q95": null[int(0.95 * n)]}


def cp(k, n):
    if n == 0:
        return [None, None]
    lo = 0.0 if k == 0 else float(beta.ppf(0.025, k, n - k + 1))
    hi = 1.0 if k == n else float(beta.ppf(0.975, k + 1, n - k))
    return [lo, hi]
