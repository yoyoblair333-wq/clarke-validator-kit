# { "Depends": "py-genlayer:1jb45aa8ynh2a9c9xn3b7qqh8sm5q93hwfp7jqmwsfhh8jpz09h6" }
"""
PQVerdictRegistry - verdicts with a post-quantum co-signature record
=====================================================================

Stores GenLayer verdicts in a SHA-256 hash chain and lets a committee of co-signers
attach LMS signatures (NIST SP 800-208, RFC 8554) over each verdict's receipt body.
The committee is fixed at deployment as a Merkle root over the co-signers' LMS public
keys (leaf level padded with a distinct EMPTY leaf, never a duplicated node), a threshold
and a size, bound together in one pin = H(PIN_TAG || root || u16 threshold || u16 size).
Receipt format v2; v1 (duplicated odd nodes, bare-root pin) is superseded. Nothing here replaces GenLayer's own (ECDSA-based) transaction authentication:
the co-signatures are a second, hash-based record that an offline verifier can check
years later without trusting ECDSA (see ../verify.py and ../qdv/receipt.py).

Methods
  record(verdict_id, outcome, question, detail)   deterministic verdict -> receipt body
  decide(verdict_id, question, evidence)          LLM verdict (YES/NO) -> receipt body
  attach(verdict_id, cosigs_hex)                  verify co-signatures IN GenVM, store
  anchor(verdict_id, bundle_sha256, nbytes)       store a hash only (no verification)
  get / body / info / leaf_used                   views

attach() checks, in deterministic code, against the threshold and size stored at
deployment (never values read from a body): each key's Merkle path to the committee
root, each LMS signature over MSG_PREFIX + canonical(body), distinct indices and distinct
public keys, the threshold,
and that no (key, leaf index q) was used before for a different verdict. That last
check turns the chain into a witness against one-time-key reuse, the failure mode that
makes stateful hash-based signatures dangerous.
"""

from genlayer import *

import hashlib
import json

# --- BEGIN PQ VERIFY (pure Python, standard library only; tests exec this block) ---
PQ_FORMAT = 2
PQ_LEAF_TAG = b"GLQDV/v2/committee-leaf\x00"
PQ_NODE_TAG = b"GLQDV/v2/committee-node\x00"
PQ_PIN_TAG = b"GLQDV/v2/committee-pin\x00"
PQ_MSG_PREFIX = b"GLQDV/v2/verdict-receipt\x00"
PQ_GENESIS = "00" * 32

# LM-OTS typecode -> (family, n, w, p, ls); LMS typecode -> (family, m, h). RFC 8554 / RFC 9858.
PQ_OTS = {}
PQ_LMS = {}


