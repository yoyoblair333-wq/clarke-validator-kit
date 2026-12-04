"""PQ co-signed verdict receipts: committee commitment, receipt body, bundle, offline check.

Everything here uses SHA-256 and LMS only. Nothing reads the chain and nothing uses
ECDSA, so a bundle can be checked with this file, lms.py and the published committee
root, years after the chain it came from.

Objects
  committee root   Merkle root over the co-signers' LMS public keys (domain-separated).
  receipt body     canonical JSON the contract builds when it records a verdict: chain id,
                   contract, verdict id, sequence number, sha256 of the verdict, previous
                   body hash (a hash chain), committee root and threshold.
  co-signature     {"index": i, "pub": LMS public key, "proof": Merkle path, "sig": LMS sig}
                   over MSG_PREFIX + body bytes.
  bundle           {"body": body, "verdict": verdict record, "cosigs": [...]}.
"""
from __future__ import annotations

import hashlib
import json

from . import lms

LEAF_TAG = b"GLQDV/v1/committee-leaf\x00"
NODE_TAG = b"GLQDV/v1/committee-node\x00"
MSG_PREFIX = b"GLQDV/v1/verdict-receipt\x00"
GENESIS = "00" * 32


def sha256(b: bytes) -> bytes:
    return hashlib.sha256(b).digest()


