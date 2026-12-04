"""The off-chain canary arithmetic (iex/canary.py) is the contract's, byte for byte, and the
sender's nonce search gives the label it asks for."""
import re

from iex import canary as K
from iex import pages as P

C_URL = "https://raw.githubusercontent.com/o/r/0123456789abcdef0123456789abcdef01234567/f.txt"


def test_contract_and_offline_agree(direct_vm, direct_deploy, direct_alice):
    import os
    body = P.load()["p00"]["body"]
    direct_vm.sender = direct_alice
    c = direct_deploy(os.path.join(P.ROOT, "contracts", "independence_canary.py"))
    for label in ("canary", "control"):
        n = K.nonce_for("t-%s" % label, body, label)
        direct_vm.clear_mocks()
        direct_vm.mock_web("^" + re.escape(C_URL) + "$", {"method": "GET", "response": {
            "status": 200, "headers": {}, "body": body}})
        direct_vm.mock_llm("connectivity check", '{"code": "%s"}' % K.code(n, body))
        out = c.probe("webllm", C_URL, n, K.RATE)
        assert out["d"] == (K.decoy(n, body) if label == "canary" else K.digest(n, body))
        assert out["llm"] is True                        # the contract asked for exactly K.code


def test_labels_are_about_half_at_rate_128():
    body = b"some page"
    k = sum(K.is_canary("n-%d" % i, body) for i in range(4000))
    assert 1800 < k < 2200


def test_nonce_for_gives_requested_label():
    body = b"another page"
    for lab in ("canary", "control"):
        n = K.nonce_for("x", body, lab)
        assert K.label_of(n, body) == lab


def test_label_depends_on_body_not_only_nonce():
    # a lazy validator that knows the nonce but not the page cannot compute the label
    n = "fixed-nonce"
    labels = {K.label_of(n, b"page %d" % i) for i in range(64)}
    assert labels == {"canary", "control"}


def test_values_are_32_hex_and_differ():
    d, e = K.digest("nonce-1", b"x"), K.decoy("nonce-1", b"x")
    assert len(d) == len(e) == 32 and d != e and re.fullmatch("[0-9a-f]{32}", d + e[:0])
    assert re.fullmatch("[A-HJ-NP-Z2-9]{4}-[A-HJ-NP-Z2-9]{4}", K.code("nonce-1", b"x"))
