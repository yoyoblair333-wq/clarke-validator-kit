"""Small, dependency-free statistics used by the analysis (and mirrored, in integer-friendly form, by the
contract). Everything here is plain Python so the numbers can be re-derived anywhere."""
import math


def cmh(tables, correct=True):
    """Cochran-Mantel-Haenszel test over 2x2 strata [(a, b, c, d), ...]:
    a = exposed with event, b = exposed without, c = unexposed with event, d = unexposed without.
    -> dict(or_mh, chi2, p, a, expected, strata, exposed_events, exposed_n, unexposed_events, unexposed_n)."""
    sa = se = sv = num = den = 0.0
    sPR = sPSQR = sQS = 0.0          # Robins-Breslow-Greenland variance terms
    used = 0
    ea = en = ua = un = 0
    for a, b, c, d in tables:
        n = a + b + c + d
        if n < 2 or (a + b) == 0 or (c + d) == 0:
            continue
        used += 1
        sa += a
        se += (a + b) * (a + c) / n
        sv += (a + b) * (c + d) * (a + c) * (b + d) / (n * n * (n - 1))
        R, S_ = a * d / n, b * c / n
        P, Q = (a + d) / n, (b + c) / n
        num += R
        den += S_
        sPR += P * R
        sPSQR += P * S_ + Q * R
        sQS += Q * S_
        ea += a
        en += a + b
        ua += c
        un += c + d
    if sv <= 0:
        chi2, p = 0.0, 1.0
    else:
        dev = abs(sa - se) - (0.5 if correct else 0.0)
        chi2 = max(dev, 0.0) ** 2 / sv
        p = math.erfc(math.sqrt(chi2 / 2.0))
    if den > 0:
        orr = num / den
    else:
        orr = float("inf") if num > 0 else float("nan")
    lo = hi = float("nan")
    if num > 0 and den > 0:
        var = sPR / (2 * num * num) + sPSQR / (2 * num * den) + sQS / (2 * den * den)
        z = 1.959963984540054
        lo, hi = math.exp(math.log(orr) - z * math.sqrt(var)), math.exp(math.log(orr) + z * math.sqrt(var))
    return {"or_mh": orr, "ci95_low": lo, "ci95_high": hi, "chi2": chi2, "p": p, "observed": sa, "expected": se, "strata": used,
            "exposed_events": ea, "exposed_n": en, "unexposed_events": ua, "unexposed_n": un}


def bh(pvals):
    """Benjamini-Hochberg adjusted p-values (q-values), same order as input."""
    m = len(pvals)
    order = sorted(range(m), key=lambda i: pvals[i])
    q = [0.0] * m
    prev = 1.0
    for rank in range(m, 0, -1):
        i = order[rank - 1]
        prev = min(prev, pvals[i] * m / rank)
        q[i] = prev
    return q


def holm(pvals):
    m = len(pvals)
    order = sorted(range(m), key=lambda i: pvals[i])
    out = [0.0] * m
    run = 0.0
    for k, i in enumerate(order):
        run = max(run, min(1.0, (m - k) * pvals[i]))
        out[i] = run
    return out


def wilson(k, n, z=1.959963984540054):
    if n == 0:
        return (float("nan"), float("nan"))
    p = k / n
    den = 1 + z * z / n
    c = (p + z * z / (2 * n)) / den
    h = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / den
    return (max(0.0, c - h), min(1.0, c + h))


def quantile(xs, q):
    """Linear-interpolation quantile (numpy's default), plain Python."""
    s = sorted(xs)
    if not s:
        return float("nan")
    pos = (len(s) - 1) * q
    lo = int(math.floor(pos))
    hi = min(lo + 1, len(s) - 1)
    return s[lo] + (s[hi] - s[lo]) * (pos - lo)


def spearman(x, y):
    def ranks(v):
        idx = sorted(range(len(v)), key=lambda i: v[i])
        r = [0.0] * len(v)
        i = 0
        while i < len(v):
            j = i
            while j + 1 < len(v) and v[idx[j + 1]] == v[idx[i]]:
                j += 1
            for k in range(i, j + 1):
                r[idx[k]] = (i + j) / 2.0 + 1
            i = j + 1
        return r
    rx, ry = ranks(x), ranks(y)
    n = len(x)
    mx, my = sum(rx) / n, sum(ry) / n
    cov = sum((a - mx) * (b - my) for a, b in zip(rx, ry))
    vx = math.sqrt(sum((a - mx) ** 2 for a in rx))
    vy = math.sqrt(sum((b - my) ** 2 for b in ry))
    return cov / (vx * vy) if vx and vy else float("nan")
