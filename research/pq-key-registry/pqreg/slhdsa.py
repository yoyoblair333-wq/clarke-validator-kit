# ===================== pqreg.slhdsa (MIT) - begin =====================
# SLH-DSA signature VERIFICATION, FIPS 205 (August 2024), Algorithms 24 (external, pure) and 20.
# All twelve parameter sets (SHA2 and SHAKE). Standard library only (hashlib).
# Verification only: signing for the demo uses an independent package (slh-dsa) on the CLI side.
import hashlib

# name: (n, h, d, h_prime, a, k, lg_w, m)
SLH_PARAMS = {
    "SLH-DSA-SHA2-128s": (16, 63, 7, 9, 12, 14, 4, 30),
    "SLH-DSA-SHAKE-128s": (16, 63, 7, 9, 12, 14, 4, 30),
    "SLH-DSA-SHA2-128f": (16, 66, 22, 3, 6, 33, 4, 34),
    "SLH-DSA-SHAKE-128f": (16, 66, 22, 3, 6, 33, 4, 34),
    "SLH-DSA-SHA2-192s": (24, 63, 7, 9, 14, 17, 4, 39),
    "SLH-DSA-SHAKE-192s": (24, 63, 7, 9, 14, 17, 4, 39),
    "SLH-DSA-SHA2-192f": (24, 66, 22, 3, 8, 33, 4, 42),
    "SLH-DSA-SHAKE-192f": (24, 66, 22, 3, 8, 33, 4, 42),
    "SLH-DSA-SHA2-256s": (32, 64, 8, 8, 14, 22, 4, 47),
    "SLH-DSA-SHAKE-256s": (32, 64, 8, 8, 14, 22, 4, 47),
    "SLH-DSA-SHA2-256f": (32, 68, 17, 4, 9, 35, 4, 49),
    "SLH-DSA-SHAKE-256f": (32, 68, 17, 4, 9, 35, 4, 49),
}
SLH_WOTS_HASH, SLH_WOTS_PK, SLH_TREE, SLH_FORS_TREE, SLH_FORS_ROOTS = 0, 1, 2, 3, 4


def _wots_len(n: int, lg_w: int):
    len1 = (8 * n) // lg_w
    len2 = ((len1 * ((1 << lg_w) - 1)).bit_length() - 1) // lg_w + 1
    return len1, len2


def slh_sizes(name: str):
    n, h, d, hp, a, k, lg_w, _ = SLH_PARAMS[name]
    len1, len2 = _wots_len(n, lg_w)
    return 2 * n, (1 + k * (1 + a) + h + d * (len1 + len2)) * n


def _base_2b(x: bytes, b: int, out_len: int) -> list:
    out = []
    i = 0
    bits = 0
    total = 0
    for _ in range(out_len):
        while bits < b:
            total = (total << 8) + x[i]
            i += 1
            bits += 8
        bits -= b
        out.append((total >> bits) & ((1 << b) - 1))
    return out


def _mgf1(hname: str, seed: bytes, length: int) -> bytes:
    out = b""
    c = 0
    while len(out) < length:
        out += hashlib.new(hname, seed + c.to_bytes(4, "big")).digest()
        c += 1
    return out[:length]


class _Ctx:
    """Tweakable hash functions for one parameter set and one PK.seed."""

    def __init__(self, name: str, pk_seed: bytes):
        self.n = SLH_PARAMS[name][0]
        self.shake = "SHAKE" in name
        self.seed = pk_seed
        if not self.shake:
            # SHA2: F and PRF always SHA-256 with a 64-byte block; H, T_l and H_msg use SHA-512
            # (128-byte block) for security categories 3 and 5 (FIPS 205 section 11.2.2).
            self.f_pre = hashlib.sha256(pk_seed + bytes(64 - self.n))
            if self.n == 16:
                self.h_pre, self.big = self.f_pre, "sha256"
            else:
                self.h_pre, self.big = hashlib.sha512(pk_seed + bytes(128 - self.n)), "sha512"

    def f(self, adrs: bytearray, m: bytes) -> bytes:
        if self.shake:
            return hashlib.shake_256(self.seed + bytes(adrs) + m).digest(self.n)
        h = self.f_pre.copy()
        h.update(_compress(adrs) + m)
        return h.digest()[:self.n]

    def h(self, adrs: bytearray, m: bytes) -> bytes:
        if self.shake:
            return hashlib.shake_256(self.seed + bytes(adrs) + m).digest(self.n)
        h = self.h_pre.copy()
        h.update(_compress(adrs) + m)
        return h.digest()[:self.n]

    def h_msg(self, r: bytes, pk_root: bytes, msg: bytes, m: int) -> bytes:
        if self.shake:
            return hashlib.shake_256(r + self.seed + pk_root + msg).digest(m)
        inner = hashlib.new(self.big, r + self.seed + pk_root + msg).digest()
        return _mgf1(self.big, r + self.seed + inner, m)


def _compress(adrs: bytearray) -> bytes:
    return bytes(adrs[3:4]) + bytes(adrs[8:16]) + bytes(adrs[19:20]) + bytes(adrs[20:32])


def _set_type_clear(adrs: bytearray, t: int):
    adrs[16:20] = t.to_bytes(4, "big")
    adrs[20:32] = bytes(12)


def _set(adrs: bytearray, off: int, v: int):
    adrs[off:off + 4] = v.to_bytes(4, "big")


def _get(adrs: bytearray, off: int) -> int:
    return int.from_bytes(adrs[off:off + 4], "big")


