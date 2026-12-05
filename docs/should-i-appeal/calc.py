#!/usr/bin/env python3
"""Should I appeal? A calculator for GenLayer appellants, built on the closed
forms of Part 4 ("Multi-Agent Appeal Games in Aggregate Disambiguation
Systems", GenLayerLabs Research, August 2026; PDF sha256 68f7f4da...f78a).

Standard library only. The same functions, in the same order of operations,
are in index.html (between the CALC-CORE markers); verify.py runs both and
checks that they agree.

Examples
  python3 calc.py decide --q 0.8 --B 100 --zeta 0.5 --K 500
  python3 calc.py decide --q 0.55 --B 100 --zeta 1.5 --f 30 --K 120
  python3 calc.py entry --N 10 --v 1 --s 0.3 --g 0.4
  python3 calc.py availability --B 200 --N 5
  python3 calc.py afford_rung --K 1000 --W 2
  python3 calc.py credibility --a 0.6 --c 0.75
  python3 calc.py report --q 0.8 --B 100 --zeta 0.5 --K 500 --N 3 --W 10
  echo '{"fn":"threshold","input":{"B":1,"zeta":0.5}}' | python3 calc.py --jsonl

Theorem references (page = printed page of the Part 4 PDF):
  eq. (1) p.11; Cor C.3 p.13; Thm C.2 p.13; Prop C.4 p.13; Thm D.2 p.14;
  Prop D.3 p.14; Prop D.5 p.15 (eq. 4, eq. 5, ladder table); Prop E.7 p.17.
"""
import argparse
import json
import math
import sys

VERSION = "1.0.0"
LADDER_RUNGS = 8           # table p.15: 8 validator-appeal juries
FIRST_NORMAL = 5           # first normal committee; appeal jury = normal + 2
BISECTION_STEPS = 100      # Theorem D.2 interior root, from [0, 1]
ZETA_PART4 = 0.5           # "returns 1.5B": net reward B/2 (Part 4 §4.1 p.7, §F.2 p.19)
ZETA_DOCS = 1.5            # "2.5x the bond in total" (genlayer-docs@264e880 appeal-process.mdx:64)


class CalcError(Exception):
    def __init__(self, code):
        super().__init__(code)
        self.code = code


# ---------------------------------------------------------------- checks
def _num(d, k, default=None):
    v = d.get(k, default)
    if v is None:
        raise CalcError("MISSING_" + k.upper())
    v = float(v)
    if not math.isfinite(v):
        raise CalcError("NOT_FINITE")
    return v


def _nonneg(d, k, default=0.0):
    v = _num(d, k, default)
    if v < 0:
        raise CalcError("NEGATIVE_INPUT")
    return v


def _pos_B(d, k="B"):
    v = _num(d, k)
    if not v > 0:
        raise CalcError("B_NOT_POSITIVE")
    return v


def _prob(d, k, code="PROB_OUT_OF_RANGE"):
    v = _num(d, k)
    if v < 0 or v > 1:
        raise CalcError(code)
    return v


def _int_at_least(d, k, lo):
    v = _num(d, k)
    if v != math.floor(v) or v < lo:
        raise CalcError("N_TOO_SMALL")
    return int(v)


# ------------------------------------------ eq. (1) p.11, eq. (4) p.15
def _payoff_terms(d):
    B = _pos_B(d)
    zeta = _nonneg(d, "zeta")
    m0 = _nonneg(d, "m0")
    lam = _nonneg(d, "lam")
    f = _nonneg(d, "f")
    V = _nonneg(d, "V")
    x = _num(d, "x", 0.0)
    return B, zeta, m0, lam, x, f, V


def _band(q_star):
    if q_star <= 0:
        return "always"
    if q_star >= 1:
        return "never"
    return "depends"


def threshold(d):
    """Break-even belief. f = V = 0: eq. (4) Prop D.5 p.15; additionally
    lam = x = 0, zeta = 1/2: Cor C.3 p.13, 2/3 + 2 m0 / (3 B)."""
    B, zeta, m0, lam, x, f, V = _payoff_terms(d)
    q_star = (B * (1 + lam) + m0 + f - x) / (B * (1 + zeta) + V)
    return {"q_star": q_star, "band": _band(q_star)}


def expected_value(d):
    """U(q) = q zeta B - (1 - q) B + x + q V - m0 - lam B - f (eq. (1) p.11)."""
    B, zeta, m0, lam, x, f, V = _payoff_terms(d)
    q = _prob(d, "q", "Q_OUT_OF_RANGE")
    U = q * zeta * B - (1 - q) * B + x + q * V - m0 - lam * B - f
    return {"U": U}


def decide(d):
    t = threshold(d)
    u = expected_value(d)
    B = _pos_B(d)
    f = _nonneg(d, "f")
    K = _nonneg(d, "K")
    need = B + f
    affordable = K >= need                  # Prop D.5 p.15: K_i >= B (+ f: docs charge)
    worthwhile = u["U"] > 0                 # strict, eq. (4)
    return {"q_star": t["q_star"], "band": t["band"], "U": u["U"],
            "capital_needed": need, "affordable": affordable,
            "worthwhile": worthwhile, "appeal": affordable and worthwhile}


