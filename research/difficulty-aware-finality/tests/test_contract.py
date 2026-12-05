"""The contract embeds dfin/core.py verbatim and, in genlayer-test direct mode, returns exactly the offline
outputs recorded in data/live/plan.json."""
import hashlib
import json
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
C = str(ROOT / "contracts" / "difficulty_finality.py")
PLAN = json.loads((ROOT / "data" / "live" / "plan.json").read_text())


def strip(x):
    return {k: v for k, v in x.items() if k not in ("call", "name", "cal_sha256")}


def test_core_embedded_verbatim():
    core = (ROOT / "dfin" / "core.py").read_text()
    body = core[core.index("\nS = 1_000_000\n") + 1:]
    src = Path(C).read_text()
    start = src.index("\n", src.index("# ---- BEGIN verbatim copy")) + 1
    end = src.index("# ---- END verbatim copy ----")
    assert src[start:end] == body


@pytest.fixture
def df(direct_vm, direct_deploy, direct_alice):
    direct_vm.sender = direct_alice
    return direct_deploy(C)


@pytest.mark.parametrize("i", [0, 2, 3])
def test_calibrate_and_decide_match_offline(df, i):
    c, d = PLAN["calibrations"][i], PLAN["decisions"][i]
    assert strip(df.calibrate(c["name"], c["text"], c["sha256"], c["kind"], c["alpha_ppm"], c["delta_ppm"])) == c["expected"]
    assert strip(df.decide(d["name"], d["text"])) == d["expected"]


def test_wrong_hash_reverts(df, direct_vm):
    c = PLAN["calibrations"][0]
    with direct_vm.expect_revert("does not match"):
        df.calibrate(c["name"], c["text"], "0" * 64, c["kind"], c["alpha_ppm"], c["delta_ppm"])


def test_unknown_name_reverts(df, direct_vm):
    with direct_vm.expect_revert("unknown calibration"):
        df.decide("nope", "DFIN-ITEMS v1\n0 3 0 0 0 0 0\n")


def test_rejected_round_reverts(df, direct_vm):
    c = PLAN["calibrations"][3]
    df.calibrate(c["name"], c["text"], c["sha256"], c["kind"], c["alpha_ppm"], c["delta_ppm"])
    with direct_vm.expect_revert("only accepted"):
        df.decide(c["name"], "DFIN-ITEMS v1\n0 1 2 0 0 0 0\n")


def test_malformed_reverts(df, direct_vm):
    bad = "DFIN-CAL v1\n3 0 0 0 0 0 2\n"
    with direct_vm.expect_revert("err must be"):
        df.calibrate("x", bad, hashlib.sha256(bad.encode()).hexdigest(), "m1", 50000, 100000)
