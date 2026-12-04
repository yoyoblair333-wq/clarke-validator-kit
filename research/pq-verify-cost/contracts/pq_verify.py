# { "Depends": "py-genlayer:1jb45aa8ynh2a9c9xn3b7qqh8sm5q93hwfp7jqmwsfhh8jpz09h6" }
"""
PqVerify - what does post-quantum signature verification cost inside a GenLayer contract?
=========================================================================================

Pure-Python verifiers (standard library only) for:
    Lamport-SHA256 (one-time, baseline)       WOTS+ (RFC 8391 primitives, one-time)
    XMSS, all 21 single-tree sets (RFC 8391, NIST SP 800-208)
    SLH-DSA, all 12 pure sets (FIPS 205)      ML-DSA-44/65/87, pure (FIPS 204)
    secp256k1 ECDSA public-key recovery (classical baseline, Ethereum ecrecover semantics)

The block between "BEGIN pqv" and "END pqv" is a verbatim copy of ../pqv.py, pasted by
scripts/vendor.py; tests/test_contract.py fails if the copies differ. The verifiers are
validated against NIST ACVP (ML-DSA, SLH-DSA) and Botan (XMSS) test vectors in tests/.

SDK target: GenVM v0.2.16 Python SDK. No web, no LLM: everything here is deterministic.
Caller errors start with [EXPECTED].
"""
from genlayer import *

# --- BEGIN pqv ---
import hashlib

COUNTER = [0, 0]   # [hash invocations, pure-Python Keccak-f permutations]


def reset_counter():
    COUNTER[0] = 0
    COUNTER[1] = 0


# ------------------------------------------------------------------ Keccak (pure Python)
# Used for Ethereum's Keccak-256 (not available in hashlib) and as a fallback for SHAKE when
# hashlib lacks it. Keccak-f[1600] on 25 64-bit lanes, FIPS 202.

_RC = [
    0x0000000000000001, 0x0000000000008082, 0x800000000000808A, 0x8000000080008000,
    0x000000000000808B, 0x0000000080000001, 0x8000000080008081, 0x8000000000008009,
    0x000000000000008A, 0x0000000000000088, 0x0000000080008009, 0x000000008000000A,
    0x000000008000808B, 0x800000000000008B, 0x8000000000008089, 0x8000000000008003,
    0x8000000000008002, 0x8000000000000080, 0x000000000000800A, 0x800000008000000A,
    0x8000000080008081, 0x8000000000008080, 0x0000000080000001, 0x8000000080008008,
]
_ROT = [0, 1, 62, 28, 27, 36, 44, 6, 55, 20, 3, 10, 43, 25, 39, 41, 45, 15, 21, 8, 18, 2, 61, 56, 14]
_M64 = (1 << 64) - 1
# pi: lane (x, y) moves to (y, 2x + 3y); index = x + 5y
_PI = [0] * 25
for _x in range(5):
    for _y in range(5):
        _PI[_y + 5 * ((2 * _x + 3 * _y) % 5)] = _x + 5 * _y


