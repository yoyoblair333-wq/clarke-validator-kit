#!/usr/bin/env python3
"""Independent oracle for the pre-registered test vectors.

Written and run BEFORE any calculator code exists. It deliberately uses
different arithmetic from the calculator so the two can disagree:
  * thresholds, expected values, ladder, Theorem C.2 and Proposition E.7
    use exact rational arithmetic (fractions.Fraction);
  * Theorem D.2 uses the *definition* of the submit-minus-wait advantage
    (enumerating the Binomial(N-1, p) number of other submitters) in
    60-digit Decimal arithmetic, solved by 300 bisection steps;
  * Proposition D.5 / Figure 2B use math.erfc from the standard library.

Standard library only. Usage: python3 oracle.py > vectors.json
Every formula is quoted from Part 4 (Lago, Castellana, Nemse, GenLayerLabs
Research, August 2026; PDF sha256 68f7f4da...f78a) with its page.
"""
import json
import math
from decimal import Decimal, getcontext
from fractions import Fraction as F

getcontext().prec = 60


# ---- Eq. (1) p.11, Prop D.5 eq. (4) p.15, Cor C.3 p.13 --------------------
def oracle_threshold(B, zeta, m0=0, lam=0, x=0, f=0, V=0):
    """q* solving U(q) = 0 for U = q*zeta*B - (1-q)*B + x + q*V - m0 - lam*B - f.
    With f = V = 0 this is eq. (4): (1 + lam + (m0 - x)/B) / (1 + zeta)."""
    B, zeta, m0, lam, x, f, V = map(F, (B, zeta, m0, lam, x, f, V))
    return (B * (1 + lam) + m0 + f - x) / (B * (1 + zeta) + V)


def oracle_ev(q, B, zeta, m0=0, lam=0, x=0, f=0, V=0):
    q, B, zeta, m0, lam, x, f, V = map(F, (q, B, zeta, m0, lam, x, f, V))
    return q * zeta * B - (1 - q) * B + x + q * V - m0 - lam * B - f


# ---- Theorem C.2 eq. (3) p.13 ---------------------------------------------
def oracle_calibrated_reward(q_target, B, m=0):
    q_target, B, m = map(F, (q_target, B, m))
    return ((1 - q_target) * B + m) / q_target


# ---- Proposition C.4 p.13 (uniform belief) --------------------------------
def oracle_misspec_regret(kappa, t, q_star):
    kappa, t, q_star = map(F, (kappa, t, q_star))
    return kappa / 2 * (t - q_star) ** 2


# ---- Ladder, table p.15; S1.2 p.21 -----------------------------------------
def oracle_ladder():
    # read off the printed table, not generated
    return [7, 13, 25, 49, 97, 193, 385, 769]


# ---- Theorem D.2 p.14, from the definition ---------------------------------
def _D(p, N, v, s, g):
    """Submit minus wait, enumerating X ~ Binomial(N-1, p) (proof of Thm D.2)."""
    p, v, s, g = Decimal(p), Decimal(v), Decimal(s), Decimal(g)
    sub = Decimal(0)
    wait = Decimal(0)
    for k in range(N):
        w = Decimal(math.comb(N - 1, k)) * p ** k * (1 - p) ** (N - 1 - k)
        sub += w * (v + s / (k + 1) - g)
        wait += w * (v if k > 0 else 0)
    return sub - wait


def oracle_entry(N, v, s, g):
    v_, s_, g_ = Decimal(str(v)), Decimal(str(s)), Decimal(str(g))
    if g_ >= v_ + s_:
        p, regime = Decimal(0), "none"
    elif g_ <= s_ / N:
        p, regime = Decimal(1), "full"
    else:
        lo, hi = Decimal(0), Decimal(1)
        for _ in range(300):
            mid = (lo + hi) / 2
            if _D(mid, N, v_, s_, g_) > 0:
                lo = mid
            else:
                hi = mid
        p, regime = (lo + hi) / 2, "interior"
    no_appeal = (1 - p) ** N
    redundant = N * p - (1 - no_appeal)
    others = 1 - (1 - p) ** (N - 1)
    # E[1/(X+1)] by enumeration
    win = Decimal(0)
    for k in range(N):
        win += Decimal(math.comb(N - 1, k)) * p ** k * (1 - p) ** (N - 1 - k) / (k + 1)
    return dict(regime=regime, p=float(p), no_appeal=float(no_appeal),
                redundant=float(redundant), redundant_over_N=float(redundant / N),
                others_appeal=float(others), win_if_submit=float(win))


