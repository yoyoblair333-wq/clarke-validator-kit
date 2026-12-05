"""LMS / HSS hash-based signatures (RFC 8554, NIST SP 800-208, RFC 9858 typecodes).

Standard library only (hashlib). Written from the RFC 8554 text and the parameter
tables of SP 800-208 / the IANA registry; tested against RFC 8554 Appendix F test
cases 1 and 2 and NIST ACVP LMS keyGen / sigGen / sigVer sample vectors
(tests/test_lms_vectors.py).

Supported: every SHA-256 (M32, M24 = SHA-256/192) and SHAKE256 (M32, M24) LMS and
LM-OTS typecode. HSS: verification of any depth (needed for the RFC vectors).

This is research code. It is not constant-time and it is not a validated
cryptographic module: SP 800-208 requires key generation and signing in a
FIPS 140 Level 3 hardware module for approved use. Verification has no secret
inputs, so it is the part this study relies on.
"""
from __future__ import annotations

import hashlib
import json
import os
from dataclasses import dataclass

D_PBLC = b"\x80\x80"
D_MESG = b"\x81\x81"
D_LEAF = b"\x82\x82"
D_INTR = b"\x83\x83"


def u32(x: int) -> bytes:
    return x.to_bytes(4, "big")


def u16(x: int) -> bytes:
    return x.to_bytes(2, "big")


def u8(x: int) -> bytes:
    return x.to_bytes(1, "big")


def _hash_fn(family: str, n: int):
    if family == "sha256":
        if n == 32:
            return lambda b: hashlib.sha256(b).digest()
        return lambda b: hashlib.sha256(b).digest()[:n]
    if family == "shake256":
        return lambda b: hashlib.shake_256(b).digest(n)
    raise ValueError(family)


@dataclass(frozen=True)
class OtsParams:
    typecode: int
    name: str
    family: str
    n: int
    w: int
    p: int
    ls: int

    @property
    def sig_len(self) -> int:
        return 4 + self.n + self.p * self.n


@dataclass(frozen=True)
class LmsParams:
    typecode: int
    name: str
    family: str
    m: int
    h: int


