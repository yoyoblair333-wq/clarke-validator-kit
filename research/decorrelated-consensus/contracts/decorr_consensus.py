# { "Depends": "py-genlayer:1jb45aa8ynh2a9c9xn3b7qqh8sm5q93hwfp7jqmwsfhh8jpz09h6" }
"""
DecorrConsensus: a correlation ledger, decorrelated committee selection and correlation-aware appeal sizing
=========================================================================================================

    post_ledger(ledger_text, ledger_sha256)
        SHA-256 of the text must equal ledger_sha256. Format (all non-negative integers):
            DECORR-LEDGER v1
            units <m>
            P <a> <b> <n_ab> <d_ab>      one line per co-seated pair (a < b): co-seatings, disagreements
            C <a> <c_a> <w_a>            one line per validator: canary seats, wrong canary seats
    estimate()
        Recomputes from the stored ledger (re-hashed): shrunk canary error e_a, pair error correlation phi_ab
        (gold-free: phi from disagreements + canary marginals) and the pooled phi0, all in ppm.
    select(seed_hex, k, weights_csv)
        Local pivotal method over the stored estimates: inclusion probabilities proportional to `weights`
        (exactly preserved in expectation), partner of each pivotal step = most-correlated undecided unit,
        every random choice = SHA-256(seed || step || tag). Hash-only, so no discrete-log assumption.
        Returns the committee plus its mean pair phi and Kish effective N (ppm).
    size(e_ppm, rho_ppm, n0, eps_ppm, max_appeals)
        Exact rational Beta-binomial: P(wrong final) after 0..K appeals (N+2 fresh seats each, every wrong
        result appealed), the smallest K meeting eps (or -1 if none up to max_appeals), Kish effective N.
    posterior(e_ppm, rho_ppm, agree, disagree)
        P(proposal wrong | agree seats incl. leader, disagree seats), ppm.

Everything is deterministic integer / Fraction arithmetic: every node computes identical bytes.
Caller errors start with [EXPECTED]. SDK target: GenVM v0.2.16 Python SDK.
Author: Blair White (3books / ForeignRiches Capital).
"""

from genlayer import *

import hashlib
import json
import re
from fractions import Fraction
from math import comb, isqrt

ERR = "[EXPECTED]"
MAX_LEDGER = 40000
MAX_UNITS = 64

# ---- BEGIN verbatim copy of decor/core.py (from "S = 1_000_000") ----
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
# ---- END verbatim copy ----


def dc_parse(text: str) -> tuple:
    lines = [ln.strip() for ln in text.strip().splitlines() if ln.strip()]
    if len(lines) < 2 or lines[0] != "DECORR-LEDGER v1":
        raise ValueError("ledger must start with DECORR-LEDGER v1")
    m0 = re.fullmatch(r"units (\d{1,3})", lines[1])
    if not m0:
        raise ValueError("second line must be: units <m>")
    m = int(m0.group(1))
    if m < 2 or m > MAX_UNITS:
        raise ValueError("units out of range")
    pairs, can = {}, {}
    for ln in lines[2:]:
        p = ln.split(" ")
        if p[0] == "P" and len(p) == 5 and all(re.fullmatch(r"\d{1,7}", x) for x in p[1:]):
            a, b, n, d = (int(x) for x in p[1:])
            if not (a < b < m) or d > n or (a, b) in pairs:
                raise ValueError("bad pair line")
            pairs[(a, b)] = (n, d)
        elif p[0] == "C" and len(p) == 4 and all(re.fullmatch(r"\d{1,7}", x) for x in p[1:]):
            a, c, w = (int(x) for x in p[1:])
            if not a < m or w > c or a in can:
                raise ValueError("bad canary line")
            can[a] = (c, w)
        else:
            raise ValueError("bad line")
    return m, pairs, can


def dc_estimate(text: str) -> dict:
    m, pairs, can = dc_parse(text)
    e, phi, e0, p0 = estimates(list(range(m)), pairs, can)
    return {"units": m, "e0": e0, "phi0": p0, "e": [e[i] for i in range(m)],
            "phi": ["%d:%d:%d" % (a, b, phi[(a, b)]) for a in range(m) for b in range(a + 1, m)]}


def dc_select(text: str, seed_hex: str, k: int, weights: list) -> dict:
    m, pairs, can = dc_parse(text)
    if len(weights) != m:
        raise ValueError("one weight per unit")
    e, phi, e0, p0 = estimates(list(range(m)), pairs, can)
    pi = inclusion_ppm(weights, k)
    com = pivotal_select(pi, lambda i, j: phi[(i, j) if i < j else (j, i)], bytes.fromhex(seed_hex))
    pp = [phi[(a, b)] for x, a in enumerate(com) for b in com[x + 1:]]
    mean_phi = sum(pp) // len(pp) if pp else 0
    rho = max(mean_phi, 0)
    return {"committee": com, "pi": pi, "mean_pair_phi": mean_phi, "mean_e": sum(e[i] for i in com) // len(com),
            "kish_neff_ppm": kish_neff_ppm(len(com), rho)}