# ---- Proposition D.5 eq. (5) p.15; S1.2 p.21 -------------------------------
def oracle_availability(B, N, median=100.0, sigma=1.0):
    z = math.log(B / median) / sigma
    below = 0.5 * math.erfc(-z / math.sqrt(2))
    return 1 - below ** N


# ---- Proposition D.3 p.14 ---------------------------------------------------
def oracle_allpay(N, s):
    s = F(s)
    return dict(mean_bid=s / N, total=s)


# ---- Proposition E.7 eq. (6) p.17 -------------------------------------------
def oracle_credibility(a, c):
    a, c = F(a), F(c)
    return dict(chi=a * c, fail_no_appeal=1 - a, fail_not_corrected=a * (1 - c))


def oracle_credibility_counts(E, A, C):
    return dict(a_hat=F(A, E), c_hat=F(C, A), chi_hat=F(C, E))


def f(x):
    return float(x)


def build():
    V = []

    def add(vid, fn, inp, expect, kind, source, tol=None, note=""):
        V.append(dict(id=vid, fn=fn, input=inp, expect=expect, kind=kind,
                      source=source, tol=tol or {"rel": 1e-9, "abs": 1e-12}, note=note))

    # ---------------- paper-printed numbers (exact) -------------------------
    add("P01", "threshold", dict(B=1, zeta=0.5), {"q_star": f(oracle_threshold(1, F(1, 2)))},
        "paper_exact", "Cor C.3 p.13; §4.1 p.7; §F.2 p.19: 1.5B gross return -> q_private = 2/3",
        note="printed 2/3")
    for i, (m, B) in enumerate([(F(3, 10), 1), (5, 100), (40, 769)]):
        val = oracle_threshold(B, F(1, 2), m0=m)
        assert val == F(2, 3) + 2 * F(m) / (3 * B)
        add(f"P02{'abc'[i]}", "threshold", dict(B=B, zeta=0.5, m0=f(m)), {"q_star": f(val)},
            "paper_exact", "Cor C.3 p.13; §4.1 p.7: threshold 2/3 + 2m/(3B)",
            note="printed formula 2/3 + 2m/(3B)")
    for B in (7, 769, 1e6):
        add(f"P03_B{B:g}", "threshold", dict(B=B, zeta=0.5), {"q_star": f(F(2, 3))},
            "paper_exact", "§F.2 p.19: 'Because B cancels ... does not change this threshold'; §3.2 p.4")
    add("P04", "threshold", dict(B=10, zeta=0.5, lam=0, m0=0, x=0), {"q_star": f(F(2, 3))},
        "paper_exact", "Prop D.5 p.15: 'For the implemented zeta = 1/2, zero private value, and zero participation cost, this reduces to 2/3'")
    add("P05", "ladder", {}, {"ladder": oracle_ladder(), "ratio_1dp": 109.9, "ratio_0dp": 110},
        "paper_exact", "table p.15; S1.2 p.21; Fig 2 p.6; 'about 109.9 times' p.15; 'roughly a 110-fold increase' p.4")
    add("P06", "entry", dict(N=10, v=1, s=0.3, g=0.03), {"regime": "full", "p": 1.0, "redundant": 9.0},
        "paper_exact", "Thm D.2 p.14 (g <= s/N); Fig 1 right p.5 with S1.1 p.21 (N=10, v=1, s=0.3): full entry, 'nine redundant transactions' §3.1 p.4")
    add("P07", "entry", dict(N=10, v=1, s=0.3, g=1.3), {"regime": "none", "p": 0.0, "no_appeal": 1.0},
        "paper_exact", "Thm D.2 p.14 (g >= v+s = 1.3); Fig 1 right p.5")
    add("P08", "availability", dict(B=100, N=1, median=100, sigma=1), {"A": 0.5},
        "paper_exact", "S1.2 p.21: lognormal median 100W -> N=1 availability 0.5 at B=100W")
    add("P09", "allpay", dict(N=4, s=2), {"mean_bid": f(oracle_allpay(4, 2)["mean_bid"]), "total": 2.0},
        "paper_exact", "Prop D.3 p.14: each spends s/N, total expected expenditure equals s")
    add("P10", "credibility_counts", dict(E=40, A=24, C=18),
        {k: f(v) for k, v in oracle_credibility_counts(40, 24, 18).items()},
        "paper_exact", "Prop E.7 p.17: a_hat * c_hat = (A/E)(C/A) = C/E = chi_hat")

    # ---------------- paper figures (digitized reads; companion tolerance) --
    fig1 = {  # (g, field) -> digitized read, from research/parts-2-4-companion/prereg.json
        (0.1, "p"): 0.3600, (0.2, "p"): 0.2400, (0.4, "p"): 0.1497, (0.6, "p"): 0.0962, (1.0, "p"): 0.0324,
        (0.2, "no_appeal"): 0.0632, (0.4, "no_appeal"): 0.2059, (0.6, "no_appeal"): 0.3627,
        (1.0, "no_appeal"): 0.7162, (1.2, "no_appeal"): 0.9043,
        (0.1, "redundant_over_N"): 0.2611, (0.2, "redundant_over_N"): 0.1470,
        (0.4, "redundant_over_N"): 0.0697, (0.6, "redundant_over_N"): 0.0324,
    }
    for (g, fld), read in fig1.items():
        ex = oracle_entry(10, 1, 0.3, g)
        add(f"F1B_{fld}_g{g}", "entry", dict(N=10, v=1, s=0.3, g=g),
            {fld: ex[fld]}, "paper_figure", "Fig 1 right p.5; S1.1 p.21; Thm D.2 p.14",
            tol={"rel": 1e-9, "abs": 1e-12}, note=f"digitized read {read} (±0.015); exact value from definition")
        V[-1]["figure_read"] = {"value": read, "abs": 0.015}
    fig2 = {(1, 10): 0.9867, (1, 30): 0.8847, (1, 50): 0.7549, (1, 100): 0.4983,
            (5, 100): 0.9681, (5, 200): 0.7532, (5, 300): 0.5168, (5, 500): 0.2410,
            (20, 300): 0.9455, (20, 500): 0.6674, (20, 1000): 0.1947}
    for (N, B), read in fig2.items():
        add(f"F2B_N{N}_B{B}", "availability", dict(B=B, N=N, median=100, sigma=1),
            {"A": oracle_availability(B, N)}, "paper_figure", "Fig 2 right p.6; S1.2 p.21; Prop D.5 eq. (5) p.15",
            tol={"rel": 1e-9, "abs": 1e-11}, note=f"digitized read {read} (±0.02)")
        V[-1]["figure_read"] = {"value": read, "abs": 0.02}

    # ---------------- ten worked examples (4 significant figures) ----------
    W = [
        ("W01", "decide", dict(q=0.8, B=100, zeta=0.5, K=500),
         "Part 4 reading (1.5x gross): 80% sure, bond 100"),
        ("W02", "decide", dict(q=0.5, B=100, zeta=1.5, K=500),
         "docs@264e880 reading (2.5x gross): 50% sure, bond 100"),
        ("W03", "decide", dict(q=0.7, B=100, zeta=0.5, m0=10, K=500),
         "cost 10 on bond 100 lifts 2/3 to 0.7333; 70% sure is below it"),
        ("W04", "decide", dict(q=0.55, B=100, zeta=1.5, f=30, K=120),
         "docs reading with 30 induced-work funding; capital 120 < 130 needed"),
        ("W05", "decide", dict(q=0.45, B=100, zeta=0.5, x=40, K=1000),
         "private value 40 from the re-check lowers the threshold to 0.4"),
        ("W06", "decide", dict(q=0.7, B=100, zeta=0.5, lam=0.1, K=1000),
         "10% opportunity cost of locked capital lifts the threshold to 0.7333"),
        ("W07", "decide", dict(q=0.3, B=100, zeta=1.5, f=30, V=200, K=1000),
         "value 200 only if overturned (our substitution x = qV into eq. 1)"),
        ("W08", "entry", dict(N=10, v=1, s=0.3, g=0.4),
         "Fig 1 right slice at g = 0.4"),
        ("W09", "entry", dict(N=3, v=50, s=20, g=30),
         "three likely appellants, value 50 each, prize 20, gas-and-effort 30"),
        ("W10", "availability", dict(B=200, N=5, median=100, sigma=1),
         "Fig 2 right, N=5 at B=200W"),
        ("W11", "credibility", dict(a=0.6, c=0.75),
         "60% of errors appealed, 75% of those corrected"),
    ]
    for vid, fn, inp, story in W:
        if fn == "decide":
            keys = ("B", "zeta", "m0", "lam", "x", "f", "V")
            ta = {k: inp[k] for k in keys if k in inp}
            qs = oracle_threshold(**ta)
            U = oracle_ev(inp["q"], **ta)
            need = F(inp["B"]) + F(inp.get("f", 0))
            afford = F(inp["K"]) >= need
            exp = {"q_star": f(qs), "U": f(U), "capital_needed": f(need), "affordable": afford,
                   "worthwhile": U > 0, "appeal": bool(afford and U > 0)}
        elif fn == "entry":
            exp = oracle_entry(**inp)
        elif fn == "availability":
            exp = {"A": oracle_availability(**inp)}
        else:
            exp = {k: f(v) for k, v in oracle_credibility(**inp).items()}
        add(vid, fn, inp, exp, "worked", story, tol={"sig": 4, "rel": 1e-9, "abs": 1e-12})

    # ---------------- edge cases ------------------------------------------
    add("E01", "decide", dict(q=0.1, B=100, zeta=0.5, x=200, K=100),
        {"q_star": f(oracle_threshold(100, 0.5, x=200)), "worthwhile": True, "appeal": True, "band": "always"},
        "edge", "q* < 0: private value alone pays; appeal whenever affordable (eq. 1 p.11)")
    add("E02", "decide", dict(q=0.99, B=100, zeta=0.5, m0=60, K=1000),
        {"q_star": f(oracle_threshold(100, 0.5, m0=60)), "worthwhile": False, "appeal": False, "band": "never"},
        "edge", "q* > 1 (2/3 + 2m/(3B) > 1): no belief makes it pay (Cor C.3 'whenever that quantity is at most one' p.13)")
    assert oracle_threshold(8, F(1, 2), m0=1) == F(3, 4) and oracle_ev(F(3, 4), 8, F(1, 2), m0=1) == 0
    add("E03", "decide", dict(q=0.75, B=8, zeta=0.5, m0=1, K=8),
        {"q_star": 0.75, "U": 0.0, "worthwhile": False, "appeal": False, "affordable": True, "band": "depends"},
        "edge", "exactly at threshold (2/3 + 2m/(3B) = 3/4, all binary-exact): indifferent; strict '>' in Prop D.5 (4) p.15 -> no; K = B is affordable (K >= B)",
        tol={"rel": 1e-9, "abs": 1e-12})
    add("E04", "decide", dict(q=0.9, B=100, zeta=0.5, K=99.99),
        {"affordable": False, "appeal": False, "worthwhile": True},
        "edge", "worthwhile but capital-infeasible: K < B (Prop D.5 p.15)")
    add("E05", "entry", dict(N=2, v=1, s=0, g=0.5), oracle_entry(2, 1, 0, 0.5),
        "edge", "N = 2, s = 0: pure volunteer's dilemma inside Thm D.2; compare §D p.13 benchmark p = 1 - (k/v)^(1/(N-1)) = 0.5")
    add("E06", "entry", dict(N=10, v=0, s=1, g=0.5), oracle_entry(10, 0, 1, 0.5),
        "edge", "v = 0: only the prize motivates (Thm D.2 p.14)")
    add("E07", "entry", dict(N=10, v=1, s=0.3, g=0.0300000001), oracle_entry(10, 1, 0.3, 0.0300000001),
        "edge", "just above the full-entry boundary s/N (Thm D.2 p.14)")
    add("E08", "entry", dict(N=10, v=1, s=0.3, g=1.2999999), oracle_entry(10, 1, 0.3, 1.2999999),
        "edge", "just below the no-entry boundary v+s (Thm D.2 p.14)")
    add("E09", "availability", dict(B=1e-9, N=3, median=100, sigma=1), {"A": oracle_availability(1e-9, 3)},
        "edge", "tiny bond: everyone can post it (eq. 5 p.15)")
    add("E10", "availability", dict(B=1e7, N=50, median=100, sigma=1), {"A": oracle_availability(1e7, 50)},
        "edge", "huge bond: nobody can (eq. 5 p.15)", tol={"rel": 1e-6, "abs": 1e-15})
    add("E11", "credibility", dict(a=0, c=0.9), {k: f(v) for k, v in oracle_credibility(0, 0.9).items()},
        "edge", "no appeals ever: chi = 0 whatever c (Prop E.7 p.17)")
    add("E12", "afford_rung", dict(K=1000, W=2, f=0), {"max_rung": 7, "max_jury": 385, "bond": 770.0},
        "edge", "ladder p.15: largest validator-appeal jury whose bond n'W fits capital 1000 at W = 2")
    add("E13", "afford_rung", dict(K=13, W=1, f=0), {"max_rung": 2, "max_jury": 13, "bond": 13.0},
        "edge", "capital exactly equal to a rung's bond is enough (K >= B, Prop D.5 p.15)")
    add("E14", "afford_rung", dict(K=6.99, W=1, f=0), {"max_rung": 0, "max_jury": 0, "bond": 0.0},
        "edge", "cannot afford even the first rung (7W)")
    add("E15", "calibrated_reward", dict(q_target=0.4, B=100, m=0),
        {"R": f(oracle_calibrated_reward(F(2, 5), 100)), "zeta": 1.5},
        "edge", "Thm C.2 eq. (3) p.13: the reward that puts the threshold at 0.4 is R = 1.5B (the docs reading)")
    add("E16", "calibrated_reward", dict(q_target=F(2, 3).__float__(), B=100, m=0),
        {"R": 50.0, "zeta": 0.5},
        "edge", "Thm C.2 eq. (3) p.13 at q* = 2/3 gives R = B/2 (the Part 4 §F.2 reading)")
    add("E17", "misspec_regret", dict(kappa=2, t=F(2, 3).__float__(), q_star=0.4),
        {"regret": f(oracle_misspec_regret(2, F(2, 3), F(2, 5)))},
        "edge", "Prop C.4 p.13 (uniform belief): kappa/2 (t - q*)^2 between the two readings")
    # ---------------- invalid inputs: both implementations must refuse ------
    for vid, fn, inp, code in [
        ("X01", "threshold", dict(B=0, zeta=0.5), "B_NOT_POSITIVE"),
        ("X02", "decide", dict(q=1.2, B=10, zeta=0.5, K=10), "Q_OUT_OF_RANGE"),
        ("X03", "entry", dict(N=1, v=1, s=0.3, g=0.1), "N_TOO_SMALL"),
        ("X04", "entry", dict(N=5, v=0, s=0, g=0.1), "V_PLUS_S_NOT_POSITIVE"),
        ("X05", "threshold", dict(B=10, zeta=-0.1), "NEGATIVE_INPUT"),
        ("X06", "credibility", dict(a=1.5, c=0.5), "PROB_OUT_OF_RANGE"),
        ("X07", "credibility_counts", dict(E=0, A=0, C=0), "COUNTS_INVALID"),
        ("X08", "availability", dict(B=100, N=0, median=100, sigma=1), "N_TOO_SMALL"),
    ]:
        add(vid, fn, inp, {"error": code}, "error", "input outside the theorem's hypotheses")
    return V


if __name__ == "__main__":
    out = {
        "schema": "should-i-appeal vectors v1",
        "paper": {"file": "part-4-multi-agent-appeal-games.pdf",
                  "sha256": "68f7f4dae2e666da50624006ad4f77c003bae4c18a95c1a5706f7a4ac554f78a"},
        "docs_pin": "genlayer-docs 264e880c4b432e29166db62d8d6d6266b65ebfd5",
        "vectors": build(),
    }
    print(json.dumps(out, indent=1, sort_keys=False))
