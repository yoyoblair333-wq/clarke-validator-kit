"""Round trip, tamper and state tests for qdv/lms.py and the contract's verifier."""
import json, os

import pytest

from conftest import contract_ns
from qdv import lms

NS = contract_ns()
SETS = [("LMS_SHA256_M24_H5", "LMOTS_SHA256_N24_W8"), ("LMS_SHA256_M24_H5", "LMOTS_SHA256_N24_W2"),
        ("LMS_SHA256_M32_H5", "LMOTS_SHA256_N32_W4"), ("LMS_SHAKE_M24_H5", "LMOTS_SHAKE_N24_W4"),
        ("LMS_SHAKE_M32_H5", "LMOTS_SHAKE_N32_W1")]


def key(ln, on, **kw):
    return lms.LmsPrivateKey.generate(lms.LMS_BY_NAME[ln].typecode, lms.OTS_BY_NAME[on].typecode, **kw)


@pytest.mark.parametrize("ln,on", SETS)
def test_round_trip_and_sizes(ln, on):
    k = key(ln, on)
    pk = k.public_key()
    lp, op = lms.LMS_BY_NAME[ln], lms.OTS_BY_NAME[on]
    for i in range(3):
        m = b"verdict %d" % i
        s = k.sign(m)
        assert len(s) == lms.lms_sig_len(lp, op) and len(pk) == lms.lms_pub_len(lp)
        assert lms.lms_sig_q(s) == i
        assert lms.lms_verify(pk, m, s) and NS["pq_lms_verify"](pk, m, s)
        assert not lms.lms_verify(pk, m + b"!", s) and not NS["pq_lms_verify"](pk, m + b"!", s)


def test_every_byte_region_is_bound():
    k = key("LMS_SHA256_M24_H5", "LMOTS_SHA256_N24_W4")
    pk, m = k.public_key(), b"receipt"
    s = k.sign(m)
    op = lms.OTS_BY_NAME["LMOTS_SHA256_N24_W4"]
    regions = {"q": 3, "ots type": 7, "C": 10, "y first": 4 + 4 + 24 + 1, "y last": 4 + op.sig_len - 1,
               "lms type": 4 + op.sig_len + 3, "path first": 8 + op.sig_len, "path last": len(s) - 1}
    for name, pos in regions.items():
        bad = bytearray(s)
        bad[pos] ^= 0x01
        assert not lms.lms_verify(pk, m, bytes(bad)), name
        assert not NS["pq_lms_verify"](pk, m, bytes(bad)), name
    for bad_pk_pos in (3, 7, 8, 30, len(pk) - 1):
        bp = bytearray(pk)
        bp[bad_pk_pos] ^= 0x01
        assert not lms.lms_verify(bytes(bp), m, s)
        assert not NS["pq_lms_verify"](bytes(bp), m, s)
    assert not lms.lms_verify(pk, m, s[:-1]) and not NS["pq_lms_verify"](pk, m, s[:-1])
    assert not lms.lms_verify(pk, m, s + b"\x00") and not NS["pq_lms_verify"](pk, m, s + b"\x00")
    assert not lms.lms_verify(pk, m, b"") and not NS["pq_lms_verify"](pk, m, b"")


def test_signature_from_other_key_fails():
    a, b = key("LMS_SHA256_M24_H5", "LMOTS_SHA256_N24_W8"), key("LMS_SHA256_M24_H5", "LMOTS_SHA256_N24_W8")
    s = a.sign(b"x")
    assert not lms.lms_verify(b.public_key(), b"x", s)


def test_exhaustion_and_state_file(tmp_path):
    st = str(tmp_path / "state.json")
    k = key("LMS_SHA256_M24_H5", "LMOTS_SHA256_N24_W1", state_path=st)
    pk = k.public_key()
    for i in range(32):
        k.sign(b"%d" % i)
        assert json.load(open(st))["next_q"] == i + 1      # state written before the signature returns
    with pytest.raises(RuntimeError):
        k.sign(b"one too many")
    k2 = lms.LmsPrivateKey(k.lp.typecode, k.op.typecode, k.I, k.seed, state_path=st)
    assert k2.q == 32 and k2.remaining == 0 and k2.public_key() == pk


def test_state_survives_restart(tmp_path):
    st = str(tmp_path / "s.json")
    k = key("LMS_SHA256_M24_H5", "LMOTS_SHA256_N24_W2", state_path=st)
    k.sign(b"a")
    k.sign(b"b")
    again = lms.LmsPrivateKey(k.lp.typecode, k.op.typecode, k.I, k.seed, state_path=st)
    assert lms.lms_sig_q(again.sign(b"c")) == 2


def test_mismatched_parameter_families_rejected():
    with pytest.raises(ValueError):
        lms.LmsPrivateKey(lms.LMS_BY_NAME["LMS_SHA256_M24_H5"].typecode,
                          lms.OTS_BY_NAME["LMOTS_SHA256_N32_W4"].typecode, os.urandom(16), os.urandom(24))