def dc_size(e_ppm: int, rho_ppm: int, n0: int, eps_ppm: int, max_appeals: int) -> dict:
    if not (0 < e_ppm < S and 0 <= rho_ppm < S and 1 <= n0 <= 25 and 0 < eps_ppm < S and 0 <= max_appeals <= 8):
        raise ValueError("argument out of range")
    k, ps = appeals_needed(e_ppm, rho_ppm, n0, eps_ppm, max_appeals)
    return {"appeals_needed": k, "p_wrong_final_ppm": [to_ppm(p) for p in ps],
            "kish_neff_ppm": kish_neff_ppm(n0, rho_ppm)}


def _fail(msg: str):
    raise gl.vm.UserError(ERR + " " + msg)


class DecorrConsensus(gl.Contract):
    ledger: str
    ledger_sha256: str
    last: str
    calls: u256

    def __init__(self):
        self.ledger = ""
        self.ledger_sha256 = ""
        self.last = ""
        self.calls = u256(0)

    def _text(self) -> str:
        if not self.ledger:
            _fail("no ledger posted")
        t = str(self.ledger)
        if hashlib.sha256(t.encode("utf-8")).hexdigest() != str(self.ledger_sha256):
            _fail("stored ledger does not match its hash")
        return t

    def _store(self, out: dict) -> dict:
        self.calls = u256(int(self.calls) + 1)
        out["call"] = int(self.calls)
        out["ledger_sha256"] = str(self.ledger_sha256)
        self.last = json.dumps(out, sort_keys=True)
        return out

    @gl.public.write
    def post_ledger(self, ledger_text: str, ledger_sha256: str) -> dict:
        if not isinstance(ledger_text, str) or len(ledger_text) > MAX_LEDGER:
            _fail("ledger must be text of at most %d characters" % MAX_LEDGER)
        if not re.fullmatch(r"[0-9a-f]{64}", str(ledger_sha256 or "")):
            _fail("ledger_sha256 must be 64 lowercase hex characters")
        if hashlib.sha256(ledger_text.encode("utf-8")).hexdigest() != ledger_sha256:
            _fail("ledger does not match ledger_sha256")
        try:
            m, pairs, can = dc_parse(ledger_text)
        except ValueError as e:
            _fail(str(e))
        self.ledger = ledger_text
        self.ledger_sha256 = ledger_sha256
        return {"ledger_sha256": ledger_sha256, "units": m, "pairs": len(pairs), "canary_units": len(can)}

    @gl.public.write
    def estimate(self) -> dict:
        return self._store(dc_estimate(self._text()))

    @gl.public.write
    def select(self, seed_hex: str, k: int, weights_csv: str) -> dict:
        if not re.fullmatch(r"[0-9a-f]{64}", str(seed_hex or "")):
            _fail("seed_hex must be 64 lowercase hex characters")
        if not re.fullmatch(r"\d{1,12}(,\d{1,12}){1,63}", str(weights_csv or "")):
            _fail("weights_csv must be comma-separated integers")
        try:
            out = dc_select(self._text(), seed_hex, int(k), [int(x) for x in weights_csv.split(",")])
        except ValueError as e:
            _fail(str(e))
        out["seed"] = seed_hex
        return self._store(out)

    @gl.public.write
    def size(self, e_ppm: int, rho_ppm: int, n0: int, eps_ppm: int, max_appeals: int) -> dict:
        try:
            out = dc_size(int(e_ppm), int(rho_ppm), int(n0), int(eps_ppm), int(max_appeals))
        except ValueError as e:
            _fail(str(e))
        return self._store(out)

    @gl.public.write
    def posterior(self, e_ppm: int, rho_ppm: int, agree: int, disagree: int) -> dict:
        if not (0 < int(e_ppm) < S and 0 <= int(rho_ppm) < S and 1 <= int(agree) <= 25 and 0 <= int(disagree) <= 25):
            _fail("argument out of range")
        p = posterior_wrong(int(e_ppm), int(rho_ppm), int(agree), int(disagree))
        return self._store({"posterior_wrong_ppm": to_ppm(p), "agree": int(agree), "disagree": int(disagree)})

    @gl.public.view
    def get_last(self) -> str:
        return str(self.last)

    @gl.public.view
    def get_ledger_sha256(self) -> str:
        return str(self.ledger_sha256)
