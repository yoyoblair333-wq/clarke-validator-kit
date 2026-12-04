"""Operator side, off-chain: solve each generated question and write the grading rubric.

The contract never runs this file. The operator commits keccak(rubric) when it opens the round
(before any answer exists) and reveals the rubric after the reveal deadline; the contract checks
the hash. Anyone can re-run these solvers on the public parameters to audit the rubric."""
import os
import sys
from datetime import date, timedelta
from fractions import Fraction

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import sealedbench as sb  # noqa: E402


def tank(p):
    a, b, c = p["a"], p["b"], p["c"]
    t = 1 / (Fraction(1, a) + Fraction(1, b) - Fraction(1, c))
    return t


def notice(p):
    d = date.fromisoformat(p["start"])
    hol = set(p["holidays"])
    left = p["n"]
    while left:
        d += timedelta(days=1)
        if d.weekday() < 5 and d.isoformat() not in hol:
            left -= 1
    return d.isoformat()


def notice_calendar(p):
    return (date.fromisoformat(p["start"]) + timedelta(days=p["n"])).isoformat()


def trace(p, extra=0):
    x = p["x0"]
    for i in range(p["n"] + extra):
        if i % p["k"] == 0:
            x = x * p["m"] - i
        else:
            x = x + i
    return x


def seating(p):
    sols = [perm for perm in sb.sb_permutations(p["names"])
            if all(sb.sb_seat_clue_true(tuple(c), perm) for c in p["clues"])]
    assert len(sols) == 1, "puzzle must have one solution"
    return sols[0]


def percent100(p):
    return (100 + p["x"]) * (100 - p["y"]) - 10000          # hundredths of a percent


def fmt_pct(v100):
    s = "+" if v100 >= 0 else "-"
    v = abs(v100)
    return "%s%d.%02d%%" % (s, v // 100, v % 100)


def crt(p):
    n = 1
    while not all(n % m == r for m, r in zip(p["m"], p["r"])):
        n += 1
    return n


def mean100(p):
    return sum(p["xs"]) * 100 // len(p["xs"])


def fmt2(v100):
    return "%d.%02d" % (v100 // 100, v100 % 100)


def caesar(word, k):
    return "".join(chr((ord(ch) - 65 + k) % 26 + 65) for ch in word)


def solve(q):
    """-> {"value": first-line answer, "method": one sentence, "accept": other equal forms}"""
    f, p = q["family"], q["p"]
    if f == "tank":
        t = tank(p)
        return {"value": "%d/%d" % (t.numerator, t.denominator),
                "method": "The tank fills at 1/%d + 1/%d - 1/%d = %s of a tank per hour, so it takes the reciprocal, "
                          "%s hours." % (p["a"], p["b"], p["c"], 1 / t, t),
                "accept": "about %.2f hours, or the same value as a mixed number" % float(t)}
    if f == "notice":
        return {"value": notice(p),
                "method": "Counting %d business days from the next business day after %s, skipping weekends and "
                          "the holidays %s, ends on %s." % (p["n"], p["start"], " and ".join(p["holidays"]), notice(p)),
                "accept": "the same date in another clear format"}
    if f == "trace":
        return {"value": str(trace(p)),
                "method": "Stepping through the loop for i = 0 to %d, multiplying by %d and subtracting i when i is "
                          "divisible by %d and adding i otherwise, leaves x = %d." % (p["n"] - 1, p["m"], p["k"], trace(p)),
                "accept": "the number alone"}
    if f == "seating":
        s = seating(p)
        return {"value": s[p["ask"] - 1],
                "method": "The only order that satisfies every clue is %s, so seat %d is %s."
                          % (", ".join(s), p["ask"], s[p["ask"] - 1]),
                "accept": "the name alone"}
    if f == "percent":
        v = percent100(p)
        return {"value": fmt_pct(v),
                "method": "The final price is (1 + %d/100) x (1 - %d/100) = %s%% of the original, a change of %s."
                          % (p["x"], p["y"], fmt2(10000 + v), fmt_pct(v)),
                "accept": "the same value without the plus sign if positive, e.g. %s" % fmt_pct(v).lstrip("+")}
    if f == "crt":
        n = crt(p)
        return {"value": str(n),
                "method": "Checking numbers against all three remainder conditions, the first one that meets them "
                          "all is %d." % n, "accept": "the number alone"}
    if f == "mean":
        m = mean100(p)
        verdict = "RIGHT" if m == p["claim100"] else "WRONG"
        return {"value": "%s, %s" % (verdict, fmt2(m)),
                "method": "The numbers add up to %d and there are %d of them, so the average is %s."
                          % (sum(p["xs"]), len(p["xs"]), fmt2(m)),
                "accept": "the verdict and the average in any order or wording"}
    if f == "caesar":
        return {"value": caesar(p["word"], p["k"]),
                "method": "Moving each letter of %s forward %d places, wrapping after Z, gives %s."
                          % (p["word"], p["k"], caesar(p["word"], p["k"])), "accept": "lower-case letters"}
    raise ValueError(f)


PARTIAL = {
    "tank": "the method is right (add the two filling rates, subtract the drain rate, take the reciprocal) but the "
            "final value is wrong; or the final value is right but there is no explanation",
    "notice": "the method is right (count business days, skipping weekends and both holidays) but the date is off; "
              "or the date is right but there is no explanation",
    "trace": "the explanation steps through the loop correctly but the final number is wrong; or the number is "
             "right but there is no explanation",
    "seating": "the name is right but there is no explanation; or the explanation gives a wrong seating order "
               "while still naming the right person",
    "percent": "the method is right (multiply the two factors) but the final value is wrong; or the value is right "
               "but there is no explanation",
    "crt": "the method is right but the number meets only some of the three conditions; or the number is right "
           "but there is no explanation",
    "mean": "the verdict (RIGHT or WRONG) is correct but the average given is wrong or missing; or both are right "
            "but there is no explanation",
    "caesar": "the method is right but one or two letters are wrong; or the word is right but there is no "
              "explanation",
}


def rubric(questions):
    out = []
    for q in questions:
        s = solve(q)
        out.append({"expected": s["value"],
                    "full": "The first line gives %s (%s is fine) and the explanation is consistent with it."
                            % (s["value"], s["accept"]),
                    "partial": PARTIAL[q["family"]][0].upper() + PARTIAL[q["family"]][1:] + "."})
    return out
