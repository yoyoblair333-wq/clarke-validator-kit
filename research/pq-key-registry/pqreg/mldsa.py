# ===================== pqreg.mldsa (MIT) - begin =====================
# ML-DSA signature VERIFICATION, FIPS 204 (August 2024), Algorithms 3 (external, pure) and 8.
# Standard library only (hashlib.shake_128 / shake_256). Verification only: signing for the
# demo uses an independent package (dilithium-py) on the validator side.
import hashlib

MLDSA_Q = 8380417
MLDSA_D = 13
MLDSA_N = 256
# name: (k, l, eta, tau, beta, gamma1, gamma2, omega, lambda)
MLDSA_PARAMS = {
    "ML-DSA-44": (4, 4, 2, 39, 78, 1 << 17, (MLDSA_Q - 1) // 88, 80, 128),
    "ML-DSA-65": (6, 5, 4, 49, 196, 1 << 19, (MLDSA_Q - 1) // 32, 55, 192),
    "ML-DSA-87": (8, 7, 2, 60, 120, 1 << 19, (MLDSA_Q - 1) // 32, 75, 256),
}


def _brv8(x: int) -> int:
    return int("{:08b}".format(x)[::-1], 2)


MLDSA_ZETAS = [pow(1753, _brv8(i), MLDSA_Q) for i in range(256)]


def _ntt(a: list) -> list:
    w = list(a)
    q = MLDSA_Q
    m = 0
    ln = 128
    while ln >= 1:
        start = 0
        while start < 256:
            m += 1
            z = MLDSA_ZETAS[m]
            for j in range(start, start + ln):
                t = (z * w[j + ln]) % q
                w[j + ln] = (w[j] - t) % q
                w[j] = (w[j] + t) % q
            start += 2 * ln
        ln //= 2
    return w


def _intt(a: list) -> list:
    w = list(a)
    q = MLDSA_Q
    m = 256
    ln = 1
    while ln < 256:
        start = 0
        while start < 256:
            m -= 1
            z = q - MLDSA_ZETAS[m]
            for j in range(start, start + ln):
                t = w[j]
                w[j] = (t + w[j + ln]) % q
                w[j + ln] = (z * (t - w[j + ln])) % q
            start += 2 * ln
        ln *= 2
    f = 8347681  # 256^-1 mod q
    return [(x * f) % q for x in w]


def _bits_le(data: bytes, width: int, count: int) -> list:
    """Unpack `count` little-endian `width`-bit integers (FIPS 204 SimpleBitUnpack order)."""
    acc = int.from_bytes(data, "little")
    mask = (1 << width) - 1
    return [(acc >> (width * i)) & mask for i in range(count)]


def _rej_ntt_poly(seed: bytes) -> list:
    out = []
    buf = hashlib.shake_128(seed).digest(840)
    pos = 0
    while len(out) < 256:
        if pos + 3 > len(buf):
            buf = hashlib.shake_128(seed).digest(len(buf) + 840)
        z = buf[pos] | (buf[pos + 1] << 8) | ((buf[pos + 2] & 0x7F) << 16)
        pos += 3
        if z < MLDSA_Q:
            out.append(z)
    return out


def _sample_in_ball(rho: bytes, tau: int) -> list:
    stream = hashlib.shake_256(rho).digest(8 + 1024)
    signs = int.from_bytes(stream[:8], "little")
    c = [0] * 256
    pos = 8
    for i in range(256 - tau, 256):
        while True:
            if pos >= len(stream):
                stream = hashlib.shake_256(rho).digest(len(stream) + 1024)
            j = stream[pos]
            pos += 1
            if j <= i:
                break
        c[i] = c[j]
        c[j] = MLDSA_Q - 1 if (signs >> (i + tau - 256)) & 1 else 1
    return c


def _decompose(r: int, gamma2: int):
    rp = r % MLDSA_Q
    r0 = rp % (2 * gamma2)
    if r0 > gamma2:
        r0 -= 2 * gamma2
    if rp - r0 == MLDSA_Q - 1:
        return 0, r0 - 1
    return (rp - r0) // (2 * gamma2), r0


def _use_hint(hbit: int, r: int, gamma2: int) -> int:
    m = (MLDSA_Q - 1) // (2 * gamma2)
    r1, r0 = _decompose(r, gamma2)
    if hbit == 1:
        return (r1 + 1) % m if r0 > 0 else (r1 - 1) % m
    return r1


def _hint_unpack(y: bytes, k: int, omega: int):
    h = [[0] * 256 for _ in range(k)]
    index = 0
    for i in range(k):
        lim = y[omega + i]
        if lim < index or lim > omega:
            return None
        first = index
        while index < lim:
            if index > first and y[index - 1] >= y[index]:
                return None
            h[i][y[index]] = 1
            index += 1
    for i in range(index, omega):
        if y[i] != 0:
            return None
    return h


def mldsa_sizes(name: str):
    k, l, _, _, _, gamma1, _, omega, lam = MLDSA_PARAMS[name]
    zbits = (2 * gamma1 - 1).bit_length()
    return 32 + 320 * k, lam // 4 + l * 32 * zbits + omega + k


def mldsa_verify_internal(name: str, pk: bytes, mprime: bytes, sig: bytes) -> bool:
    """FIPS 204 Algorithm 8, ML-DSA.Verify_internal. False on any malformed input."""
    if name not in MLDSA_PARAMS:
        return False
    k, l, _, tau, beta, gamma1, gamma2, omega, lam = MLDSA_PARAMS[name]
    pk_len, sig_len = mldsa_sizes(name)
    if len(pk) != pk_len or len(sig) != sig_len:
        return False
    q = MLDSA_Q
    rho = pk[:32]
    t1 = [_bits_le(pk[32 + 320 * i: 32 + 320 * (i + 1)], 10, 256) for i in range(k)]
    ct_len = lam // 4
    c_tilde = sig[:ct_len]
    zbits = (2 * gamma1 - 1).bit_length()
    zlen = 32 * zbits
    z = []
    for i in range(l):
        raw = _bits_le(sig[ct_len + zlen * i: ct_len + zlen * (i + 1)], zbits, 256)
        z.append([gamma1 - v for v in raw])
    h = _hint_unpack(sig[ct_len + zlen * l:], k, omega)
    if h is None:
        return False
    bound = gamma1 - beta
    for poly in z:
        for v in poly:
            if v >= bound or v <= -bound:
                return False
    tr = hashlib.shake_256(pk).digest(64)
    mu = hashlib.shake_256(tr + mprime).digest(64)
    c_hat = _ntt(_sample_in_ball(c_tilde, tau))
    z_hat = [_ntt([v % q for v in poly]) for poly in z]
    w1_bits = ((q - 1) // (2 * gamma2) - 1).bit_length()
    acc_bits = 0
    nbits = 0
    for r in range(k):
        acc = [0] * 256
        for s in range(l):
            a = _rej_ntt_poly(rho + bytes([s, r]))
            zs = z_hat[s]
            for i in range(256):
                acc[i] += a[i] * zs[i]
        t1_hat = _ntt([(v << MLDSA_D) % q for v in t1[r]])
        for i in range(256):
            acc[i] = (acc[i] - c_hat[i] * t1_hat[i]) % q
        w_approx = _intt(acc)
        hr = h[r]
        for i in range(256):
            acc_bits |= _use_hint(hr[i], w_approx[i], gamma2) << nbits
            nbits += w1_bits
    w1_enc = acc_bits.to_bytes(nbits // 8, "little")
    return hashlib.shake_256(mu + w1_enc).digest(ct_len) == c_tilde


def mldsa_verify(name: str, pk: bytes, msg: bytes, sig: bytes, ctx: bytes = b"") -> bool:
    """FIPS 204 Algorithm 3, ML-DSA.Verify (pure, with context string)."""
    if len(ctx) > 255:
        return False
    return mldsa_verify_internal(name, pk, bytes([0, len(ctx)]) + ctx + msg, sig)
# ===================== pqreg.mldsa (MIT) - end =====================
