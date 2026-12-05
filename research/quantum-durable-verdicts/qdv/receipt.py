"""PQ co-signed verdict receipts: committee commitment, receipt body, bundle, offline check.

Everything here uses SHA-256 and LMS only. Nothing reads the chain and nothing uses
ECDSA, so a bundle can be checked with this file, lms.py and the published committee
root, years after the chain it came from.

Objects (format v2; v1 is superseded, see data/superseded-v1/SUPERSEDED.json)
  committee root   Merkle root over the co-signers' LMS public keys (domain-separated).
                   The leaf level is padded to a power of two with a distinct EMPTY leaf;
                   no node is ever duplicated, so each index < size names exactly one key.
  committee pin    H(PIN_TAG || root || u16 threshold || u16 size). The pin, not the bare
                   root, is what a verifier obtains out of band: threshold and committee
                   size are taken from the pinned parameters, never from a signed body.
  receipt body     canonical JSON the contract builds when it records a verdict: chain id,
                   contract, verdict id, sequence number, sha256 of the verdict, previous
                   body hash (a hash chain), committee root, pin, threshold and size.
  co-signature     {"index": i, "pub": LMS public key, "proof": Merkle path, "sig": LMS sig}
                   over MSG_PREFIX + body bytes.
  bundle           {"body": body, "verdict": verdict record, "cosigs": [...]}.
"""
from __future__ import annotations

import hashlib
import json

from . import lms

FORMAT = 2
LEAF_TAG = b"GLQDV/v2/committee-leaf\x00"
NODE_TAG = b"GLQDV/v2/committee-node\x00"
EMPTY_LEAF = hashlib.sha256(b"GLQDV/v2/committee-empty\x00").digest()
PIN_TAG = b"GLQDV/v2/committee-pin\x00"
MSG_PREFIX = b"GLQDV/v2/verdict-receipt\x00"
GENESIS = "00" * 32
MAX_COMMITTEE = 256


def sha256(b: bytes) -> bytes:
    return hashlib.sha256(b).digest()


