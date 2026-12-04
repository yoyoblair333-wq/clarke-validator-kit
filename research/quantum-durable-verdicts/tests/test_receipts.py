"""Committee commitment, receipt bundles, hash chain and the contract's attach() checks."""
import pytest

from conftest import contract_ns
from qdv import lms, receipt

NS = contract_ns()
LT = lms.LMS_BY_NAME["LMS_SHA256_M24_H5"].typecode
OT = lms.OTS_BY_NAME["LMOTS_SHA256_N24_W4"].typecode


def committee(n=3):
    ks = [lms.LmsPrivateKey.generate(LT, OT) for _ in range(n)]
    pubs = [k.public_key() for k in ks]
    return ks, pubs, receipt.committee_root(pubs).hex()


def body_for(root, seq=0, prev=receipt.GENESIS, vid="v", size=3, threshold=2):
    v = receipt.verdict_record(vid, "YES", "q?", "d")
    return v, receipt.make_body(chain_id=61999, contract="0xAbC", seq=seq, verdict=v, prev=prev,
                                root_hex=root, threshold=threshold, size=size, recorded_at="2026-12-04T00:00:00Z")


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


def test_bundle_ok_and_contract_agrees():
    ks, pubs, root = committee()
    v, body = body_for(root)
    cos = [receipt.cosign(ks[i], i, pubs, body) for i in (0, 2)]
    assert receipt.decode_cosigs(receipt.encode_cosigs(cos)) == cos
    r = receipt.check_bundle({"body": body, "verdict": v, "cosigs": cos}, root)
    assert r["ok"] and r["valid_signers"] == [0, 2]
    good = NS["pq_check_cosigs"](body, bytes.fromhex(receipt.encode_cosigs(cos)))
    assert [g[0] for g in good] == [0, 2]


def test_bundle_failures():
    ks, pubs, root = committee()
    v, body = body_for(root)
    cos = [receipt.cosign(ks[i], i, pubs, body) for i in (0, 1)]
    # verdict edited after signing
    v2 = dict(v, outcome="NO")
    assert not receipt.check_bundle({"body": body, "verdict": v2, "cosigs": cos}, root)["ok"]
    # wrong pinned root
    assert not receipt.check_bundle({"body": body, "verdict": v, "cosigs": cos}, "11" * 32)["ok"]
    # below threshold
    one = cos[:1]
    assert not receipt.check_bundle({"body": body, "verdict": v, "cosigs": one}, root)["ok"]
    with pytest.raises(ValueError, match="below threshold"):
        NS["pq_check_cosigs"](body, bytes.fromhex(receipt.encode_cosigs(one)))
    # duplicate signer
    dup = [cos[0], cos[0]]
    assert not receipt.check_bundle({"body": body, "verdict": v, "cosigs": dup}, root)["ok"]
    with pytest.raises(ValueError, match="duplicate"):
        NS["pq_check_cosigs"](body, bytes.fromhex(receipt.encode_cosigs(dup)))
    # outsider key claiming a committee slot
    out = lms.LmsPrivateKey.generate(LT, OT)
    fake = dict(cos[1], pub=out.public_key().hex(), sig=out.sign(receipt.signed_message(body)).hex())
    with pytest.raises(ValueError, match="not in committee"):
        NS["pq_check_cosigs"](body, bytes.fromhex(receipt.encode_cosigs([cos[0], fake])))
    # signature over a different body
    _, other = body_for(root, vid="w")
    wrong = [receipt.cosign(ks[i], i, pubs, other) for i in (0, 1)]
    assert not receipt.check_bundle({"body": body, "verdict": v, "cosigs": wrong}, root)["ok"]
    with pytest.raises(ValueError, match="invalid LMS"):
        NS["pq_check_cosigs"](body, bytes.fromhex(receipt.encode_cosigs(wrong)))
    # malformed blobs
    blob = bytes.fromhex(receipt.encode_cosigs(cos))
    for bad in (blob[:-1], blob + b"\x00", b""):
        with pytest.raises((ValueError, IndexError)):
            NS["pq_check_cosigs"](body, bad)


def test_chain_and_leaf_reuse():
    ks, pubs, root = committee()
    bundles, prev = [], receipt.GENESIS
    for seq in range(4):
        v, body = body_for(root, seq=seq, prev=prev, vid=f"v{seq}")
        cos = [receipt.cosign(ks[i], i, pubs, body) for i in (0, 1)]
        bundles.append({"body": body, "verdict": v, "cosigs": cos})
        prev = receipt.body_hash(body)
    r = receipt.check_chain(bundles, root)
    assert r["ok"] and r["head"] == prev
    # removing a middle receipt breaks the chain
    assert not receipt.check_chain(bundles[:1] + bundles[2:], root)["ok"]
    # a second, valid signature from a reused leaf is detected
    v, body = body_for(root, seq=4, prev=prev, vid="v4")
    clone = lms.LmsPrivateKey(LT, OT, ks[0].I, ks[0].seed, q=0)        # state rolled back
    reuse = {"index": 0, "pub": pubs[0].hex(), "proof": receipt.merkle_proof(pubs, 0),
             "sig": clone.sign(receipt.signed_message(body)).hex()}
    b5 = {"body": body, "verdict": v, "cosigs": [reuse, receipt.cosign(ks[1], 1, pubs, body)]}
    assert receipt.check_bundle(b5, root)["ok"]           # each signature is valid on its own
    r = receipt.check_chain(bundles + [b5], root)
    assert not r["ok"] and any("reused" in p for p in r["problems"])
