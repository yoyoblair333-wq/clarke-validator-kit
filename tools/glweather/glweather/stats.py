"""Plain-Python statistics for glweather (no shared code with the atlas; written from the textbook formulas).

Mantel-Haenszel odds ratio with the Robins-Breslow-Greenland interval and the continuity-corrected
Cochran-Mantel-Haenszel test; Wilson interval for a share.
"""
import math

Z = 1.959963984540054


def mantel_haenszel(strata):
    """strata: iterable of (a, b, c, d) = exposed&event, exposed&no-event, unexposed&event, unexposed&no-event.
    Strata with fewer than 2 seats or no exposed / no unexposed seat carry no information and are skipped."""
    R = S = PR = PS_QR = QS = 0.0
    obs = exp_ = var = 0.0
    ea = en = ua = un = used = 0
    for a, b, c, d in strata:
        n = a + b + c + d
        if n < 2 or a + b == 0 or c + d == 0:
            continue
        used += 1
        r, s = a * d / n, b * c / n
        p, q = (a + d) / n, (b + c) / n
        R += r
        S += s
        PR += p * r
        PS_QR += p * s + q * r
        QS += q * s
        obs += a
        exp_ += (a + b) * (a + c) / n
        var += (a + b) * (c + d) * (a + c) * (b + d) / (n * n * (n - 1))
        ea += a
        en += a + b
        ua += c
        un += c + d
    orr = R / S if S > 0 else (math.inf if R > 0 else math.nan)
    lo = hi = math.nan
    if R > 0 and S > 0:
        se = math.sqrt(PR / (2 * R * R) + PS_QR / (2 * R * S) + QS / (2 * S * S))
        lo, hi = math.exp(math.log(orr) - Z * se), math.exp(math.log(orr) + Z * se)
    if var > 0:
        chi2 = max(abs(obs - exp_) - 0.5, 0.0) ** 2 / var
        p = math.erfc(math.sqrt(chi2 / 2))
    else:
        chi2, p = 0.0, 1.0
    return {"or": orr, "ci95": [lo, hi], "chi2": chi2, "p": p, "strata": used,
            "exposed": [ea, en], "unexposed": [ua, un]}


def wilson(k, n):
    if n == 0:
        return [math.nan, math.nan]
    p = k / n
    den = 1 + Z * Z / n
    c = (p + Z * Z / (2 * n)) / den
    h = Z * math.sqrt(p * (1 - p) / n + Z * Z / (4 * n * n)) / den
    return [max(0.0, c - h), min(1.0, c + h)]


def sig(x, n=6):
    if x is None or (isinstance(x, float) and not math.isfinite(x)):
        return None
    return float(f"{x:.{n}g}")
