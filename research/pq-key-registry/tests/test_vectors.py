"""Official NIST ACVP test vectors (usnistgov/ACVP-Server, pinned commit) against pqreg's verifiers."""
import gzip
import json
import os

import pytest

import pqreg
from pqreg import lms

V = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "data", "vectors")


def load(name):
    with gzip.open(os.path.join(V, name + ".json.gz"), "rt") as f:
        return json.load(f)


def passed(t):
    return t["testPassed"] in (True, "True", "true")


def cases(name):
    d = load(name)
    return [(g, t) for g in d["testGroups"] for t in g["tests"]]


@pytest.mark.parametrize("name", ["LMS-sigVer-SP800-208", "LMS-sigVer-1.0"])
def test_lms_sigver(name):
    cs = cases(name)
    assert len(cs) == 8
    for g, t in cs:
        got = lms.lms_verify(bytes.fromhex(g["publicKey"]), bytes.fromhex(t["message"]), bytes.fromhex(t["signature"]))
        assert got == passed(t), (name, t["tcId"], t["reason"])


def test_lms_keygen():
    cs = cases("LMS-keyGen-1.0")
    assert len(cs) == 9
    by_name = {v: k for k, v in lms.LMS_NAMES.items()}
    by_ots = {v: k for k, v in lms.LMOTS_NAMES.items()}
    for g, t in cs:
        pk = lms.lms_keygen(by_name[g["lmsMode"]], by_ots[g["lmOtsMode"]], bytes.fromhex(t["i"]), bytes.fromhex(t["seed"]))
        assert pk.hex().upper() == t["publicKey"].upper(), t["tcId"]


def test_mldsa_sigver():
    cs = cases("ML-DSA-sigVer-FIPS204")
    assert len(cs) == 90
    for g, t in cs:
        pk, sig, msg = bytes.fromhex(t["pk"]), bytes.fromhex(t["signature"]), bytes.fromhex(t["message"])
        if g["signatureInterface"] == "external":
            got = pqreg.mldsa_verify(g["parameterSet"], pk, msg, sig, bytes.fromhex(t["context"]))
        else:
            got = pqreg.mldsa_verify_internal(g["parameterSet"], pk, msg, sig)
        assert got == passed(t), (g["parameterSet"], t["tcId"], t["reason"])


def test_slhdsa_sigver():
    cs = cases("SLH-DSA-sigVer-FIPS205")
    assert len(cs) == 84
    for g, t in cs:
        pk, sig, msg = bytes.fromhex(t["pk"]), bytes.fromhex(t["signature"]), bytes.fromhex(t["message"])
        if g["signatureInterface"] == "external":
            got = pqreg.slh_verify(g["parameterSet"], pk, msg, sig, bytes.fromhex(t["context"]))
        else:
            got = pqreg.slh_verify_internal(g["parameterSet"], pk, msg, sig)
        assert got == passed(t), (g["parameterSet"], t["tcId"], t["reason"])


def test_vector_counts_include_failures():
    """The sets are useful only if they contain negative cases; check both outcomes appear."""
    for name in ("LMS-sigVer-SP800-208", "ML-DSA-sigVer-FIPS204", "SLH-DSA-sigVer-FIPS205"):
        outcomes = {passed(t) for _, t in cases(name)}
        assert outcomes == {True, False}, name
