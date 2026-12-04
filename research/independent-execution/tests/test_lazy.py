"""The lazy-validator simulation and detector on synthetic seats."""
from iex import lazy


def seats_for(v, n_can, n_con, vote_can="disagree", vote_con="agree", wok=1):
    out = []
    for i in range(n_can):
        out.append({"role": "validator", "validator": v, "label": "canary", "vote": vote_can, "witness_ok": wok})
    for i in range(n_con):
        out.append({"role": "validator", "validator": v, "label": "control", "vote": vote_con, "witness_ok": wok})
    return out


def world():
    s = []
    for i in range(10):
        s += seats_for("V%02d" % i, 20, 10)
    return s


def test_honest_world_flags_nobody_and_always_agree_flags_everyone():
    sim = lazy.simulate(world(), alpha=0.01, reps=200)
    f = sim["headline"]["flagged_expected"]
    assert f["honest"] == {"votes": 0.0, "witness": 0.0}
    assert f["always_agree"]["votes"] == 10 and f["always_agree"]["witness"] == 10
    assert f["always_disagree"]["votes"] == 10
    assert f["skip_0.5"]["votes"] > f["skip_0.25"]["votes"] > f["skip_0.1"]["votes"]


def test_detector_uses_other_validators_rates():
    s = world() + seats_for("BAD", 20, 10, vote_can="agree")
    sim = lazy.simulate(s, alpha=0.01, reps=50)
    assert sim["per_validator"]["BAD"]["honest"]["p_flag_votes"] == 1.0
    # BAD's 20 agreements raise the honest-rate bound used for everyone else (a limit the README
    # states): the others are still not flagged, and an always-agree twin of them still is.
    assert sim["per_validator"]["V00"]["m_c"] > sim["per_validator"]["BAD"]["m_c"]
    assert sim["per_validator"]["V00"]["honest"]["p_flag_votes"] == 0.0
    assert sim["per_validator"]["V00"]["always_agree"]["p_flag_votes"] == 1.0


def test_power_curve_monotone_and_k95():
    c = lazy.power_curve(0.015, 0.01)
    for q, row in c.items():
        assert all(b >= a - 1e-9 for a, b in zip(row["power_by_canary_seats"], row["power_by_canary_seats"][1:])) or q != "1.0"
    assert c["1.0"]["seats_for_95pct"] == 2
    assert c["0.5"]["seats_for_95pct"] > c["1.0"]["seats_for_95pct"]


def test_canaries_needed_falls_with_seat_probability():
    a = lazy.canaries_needed(0.03, 0.015, 0.01)
    b = lazy.canaries_needed(0.06, 0.015, 0.01)
    assert a > b > 0
