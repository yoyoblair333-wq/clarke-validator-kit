"""S4: deliberately wrong calculators must fail at least one pre-registered vector.

Each control loads a fresh copy of calc.py and breaks one thing a reader of
Part 4 could plausibly get wrong. A control that passes every vector would
mean the vectors cannot tell that mistake apart, so the test fails.
"""
import importlib.util
import math
import os
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [HERE]
import vectorcheck  # noqa: E402

CALC = os.path.join(HERE, "..", "calc.py")


def fresh():
    spec = importlib.util.spec_from_file_location("calc_mutant", CALC)
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


def nc_gross_as_net(m):
    """Treats '1.5x returned' as a net reward of 1.5 (zeta + 1)."""
    t0, e0 = m.threshold, m.expected_value
    def shift(d):
        d = dict(d)
        d["zeta"] = float(d.get("zeta", 0)) + 1
        return d
    m.threshold = lambda d: t0(shift(d))
    m.expected_value = lambda d: e0(shift(d))
    m.FUNCTIONS["threshold"] = m.threshold
    m.FUNCTIONS["expected_value"] = m.expected_value


def nc_no_appeal_N_minus_1(m):
    e0 = m.entry
    def entry(d):
        o = e0(d)
        o["no_appeal"] = (1 - o["p"]) ** (int(d["N"]) - 1)
        return o
    m.FUNCTIONS["entry"] = entry


def nc_ladder_plus_one(m):
    def ladder(d=None):
        out, n = [], m.FIRST_NORMAL
        for _ in range(m.LADDER_RUNGS):
            out.append(n + 1)
            n = 2 * n + 1
        r = out[-1] / out[0]
        return {"ladder": out, "ratio": r, "ratio_1dp": round(r, 1), "ratio_0dp": round(r)}
    m.ladder = ladder
    m.FUNCTIONS["ladder"] = ladder


def nc_availability_no_complement(m):
    a0 = m.availability
    def availability(d):
        o = a0(d)
        o["A"] = o["below_one"] ** int(d["N"])
        return o
    m.FUNCTIONS["availability"] = availability


def nc_chi_union(m):
    def credibility(d):
        a, c = float(d["a"]), float(d["c"])
        if not (0 <= a <= 1 and 0 <= c <= 1):
            raise m.CalcError("PROB_OUT_OF_RANGE")
        return {"chi": a + c - a * c, "fail_no_appeal": 1 - a, "fail_not_corrected": a * (1 - c)}
    m.FUNCTIONS["credibility"] = credibility


def nc_capital_ignores_funding(m):
    d0 = m.decide
    def decide(d):
        o = d0(d)
        o["affordable"] = float(d["K"]) >= float(d["B"])
        o["capital_needed"] = float(d["B"])
        o["appeal"] = o["affordable"] and o["worthwhile"]
        return o
    m.FUNCTIONS["decide"] = decide


def nc_capital_strict(m):
    d0 = m.decide
    def decide(d):
        o = d0(d)
        o["affordable"] = float(d["K"]) > o["capital_needed"]
        o["appeal"] = o["affordable"] and o["worthwhile"]
        return o
    m.FUNCTIONS["decide"] = decide
    a0 = m.afford_rung
    def afford_rung(d):
        K, W, f = float(d["K"]), float(d["W"]), float(d.get("f", 0))
        best, jury, bond = 0, 0, 0.0
        for i, n in enumerate(m.ladder()["ladder"]):
            if n * W + f < K:
                best, jury, bond = i + 1, n, n * W
        return {"max_rung": best, "max_jury": jury, "bond": bond}
    m.FUNCTIONS["afford_rung"] = afford_rung


def nc_regimes_swapped(m):
    e0 = m.entry
    def entry(d):
        N, v, s, g = int(d["N"]), float(d["v"]), float(d["s"]), float(d["g"])
        if g >= v + s:
            return dict(e0(dict(d, g=0.0)), regime="full")   # wrong way round
        if g <= s / N:
            return dict(e0(dict(d, g=v + s)), regime="none")
        return e0(d)
    m.FUNCTIONS["entry"] = entry


def nc_private_value_sign(m):
    t0 = m.threshold
    def threshold(d):
        d2 = dict(d)
        d2["x"] = -float(d.get("x", 0))
        return t0(d2)
    m.threshold = threshold
    m.FUNCTIONS["threshold"] = threshold


def nc_ratio_missing_N(m):
    def _ratio(p, N):
        if p == 0:
            return 1.0
        if p == 1:
            return 1.0
        return -math.expm1(N * math.log1p(-p)) / p
    m._ratio = _ratio


def nc_crude_normal(m):
    m.norm_cdf = lambda z: 1 / (1 + math.exp(-1.702 * z))


def nc_ignore_V(m):
    t0 = m.threshold
    def threshold(d):
        return t0(dict(d, V=0))
    m.threshold = threshold
    m.FUNCTIONS["threshold"] = threshold


CONTROLS = [nc_gross_as_net, nc_no_appeal_N_minus_1, nc_ladder_plus_one,
            nc_availability_no_complement, nc_chi_union, nc_capital_ignores_funding,
            nc_capital_strict, nc_regimes_swapped, nc_private_value_sign,
            nc_ratio_missing_N, nc_crude_normal, nc_ignore_V]


def run_controls():
    out = {}
    for c in CONTROLS:
        m = fresh()
        c(m)
        res = vectorcheck.check_all(lambda L, m=m: [m.run(f, i) for f, i in L])
        out[c.__name__] = sorted(r[0] for r in res if r[2])
    return out


class TestNegativeControls(unittest.TestCase):
    def test_every_control_is_caught(self):
        out = run_controls()
        self.assertGreaterEqual(len(out), 8)
        for name, failed in out.items():
            self.assertTrue(failed, f"{name} passed every vector")


if __name__ == "__main__":
    for k, v in run_controls().items():
        print(f"{k}: caught by {len(v)} vectors, e.g. {v[:4]}")
