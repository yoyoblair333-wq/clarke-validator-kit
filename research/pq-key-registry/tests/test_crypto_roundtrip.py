"""Round trips, tamper detection and cross-implementation checks for every scheme the registry takes."""
import os

import pytest

import pqreg
from pqreg import keys, lms, secp
from pqreg.payload import PQREG_CTX

MASTER = b"\x11" * 32  # fixed TEST-ONLY master for reproducible offline tests (not a secret)


def flip(b: bytes, i: int) -> bytes:
    i %= len(b)
    return b[:i] + bytes([b[i] ^ 1]) + b[i + 1:]


@pytest.fixture(params=[("LMS-SHA256", (5, 3)), ("LMS-SHA256", (10, 7)), ("ML-DSA-44", None),
                        ("SLH-DSA-SHA2-128s", None)], ids=["lms-m32", "lms-m24", "mldsa44", "slh128s"])
def key(request, tmp_path):
    scheme, lt = request.param
    return keys.demo_pq_key(MASTER, "rt", scheme, lms_types=lt or (6, 3), state_dir=str(tmp_path))


def test_round_trip_and_tamper(key):
    msg = b"GLPQREG1 round trip"
    _, sig = key.sign(msg)
    assert pqreg.pq_verify(key.scheme, key.pk, msg, sig)
    # message, signature (several positions) and public key tampering all fail
    assert not pqreg.pq_verify(key.scheme, key.pk, msg + b"!", sig)
    for pos in (0, 9, len(sig) // 2, len(sig) - 1):
        assert not pqreg.pq_verify(key.scheme, key.pk, msg, flip(sig, pos)), pos
    assert not pqreg.pq_verify(key.scheme, flip(key.pk, len(key.pk) - 1), msg, sig)
    assert not pqreg.pq_verify(key.scheme, key.pk, msg, sig[:-1])
    assert not pqreg.pq_verify(key.scheme, key.pk, msg, sig + b"\x00")


def test_lms_cross_check_with_pyhsslms(tmp_path):
    pyhsslms = pytest.importorskip("pyhsslms")
    from pyhsslms.pyhsslms import LmsPrivateKey, LmsPublicKey
    k = keys.demo_pq_key(MASTER, "x", "LMS-SHA256", lms_types=(5, 3), state_dir=str(tmp_path))
    _, sig = k.sign(b"m1")
    assert LmsPublicKey.deserialize(k.pk).verify(b"m1", sig)
    other = LmsPrivateKey(lms_type=(5).to_bytes(4, "big"), lmots_type=(3).to_bytes(4, "big"))
    pk2 = other.publicKey().serialize()
    sig2 = other.sign(b"m2")
    assert lms.lms_verify(pk2, b"m2", sig2) and not lms.lms_verify(pk2, b"m3", sig2)
    assert pyhsslms is not None


def test_mldsa_cross_check_with_dilithium_py(tmp_path):
    from dilithium_py.ml_dsa import ML_DSA_44, ML_DSA_65
    for impl, name in ((ML_DSA_44, "ML-DSA-44"), (ML_DSA_65, "ML-DSA-65")):
        pk, sk = impl.keygen()
        sig = impl.sign(sk, b"hello", ctx=PQREG_CTX)
        assert pqreg.mldsa_verify(name, pk, b"hello", sig, PQREG_CTX)
        assert not pqreg.mldsa_verify(name, pk, b"hello", sig, b"other-ctx")
    k = keys.demo_pq_key(MASTER, "x", "ML-DSA-44", state_dir=str(tmp_path))
    _, sig = k.sign(b"z")
    assert ML_DSA_44.verify(k.pk, b"z", sig, ctx=PQREG_CTX)


def test_slh_cross_check_with_slhdsa_package(tmp_path):
    import slhdsa
    k = keys.demo_pq_key(MASTER, "x", "SLH-DSA-SHA2-128s", state_dir=str(tmp_path))
    _, sig = k.sign(b"z")
    assert slhdsa.PublicKey.from_digest(k.pk, slhdsa.sha2_128s).verify_pure(b"z", sig, ctx=PQREG_CTX)
    kp = slhdsa.KeyPair.gen(slhdsa.shake_128s)
    sig2 = kp.sign_pure(b"y", ctx=PQREG_CTX)
    assert pqreg.slh_verify("SLH-DSA-SHAKE-128s", kp.pub.digest(), b"y", sig2, PQREG_CTX)


def test_keccak_and_ecrecover_match_eth_keys():
    from eth_hash.auto import keccak
    from eth_keys import keys as ek
    for n in (0, 1, 135, 136, 137, 271, 272, 1000):
        d = os.urandom(n)
        assert secp.keccak256(d) == keccak(d)
    for _ in range(5):
        pk = ek.PrivateKey(os.urandom(32))
        digest = os.urandom(32)
        h = secp.eth_personal_digest(digest)
        sig = pk.sign_msg_hash(h).to_bytes()
        assert secp.ecrecover_address(h, sig) == pk.public_key.to_checksum_address().lower()
        assert secp.ecrecover_address(h, sig[:64] + bytes([sig[64] + 27])) == pk.public_key.to_checksum_address().lower()
        # high-s twin of a valid signature is refused (malleability)
        s = int.from_bytes(sig[32:64], "big")
        twin = sig[:32] + (secp.SECP_N - s).to_bytes(32, "big") + bytes([sig[64] ^ 1])
        with pytest.raises(ValueError):
            secp.ecrecover_address(h, twin)


def test_operator_sign_matches_ecrecover():
    from pqreg.bundle import operator_sign
    priv = keys.derive_secp(MASTER, "op")
    from eth_account import Account
    addr = Account.from_key(priv).address.lower()
    d = os.urandom(32)
    assert secp.ecrecover_address(secp.eth_personal_digest(d), operator_sign(priv, d)) == addr


def test_sizes_match_standards():
    assert pqreg.mldsa_sizes("ML-DSA-44") == (1312, 2420)
    assert pqreg.mldsa_sizes("ML-DSA-65") == (1952, 3309)
    assert pqreg.mldsa_sizes("ML-DSA-87") == (2592, 4627)
    assert pqreg.slh_sizes("SLH-DSA-SHA2-128s") == (32, 7856)
    assert pqreg.slh_sizes("SLH-DSA-SHA2-128f") == (32, 17088)
    assert lms.lms_pub_len(6) == 56 and lms.lms_sig_len(6, 3) == 2508
    assert lms.lms_pub_len(11) == 48 and lms.lms_sig_len(11, 7) == 1500
    assert lms.lmots_params(3)[2:] == (67, 4) and lms.lmots_params(5)[2:] == (200, 8)
