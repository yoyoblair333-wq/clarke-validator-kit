"""Integer core of the mechanism. The same functions are copied verbatim into contracts/decorr_consensus.py
(tests/test_contract.py checks that both copies give identical outputs). No floats anywhere: GenVM calldata
cannot carry floats and every node must compute identical bytes.

Units: probabilities and correlations are integers in parts per million (S = 1_000_000).

1. Correlation ledger (gold-free).
   For every unordered validator pair (a, b) the ledger keeps n_ab (rounds where both answered) and
   d_ab (rounds where their binary answers differed). For every validator it keeps canary counts
   c_a (canary seats) and w_a (wrong canary seats). Votes need no gold label; canaries do.
     e_a   = (w_a + K_E * e0) / (c_a + K_E)                    (shrunk canary error rate)
     P11   = (e_a + e_b - d_ab / n_ab) / 2, clipped to the Frechet bounds
     phi   = (P11 - e_a e_b) / sqrt(e_a (1-e_a) e_b (1-e_b))   (error correlation)
     phi_s = (n_ab phi + K_PHI phi0) / (n_ab + K_PHI)          (shrunk toward the pooled value)
   For binary answers, "answers differ" <=> "exactly one of the two is wrong", so
   d_ab / n_ab estimates e_a + e_b - 2 P11 without any gold label (Platanios et al. 2014 use the same identity).

2. Decorrelated sortition: local pivotal method (Deville & Tille 1998; Grafstrom et al. 2012) with
   "distance" = error correlation. Inclusion probabilities pi_i (stake-derived, sum = k) are preserved
   EXACTLY in expectation for any correlation matrix, so stake fairness does not depend on the estimates.
   Each pivotal step pairs a hash-chosen unit with its MOST-correlated undecided partner, which makes
   the two negatively dependent: correlated validators rarely sit together.

3. Correlation-aware sizing (exact rationals): seat error p ~ Beta(alpha, beta) per item, mean e, ICC rho.
"""
import hashlib
from fractions import Fraction
from math import comb, isqrt

S = 1_000_000
K_E = 5          # pseudo-seats for the canary error rate
K_PHI = 10       # pseudo-pairs for the pair correlation
RHO_MIN = 1000   # below 0.001 the Beta model is replaced by independent seats


# ---------------------------------------------------------------- 1. ledger -> estimates
def err_ppm(w, c, e0):
    """Shrunk error rate in ppm (floor)."""
    return (w * S + K_E * e0) // (c + K_E)


def phi_ppm(ea, eb, n, d):
    """Raw pair error correlation in ppm from co-seatings n and disagreements d (gold-free). None if n == 0."""
    if n <= 0:
        return None
    # P11 in ppm^2 units scaled by n: 2*P11*n*S = (ea+eb)*n*S - d*S*S  -> keep exact rational form
    num2 = (ea + eb) * n - d * S                       # = 2 * n * P11 (ppm)
    lo = max(0, ea + eb - S) * 2 * n
    hi = min(ea, eb) * 2 * n
    num2 = min(max(num2, lo), hi)
    # phi = (P11 - ea eb / S) / sqrt(ea(S-ea) eb(S-eb)) * S   with P11 = num2 / (2n)
    top = num2 * S - 2 * n * ea * eb                   # = 2n * (P11*S - ea*eb)   [ppm^2]
    den = isqrt(ea * (S - ea) * eb * (S - eb))         # ppm^2
    if den == 0:
        return 0
    return (top * S) // (2 * n * den)


def shrink_phi(phi, n, phi0):
    if phi is None:
        return phi0
    v = (n * phi + K_PHI * phi0) // (n + K_PHI)
    return max(-S, min(S, v))


def estimates(units, pairs, canary, e0=None):
    """units: list of ids (ints); pairs: {(a,b): (n, d)} with a < b; canary: {a: (c, w)}.
    Returns (e: {a: ppm}, phi: {(a,b): ppm}, e0, phi0)."""
    if e0 is None:
        c_tot = sum(c for c, _ in canary.values())
        w_tot = sum(w for _, w in canary.values())
        e0 = (w_tot * S) // c_tot if c_tot else S // 5
    e = {a: err_ppm(canary.get(a, (0, 0))[1], canary.get(a, (0, 0))[0], e0) for a in units}
    raw = {}
    num = den = 0
    for i, a in enumerate(units):
        for b in units[i + 1:]:
            key = (a, b) if a < b else (b, a)
            n, d = pairs.get(key, (0, 0))
            r = phi_ppm(e[a], e[b], n, d)
            raw[key] = (r, n)
            if r is not None:
                num += n * r
                den += n
    p0 = num // den if den else 0
    phi = {key: shrink_phi(r, n, p0) for key, (r, n) in raw.items()}
    return e, phi, e0, p0


# ---------------------------------------------------------------- 2. selection
def h_uint(seed: bytes, step: int, tag: bytes) -> int:
    return int.from_bytes(hashlib.sha256(seed + step.to_bytes(4, "big") + tag).digest(), "big")


