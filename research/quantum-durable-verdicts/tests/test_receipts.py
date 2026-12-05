"""Committee commitment, receipt bundles, hash chain and the contract's attach() checks."""
import pytest

from conftest import contract_ns
from qdv import lms, receipt

NS = contract_ns()
LT = lms.LMS_BY_NAME["LMS_SHA256_M24_H5"].typecode
OT = lms.OTS_BY_NAME["LMOTS_SHA256_N24_W4"].typecode


def committee(n=3, threshold=2):
    ks = [lms.LmsPrivateKey.generate(LT, OT) for _ in range(n)]
    pubs = [k.public_key() for k in ks]
    return ks, pubs, receipt.pinned_params(receipt.committee_root(pubs).hex(), threshold, n)


def body_for(pin, seq=0, prev=receipt.GENESIS, vid="v", size=None, threshold=None):
    v = receipt.verdict_record(vid, "YES", "q?", "d")
    return v, receipt.make_body(chain_id=61999, contract="0xAbC", seq=seq, verdict=v, prev=prev,
                                root_hex=pin["root"], threshold=threshold or pin["threshold"],
                                size=size or pin["size"], recorded_at="2026-12-04T00:00:00Z")


def contract_check(body, cos, pin):
    return NS["pq_check_cosigs"](body, bytes.fromhex(receipt.encode_cosigs(cos)), pin["root"], pin["threshold"],
                                 pin["size"])


@pytest.mark.parametrize("n", [1, 2, 3, 4, 5, 7, 8, 9])
def test_merkle_proofs_all_sizes(n):
    pubs = [bytes([i]) * 48 for i in range(n)]
    root = receipt.committee_root(pubs)
    for i in range(n):
        pr = receipt.merkle_proof(pubs, i)
        assert receipt.merkle_check(root, pubs[i], i, pr, n)
        assert NS["pq_merkle_check"](root, pubs[i], i, [bytes.fromhex(x) for x in pr], n)
        assert not receipt.merkle_check(root, b"\xff" * 48, i, pr, n)
    assert not receipt.merkle_check(root, pubs[0], n, receipt.merkle_proof(pubs, 0), n)
    with pytest.raises(ValueError):
        receipt.merkle_proof(pubs, n)                       # no proof exists for a padded slot
    # the padding is a distinct EMPTY leaf, never a copy of the last key
    if n & (n - 1):
        lv0 = receipt._levels(pubs)[0]
        assert lv0[n:] == [receipt.EMPTY_LEAF] * (len(lv0) - n) and receipt.leaf_hash(pubs[-1]) not in lv0[n:]


def test_committee_rejects_duplicate_keys_and_bad_params():
    with pytest.raises(ValueError):
        receipt.committee_root([b"a" * 48, b"b" * 48, b"a" * 48])
    for th, sz in ((0, 3), (4, 3), (1, 257)):
        with pytest.raises(ValueError):
            receipt.committee_pin(b"\0" * 32, th, sz)


def test_pin_binds_threshold_and_size_and_contract_agrees():
    _, pubs, pin = committee()
    root = bytes.fromhex(pin["root"])
    assert NS["pq_committee_pin"](root, 2, 3).hex() == pin["pin"]
    assert len({receipt.committee_pin(root, t, s) for t, s in ((2, 3), (1, 3), (2, 4), (3, 3))}) == 4
    with pytest.raises(ValueError, match="do not hash"):
        receipt.check_bundle({"body": {}, "verdict": {}, "cosigs": []}, dict(pin, threshold=1))
    with pytest.raises(TypeError):
        receipt.check_bundle({"body": {}, "verdict": {}, "cosigs": []}, pin["root"])   # bare root: refused


def test_bundle_ok_and_contract_agrees():
    ks, pubs, pin = committee()
    v, body = body_for(pin)
    cos = [receipt.cosign(ks[i], i, pubs, body) for i in (0, 2)]
    assert receipt.decode_cosigs(receipt.encode_cosigs(cos)) == cos
    r = receipt.check_bundle({"body": body, "verdict": v, "cosigs": cos}, pin)
    assert r["ok"] and r["valid_signers"] == [0, 2]
    good = contract_check(body, cos, pin)
    assert [g[0] for g in good] == [0, 2]