def _pq_tables():
    code = 1
    for fam, n in (("sha256", 32), ("sha256", 24), ("shake256", 32), ("shake256", 24)):
        for w in (1, 2, 4, 8):
            u = -(-8 * n // w)
            v = -(-(((2 ** w - 1) * u).bit_length()) // w)
            PQ_OTS[code] = (fam, n, w, u + v, 16 - v * w)
            code += 1
    code = 5
    for fam, m in (("sha256", 32), ("sha256", 24), ("shake256", 32), ("shake256", 24)):
        for h in (5, 10, 15, 20, 25):
            PQ_LMS[code] = (fam, m, h)
            code += 1


_pq_tables()


def pq_h(fam, n, b):
    if fam == "sha256":
        return hashlib.sha256(b).digest()[:n]
    return hashlib.shake_256(b).digest(n)


def pq_canonical(obj) -> bytes:
    return json.dumps(obj, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode()


def pq_lms_verify(pub: bytes, msg: bytes, sig: bytes) -> bool:
    if len(pub) < 8 or len(sig) < 8:
        return False
    lt = int.from_bytes(pub[0:4], "big")
    ot = int.from_bytes(pub[4:8], "big")
    if lt not in PQ_LMS or ot not in PQ_OTS:
        return False
    fam, m, h = PQ_LMS[lt]
    ofam, n, w, p, ls = PQ_OTS[ot]
    if ofam != fam or n != m or len(pub) != 24 + m:
        return False
    I = pub[8:24]
    T1 = pub[24:]
    ots_len = 4 + n + p * n
    if len(sig) != 4 + ots_len + 4 + h * m:
        return False
    q = int.from_bytes(sig[0:4], "big")
    if int.from_bytes(sig[4:8], "big") != ot or q >= (1 << h):
        return False
    if int.from_bytes(sig[4 + ots_len:8 + ots_len], "big") != lt:
        return False
    C = sig[8:8 + n]
    ys = sig[8 + n:4 + ots_len]
    path = sig[8 + ots_len:]
    pre = I + q.to_bytes(4, "big")
    Q = pq_h(fam, n, pre + b"\x81\x81" + C + msg)
    u = -(-8 * n // w)
    mask = (1 << w) - 1
    per_byte = 8 // w

    def coef(s, i):
        return mask & (s[(i * w) // 8] >> (8 - (w * (i % per_byte) + w)))

    total = 0
    for i in range(u):
        total += mask - coef(Q, i)
    qc = Q + ((total << ls) & 0xFFFF).to_bytes(2, "big")
    zs = []
    for i in range(p):
        tmp = ys[i * n:(i + 1) * n]
        pi = pre + i.to_bytes(2, "big")
        for j in range(coef(qc, i), mask):
            tmp = pq_h(fam, n, pi + bytes([j]) + tmp)
        zs.append(tmp)
    kc = pq_h(fam, n, pre + b"\x80\x80" + b"".join(zs))
    node = (1 << h) + q
    tmp = pq_h(fam, m, I + node.to_bytes(4, "big") + b"\x82\x82" + kc)
    i = 0
    while node > 1:
        sib = path[i * m:(i + 1) * m]
        parent = (node // 2).to_bytes(4, "big")
        if node & 1:
            tmp = pq_h(fam, m, I + parent + b"\x83\x83" + sib + tmp)
        else:
            tmp = pq_h(fam, m, I + parent + b"\x83\x83" + tmp + sib)
        node //= 2
        i += 1
    return tmp == T1


def pq_committee_pin(root: bytes, threshold: int, size: int) -> bytes:
    if not (1 <= threshold <= size <= 256) or len(root) != 32:
        raise ValueError("bad committee parameters")
    return hashlib.sha256(PQ_PIN_TAG + root + threshold.to_bytes(2, "big") + size.to_bytes(2, "big")).digest()


def pq_merkle_check(root: bytes, pub: bytes, index: int, proof: list, size: int) -> bool:
    if index < 0 or index >= size:
        return False
    if len(proof) != max((size - 1).bit_length(), 0):
        return False
    node = hashlib.sha256(PQ_LEAF_TAG + pub).digest()
    for sib in proof:
        if index & 1:
            node = hashlib.sha256(PQ_NODE_TAG + sib + node).digest()
        else:
            node = hashlib.sha256(PQ_NODE_TAG + node + sib).digest()
        index //= 2
    return node == root


def pq_decode_cosigs(b: bytes) -> list:
    if len(b) < 1:
        raise ValueError("empty")
    count = b[0]
    off = 1
    out = []
    for _ in range(count):
        idx = int.from_bytes(b[off:off + 2], "big")
        pl = int.from_bytes(b[off + 2:off + 4], "big")
        off += 4
        pub = b[off:off + pl]
        off += pl
        depth = b[off]
        off += 1
        proof = [b[off + 32 * k:off + 32 * (k + 1)] for k in range(depth)]
        off += 32 * depth
        sl = int.from_bytes(b[off:off + 4], "big")
        off += 4
        sig = b[off:off + sl]
        off += sl
        if len(pub) != pl or len(sig) != sl:
            raise ValueError("truncated")
        out.append((idx, pub, proof, sig))
    if off != len(b):
        raise ValueError("trailing bytes")
    return out


def pq_check_cosigs(body: dict, blob: bytes, root_hex: str, threshold: int, size: int) -> list:
    """Returns [(index, leaf_hash_hex, q)] for valid co-signatures; raises ValueError on
    any invalid, duplicate or out-of-committee co-signature, or below threshold.
    root_hex, threshold and size are the deployment's parameters, not the body's; a body
    that states other values is rejected."""
    root = bytes.fromhex(root_hex)
    pin = pq_committee_pin(root, threshold, size).hex()
    if (body.get("v") != PQ_FORMAT or body.get("committee_root") != root_hex or body.get("committee_pin") != pin
            or body.get("threshold") != threshold or body.get("committee_size") != size):
        raise ValueError("body committee parameters differ from the deployment")
    msg = PQ_MSG_PREFIX + pq_canonical(body)
    seen = set()
    seen_pub = set()
    good = []
    for idx, pub, proof, sig in pq_decode_cosigs(blob):
        if idx in seen or pub in seen_pub:
            raise ValueError("duplicate signer")
        if not pq_merkle_check(root, pub, idx, proof, size):
            raise ValueError("key not in committee")
        if not pq_lms_verify(pub, msg, sig):
            raise ValueError("invalid LMS signature")
        seen.add(idx)
        seen_pub.add(pub)
        leaf = hashlib.sha256(PQ_LEAF_TAG + pub).hexdigest()
        good.append((idx, leaf, int.from_bytes(sig[0:4], "big")))
    if len(good) < threshold:
        raise ValueError("below threshold")
    return good
# --- END PQ VERIFY ---


ERR = "[EXPECTED]"


def _fail(msg: str):
    raise gl.vm.UserError(f"{ERR} {msg}")


def _clean(s, limit: int) -> str:
    s = str(s)
    if len(s) > limit:
        _fail(f"field longer than {limit} characters")
    return s


class PQVerdictRegistry(gl.Contract):
    committee_root: str
    committee_pin: str
    threshold: u256
    committee_size: u256
    head: str
    seq: u256
    bodies: TreeMap[str, str]
    verdicts: TreeMap[str, str]
    cosigs: TreeMap[str, str]
    leaves: TreeMap[str, str]

    def __init__(self, committee_root: str, threshold: int, committee_size: int):
        root = str(committee_root).lower()
        if len(root) != 64 or any(c not in "0123456789abcdef" for c in root):
            _fail("committee_root must be 32 bytes hex")
        if not (1 <= int(threshold) <= int(committee_size) <= 256):
            _fail("need 1 <= threshold <= committee_size <= 256")
        self.committee_root = root
        self.committee_pin = pq_committee_pin(bytes.fromhex(root), int(threshold), int(committee_size)).hex()
        self.threshold = u256(int(threshold))
        self.committee_size = u256(int(committee_size))
        self.head = PQ_GENESIS
        self.seq = u256(0)

    def _record(self, verdict: dict) -> dict:
        vid = verdict["id"]
        if vid in self.bodies:
            _fail("verdict id already recorded")
        body = {
            "v": PQ_FORMAT,
            "chain_id": int(gl.message.chain_id),
            "contract": gl.message.contract_address.as_hex.lower(),
            "seq": int(self.seq),
            "verdict_id": vid,
            "verdict_sha256": hashlib.sha256(pq_canonical(verdict)).hexdigest(),
            "prev": self.head,
            "committee_root": self.committee_root,
            "committee_pin": self.committee_pin,
            "threshold": int(self.threshold),
            "committee_size": int(self.committee_size),
            "recorded_at": str(gl.message_raw["datetime"])[:19] + "Z",
        }
        self.bodies[vid] = json.dumps(body, sort_keys=True)
        self.verdicts[vid] = json.dumps(verdict, sort_keys=True)
        self.head = hashlib.sha256(pq_canonical(body)).hexdigest()
        self.seq += u256(1)
        return body

    @gl.public.write
    def record(self, verdict_id: str, outcome: str, question: str, detail: str) -> dict:
        v = {"id": _clean(verdict_id, 80), "outcome": _clean(outcome, 40),
             "question": _clean(question, 600), "detail": _clean(detail, 600)}
        return self._record(v)

    @gl.public.write
    def decide(self, verdict_id: str, question: str, evidence: str) -> dict:
        q = _clean(question, 600)
        ev = _clean(evidence, 2000)
        prompt = ("You are an adjudicator. Answer the question using only the evidence. "
                  "Reply with exactly one word: YES or NO.\n\nQuestion: " + q +
                  "\n\nEvidence:\n" + ev)

        def leader() -> str:
            out = str(gl.nondet.exec_prompt(prompt)).strip().upper()
            return "YES" if out.startswith("YES") else ("NO" if out.startswith("NO") else "UNCLEAR")

        def validator(res) -> bool:
            return isinstance(res, gl.vm.Return) and res.calldata == leader()

        outcome = gl.vm.run_nondet(leader, validator)
        v = {"id": _clean(verdict_id, 80), "outcome": str(outcome), "question": q,
             "detail": "evidence_sha256=" + hashlib.sha256(ev.encode()).hexdigest()}
        return self._record(v)

    @gl.public.write
    def attach(self, verdict_id: str, cosigs_hex: str) -> dict:
        vid = str(verdict_id)
        if vid not in self.bodies:
            _fail("unknown verdict")
        if vid in self.cosigs:
            _fail("co-signatures already attached")
        body = json.loads(self.bodies[vid])
        try:
            blob = bytes.fromhex(str(cosigs_hex))
            good = pq_check_cosigs(body, blob, self.committee_root, int(self.threshold),
                                   int(self.committee_size))
        except (ValueError, IndexError, KeyError) as e:
            _fail("rejected: " + str(e))
        for idx, leaf, q in good:
            key = leaf + ":" + str(q)
            if key in self.leaves and self.leaves[key] != vid:
                _fail("rejected: LMS leaf already used for " + self.leaves[key])
        for idx, leaf, q in good:
            self.leaves[leaf + ":" + str(q)] = vid
        rec = {"mode": "verified", "bundle_sha256": hashlib.sha256(blob).hexdigest(),
               "bytes": len(blob), "signers": [{"index": i, "q": q} for i, _, q in good]}
        self.cosigs[vid] = json.dumps(rec, sort_keys=True)
        return rec

    @gl.public.write
    def anchor(self, verdict_id: str, bundle_sha256: str, nbytes: int) -> dict:
        vid = str(verdict_id)
        if vid not in self.bodies:
            _fail("unknown verdict")
        if vid in self.cosigs:
            _fail("co-signatures already attached")
        h = str(bundle_sha256).lower()
        if len(h) != 64:
            _fail("bundle_sha256 must be 32 bytes hex")
        rec = {"mode": "anchored", "bundle_sha256": h, "bytes": int(nbytes), "signers": []}
        self.cosigs[vid] = json.dumps(rec, sort_keys=True)
        return rec

    @gl.public.view
    def body(self, verdict_id: str) -> dict:
        vid = str(verdict_id)
        return json.loads(self.bodies[vid]) if vid in self.bodies else {}

    @gl.public.view
    def get(self, verdict_id: str) -> dict:
        vid = str(verdict_id)
        if vid not in self.bodies:
            return {}
        return {"body": json.loads(self.bodies[vid]), "verdict": json.loads(self.verdicts[vid]),
                "cosig": json.loads(self.cosigs[vid]) if vid in self.cosigs else None}

    @gl.public.view
    def leaf_used(self, leaf_hash: str, q: int) -> str:
        key = str(leaf_hash).lower() + ":" + str(int(q))
        return self.leaves[key] if key in self.leaves else ""

    @gl.public.view
    def info(self) -> dict:
        return {"committee_root": self.committee_root, "committee_pin": self.committee_pin, "threshold": int(self.threshold),
                "committee_size": int(self.committee_size), "seq": int(self.seq), "head": self.head}
