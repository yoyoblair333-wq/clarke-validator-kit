"""Both contracts in genlayer-test 0.29.2 direct mode (GenVM v0.2.16 Python SDK in-process).

Optional (needs genlayer-test); verify.py does not depend on it. Run:
    pytest -q -p gltest.direct.pytest_plugin tests/test_contracts_direct.py
Direct mode does not deliver messages, so the Emitter test checks state and that act() runs
with its three emits; the Sink test calls deliver()/commit() directly as a pretend parent.
"""
import json
import os
import re

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
EMITTER = os.path.join(ROOT, "contracts", "emitter.py")
SINK = os.path.join(ROOT, "contracts", "sink.py")
RPC = "https://studio.genlayer.com/api"
SINK_ADDR = "0x" + "5a" * 20
SWITCH = "0x" + "11" * 20


def balance(vm, wei):
    vm.mock_web("^" + re.escape(RPC) + "$", {"method": "POST", "response": {
        "status": 200, "headers": {}, "body": json.dumps({"jsonrpc": "2.0", "id": 1, "result": hex(wei)}).encode()}})


@pytest.fixture
def deploy(direct_deploy):
    def _d(path):
        return direct_deploy(path, sdk_version="v0.2.16")
    return _d


def test_emitter_odd_and_even(direct_vm, deploy, direct_alice):
    direct_vm.sender = direct_alice
    e = deploy(EMITTER)
    balance(direct_vm, 7)
    assert e.act(SINK_ADDR, SWITCH) == "1:odd"
    direct_vm.clear_mocks()
    balance(direct_vm, 8)
    assert e.act(SINK_ADDR, SWITCH) == "2:even"
    d = json.loads(e.dump())
    assert d == {"seq": 2, "outcomes": {"1": "odd", "2": "even"}}


def test_sink_receivers(direct_vm, deploy, direct_alice, direct_bob):
    direct_vm.sender = direct_alice
    s = deploy(SINK)
    direct_vm.sender = direct_bob            # pretend parent
    # kept appeal: the same two messages twice, then the commit
    for _ in range(2):
        s.deliver(1, 0, "ping:odd")
        s.deliver(1, 1, "approve")
    s.commit(1, json.dumps([[0, "ping:odd"], [1, "approve"]]))
    # flipped appeal: odd round, then even re-execution, commit says even
    s.deliver(2, 0, "ping:odd")
    s.deliver(2, 1, "approve")
    s.deliver(2, 0, "ping:even")
    s.commit(2, json.dumps([[0, "ping:even"]]))
    d = json.loads(s.dump())
    assert d["naive_credits"] == 3
    assert d["g_credits"] == 1
    assert d["stats"]["acc_duplicate"] == 2
    assert d["stats"]["acc_conflict"] == 1
    assert d["stats"]["fin_orphaned"] == 2
    assert len(d["log"]) == 9
    import sys
    sys.path.insert(0, os.path.join(ROOT, "scripts"))
    from receivers import parse_log, replay
    r = replay(parse_log(d["log"]))
    assert (r["naive_credits"], r["g_credits"], r["stats"]) == (d["naive_credits"], d["g_credits"], d["stats"])
