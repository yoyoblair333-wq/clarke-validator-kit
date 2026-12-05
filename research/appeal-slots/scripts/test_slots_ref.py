#!/usr/bin/env python3
"""Property tests for scripts/slots_ref.py (Hypothesis, derandomized).

    python3 -m pytest -q scripts/test_slots_ref.py       (or: python3 scripts/test_slots_ref.py)

test_window_theorems runs 100,000 random configurations and checks, on every one:
  - P2 and P4a-c unconditionally;
  - T1 (exclusive): F >= K-1, MaxLat <= L-1, K*L <= W  =>  P1a, P1b, P2s;
  - T2 (cumulative): F >= K-1, (K-1)*L + MaxLat <= W-1  =>  P1a, P1b; with MaxLat <= L-1 also P2s;
  - T3 (absent holders): exclusive, all willing, A absent, F >= A, MaxLat <= L-1, (A+1)*L <= W  =>  P1b.
The seed tests check the snapshot rule and the withholding bound with the SHA-256 lottery.
The run writes data/property_tests.json (examples run, examples where each theorem's premise held).
"""
import json, os, sys, tempfile

# keep Hypothesis's cache out of the study folder
os.environ.setdefault("HYPOTHESIS_STORAGE_DIRECTORY", os.path.join(tempfile.gettempdir(), "appeal-slots-hypothesis"))

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from hypothesis import given, settings, strategies as st, HealthCheck  # noqa: E402
import slots_ref as R  # noqa: E402

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
N_MAIN = 100_000
COUNTS = {"examples": 0, "T1_premise": 0, "T2_premise": 0, "T2_P2s_premise": 0, "T3_premise": 0}
SETTINGS = dict(derandomize=True, database=None, deadline=None,
                suppress_health_check=list(HealthCheck))


@st.composite
def window_case(draw):
    K = draw(st.integers(2, 6))
    rule = draw(st.sampled_from(["excl", "cum"]))
    F = draw(st.integers(0, K))
    L = draw(st.integers(1, 6))
    W = draw(st.integers(1, 40))
    max_lat = draw(st.integers(0, 7))
    names = ["pool"] + [f"0x{i:040x}" for i in range(2, K + 1)]
    order = draw(st.permutations(names))
    willing = draw(st.sets(st.sampled_from(names)))
    absent = draw(st.sets(st.sampled_from(names)))
    lat = {a: draw(st.integers(0, max_lat)) for a in names}
    c1 = draw(st.integers(1, 9))
    c2 = draw(st.integers(1, 9))
    zeta = draw(st.sampled_from([(3, 2), (1, 1), (5, 3), (7, 4)]))
    schedule = draw(st.sampled_from(R.ALL_SCHEDULES))
    outcome = draw(st.sampled_from(["win", "lose"]))
    return K, rule, F, L, W, max_lat, order, willing, absent, lat, c1, c2, zeta, schedule, outcome


@settings(max_examples=N_MAIN, **SETTINGS)
@given(window_case())
def test_window_theorems(case):
    K, rule, F, L, W, max_lat, order, willing, absent, lat, c1, c2, zeta, schedule, outcome = case
    d = R.Decision(order, "pool", {"m1": c1, "m2": c2}, c1 + c2, zeta, F, L, W, rule)
    d.run(willing, absent, lat, schedule)
    d.settle(outcome)
    p = d.properties(willing, absent)
    COUNTS["examples"] += 1
    assert p["P2"] and p["P4a"] and p["P4b"] and p["P4c"], p
    if rule == "excl" and F >= K - 1 and max_lat <= L - 1 and K * L <= W:
        COUNTS["T1_premise"] += 1
        assert p["P1a"] and p["P1b"] and p["P2s"], (p, case)
    if rule == "cum" and F >= K - 1 and (K - 1) * L + max_lat <= W - 1:
        COUNTS["T2_premise"] += 1
        assert p["P1a"] and p["P1b"], (p, case)
        if max_lat <= L - 1:
            COUNTS["T2_P2s_premise"] += 1
            assert p["P2s"], (p, case)
    A = len(absent)
    if (rule == "excl" and set(willing) == set(order) and A < K and F >= A and max_lat <= L - 1
            and (A + 1) * L <= W):
        COUNTS["T3_premise"] += 1
        assert p["P1b"], (p, case)


@settings(max_examples=2_000, **SETTINGS)
@given(st.integers(2, 8), st.integers(0, 4), st.lists(st.integers(0, 2**32), min_size=1, max_size=4),
       st.data())
def test_seed_withholding_bound(k, late, vals, data):
    """One withholder (the last input) reaches at most 2 slot-1 holders; late registrations are ignored."""
    reg = R.Registry()
    for i in range(k):
        reg.register(f"0x{i:040x}")
    snap = reg.snapshot("tx")
    for i in range(late):
        reg.register(f"0xlate{i}")
    assert reg.snapshot("tx") == snap
    reach = {R.slot_order(R.seed_of("tx", 0, vals[:-1] + [v]), snap)[0] for v in (vals[-1], None)}
    assert len(reach) <= 2


def test_free_value_reaches_everyone():
    """Concrete negative control: with 64 free values and 5 eligible actors, every actor is reachable."""
    snap = tuple(sorted(f"0x{i:040x}" for i in range(5)))
    free = {R.slot_order(R.seed_of("tx", 0, [7, v]), snap)[0] for v in range(64)}
    assert len(free) == 5


if __name__ == "__main__":
    test_window_theorems()
    test_seed_withholding_bound()
    test_free_value_reaches_everyone()
    import hypothesis
    COUNTS["hypothesis_version"] = hypothesis.__version__
    COUNTS["result"] = "no counterexample"
    json.dump(COUNTS, open(os.path.join(HERE, "data", "property_tests.json"), "w"), indent=1, sort_keys=True)
    print(json.dumps(COUNTS))