def canonical(obj) -> bytes:
    """The one serialisation used for hashing: sorted keys, no spaces, UTF-8."""
    return json.dumps(obj, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode()


# ---------------------------------------------------------------- committee commitment

def leaf_hash(pub: bytes) -> bytes:
    return sha256(LEAF_TAG + pub)


def _levels(pubs: list[bytes]) -> list[list[bytes]]:
    if not pubs:
        raise ValueError("empty committee")
    level = [leaf_hash(p) for p in pubs]
    out = [level]
    while len(level) > 1:
        if len(level) % 2:
            level = level + [level[-1]]          # duplicate the last node on odd levels
        level = [sha256(NODE_TAG + level[i] + level[i + 1]) for i in range(0, len(level), 2)]
        out.append(level)
    return out


def committee_root(pubs: list[bytes]) -> bytes:
    return _levels(pubs)[-1][0]


def merkle_proof(pubs: list[bytes], index: int) -> list[str]:
    proof = []
    for level in _levels(pubs)[:-1]:
        lv = level + [level[-1]] if len(level) % 2 else level
        proof.append(lv[index ^ 1].hex())
        index //= 2
    return proof


def merkle_check(root: bytes, pub: bytes, index: int, proof: list[str], size: int) -> bool:
    if not 0 <= index < size:
        return False
    depth = max((size - 1).bit_length(), 0)
    if len(proof) != depth:
        return False
    node = leaf_hash(pub)
    for sib_hex in proof:
        sib = bytes.fromhex(sib_hex)
        node = sha256(NODE_TAG + (sib + node if index & 1 else node + sib))
        index //= 2
    return node == root


# ---------------------------------------------------------------- receipts

def verdict_record(verdict_id: str, outcome: str, question: str, detail: str = "") -> dict:
    return {"id": verdict_id, "outcome": outcome, "question": question, "detail": detail}


def make_body(*, chain_id: int, contract: str, seq: int, verdict: dict, prev: str,
              root_hex: str, threshold: int, size: int, recorded_at: str) -> dict:
    return {
        "v": 1, "chain_id": chain_id, "contract": contract.lower(), "seq": seq,
        "verdict_id": verdict["id"], "verdict_sha256": sha256(canonical(verdict)).hex(),
        "prev": prev, "committee_root": root_hex, "threshold": threshold,
        "committee_size": size, "recorded_at": recorded_at,
    }


def body_hash(body: dict) -> str:
    return sha256(canonical(body)).hex()


def signed_message(body: dict) -> bytes:
    return MSG_PREFIX + canonical(body)


def cosign(key: lms.LmsPrivateKey, index: int, pubs: list[bytes], body: dict) -> dict:
    sig = key.sign(signed_message(body))
    return {"index": index, "pub": pubs[index].hex(), "proof": merkle_proof(pubs, index),
            "sig": sig.hex()}


def encode_cosigs(cosigs: list[dict]) -> str:
    """Compact hex encoding sent to the contract: per co-signature
    u16 index | u16 len(pub) | pub | u8 depth | depth*32 proof | u32 len(sig) | sig."""
    out = bytearray(len(cosigs).to_bytes(1, "big"))
    for c in cosigs:
        pub, sig = bytes.fromhex(c["pub"]), bytes.fromhex(c["sig"])
        out += c["index"].to_bytes(2, "big") + len(pub).to_bytes(2, "big") + pub
        out += len(c["proof"]).to_bytes(1, "big") + b"".join(bytes.fromhex(p) for p in c["proof"])
        out += len(sig).to_bytes(4, "big") + sig
    return out.hex()


def decode_cosigs(blob_hex: str) -> list[dict]:
    b = bytes.fromhex(blob_hex)
    n, off, out = b[0], 1, []
    for _ in range(n):
        idx = int.from_bytes(b[off:off + 2], "big"); off += 2
        pl = int.from_bytes(b[off:off + 2], "big"); off += 2
        pub = b[off:off + pl]; off += pl
        depth = b[off]; off += 1
        proof = [b[off + 32 * i: off + 32 * (i + 1)].hex() for i in range(depth)]; off += 32 * depth
        sl = int.from_bytes(b[off:off + 4], "big"); off += 4
        sig = b[off:off + sl]; off += sl
        out.append({"index": idx, "pub": pub.hex(), "proof": proof, "sig": sig.hex()})
    if off != len(b):
        raise ValueError("trailing bytes")
    return out


def check_bundle(bundle: dict, pinned_root_hex: str) -> dict:
    """Offline check of one bundle. Returns {"ok": bool, "reasons": [...], "valid_signers": [...],
    "leaf_use": [(pub_hex, q), ...]}. No network, no ECDSA."""
    reasons = []
    body, verdict, cosigs = bundle["body"], bundle["verdict"], bundle["cosigs"]
    if body.get("committee_root") != pinned_root_hex:
        reasons.append("committee root differs from the pinned root")
    if sha256(canonical(verdict)).hex() != body.get("verdict_sha256"):
        reasons.append("verdict does not match verdict_sha256")
    if verdict.get("id") != body.get("verdict_id"):
        reasons.append("verdict id mismatch")
    root = bytes.fromhex(pinned_root_hex)
    msg = signed_message(body)
    valid, seen, leaf_use = [], set(), []
    for c in cosigs:
        pub = bytes.fromhex(c["pub"])
        if c["index"] in seen:
            reasons.append(f"duplicate signer {c['index']}")
            continue
        if not merkle_check(root, pub, c["index"], c["proof"], body["committee_size"]):
            reasons.append(f"signer {c['index']}: key not in committee")
            continue
        sig = bytes.fromhex(c["sig"])
        if not lms.lms_verify(pub, msg, sig):
            reasons.append(f"signer {c['index']}: LMS signature invalid")
            continue
        seen.add(c["index"])
        valid.append(c["index"])
        leaf_use.append((c["pub"], lms.lms_sig_q(sig)))
    if len(valid) < body.get("threshold", 1 << 30):
        reasons.append(f"{len(valid)} valid co-signatures, threshold {body.get('threshold')}")
    return {"ok": not reasons, "reasons": reasons, "valid_signers": valid, "leaf_use": leaf_use}


def check_chain(bundles: list[dict], pinned_root_hex: str) -> dict:
    """Check a sequence of bundles from one contract: each bundle, the hash chain (seq and
    prev), and that no LMS leaf (pub, q) signed two different bodies (state reuse)."""
    results, problems = [], []
    by_seq = sorted(bundles, key=lambda b: b["body"]["seq"])
    leaf_bodies: dict[tuple[str, int], str] = {}
    prev = GENESIS
    for i, b in enumerate(by_seq):
        r = check_bundle(b, pinned_root_hex)
        bh = body_hash(b["body"])
        if b["body"]["seq"] != i:
            problems.append(f"seq gap at {i}")
        if b["body"]["prev"] != prev:
            problems.append(f"chain break at seq {b['body']['seq']}")
        prev = bh
        for lu in r["leaf_use"]:
            if lu in leaf_bodies and leaf_bodies[lu] != bh:
                problems.append(f"LMS leaf reused: q={lu[1]} signed two bodies")
            leaf_bodies[lu] = bh
        results.append({"seq": b["body"]["seq"], "verdict_id": b["body"]["verdict_id"], **r})
    return {"ok": not problems and all(r["ok"] for r in results), "problems": problems,
            "bundles": results, "head": prev}
