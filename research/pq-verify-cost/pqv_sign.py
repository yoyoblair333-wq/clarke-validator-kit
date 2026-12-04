"""Signers for the offline round-trip tests and for building live-run payloads. Not used by the
contract. Standard library only. Deterministic when given seeds, so tests are reproducible.

    lamport_keygen(seed) / lamport_sign(sk, msg)
    wots_keygen(oid, sk_seed, seed) / wots_sign(oid, sk_seed, pk, msg)
    slh_keygen(name, sk_seed, sk_prf, pk_seed) / slh_sign(name, sk, msg, ctx=b"", addrnd=None)
    ecdsa_sign(priv_int, msg_hash) -> 65-byte r||s||v, ecdsa_address(priv_int)

There is no ML-DSA signer and no XMSS signer here: ML-DSA is validated against NIST ACVP
sigVer vectors, XMSS against Botan's vectors (see tests/).
"""
import hashlib
import hmac

import pqv
from pqv import (_FORS_PRF, _FORS_ROOTS, _FORS_TREE, _TREE, _WOTS_HASH, _WOTS_PK, _WOTS_PRF,
                 SlhParams, XmssParams, _sa_set, _sa_type)

# ------------------------------------------------------------------ Lamport


def lamport_keygen(seed):
    sk = [[hashlib.sha256(seed + bytes([b]) + i.to_bytes(2, "big")).digest() for i in range(256)]
          for b in (0, 1)]
    pk = b"".join(hashlib.sha256(x).digest() for b in (0, 1) for x in sk[b])
    return sk, pk


def lamport_sign(sk, msg):
    d = int.from_bytes(hashlib.sha256(msg).digest(), "big")
    return b"".join(sk[(d >> (255 - i)) & 1][i] for i in range(256))


# ------------------------------------------------------------------ WOTS+ (XMSS primitives)

def _wots_sk(p, sk_seed, seed, i):
    a = bytearray(32)
    pqv._xadrs_set_type(a, 0)
    pqv._xadrs_word(a, 5, i)
    return p.hash(4, sk_seed + seed, bytes(a))       # SP 800-208 PRF_keygen style


def wots_keygen(oid, sk_seed, seed):
    p = XmssParams(oid)
    a = bytearray(32)
    pks = []
    for i in range(p.len):
        pqv._xadrs_word(a, 5, i)
        pks.append(pqv._x_chain(p, _wots_sk(p, sk_seed, seed, i), 0, 15, seed, a))
    la = bytearray(32)
    pqv._xadrs_set_type(la, 1)
    root = pqv._x_ltree(p, pks, seed, la)
    return oid.to_bytes(4, "big") + seed + root


def wots_sign(oid, sk_seed, pk, msg):
    p = XmssParams(oid)
    n = p.n
    seed, root = pk[4:4 + n], pk[4 + n:]
    mp = p.hash(2, seed + root + bytes(n), msg)
    digits = pqv._wots_digits(p, mp)
    a = bytearray(32)
    out = []
    for i in range(p.len):
        pqv._xadrs_word(a, 5, i)
        out.append(pqv._x_chain(p, _wots_sk(p, sk_seed, seed, i), 0, digits[i], seed, a))
    return b"".join(out)


# ------------------------------------------------------------------ SLH-DSA (FIPS 205)

def _wots_pkgen(p, sk_seed, seed, a):
    ska = bytearray(a)
    _sa_type(ska, _WOTS_PRF)
    ska[20:24] = a[20:24]
    tmp = []
    for i in range(p.len):
        _sa_set(ska, 24, 4, i)
        sk = p.PRF(seed, sk_seed, ska)
        _sa_set(a, 24, 4, i)
        tmp.append(pqv._slh_chain(p, sk, 0, 15, seed, a))
    pka = bytearray(a)
    _sa_type(pka, _WOTS_PK)
    pka[20:24] = a[20:24]
    return p.H(seed, pka, b"".join(tmp))


def _wots_sign(p, m, sk_seed, seed, a):
    digits = pqv._slh_wots_digits(p, m)
    ska = bytearray(a)
    _sa_type(ska, _WOTS_PRF)
    ska[20:24] = a[20:24]
    out = []
    for i in range(p.len):
        _sa_set(ska, 24, 4, i)
        sk = p.PRF(seed, sk_seed, ska)
        _sa_set(a, 24, 4, i)
        out.append(pqv._slh_chain(p, sk, 0, digits[i], seed, a))
    return b"".join(out)


def _xmss_node(p, sk_seed, i, z, seed, a):
    if z == 0:
        _sa_type(a, _WOTS_HASH)
        _sa_set(a, 20, 4, i)
        return _wots_pkgen(p, sk_seed, seed, a)
    left = _xmss_node(p, sk_seed, 2 * i, z - 1, seed, a)
    right = _xmss_node(p, sk_seed, 2 * i + 1, z - 1, seed, a)
    _sa_type(a, _TREE)
    _sa_set(a, 24, 4, z)
    _sa_set(a, 28, 4, i)
    return p.H(seed, a, left + right)


def _xmss_sign(p, m, sk_seed, idx, seed, a):
    auth = b"".join(_xmss_node(p, sk_seed, (idx >> j) ^ 1, j, seed, a) for j in range(p.hp))
    _sa_type(a, _WOTS_HASH)
    _sa_set(a, 20, 4, idx)
    return _wots_sign(p, m, sk_seed, seed, a) + auth


