"""Model-attestation check: does a validator's probe evidence support the model it claims?

Rule (one parameter, tau): pool the held-out class probabilities of a validator's k most
recent probe answers (pom.model.pooled_posterior); flag the validator if the pooled
probability of the family it claims is below tau. A flag means "these answers do not
look like the claimed family", never "this validator cheated": it should open a review,
not a slash (see README, Recommendations).

Two error rates, both measured on held-out answers only:
  false-positive rate  honest validator (claim = true family) is flagged
  detection rate       validator whose answers come from family A while it claims B is flagged
"""
from collections import defaultdict

import numpy as np

from .model import pooled_posterior, SEED


def _rows_by_unit(units):
    by = defaultdict(list)
    for i, u in enumerate(units):
        by[u].append(i)
    return by


def attestation_rates(P, y, units, classes, k, tau, draws=300, seed=SEED, eps=1e-4,
                      claim_filter=None):
    """Return dict(fpr, fpr_n, detect, detect_n, pairs).

    P      held-out probabilities (rows = answers, columns = classes)
    y      true family per answer; units = validator pseudonym per answer
    claim_filter(actual, claimed) -> bool limits which substitutions are counted."""
    rng = np.random.default_rng(seed)
    L = np.log(np.clip(P, eps, 1.0))
    col = {c: i for i, c in enumerate(classes)}
    fp = fpn = det = detn = 0
    pairs = set()
    for u, rows in _rows_by_unit(units).items():
        if len(rows) < k:
            continue
        actual = y[rows[0]]
        for _ in range(draws):
            pick = rng.choice(rows, k, replace=False)
            post = pooled_posterior(L[pick])
            fp += int(post[col[actual]] < tau)
            fpn += 1
            for c in classes:
                if c == actual or (claim_filter and not claim_filter(actual, c)):
                    continue
                det += int(post[col[c]] < tau)
                detn += 1
                pairs.add((actual, c))
    return {"fpr": fp / fpn if fpn else float("nan"), "fpr_n": fpn,
            "detect": det / detn if detn else float("nan"), "detect_n": detn, "pairs": len(pairs)}


def network_false_flags(fpr_per_check, validators, checks_per_year):
    """Expected honest validators flagged per year if each check is independent."""
    return fpr_per_check * validators * checks_per_year
