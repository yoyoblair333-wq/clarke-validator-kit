"""Unit tests for the mechanism ABM. Run: python3 -m pytest -q tests/"""
import os
import sys
from dataclasses import replace

import numpy as np
import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from abm import Model, Params, HONEST, LAZY, RANDOM, FLAKY, CARTEL, gumbel_committees, inclusion_probability  # noqa: E402
import calibration as cal  # noqa: E402

POP = cal.bradbury_population()


def test_population_matches_stake_table():
    assert POP["stake"].size == 48
    assert abs(POP["stake"].sum() - 9_376_822) < 20  # committee-capture: 9,376,822 GEN at epoch 10
    assert POP["labs"].sum() == 11


def test_committees_are_distinct_and_respect_eligibility():
    rng = np.random.default_rng(0)
    w = np.sqrt(POP["stake"])
    elig = np.ones(48, bool)
    elig[:5] = False
    m = gumbel_committees(rng, w, elig, 2000, 5)
    assert all(len(set(r)) == 5 for r in m)
    assert not np.isin(m, np.arange(5)).any()


def test_equal_weights_give_hypergeometric_majority():
    # 11 of 48 equal validators win >= 3 of 5 seats with probability 7.16% (committee-capture, exact)
    rng = np.random.default_rng(1)
    m = gumbel_committees(rng, np.ones(48), np.ones(48, bool), 200_000, 5)
    p = ((m < 11).sum(1) >= 3).mean()
    assert abs(p - 0.0716) < 0.003


def test_inflation_pool_is_conserved_and_flat_share_holds():
    m = Model(POP["stake"], np.full(48, HONEST), POP["timeout"], Params(), np.random.default_rng(2))
    r = m.reward(np.ones(48, bool))
    assert abs(r.sum() - Params().inflation_pool) < 1e-6
    rec = np.ones(48, bool)
    rec[0] = False
    r2 = m.reward(rec)
    assert r2[0] == 0 and abs(r2.sum() - Params().inflation_pool) < 1e-6


def test_lazy_never_disagrees_and_makes_no_validator_calls():
    p = Params()
    st = np.full(48, LAZY)
    m = Model(POP["stake"], st, POP["timeout"], p, np.random.default_rng(3))
    led, s = m.run_epoch()
    assert s["split_counts"][1:].sum() == 0
    # only leader seats execute: about one call per five seats
    assert 0.15 < led["calls"].sum() / led["seats"].sum() < 0.25


def test_all_lazy_accepts_every_wrong_result():
    m = Model(POP["stake"], np.full(48, LAZY), POP["timeout"], Params(), np.random.default_rng(4))
    tot = wrong = 0
    for _ in range(5):
        _, s = m.run_epoch()
        tot += s["wrong_proposed"]
        wrong += s["accepted_wrong_first"]
    assert tot > 0 and wrong == tot


def test_honest_split_counts_close_to_bradbury():
    v = cal.validate_votes(seeds=4, epochs=6)
    assert abs(v["unanimous_agree_model"] - 0.9808) < 0.004


def test_three_strikes_ban_and_slash():
    p = replace(Params(), flaky_miss=1.0)
    st = np.full(48, HONEST)
    st[0] = FLAKY
    m = Model(POP["stake"], st, POP["timeout"], p, np.random.default_rng(5))
    led, s = m.run_epoch()
    assert led["strikes"][0] >= 3
    assert abs(led["slash"][0] - 0.008 * POP["stake"][0] * led["strikes"][0]) < 1e-6
    assert led["reward"][0] == 0  # banned: no inflation this epoch
    assert m.ban_left[0] == 1
    led2, _ = m.run_epoch()
    assert led2["seats"][0] == 0 and led2["reward"][0] == 0