def _ht_sign(p, m, sk_seed, seed, idx_tree, idx_leaf):
    a = bytearray(32)
    _sa_set(a, 4, 12, idx_tree)
    sig = _xmss_sign(p, m, sk_seed, idx_leaf, seed, a)
    out = sig
    root = pqv._slh_xmss_pk_from_sig(p, idx_leaf, sig, m, seed, a)
    for j in range(1, p.d):
        idx_leaf = idx_tree & ((1 << p.hp) - 1)
        idx_tree >>= p.hp
        _sa_set(a, 0, 4, j)
        _sa_set(a, 4, 12, idx_tree)
        sig = _xmss_sign(p, root, sk_seed, idx_leaf, seed, a)
        out += sig
        if j < p.d - 1:
            root = pqv._slh_xmss_pk_from_sig(p, idx_leaf, sig, root, seed, a)
    return out


def _fors_sk(p, sk_seed, seed, a, idx):
    ska = bytearray(a)
    _sa_type(ska, _FORS_PRF)
    ska[20:24] = a[20:24]
    _sa_set(ska, 28, 4, idx)
    return p.PRF(seed, sk_seed, ska)


def _fors_node(p, sk_seed, i, z, seed, a):
    if z == 0:
        sk = _fors_sk(p, sk_seed, seed, a, i)
        _sa_set(a, 24, 4, 0)
        _sa_set(a, 28, 4, i)
        return p.F(seed, a, sk)
    left = _fors_node(p, sk_seed, 2 * i, z - 1, seed, a)
    right = _fors_node(p, sk_seed, 2 * i + 1, z - 1, seed, a)
    _sa_set(a, 24, 4, z)
    _sa_set(a, 28, 4, i)
    return p.H(seed, a, left + right)


def _fors_sign(p, md, sk_seed, seed, a):
    idxs = pqv._base_2b(md, p.a, p.k)
    out = b""
    for i in range(p.k):
        out += _fors_sk(p, sk_seed, seed, a, (i << p.a) + idxs[i])
        for j in range(p.a):
            s = (idxs[i] >> j) ^ 1
            out += _fors_node(p, sk_seed, (i << (p.a - j)) + s, j, seed, a)
    return out


def _prf_msg(p, sk_prf, opt, m):
    if p.shake:
        return hashlib.shake_256(sk_prf + opt + m).digest(p.n)
    h = hashlib.sha512 if p.big else hashlib.sha256
    return hmac.new(sk_prf, opt + m, h).digest()[:p.n]


def slh_keygen(name, sk_seed, sk_prf, pk_seed):
    p = SlhParams(name)
    a = bytearray(32)
    _sa_set(a, 0, 4, p.d - 1)
    root = _xmss_node(p, sk_seed, 0, p.hp, pk_seed, a)
    return sk_seed + sk_prf + pk_seed + root, pk_seed + root


def slh_sign_internal(name, sk, m, addrnd=None):
    p = SlhParams(name)
    n = p.n
    sk_seed, sk_prf, seed, root = sk[:n], sk[n:2 * n], sk[2 * n:3 * n], sk[3 * n:4 * n]
    r = _prf_msg(p, sk_prf, addrnd if addrnd is not None else seed, m)
    md, idx_tree, idx_leaf = pqv._slh_digest_split(p, p.H_msg(r, seed, root, m))
    a = bytearray(32)
    _sa_set(a, 4, 12, idx_tree)
    _sa_type(a, _FORS_TREE)
    _sa_set(a, 20, 4, idx_leaf)
    sig_f = _fors_sign(p, md, sk_seed, seed, a)
    pk_fors = pqv._slh_fors_pk_from_sig(p, sig_f, md, seed, a)
    return r + sig_f + _ht_sign(p, pk_fors, sk_seed, seed, idx_tree, idx_leaf)


def slh_sign(name, sk, msg, ctx=b"", addrnd=None):
    return slh_sign_internal(name, sk, bytes([0, len(ctx)]) + ctx + msg, addrnd)


# ------------------------------------------------------------------ secp256k1 ECDSA (test signer)

def _mul_g(k):
    return pqv._affine(pqv._jmul2(k, (pqv._G[0], pqv._G[1], 1), 0, (pqv._G[0], pqv._G[1], 1)))


def ecdsa_address(priv):
    x, y = _mul_g(priv)
    return pqv.keccak256(x.to_bytes(32, "big") + y.to_bytes(32, "big"))[12:]


def ecdsa_sign(priv, msg_hash):
    """Deterministic test nonce (HMAC-SHA256 of key and hash; not RFC 6979). Low-s, v in {27, 28}."""
    N = pqv._N
    e = int.from_bytes(msg_hash, "big")
    ctr = 0
    while True:
        k = int.from_bytes(hmac.new(priv.to_bytes(32, "big"), msg_hash + bytes([ctr]), hashlib.sha256).digest(),
                           "big") % N
        ctr += 1
        if k == 0:
            continue
        R = _mul_g(k)
        r = R[0] % N
        if r == 0:
            continue
        s = pow(k, -1, N) * (e + r * priv) % N
        if s == 0:
            continue
        v = R[1] & 1
        if R[0] >= N:
            v |= 2
        if s > N // 2:
            s = N - s
            v ^= 1
        if v > 1:
            continue
        return r.to_bytes(32, "big") + s.to_bytes(32, "big") + bytes([27 + v])
