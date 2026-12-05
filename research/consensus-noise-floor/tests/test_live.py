"""Runner rules, checked offline: budget, plan, rate limit, nonce format, key handling."""
import inspect

from nf import live, prompts


def test_plan_and_budget():
    p = live.plan()
    assert len(p) == 70 and len({j["key"] for j in p}) == 70
    per = {}
    for j in p:
        per[j["pid"]] = per.get(j["pid"], 0) + 1
    assert per == {"K1": 12, "K2": 12, "T1": 12, "T2": 12, "L1": 10, "L2": 12}
    assert len(p) + len(live.PRECHECK) + 2 <= live.MAX_TX <= 80


def test_rate_limit_and_user_agent():
    assert live.PER_MIN <= 25 and "consensus-noise-floor" in live.UA


def test_nonce_is_contract_valid():
    n = live.nonce_for("x")
    assert len(n) <= 40 and all(c.isalnum() or c == "-" for c in n)
    assert prompts.build("K1", n).startswith("Request id: " + n)


def test_key_is_written_under_lock_and_never_printed():
    src = inspect.getsource(live._key)
    assert "fcntl.flock" in src and "LOCK_EX" in src and "print" not in src
    assert live.ROLE == "noisefloor"
