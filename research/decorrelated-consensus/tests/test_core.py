"""Mechanism properties: exact marginal preservation, estimator identities, sizing arithmetic."""
import hashlib
import math
from fractions import Fraction
from itertools import combinations

import pytest
from scipy import integrate, stats

from decor import core

S = core.S


def exact_inclusion(pi, corr):
    """Exact inclusion probabilities of the pivotal method by enumerating every branch
    (unit choice uniform over undecided units, outcome with its exact probability)."""
    out = [Fraction(0)] * len(pi)

    def rec(p, w):
        und = [i for i in range(len(p)) if 0 < p[i] < S]
        if len(und) < 2:
            for i in range(len(p)):
                if p[i] >= S:
                    out[i] += w
            return
        for i in und:
            wi = w / len(und)
            j = max((u for u in und if u != i), key=lambda u: (corr(i, u), -u))
            a, b = p[i], p[j]
            s = a + b
            if s < S:
                opts = [((0, s), Fraction(b, s)), ((s, 0), Fraction(a, s))]
            else:
                opts = [((S, s - S), Fraction(S - b, 2 * S - s)), ((s - S, S), Fraction(S - a, 2 * S - s))]
            for (x, y), pr in opts:
                q = list(p)
                q[i], q[j] = x, y
                rec(q, wi * pr)

    rec(list(pi), Fraction(1))
    return out


@pytest.mark.parametrize("weights,k", [([1, 1, 1, 1, 1], 2), ([5, 1, 3, 2, 7], 2), ([1, 2, 3, 4, 5, 6], 3)])
def test_pivotal_preserves_inclusion_exactly(weights, k):
    pi = core.inclusion_ppm(weights, k)
    phi = {(i, j): ((i * 7 + j * 13) % 11) * 50_000 for i in range(len(pi)) for j in range(i + 1, len(pi))}
    corr = lambda i, j: phi[(i, j) if i < j else (j, i)]  # noqa: E731
    got = exact_inclusion(pi, corr)
    assert got == [Fraction(x, S) for x in pi]


def test_partner_choice_does_not_matter_for_marginals():
    pi = core.inclusion_ppm([1] * 6, 3)
    a = exact_inclusion(pi, lambda i, j: -abs(i - j))
    b = exact_inclusion(pi, lambda i, j: abs(i - j))
    assert a == b == [Fraction(1, 2)] * 6


def test_inclusion_sums_and_caps():
    pi = core.inclusion_ppm([100, 1, 1, 1, 1, 1, 1], 3)
    assert sum(pi) == 3 * S and pi[0] == S and all(0 < x < S for x in pi[1:])
    assert core.inclusion_ppm([1] * 7, 7) == [S] * 7


def test_select_returns_k_and_is_deterministic():
    pi = core.inclusion_ppm([3, 1, 4, 1, 5, 9, 2, 6], 4)
    seed = hashlib.sha256(b"x").digest()
    c1 = core.pivotal_select(pi, lambda i, j: 0, seed)
    assert len(c1) == 4 and c1 == core.pivotal_select(pi, lambda i, j: 0, seed)


def test_correlated_pairs_repel():
    pi = core.inclusion_ppm([1] * 6, 2)
    corr = lambda i, j: S if {i, j} == {0, 1} else 0  # noqa: E731
    inc = exact_inclusion(pi, corr)
    assert inc == [Fraction(x, S) for x in pi]
    both = 0
    for d in range(3000):
        c = core.pivotal_select(pi, corr, hashlib.sha256(b"r%d" % d).digest())
        both += c == [0, 1]
    assert both / 3000 < 0.75 * (1 / 15)   # stock (SRS) co-selection is 1/15


def test_phi_identity_matches_float():
    ea, eb, n, d = 200_000, 300_000, 400, 120
    p11 = (0.2 + 0.3 - d / n) / 2
    ref = (p11 - 0.06) / math.sqrt(0.2 * 0.8 * 0.3 * 0.7)
    assert abs(core.phi_ppm(ea, eb, n, d) / S - ref) < 2e-6


def test_phi_clipped_to_frechet():
    assert core.phi_ppm(100_000, 100_000, 10, 0) / S == pytest.approx(1.0, abs=1e-5)
    assert core.phi_ppm(100_000, 100_000, 10, 10) / S <= 0


def test_moment_matches_beta_integral():
    e, rho = 220_000, 450_000
    al, be = (float(x) for x in core.beta_params(e, rho))
    for a, b in ((3, 2), (0, 5), (5, 0)):
        num = integrate.quad(lambda p: p ** a * (1 - p) ** b * stats.beta.pdf(p, al, be), 0, 1)[0]
        assert float(core.moment(e, rho, a, b)) == pytest.approx(num, rel=1e-6)


def test_p_wrong_independent_matches_binomial():
    e = 190_625
    p = float(core.p_wrong_final(e, 0, 5, 0))
    assert p == pytest.approx(stats.binom.sf(2, 5, 0.190625), rel=1e-12)


def test_appeals_monotone_and_correlation_hurts():
    a = [float(core.p_wrong_final(200_000, 400_000, 5, k)) for k in range(4)]
    b = [float(core.p_wrong_final(200_000, 0, 5, k)) for k in range(4)]
    assert all(x >= y for x, y in zip(a, a[1:])) and all(x > y for x, y in zip(a, b))


def test_posterior_symmetry_and_independence():
    e = 200_000
    assert core.posterior_wrong(e, 300_000, 2, 2) == Fraction(1, 2)
    ind = core.posterior_wrong(e, 0, 5, 0)
    assert ind == Fraction(e, S) ** 5 / (Fraction(e, S) ** 5 + Fraction(S - e, S) ** 5)
    assert core.posterior_wrong(e, 600_000, 5, 0) > 100 * ind


def test_kish():
    assert core.kish_neff_ppm(5, 0) == 5 * S and core.kish_neff_ppm(5, S - 1) < S + 10
