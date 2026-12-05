"""Hash-only verifiable committee draw (reference implementation, standard library only).

Design (X-VRF-style "commit to every output", ePrint 2021/302; key-updatable variant ePrint 2026/052):

  y_e      = SHA256(Y_TAG || sk || u32(e))                    per-epoch output, secret until revealed
  leaf_e   = SHA256(LEAF_TAG || u32(e) || y_e)                leaf binds the epoch
  node     = SHA256(NODE_TAG || left || right)                Merkle tree of depth D (default 16)
  root     = committed once, at registration, and never replaceable
  proof_e  = u32(e) || y_e || D sibling hashes                4 + 32 + 32*D bytes (548 at D = 16)
  index    = e - first_epoch                                  the leaf position is fixed by the epoch

  beacon_{e+1} = SHA256(BEACON_TAG || u32(e) || beacon_e || for each revealer, id order: u16(id) || y_e)
  score_i      = SHA256(SCORE_TAG || y_i || beacon_e)          (the user's H(y_e || beacon_e), domain-tagged)
  weight_i     = isqrt((6*self + 4*delegated) // 10)          GenLayer's alpha = 0.6, beta = 0.5, stake in wei
  key_i        = ((-log2((score_i + 1) / 2^256)) in 64-bit fixed point << 96) // weight_i
  committee    = the k validators with the smallest key (ties: lower id), seat order = key order

Smallest -ln(U)/w is an exponential race (Efraimidis and Spirakis 2006): the order of the keys is
exactly successive weighted sampling without replacement, which is how GenLayer's docs describe the draw
("successive draws ... excluding identities ... already consumed"). Everything is integer arithmetic, so
GenVM, CPython and JavaScript (BigInt) compute identical committees.

This file is the single source for the contract's verifier block: contracts/pq_committee_vrf.py carries a
byte-identical copy between the CORE markers (tests/test_contract_sync.py checks it).
"""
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


# ---------------------------------------------------------------- prover side (never in the contract)

def y_value(sk: bytes, epoch: int) -> bytes:
    return pq_h(PQ_Y_TAG, sk, pq_u32(epoch))


class Tree:
    """Full Merkle tree over 2^depth per-epoch outputs; level 0 = leaves."""

    def __init__(self, sk: bytes, first_epoch: int, depth: int = 16):
        self.depth, self.first = depth, first_epoch
        self._sk = sk
        n = 1 << depth
        lvl = b"".join(pq_leaf(first_epoch + i, y_value(sk, first_epoch + i)) for i in range(n))
        self.levels = [lvl]                      # each level is one bytes object of 32-byte nodes
        while len(lvl) > 32:
            lvl = b"".join(pq_node(lvl[j:j + 32], lvl[j + 32:j + 64]) for j in range(0, len(lvl), 64))
            self.levels.append(lvl)
        self.root = lvl

    def y(self, epoch: int) -> bytes:
        return y_value(self._sk, epoch)

    def proof(self, epoch: int) -> bytes:
        idx = epoch - self.first
        if not 0 <= idx < (1 << self.depth):
            raise ValueError("epoch out of range")
        out = [pq_u32(epoch), self.y(epoch)]
        for lvl in range(self.depth):
            j = ((idx >> lvl) ^ 1) * 32
            out.append(self.levels[lvl][j:j + 32])
        return b"".join(out)


def encode_batch(items):
    """items: [(id, proof_bytes)] -> u16(id) || proof, concatenated (the contract's reveal blob)."""
    return b"".join(pq_u16(i) + p for i, p in items)


def decode_batch(blob: bytes, depth: int):
    L = 2 + pq_proof_len(depth)
    if len(blob) % L:
        raise ValueError("E_LEN")
    return [(int.from_bytes(blob[j:j + 2], "big"), blob[j + 2:j + L]) for j in range(0, len(blob), L)]


def run_epoch(epoch, beacon, items, roots, firsts, weights, depth, k):
    """Verify every (id, proof); return (committee, next_beacon, revealed). Raises ValueError(code)."""
    revealed = {}
    for i, proof in items:
        if i not in roots:
            raise ValueError("E_UNKNOWN")
        if i in revealed:
            raise ValueError("E_DUP")
        revealed[i] = pq_verify_proof(roots[i], firsts[i], depth, epoch, proof)
    committee = pq_draw(revealed, weights, beacon, k)
    return committee, pq_next_beacon(epoch, beacon, revealed), revealed
