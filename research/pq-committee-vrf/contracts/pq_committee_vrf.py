# { "Depends": "py-genlayer:1jb45aa8ynh2a9c9xn3b7qqh8sm5q93hwfp7jqmwsfhh8jpz09h6" }
"""
PQCommitteeVRF - a hash-only (post-quantum) verifiable committee draw, verified inside GenVM
===========================================================================================
Research prototype for the pq-committee-vrf study. NOT a drop-in replacement for GenLayer's ECVRF.

Each validator commits once, at registration, to a Merkle root over its per-epoch outputs
y_e = SHA256(tag || sk || e) (depth 16: 65,536 epochs). In epoch e it reveals y_e with a 548-byte
Merkle proof; this contract verifies every proof in deterministic Python (hashlib only), scores each
revealer with SHA256(tag || y_e || beacon_e), draws a sqrt(stake)-weighted committee by an exponential
race in integer arithmetic (equivalent to successive weighted sampling without replacement), and
derives beacon_{e+1} from the epoch's reveals. A root can never be replaced (anti-grinding).

The keccak-only baseline (register_onion / reveal_onion) is a hash onion: each reveal must hash, with
one Keccak-256, to the previous one. It uses the same draw and exists to compare cost.

Methods
  register_batch(blob)        u16 id | root 32 | self-stake wei u128 | delegated wei u128, repeated
  reveal_epoch(epoch, blob)   u16 id | proof (548 bytes), repeated; verifies, draws, advances the beacon
  register_onion(blob)        u16 id | tip 32, repeated (baseline)
  reveal_onion(epoch, blob)   u16 id | y 32, repeated (baseline)
  info / epoch / validator / onion_epoch   views
"""

from genlayer import *

import json

# --- BEGIN PQVRF CORE (pure Python, standard library only; copied verbatim into the contract) ---
import hashlib as _hl

PQ_Y_TAG = b"GLPQVRF/v1/y\x00"
PQ_LEAF_TAG = b"GLPQVRF/v1/leaf\x00"
PQ_NODE_TAG = b"GLPQVRF/v1/node\x00"
PQ_BEACON_TAG = b"GLPQVRF/v1/beacon\x00"
PQ_SCORE_TAG = b"GLPQVRF/v1/score\x00"
PQ_GENESIS_TAG = b"GLPQVRF/v1/genesis\x00"
PQ_FRAC_BITS = 64
PQ_KEY_SHIFT = 96


def pq_h(*parts):
    h = _hl.sha256()
    for p in parts:
        h.update(p)
    return h.digest()


def pq_u32(x):
    return int(x).to_bytes(4, "big")


def pq_u16(x):
    return int(x).to_bytes(2, "big")


def pq_leaf(epoch, y):
    return pq_h(PQ_LEAF_TAG, pq_u32(epoch), y)


def pq_node(left, right):
    return pq_h(PQ_NODE_TAG, left, right)


def pq_proof_len(depth):
    return 4 + 32 + 32 * depth


def pq_verify_proof(root, first_epoch, depth, expected_epoch, proof):
    """Return y (32 bytes) if `proof` opens `root` at `expected_epoch`; raise ValueError(code) otherwise.

    Codes: E_LEN (malformed), E_EPOCH (proof is for another epoch or out of the key's range),
    E_PROOF (the path does not lead to the committed root)."""
    if len(proof) != pq_proof_len(depth):
        raise ValueError("E_LEN")
    epoch = int.from_bytes(proof[0:4], "big")
    if epoch != int(expected_epoch):
        raise ValueError("E_EPOCH")
    idx = epoch - int(first_epoch)
    if idx < 0 or idx >= (1 << depth):
        raise ValueError("E_EPOCH")
    y = proof[4:36]
    cur = pq_leaf(epoch, y)
    for lvl in range(depth):
        sib = proof[36 + 32 * lvl: 68 + 32 * lvl]
        if (idx >> lvl) & 1:
            cur = pq_node(sib, cur)
        else:
            cur = pq_node(cur, sib)
    if cur != root:
        raise ValueError("E_PROOF")
    return y


