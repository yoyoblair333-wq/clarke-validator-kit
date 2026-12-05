"""Integer-only core shared by the offline evaluation and the GenVM contract (embedded verbatim from "S = 1_000_000").

Everything is non-negative integer arithmetic so that every node computes identical bytes:
  * score_m1 / score_b1   pre-finality risk scores in ppm (0 .. 10^6)
  * binom_le_num          exact numerator of P(Binomial(m, a/D) <= k) * D^m
  * ltt_threshold         Learn-then-Test fixed-sequence calibration over an ascending grid
  * decide                FINALIZE (1) iff score <= threshold, else ABSTAIN (0)
"""

S = 1_000_000
R_MISSING = 150_000
W_ABSTAIN = 300_000
W_APPEAL = 200_000
GRID = [i * 50_000 for i in range(21)]


def vote_share_ppm(a: int, d: int) -> int:
    if a < 0 or d < 0 or a + d == 0:
        raise ValueError("need a >= 0, d >= 0, a + d > 0")
    return d * S // (a + d)


def rerun_ppm(k: int, j: int) -> int:
    if k < 0 or j < 0 or j > k:
        raise ValueError("need 0 <= j <= k")
    return j * S // k if k > 0 else R_MISSING


def score_m1(a: int, d: int, k: int, j: int, abstain: int, appeal: int) -> int:
    if abstain not in (0, 1) or appeal not in (0, 1):
        raise ValueError("abstain and appeal are 0 or 1")
    s = 2 * vote_share_ppm(a, d) + rerun_ppm(k, j) + W_ABSTAIN * abstain + W_APPEAL * appeal
    return s if s < S else S


def score_b1(a: int, d: int) -> int:
    s = 2 * vote_share_ppm(a, d)
    return s if s < S else S


def comb_int(n: int, r: int) -> int:
    if r < 0 or r > n:
        return 0
    r = min(r, n - r)
    c = 1
    for i in range(1, r + 1):
        c = c * (n - r + i) // i
    return c


def binom_le_num(m: int, k: int, a: int, den: int) -> int:
    """sum_{i<=k} C(m,i) a^i (den-a)^(m-i)  ==  P(Bin(m, a/den) <= k) * den^m, exactly."""
    if k >= m:
        return den ** m
    tot = 0
    for i in range(0, k + 1):
        tot += comb_int(m, i) * a ** i * (den - a) ** (m - i)
    return tot


def pvalue_ppm(m: int, k: int, alpha_ppm: int) -> int:
    """floor(10^6 * P(Bin(m, alpha) <= k)); m = 0 gives 10^6."""
    return binom_le_num(m, k, alpha_ppm, S) * S // S ** m


def passes(m: int, k: int, alpha_ppm: int, delta_ppm: int) -> bool:
    """True iff P(Bin(m, alpha) <= k) <= delta, decided exactly (no rounding)."""
    return binom_le_num(m, k, alpha_ppm, S) * S <= delta_ppm * S ** m


def ltt_threshold(cal: list, alpha_ppm: int, delta_ppm: int, grid: list) -> tuple:
    """cal = [(score, err)], grid ascending. Fixed-sequence testing: walk the grid, stop at the first lambda whose
    binomial p-value exceeds delta. Returns (threshold or -1, trace) with trace rows (lambda, m, k, p_ppm, pass)."""
    if not (0 < alpha_ppm < S and 0 < delta_ppm < S):
        raise ValueError("alpha and delta in (0, 10^6)")
    for x in range(1, len(grid)):
        if grid[x] <= grid[x - 1]:
            raise ValueError("grid must be strictly ascending")
    thr = -1
    trace = []
    for lam in grid:
        m = 0
        k = 0
        for s, e in cal:
            if s <= lam:
                m += 1
                k += e
        ok = passes(m, k, alpha_ppm, delta_ppm)
        trace.append([lam, m, k, pvalue_ppm(m, k, alpha_ppm), 1 if ok else 0])
        if not ok:
            break
        thr = lam
    return thr, trace


def decide(score: int, threshold: int) -> int:
    return 1 if threshold >= 0 and score <= threshold else 0
