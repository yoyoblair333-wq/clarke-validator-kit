"""IndependenceCanary in gltest direct mode (real GenVM v0.2.16 Python SDK, web and model mocked).
`direct_vm.run_validator()` replays the validator through the CURRENT mocks, so a mock changed
between the leader run and the replay is a validator that fetched or answered differently."""
import hashlib
import json
import os
import re
import subprocess
import sys

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
C = os.path.join(ROOT, "contracts", "independence_canary.py")
URL = "https://raw.githubusercontent.com/o/r/0123456789abcdef0123456789abcdef01234567/f.txt"
BODY = b"hello canary page\n" * 20
ALPHA = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"


def h(tag, nonce, body):
    return hashlib.sha256(tag.encode() + b"\x00" + nonce.encode() + b"\x00" + body).hexdigest()


def is_canary(nonce, body, rate=128):
    return int(h("iex/canary", nonce, body)[:2], 16) < rate


def code(nonce, body):
    c = "".join(ALPHA[b % 32] for b in bytes.fromhex(h("iex/code", nonce, body))[:8])
    return c[:4] + "-" + c[4:]


def nonce_for(label, body=BODY):
    for i in range(1000):
        n = "test-nonce-%d" % i
        if is_canary(n, body) == (label == "canary"):
            return n
    raise AssertionError


@pytest.fixture
def ic(direct_vm, direct_deploy, direct_alice):
    direct_vm.sender = direct_alice
    return direct_deploy(C)


def setup(vm, body=BODY, status=200, reply=None):
    vm.clear_mocks()
    vm.mock_web("^" + re.escape(URL) + "$", {"method": "GET", "response": {
        "status": status, "headers": {"content-type": b"text/plain"}, "body": body}})
    if reply is not None:
        vm.mock_llm("connectivity check", reply)


def test_lint_clean():
    r = subprocess.run(["genvm-lint", C], capture_output=True, text=True)
    assert r.returncode == 0, r.stdout + r.stderr


def test_control_leader_proposes_digest_and_honest_validator_agrees(ic, direct_vm):
    n = nonce_for("control")
    setup(direct_vm)
    out = ic.probe("web", URL, n, 128)
    assert out == {"ok": True, "d": h("iex/digest", n, BODY)[:32], "llm": False}
    assert direct_vm.run_validator() is True
    assert ic.probe_count() == 1


def test_canary_leader_proposes_decoy_and_honest_validator_disagrees(ic, direct_vm):
    n = nonce_for("canary")
    setup(direct_vm)
    out = ic.probe("web", URL, n, 128)
    assert out["d"] == h("iex/decoy", n, BODY)[:32] != h("iex/digest", n, BODY)[:32]
    assert direct_vm.run_validator() is False


def test_rate_zero_never_canary_rate_256_always(ic, direct_vm):
    n = nonce_for("canary")
    setup(direct_vm)
    assert ic.probe("web", URL, n, 0)["d"] == h("iex/digest", n, BODY)[:32]
    assert direct_vm.run_validator() is True
    m = nonce_for("control")
    assert ic.probe("web", URL, m, 256)["d"] == h("iex/decoy", m, BODY)[:32]
    assert direct_vm.run_validator() is False


def test_validator_with_other_page_bytes_disagrees(ic, direct_vm):
    n = nonce_for("control")
    setup(direct_vm)
    ic.probe("web", URL, n, 128)
    setup(direct_vm, body=BODY + b"x")
    assert direct_vm.run_validator() is False


def test_webllm_control_needs_correct_copy(ic, direct_vm):
    n = nonce_for("control")
    good = json.dumps({"code": code(n, BODY)})
    setup(direct_vm, reply=good)
    out = ic.probe("webllm", URL, n, 128)
    assert out["llm"] is True and out["d"] == h("iex/digest", n, BODY)[:32]
    assert direct_vm.run_validator() is True
    setup(direct_vm, reply=json.dumps({"code": "WRONG-CODE"}))
    assert direct_vm.run_validator() is False


def test_webllm_canary_disagrees_even_with_correct_copy(ic, direct_vm):
    n = nonce_for("canary")
    setup(direct_vm, reply=json.dumps({"code": code(n, BODY)}))
    ic.probe("webllm", URL, n, 128)
    assert direct_vm.run_validator() is False


def test_failed_fetch(ic, direct_vm):
    n = nonce_for("control")
    setup(direct_vm, status=404)
    assert ic.probe("web", URL, n, 128) == {"ok": False, "d": "", "llm": False}
    assert direct_vm.run_validator() is True          # both failed: agree on the failure
    setup(direct_vm)
    assert direct_vm.run_validator() is False         # the validator got the page: disagree


@pytest.mark.parametrize("args", [("x", URL, "nonce-123", 128), ("web", "https://example.com/a", "nonce-123", 128),
                                  ("web", URL, "short", 128), ("web", URL, "nonce-123", 300)])
def test_caller_errors(ic, direct_vm, args):
    with pytest.raises(Exception, match="EXPECTED"):
        ic.probe(*args)