def test_canary_flags_lazy_not_honest_at_zero_honest_miss():
    p = replace(Params(), canaries=200, honest_canary_miss=0.0, honest_false_dissent=0.0)
    st = np.full(48, HONEST)
    st[:4] = LAZY
    m = Model(POP["stake"], st, POP["timeout"], p, np.random.default_rng(6))
    flagged = np.zeros(48, bool)
    for _ in range(3):
        m.run_epoch()
        flagged |= m.ban_left > 0
    assert flagged[:4].all() and not flagged[4:].any()


def test_random_voter_caught_by_positive_or_negative_controls():
    p = replace(Params(), canaries=200, honest_canary_miss=0.0, honest_false_dissent=0.0)
    st = np.full(48, HONEST)
    st[:4] = RANDOM
    m = Model(POP["stake"], st, POP["timeout"], p, np.random.default_rng(7))
    flagged = np.zeros(48, bool)
    for _ in range(3):
        m.run_epoch()
        flagged |= m.ban_left > 0
    assert flagged[:4].all() and not flagged[4:].any()


def test_failed_appeal_bond_goes_to_agreeing_appeal_seats():
    # everyone lazy: every appeal fails and the whole bond is paid out
    p = replace(Params(), griefer_rate=0.2, bond=700.0)
    m = Model(POP["stake"], np.full(48, LAZY), POP["timeout"], p, np.random.default_rng(8))
    led, s = m.run_epoch()
    assert s["appeals"] > 0 and s["overturns"] == 0
    assert abs(led["bond"].sum() - 700.0 * s["appeals"]) < 1e-6
    assert abs(s["appellant_net"] + 700.0 * s["appeals"]) < 1e-6


def test_successful_appeal_pays_one_and_a_half_bonds():
    # everyone random: appeals overturn about half the time; profit is 1.5x bond
    p = replace(Params(), griefer_rate=0.3, bond=100.0)
    m = Model(POP["stake"], np.full(48, RANDOM), POP["timeout"], p, np.random.default_rng(9))
    _, s = m.run_epoch()
    assert abs(s["appellant_net"] - (150.0 * s["overturns"] - 100.0 * (s["appeals"] - s["overturns"]))) < 1e-6


def test_cartel_population_and_capture():
    pop = cal.add_cartel(POP, 0.10)
    assert pop["cartel_k"] == 24
    st = np.full(pop["stake"].size, HONEST)
    st[pop["cartel"]] = CARTEL
    m = Model(pop["stake"], st, pop["timeout"], replace(Params(), cartel_p_dis=0.0), np.random.default_rng(10))
    led_tx = cap = 0
    for _ in range(3):
        _, s = m.run_epoch()
        led_tx += s["cartel_led"]
        cap += s["cartel_captured"]
    # if honest validators never object, every cartel-led target is captured unless an appeal overturns it
    assert led_tx > 0 and cap >= 0.9 * led_tx


def test_inclusion_probabilities_sum_to_committee_size():
    p = inclusion_probability(np.sqrt(POP["stake"]), 5, np.random.default_rng(11), 20000)
    assert abs(p.sum() - 5) < 1e-9


def test_reward_rule_reproduces_bradbury_gini():
    r = cal.validate_rewards()
    e10 = [x for x in r["by_epoch"] if x["epoch"] == 10][0]
    assert abs(e10["gini_forward_sim"] - 0.1157) < 0.002
    assert max(x["max_rel_error_rule"] for x in r["by_epoch"]) < 0.005


def test_copier_timeouts_switch():
    # off (default): copiers never time out; on: they time out at their own measured rate
    for flag in (False, True):
        p = replace(Params(), copier_timeouts=flag)
        m = Model(POP["stake"], np.full(48, LAZY), np.full(48, 0.2), p, np.random.default_rng(12))
        _, s = m.run_epoch()
        if flag:
            assert s["complete"] < 0.5 * s["tx"]  # with a 20% timeout rate most 5-seat rounds are incomplete
        else:
            assert s["complete"] == s["tx"]