# --------------------------------------------- Thm C.2 p.13, Prop C.4 p.13
def calibrated_reward(d):
    q = _num(d, "q_target")
    if not (q > 0 and q < 1):
        raise CalcError("Q_OUT_OF_RANGE")
    B = _pos_B(d)
    m = _nonneg(d, "m")
    R = ((1 - q) * B + m) / q
    return {"R": R, "zeta": R / B}


def misspec_regret(d):
    kappa = _num(d, "kappa")
    if not kappa > 0:
        raise CalcError("NEGATIVE_INPUT")
    t = _prob(d, "t", "Q_OUT_OF_RANGE")
    q = _prob(d, "q_star", "Q_OUT_OF_RANGE")
    return {"regret": kappa / 2 * (t - q) ** 2}


# ----------------------------------------------- ladder, table p.15
def ladder(d=None):
    out = []
    n = FIRST_NORMAL
    for _ in range(LADDER_RUNGS):
        out.append(n + 2)
        n = 2 * n + 1
    ratio = out[-1] / out[0]
    return {"ladder": out, "ratio": ratio,
            "ratio_1dp": math.floor(ratio * 10 + 0.5) / 10,
            "ratio_0dp": math.floor(ratio + 0.5)}


def afford_rung(d):
    K = _nonneg(d, "K")
    W = _num(d, "W")
    if not W > 0:
        raise CalcError("B_NOT_POSITIVE")
    f = _nonneg(d, "f")
    best, jury, bond = 0, 0, 0.0
    rungs = ladder()["ladder"]
    for i in range(len(rungs)):
        b = rungs[i] * W
        if b + f <= K:
            best, jury, bond = i + 1, rungs[i], b
    return {"max_rung": best, "max_jury": jury, "bond": bond}


# ----------------------------------------------- Theorem D.2 p.14
def _ratio(p, N):
    """(1 - (1-p)^N) / (N p), continuously extended to 1 at p = 0."""
    if p == 0:
        return 1.0
    if p == 1:
        return 1.0 / N
    return -math.expm1(N * math.log1p(-p)) / (N * p)


def _advantage(p, N, v, s, g):
    return v * (1 - p) ** (N - 1) - g + s * _ratio(p, N)


def entry(d):
    N = _int_at_least(d, "N", 2)
    v = _nonneg(d, "v")
    s = _nonneg(d, "s")
    g = _nonneg(d, "g")
    if not v + s > 0:
        raise CalcError("V_PLUS_S_NOT_POSITIVE")
    if g >= v + s:
        p, regime = 0.0, "none"
    elif g <= s / N:
        p, regime = 1.0, "full"
    else:
        lo, hi = 0.0, 1.0
        for _ in range(BISECTION_STEPS):
            mid = (lo + hi) / 2
            if _advantage(mid, N, v, s, g) > 0:
                lo = mid
            else:
                hi = mid
        p, regime = (lo + hi) / 2, "interior"
    if p == 1.0:
        no_appeal, others = 0.0, 1.0
        redundant = N - 1.0
    else:
        L = math.log1p(-p)
        no_appeal = math.exp(N * L)
        redundant = N * p + math.expm1(N * L)
        others = -math.expm1((N - 1) * L)
    return {"regime": regime, "p": p, "no_appeal": no_appeal, "redundant": redundant,
            "redundant_over_N": redundant / N, "others_appeal": others,
            "win_if_submit": _ratio(p, N)}


# ----------------------------------------------- Prop D.3 p.14
def allpay(d):
    N = _int_at_least(d, "N", 2)
    s = _nonneg(d, "s")
    return {"mean_bid": s / N, "total": s}


# ----------------------------------------------- Prop D.5 eq. (5) p.15
def _erfc(t):
    if t < 0:
        return 2 - _erfc(-t)
    if t < 3:
        # erf(t) = 2/sqrt(pi) exp(-t^2) sum_n (2t^2)^n t / (1*3*...*(2n+1))
        term = t
        total = t
        n = 0
        while n < 200:
            n += 1
            term = term * 2 * t * t / (2 * n + 1)
            total += term
            if term < 1e-17 * total:
                break
        return 1 - 2 / math.sqrt(math.pi) * math.exp(-t * t) * total
    # continued fraction, evaluated backward with a fixed depth
    k = t
    n = 80
    while n >= 1:
        k = t + (n / 2) / k
        n -= 1
    return math.exp(-t * t) / (math.sqrt(math.pi) * k)


def norm_cdf(z):
    return 0.5 * _erfc(-z / math.sqrt(2))


def availability(d):
    B = _pos_B(d)
    N = _int_at_least(d, "N", 1)
    median = _num(d, "median", 100.0)
    sigma = _num(d, "sigma", 1.0)
    if not (median > 0 and sigma > 0):
        raise CalcError("B_NOT_POSITIVE")
    below = norm_cdf(math.log(B / median) / sigma)
    return {"A": 1 - below ** N, "below_one": below}


