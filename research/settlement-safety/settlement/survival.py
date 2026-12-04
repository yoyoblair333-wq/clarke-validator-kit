"""Small, dependency-light survival tools: Kaplan-Meier with Greenwood and log-log intervals, exact binomial bounds."""
from __future__ import annotations

import math
from dataclasses import dataclass

from scipy.stats import beta, norm


def clopper_pearson(k: int, n: int, conf: float = 0.95) -> tuple[float, float]:
    """Two-sided exact interval for a binomial proportion."""
    if n <= 0:
        raise ValueError("n must be positive")
    if not 0 <= k <= n:
        raise ValueError("need 0 <= k <= n")
    a = 1 - conf
    lo = 0.0 if k == 0 else float(beta.ppf(a / 2, k, n - k + 1))
    hi = 1.0 if k == n else float(beta.ppf(1 - a / 2, k + 1, n - k))
    return lo, hi


def upper_bound(k: int, n: int, conf: float = 0.95) -> float:
    """One-sided exact upper bound (k = 0 gives 1 - (1-conf)^(1/n), about 3/n at 95%: the rule of three)."""
    if n <= 0:
        raise ValueError("n must be positive")
    if k >= n:
        return 1.0
    return float(beta.ppf(conf, k + 1, n - k))


@dataclass(frozen=True)
class KMStep:
    t: float          # event time
    at_risk: int      # number at risk just before t
    events: int       # events at t
    s: float          # survival just after t
    lo: float         # pointwise lower (log-log, 95%)
    hi: float         # pointwise upper


def kaplan_meier(event_times: list[float], n: int, censor_times: list[float] | None = None, conf: float = 0.95) -> list[KMStep]:
    """Kaplan-Meier for n subjects followed from t = 0.

    event_times: times of the event of interest (one per subject that had it).
    censor_times: times at which other subjects left observation without the event; subjects with neither are
    followed past the last event time. Ties: events are counted before censorings at the same time (standard).
    Intervals: Greenwood variance on the complementary log-log scale, which stays inside [0, 1].
    """
    censor_times = sorted(censor_times or [])
    if len(event_times) + len(censor_times) > n:
        raise ValueError("more events and censorings than subjects")
    z = norm.ppf(0.5 + conf / 2)
    times = sorted(set(event_times))
    s, gw, at_risk = 1.0, 0.0, n
    ci = 0
    out: list[KMStep] = []
    for t in times:
        while ci < len(censor_times) and censor_times[ci] < t:
            at_risk -= 1
            ci += 1
        d = sum(1 for x in event_times if x == t)
        s *= 1 - d / at_risk
        if at_risk - d > 0:
            gw += d / (at_risk * (at_risk - d))
        if 0 < s < 1:
            se = math.sqrt(gw) / abs(math.log(s))
            lo = s ** math.exp(z * se)
            hi = s ** math.exp(-z * se)
        else:
            lo = hi = s
        out.append(KMStep(t, at_risk, d, s, lo, hi))
        at_risk -= d
    return out


def survival_at(steps: list[KMStep], t: float) -> tuple[float, float, float]:
    """S(t), with its interval, from a step list (right-continuous)."""
    s = (1.0, 1.0, 1.0)
    for st in steps:
        if st.t <= t:
            s = (st.s, st.lo, st.hi)
        else:
            break
    return s
