"""PqVerify in genlayer-test direct mode (GenVM v0.2.16 Python SDK in-process; no web/LLM)."""
import base64
import json
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
C = str(ROOT / "contracts" / "pq_verify.py")
PAYLOADS = json.load(open(ROOT / "data" / "payloads.json"))["cases"]
D = base64.b64decode


def args(p, tampered=False):
    return [p["scheme"], p["param"], D(p["pk"]), D(p["msg"]), D(p["sig_tampered" if tampered else "sig"]), D(p["ctx"])]


@pytest.fixture
def pv(direct_vm, direct_deploy, direct_alice):
    direct_vm.sender = direct_alice
    return direct_deploy(C)


def test_vendored_library_is_identical():
    r = subprocess.run([sys.executable, str(ROOT / "scripts" / "vendor.py"), "--check"], capture_output=True)
    assert r.returncode == 0, r.stdout


def test_header_and_no_forbidden_imports():
    src = Path(C).read_text()
    assert src.startswith('# { "Depends": "py-genlayer:')
    for bad in ("import os", "import sys", "import random", "import time", "import secrets"):
        assert bad not in src


@pytest.mark.parametrize("p", PAYLOADS, ids=lambda p: p["id"])
def test_verify_valid_and_tampered(pv, p):
    assert pv.verify(*args(p), 1) is True
    assert pv.verify(*args(p, True), 1) is False
    st = pv.stats()
    assert st["calls"] == 2 and st["accepted"] == 1 and st["rejected"] == 1
    assert st["last"] == p["scheme"] + ":" + p["param"] and st["last_ok"] is False


@pytest.mark.parametrize("p", PAYLOADS, ids=lambda p: p["id"])
def test_check_view_reports_hash_calls(pv, p):
    r = pv.check(*args(p))
    assert r["ok"] is True and r["hash_calls"] == p["hash_calls"]


def test_reps_and_bounds(pv):
    p = next(x for x in PAYLOADS if x["id"] == "xmss-sha2-10-256")
    assert pv.verify(*args(p), 8) is True
    with pytest.raises(Exception, match=r"\[EXPECTED\] reps"):
        pv.verify(*args(p), 0)
    with pytest.raises(Exception, match=r"\[EXPECTED\] reps"):
        pv.verify(*args(p), 17)
    with pytest.raises(Exception, match=r"\[EXPECTED\] unknown scheme"):
        pv.verify("rsa", "", b"", b"", b"", b"", 1)


def test_noop_hash_loop_caps(pv):
    assert pv.noop() is True
    assert isinstance(pv.hash_loop("sha256", 1000), int)
    assert isinstance(pv.hash_loop("shake256", 1000), int)
    with pytest.raises(Exception, match=r"\[EXPECTED\] kind"):
        pv.hash_loop("md5", 10)
    with pytest.raises(Exception, match=r"\[EXPECTED\] n must"):
        pv.hash_loop("sha256", 200001)
    caps = pv.caps()
    assert caps["shake"] in ("hashlib", "pure-python-keccak") and "sha256" in caps["hashlib"]
    assert pv.stats()["calls"] == 3


def test_lint_passes():
    r = subprocess.run(["genvm-lint", "check", C], capture_output=True, text=True)
    if r.returncode == 127:
        pytest.skip("genvm-lint not installed")
    assert r.returncode == 0, r.stdout + r.stderr
