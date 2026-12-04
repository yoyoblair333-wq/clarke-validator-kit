"""The round model: seat states, exact enumeration and the Monte Carlo agree."""
from math import comb

import numpy as np
import pytest

from monoculture.chains import Candidate
from monoculture.model import (BASE, CHANGED, DOWN, NOISE, Incident, Network, exact_first_round,
                               seat_probs, simulate, state_matrix)

A, B, C = Candidate("a", "gw1"), Candidate("b", "gw1"), Candidate("c", "gw2")
GW1 = lambda c: c.gateway == "gw1"


def test_fail_fast_falls_through_to_next_gateway():
    p = seat_probs([A, C], Incident("x", outage=GW1))
    assert p[BASE] == pytest.approx(1.0)


def test_hang_takes_the_seat_down():
    p = seat_probs([A, C], Incident("x", outage=GW1, fallback="hang"))
    assert p[DOWN] == pytest.approx(1.0)


def test_same_gateway_fallback_does_not_help():
    p = seat_probs([A, B], Incident("x", outage=GW1))
    assert p[DOWN] == pytest.approx(1.0)


def test_partial_severity():
    p = seat_probs([A], Incident("x", outage=GW1, severity=0.3))
    assert p[BASE] == pytest.approx(0.7) and p[DOWN] == pytest.approx(0.3)
    p = seat_probs([A, C], Incident("x", outage=GW1, severity=0.3, fallback="hang"))
    assert p[BASE] == pytest.approx(0.7) and p[DOWN] == pytest.approx(0.3)


def test_changed_answers_only_from_the_model_that_answers():
    inc = Incident("x", changed=lambda c: c.family == "c")
    assert seat_probs([A, C], inc)[CHANGED] == 0           # 'c' is only a fallback
    assert seat_probs([C, A], inc)[CHANGED] == pytest.approx(1)


def test_noise_is_added_on_top():
    p = seat_probs([A], Incident("none"), noise_dissent=0.1, noise_timeout=0.2)
    assert p.sum() == pytest.approx(1)
    assert p[DOWN] == pytest.approx(0.2) and p[NOISE] == pytest.approx(0.08)


def iid_accept(q_ok, k=5):
    """Exact one-round acceptance when every seat independently answers BASE with q_ok
    and is otherwise DOWN: the leader must answer and > k/2 seats in total agree."""
    need = k // 2  # others needed besides the leader
    return q_ok * sum(comb(k - 1, j) * q_ok ** j * (1 - q_ok) ** (k - 1 - j) for j in range(need, k))


@pytest.mark.parametrize("sev", [0.0, 0.2, 0.5, 0.8])
def test_exact_enumeration_matches_closed_form(sev):
    net = Network(chains=[[A]] * 8, weight=np.ones(8), rotations=0)
    r = exact_first_round(net, Incident("x", outage=GW1, severity=sev))
    assert r["accepted_base"] == pytest.approx(iid_accept(1 - sev), abs=1e-12)


def test_monte_carlo_matches_exact_on_mixed_population():
    chains = [[A, C]] * 4 + [[A, B]] * 4 + [[C]] * 3 + [[B, A]] * 3
    net = Network(chains=chains, weight=np.ones(len(chains)), rotations=0)
    inc = Incident("x", outage=GW1, fallback="fail_fast", changed=lambda c: c.family == "c")
    ex = exact_first_round(net, inc)
    mc = simulate(net, inc, 200_000, seed=3)
    assert mc["accepted_base"] == pytest.approx(ex["accepted_base"], abs=0.005)
    assert mc["accepted_changed"] == pytest.approx(ex["accepted_changed"], abs=0.005)


def test_rotations_compound_like_independent_retries():
    net = Network(chains=[[A]] * 30, weight=np.ones(30), rotations=3)
    a = iid_accept(0.6)
    mc = simulate(net, Incident("x", outage=GW1, severity=0.4), 200_000, seed=1)
    assert mc["undetermined"] == pytest.approx((1 - a) ** 4, abs=0.005)


def test_full_monoculture_flip_is_invisible_to_consensus():
    net = Network(chains=[[A]] * 10, weight=np.ones(10))
    r = simulate(net, Incident("x", changed=lambda c: True), 20_000, seed=0)
    assert r["accepted_changed"] == 1.0 and r["first_round_accepted"] == 1.0
    assert r["appeal_overturns_flip"] == 0.0


def test_full_outage_stalls_everything_unless_errors_agree():
    net = Network(chains=[[A]] * 10, weight=np.ones(10))
    assert simulate(net, Incident("x", outage=GW1), 5000, 0)["undetermined"] == 1.0
    net.error_agree = True
    assert simulate(net, Incident("x", outage=GW1), 5000, 0)["accepted_error"] == 1.0


def test_studio_secondary_rescues_fast_failures_but_not_hangs():
    net = Network(chains=[[A]] * 3 + [[C]] * 1, weight=np.ones(4), studio_secondary=True)
    p = state_matrix(net, Incident("x", outage=GW1))
    # an A-validator draws its secondary from the 3 others: 1 of 3 is C
    assert p[0, BASE] == pytest.approx(1 / 3)
    p = state_matrix(net, Incident("x", outage=GW1, fallback="hang"))
    assert p[0, DOWN] == pytest.approx(1.0)


def test_weighted_committees_follow_weights():
    rng = np.random.default_rng(0)
    from monoculture.model import _draw_committees
    w = np.array([8.0, 1, 1, 1, 1, 1, 1, 1])
    m = _draw_committees(rng, w, 50_000, 1)
    assert (m[:, 0] == 0).mean() == pytest.approx(8 / 15, abs=0.01)