def test_bundle_failures():
    ks, pubs, pin = committee()
    v, body = body_for(pin)
    cos = [receipt.cosign(ks[i], i, pubs, body) for i in (0, 1)]
    # verdict edited after signing
    v2 = dict(v, outcome="NO")
    assert not receipt.check_bundle({"body": body, "verdict": v2, "cosigs": cos}, pin)["ok"]
    # wrong pinned committee
    _, _, other_pin = committee()
    assert not receipt.check_bundle({"body": body, "verdict": v, "cosigs": cos}, other_pin)["ok"]
    # below threshold
    one = cos[:1]
    assert not receipt.check_bundle({"body": body, "verdict": v, "cosigs": one}, pin)["ok"]
    with pytest.raises(ValueError, match="below threshold"):
        contract_check(body, one, pin)
    # duplicate signer
    dup = [cos[0], cos[0]]
    assert not receipt.check_bundle({"body": body, "verdict": v, "cosigs": dup}, pin)["ok"]
    with pytest.raises(ValueError, match="duplicate"):
        contract_check(body, dup, pin)
    # outsider key claiming a committee slot
    out = lms.LmsPrivateKey.generate(LT, OT)
    fake = dict(cos[1], pub=out.public_key().hex(), sig=out.sign(receipt.signed_message(body)).hex())
    with pytest.raises(ValueError, match="not in committee"):
        contract_check(body, [cos[0], fake], pin)
    # signature over a different body
    _, other = body_for(pin, vid="w")
    wrong = [receipt.cosign(ks[i], i, pubs, other) for i in (0, 1)]
    assert not receipt.check_bundle({"body": body, "verdict": v, "cosigs": wrong}, pin)["ok"]
    with pytest.raises(ValueError, match="invalid LMS"):
        contract_check(body, wrong, pin)
    # malformed blobs
    blob = bytes.fromhex(receipt.encode_cosigs(cos))
    for bad in (blob[:-1], blob + b"\x00", b""):
        with pytest.raises((ValueError, IndexError)):
            NS["pq_check_cosigs"](body, bad, pin["root"], 2, 3)


# ------------------------------------------------------------ the two red-team forgeries
# Both come from an independent red-team review of receipt format v1: the v1 checker read
# threshold and committee_size from the signed body and duplicated the last Merkle node on
# odd levels. They are rebuilt here against format v2 and must fail.

def test_forgery_a_one_signer_declares_threshold_one():
    ks, pubs, pin = committee()
    verdict = receipt.verdict_record("v-forged", "OVERTURNED", "forged ruling")
    body = receipt.make_body(chain_id=61999, contract="0x" + "00" * 20, seq=0, verdict=verdict, prev="00" * 32,
                             root_hex=pin["root"], threshold=1, size=3, recorded_at="2026-12-04T00:00:00Z")
    cos = [receipt.cosign(ks[2], 2, pubs, body)]                       # one (dishonest) signer
    r = receipt.check_bundle({"body": body, "verdict": verdict, "cosigs": cos}, pin)
    assert not r["ok"]
    assert any("pin differs" in x for x in r["reasons"]) and any("threshold" in x for x in r["reasons"])
    assert any("pinned threshold 2" in x for x in r["reasons"])          # counted against the pin, not the body
    # even a body that copies the honest pin but states threshold 1 is refused
    body2 = dict(body, committee_pin=pin["pin"])
    cos2 = [receipt.cosign(ks[2], 2, pubs, body2)]
    r2 = receipt.check_bundle({"body": body2, "verdict": verdict, "cosigs": cos2}, pin)
    assert not r2["ok"] and any("body threshold differs" in x for x in r2["reasons"])
    with pytest.raises(ValueError, match="differ from the deployment"):
        contract_check(body2, cos2, pin)


