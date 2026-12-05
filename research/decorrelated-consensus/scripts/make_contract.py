"""Assemble contracts/decorr_consensus.py: SDK header + the verbatim body of decor/core.py + the contract class.
tests/test_contract.py checks that the embedded core is byte-identical to decor/core.py."""
import os

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CORE = open(os.path.join(ROOT, "decor", "core.py")).read()
BODY = CORE[CORE.index("\nS = 1_000_000\n") + 1:]

HEAD = '''# { "Depends": "py-genlayer:1jb45aa8ynh2a9c9xn3b7qqh8sm5q93hwfp7jqmwsfhh8jpz09h6" }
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
'''

TAIL = '''# ---- END verbatim copy ----


def dc_parse(text: str) -> tuple:
    lines = [ln.strip() for ln in text.strip().splitlines() if ln.strip()]
    if len(lines) < 2 or lines[0] != "DECORR-LEDGER v1":
        raise ValueError("ledger must start with DECORR-LEDGER v1")
    m0 = re.fullmatch(r"units (\\d{1,3})", lines[1])
    if not m0:
        raise ValueError("second line must be: units <m>")
    m = int(m0.group(1))
    if m < 2 or m > MAX_UNITS:
        raise ValueError("units out of range")
    pairs, can = {}, {}
    for ln in lines[2:]:
        p = ln.split(" ")
        if p[0] == "P" and len(p) == 5 and all(re.fullmatch(r"\\d{1,7}", x) for x in p[1:]):
            a, b, n, d = (int(x) for x in p[1:])
            if not (a < b < m) or d > n or (a, b) in pairs:
                raise ValueError("bad pair line")
            pairs[(a, b)] = (n, d)
        elif p[0] == "C" and len(p) == 4 and all(re.fullmatch(r"\\d{1,7}", x) for x in p[1:]):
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
        if not re.fullmatch(r"\\d{1,12}(,\\d{1,12}){1,63}", str(weights_csv or "")):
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
'''


def main():
    out = HEAD + BODY + TAIL
    open(os.path.join(ROOT, "contracts", "decorr_consensus.py"), "w").write(out)


if __name__ == "__main__":
    main()
