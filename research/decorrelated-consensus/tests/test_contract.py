"""The contract embeds decor/core.py verbatim, and in genlayer-test direct mode returns exactly the
offline outputs recorded in data/live/plan.json."""
import json
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
C = str(ROOT / "contracts" / "decorr_consensus.py")
PLAN = json.loads((ROOT / "data" / "live" / "plan.json").read_text())
LEDGER = (ROOT / "data" / "live" / "ledger.txt").read_text()


def strip(x):
    return {k: v for k, v in x.items() if k not in ("call", "ledger_sha256", "seed")}


def test_core_embedded_verbatim():
    core = (ROOT / "decor" / "core.py").read_text()
    body = core[core.index("\nS = 1_000_000\n") + 1:]
    src = Path(C).read_text()
    start = src.index("# ---- BEGIN verbatim copy")
    start = src.index("\n", start) + 1
    end = src.index("# ---- END verbatim copy ----")
    assert src[start:end] == body


@pytest.fixture
def dc(direct_vm, direct_deploy, direct_alice):
    direct_vm.sender = direct_alice
    return direct_deploy(C)


def test_full_flow_matches_offline(dc):
    r = dc.post_ledger(LEDGER, PLAN["ledger_sha256"])
    assert r["units"] == 20
    assert strip(dc.estimate()) == PLAN["estimate_expected"]
    for s in PLAN["selects"][:3]:
        assert strip(dc.select(s["seed"], s["k"], s["weights"])) == s["expected"]
    for s in PLAN["sizes"][:2]:
        assert strip(dc.size(*s["args"])) == s["expected"]
    for s in PLAN["posteriors"]:
        assert strip(dc.posterior(*s["args"])) == s["expected"]


def test_wrong_hash_reverts(dc, direct_vm):
    with direct_vm.expect_revert("does not match"):
        dc.post_ledger(LEDGER, "0" * 64)


def test_no_ledger_reverts(dc, direct_vm):
    with direct_vm.expect_revert("no ledger"):
        dc.estimate()


def test_malformed_ledger_reverts(dc, direct_vm):
    import hashlib
    bad = "DECORR-LEDGER v1\nunits 3\nP 2 1 5 1\n"
    with direct_vm.expect_revert("bad pair"):
        dc.post_ledger(bad, hashlib.sha256(bad.encode()).hexdigest())
