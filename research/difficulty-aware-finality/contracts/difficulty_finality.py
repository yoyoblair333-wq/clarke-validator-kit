# { "Depends": "py-genlayer:1jb45aa8ynh2a9c9xn3b7qqh8sm5q93hwfp7jqmwsfhh8jpz09h6" }
"""
DifficultyFinality: decide BEFORE finality which verdicts may finalize fast, with a calibrated error target
==========================================================================================================

    calibrate(name, cal_text, cal_sha256, kind, alpha_ppm, delta_ppm)
        SHA-256 of cal_text must equal cal_sha256. Format (non-negative integers, one gold-labelled round per line):
            DFIN-CAL v1
            <a> <d> <k> <j> <abstain> <appeal> <err>
        a = agree seats incl. leader, d = disagree seats, k = independent re-runs, j = re-runs that answered
        differently, abstain / appeal / err in {0, 1}. kind = "m1" (difficulty score) or "b1" (vote split only).
        The contract scores every line itself, then runs Learn-then-Test fixed-sequence testing over the grid
        0, 50000, ..., 1000000 ppm with an exact integer binomial test and stores the threshold under `name`.
        Guarantee (exchangeable rounds): with probability >= 1 - delta over the calibration set,
        P(verdict wrong | FINALIZE) <= alpha.
    decide(name, items_text)
        Lines "<id> <a> <d> <k> <j> <abstain> <appeal>" after a "DFIN-ITEMS v1" header. Returns per item the score
        and FINALIZE (1) or ABSTAIN (0: route to UNKNOWN, a longer appeal window or escalation).

Integer arithmetic only: every node computes identical bytes. Caller errors start with [EXPECTED].
SDK target: GenVM v0.2.16 Python SDK. Author: Blair White (3books / ForeignRiches Capital).
"""

from genlayer import *

import hashlib
import json
import re

ERR = "[EXPECTED]"
MAX_TEXT = 20000
MAX_LINES = 400

# ---- BEGIN verbatim copy of dfin/core.py (from "S = 1_000_000") ----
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
# ---- END verbatim copy ----


def df_rows(text: str, header: str, width: int) -> list:
    lines = [ln.strip() for ln in text.strip().splitlines() if ln.strip()]
    if not lines or lines[0] != header:
        raise ValueError("text must start with " + header)
    if len(lines) - 1 > MAX_LINES or len(lines) < 2:
        raise ValueError("between 1 and %d data lines" % MAX_LINES)
    out = []
    for ln in lines[1:]:
        p = ln.split(" ")
        if len(p) != width or not all(re.fullmatch(r"\d{1,6}", x) for x in p):
            raise ValueError("bad line: " + ln[:40])
        out.append([int(x) for x in p])
    return out


def df_score(kind: str, a: int, d: int, k: int, j: int, abstain: int, appeal: int) -> int:
    if a <= d:
        raise ValueError("only accepted rounds (a > d) can be finalized")
    if kind == "m1":
        return score_m1(a, d, k, j, abstain, appeal)
    if kind == "b1":
        return score_b1(a, d)
    raise ValueError("kind must be m1 or b1")


def df_calibrate(text: str, kind: str, alpha_ppm: int, delta_ppm: int) -> dict:
    cal = []
    for a, d, k, j, ab, ap, e in df_rows(text, "DFIN-CAL v1", 7):
        if e not in (0, 1):
            raise ValueError("err must be 0 or 1")
        cal.append((df_score(kind, a, d, k, j, ab, ap), e))
    thr, trace = ltt_threshold(cal, alpha_ppm, delta_ppm, GRID)
    return {"kind": kind, "alpha_ppm": alpha_ppm, "delta_ppm": delta_ppm, "n_cal": len(cal), "threshold": thr,
            "trace": trace}


def df_decide(text: str, kind: str, thr: int) -> dict:
    out = []
    for i, a, d, k, j, ab, ap in df_rows(text, "DFIN-ITEMS v1", 7):
        s = df_score(kind, a, d, k, j, ab, ap)
        out.append([i, s, decide(s, thr)])
    return {"threshold": thr, "items": out, "finalized": sum(x[2] for x in out)}


def _fail(msg: str):
    raise gl.vm.UserError(ERR + " " + msg)


class DifficultyFinality(gl.Contract):
    calib: TreeMap[str, str]
    last: str
    calls: u256

    def __init__(self):
        self.last = ""
        self.calls = u256(0)

    def _store(self, out: dict) -> dict:
        self.calls = u256(int(self.calls) + 1)
        out["call"] = int(self.calls)
        self.last = json.dumps(out, sort_keys=True)
        return out

    @gl.public.write
    def calibrate(self, name: str, cal_text: str, cal_sha256: str, kind: str, alpha_ppm: int, delta_ppm: int) -> dict:
        if not re.fullmatch(r"[A-Za-z0-9_.-]{1,40}", str(name or "")):
            _fail("name: 1-40 characters [A-Za-z0-9_.-]")
        if not isinstance(cal_text, str) or len(cal_text) > MAX_TEXT:
            _fail("cal_text must be text of at most %d characters" % MAX_TEXT)
        if not re.fullmatch(r"[0-9a-f]{64}", str(cal_sha256 or "")):
            _fail("cal_sha256 must be 64 lowercase hex characters")
        if hashlib.sha256(cal_text.encode("utf-8")).hexdigest() != cal_sha256:
            _fail("calibration text does not match cal_sha256")
        try:
            out = df_calibrate(cal_text, str(kind), int(alpha_ppm), int(delta_ppm))
        except ValueError as e:
            _fail(str(e))
        out["name"] = name
        out["cal_sha256"] = cal_sha256
        self.calib[name] = json.dumps({"kind": out["kind"], "threshold": out["threshold"], "alpha_ppm": out["alpha_ppm"],
                                       "delta_ppm": out["delta_ppm"], "n_cal": out["n_cal"], "cal_sha256": cal_sha256},
                                      sort_keys=True)
        return self._store(out)

    @gl.public.write
    def decide(self, name: str, items_text: str) -> dict:
        raw = self.calib.get(str(name))
        if raw is None:
            _fail("unknown calibration name")
        c = json.loads(raw)
        if not isinstance(items_text, str) or len(items_text) > MAX_TEXT:
            _fail("items_text must be text of at most %d characters" % MAX_TEXT)
        try:
            out = df_decide(items_text, c["kind"], int(c["threshold"]))
        except ValueError as e:
            _fail(str(e))
        out["name"] = name
        out["cal_sha256"] = c["cal_sha256"]
        return self._store(out)

    @gl.public.view
    def get_calibration(self, name: str) -> str:
        raw = self.calib.get(str(name))
        return "" if raw is None else str(raw)

    @gl.public.view
    def get_last(self) -> str:
        return str(self.last)
