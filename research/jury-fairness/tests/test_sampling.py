"""The exact maths in jury.sampling against brute force, closed forms and simulation."""
import numpy as np
import pytest

from jury.sampling import (brute_force_count, brute_force_inclusion, draw_committees, hypergeom_at_least,
                           inclusion_probs, majority, mc_attacker_seats, p_at_least, p_majority,
                           p_majority_and_leader, seat_distribution)


@pytest.mark.parametrize("seed,N,n", [(1, 6, 2), (2, 8, 3), (3, 9, 5), (4, 7, 6)])
def test_inclusion_matches_enumeration(seed, N, n):
    w = np.random.default_rng(seed).uniform(0.2, 5, N)
    assert np.abs(inclusion_probs(w, n) - brute_force_inclusion(w, n)).max() < 1e-10


def test_inclusion_sums_to_committee_size_on_bradbury_like_weights():
    w = np.sqrt(np.random.default_rng(5).uniform(42_000, 460_000, 48))
    for n in (5, 7, 11, 23):
        assert abs(inclusion_probs(w, n).sum() - n) < 1e-9


def test_inclusion_equal_weights_is_n_over_N():
    assert np.allclose(inclusion_probs(np.ones(20), 5), 0.25, atol=1e-12)


@pytest.mark.parametrize("k,H,n", [(3, 6, 4), (2, 7, 5), (4, 4, 5)])
def test_seat_distribution_matches_enumeration(k, H, n):
    rng = np.random.default_rng(k * 10 + H)
    hon = rng.uniform(0.5, 4, H)
    wa = 1.7
    bf = brute_force_count(np.r_[np.full(k, wa), hon], range(k), n)
    ex = seat_distribution(k, wa, hon, n)
    assert np.abs(bf[: len(ex)] - ex).max() < 1e-10
    assert abs(ex.sum() - 1) < 1e-10


@pytest.mark.parametrize("k,H,n", [(24, 48, 5), (100, 48, 7), (13, 48, 11), (300, 48, 23), (49, 48, 47)])
def test_equal_weights_reduce_to_hypergeometric(k, H, n):
    m = majority(n)
    assert abs(p_at_least(m, k, 1.0, np.ones(H), n) - hypergeom_at_least(m, k, H, n)) < 1e-10


def test_majority_and_uniform_leader_matches_enumeration():
    hon = np.array([1.0, 2.0, 3.0, 1.5, 2.5])
    k, wa, n = 3, 1.2, 5
    bf = brute_force_count(np.r_[np.full(k, wa), hon], range(k), n)
    expect = sum(bf[j] * j / n for j in range(majority(n), k + 1))
    assert abs(p_majority_and_leader(k, wa, hon, n) - expect) < 1e-10


def test_monte_carlo_agrees_with_exact():
    rng = np.random.default_rng(11)
    hon = np.sqrt(np.random.default_rng(3).uniform(50_000, 450_000, 48))
    for k, n in ((13, 5), (40, 11), (60, 23)):
        p = p_majority(k, np.sqrt(42_000), hon, n)
        s = mc_attacker_seats(k, np.sqrt(42_000), hon, n, 400_000, rng)
        mc = (s >= majority(n)).mean()
        assert abs(mc - p) < 4 * np.sqrt(p * (1 - p) / 400_000) + 1e-6


def test_draw_committees_frequencies_match_inclusion():
    rng = np.random.default_rng(2)
    w = np.array([1, 2, 3, 4, 5, 6, 7, 8.0])
    c = draw_committees(w, 3, 300_000, rng)
    assert (np.sort(c, axis=1)[:, 1:] != np.sort(c, axis=1)[:, :-1]).all()  # no repeats
    freq = np.bincount(c.ravel(), minlength=8) / 300_000
    assert np.abs(freq - inclusion_probs(w, 3)).max() < 0.004


def test_draw_committees_respects_exclusion():
    rng = np.random.default_rng(4)
    ex = np.zeros(10, bool)
    ex[[0, 3]] = True
    c = draw_committees(np.ones(10), 7, 2000, rng, exclude_mask=ex)
    assert not np.isin(c, [0, 3]).any()


def test_edge_cases():
    hon = np.ones(5)
    assert p_at_least(0, 3, 1.0, hon, 5) == 1.0
    assert p_at_least(4, 3, 1.0, hon, 5) == 0.0
    assert p_at_least(2, 3, 1.0, hon, 8) == 1.0   # everyone seated


def test_heavy_identities_still_accurate():
    rng = np.random.default_rng(8)
    hon = rng.uniform(0.5, 4, 5)
    for wa in (20.0, 100.0):
        bf = brute_force_count(np.r_[np.full(3, wa), hon], range(3), 4)
        assert np.abs(bf[:4] - seat_distribution(3, wa, hon, 4)).max() < 1e-5


def test_inclusion_random_small_pools():
    rng = np.random.default_rng(0)
    for _ in range(25):
        N = int(rng.integers(5, 9))
        n = int(rng.integers(1, N))
        w = rng.uniform(0.05, 10, N)
        assert np.abs(inclusion_probs(w, n) - brute_force_inclusion(w, n)).max() < 1e-10