def _wots_pk_from_sig(ctx, sig: bytes, msg: bytes, adrs: bytearray, lg_w: int) -> bytes:
    n = ctx.n
    w = 1 << lg_w
    len1, len2 = _wots_len(n, lg_w)
    digits = _base_2b(msg, lg_w, len1)
    csum = 0
    for v in digits:
        csum += w - 1 - v
    csum <<= (8 - ((len2 * lg_w) % 8)) % 8
    digits += _base_2b(csum.to_bytes((len2 * lg_w + 7) // 8, "big"), lg_w, len2)
    tmp = []
    for i in range(len1 + len2):
        _set(adrs, 24, i)
        x = sig[i * n:(i + 1) * n]
        for j in range(digits[i], w - 1):
            _set(adrs, 28, j)
            x = ctx.f(adrs, x)
        tmp.append(x)
    pk_adrs = bytearray(adrs)
    kp = _get(adrs, 20)
    _set_type_clear(pk_adrs, SLH_WOTS_PK)
    _set(pk_adrs, 20, kp)
    return ctx.h(pk_adrs, b"".join(tmp))


def _xmss_pk_from_sig(ctx, idx: int, sig: bytes, msg: bytes, adrs: bytearray, hp: int, lg_w: int):
    n = ctx.n
    len1, len2 = _wots_len(n, lg_w)
    wlen = (len1 + len2) * n
    _set_type_clear(adrs, SLH_WOTS_HASH)
    _set(adrs, 20, idx)
    node = _wots_pk_from_sig(ctx, sig[:wlen], msg, adrs, lg_w)
    auth = sig[wlen:]
    _set_type_clear(adrs, SLH_TREE)
    _set(adrs, 28, idx)
    for k in range(hp):
        _set(adrs, 24, k + 1)
        sib = auth[k * n:(k + 1) * n]
        if (idx >> k) & 1 == 0:
            _set(adrs, 28, _get(adrs, 28) // 2)
            node = ctx.h(adrs, node + sib)
        else:
            _set(adrs, 28, (_get(adrs, 28) - 1) // 2)
            node = ctx.h(adrs, sib + node)
    return node


def _set_tree(adrs: bytearray, tree: int):
    adrs[4:16] = tree.to_bytes(12, "big")


def slh_verify_internal(name: str, pk: bytes, msg: bytes, sig: bytes) -> bool:
    """FIPS 205 Algorithm 20, slh_verify_internal. False on any malformed input."""
    if name not in SLH_PARAMS:
        return False
    n, h, d, hp, a, k, lg_w, m = SLH_PARAMS[name]
    pk_len, sig_len = slh_sizes(name)
    if len(pk) != pk_len or len(sig) != sig_len:
        return False
    pk_seed, pk_root = pk[:n], pk[n:]
    ctx = _Ctx(name, pk_seed)
    r = sig[:n]
    fors_len = k * (1 + a) * n
    sig_fors = sig[n:n + fors_len]
    sig_ht = sig[n + fors_len:]
    digest = ctx.h_msg(r, pk_root, msg, m)
    md_len = (k * a + 7) // 8
    tree_bits = h - h // d
    tree_len = (tree_bits + 7) // 8
    leaf_bits = h // d
    leaf_len = (leaf_bits + 7) // 8
    md = digest[:md_len]
    idx_tree = int.from_bytes(digest[md_len:md_len + tree_len], "big") % (1 << tree_bits)
    idx_leaf = int.from_bytes(digest[md_len + tree_len:md_len + tree_len + leaf_len], "big") % (1 << leaf_bits)
    # FORS public key from signature (Algorithm 17)
    adrs = bytearray(32)
    _set_tree(adrs, idx_tree)
    _set_type_clear(adrs, SLH_FORS_TREE)
    _set(adrs, 20, idx_leaf)
    indices = _base_2b(md, a, k)
    roots = []
    for i in range(k):
        off = i * (a + 1) * n
        _set(adrs, 24, 0)
        _set(adrs, 28, (i << a) + indices[i])
        node = ctx.f(adrs, sig_fors[off:off + n])
        for j in range(a):
            sib = sig_fors[off + (j + 1) * n:off + (j + 2) * n]
            _set(adrs, 24, j + 1)
            if (indices[i] >> j) & 1 == 0:
                _set(adrs, 28, _get(adrs, 28) // 2)
                node = ctx.h(adrs, node + sib)
            else:
                _set(adrs, 28, (_get(adrs, 28) - 1) // 2)
                node = ctx.h(adrs, sib + node)
        roots.append(node)
    roots_adrs = bytearray(adrs)
    _set_type_clear(roots_adrs, SLH_FORS_ROOTS)
    _set(roots_adrs, 20, idx_leaf)
    node = ctx.h(roots_adrs, b"".join(roots))
    # Hypertree verification (Algorithm 13)
    len1, len2 = _wots_len(n, lg_w)
    xlen = (hp + len1 + len2) * n
    adrs = bytearray(32)
    _set_tree(adrs, idx_tree)
    node = _xmss_pk_from_sig(ctx, idx_leaf, sig_ht[:xlen], node, adrs, hp, lg_w)
    for j in range(1, d):
        idx_leaf = idx_tree % (1 << hp)
        idx_tree >>= hp
        adrs = bytearray(32)
        _set(adrs, 0, j)
        _set_tree(adrs, idx_tree)
        node = _xmss_pk_from_sig(ctx, idx_leaf, sig_ht[j * xlen:(j + 1) * xlen], node, adrs, hp, lg_w)
    return node == pk_root


def slh_verify(name: str, pk: bytes, msg: bytes, sig: bytes, ctx: bytes = b"") -> bool:
    """FIPS 205 Algorithm 24, slh_verify (pure, with context string)."""
    if len(ctx) > 255:
        return False
    return slh_verify_internal(name, pk, bytes([0, len(ctx)]) + ctx + msg, sig)
# ===================== pqreg.slhdsa (MIT) - end =====================
