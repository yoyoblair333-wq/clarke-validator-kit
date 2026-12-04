# { "Depends": "py-genlayer:1jb45aa8ynh2a9c9xn3b7qqh8sm5q93hwfp7jqmwsfhh8jpz09h6" }
"""
PeerScores: GenLayer validators score GenLayer validators by peer prediction
============================================================================

A peer-prediction score uses only how an agent's reports co-vary with its peers' reports on the same items;
it never sees a gold label. This contract computes the Correlated Agreement score (Shnayder, Agarwal,
Frongillo and Parkes, EC 2016) for every seat in a report matrix, on chain, in exact integer arithmetic.

    post_matrix(matrix_csv, matrix_sha256)
        SHA-256 of `matrix_csv` must equal `matrix_sha256` (otherwise the call reverts). The matrix is parsed
        and stored with its hash. Format: header "item,seat,report,kind", then one row per report, all
        non-negative integers; kind 0 = real validator seat, 1 = probe (synthetic seat: scored against real
        peers, never used as anyone's peer or to estimate Delta).
    compute()
        Re-hashes the stored matrix, then for every seat:
          Delta(x,y) = P(x,y) - P(x)P(y) over ordered pairs of distinct real reports on one item;
          S(x,y) = 1 iff N*n(x,y) > n(x)*n(y)  (integers, no division);
          pair score on item t with real peer j = S(r_i, r_j) - sum S(x,y) f_i^{-t}(x) f_j^{-t}(y),
          where f^{-t} is the agent's report frequency over its other items (pair skipped if either
          agent has no other item); score = mean pair score, kept as an exact reduced fraction and published
          as floor(score * 10^6) ("ppm"). No float is ever created, so every node computes identical bytes,
          and calldata (which cannot encode floats) carries the result.
        Returns and stores {"matrix_sha256", "rows", "items", "pairs", "S", "scores": ["seat:ppm:pairs:items"]}.

Everything is deterministic; validators re-execute it and agree only on identical results.
Caller errors start with [EXPECTED]. SDK target: GenVM v0.2.16 Python SDK.
"""

from genlayer import *

import hashlib
import json
import math
import re

ERR = "[EXPECTED]"
MAX_MATRIX = 60000
MAX_ROWS = 8000
SCALE = 1000000


