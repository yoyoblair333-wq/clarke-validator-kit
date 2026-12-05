"""Stdlib-only twin of model/reference.ts, written from the same rules (R1 to R12,
C1 to C12 in PREREGISTRATION.md). Used by verify.py. Shares no code with the
TypeScript model or with the system under test.
"""

BPS = 10_000
UINT256_MAX = (1 << 256) - 1
CMPS = ("exact", "floor", "strict")
QUORUM_BASES = ("FAA", "FAb", "FA")


def fraction_met(votes, ges, bps, cmp):
    if cmp == "exact":
        return votes * BPS >= ges * bps
    if cmp == "floor":
        return votes >= (ges * bps) // BPS
    if cmp == "strict":
        return votes * BPS > ges * bps
    raise ValueError(cmp)


def quorum_votes(t, basis):
    f, a, b = t["for"], t["against"], t["abstain"]
    return {"FAA": f + a + b, "FAb": f + b, "FA": f + a}[basis]


def quorum_readings(t, ges, bps):
    return {f"{b}:{c}": fraction_met(quorum_votes(t, b), ges, bps, c) for b in QUORUM_BASES for c in CMPS}


def for_floor_readings(t, ges, bps):
    return {c: fraction_met(t["for"], ges, bps, c) for c in CMPS}


def approval_readings(t, num, den):
    out = {}
    for d in ("FA", "FAA"):
        D = t["for"] + t["against"] + (t["abstain"] if d == "FAA" else 0)
        for c in ("ge", "gt"):
            lit = t["for"] * den >= num * D if c == "ge" else t["for"] * den > num * D
            for z in ("approved", "not", "literal"):
                out[f"{d}:{c}:{z}"] = (True if z == "approved" else False if z == "not" else lit) if D == 0 else lit
    return out


def percent_scaled_floor(n, d, digits):
    s = 100 * 10 ** digits * n
    return s // d, s % d == 0


# Keccak-256, from FIPS 202 with the original (pre-SHA-3) padding byte 0x01.
_RC = [
    0x0000000000000001, 0x0000000000008082, 0x800000000000808A, 0x8000000080008000,
    0x000000000000808B, 0x0000000080000001, 0x8000000080008081, 0x8000000000008009,
    0x000000000000008A, 0x0000000000000088, 0x0000000080008009, 0x000000008000000A,
    0x000000008000808B, 0x800000000000008B, 0x8000000000008089, 0x8000000000008003,
    0x8000000000008002, 0x8000000000000080, 0x000000000000800A, 0x800000008000000A,
    0x8000000080008081, 0x8000000000008080, 0x0000000080000001, 0x8000000080008008,
]
_ROT = [[0, 36, 3, 41, 18], [1, 44, 10, 45, 2], [62, 6, 43, 15, 61], [28, 55, 25, 21, 56], [27, 20, 39, 8, 14]]
_M = (1 << 64) - 1


def _rol(v, n):
    return ((v << n) | (v >> (64 - n))) & _M if n else v


def _f(A):
    for rc in _RC:
        C = [A[x][0] ^ A[x][1] ^ A[x][2] ^ A[x][3] ^ A[x][4] for x in range(5)]
        D = [C[(x - 1) % 5] ^ _rol(C[(x + 1) % 5], 1) for x in range(5)]
        A = [[A[x][y] ^ D[x] for y in range(5)] for x in range(5)]
        B = [[0] * 5 for _ in range(5)]
        for x in range(5):
            for y in range(5):
                B[y][(2 * x + 3 * y) % 5] = _rol(A[x][y], _ROT[x][y])
        A = [[B[x][y] ^ ((~B[(x + 1) % 5][y]) & B[(x + 2) % 5][y]) for y in range(5)] for x in range(5)]
        A[0][0] ^= rc
    return A


def keccak256(data: bytes) -> bytes:
    rate = 136
    p = bytearray(data)
    p.append(0x01)
    while len(p) % rate:
        p.append(0)
    p[-1] |= 0x80
    A = [[0] * 5 for _ in range(5)]
    for off in range(0, len(p), rate):
        for i in range(rate // 8):
            A[i % 5][i // 5] ^= int.from_bytes(p[off + 8 * i: off + 8 * i + 8], "little")
        A = _f(A)
    out = b""
    for i in range(4):
        out += A[i % 5][i // 5].to_bytes(8, "little")
    return out


def _word(n):
    return n.to_bytes(32, "big")


def _pad(b):
    return b + b"\x00" * ((-len(b)) % 32)


def _enc_op(op):
    args = bytes.fromhex(op["args"][2:])
    sel = bytes.fromhex(op["selector"][2:])[:4].ljust(32, b"\x00")
    return _word(int(op["target"], 16)) + sel + _word(128) + _word(int(op["value"])) + _word(len(args)) + _pad(args)


def abi_encode_ops(ops, outer_offset=True):
    elems = [_enc_op(o) for o in ops]
    offs, off = [], 32 * len(ops)
    for e in elems:
        offs.append(_word(off))
        off += len(e)
    arr = _word(len(ops)) + b"".join(offs) + b"".join(elems)
    return (_word(32) + arr) if outer_offset else arr


def payload_hash(ops):
    """C12 reading predicted in the pre-registration: keccak256(abi.encode(Operation[]))."""
    return "0x" + keccak256(abi_encode_ops(ops, True)).hex()


def description_hash(s: str):
    # WHATWG UTF-8: each lone surrogate code unit becomes U+FFFD.
    clean = "".join("\ufffd" if 0xD800 <= ord(ch) <= 0xDFFF else ch for ch in s)
    return "0x" + keccak256(clean.encode("utf-8")).hex()
