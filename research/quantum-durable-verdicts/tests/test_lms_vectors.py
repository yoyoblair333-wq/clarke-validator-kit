"""Published test vectors: RFC 8554 Appendix F and NIST ACVP LMS sample vectors."""
from conftest import contract_ns, load
from qdv import lms

ACVP = "data/vectors/acvp/"


def test_rfc8554_parameter_table():
    # RFC 8554 Table 1 (n=32): p and ls for W1, W2, W4, W8
    want = {1: (265, 7), 2: (133, 6), 3: (67, 4), 4: (34, 0)}
    for code, (p, ls) in want.items():
        assert (lms.OTS[code].p, lms.OTS[code].ls) == (p, ls)
    # SHA-256/192 (n=24), as computed by RFC 8554 Appendix B
    assert [(lms.OTS[c].p, lms.OTS[c].ls) for c in (5, 6, 7, 8)] == [(200, 8), (101, 6), (51, 4), (26, 0)]


def test_typecodes_match_iana():
    assert lms.LMS_BY_NAME["LMS_SHA256_M24_H10"].typecode == 0x0B
    assert lms.OTS_BY_NAME["LMOTS_SHA256_N24_W8"].typecode == 0x08
    assert lms.LMS_BY_NAME["LMS_SHAKE_M24_H25"].typecode == 0x18
    assert lms.OTS_BY_NAME["LMOTS_SHAKE_N24_W8"].typecode == 0x10


def test_rfc8554_appendix_f_hss():
    cases = load("data/vectors/rfc8554_appendix_f.json")["cases"]
    assert set(cases) == {"tc1", "tc2"}
    for c in cases.values():
        pk, m, s = (bytes.fromhex(c[k]) for k in ("public_key", "message", "signature"))
        assert lms.hss_verify(pk, m, s)
        assert not lms.hss_verify(pk, m + b".", s)
        bad = bytearray(s)
        bad[len(bad) // 2] ^= 1
        assert not lms.hss_verify(pk, m, bytes(bad))


def test_rfc8554_tc1_is_the_published_key():
    # first bytes of Test Case 1's HSS public key as printed in RFC 8554 Appendix F
    pk = load("data/vectors/rfc8554_appendix_f.json")["cases"]["tc1"]["public_key"]
    assert pk.startswith("000000020000000500000004" + "61a5d57d37f5e46bfb7520806b07a1b8")


def test_acvp_keygen():
    d = load(ACVP + "LMS-keyGen-1.0.internalProjection.json")
    n = 0
    for g in d["testGroups"]:
        lt, ot = lms.LMS_BY_NAME[g["lmsMode"]].typecode, lms.OTS_BY_NAME[g["lmOtsMode"]].typecode
        for t in g["tests"]:
            k = lms.LmsPrivateKey(lt, ot, bytes.fromhex(t["i"]), bytes.fromhex(t["seed"]))
            assert k.public_key().hex().upper() == t["publicKey"].upper()
            n += 1
    assert n == 9


def test_acvp_siggen_signatures_verify():
    d = load(ACVP + "LMS-sigGen-1.0.internalProjection.json")
    ns = contract_ns()
    n = 0
    for g in d["testGroups"]:
        pk = bytes.fromhex(g["publicKey"])
        for t in g["tests"]:
            m, s = bytes.fromhex(t["message"]), bytes.fromhex(t["signature"])
            assert lms.lms_verify(pk, m, s) and ns["pq_lms_verify"](pk, m, s)
            n += 1
    assert n == 20


def test_acvp_sigver_pass_and_fail_cases():
    d = load(ACVP + "LMS-sigVer-1.0.internalProjection.json")
    ns = contract_ns()
    reasons = set()
    for g in d["testGroups"]:
        pk = bytes.fromhex(g["publicKey"])
        for t in g["tests"]:
            m, s = bytes.fromhex(t["message"]), bytes.fromhex(t["signature"])
            assert lms.lms_verify(pk, m, s) is t["testPassed"]
            assert ns["pq_lms_verify"](pk, m, s) is t["testPassed"]
            reasons.add(t["reason"])
    assert reasons == {"no modification", "modify message", "modify signature", "modify signature header"}