def pp_sha256(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def pp_parse(matrix_csv: str) -> list:
    """Matrix text -> list of [item, seat, report, kind] integer rows. Raises ValueError if malformed."""
    lines = [ln.strip() for ln in matrix_csv.strip().splitlines() if ln.strip()]
    if not lines or lines[0] != "item,seat,report,kind":
        raise ValueError("matrix must start with the header item,seat,report,kind")
    rows = []
    seen = {}
    for ln in lines[1:]:
        parts = ln.split(",")
        if len(parts) != 4 or not all(re.fullmatch(r"\d{1,6}", p) for p in parts):
            raise ValueError("each row must be four non-negative integers")
        r = [int(p) for p in parts]
        if r[3] not in (0, 1):
            raise ValueError("kind must be 0 (real) or 1 (probe)")
        key = (r[0], r[1])
        if key in seen:
            raise ValueError("duplicate (item, seat)")
        if seen.get(("k", r[1]), r[3]) != r[3]:
            raise ValueError("a seat must be real or probe, not both")
        seen[key] = 1
        seen[("k", r[1])] = r[3]
        rows.append(r)
    if not rows or len(rows) > MAX_ROWS:
        raise ValueError("matrix must have 1-%d rows" % MAX_ROWS)
    return rows


def pp_add(acc: list, p: int, q: int) -> list:
    """acc + p/q as a reduced fraction [num, den] (den > 0)."""
    num = acc[0] * q + p * acc[1]
    den = acc[1] * q
    g = math.gcd(num, den)
    if g > 1:
        num //= g
        den //= g
    return [num, den]


def pp_ca(rows: list) -> dict:
    """Correlated Agreement scores, exact. Same algorithm as the study's pps/ca.py (tests assert equality)."""
    by_item = {}
    cnt = {}
    tot = {}
    for item, seat, rep, kind in rows:
        by_item.setdefault(item, []).append((seat, rep, kind))
        cnt.setdefault(seat, {})
        cnt[seat][rep] = cnt[seat].get(rep, 0) + 1
        tot[seat] = tot.get(seat, 0) + 1
    signals = sorted({r[2] for r in rows})
    n = {}
    for x in signals:
        for y in signals:
            n[(x, y)] = 0
    for item in by_item:
        real = [rep for seat, rep, kind in by_item[item] if kind == 0]
        for a in range(len(real)):
            for b in range(len(real)):
                if a != b:
                    n[(real[a], real[b])] += 1
    big_n = sum(n.values())
    nx = {}
    for x in signals:
        nx[x] = sum(n[(x, y)] for y in signals)
    s = {}
    for x in signals:
        for y in signals:
            s[(x, y)] = 1 if big_n * n[(x, y)] > nx[x] * nx[y] else 0
    acc = {}
    npairs = {}
    nitems = {}
    for item in sorted(by_item):
        reps = by_item[item]
        peers = [(seat, rep) for seat, rep, kind in reps if kind == 0]
        for a, ra, ka in reps:
            if tot[a] < 2:
                continue
            used = False
            for b, rb in peers:
                if b == a or tot[b] < 2:
                    continue
                pen = 0
                for x in signals:
                    fa = cnt[a].get(x, 0) - (1 if ra == x else 0)
                    if fa == 0:
                        continue
                    for y in signals:
                        if s[(x, y)]:
                            pen += fa * (cnt[b].get(y, 0) - (1 if rb == y else 0))
                cur = acc.get(a, [0, 1])
                cur = pp_add(cur, s[(ra, rb)], 1)
                cur = pp_add(cur, -pen, (tot[a] - 1) * (tot[b] - 1))
                acc[a] = cur
                npairs[a] = npairs.get(a, 0) + 1
                used = True
            if used:
                nitems[a] = nitems.get(a, 0) + 1
    scores = []
    for a in sorted(acc):
        num, den = acc[a][0], acc[a][1] * npairs[a]
        scores.append("%d:%d:%d:%d" % (a, (num * SCALE) // den, npairs[a], nitems[a]))
    s_txt = "".join(str(s[(x, y)]) for x in signals for y in signals)
    return {"items": len(by_item), "pairs": big_n, "S": s_txt, "signals": "".join(str(x) for x in signals),
            "scores": scores}


def _fail(msg: str):
    raise gl.vm.UserError(ERR + " " + msg)


class PeerScores(gl.Contract):
    matrix: str
    matrix_sha256: str
    result: str
    computations: u256

    def __init__(self):
        self.matrix = ""
        self.matrix_sha256 = ""
        self.result = ""
        self.computations = u256(0)

    @gl.public.write
    def post_matrix(self, matrix_csv: str, matrix_sha256: str) -> dict:
        if not isinstance(matrix_csv, str) or len(matrix_csv) > MAX_MATRIX:
            _fail("matrix must be text of at most %d characters" % MAX_MATRIX)
        if not re.fullmatch(r"[0-9a-f]{64}", str(matrix_sha256 or "")):
            _fail("matrix_sha256 must be 64 lowercase hex characters")
        if pp_sha256(matrix_csv) != matrix_sha256:
            _fail("matrix does not match matrix_sha256")
        try:
            rows = pp_parse(matrix_csv)
        except ValueError as e:
            _fail(str(e))
        self.matrix = matrix_csv
        self.matrix_sha256 = matrix_sha256
        self.result = ""
        return {"matrix_sha256": matrix_sha256, "rows": len(rows)}

    @gl.public.write
    def compute(self) -> dict:
        if not self.matrix:
            _fail("no matrix posted")
        text = str(self.matrix)
        if pp_sha256(text) != str(self.matrix_sha256):
            _fail("stored matrix does not match its hash")
        rows = pp_parse(text)
        out = pp_ca(rows)
        out["matrix_sha256"] = str(self.matrix_sha256)
        out["rows"] = len(rows)
        self.computations = u256(int(self.computations) + 1)
        out["computation"] = int(self.computations)
        self.result = json.dumps(out, sort_keys=True)
        return out

    @gl.public.view
    def get_result(self) -> str:
        return str(self.result)

    @gl.public.view
    def get_matrix_sha256(self) -> str:
        return str(self.matrix_sha256)