def test_forgery_b_one_key_counted_twice_via_padded_slot():
    ks, pubs, pin = committee()
    verdict = receipt.verdict_record("v-forged", "OVERTURNED", "forged ruling")
    # B1: as in v1, declare committee_size 4 so that slot 3 exists, and reuse key 2 there
    body = receipt.make_body(chain_id=61999, contract="0x" + "00" * 20, seq=0, verdict=verdict, prev="00" * 32,
                             root_hex=pin["root"], threshold=2, size=4, recorded_at="2026-12-04T00:00:00Z")
    s1 = receipt.cosign(ks[2], 2, pubs, body)
    v1_style_proof = [receipt.leaf_hash(pubs[2]).hex(),
                      receipt.sha256(receipt.NODE_TAG + receipt.leaf_hash(pubs[0]) + receipt.leaf_hash(pubs[1])).hex()]
    s2 = dict(s1, index=3, proof=v1_style_proof)
    r = receipt.check_bundle({"body": body, "verdict": verdict, "cosigs": [s1, s2]}, pin)
    assert not r["ok"] and r["valid_signers"] == [2]
    # B2: keep the honest size 3 and try slot 3 anyway, with a distinct signature from the same key
    b3 = receipt.make_body(chain_id=61999, contract="0x" + "00" * 20, seq=0, verdict=verdict, prev="00" * 32,
                           root_hex=pin["root"], threshold=2, size=3, recorded_at="2026-12-04T00:00:00Z")
    t1 = receipt.cosign(ks[2], 2, pubs, b3)
    t2 = dict(receipt.cosign(ks[2], 2, pubs, b3), index=3, proof=v1_style_proof)
    r = receipt.check_bundle({"body": b3, "verdict": verdict, "cosigs": [t1, t2]}, pin)
    assert not r["ok"] and r["valid_signers"] == [2]
    with pytest.raises(ValueError, match="duplicate signer"):
        contract_check(b3, [t1, t2], pin)
    # without the duplicate-key rule, slot 3 still fails membership: the padded leaf is EMPTY
    assert not receipt.merkle_check(bytes.fromhex(pin["root"]), pubs[2], 3, v1_style_proof, 4)
    assert not NS["pq_merkle_check"](bytes.fromhex(pin["root"]), pubs[2], 3,
                                     [bytes.fromhex(x) for x in v1_style_proof], 3)


def test_v1_bundle_is_refused():
    ks, pubs, pin = committee()
    v, body = body_for(pin)
    old = dict(body, v=1)
    old.pop("committee_pin")
    cos = [receipt.cosign(ks[i], i, pubs, old) for i in (0, 1)]
    assert not receipt.check_bundle({"body": old, "verdict": v, "cosigs": cos}, pin)["ok"]


def test_chain_and_leaf_reuse():
    ks, pubs, pin = committee()
    bundles, prev = [], receipt.GENESIS
    for seq in range(4):
        v, body = body_for(pin, seq=seq, prev=prev, vid=f"v{seq}")
        cos = [receipt.cosign(ks[i], i, pubs, body) for i in (0, 1)]
        bundles.append({"body": body, "verdict": v, "cosigs": cos})
        prev = receipt.body_hash(body)
    r = receipt.check_chain(bundles, pin)
    assert r["ok"] and r["head"] == prev
    # removing a middle receipt breaks the chain
    assert not receipt.check_chain(bundles[:1] + bundles[2:], pin)["ok"]
    # a second, valid signature from a reused leaf is detected
    v, body = body_for(pin, seq=4, prev=prev, vid="v4")
    clone = lms.LmsPrivateKey(LT, OT, ks[0].I, ks[0].seed, q=0)        # state rolled back
    reuse = {"index": 0, "pub": pubs[0].hex(), "proof": receipt.merkle_proof(pubs, 0),
             "sig": clone.sign(receipt.signed_message(body)).hex()}
    b5 = {"body": body, "verdict": v, "cosigs": [reuse, receipt.cosign(ks[1], 1, pubs, body)]}
    assert receipt.check_bundle(b5, pin)["ok"]           # each signature is valid on its own
    r = receipt.check_chain(bundles + [b5], pin)
    assert not r["ok"] and any("reused" in p for p in r["problems"])
    # (pub, q) published elsewhere (another contract, a rejected transaction) is also flagged
    r = receipt.check_chain(bundles, pin, seen_leaves={(pubs[1].hex(), 2)})
    assert not r["ok"] and any("elsewhere" in p for p in r["problems"])
