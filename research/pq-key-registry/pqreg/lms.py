# ===================== pqreg.lms (MIT) - begin =====================
# LMS / LM-OTS hash-based signatures, RFC 8554 with the SHA-256/192 sets of NIST SP 800-208.
# Standard library only (hashlib). Verification is vendored into the GenVM contract unchanged;
# key generation and signing are used by the validator-side CLI only.
#
# STATEFUL: an LMS private key may sign at most once per leaf index q. Signing two different
# messages with the same q leaks enough one-time-key material to forge. Callers must go through
# pqreg.state.StatefulSigner, which reserves q on disk before signing. lms_sign_at() is the raw
# primitive and does no bookkeeping.
import hashlib

D_PBLC = b"\x80\x80"
D_MESG = b"\x81\x81"
D_LEAF = b"\x82\x82"
D_INTR = b"\x83\x83"

# LM-OTS typecodes: RFC 8554 Table 1 (n = 32) and SP 800-208 Table 4 (n = 24, SHA-256/192).
LMOTS_TYPES = {
    1: (32, 1), 2: (32, 2), 3: (32, 4), 4: (32, 8),
    5: (24, 1), 6: (24, 2), 7: (24, 4), 8: (24, 8),
}
# LMS typecodes: RFC 8554 Table 2 (m = 32) and SP 800-208 Table 5 (m = 24).
LMS_TYPES = {
    5: (32, 5), 6: (32, 10), 7: (32, 15), 8: (32, 20), 9: (32, 25),
    10: (24, 5), 11: (24, 10), 12: (24, 15), 13: (24, 20), 14: (24, 25),
}
LMS_NAMES = {5: "LMS_SHA256_M32_H5", 6: "LMS_SHA256_M32_H10", 7: "LMS_SHA256_M32_H15",
             8: "LMS_SHA256_M32_H20", 9: "LMS_SHA256_M32_H25", 10: "LMS_SHA256_M24_H5",
             11: "LMS_SHA256_M24_H10", 12: "LMS_SHA256_M24_H15", 13: "LMS_SHA256_M24_H20",
             14: "LMS_SHA256_M24_H25"}
LMOTS_NAMES = {1: "LMOTS_SHA256_N32_W1", 2: "LMOTS_SHA256_N32_W2", 3: "LMOTS_SHA256_N32_W4",
               4: "LMOTS_SHA256_N32_W8", 5: "LMOTS_SHA256_N24_W1", 6: "LMOTS_SHA256_N24_W2",
               7: "LMOTS_SHA256_N24_W4", 8: "LMOTS_SHA256_N24_W8"}


def _u32(x: int) -> bytes:
    return int(x).to_bytes(4, "big")


def _u16(x: int) -> bytes:
    return int(x).to_bytes(2, "big")


def _h(data: bytes, n: int) -> bytes:
    return hashlib.sha256(data).digest()[:n]


def lmots_params(otstype: int):
    """(n, w, p, ls) per RFC 8554 Appendix B."""
    n, w = LMOTS_TYPES[otstype]
    u = (8 * n + w - 1) // w
    v = (((((1 << w) - 1) * u).bit_length() - 1) + 1 + w - 1) // w
    return n, w, u + v, 16 - v * w