def inclusion_ppm(weights, k):
    """Integer inclusion probabilities (ppm) proportional to weights, capped at S, summing to exactly k*S
    (largest-remainder rounding, ties by index)."""
    m = len(weights)
    if k > m or k <= 0:
        raise ValueError("bad committee size")
    capped = [False] * m
    while True:
        free = [i for i in range(m) if not capped[i]]
        tot = sum(weights[i] for i in free)
        room = (k - sum(capped)) * S
        changed = False
        for i in free:
            if weights[i] * room >= tot * S and tot > 0:
                capped[i] = True
                changed = True
        if not changed:
            break
    pi = [S if capped[i] else 0 for i in range(m)]
    free = [i for i in range(m) if not capped[i]]
    room = (k - sum(capped)) * S
    tot = sum(weights[i] for i in free)
    if free:
        if tot == 0:
            raise ValueError("zero weight")
        raw = [(weights[i] * room, i) for i in free]
        base = {i: v // tot for v, i in raw}
        rem = room - sum(base.values())
        order = sorted(free, key=lambda i: (-(weights[i] * room % tot), i))
        for i in order[:rem]:
            base[i] += 1
        for i in free:
            pi[i] = base[i]
    return pi


def pivotal_select(pi, corr, seed: bytes):
    """Local pivotal method. pi: list of ppm inclusion probabilities summing to k*S.
    corr(i, j) -> ppm correlation (higher = closer). Returns the sorted list of selected indices."""
    p = list(pi)
    step = 0
    while True:
        und = [i for i in range(len(p)) if 0 < p[i] < S]
        if len(und) < 2:
            break
        i = und[h_uint(seed, step, b"i") % len(und)]
        best, j = None, None
        for u in und:
            if u == i:
                continue
            c = corr(i, u)
            if best is None or c > best:
                best, j = c, u
        a, b = p[i], p[j]
        s = a + b
        if s < S:
            r = h_uint(seed, step, b"u") % s
            if r < b:
                p[i], p[j] = 0, s
            else:
                p[i], p[j] = s, 0
        else:
            r = h_uint(seed, step, b"u") % (2 * S - s)
            if r < S - b:
                p[i], p[j] = S, s - S
            else:
                p[i], p[j] = s - S, S
        step += 1
    return sorted(i for i in range(len(p)) if p[i] >= S)


# ---------------------------------------------------------------- 3. sizing
def beta_params(e, rho):
    """alpha, beta (Fractions) for mean e and ICC rho (ppm)."""
    t = Fraction(S - rho, rho)
    return Fraction(e, S) * t, Fraction(S - e, S) * t


def moment(e, rho, a, b):
    """E[p^a (1-p)^b] under Beta(e, rho); independent seats (p = e) if rho < RHO_MIN."""
    if rho < RHO_MIN:
        return Fraction(e, S) ** a * Fraction(S - e, S) ** b
    al, be = beta_params(e, rho)
    v = Fraction(1)
    for i in range(a):
        v *= al + i
    for j in range(b):
        v *= be + j
    for t in range(a + b):
        v /= al + be + t
    return v


def _poly_wrong(n, strict=True):
    """{w: C(n,w)} for outcomes where w of n seats are wrong and the round ends wrong:
    strict=True: w > n/2 (wrong majority); strict=False: w >= n/2 (appeal fails to overturn)."""
    return {w: comb(n, w) for w in range(n + 1) if (2 * w > n if strict else 2 * w >= n)}


def p_wrong_final(e, rho, n0, appeals, step=2):
    """P(wrong final result) with `appeals` validator appeals on every wrong accepted result.
    Round 0: n0 seats, wrong iff strict wrong majority. Appeal j: fresh n0 + j*step seats sharing the
    item's p; it fails to overturn iff wrong seats >= half. A successful overturn is taken as final-right."""
    poly = {(w, n0 - w): Fraction(c) for w, c in _poly_wrong(n0).items()}
    for j in range(1, appeals + 1):
        n = n0 + j * step
        new = {}
        for (a, b), c in poly.items():
            for w, cc in _poly_wrong(n, strict=False).items():
                key = (a + w, b + n - w)
                new[key] = new.get(key, 0) + c * cc
        poly = new
    return sum(c * moment(e, rho, a, b) for (a, b), c in poly.items())


def posterior_wrong(e, rho, agree, disagree):
    """P(proposal wrong | `agree` seats incl. the leader back it, `disagree` reject it)."""
    x = moment(e, rho, agree, disagree)
    y = moment(e, rho, disagree, agree)
    return x / (x + y)


def appeals_needed(e, rho, n0, eps_ppm, max_appeals=12, step=2):
    """Smallest k <= max_appeals with P(wrong final) <= eps; returns (k or -1, [P_0..P_K] as Fractions)."""
    ps = []
    for k in range(max_appeals + 1):
        p = p_wrong_final(e, rho, n0, k, step)
        ps.append(p)
        if p * S <= eps_ppm:
            return k, ps
    return -1, ps


def kish_neff_ppm(n, rho):
    """Kish effective number of judges, ppm: n / (1 + (n-1) rho)."""
    return (n * S * S) // (S + (n - 1) * rho)


def to_ppm(x: Fraction) -> int:
    return (x.numerator * S) // x.denominator
