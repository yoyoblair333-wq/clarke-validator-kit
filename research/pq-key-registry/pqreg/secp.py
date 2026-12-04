# ===================== pqreg.secp (MIT) - begin =====================
# Classical side of the binding: Keccak-256 and secp256k1 public-key recovery (ecrecover) in pure
# Python, so the contract can check that the validator's current OPERATOR key signed the same
# registration payload as the post-quantum key. Standard library only.
SECP_P = 0xFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFEFFFFFC2F
SECP_N = 0xFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFEBAAEDCE6AF48A03BBFD25E8CD0364141
SECP_G = (0x79BE667EF9DCBBAC55A06295CE870B07029BFCDB2DCE28D959F2815B16F81798,
          0x483ADA7726A3C4655DA4FBFC0E1108A8FD17B448A68554199C47D08FFB10D4B8)

_KECCAK_RC = [
    0x0000000000000001, 0x0000000000008082, 0x800000000000808A, 0x8000000080008000,
    0x000000000000808B, 0x0000000080000001, 0x8000000080008081, 0x8000000000008009,
    0x000000000000008A, 0x0000000000000088, 0x0000000080008009, 0x000000008000000A,
    0x000000008000808B, 0x800000000000008B, 0x8000000000008089, 0x8000000000008003,
    0x8000000000008002, 0x8000000000000080, 0x000000000000800A, 0x800000008000000A,
    0x8000000080008081, 0x8000000000008080, 0x0000000080000001, 0x8000000080008008,
]
_KECCAK_ROT = [0, 1, 62, 28, 27, 36, 44, 6, 55, 20, 3, 10, 43, 25, 39, 41, 45, 15, 21, 8, 18, 2, 61, 56, 14]
_M64 = (1 << 64) - 1


def _keccak_f(s: list):
    for rc in _KECCAK_RC:
        c = [s[x] ^ s[x + 5] ^ s[x + 10] ^ s[x + 15] ^ s[x + 20] for x in range(5)]
        for x in range(5):
            d = c[(x - 1) % 5] ^ (((c[(x + 1) % 5] << 1) | (c[(x + 1) % 5] >> 63)) & _M64)
            for y in range(0, 25, 5):
                s[x + y] ^= d
        b = [0] * 25
        for x in range(5):
            for y in range(5):
                v = s[x + 5 * y]
                r = _KECCAK_ROT[x + 5 * y]
                b[y + 5 * ((2 * x + 3 * y) % 5)] = ((v << r) | (v >> (64 - r))) & _M64 if r else v
        for y in range(0, 25, 5):
            row = b[y:y + 5]
            for x in range(5):
                s[x + y] = row[x] ^ ((~row[(x + 1) % 5]) & row[(x + 2) % 5])
        s[0] ^= rc


def keccak256(data: bytes) -> bytes:
    """Original Keccak-256 (Ethereum), padding 0x01 ... 0x80, rate 136 bytes."""
    rate = 136
    msg = bytearray(data)
    msg.append(0x01)
    while len(msg) % rate:
        msg.append(0)
    msg[-1] |= 0x80
    s = [0] * 25
    for off in range(0, len(msg), rate):
        block = msg[off:off + rate]
        for i in range(rate // 8):
            s[i] ^= int.from_bytes(block[8 * i:8 * i + 8], "little")
        _keccak_f(s)
    return b"".join(s[i].to_bytes(8, "little") for i in range(4))


def _jdouble(p):
    x, y, z = p
    if y == 0 or z == 0:
        return (0, 1, 0)
    ysq = y * y % SECP_P
    s = 4 * x * ysq % SECP_P
    m = 3 * x * x % SECP_P
    nx = (m * m - 2 * s) % SECP_P
    ny = (m * (s - nx) - 8 * ysq * ysq) % SECP_P
    return (nx, ny, 2 * y * z % SECP_P)


def _jadd(p, q):
    if p[2] == 0:
        return q
    if q[2] == 0:
        return p
    z1s = p[2] * p[2] % SECP_P
    z2s = q[2] * q[2] % SECP_P
    u1 = p[0] * z2s % SECP_P
    u2 = q[0] * z1s % SECP_P
    s1 = p[1] * z2s * q[2] % SECP_P
    s2 = q[1] * z1s * p[2] % SECP_P
    if u1 == u2:
        return _jdouble(p) if s1 == s2 else (0, 1, 0)
    h = u2 - u1
    r = s2 - s1
    h2 = h * h % SECP_P
    h3 = h * h2 % SECP_P
    u1h2 = u1 * h2 % SECP_P
    nx = (r * r - h3 - 2 * u1h2) % SECP_P
    ny = (r * (u1h2 - nx) - s1 * h3) % SECP_P
    return (nx, ny, h * p[2] * q[2] % SECP_P)


def _jmul(p, k: int):
    r = (0, 1, 0)
    for bit in bin(k)[2:]:
        r = _jdouble(r)
        if bit == "1":
            r = _jadd(r, p)
    return r


def _affine(p):
    if p[2] == 0:
        return None
    zi = pow(p[2], SECP_P - 2, SECP_P)
    return (p[0] * zi * zi % SECP_P, p[1] * zi * zi * zi % SECP_P)


def eth_personal_digest(digest32: bytes) -> bytes:
    """EIP-191 version 0x45 hash of a 32-byte message (what personal_sign signs)."""
    return keccak256(b"\x19Ethereum Signed Message:\n32" + digest32)


def ecrecover_address(msg_hash: bytes, sig65: bytes) -> str:
    """Address (lowercase 0x hex) that produced the 65-byte r||s||v signature over msg_hash.
    Rejects high-s (malleable) signatures and v outside {0, 1, 27, 28}. Raises ValueError."""
    if len(sig65) != 65 or len(msg_hash) != 32:
        raise ValueError("ecrecover: bad lengths")
    r = int.from_bytes(sig65[0:32], "big")
    s = int.from_bytes(sig65[32:64], "big")
    v = sig65[64]
    if v >= 27:
        v -= 27
    if v not in (0, 1) or not (0 < r < SECP_N) or not (0 < s <= SECP_N // 2):
        raise ValueError("ecrecover: invalid r, s or v")
    x = r
    alpha = (x * x * x + 7) % SECP_P
    beta = pow(alpha, (SECP_P + 1) // 4, SECP_P)
    if beta * beta % SECP_P != alpha:
        raise ValueError("ecrecover: r not on curve")
    y = beta if beta % 2 == v else SECP_P - beta
    e = int.from_bytes(msg_hash, "big")
    rinv = pow(r, SECP_N - 2, SECP_N)
    u1 = (-e * rinv) % SECP_N
    u2 = (s * rinv) % SECP_N
    q = _affine(_jadd(_jmul((SECP_G[0], SECP_G[1], 1), u1), _jmul((x, y, 1), u2)))
    if q is None:
        raise ValueError("ecrecover: point at infinity")
    pub = q[0].to_bytes(32, "big") + q[1].to_bytes(32, "big")
    return "0x" + keccak256(pub)[12:].hex()
# ===================== pqreg.secp (MIT) - end =====================
