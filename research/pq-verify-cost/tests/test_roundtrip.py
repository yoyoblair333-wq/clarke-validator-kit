"""Round-trip (sign then verify) and tamper tests for every scheme, plus robustness: a verifier
must answer False, never raise, on malformed input."""
import base64
import hashlib
import json
import random
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import pqv  # noqa: E402
import pqv_sign  # noqa: E402

PAYLOADS = json.load(open(ROOT / "data" / "payloads.json"))["cases"]
D = base64.b64decode


def flips(buf, k, seed):
    rnd = random.Random(seed)
    for _ in range(k):
        b = bytearray(buf)
        i = rnd.randrange(len(b))
        b[i] ^= 1 << rnd.randrange(8)
        yield bytes(b)


class TestLamport:
    sk, pk = pqv_sign.lamport_keygen(b"test-seed")

    def test_roundtrip(self):
        for m in (b"", b"a", b"x" * 1000):
            assert pqv.lamport_verify(self.pk, m, pqv_sign.lamport_sign(self.sk, m))

    def test_tamper(self):
        s = pqv_sign.lamport_sign(self.sk, b"m")
        assert not pqv.lamport_verify(self.pk, b"n", s)
        for t in flips(s, 20, 1):
            assert not pqv.lamport_verify(self.pk, b"m", t)
        assert not pqv.lamport_verify(self.pk, b"m", s[:-1])

    def test_hash_calls(self):
        pqv.reset_counter()
        pqv.lamport_verify(self.pk, b"m", pqv_sign.lamport_sign(self.sk, b"m"))
        assert pqv.COUNTER[0] == 257          # 1 message digest + 256 preimage hashes


@pytest.mark.parametrize("oid", [0x01, 0x04, 0x07, 0x0D, 0x10, 0x13])
def test_wots_roundtrip_and_tamper(oid):
    p = pqv.XmssParams(oid)
    sks, seed = b"\x11" * p.n, b"\x22" * p.n
    pk = pqv_sign.wots_keygen(oid, sks, seed)
    s = pqv_sign.wots_sign(oid, sks, pk, b"msg")
    assert len(s) == p.len * p.n
    assert pqv.wots_verify(pk, b"msg", s)
    assert not pqv.wots_verify(pk, b"msh", s)
    for t in flips(s, 8, oid):
        assert not pqv.wots_verify(pk, b"msg", t)


@pytest.mark.parametrize("name", ["SLH-DSA-SHA2-128f", "SLH-DSA-SHAKE-128f"])
def test_slh_roundtrip_and_tamper(name):
    n = pqv.SlhParams(name).n
    sk, pk = pqv_sign.slh_keygen(name, b"\x01" * n, b"\x02" * n, b"\x03" * n)
    s = pqv_sign.slh_sign(name, sk, b"hello", b"ctx")
    assert pqv.slh_verify(name, pk, b"hello", s, b"ctx")
    assert not pqv.slh_verify(name, pk, b"hello", s, b"ctX")
    assert not pqv.slh_verify(name, pk, b"hellp", s, b"ctx")
    # one flip in each region: R, FORS, hypertree (first and last layer)
    p = pqv.SlhParams(name)
    fors_end = n + p.k * (1 + p.a) * n
    for i in (0, n + 5, fors_end - 1, fors_end + 3, len(s) - 1):
        t = bytearray(s)
        t[i] ^= 0x80
        assert not pqv.slh_verify(name, pk, b"hello", bytes(t), b"ctx"), i
    assert not pqv.slh_verify(name, pk, b"hello", s + b"\x00", b"ctx")


def test_slh_rejects_long_context():
    assert not pqv.slh_verify("SLH-DSA-SHA2-128f", b"\x00" * 32, b"m", b"\x00" * 17088, b"c" * 256)
    assert not pqv.mldsa_verify("ML-DSA-44", b"\x00" * 1312, b"m", b"\x00" * 2420, b"c" * 256)


