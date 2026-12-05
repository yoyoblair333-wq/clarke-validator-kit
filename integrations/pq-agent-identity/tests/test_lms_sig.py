"""LMS signature round trip and tamper detection through the SAME verifier text the contract runs."""
import pytest

from pqagent import keys as K
from pqagent.ns import core

C = core()


@pytest.fixture(scope="module")
def key():
    return K.lms_key(K.master(), "t-roundtrip")


def test_roundtrip(key):
    msg = b"GLPQAGT1 test message"
    q, sig = key.sign(msg)
    assert C.pa_pq_ok(C.PA_SCHEME_LMS, key.pk, msg, sig)
    assert C.pa_sig_index(sig) == q
    assert C.pa_pq_label(C.PA_SCHEME_LMS, key.pk) == "LMS_SHA256_M32_H10/LMOTS_SHA256_N32_W4"
    assert len(sig) == 2508 and len(key.pk) == 56


@pytest.mark.parametrize("where", ["msg", "sig_ots", "sig_path", "pk_root", "index"])
def test_tamper(key, where):
    msg = b"tamper me " + where.encode()
    q, sig = key.sign(msg)
    pk, m, s = bytearray(key.pk), bytearray(msg), bytearray(sig)
    if where == "msg":
        m[0] ^= 1
    elif where == "sig_ots":
        s[100] ^= 1
    elif where == "sig_path":
        s[-5] ^= 1
    elif where == "pk_root":
        pk[-1] ^= 1
    else:
        s[3] ^= 1
    assert not C.pa_pq_ok(C.PA_SCHEME_LMS, bytes(pk), bytes(m), bytes(s))


def test_other_key_rejected(key):
    other = K.lms_key(K.master(), "t-other")
    q, sig = other.sign(b"x")
    assert not C.pa_pq_ok(C.PA_SCHEME_LMS, key.pk, b"x", sig)


def test_garbage_and_unknown_scheme(key):
    assert not C.pa_pq_ok(C.PA_SCHEME_LMS, key.pk, b"x", b"")
    assert not C.pa_pq_ok(C.PA_SCHEME_LMS, key.pk, b"x", b"\x00" * 50)
    assert not C.pa_pq_ok(0x0201, key.pk, b"x", b"\x00" * 50)
    with pytest.raises(C.PaError):
        C.pa_pq_label(0x0201, key.pk)
    with pytest.raises(C.PaError):
        C.pa_pq_label(C.PA_SCHEME_LMS, b"\x00" * 10)


def test_classical_sig_roundtrip_and_binding():
    from pqagent import bundles as B
    m = K.master()
    priv = K.secp(m, "t-classical")
    addr = K.address(priv)
    ctx = {"chain_id": 61999, "registry": "0x" + "cc" * 20, "agent_registry": "eip155:31337:0x" + "11" * 20}
    p = B.payload(ctx, b"POL_", 1, addr, C.pa_policy_fields("00" * 32))
    sig = bytes.fromhex(B.ecdsa(priv, p))
    assert C.pa_classical_ok(p, sig, addr)
    for change in (dict(ctx, chain_id=1), dict(ctx, registry="0x" + "dd" * 20), dict(ctx, agent_registry="eip155:1:0x" + "11" * 20)):
        assert not C.pa_classical_ok(B.payload(change, b"POL_", 1, addr, C.pa_policy_fields("00" * 32)), sig, addr)
    assert not C.pa_classical_ok(B.payload(ctx, b"POL_", 2, addr, C.pa_policy_fields("00" * 32)), sig, addr)