def canonical(obj) -> bytes:
    """The one serialisation used for hashing: sorted keys, no spaces, UTF-8."""
    return json.dumps(obj, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode()


# ---------------------------------------------------------------- committee commitment

def leaf_hash(pub: bytes) -> bytes:
    return sha256(LEAF_TAG + pub)


def tree_depth(size: int) -> int:
    return max((size - 1).bit_length(), 0)


def _levels(pubs: list[bytes]) -> list[list[bytes]]:
    if not pubs:
        raise ValueError("empty committee")
    if len(pubs) > MAX_COMMITTEE:
        raise ValueError("committee too large")
    if len(set(pubs)) != len(pubs):
        raise ValueError("duplicate public key in committee")
    width = 1 << tree_depth(len(pubs))
    level = [leaf_hash(p) for p in pubs] + [EMPTY_LEAF] * (width - len(pubs))   # pad, never duplicate
    out = [level]
    while len(level) > 1:
        level = [sha256(NODE_TAG + level[i] + level[i + 1]) for i in range(0, len(level), 2)]
        out.append(level)
    return out


def committee_root(pubs: list[bytes]) -> bytes:
    return _levels(pubs)[-1][0]


def check_params(threshold: int, size: int) -> None:
    if not (isinstance(threshold, int) and isinstance(size, int) and 1 <= threshold <= size <= MAX_COMMITTEE):
        raise ValueError("need 1 <= threshold <= size <= 256")


def committee_pin(root: bytes, threshold: int, size: int) -> bytes:
    """The value a verifier pins: binds root, threshold and size together."""
    check_params(threshold, size)
    if len(root) != 32:
        raise ValueError("root must be 32 bytes")
    return sha256(PIN_TAG + root + threshold.to_bytes(2, "big") + size.to_bytes(2, "big"))


def pinned_params(root_hex: str, threshold: int, size: int) -> dict:
    return {"root": root_hex, "threshold": threshold, "size": size,
            "pin": committee_pin(bytes.fromhex(root_hex), threshold, size).hex()}


def merkle_proof(pubs: list[bytes], index: int) -> list[str]:
    if not 0 <= index < len(pubs):
        raise ValueError("index outside committee")
    proof = []
    for level in _levels(pubs)[:-1]:
        proof.append(level[index ^ 1].hex())
        index //= 2
    return proof


def merkle_check(root: bytes, pub: bytes, index: int, proof: list[str], size: int) -> bool:
    if not 0 <= index < size:
        return False
    if len(proof) != tree_depth(size):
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
        "v": FORMAT, "chain_id": chain_id, "contract": contract.lower(), "seq": seq,
        "verdict_id": verdict["id"], "verdict_sha256": sha256(canonical(verdict)).hex(),
        "prev": prev, "committee_root": root_hex,
        "committee_pin": committee_pin(bytes.fromhex(root_hex), threshold, size).hex(),
        "threshold": threshold, "committee_size": size, "recorded_at": recorded_at,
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


def _pinned(pinned) -> dict:
    """Accept {"root","threshold","size"[,"pin"]}; recompute the pin and insist it matches."""
    if not isinstance(pinned, dict):
        raise TypeError("pinned must be {'root','threshold','size','pin'}: a bare root is no longer accepted")
    p = pinned_params(pinned["root"], int(pinned["threshold"]), int(pinned["size"]))
    if pinned.get("pin") not in (None, p["pin"]):
        raise ValueError("pinned parameters do not hash to the pinned value")
    return p


def check_bundle(bundle: dict, pinned: dict) -> dict:
    """Offline check of one bundle against PINNED committee parameters (root, threshold, size,
    pin). Threshold and size come from the pin, never from the body; a body that states
    different values is rejected. Returns {"ok", "reasons", "valid_signers", "leaf_use"}.
    No network, no ECDSA."""
    p = _pinned(pinned)
    reasons = []
    body, verdict, cosigs = bundle["body"], bundle["verdict"], bundle["cosigs"]
    if body.get("v") != FORMAT:
        reasons.append(f"receipt format {body.get('v')} is not {FORMAT}")
    if body.get("committee_pin") != p["pin"]:
        reasons.append("committee pin differs from the pinned value")
    if body.get("committee_root") != p["root"]:
        reasons.append("committee root differs from the pinned root")
    if body.get("threshold") != p["threshold"]:
        reasons.append("body threshold differs from the pinned threshold")
    if body.get("committee_size") != p["size"]:
        reasons.append("body committee size differs from the pinned size")
    if sha256(canonical(verdict)).hex() != body.get("verdict_sha256"):
        reasons.append("verdict does not match verdict_sha256")
    if verdict.get("id") != body.get("verdict_id"):
        reasons.append("verdict id mismatch")
    root = bytes.fromhex(p["root"])
    msg = signed_message(body)
    valid, seen_idx, seen_pub, leaf_use = [], set(), set(), []
    for c in cosigs:
        pub = bytes.fromhex(c["pub"])
        if c["index"] in seen_idx or c["pub"] in seen_pub:
            reasons.append(f"duplicate signer {c['index']}")
            continue
        if not merkle_check(root, pub, c["index"], c["proof"], p["size"]):
            reasons.append(f"signer {c['index']}: key not in committee")
            continue
        sig = bytes.fromhex(c["sig"])
        if not lms.lms_verify(pub, msg, sig):
            reasons.append(f"signer {c['index']}: LMS signature invalid")
            continue
        seen_idx.add(c["index"])
        seen_pub.add(c["pub"])
        valid.append(c["index"])
        leaf_use.append((c["pub"], lms.lms_sig_q(sig)))
    if len(valid) < p["threshold"]:
        reasons.append(f"{len(valid)} valid co-signatures, pinned threshold {p['threshold']}")
    return {"ok": not reasons, "reasons": reasons, "valid_signers": valid, "leaf_use": leaf_use}


def check_chain(bundles: list[dict], pinned: dict, seen_leaves=None) -> dict:
    """Check a sequence of bundles from one contract: each bundle, the hash chain (seq and
    prev), and that no LMS leaf (pub, q) appears twice anywhere: one-time keys are one-time,
    so a second appearance is flagged even if it signed the same body. seen_leaves: optional
    set of (pub_hex, q) already published elsewhere (for example in another contract)."""
    results, problems = [], []
    by_seq = sorted(bundles, key=lambda b: b["body"]["seq"])
    leaf_where: dict[tuple[str, int], str] = {k: "elsewhere" for k in (seen_leaves or ())}
    prev = GENESIS
    for i, b in enumerate(by_seq):
        r = check_bundle(b, pinned)
        bh = body_hash(b["body"])
        if b["body"]["seq"] != i:
            problems.append(f"seq gap at {i}")
        if b["body"]["prev"] != prev:
            problems.append(f"chain break at seq {b['body']['seq']}")
        prev = bh
        for lu in r["leaf_use"]:
            if lu in leaf_where:
                problems.append(f"LMS leaf reused: q={lu[1]} appears twice ({leaf_where[lu]} and seq {b['body']['seq']})")
            leaf_where[lu] = f"seq {b['body']['seq']}"
        results.append({"seq": b["body"]["seq"], "verdict_id": b["body"]["verdict_id"], **r})
    return {"ok": not problems and all(r["ok"] for r in results), "problems": problems,
            "bundles": results, "head": prev}
