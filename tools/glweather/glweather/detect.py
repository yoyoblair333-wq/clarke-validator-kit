"""Anomaly detector for a stream of validator seats (pre-registered in data/prereg.json).

Expected count per 15-minute bin = sum of each seated validator's own all-day event rate. Two detectors:
  * Poisson CUSUM tuned to a doubling: S_b = max(0, S_(b-1) + O_b ln 2 - E_b), alarm when S_b >= h_c
  * Poisson scan over windows of 1..8 bins: LLR = O ln(O/E) + (N-O) ln((N-O)/(N-E)) when O > E, alarm when >= h_s
Thresholds come from within-validator permutations (each validator's event flags shuffled across the seats it
held), 97.5th percentile of each detector's maximum, so the pair has a family-wise alarm rate <= 5%.
"""
import math

import numpy as np

BIN = 900          # 15 minutes
MAXW = 8           # scan windows of 1..8 bins (15 min to 2 h)
LN2 = math.log(2.0)


class Stream:
    """Seats -> arrays. `event(seat)` -> bool. Seats without a time are dropped (counted in .untimed)."""

    def __init__(self, seats, event, t0=None, t1=None):
        timed = [s for s in seats if s["t"] is not None]
        self.untimed = len(seats) - len(timed)
        self.t0 = (min(s["t"] for s in timed) // 3600) * 3600 if t0 is None else t0
        last = max(s["t"] for s in timed) if t1 is None else t1
        self.nb = int((last - self.t0) // BIN) + 1
        self.bin = np.array([int((s["t"] - self.t0) // BIN) for s in timed], dtype=np.int64)
        self.y = np.array([1 if event(s) else 0 for s in timed], dtype=np.int64)
        addrs = sorted({s["address"] for s in timed})
        idx = {a: i for i, a in enumerate(addrs)}
        self.addr = np.array([idx[s["address"]] for s in timed], dtype=np.int64)
        self.groups = [np.flatnonzero(self.addr == i) for i in range(len(addrs))]
        rate = np.zeros(len(addrs))
        for i, g in enumerate(self.groups):
            rate[i] = self.y[g].mean() if len(g) else 0.0
        self.rate = rate
        self.E = np.bincount(self.bin, weights=rate[self.addr], minlength=self.nb)
        self.n_seats = np.bincount(self.bin, minlength=self.nb)
        self.rows = timed

    def counts(self, y=None):
        y = self.y if y is None else y
        return np.bincount(self.bin, weights=y, minlength=self.nb).astype(float)

    def permuted(self, rng):
        y = self.y.copy()
        for g in self.groups:
            if len(g) > 1:
                y[g] = rng.permutation(y[g])
        return y


def cusum(O, E):
    S = np.zeros(len(O))
    s = 0.0
    for b in range(len(O)):
        s = max(0.0, s + O[b] * LN2 - E[b])
        S[b] = s
    return S


def scan(O, E, maxw=MAXW):
    """All windows (start, width, O, E, LLR) with O > E."""
    N = O.sum()
    out = []
    cO = np.concatenate([[0.0], np.cumsum(O)])
    cE = np.concatenate([[0.0], np.cumsum(E)])
    for w in range(1, maxw + 1):
        for a in range(0, len(O) - w + 1):
            o, e = cO[a + w] - cO[a], cE[a + w] - cE[a]
            if o <= e or e <= 0:
                continue
            llr = o * math.log(o / e)
            if N - o > 0 and N - e > 0:
                llr += (N - o) * math.log((N - o) / (N - e))
            out.append((a, w, o, e, llr))
    return out


def max_stats(O, E):
    S = cusum(O, E)
    sc = scan(O, E)
    return float(S.max()) if len(S) else 0.0, max((x[4] for x in sc), default=0.0)


def calibrate(stream, n_perm=500, seed=101, q=0.975):
    rng = np.random.default_rng(seed)
    mc, ms = [], []
    for _ in range(n_perm):
        O = stream.counts(stream.permuted(rng))
        c, s = max_stats(O, stream.E)
        mc.append(c)
        ms.append(s)
    return {"h_cusum": float(np.quantile(mc, q)), "h_scan": float(np.quantile(ms, q)), "n_perm": n_perm, "seed": seed,
            "quantile": q}


def flags(O, E, h_c, h_s, has_data=None):
    """Flagged bins. Only bins that hold at least one seat can be flagged (`has_data`, default E > 0): the CUSUM
    carries its value across empty bins, and without this rule a gap with no seats would stay "in alarm"."""
    S = cusum(O, E)
    f = S >= h_c
    by_scan = np.zeros(len(O), dtype=bool)
    windows = []
    for a, w, o, e, llr in scan(O, E):
        if llr >= h_s:
            by_scan[a:a + w] = True
            windows.append((a, w, o, e, llr))
    ok = (E > 0) if has_data is None else has_data
    return (f | by_scan) & ok, S, f & ok, by_scan & ok, windows


def episodes(flag):
    """Contiguous runs of flagged bins -> [(first_bin, last_bin)]."""
    out, start = [], None
    for b, v in enumerate(flag):
        if v and start is None:
            start = b
        if not v and start is not None:
            out.append((start, b - 1))
            start = None
    if start is not None:
        out.append((start, len(flag) - 1))
    return out


def false_alarm(stream, h_c, h_s, n_perm=500, seed=202, cluster_bins=None):
    """Share of fresh permutations with any flagged bin; and, if given, how many of `cluster_bins` get flagged."""
    rng = np.random.default_rng(seed)
    any_alarm = 0
    hit_counts = []
    flagged_share = []
    for _ in range(n_perm):
        O = stream.counts(stream.permuted(rng))
        f = flags(O, stream.E, h_c, h_s)[0]
        any_alarm += bool(f.any())
        flagged_share.append(float(f.mean()))
        if cluster_bins is not None:
            hit_counts.append(int(sum(1 for b in cluster_bins if b is not None and f[b])))
    return {"n_perm": n_perm, "seed": seed, "replicates_with_any_alarm": any_alarm,
            "false_alarm_share": any_alarm / n_perm, "mean_flagged_bin_share": float(np.mean(flagged_share)),
            "cluster_bins_flagged_null": hit_counts}
