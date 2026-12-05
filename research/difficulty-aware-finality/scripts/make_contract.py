"""Assemble contracts/difficulty_finality.py: SDK header + the verbatim body of dfin/core.py + the contract class.
tests/test_contract.py checks that the embedded core is byte-identical to dfin/core.py."""
import os

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CORE = open(os.path.join(ROOT, "dfin", "core.py")).read()
BODY = CORE[CORE.index("\nS = 1_000_000\n") + 1:]

HEAD = '''# { "Depends": "py-genlayer:1jb45aa8ynh2a9c9xn3b7qqh8sm5q93hwfp7jqmwsfhh8jpz09h6" }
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
'''

TAIL = '''# ---- END verbatim copy ----


def df_rows(text: str, header: str, width: int) -> list:
    lines = [ln.strip() for ln in text.strip().splitlines() if ln.strip()]
    if not lines or lines[0] != header:
        raise ValueError("text must start with " + header)
    if len(lines) - 1 > MAX_LINES or len(lines) < 2:
        raise ValueError("between 1 and %d data lines" % MAX_LINES)
    out = []
    for ln in lines[1:]:
        p = ln.split(" ")
        if len(p) != width or not all(re.fullmatch(r"\\d{1,6}", x) for x in p):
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
'''


def main():
    open(os.path.join(ROOT, "contracts", "difficulty_finality.py"), "w").write(HEAD + BODY + TAIL)


if __name__ == "__main__":
    main()
