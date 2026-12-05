import json
import math
import os

import numpy as np
import pytest

from glweather import detect as D
from glweather import ingest as I
from glweather.stats import mantel_haenszel, wilson

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA = os.path.join(ROOT, "data")


def test_mh_single_stratum_is_plain_odds_ratio():
    m = mantel_haenszel([(10, 20, 5, 40)])
    assert math.isclose(m["or"], (10 * 40) / (20 * 5))
    assert m["ci95"][0] < m["or"] < m["ci95"][1]


def test_mh_skips_uninformative_strata():
    m = mantel_haenszel([(1, 0, 0, 0), (3, 1, 1, 3)])
    assert m["strata"] == 1


def test_wilson_bounds():
    lo, hi = wilson(10, 13)
    assert 0.49 < lo < 0.5 and 0.91 < hi < 0.92


def test_family_of():
    assert I.family_of("policy:prd-gemma-4-31b-it") == "gemma-4-31b"
    assert I.family_of("anthropic/claude-sonnet-5.5") == "claude-sonnet-5.5"
    assert I.family_of(None) == ""


def test_decode_tx_uses_registry_for_empty_node_config():
    tx = {"hash": "0xab", "consensus_history": {"consensus_results": [{"monitoring": {"PENDING": 100.0}, "validator_results": [
        {"vote": "agree", "node_config": {"address": "0xAA", "primary_model": {"model": "openai/gpt-6.1-sol", "provider": "openrouter"}}},
        {"vote": "idle", "node_config": {"address": "0xBB"}},
        {"vote": "timeout", "node_config": {}}]}]}}
    rows = I.decode_tx(tx, {"0xbb": {"family": "grok-4.3", "gateway": "llm-router"}})
    assert [(r["address"], r["family"], r["gateway"], r["vote"]) for r in rows] == [
        ("0xaa", "gpt-6.1-sol", "openrouter", "agree"), ("0xbb", "grok-4.3", "llm-router", "idle")]
    assert rows[0]["rid"] == "0xab:0" and rows[0]["t"] == 100.0


def test_cusum_and_scan_flag_a_burst_not_a_flat_series():
    E = np.full(20, 0.5)
    flat = np.array([1, 0] * 10, dtype=float)
    burst = flat.copy()
    burst[10:13] = 6
    f_flat = D.flags(flat, E, 4.0, 6.0)[0]
    f_burst = D.flags(burst, E, 4.0, 6.0)[0]
    assert not f_flat.any() and f_burst[10:13].all()


def test_empty_bins_are_never_flagged():
    O = np.array([5, 5, 0, 0, 0], dtype=float)
    E = np.array([0.5, 0.5, 0, 0, 0])
    f = D.flags(O, E, 1.0, 1.0)[0]
    assert f[:2].all() and not f[2:].any()


def test_permutation_keeps_each_validator_rate():
    seats = [{"t": float(i * 60), "address": "a" if i % 2 else "b", "vote": "timeout" if i % 5 == 0 else "agree"} for i in range(200)]
    st = D.Stream(seats, lambda s: s["vote"] == "timeout")
    y = st.permuted(np.random.default_rng(1))
    for g in st.groups:
        assert y[g].sum() == st.y[g].sum()


def test_episodes():
    assert D.episodes([0, 1, 1, 0, 1]) == [(1, 2), (4, 4)]


@pytest.mark.skipif(not os.path.exists(os.path.join(DATA, "summary.json")), reason="run analyze first")
def test_registered_results_are_consistent():
    s = json.load(open(os.path.join(DATA, "summary.json")))
    assert s["C1"]["cluster_rounds"] == 13
    assert s["C3"]["pass"] is True
    assert s["C3"]["router_cancelled"]["glweather"]["or"] == 2.0832
    assert s["C3"]["claude_sonnet_timeouts"]["glweather"]["or"] == 13.2
    assert s["C1"]["pass"] == (s["C1"]["detected"] / 13 >= 0.8 and s["C1"]["false_alarm"]["false_alarm_share"] <= 0.05)


def test_prereg_unchanged():
    import hashlib
    src = open(os.path.join(ROOT, "reproduce.py")).read()
    want = src.split('PREREG_SHA256 = "')[1].split('"')[0]
    assert hashlib.sha256(open(os.path.join(DATA, "prereg.json"), "rb").read()).hexdigest() == want


def test_dashboard_is_self_contained():
    p = os.path.join(ROOT, "dashboard", "index.html")
    if not os.path.exists(p):
        pytest.skip("build the dashboard first")
    import re
    html = open(p).read()
    hosts = set(re.findall(r'(?:src|href)="(https?://[^/"]+)', html))
    assert hosts <= {"https://cdnjs.cloudflare.com", "https://cdn.jsdelivr.net"}
    assert "<script src=" not in html


def test_leak_scan_clean():
    p = os.path.join(DATA, "leak_scan.json")
    if not os.path.exists(p):
        pytest.skip("run the leak scan first")
    assert json.load(open(p))["clean"] is True