def _ots_p_ls(n: int, w: int) -> tuple[int, int]:
    """RFC 8554 Appendix B."""
    u = -(-8 * n // w)
    v = -(-(((2 ** w - 1) * u).bit_length()) // w)
    return u + v, 16 - v * w


def _build_tables():
    ots, lms = {}, {}
    code = 1
    for fam, n, tag in (("sha256", 32, "SHA256_N32"), ("sha256", 24, "SHA256_N24"),
                        ("shake256", 32, "SHAKE_N32"), ("shake256", 24, "SHAKE_N24")):
        for w in (1, 2, 4, 8):
            p, ls = _ots_p_ls(n, w)
            ots[code] = OtsParams(code, f"LMOTS_{tag}_W{w}", fam, n, w, p, ls)
            code += 1
    code = 5
    for fam, m, tag in (("sha256", 32, "SHA256_M32"), ("sha256", 24, "SHA256_M24"),
                        ("shake256", 32, "SHAKE_M32"), ("shake256", 24, "SHAKE_M24")):
        for h in (5, 10, 15, 20, 25):
            lms[code] = LmsParams(code, f"LMS_{tag}_H{h}", fam, m, h)
            code += 1
    return ots, lms


OTS, LMS = _build_tables()
OTS_BY_NAME = {v.name: v for v in OTS.values()}
LMS_BY_NAME = {v.name: v for v in LMS.values()}


def lms_sig_len(lp: LmsParams, op: OtsParams) -> int:
    return 4 + op.sig_len + 4 + lp.h * lp.m


def lms_pub_len(lp: LmsParams) -> int:
    return 4 + 4 + 16 + lp.m


# ---------------------------------------------------------------- LM-OTS

def coef(s: bytes, i: int, w: int) -> int:
    return (2 ** w - 1) & (s[(i * w) // 8] >> (8 - (w * (i % (8 // w)) + w)))


def checksum(q_hash: bytes, op: OtsParams) -> int:
    total = 0
    u = -(-8 * op.n // op.w)
    for i in range(u):
        total += (2 ** op.w - 1) - coef(q_hash, i, op.w)
    return (total << op.ls) & 0xFFFF


def _digits(I: bytes, q: int, C: bytes, msg: bytes, op: OtsParams) -> list[int]:
    H = _hash_fn(op.family, op.n)
    Q = H(I + u32(q) + D_MESG + C + msg)
    qc = Q + u16(checksum(Q, op))
    return [coef(qc, i, op.w) for i in range(op.p)]


def ots_candidate_key(I: bytes, q: int, sig: bytes, msg: bytes, otstype: int) -> bytes:
    """Algorithm 4b: compute the candidate OTS public-key hash Kc from a signature."""
    if len(sig) < 4 or int.from_bytes(sig[:4], "big") != otstype:
        raise ValueError("ots typecode mismatch")
    op = OTS[otstype]
    if len(sig) != op.sig_len:
        raise ValueError("ots signature length")
    H = _hash_fn(op.family, op.n)
    n = op.n
    C = sig[4:4 + n]
    a = _digits(I, q, C, msg, op)
    top = 2 ** op.w - 1
    pre = I + u32(q)
    z = []
    for i in range(op.p):
        tmp = sig[4 + n + i * n: 4 + n + (i + 1) * n]
        pi = pre + u16(i)
        for j in range(a[i], top):
            tmp = H(pi + u8(j) + tmp)
        z.append(tmp)
    return H(pre + D_PBLC + b"".join(z))


def ots_private(I: bytes, q: int, seed: bytes, op: OtsParams) -> list[bytes]:
    """RFC 8554 Appendix A / SP 800-208 pseudorandom key generation."""
    H = _hash_fn(op.family, op.n)
    pre = I + u32(q)
    return [H(pre + u16(i) + b"\xff" + seed) for i in range(op.p)]


def ots_public_hash(I: bytes, q: int, seed: bytes, op: OtsParams) -> bytes:
    H = _hash_fn(op.family, op.n)
    pre = I + u32(q)
    top = 2 ** op.w - 1
    out = []
    for i, x in enumerate(ots_private(I, q, seed, op)):
        tmp = x
        pi = pre + u16(i)
        for j in range(top):
            tmp = H(pi + u8(j) + tmp)
        out.append(tmp)
    return H(pre + D_PBLC + b"".join(out))


def ots_sign(I: bytes, q: int, seed: bytes, op: OtsParams, msg: bytes, C: bytes) -> bytes:
    H = _hash_fn(op.family, op.n)
    a = _digits(I, q, C, msg, op)
    pre = I + u32(q)
    ys = []
    for i, x in enumerate(ots_private(I, q, seed, op)):
        tmp = x
        pi = pre + u16(i)
        for j in range(a[i]):
            tmp = H(pi + u8(j) + tmp)
        ys.append(tmp)
    return u32(op.typecode) + C + b"".join(ys)


# ---------------------------------------------------------------- LMS

def parse_lms_pub(pub: bytes) -> tuple[LmsParams, OtsParams, bytes, bytes]:
    if len(pub) < 8:
        raise ValueError("short public key")
    lt, ot = int.from_bytes(pub[:4], "big"), int.from_bytes(pub[4:8], "big")
    if lt not in LMS or ot not in OTS:
        raise ValueError("unknown typecode")
    lp, op = LMS[lt], OTS[ot]
    if lp.family != op.family or lp.m != op.n:
        raise ValueError("lms/ots parameter mismatch")
    if len(pub) != lms_pub_len(lp):
        raise ValueError("public key length")
    return lp, op, pub[8:24], pub[24:]


def lms_verify(pub: bytes, msg: bytes, sig: bytes) -> bool:
    """Algorithm 6 / 6a. Returns False for any malformed or invalid input."""
    try:
        lp, op, I, T1 = parse_lms_pub(pub)
        if len(sig) < 8:
            return False
        q = int.from_bytes(sig[:4], "big")
        if int.from_bytes(sig[4:8], "big") != op.typecode:
            return False
        if len(sig) != lms_sig_len(lp, op):
            return False
        ots_sig = sig[4:4 + op.sig_len]
        off = 4 + op.sig_len
        if int.from_bytes(sig[off:off + 4], "big") != lp.typecode:
            return False
        if q >= 2 ** lp.h:
            return False
        path = sig[off + 4:]
        H = _hash_fn(lp.family, lp.m)
        Kc = ots_candidate_key(I, q, ots_sig, msg, op.typecode)
        node = 2 ** lp.h + q
        tmp = H(I + u32(node) + D_LEAF + Kc)
        i = 0
        while node > 1:
            sib = path[i * lp.m:(i + 1) * lp.m]
            if node & 1:
                tmp = H(I + u32(node // 2) + D_INTR + sib + tmp)
            else:
                tmp = H(I + u32(node // 2) + D_INTR + tmp + sib)
            node //= 2
            i += 1
        return tmp == T1
    except (ValueError, KeyError, IndexError):
        return False


def lms_sig_q(sig: bytes) -> int:
    return int.from_bytes(sig[:4], "big")


class LmsPrivateKey:
    """One LMS tree with SP 800-208 style pseudorandom key generation from (I, SEED).

    `state_path`, if given, holds the next unused leaf index q. sign() writes q+1 to it
    (fsync, atomic rename) BEFORE it returns the signature, the order SP 800-208 8.1
    asks for, so a crash can lose a leaf but never reuse one.
    """

    def __init__(self, lms_type: int, ots_type: int, I: bytes, seed: bytes,
                 q: int = 0, state_path: str | None = None):
        self.lp, self.op = LMS[lms_type], OTS[ots_type]
        if self.lp.family != self.op.family or self.lp.m != self.op.n:
            raise ValueError("lms/ots parameter mismatch")
        if len(I) != 16 or len(seed) != self.lp.m:
            raise ValueError("I must be 16 bytes and SEED m bytes")
        self.I, self.seed, self.q = I, seed, q
        self.state_path = state_path
        if state_path and os.path.exists(state_path):
            self.q = max(self.q, json.load(open(state_path))["next_q"])
        self._tree: list[bytes] | None = None

    @classmethod
    def generate(cls, lms_type: int, ots_type: int, **kw):
        lp = LMS[lms_type]
        return cls(lms_type, ots_type, os.urandom(16), os.urandom(lp.m), **kw)

    def _build(self):
        if self._tree is not None:
            return
        lp, op, I = self.lp, self.op, self.I
        H = _hash_fn(lp.family, lp.m)
        leaves = 2 ** lp.h
        T: list[bytes] = [b""] * (2 * leaves)
        for qq in range(leaves):
            k = ots_public_hash(I, qq, self.seed, op)
            T[leaves + qq] = H(I + u32(leaves + qq) + D_LEAF + k)
        for r in range(leaves - 1, 0, -1):
            T[r] = H(I + u32(r) + D_INTR + T[2 * r] + T[2 * r + 1])
        self._tree = T

    def public_key(self) -> bytes:
        self._build()
        return u32(self.lp.typecode) + u32(self.op.typecode) + self.I + self._tree[1]

    @property
    def remaining(self) -> int:
        return 2 ** self.lp.h - self.q

    def _persist(self, next_q: int):
        if not self.state_path:
            return
        tmp = self.state_path + ".tmp"
        os.makedirs(os.path.dirname(os.path.abspath(tmp)), exist_ok=True)
        with open(tmp, "w") as f:
            json.dump({"next_q": next_q}, f)
            f.flush()
            os.fsync(f.fileno())
        os.replace(tmp, self.state_path)

    def randomizer(self, q: int) -> bytes:
        """C for leaf q: a PRF of the secret SEED (index 0xFFFD, outside the OTS key range).
        Unpredictable to anyone without SEED, and unique per leaf."""
        H = _hash_fn(self.lp.family, self.lp.m)
        return H(self.I + u32(q) + u16(0xFFFD) + b"\xff" + self.seed)

    def sign(self, msg: bytes) -> bytes:
        self._build()
        lp = self.lp
        q = self.q
        if q >= 2 ** lp.h:
            raise RuntimeError("LMS key exhausted")
        self.q = q + 1
        self._persist(self.q)                      # state first, signature second
        ots = ots_sign(self.I, q, self.seed, self.op, msg, self.randomizer(q))
        node = 2 ** lp.h + q
        path = []
        while node > 1:
            path.append(self._tree[node ^ 1])
            node //= 2
        return u32(q) + ots + u32(lp.typecode) + b"".join(path)


# ---------------------------------------------------------------- HSS (verify)

def _lms_sig_len_at(buf: bytes, off: int) -> int:
    ot = int.from_bytes(buf[off + 4:off + 8], "big")
    op = OTS[ot]
    lt = int.from_bytes(buf[off + 4 + op.sig_len:off + 8 + op.sig_len], "big")
    return lms_sig_len(LMS[lt], op)


def hss_verify(pub: bytes, msg: bytes, sig: bytes) -> bool:
    try:
        L = int.from_bytes(pub[:4], "big")
        key = pub[4:]
        nspk = int.from_bytes(sig[:4], "big")
        if nspk + 1 != L:
            return False
        off = 4
        for _ in range(nspk):
            sl = _lms_sig_len_at(sig, off)
            s = sig[off:off + sl]
            off += sl
            lt = int.from_bytes(sig[off:off + 4], "big")
            pl = lms_pub_len(LMS[lt])
            nxt = sig[off:off + pl]
            off += pl
            if not lms_verify(key, nxt, s):
                return False
            key = nxt
        last = sig[off:]
        return lms_verify(key, msg, last)
    except (ValueError, KeyError, IndexError):
        return False