class TestEcdsa:
    def test_roundtrip_many(self):
        for i in range(1, 30):
            priv = int.from_bytes(hashlib.sha256(bytes([i])).digest(), "big") % pqv._N
            h = hashlib.sha256(b"m" + bytes([i])).digest()
            s = pqv_sign.ecdsa_sign(priv, h)
            assert pqv.ecrecover(h, s) == pqv_sign.ecdsa_address(priv)
            assert pqv.ecdsa_verify_address(pqv_sign.ecdsa_address(priv), h, s)

    def test_known_ethereum_vector(self):
        # private key 1 -> the well-known address 0x7E5F4552091A69125d5DfCb7b8C2659029395Bdf
        assert pqv_sign.ecdsa_address(1).hex() == "7e5f4552091a69125d5dfcb7b8c2659029395bdf"

    def test_tamper(self):
        h = b"\x07" * 32
        s = pqv_sign.ecdsa_sign(5, h)
        a = pqv_sign.ecdsa_address(5)
        for t in flips(s[:64], 10, 3):
            assert not pqv.ecdsa_verify_address(a, h, t + s[64:])
        assert not pqv.ecdsa_verify_address(a, b"\x08" * 32, s)
        assert pqv.ecrecover(h, s[:64] + bytes([29])) is None
        assert pqv.ecrecover(h, bytes(64) + b"\x1b") is None


@pytest.mark.parametrize("p", PAYLOADS, ids=lambda p: p["id"])
def test_live_payloads(p):
    """Exactly what the live run sends: the valid copy verifies, the tampered copy does not."""
    a = [D(p[k]) for k in ("pk", "msg", "sig", "ctx")]
    pqv.reset_counter()
    assert pqv.verify(p["scheme"], p["param"], *a)
    assert pqv.COUNTER[0] == p["hash_calls"]
    assert not pqv.verify(p["scheme"], p["param"], a[0], a[1], D(p["sig_tampered"]), a[3])
    assert len(a[0]) == p["pk_bytes"] and len(a[2]) == p["sig_bytes"]


@pytest.mark.parametrize("p", PAYLOADS, ids=lambda p: p["id"])
def test_malformed_inputs_never_raise(p):
    rnd = random.Random(p["id"])
    pk, msg, sig, ctx = (D(p[k]) for k in ("pk", "msg", "sig", "ctx"))
    for _ in range(6):
        for args in ((pk, msg, bytes(rnd.randrange(256) for _ in range(len(sig))), ctx),
                     (bytes(rnd.randrange(256) for _ in range(len(pk))), msg, sig, ctx),
                     (pk[:rnd.randrange(len(pk) + 1)], msg, sig, ctx),
                     (pk, msg, sig[:rnd.randrange(len(sig) + 1)], ctx),
                     (b"", b"", b"", b"")):
            assert pqv.verify(p["scheme"], p["param"], *args) in (True, False)
    assert pqv.verify("nope", "", pk, msg, sig) is False
    assert pqv.verify(p["scheme"], "SLH-DSA-FOO-128s" if p["scheme"] == "slh" else "ML-DSA-1",
                      pk, msg, sig, ctx) is (p["scheme"] not in ("slh", "mldsa"))


def test_mldsa_bad_hints_rejected():
    """Malformed hint encodings (FIPS 204 HintBitUnpack returns ⊥) must fail, not crash."""
    p = next(x for x in PAYLOADS if x["id"] == "mldsa-44")
    pk, msg, sig, ctx = (D(p[k]) for k in ("pk", "msg", "sig", "ctx"))
    k, omega = 4, 80
    for mut in range(4):
        s = bytearray(sig)
        h0 = len(s) - (omega + k)
        if mut == 0:
            s[h0 + omega] = omega + 1          # count beyond omega
        elif mut == 1:
            s[h0 + omega + 1] = 0              # counts not monotone (if first poly had hints)
            s[h0 + omega] = max(s[h0 + omega], 1)
        elif mut == 2:
            s[h0 + omega - 1] = 7              # non-zero padding
            s[h0 + omega + k - 1] = min(s[h0 + omega + k - 1], omega - 2)
        else:
            s[h0], s[h0 + 1] = 9, 9            # indices not strictly increasing
        assert not pqv.mldsa_verify("ML-DSA-44", pk, msg, bytes(s), ctx)