# ----------------------------------------------- Prop E.7 eq. (6) p.17
def credibility(d):
    a = _prob(d, "a")
    c = _prob(d, "c")
    return {"chi": a * c, "fail_no_appeal": 1 - a, "fail_not_corrected": a * (1 - c)}


def credibility_counts(d):
    E = _num(d, "E")
    A = _num(d, "A")
    C = _num(d, "C")
    ok = (E > 0 and A > 0 and C >= 0 and C <= A and A <= E
          and E == math.floor(E) and A == math.floor(A) and C == math.floor(C))
    if not ok:
        raise CalcError("COUNTS_INVALID")
    return {"a_hat": A / E, "c_hat": C / A, "chi_hat": C / E}


FUNCTIONS = {
    "threshold": threshold, "expected_value": expected_value, "decide": decide,
    "calibrated_reward": calibrated_reward, "misspec_regret": misspec_regret,
    "ladder": ladder, "afford_rung": afford_rung, "entry": entry, "allpay": allpay,
    "availability": availability, "credibility": credibility,
    "credibility_counts": credibility_counts,
}


def run(fn, inp):
    try:
        return FUNCTIONS[fn](dict(inp or {}))
    except CalcError as e:
        return {"error": e.code}


# ----------------------------------------------- plain-English report
def _pct(x):
    return f"{100 * x:.1f}%"


def report(a):
    base = {k: getattr(a, k) for k in ("q", "B", "zeta", "m0", "lam", "x", "f", "V", "K")
            if getattr(a, k) is not None}
    base.setdefault("zeta", ZETA_PART4)
    lines = []
    r = run("decide", base)
    if "error" in r:
        return "Error: " + r["error"]
    lines.append(f"Return multiple: success pays back the bond plus {base['zeta']:g}x the bond "
                 f"({1 + base['zeta']:g}x in total).")
    lines.append(f"Break-even belief: {_pct(r['q_star'])} "
                 "[Part 4 eq. (4), Prop D.5 p.15; Cor C.3 p.13]")
    lines.append(f"Your belief: {_pct(base['q'])}. Expected value of appealing: {r['U']:.4g} "
                 "[eq. (1) p.11]")
    lines.append(f"Cash needed now: {r['capital_needed']:.4g} (bond + funding); "
                 f"you have {base.get('K', 0):.4g}: {'enough' if r['affordable'] else 'NOT enough'} "
                 "[Prop D.5 p.15]")
    verdict = "APPEAL" if r["appeal"] else ("DON'T APPEAL" if not r["worthwhile"] else
                                             "WORTH IT BUT UNAFFORDABLE")
    lines.append(f"Verdict under the model: {verdict}")
    other = run("threshold", dict(base, zeta=ZETA_DOCS if base["zeta"] == ZETA_PART4 else ZETA_PART4))
    if "error" not in other:
        lines.append(f"Under the other return reading the break-even belief would be {_pct(other['q_star'])}.")
    if a.N and a.N >= 2:
        s = max(0.0, r["U"] - base.get("x", 0.0))
        e = run("entry", {"N": a.N, "v": max(base.get("x", 0.0), 0.0) + (a.v_extra or 0.0),
                          "s": s, "g": a.g or 0.0})
        if "error" not in e:
            lines.append(f"With {a.N} likely appellants (Theorem D.2 p.14): each submits with "
                         f"probability {_pct(e['p'])}; nobody appeals {_pct(e['no_appeal'])}; "
                         f"someone else does {_pct(e['others_appeal'])}.")
    if a.W:
        ar = run("afford_rung", {"K": base.get("K", 0), "W": a.W, "f": base.get("f", 0)})
        if "error" not in ar:
            lines.append(f"Ladder (table p.15): your cash covers validator appeals up to rung "
                         f"{ar['max_rung']} of 8 (jury {ar['max_jury']}, bond {ar['bond']:.4g}).")
    lines.append("Model: risk-neutral, one appellant's own numbers; see LIMITATIONS.md.")
    return "\n".join(lines)


def main(argv=None):
    ap = argparse.ArgumentParser(description="Should I appeal? (Part 4 closed forms)")
    ap.add_argument("fn", nargs="?", choices=sorted(FUNCTIONS) + ["report"])
    ap.add_argument("--jsonl", action="store_true",
                    help="read {fn, input} JSON objects, one per line, from stdin")
    for k in ("q", "B", "zeta", "m0", "lam", "x", "f", "V", "K", "W", "v", "s", "g", "a", "c",
              "E", "A", "C", "median", "sigma", "q_target", "m", "kappa", "t", "q_star", "v_extra"):
        ap.add_argument("--" + k, type=float)
    ap.add_argument("--N", type=int)
    a = ap.parse_args(argv)
    if a.jsonl:
        for line in sys.stdin:
            line = line.strip()
            if line:
                o = json.loads(line)
                print(json.dumps(run(o["fn"], o.get("input", {}))))
        return 0
    if a.fn is None:
        ap.print_help()
        return 2
    if a.fn == "report":
        print(report(a))
        return 0
    inp = {k: v for k, v in vars(a).items() if v is not None and k not in ("fn", "jsonl")}
    print(json.dumps(run(a.fn, inp), indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main())