def _keccak_f(A):
    COUNTER[1] += 1
    for rc in _RC:
        C = [A[x] ^ A[x + 5] ^ A[x + 10] ^ A[x + 15] ^ A[x + 20] for x in range(5)]
        D = [C[(x - 1) % 5] ^ (((C[(x + 1) % 5] << 1) | (C[(x + 1) % 5] >> 63)) & _M64) for x in range(5)]
        B = [0] * 25
        for i in range(25):
            v = A[i] ^ D[i % 5]
            r = _ROT[i]
            B[_PI_INV[i]] = ((v << r) | (v >> (64 - r))) & _M64 if r else v
        A = [B[i] ^ ((~B[(i % 5 + 1) % 5 + 5 * (i // 5)]) & B[(i % 5 + 2) % 5 + 5 * (i // 5)]) for i in range(25)]
        A[0] ^= rc
    return A


# _PI_INV[i] = destination index of source lane i
_PI_INV = [0] * 25
for _d in range(25):
    _PI_INV[_PI[_d]] = _d


def keccak_sponge(data, rate, dsbyte, outlen):
    """Keccak sponge with domain/padding byte dsbyte (0x01 Keccak, 0x06 SHA-3, 0x1F SHAKE)."""
    A = [0] * 25
    data = bytes(data)
    pad = bytearray(data)
    pad.append(dsbyte)
    while len(pad) % rate:
        pad.append(0)
    pad[-1] |= 0x80
    for off in range(0, len(pad), rate):
        blk = pad[off:off + rate]
        for i in range(rate // 8):
            A[i] ^= int.from_bytes(blk[8 * i:8 * i + 8], "little")
        A = _keccak_f(A)
    out = bytearray()
    while True:
        for i in range(rate // 8):
            out += A[i].to_bytes(8, "little")
        if len(out) >= outlen:
            return bytes(out[:outlen])
        A = _keccak_f(A)


def keccak256(data):
    COUNTER[0] += 1
    return keccak_sponge(data, 136, 0x01, 32)


_HAS_SHAKE = hasattr(hashlib, "shake_256") and hasattr(hashlib, "shake_128")
if _HAS_SHAKE:
    try:
        _HAS_SHAKE = hashlib.shake_256(b"").digest(4).hex() == "46b9dd2b"
    except Exception:  # noqa: BLE001 - any failure means "use the fallback"
        _HAS_SHAKE = False


def shake256(data, outlen):
    COUNTER[0] += 1
    if _HAS_SHAKE:
        return hashlib.shake_256(data).digest(outlen)
    return keccak_sponge(data, 136, 0x1F, outlen)


def shake128(data, outlen):
    COUNTER[0] += 1
    if _HAS_SHAKE:
        return hashlib.shake_128(data).digest(outlen)
    return keccak_sponge(data, 168, 0x1F, outlen)


def sha256(data):
    COUNTER[0] += 1
    return hashlib.sha256(data).digest()


def sha512(data):
    COUNTER[0] += 1
    return hashlib.sha512(data).digest()


def shake_backend():
    return "hashlib" if _HAS_SHAKE else "pure-python-keccak"


# ------------------------------------------------------------------ Lamport (baseline)
# One-time signature over d = SHA-256(msg). sk = 2 x 256 random 32-byte strings, pk[b][i] =
# SHA-256(sk[b][i]), laid out as pk = pk0[0..255] || pk1[0..255] (16,384 bytes). sig[i] = sk[d_i][i]
# (8,192 bytes), where d_i is bit i of d, most significant bit of d[0] first.

LAMPORT_PK_BYTES = 16384
LAMPORT_SIG_BYTES = 8192


def lamport_verify(pk, msg, sig):
    if len(pk) != LAMPORT_PK_BYTES or len(sig) != LAMPORT_SIG_BYTES:
        return False
    d = int.from_bytes(sha256(msg), "big")
    for i in range(256):
        bit = (d >> (255 - i)) & 1
        if sha256(sig[32 * i:32 * i + 32]) != pk[8192 * bit + 32 * i:8192 * bit + 32 * i + 32]:
            return False
    return True


# ------------------------------------------------------------------ WOTS+ / XMSS (RFC 8391, SP 800-208)
# OID -> (name, hash family, n, h, pad_len). Families: "sha256" (n=32, and n=24 truncated),
# "sha512" (n=64), "shake128" (n=32), "shake256" (n=64 RFC; n=32 and n=24 SP 800-208).

XMSS_OIDS = {
    0x01: ("SHA2_10_256", "sha256", 32, 10, 32), 0x02: ("SHA2_16_256", "sha256", 32, 16, 32),
    0x03: ("SHA2_20_256", "sha256", 32, 20, 32), 0x04: ("SHA2_10_512", "sha512", 64, 10, 64),
    0x05: ("SHA2_16_512", "sha512", 64, 16, 64), 0x06: ("SHA2_20_512", "sha512", 64, 20, 64),
    0x07: ("SHAKE_10_256", "shake128", 32, 10, 32), 0x08: ("SHAKE_16_256", "shake128", 32, 16, 32),
    0x09: ("SHAKE_20_256", "shake128", 32, 20, 32), 0x0A: ("SHAKE_10_512", "shake256", 64, 10, 64),
    0x0B: ("SHAKE_16_512", "shake256", 64, 16, 64), 0x0C: ("SHAKE_20_512", "shake256", 64, 20, 64),
    0x0D: ("SHA2_10_192", "sha256", 24, 10, 4), 0x0E: ("SHA2_16_192", "sha256", 24, 16, 4),
    0x0F: ("SHA2_20_192", "sha256", 24, 20, 4), 0x10: ("SHAKE256_10_256", "shake256", 32, 10, 32),
    0x11: ("SHAKE256_16_256", "shake256", 32, 16, 32), 0x12: ("SHAKE256_20_256", "shake256", 32, 20, 32),
    0x13: ("SHAKE256_10_192", "shake256", 24, 10, 4), 0x14: ("SHAKE256_16_192", "shake256", 24, 16, 4),
    0x15: ("SHAKE256_20_192", "shake256", 24, 20, 4),
}
XMSS_BY_NAME = {v[0]: k for k, v in XMSS_OIDS.items()}


class XmssParams:
    def __init__(self, oid):
        name, fam, n, h, pad = XMSS_OIDS[oid]
        self.oid, self.name, self.fam, self.n, self.h, self.pad = oid, name, fam, n, h, pad
        self.w = 16
        self.len1 = 2 * n           # 8n / log2(w)
        self.len2 = 3               # floor(log2(len1 * (w - 1)) / log2(w)) + 1 for n in {24, 32, 64}
        self.len = self.len1 + self.len2
        self.sig_bytes = 4 + n + self.len * n + h * n
        self.pk_bytes = 4 + 2 * n

    def hash(self, prefix, key, m):
        data = prefix.to_bytes(self.pad, "big") + key + m
        f = self.fam
        if f == "sha256":
            return sha256(data)[:self.n]
        if f == "sha512":
            return sha512(data)
        if f == "shake128":
            return shake128(data, self.n)
        return shake256(data, self.n)


def _xadrs_set_type(a, t):
    a[12:16] = t.to_bytes(4, "big")
    a[16:32] = bytes(16)


def _xadrs_word(a, i, v):        # i = 4..7 (word index); words 4..6 depend on type, 7 = keyAndMask
    a[4 * i:4 * i + 4] = v.to_bytes(4, "big")


def _x_prf(p, seed, a):
    return p.hash(3, seed, bytes(a))


def _x_chain(p, x, start, steps, seed, a):
    tmp = x
    for j in range(start, start + steps):
        _xadrs_word(a, 6, j)
        _xadrs_word(a, 7, 0)
        key = _x_prf(p, seed, a)
        _xadrs_word(a, 7, 1)
        bm = _x_prf(p, seed, a)
        tmp = p.hash(0, key, bytes(u ^ v for u, v in zip(tmp, bm)))
    return tmp


def _base_w16(x, out_len):
    out = []
    for b in x:
        out.append(b >> 4)
        out.append(b & 15)
    return out[:out_len]


def _wots_digits(p, m):
    msg = _base_w16(m, p.len1)
    csum = sum(15 - v for v in msg)
    csum <<= (8 - ((p.len2 * 4) % 8)) % 8
    msg += _base_w16(csum.to_bytes((p.len2 * 4 + 7) // 8, "big"), p.len2)
    return msg


def wots_pk_from_sig(p, sig, m, seed, a):
    """RFC 8391 Algorithm 6 (WOTS_pkFromSig). a: 32-byte OTS address (bytearray, type 0)."""
    n = p.n
    digits = _wots_digits(p, m)
    out = []
    for i in range(p.len):
        _xadrs_word(a, 5, i)
        out.append(_x_chain(p, sig[i * n:(i + 1) * n], digits[i], 15 - digits[i], seed, a))
    return out


def _x_rand_hash(p, left, right, seed, a):
    _xadrs_word(a, 7, 0)
    key = _x_prf(p, seed, a)
    _xadrs_word(a, 7, 1)
    bm0 = _x_prf(p, seed, a)
    _xadrs_word(a, 7, 2)
    bm1 = _x_prf(p, seed, a)
    return p.hash(1, key, bytes(u ^ v for u, v in zip(left, bm0)) + bytes(u ^ v for u, v in zip(right, bm1)))


def _x_ltree(p, pk, seed, a):
    pk = list(pk)
    ln = len(pk)
    _xadrs_word(a, 5, 0)
    height = 0
    while ln > 1:
        for i in range(ln // 2):
            _xadrs_word(a, 6, i)
            pk[i] = _x_rand_hash(p, pk[2 * i], pk[2 * i + 1], seed, a)
        if ln % 2:
            pk[ln // 2] = pk[ln - 1]
        ln = (ln + 1) // 2
        height += 1
        _xadrs_word(a, 5, height)
    return pk[0]


def xmss_root_from_sig(p, idx, sig_ots, auth, m, seed):
    """RFC 8391 Algorithm 13 (XMSS_rootFromSig) for a single tree (layer 0, tree 0)."""
    a = bytearray(32)
    _xadrs_set_type(a, 0)
    _xadrs_word(a, 4, idx)
    pk_ots = wots_pk_from_sig(p, sig_ots, m, seed, a)
    _xadrs_set_type(a, 1)
    _xadrs_word(a, 4, idx)
    node = _x_ltree(p, pk_ots, seed, a)
    _xadrs_set_type(a, 2)
    _xadrs_word(a, 5, 0)
    _xadrs_word(a, 6, idx)
    n = p.n
    for k in range(p.h):
        _xadrs_word(a, 5, k)
        sib = auth[k * n:(k + 1) * n]
        ti = int.from_bytes(a[24:28], "big")
        if (idx >> k) & 1 == 0:
            _xadrs_word(a, 6, ti // 2)
            node = _x_rand_hash(p, node, sib, seed, a)
        else:
            _xadrs_word(a, 6, (ti - 1) // 2)
            node = _x_rand_hash(p, sib, node, seed, a)
    return node


def xmss_verify(pk, msg, sig):
    """RFC 8391 Algorithm 14 (XMSS_verify). pk = OID(4) || root(n) || SEED(n)."""
    if len(pk) < 4:
        return False
    oid = int.from_bytes(pk[:4], "big")
    if oid not in XMSS_OIDS:
        return False
    p = XmssParams(oid)
    n = p.n
    if len(pk) != p.pk_bytes or len(sig) != p.sig_bytes:
        return False
    root, seed = pk[4:4 + n], pk[4 + n:4 + 2 * n]
    idx = int.from_bytes(sig[:4], "big")
    if idx >= (1 << p.h):
        return False
    r = sig[4:4 + n]
    sig_ots = sig[4 + n:4 + n + p.len * n]
    auth = sig[4 + n + p.len * n:]
    mp = p.hash(2, r + root + idx.to_bytes(n, "big"), msg)
    return xmss_root_from_sig(p, idx, sig_ots, auth, mp, seed) == root


# ------------------------------------------------------------------ SLH-DSA (FIPS 205)
# name -> (n, h, d, h', a, k, m, security category)
SLH_PARAMS = {
    "128s": (16, 63, 7, 9, 12, 14, 30, 1), "128f": (16, 66, 22, 3, 6, 33, 34, 1),
    "192s": (24, 63, 7, 9, 14, 17, 39, 3), "192f": (24, 66, 22, 3, 8, 33, 42, 3),
    "256s": (32, 64, 8, 8, 14, 22, 47, 5), "256f": (32, 68, 17, 4, 9, 35, 49, 5),
}
_WOTS_HASH, _WOTS_PK, _TREE, _FORS_TREE, _FORS_ROOTS, _WOTS_PRF, _FORS_PRF = range(7)


SLH_NAMES = tuple("SLH-DSA-" + f + "-" + s for f in ("SHA2", "SHAKE") for s in SLH_PARAMS)


class SlhParams:
    """name like 'SLH-DSA-SHA2-128s' or 'SLH-DSA-SHAKE-256f'."""

    def __init__(self, name):
        parts = name.split("-")
        self.name = name
        self.shake = parts[2] == "SHAKE"
        n, h, d, hp, a, k, m, cat = SLH_PARAMS[parts[3]]
        self.n, self.h, self.d, self.hp, self.a, self.k, self.m, self.cat = n, h, d, hp, a, k, m, cat
        self.lgw, self.w = 4, 16
        self.len1, self.len2 = 2 * n, 3
        self.len = 2 * n + 3
        self.sig_bytes = (1 + k * (1 + a) + h + d * self.len) * n
        self.pk_bytes = 2 * n
        self.big = (not self.shake) and cat > 1      # SHA-512 for H, T_l, H_msg, PRF_msg

    # tweakable hashes -------------------------------------------------
    def _adrs(self, a):
        if self.shake:
            return bytes(a)
        return bytes(a[3:4]) + bytes(a[8:16]) + bytes(a[19:20]) + bytes(a[20:32])   # ADRSc, 22 bytes

    def F(self, seed, a, m1):
        if self.shake:
            return shake256(seed + bytes(a) + m1, self.n)
        return sha256(seed + bytes(64 - self.n) + self._adrs(a) + m1)[:self.n]

    def H(self, seed, a, m2):           # also T_l
        if self.shake:
            return shake256(seed + bytes(a) + m2, self.n)
        if self.big:
            return sha512(seed + bytes(128 - self.n) + self._adrs(a) + m2)[:self.n]
        return sha256(seed + bytes(64 - self.n) + self._adrs(a) + m2)[:self.n]

    def PRF(self, seed, sk_seed, a):
        if self.shake:
            return shake256(seed + bytes(a) + sk_seed, self.n)
        return sha256(seed + bytes(64 - self.n) + self._adrs(a) + sk_seed)[:self.n]

    def H_msg(self, r, seed, root, m):
        if self.shake:
            return shake256(r + seed + root + m, self.m)
        hf, hl = (sha512, 64) if self.big else (sha256, 32)
        inner = hf(r + seed + root + m)
        out = b""
        c = 0
        while len(out) < self.m:                      # MGF1
            out += hf(r + seed + inner + c.to_bytes(4, "big"))
            c += 1
        return out[:self.m]


def _sa_set(a, off, ln, v):
    a[off:off + ln] = v.to_bytes(ln, "big")


def _sa_type(a, t):
    a[16:20] = t.to_bytes(4, "big")
    a[20:32] = bytes(12)


def _base_2b(x, b, out_len):
    out = []
    total = bits = i = 0
    mask = (1 << b) - 1
    for _ in range(out_len):
        while bits < b:
            total = (total << 8) | x[i]
            i += 1
            bits += 8
        bits -= b
        out.append((total >> bits) & mask)
    return out


def _slh_wots_digits(p, m):
    msg = _base_2b(m, 4, p.len1)
    csum = sum(15 - v for v in msg)
    csum <<= (8 - ((p.len2 * 4) % 8)) % 8
    return msg + _base_2b(csum.to_bytes((p.len2 * 4 + 7) // 8, "big"), 4, p.len2)


def _slh_chain(p, x, i, s, seed, a):
    tmp = x
    for j in range(i, i + s):
        _sa_set(a, 28, 4, j)
        tmp = p.F(seed, a, tmp)
    return tmp


def _slh_wots_pk_from_sig(p, sig, m, seed, a):
    n = p.n
    digits = _slh_wots_digits(p, m)
    tmp = []
    for i in range(p.len):
        _sa_set(a, 24, 4, i)
        tmp.append(_slh_chain(p, sig[i * n:(i + 1) * n], digits[i], 15 - digits[i], seed, a))
    pka = bytearray(a)
    _sa_type(pka, _WOTS_PK)
    pka[20:24] = a[20:24]
    return p.H(seed, pka, b"".join(tmp))


def _slh_xmss_pk_from_sig(p, idx, sig_x, m, seed, a):
    n = p.n
    _sa_type(a, _WOTS_HASH)
    _sa_set(a, 20, 4, idx)
    node = _slh_wots_pk_from_sig(p, sig_x[:p.len * n], m, seed, a)
    auth = sig_x[p.len * n:]
    _sa_type(a, _TREE)
    _sa_set(a, 28, 4, idx)
    for k in range(p.hp):
        _sa_set(a, 24, 4, k + 1)
        ti = int.from_bytes(a[28:32], "big")
        sib = auth[k * n:(k + 1) * n]
        if (idx >> k) & 1 == 0:
            _sa_set(a, 28, 4, ti // 2)
            node = p.H(seed, a, node + sib)
        else:
            _sa_set(a, 28, 4, (ti - 1) // 2)
            node = p.H(seed, a, sib + node)
    return node


def _slh_ht_verify(p, m, sig_ht, seed, idx_tree, idx_leaf, root):
    n = p.n
    step = (p.hp + p.len) * n
    a = bytearray(32)
    _sa_set(a, 4, 12, idx_tree)
    node = _slh_xmss_pk_from_sig(p, idx_leaf, sig_ht[:step], m, seed, a)
    for j in range(1, p.d):
        idx_leaf = idx_tree & ((1 << p.hp) - 1)
        idx_tree >>= p.hp
        _sa_set(a, 0, 4, j)
        _sa_set(a, 4, 12, idx_tree)
        node = _slh_xmss_pk_from_sig(p, idx_leaf, sig_ht[j * step:(j + 1) * step], node, seed, a)
    return node == root


def _slh_fors_pk_from_sig(p, sig_f, md, seed, a):
    n, A, K = p.n, p.a, p.k
    idxs = _base_2b(md, A, K)
    roots = []
    for i in range(K):
        off = i * (A + 1) * n
        sk = sig_f[off:off + n]
        _sa_set(a, 24, 4, 0)
        _sa_set(a, 28, 4, (i << A) + idxs[i])
        node = p.F(seed, a, sk)
        auth = sig_f[off + n:off + (A + 1) * n]
        for j in range(A):
            _sa_set(a, 24, 4, j + 1)
            ti = int.from_bytes(a[28:32], "big")
            sib = auth[j * n:(j + 1) * n]
            if (idxs[i] >> j) & 1 == 0:
                _sa_set(a, 28, 4, ti // 2)
                node = p.H(seed, a, node + sib)
            else:
                _sa_set(a, 28, 4, (ti - 1) // 2)
                node = p.H(seed, a, sib + node)
        roots.append(node)
    pka = bytearray(a)
    _sa_type(pka, _FORS_ROOTS)
    pka[20:24] = a[20:24]
    return p.H(seed, pka, b"".join(roots))


def _slh_digest_split(p, digest):
    ka = (p.k * p.a + 7) // 8
    tb = (p.h - p.h // p.d + 7) // 8
    lb = (p.h // p.d + 7) // 8
    md = digest[:ka]
    idx_tree = int.from_bytes(digest[ka:ka + tb], "big") & ((1 << (p.h - p.h // p.d)) - 1)
    idx_leaf = int.from_bytes(digest[ka + tb:ka + tb + lb], "big") & ((1 << (p.h // p.d)) - 1)
    return md, idx_tree, idx_leaf


def slh_verify_internal(name, pk, m, sig):
    """FIPS 205 Algorithm 20 (slh_verify_internal)."""
    p = SlhParams(name)
    n = p.n
    if len(sig) != p.sig_bytes or len(pk) != p.pk_bytes:
        return False
    seed, root = pk[:n], pk[n:]
    r = sig[:n]
    fors_len = p.k * (1 + p.a) * n
    sig_f = sig[n:n + fors_len]
    sig_ht = sig[n + fors_len:]
    md, idx_tree, idx_leaf = _slh_digest_split(p, p.H_msg(r, seed, root, m))
    a = bytearray(32)
    _sa_set(a, 4, 12, idx_tree)
    _sa_type(a, _FORS_TREE)
    _sa_set(a, 20, 4, idx_leaf)
    pk_fors = _slh_fors_pk_from_sig(p, sig_f, md, seed, a)
    return _slh_ht_verify(p, pk_fors, sig_ht, seed, idx_tree, idx_leaf, root)


def slh_verify(name, pk, msg, sig, ctx=b""):
    """FIPS 205 Algorithm 24 (slh_verify, pure mode): M' = 0x00 || |ctx| || ctx || M."""
    if len(ctx) > 255:
        return False
    return slh_verify_internal(name, pk, bytes([0, len(ctx)]) + ctx + msg, sig)


# ------------------------------------------------------------------ ML-DSA (FIPS 204)
Q = 8380417
# name -> (k, l, eta, tau, lambda, gamma1, gamma2, omega)
MLDSA_PARAMS = {
    "ML-DSA-44": (4, 4, 2, 39, 128, 1 << 17, (Q - 1) // 88, 80),
    "ML-DSA-65": (6, 5, 4, 49, 192, 1 << 19, (Q - 1) // 32, 55),
    "ML-DSA-87": (8, 7, 2, 60, 256, 1 << 19, (Q - 1) // 32, 75),
}


def _bitrev8(x):
    return int("{:08b}".format(x)[::-1], 2)


_ZETAS = [pow(1753, _bitrev8(i), Q) for i in range(256)]
_N256_INV = 8347681          # 256^-1 mod q


def _ntt(w):
    w = list(w)
    m = 0
    ln = 128
    while ln >= 1:
        start = 0
        while start < 256:
            m += 1
            z = _ZETAS[m]
            for j in range(start, start + ln):
                t = (z * w[j + ln]) % Q
                w[j + ln] = (w[j] - t) % Q
                w[j] = (w[j] + t) % Q
            start += 2 * ln
        ln //= 2
    return w


def _intt(w):
    w = list(w)
    m = 256
    ln = 1
    while ln < 256:
        start = 0
        while start < 256:
            m -= 1
            z = Q - _ZETAS[m]
            for j in range(start, start + ln):
                t = w[j]
                w[j] = (t + w[j + ln]) % Q
                w[j + ln] = (z * (t - w[j + ln])) % Q
            start += 2 * ln
        ln *= 2
    return [(x * _N256_INV) % Q for x in w]


def _unpack(buf, bits):
    """256 little-endian bit-packed coefficients of `bits` bits each."""
    v = int.from_bytes(buf, "little")
    mask = (1 << bits) - 1
    return [(v >> (bits * i)) & mask for i in range(256)]


def _pack(coeffs, bits):
    v = 0
    for i, c in enumerate(coeffs):
        v |= c << (bits * i)
    return v.to_bytes(32 * bits, "little")


def _rej_ntt_poly(seed):
    outlen = 840
    while True:
        buf = shake128(seed, outlen)
        out = []
        for i in range(0, len(buf) - 2, 3):
            z = buf[i] | (buf[i + 1] << 8) | ((buf[i + 2] & 0x7F) << 16)
            if z < Q:
                out.append(z)
                if len(out) == 256:
                    return out
        outlen += 168


def _sample_in_ball(rho, tau):
    outlen = 8 + 272
    while True:
        buf = shake256(rho, outlen)
        signs = int.from_bytes(buf[:8], "little")
        c = [0] * 256
        pos = 8
        ok = True
        for i in range(256 - tau, 256):
            while True:
                if pos >= len(buf):
                    ok = False
                    break
                j = buf[pos]
                pos += 1
                if j <= i:
                    break
            if not ok:
                break
            c[i] = c[j]
            c[j] = Q - 1 if (signs >> (i + tau - 256)) & 1 else 1
        if ok:
            return c
        outlen += 136


def _decompose(r, g2):
    r = r % Q
    r0 = r % (2 * g2)
    if r0 > g2:
        r0 -= 2 * g2
    if r - r0 == Q - 1:
        return 0, r0 - 1
    return (r - r0) // (2 * g2), r0


def _use_hint(h, r, g2):
    m = (Q - 1) // (2 * g2)
    r1, r0 = _decompose(r, g2)
    if h:
        return (r1 + 1) % m if r0 > 0 else (r1 - 1) % m
    return r1


def _hint_unpack(y, k, omega):
    h = [[0] * 256 for _ in range(k)]
    idx = 0
    for i in range(k):
        end = y[omega + i]
        if end < idx or end > omega:
            return None
        first = idx
        while idx < end:
            if idx > first and y[idx - 1] >= y[idx]:
                return None
            h[i][y[idx]] = 1
            idx += 1
    for i in range(idx, omega):
        if y[i] != 0:
            return None
    return h


def mldsa_sizes(name):
    k, l, eta, tau, lam, g1, g2, omega = MLDSA_PARAMS[name]
    zbits = 1 + (g1 - 1).bit_length()
    return {"pk": 32 + 320 * k, "sig": lam // 4 + l * 32 * zbits + omega + k}


def mldsa_verify_internal(name, pk, m, sig, mu=None):
    """FIPS 204 Algorithm 8 (ML-DSA.Verify_internal). If mu is given (external-mu mode), m is unused."""
    k, l, eta, tau, lam, g1, g2, omega = MLDSA_PARAMS[name]
    beta = tau * eta
    sz = mldsa_sizes(name)
    if len(pk) != sz["pk"] or len(sig) != sz["sig"]:
        return False
    rho = pk[:32]
    t1 = [_unpack(pk[32 + 320 * i:32 + 320 * (i + 1)], 10) for i in range(k)]
    cl = lam // 4
    c_tilde = sig[:cl]
    zbits = 1 + (g1 - 1).bit_length()
    zlen = 32 * zbits
    z = []
    for i in range(l):
        raw = _unpack(sig[cl + i * zlen:cl + (i + 1) * zlen], zbits)
        z.append([g1 - x for x in raw])                  # BitUnpack(., gamma1 - 1, gamma1)
    h = _hint_unpack(sig[cl + l * zlen:], k, omega)
    if h is None:
        return False
    bound = g1 - beta
    for poly in z:
        for x in poly:
            if x >= bound or -x >= bound:
                return False
    if mu is None:
        tr = shake256(pk, 64)
        mu = shake256(tr + m, 64)
    c_hat = _ntt(_sample_in_ball(c_tilde, tau))
    z_hat = [_ntt([x % Q for x in poly]) for poly in z]
    w1 = []
    for r in range(k):
        acc = [0] * 256
        for s in range(l):
            a_rs = _rej_ntt_poly(rho + bytes([s, r]))
            zs = z_hat[s]
            for i in range(256):
                acc[i] += a_rs[i] * zs[i]
        t1_hat = _ntt([(x << 13) % Q for x in t1[r]])
        acc = [(acc[i] - c_hat[i] * t1_hat[i]) % Q for i in range(256)]
        w = _intt(acc)
        hr = h[r]
        w1.append([_use_hint(hr[i], w[i], g2) for i in range(256)])
    wbits = (((Q - 1) // (2 * g2)) - 1).bit_length()
    w1_enc = b"".join(_pack(poly, wbits) for poly in w1)
    return shake256(mu + w1_enc, cl) == c_tilde


def mldsa_verify(name, pk, msg, sig, ctx=b""):
    """FIPS 204 Algorithm 3 (ML-DSA.Verify, pure mode): M' = 0x00 || |ctx| || ctx || M."""
    if len(ctx) > 255:
        return False
    return mldsa_verify_internal(name, pk, bytes([0, len(ctx)]) + ctx + msg, sig)


# ------------------------------------------------------------------ secp256k1 ECDSA recovery (classical baseline)
_P = 2 ** 256 - 2 ** 32 - 977
_N = 0xFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFEBAAEDCE6AF48A03BBFD25E8CD0364141
_G = (0x79BE667EF9DCBBAC55A06295CE870B07029BFCDB2DCE28D959F2815B16F81798,
      0x483ADA7726A3C4655DA4FBFC0E1108A8FD17B448A68554199C47D08FFB10D4B8)


def _jdouble(P):
    X, Y, Z = P
    if Y == 0 or Z == 0:
        return (0, 1, 0)
    S = 4 * X * Y * Y % _P
    M = 3 * X * X % _P
    X3 = (M * M - 2 * S) % _P
    Y3 = (M * (S - X3) - 8 * pow(Y, 4, _P)) % _P
    return (X3, Y3, 2 * Y * Z % _P)


def _jadd(P, R):
    if P[2] == 0:
        return R
    if R[2] == 0:
        return P
    X1, Y1, Z1 = P
    X2, Y2, Z2 = R
    Z1s, Z2s = Z1 * Z1 % _P, Z2 * Z2 % _P
    U1, U2 = X1 * Z2s % _P, X2 * Z1s % _P
    S1, S2 = Y1 * Z2s * Z2 % _P, Y2 * Z1s * Z1 % _P
    if U1 == U2:
        return _jdouble(P) if S1 == S2 else (0, 1, 0)
    H = (U2 - U1) % _P
    Rr = (S2 - S1) % _P
    H2 = H * H % _P
    H3 = H * H2 % _P
    U1H2 = U1 * H2 % _P
    X3 = (Rr * Rr - H3 - 2 * U1H2) % _P
    Y3 = (Rr * (U1H2 - X3) - S1 * H3) % _P
    return (X3, Y3, H * Z1 * Z2 % _P)


def _jmul2(a, P, b, R):
    """a*P + b*R (Shamir's trick), Jacobian in, Jacobian out."""
    PR = _jadd(P, R)
    acc = (0, 1, 0)
    for i in range(max(a.bit_length(), b.bit_length()) - 1, -1, -1):
        acc = _jdouble(acc)
        ba, bb = (a >> i) & 1, (b >> i) & 1
        if ba and bb:
            acc = _jadd(acc, PR)
        elif ba:
            acc = _jadd(acc, P)
        elif bb:
            acc = _jadd(acc, R)
    return acc


def _affine(P):
    if P[2] == 0:
        return None
    zi = pow(P[2], -1, _P)
    zi2 = zi * zi % _P
    return (P[0] * zi2 % _P, P[1] * zi2 * zi % _P)


def ecrecover(msg_hash, sig):
    """Ethereum-style ecrecover: 32-byte hash, 65-byte r||s||v (v in {0,1,27,28}).
    Returns the 20-byte address, or None for an invalid signature."""
    if len(msg_hash) != 32 or len(sig) != 65:
        return None
    r = int.from_bytes(sig[:32], "big")
    s = int.from_bytes(sig[32:64], "big")
    v = sig[64]
    if v >= 27:
        v -= 27
    if v not in (0, 1) or not (0 < r < _N) or not (0 < s < _N):
        return None
    y2 = (pow(r, 3, _P) + 7) % _P
    y = pow(y2, (_P + 1) // 4, _P)
    if y * y % _P != y2:
        return None
    if y & 1 != v:
        y = _P - y
    e = int.from_bytes(msg_hash, "big")
    rinv = pow(r, -1, _N)
    u1 = (-e * rinv) % _N
    u2 = (s * rinv) % _N
    Qp = _affine(_jmul2(u1, (_G[0], _G[1], 1), u2, (r, y, 1)))
    if Qp is None:
        return None
    return keccak256(Qp[0].to_bytes(32, "big") + Qp[1].to_bytes(32, "big"))[12:]


def ecdsa_verify_address(addr, msg_hash, sig):
    got = ecrecover(msg_hash, sig)
    return got is not None and got == bytes(addr)


# ------------------------------------------------------------------ dispatch
SCHEMES = ("ecdsa-k1", "lamport", "wots", "xmss", "slh", "mldsa")


def verify(scheme, param, pk, msg, sig, ctx=b""):
    """One entry point used by the contract. Returns bool.
    param: the SLH-DSA or ML-DSA parameter set name ("" for the others; XMSS and WOTS+ read
    their parameter set from the OID in the public key). ctx: FIPS 204/205 context string
    (SLH-DSA and ML-DSA only). For "ecdsa-k1", pk is the 20-byte address and msg the 32-byte hash."""
    if scheme == "ecdsa-k1":
        return ecdsa_verify_address(pk, msg, sig)
    if scheme == "lamport":
        return lamport_verify(pk, msg, sig)
    if scheme == "xmss":
        return xmss_verify(pk, msg, sig)
    if scheme == "wots":
        return wots_verify(pk, msg, sig)
    if scheme == "slh":
        return param in SLH_NAMES and slh_verify(param, pk, msg, sig, ctx)
    if scheme == "mldsa":
        return param in MLDSA_PARAMS and mldsa_verify(param, pk, msg, sig, ctx)
    return False


def wots_verify(pk, msg, sig):
    """Standalone WOTS+ one-time signature built from the XMSS (RFC 8391) primitives.
    pk = OID(4) || SEED(n) || root(n), where root is the L-tree root of the WOTS+ public key
    (OTS address 0, L-tree address 0), so the public key is as small as an XMSS one.
    The signed digest is M' = H_msg(KEY = SEED || root || 0^n, msg); sig = len * n bytes."""
    if len(pk) < 4:
        return False
    oid = int.from_bytes(pk[:4], "big")
    if oid not in XMSS_OIDS:
        return False
    p = XmssParams(oid)
    n = p.n
    if len(pk) != 4 + 2 * n or len(sig) != p.len * n:
        return False
    seed, root = pk[4:4 + n], pk[4 + n:]
    mp = p.hash(2, seed + root + bytes(n), msg)
    a = bytearray(32)
    pk_ots = wots_pk_from_sig(p, sig, mp, seed, a)
    a = bytearray(32)
    _xadrs_set_type(a, 1)
    return _x_ltree(p, pk_ots, seed, a) == root
# --- END pqv ---


# ------------------------------------------------------------------ the contract
MAX_REPS = 16
MAX_HASHES = 200000


class PqVerify(gl.Contract):
    """Post-quantum signature verification inside an Intelligent Contract, for cost measurement.

    verify(scheme, param, pk, msg, sig, ctx, reps) runs the verifier `reps` times on the same input
    (so per-verification execution time can be separated from the fixed cost of a transaction)
    and records the outcome. All verification is deterministic code: no web, no LLM."""

    calls: u256
    accepted: u256
    rejected: u256
    last_scheme: str
    last_ok: bool

    def __init__(self):
        self.calls = u256(0)
        self.accepted = u256(0)
        self.rejected = u256(0)
        self.last_scheme = ""
        self.last_ok = False

    @gl.public.write
    def noop(self) -> bool:
        self.calls = u256(int(self.calls) + 1)
        return True

    @gl.public.write
    def verify(self, scheme: str, param: str, pk: bytes, msg: bytes, sig: bytes, ctx: bytes, reps: int) -> bool:
        if scheme not in SCHEMES:
            raise gl.vm.UserError("[EXPECTED] unknown scheme")
        r = int(reps)
        if r < 1 or r > MAX_REPS:
            raise gl.vm.UserError("[EXPECTED] reps must be 1-16")
        ok = True
        for _ in range(r):
            ok = verify(scheme, param, bytes(pk), bytes(msg), bytes(sig), bytes(ctx)) and ok
        self.calls = u256(int(self.calls) + 1)
        if ok:
            self.accepted = u256(int(self.accepted) + 1)
        else:
            self.rejected = u256(int(self.rejected) + 1)
        self.last_scheme = scheme + ":" + param
        self.last_ok = ok
        return ok

    @gl.public.write
    def hash_loop(self, kind: str, n: int) -> int:
        """n hash calls on 64-byte inputs: calibrates the cost of one hash call in GenVM."""
        k = int(n)
        if k < 1 or k > MAX_HASHES:
            raise gl.vm.UserError("[EXPECTED] n must be 1-200000")
        x = bytes(64)
        for _ in range(k):
            if kind == "sha256":
                x = sha256(x) + x[:32]
            elif kind == "shake256":
                x = shake256(x, 64)
            else:
                raise gl.vm.UserError("[EXPECTED] kind must be sha256 or shake256")
        self.calls = u256(int(self.calls) + 1)
        return x[0]

    @gl.public.view
    def check(self, scheme: str, param: str, pk: bytes, msg: bytes, sig: bytes, ctx: bytes) -> dict:
        """Free (no transaction): the verdict and the number of hash calls it took."""
        reset_counter()
        ok = verify(scheme, param, bytes(pk), bytes(msg), bytes(sig), bytes(ctx))
        return {"ok": ok, "hash_calls": COUNTER[0], "keccak_permutations": COUNTER[1]}

    @gl.public.view
    def caps(self) -> dict:
        return {"shake": shake_backend(), "hashlib": sorted(hashlib.algorithms_available)}

    @gl.public.view
    def stats(self) -> dict:
        return {"calls": int(self.calls), "accepted": int(self.accepted), "rejected": int(self.rejected),
                "last": self.last_scheme, "last_ok": self.last_ok}
