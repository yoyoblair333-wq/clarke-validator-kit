"""The verifiers against official test vectors shipped in data/vectors (a subset of the upstream
files; scripts/vectors.py full runs every upstream case and writes data/vector_results_full.json).

    ML-DSA   NIST ACVP-Server ML-DSA-sigVer-FIPS204 (pure external, internal, external-mu)
    SLH-DSA  NIST ACVP-Server SLH-DSA-sigVer-FIPS205 (pure external + internal) and, for the
             signer used to build live payloads, SLH-DSA-sigGen-FIPS205 (128f, byte-exact)
    XMSS     Botan xmss_verify.vec (63 valid, 21 parameter sets) + xmss_invalid.vec subset
"""
import base64
import gzip
import hashlib
import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import pqv  # noqa: E402
import pqv_sign  # noqa: E402

V = ROOT / "data" / "vectors"


def load(name):
    with gzip.open(V / name, "rt") as f:
        return json.load(f)["cases"]


def b(c, k):
    return base64.b64decode(c[k]) if k in c else b""


XMSS = load("xmss_botan.json.gz")
MLDSA = load("mldsa_acvp_sigver.json.gz")
SLH = load("slh_acvp_sigver.json.gz")
SIGGEN = load("slh_acvp_siggen_128f.json.gz")


def test_subset_sizes():
    assert len(XMSS) == 103 and sum(c["valid"] for c in XMSS) == 63
    assert len({c["params"] for c in XMSS if c["valid"]}) == 21
    assert len(MLDSA) == 45 and {c["params"] for c in MLDSA} == {"ML-DSA-44", "ML-DSA-65", "ML-DSA-87"}
    assert len({c["params"] for c in SLH}) == 12
    assert len(SIGGEN) == 8


@pytest.mark.parametrize("c", XMSS, ids=lambda c: f"{c['params']}-{'ok' if c['valid'] else 'bad'}")
def test_xmss_botan(c):
    assert pqv.xmss_verify(b(c, "pk"), b(c, "msg"), b(c, "sig")) is c["valid"]


@pytest.mark.parametrize("c", MLDSA, ids=lambda c: f"{c['params']}-tg{c['tg']}-tc{c['tc']}")
def test_mldsa_acvp(c):
    pk, sig = b(c, "pk"), b(c, "sig")
    if c["interface"] == "internal":
        got = pqv.mldsa_verify_internal(c["params"], pk, b(c, "message"), sig,
                                        mu=b(c, "mu") if c["external_mu"] else None)
    else:
        got = pqv.mldsa_verify(c["params"], pk, b(c, "message"), sig, b(c, "context"))
    assert got is c["valid"], c["note"]


@pytest.mark.parametrize("c", SLH, ids=lambda c: f"{c['params']}-tg{c['tg']}-tc{c['tc']}")
def test_slh_acvp(c):
    pk, sig = b(c, "pk"), b(c, "sig")
    if c["interface"] == "internal":
        got = pqv.slh_verify_internal(c["params"], pk, b(c, "message"), sig)
    else:
        got = pqv.slh_verify(c["params"], pk, b(c, "message"), sig, b(c, "context"))
    assert got is c["valid"], c["note"]


@pytest.mark.parametrize("c", SIGGEN, ids=lambda c: f"{c['params']}-tg{c['tg']}")
def test_slh_signer_reproduces_acvp(c):
    sk, m = b(c, "sk"), b(c, "message")
    ar = b(c, "addrnd") if not c["deterministic"] else None
    if c["interface"] == "internal":
        s = pqv_sign.slh_sign_internal(c["params"], sk, m, ar)
    else:
        s = pqv_sign.slh_sign(c["params"], sk, m, b(c, "context"), ar)
    assert hashlib.sha256(s).hexdigest() == c["sig_sha256"]
    pk = sk[len(sk) // 2:]
    if c["interface"] == "internal":
        assert pqv.slh_verify_internal(c["params"], pk, m, s)
    else:
        assert pqv.slh_verify(c["params"], pk, m, s, b(c, "context"))


def test_full_upstream_run_recorded():
    """data/vector_results_full.json: every upstream case (preHash groups excluded) agreed."""
    r = json.load(open(ROOT / "data" / "vector_results_full.json"))
    assert r["total"]["verify_cases"] == r["total"]["agree"] == 870
    assert r["total"]["siggen_cases"] == r["total"]["siggen_match"] == 24
    assert set(r["xmss"]) == {c["params"] for c in XMSS}


def test_keccak_known_answers():
    assert pqv.keccak256(b"").hex() == "c5d2460186f7233c927e7db2dcc703c0e500b653ca82273b7bfad8045d85a470"
    assert pqv.keccak256(b"abc").hex() == "4e03657aea45a94fc7d47ba826c8d667c0d1e6e33a64a036ec44f58fa12d6c45"
    for n in (0, 1, 135, 136, 137, 500):
        d = bytes(range(256)) * 2
        d = d[:n]
        assert pqv.keccak_sponge(d, 136, 0x06, 32) == hashlib.sha3_256(d).digest()
        assert pqv.keccak_sponge(d, 136, 0x1F, 300) == hashlib.shake_256(d).digest(300)
        assert pqv.keccak_sponge(d, 168, 0x1F, 300) == hashlib.shake_128(d).digest(300)


def test_pure_keccak_fallback_gives_same_verdicts(monkeypatch):
    """If GenVM's hashlib lacked SHAKE, the pure-Python path must give identical results."""
    monkeypatch.setattr(pqv, "_HAS_SHAKE", False)
    assert pqv.shake_backend() == "pure-python-keccak"
    c = next(c for c in MLDSA if c["params"] == "ML-DSA-44" and c["interface"] == "external" and c["valid"])
    pqv.reset_counter()
    assert pqv.mldsa_verify(c["params"], b(c, "pk"), b(c, "message"), b(c, "sig"), b(c, "context"))
    assert pqv.COUNTER[1] > 0
    x = next(c for c in XMSS if c["params"] == "SHAKE256_10_256" and c["valid"])
    assert pqv.xmss_verify(b(x, "pk"), b(x, "msg"), b(x, "sig"))