def pq_isqrt(n):
    n = int(n)
    if n < 0:
        raise ValueError("E_STAKE")
    if n == 0:
        return 0
    x = 1 << ((n.bit_length() + 1) // 2)
    while True:
        y = (x + n // x) // 2
        if y >= x:
            return x
        x = y


def pq_weight(self_wei, delegated_wei):
    return pq_isqrt((6 * int(self_wei) + 4 * int(delegated_wei)) // 10)


def pq_log2_fp(x):
    """floor-style fixed-point log2(x) with PQ_FRAC_BITS fractional bits, for integer x >= 1 (integers only)."""
    n = x.bit_length() - 1
    P = 128
    m = (x << (P - n)) if n <= P else (x >> (n - P))       # m / 2^P in [1, 2)
    frac = 0
    two = 2 << P
    for _ in range(PQ_FRAC_BITS):
        m = (m * m) >> P
        frac <<= 1
        if m >= two:
            m >>= 1
            frac |= 1
    return (n << PQ_FRAC_BITS) | frac


def pq_neglog2_fp(score):
    """-log2(u) in fixed point, u = (score + 1) / 2^256 in (0, 1]."""
    return (256 << PQ_FRAC_BITS) - pq_log2_fp(int.from_bytes(score, "big") + 1)


def pq_score(y, beacon):
    return pq_h(PQ_SCORE_TAG, y, beacon)


def pq_key(y, beacon, weight):
    if int(weight) <= 0:
        raise ValueError("E_WEIGHT")
    return (pq_neglog2_fp(pq_score(y, beacon)) << PQ_KEY_SHIFT) // int(weight)


def pq_draw(revealed, weights, beacon, k):
    """revealed: {id: y}; weights: {id: int}. Returns the committee as a list of ids, seat order."""
    keyed = sorted((pq_key(y, beacon, weights[i]), i) for i, y in revealed.items())
    return [i for _, i in keyed[:k]]


def pq_next_beacon(epoch, beacon, revealed):
    parts = [PQ_BEACON_TAG, pq_u32(epoch), beacon]
    for i in sorted(revealed):
        parts.append(pq_u16(i))
        parts.append(revealed[i])
    return pq_h(*parts)


def pq_genesis_beacon(roots, entropy):
    return pq_h(PQ_GENESIS_TAG, pq_h(*roots), entropy)
# --- END PQVRF CORE ---

ERR = "[EXPECTED]"
REG_LEN = 2 + 32 + 16 + 16


def _fail(msg: str):
    raise gl.vm.UserError(f"{ERR} {msg}")


def _entropy() -> bytes:
    return str(gl.message_raw["datetime"]).encode()


class PQCommitteeVRF(gl.Contract):
    depth: u256
    k: u256
    n: u256
    cur: u256
    beacon: str
    genesis_entropy: str
    roots: TreeMap[str, str]
    firsts: TreeMap[str, str]
    weights: TreeMap[str, str]
    root_owner: TreeMap[str, str]
    epochs: TreeMap[str, str]
    onion_last: TreeMap[str, str]
    onion_cur: u256
    onion_beacon: str
    onion_epochs: TreeMap[str, str]

    def __init__(self, depth: int, k: int):
        if not (1 <= int(depth) <= 32 and 1 <= int(k) <= 256):
            _fail("E_PARAM")
        self.depth = u256(int(depth))
        self.k = u256(int(k))
        self.n = u256(0)
        self.cur = u256(0)
        self.beacon = ""
        self.genesis_entropy = ""
        self.onion_cur = u256(0)
        self.onion_beacon = ""

    def _weights(self, ids) -> dict:
        return {i: int(self.weights[str(i)]) for i in ids}

    @gl.public.write
    def register_batch(self, blob: bytes) -> dict:
        blob = bytes(blob)
        if len(blob) == 0 or len(blob) % REG_LEN:
            _fail("E_LEN")
        cur = int(self.cur)
        first = 1 if cur == 0 else cur + 2          # genesis set from epoch 1; later keys wait two beacons
        added = []
        for j in range(0, len(blob), REG_LEN):
            i = int.from_bytes(blob[j:j + 2], "big")
            root = blob[j + 2:j + 34].hex()
            s = int.from_bytes(blob[j + 34:j + 50], "big")
            d = int.from_bytes(blob[j + 50:j + 66], "big")
            if str(i) in self.roots:
                _fail("E_ROOT_COMMITTED validator %d already committed a root" % i)
            if root in self.root_owner:
                _fail("E_DUP_ROOT")
            w = pq_weight(s, d)
            if w <= 0:
                _fail("E_WEIGHT")
            self.roots[str(i)] = root
            self.firsts[str(i)] = str(first)
            self.weights[str(i)] = str(w)
            self.root_owner[root] = str(i)
            added.append(i)
        self.n += u256(len(added))
        if cur == 0:
            ids = sorted(int(x) for x in self.roots)
            self.genesis_entropy = _entropy().decode()
            self.beacon = pq_genesis_beacon([bytes.fromhex(self.roots[str(i)]) for i in ids],
                                            self.genesis_entropy.encode()).hex()
            self.cur = u256(1)
        return {"registered": len(added), "first_epoch": first, "cur": int(self.cur), "beacon": self.beacon,
                "genesis_entropy": self.genesis_entropy}

    @gl.public.write
    def reveal_epoch(self, epoch: int, blob: bytes) -> dict:
        e = int(epoch)
        if int(self.cur) == 0 or e != int(self.cur):
            _fail("E_EPOCH call is for epoch %d, open epoch is %d" % (e, int(self.cur)))
        blob = bytes(blob)
        depth = int(self.depth)
        L = 2 + pq_proof_len(depth)
        if len(blob) == 0 or len(blob) % L:
            _fail("E_LEN")
        revealed = {}
        for j in range(0, len(blob), L):
            i = int.from_bytes(blob[j:j + 2], "big")
            if str(i) not in self.roots:
                _fail("E_UNKNOWN validator %d" % i)
            if i in revealed:
                _fail("E_DUP validator %d" % i)
            try:
                revealed[i] = pq_verify_proof(bytes.fromhex(self.roots[str(i)]), int(self.firsts[str(i)]),
                                              depth, e, blob[j + 2:j + L])
            except ValueError as ex:
                _fail("%s validator %d" % (str(ex), i))
        beacon = bytes.fromhex(self.beacon)
        committee = pq_draw(revealed, self._weights(revealed.keys()), beacon, int(self.k))
        nxt = pq_next_beacon(e, beacon, revealed)
        ys = b"".join(pq_u16(i) + revealed[i] for i in sorted(revealed))
        rec = {"epoch": e, "beacon": self.beacon, "committee": committee, "revealers": len(revealed),
               "ys_sha256": pq_h(ys).hex(), "next_beacon": nxt.hex()}
        self.epochs[str(e)] = json.dumps(rec, sort_keys=True)
        self.beacon = nxt.hex()
        self.cur = u256(e + 1)
        return {"epoch": e, "committee": committee, "next_beacon": nxt.hex()}

    @gl.public.write
    def register_onion(self, blob: bytes) -> dict:
        blob = bytes(blob)
        if int(self.onion_cur) != 0:
            _fail("E_ONION_STARTED")
        if len(blob) == 0 or len(blob) % 34:
            _fail("E_LEN")
        tips = []
        for j in range(0, len(blob), 34):
            i = int.from_bytes(blob[j:j + 2], "big")
            if str(i) not in self.roots:
                _fail("E_UNKNOWN validator %d" % i)
            self.onion_last[str(i)] = blob[j + 2:j + 34].hex()
            tips.append(blob[j + 2:j + 34])
        ent = _entropy().decode()
        self.onion_beacon = pq_genesis_beacon(tips, ("onion" + ent).encode()).hex()
        self.onion_cur = u256(1)
        return {"registered": len(tips), "beacon": self.onion_beacon, "entropy": ent}

    @gl.public.write
    def reveal_onion(self, epoch: int, blob: bytes) -> dict:
        e = int(epoch)
        if int(self.onion_cur) == 0 or e != int(self.onion_cur):
            _fail("E_EPOCH")
        blob = bytes(blob)
        if len(blob) == 0 or len(blob) % 34:
            _fail("E_LEN")
        revealed = {}
        for j in range(0, len(blob), 34):
            i = int.from_bytes(blob[j:j + 2], "big")
            y = blob[j + 2:j + 34]
            if str(i) not in self.onion_last or i in revealed:
                _fail("E_UNKNOWN validator %d" % i)
            hh = Keccak256()
            hh.update(y)
            if hh.digest().hex() != self.onion_last[str(i)]:
                _fail("E_ONION validator %d" % i)
            revealed[i] = y
        beacon = bytes.fromhex(self.onion_beacon)
        committee = pq_draw(revealed, self._weights(revealed.keys()), beacon, int(self.k))
        nxt = pq_next_beacon(e, beacon, revealed)
        for i, y in revealed.items():
            self.onion_last[str(i)] = y.hex()
        self.onion_epochs[str(e)] = json.dumps({"epoch": e, "beacon": self.onion_beacon, "committee": committee,
                                                "revealers": len(revealed), "next_beacon": nxt.hex()}, sort_keys=True)
        self.onion_beacon = nxt.hex()
        self.onion_cur = u256(e + 1)
        return {"epoch": e, "committee": committee, "next_beacon": nxt.hex()}

    @gl.public.view
    def info(self) -> dict:
        return {"depth": int(self.depth), "k": int(self.k), "n": int(self.n), "cur": int(self.cur),
                "beacon": self.beacon, "genesis_entropy": self.genesis_entropy, "onion_cur": int(self.onion_cur), "onion_beacon": self.onion_beacon}

    @gl.public.view
    def epoch(self, e: int) -> dict:
        return json.loads(self.epochs[str(int(e))]) if str(int(e)) in self.epochs else {}

    @gl.public.view
    def onion_epoch(self, e: int) -> dict:
        return json.loads(self.onion_epochs[str(int(e))]) if str(int(e)) in self.onion_epochs else {}

    @gl.public.view
    def validator(self, i: int) -> dict:
        s = str(int(i))
        if s not in self.roots:
            return {}
        return {"root": self.roots[s], "first_epoch": int(self.firsts[s]), "weight": self.weights[s]}
