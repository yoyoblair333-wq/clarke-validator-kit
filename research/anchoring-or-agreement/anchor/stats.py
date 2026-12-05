"""Plain-Python statistics: Mantel-Haenszel odds ratio with the Robins-Breslow-Greenland variance, the
Cochran-Mantel-Haenszel test, a ratio-of-odds-ratios z test, Holm, Wilson, and a seeded permutation helper.
verify.py re-implements the same quantities with statsmodels/scipy and shares no code with this file."""
import math

Z95 = 1.959963984540054


def norm_sf(z):
    return 0.5 * math.erfc(z / math.sqrt(2.0))


def mh(tables, correct=True):
    """tables: iterable of (a, b, c, d) = (exposed&event, exposed&no event, unexposed&event, unexposed&no event).
    Returns or, log-variance (RGB), 95% CI, CMH chi2 and two-sided p, and the pooled counts."""
    sa = se = sv = R = S = PR = PSQR = QS = 0.0
    ea = en = ua = un = used = 0
    for a, b, c, d in tables:
        n = a + b + c + d
        if n < 2 or a + b == 0 or c + d == 0:
            continue
        used += 1
        sa += a
        se += (a + b) * (a + c) / n
        sv += (a + b) * (c + d) * (a + c) * (b + d) / (n * n * (n - 1))
        r, s = a * d / n, b * c / n
        p, q = (a + d) / n, (b + c) / n
        R += r
        S += s
        PR += p * r
        PSQR += p * s + q * r
        QS += q * s
        ea += a
        en += a + b
        ua += c
        un += c + d
    out = {"strata_used": used, "exposed_events": ea, "exposed_n": en, "unexposed_events": ua, "unexposed_n": un}
    if sv > 0:
        dev = max(abs(sa - se) - (0.5 if correct else 0.0), 0.0)
        chi2 = dev * dev / sv
        out["chi2"], out["p"] = chi2, math.erfc(math.sqrt(chi2 / 2.0))
        out["p_less"] = norm_sf(-(sa - se) / math.sqrt(sv))   # one-sided (OR < 1), no continuity correction
    else:
        out["chi2"], out["p"], out["p_less"] = 0.0, 1.0, 1.0
    if R > 0 and S > 0:
        orr = R / S
        var = PR / (2 * R * R) + PSQR / (2 * R * S) + QS / (2 * S * S)
        out.update(or_mh=orr, log_var=var, ci_low=math.exp(math.log(orr) - Z95 * math.sqrt(var)),
                   ci_high=math.exp(math.log(orr) + Z95 * math.sqrt(var)))
    else:
        out.update(or_mh=(float("inf") if R > 0 else (0.0 if S > 0 else float("nan"))), log_var=float("nan"),
                   ci_low=float("nan"), ci_high=float("nan"))
    return out


def ratio_test(num, den):
    """Ratio of two independent MH odds ratios, num / den, with a z test on the log scale (two-sided)."""
    if not all(math.isfinite(x.get("log_var", float("nan"))) and x["or_mh"] > 0 for x in (num, den)):
        return {"ratio": float("nan"), "ci_low": float("nan"), "ci_high": float("nan"), "z": float("nan"), "p": float("nan")}
    lr = math.log(num["or_mh"]) - math.log(den["or_mh"])
    se = math.sqrt(num["log_var"] + den["log_var"])
    z = lr / se
    return {"ratio": math.exp(lr), "ci_low": math.exp(lr - Z95 * se), "ci_high": math.exp(lr + Z95 * se),
            "z": z, "p": math.erfc(abs(z) / math.sqrt(2.0)), "p_greater": norm_sf(z)}


def holm(ps):
    m = len(ps)
    order = sorted(range(m), key=lambda i: ps[i])
    out, run = [0.0] * m, 0.0
    for k, i in enumerate(order):
        run = max(run, min(1.0, (m - k) * ps[i]))
        out[i] = run
    return out


def wilson(k, n, z=Z95):
    if n == 0:
        return (float("nan"), float("nan"))
    p = k / n
    den = 1 + z * z / n
    c = (p + z * z / (2 * n)) / den
    h = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / den
    return (c - h, c + h)


def newcombe_diff(k1, n1, k2, n2):
    """Difference of two proportions p1 - p2 with Newcombe's hybrid-score 95% interval."""
    p1, p2 = k1 / n1, k2 / n2
    l1, u1 = wilson(k1, n1)
    l2, u2 = wilson(k2, n2)
    d = p1 - p2
    return d, d - math.sqrt((p1 - l1) ** 2 + (u2 - p2) ** 2), d + math.sqrt((u1 - p1) ** 2 + (p2 - l2) ** 2)


def tables(rows, stratum, exposed, event):
    t = {}
    for r in rows:
        k = stratum(r)
        x = t.setdefault(k, [0, 0, 0, 0])
        x[(0 if exposed(r) else 2) + (0 if event(r) else 1)] += 1
    return [tuple(v) for v in t.values()]