def _coef(s: bytes, i: int, w: int) -> int:
    return ((1 << w) - 1) & (s[(i * w) // 8] >> (8 - (w * (i % (8 // w)) + w)))


def _cksm(s: bytes, n: int, w: int, ls: int) -> bytes:
    total = 0
    for i in range((n * 8) // w):
        total += (1 << w) - 1 - _coef(s, i, w)
    return _u16(total << ls)


def lms_sig_len(lmstype: int, otstype: int) -> int:
    m, h = LMS_TYPES[lmstype]
    n, _, p, _ = lmots_params(otstype)
    return 4 + (4 + n + p * n) + 4 + h * m


def lms_pub_len(lmstype: int) -> int:
    return 24 + LMS_TYPES[lmstype][0]


def lms_parse_pub(pub: bytes):
    if len(pub) < 8:
        raise ValueError("lms: public key too short")
    lmstype = int.from_bytes(pub[0:4], "big")
    otstype = int.from_bytes(pub[4:8], "big")
    if lmstype not in LMS_TYPES or otstype not in LMOTS_TYPES:
        raise ValueError("lms: unknown typecode")
    m, h = LMS_TYPES[lmstype]
    if LMOTS_TYPES[otstype][0] != m:
        raise ValueError("lms: n and m differ")
    if len(pub) != 24 + m:
        raise ValueError("lms: public key length")
    return lmstype, otstype, pub[8:24], pub[24:]


def lms_sig_index(sig: bytes) -> int:
    """Leaf index q a signature claims. Raises on a signature too short to carry one."""
    if len(sig) < 8:
        raise ValueError("lms: signature too short")
    return int.from_bytes(sig[0:4], "big")


def _lmots_candidate(otstype: int, ident: bytes, q: int, ots_sig: bytes, msg: bytes) -> bytes:
    n, w, p, ls = lmots_params(otstype)
    if len(ots_sig) != 4 + n + p * n:
        raise ValueError("lmots: signature length")
    if int.from_bytes(ots_sig[0:4], "big") != otstype:
        raise ValueError("lmots: typecode mismatch")
    c = ots_sig[4:4 + n]
    qb = _u32(q)
    big_q = _h(ident + qb + D_MESG + c + msg, n)
    qc = big_q + _cksm(big_q, n, w, ls)
    top = (1 << w) - 1
    z = []
    for i in range(p):
        a = _coef(qc, i, w)
        tmp = ots_sig[4 + n + i * n: 4 + n + (i + 1) * n]
        pre = ident + qb + _u16(i)
        for j in range(a, top):
            tmp = _h(pre + bytes([j]) + tmp, n)
        z.append(tmp)
    return _h(ident + qb + D_PBLC + b"".join(z), n)


def lms_verify(pub: bytes, msg: bytes, sig: bytes) -> bool:
    """RFC 8554 section 5.4.2. Returns False for any malformed input instead of raising."""
    try:
        lmstype, otstype, ident, root = lms_parse_pub(pub)
        m, h = LMS_TYPES[lmstype]
        n, _, p, _ = lmots_params(otstype)
        if len(sig) != lms_sig_len(lmstype, otstype):
            return False
        q = int.from_bytes(sig[0:4], "big")
        ots_sig = sig[4:4 + 4 + n + p * n]
        rest = sig[4 + 4 + n + p * n:]
        if int.from_bytes(ots_sig[0:4], "big") != otstype:
            return False
        if int.from_bytes(rest[0:4], "big") != lmstype:
            return False
        if q >= (1 << h):
            return False
        path = rest[4:]
        kc = _lmots_candidate(otstype, ident, q, ots_sig, msg)
        node = (1 << h) + q
        tmp = _h(ident + _u32(node) + D_LEAF + kc, m)
        i = 0
        while node > 1:
            sib = path[i * m:(i + 1) * m]
            if node & 1:
                tmp = _h(ident + _u32(node // 2) + D_INTR + sib + tmp, m)
            else:
                tmp = _h(ident + _u32(node // 2) + D_INTR + tmp + sib, m)
            node //= 2
            i += 1
        return tmp == root
    except (ValueError, IndexError):
        return False
# ===================== pqreg.lms (MIT) - end =====================


# ---- signing side (CLI only; NOT vendored into the contract) -------------------------------

def _lmots_x(ident: bytes, seed: bytes, q: int, i: int, n: int) -> bytes:
    """RFC 8554 Appendix A pseudorandom key derivation (used by NIST ACVP keyGen)."""
    return _h(ident + _u32(q) + _u16(i) + b"\xff" + seed, n)


def _lmots_pub(otstype: int, ident: bytes, seed: bytes, q: int) -> bytes:
    n, w, p, _ = lmots_params(otstype)
    qb = _u32(q)
    top = (1 << w) - 1
    ys = []
    for i in range(p):
        tmp = _lmots_x(ident, seed, q, i, n)
        pre = ident + qb + _u16(i)
        for j in range(top):
            tmp = _h(pre + bytes([j]) + tmp, n)
        ys.append(tmp)
    return _h(ident + qb + D_PBLC + b"".join(ys), n)


def lms_tree(lmstype: int, otstype: int, ident: bytes, seed: bytes) -> list:
    """Every node T[1..2^(h+1)-1] of the LMS Merkle tree (index 0 unused). Public data."""
    m, h = LMS_TYPES[lmstype]
    leaves = 1 << h
    t = [b""] * (2 * leaves)
    for q in range(leaves):
        r = leaves + q
        t[r] = _h(ident + _u32(r) + D_LEAF + _lmots_pub(otstype, ident, seed, q), m)
    for r in range(leaves - 1, 0, -1):
        t[r] = _h(ident + _u32(r) + D_INTR + t[2 * r] + t[2 * r + 1], m)
    return t


def lms_keygen(lmstype: int, otstype: int, ident: bytes, seed: bytes, tree=None) -> bytes:
    m, _ = LMS_TYPES[lmstype]
    if len(ident) != 16 or len(seed) != m:
        raise ValueError("lms: I must be 16 bytes and SEED m bytes")
    t = tree or lms_tree(lmstype, otstype, ident, seed)
    return _u32(lmstype) + _u32(otstype) + ident + t[1]


def lms_sign_at(lmstype: int, otstype: int, ident: bytes, seed: bytes, q: int, msg: bytes,
                c: bytes, tree: list) -> bytes:
    """Raw one-shot signature at leaf q with randomiser c. Does NOT track state."""
    m, h = LMS_TYPES[lmstype]
    n, w, p, ls = lmots_params(otstype)
    if not 0 <= q < (1 << h):
        raise ValueError("lms: leaf index out of range")
    if len(c) != n:
        raise ValueError("lms: randomiser length")
    qb = _u32(q)
    big_q = _h(ident + qb + D_MESG + c + msg, n)
    qc = big_q + _cksm(big_q, n, w, ls)
    ys = []
    for i in range(p):
        a = _coef(qc, i, w)
        tmp = _lmots_x(ident, seed, q, i, n)
        pre = ident + qb + _u16(i)
        for j in range(a):
            tmp = _h(pre + bytes([j]) + tmp, n)
        ys.append(tmp)
    ots = _u32(otstype) + c + b"".join(ys)
    node = (1 << h) + q
    path = []
    while node > 1:
        path.append(tree[node ^ 1])
        node //= 2
    return qb + ots + _u32(lmstype) + b"".join(path)
