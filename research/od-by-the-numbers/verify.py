"""Independent check of every pre-registered figure.

Shares no code with derive.py and imports nothing from this folder. Standard library
only: integers, fractions.Fraction and decimal.Decimal. Where derive.py solves for a
number, this script instead *certifies* the printed rounding by bracketing it:
e.g. A2 holds iff the exact binomial error is above 1e-6 at 0.060425 and at or below
1e-6 at 0.060435, which is decided with exact integer arithmetic.

Run:  python3 -I verify.py      (exit code 0 = every figure reproduced as classified)
"""
import json
import sys
from decimal import Decimal, getcontext
from fractions import Fraction
from math import comb

getcontext().prec = 80
out = {}


def report(fid, ok, detail):
    out[fid] = {"ok": ok, "detail": detail}
    print(f"{fid}: {'OK ' if ok else 'FAIL'} {detail}")


def tail_le_numerator(n, k_max, a, scale):
    """sum_{k<=k_max} C(n,k) a^k (scale-a)^(n-k): numerator of P(Bin(n, a/scale) <= k_max) over scale^n."""
    b = scale - a
    total = 0
    pa = 1
    pb = b ** n
    for k in range(k_max + 1):
        total += comb(n, k) * pa * pb
        pa *= a
        pb //= b  # exact: pb was b^(n-k)
    return total


def binom_error_le_delta(n, gamma, delta):
    """Exact decision: is P(Bin(n, 1/2+gamma) <= floor(n/2)) <= delta ?  gamma, delta are Fractions."""
    p = Fraction(1, 2) + gamma
    scale = p.denominator
    a = p.numerator
    num = tail_le_numerator(n, n // 2, a, scale)
    return num * delta.denominator <= delta.numerator * scale ** n


# ---- A1: Hoeffding margin rounds to 0.0671 iff 0.06705 <= sqrt(ln(1e6)/3070) < 0.06715
ln = Decimal(10 ** 6).ln()
lo, hi = Decimal("0.06705"), Decimal("0.06715")
ok = lo * lo * 3070 <= ln < hi * hi * 3070
report("A1", ok, f"3070*0.06705^2={lo*lo*3070:.6f} <= ln(1e6)={ln:.6f} < 3070*0.06715^2={hi*hi*3070:.6f}")

# ---- A2: exact margin rounds to 0.06043 iff error(0.060425) > 1e-6 >= error(0.060435)
delta = Fraction(1, 10 ** 6)
above = not binom_error_le_delta(1535, Fraction("0.060425"), delta)
below = binom_error_le_delta(1535, Fraction("0.060435"), delta)
# tighter bracket, for information
tight_lo = not binom_error_le_delta(1535, Fraction("0.0604304"), delta)
tight_hi = binom_error_le_delta(1535, Fraction("0.0604305"), delta)
report("A2", above and below,
       f"error > 1e-6 at 0.060425: {above}; error <= 1e-6 at 0.060435: {below}; "
       f"tighter bracket (0.0604304, 0.0604305]: {tight_lo and tight_hi}")

# ---- A3: ladder from closed forms normal_j = 6*2^j - 1, appeal_j = 6*2^j + 1
ladder = []
for j in range(9):
    ladder += [6 * 2 ** j - 1, 6 * 2 ** j + 1]
ok = ladder[:4] == [5, 7, 11, 13] and ladder[-4:] == [767, 769, 1535, 1537] and len(ladder) == 18
# and the construction rule: each normal = previous normal - leader + previous appeal
ok &= all(ladder[i + 2] == ladder[i] - 1 + ladder[i + 1] for i in range(0, 16, 2))
report("A3", ok, f"{ladder}")

# ---- A4: simulate validator identities on a 1543-member universe
universe = list(range(1543))
unused = set(universe)


def draw(k):
    picked = sorted(unused)[:k]
    if len(picked) < k:
        return None
    unused.difference_update(picked)
    return picked


committee = draw(5)
juries = 0
log = []
while True:
    jury_size = len(committee) + 2
    jury = draw(jury_size)
    if jury is None:
        log.append(f"jury of {jury_size} infeasible: {len(unused)} unused")
        break
    juries += 1
    leader = committee[0]
    committee = [v for v in committee if v != leader] + jury  # survivors minus leader, plus jury
    assert len(set(committee)) == len(committee)
    log.append(f"jury {juries}: {jury_size} -> successor {len(committee)}")
ok = juries == 8 and len(committee) == 1535 and len(unused) == 0
# and 1542 validators would not be enough for the eighth jury
ok &= 5 + sum(6 * 2 ** j + 1 for j in range(8)) == 1543
report("A4", ok, "; ".join(log))

# ---- A5 / B2: strict majority = smallest m with 2m > n
def strict_majority(n):
    m = 0
    while 2 * m <= n:
        m += 1
    return m


report("A5", strict_majority(1535) == 768, f"smallest m with 2m > 1535 is {strict_majority(1535)}")
report("B2", strict_majority(1543) == 772, f"smallest m with 2m > 1543 is {strict_majority(1543)}")


# ---- B1 / B4 / B5: exact fractions, then round half-up to the printed decimals
def pct_round(fr, decimals):
    d = Decimal(fr.numerator) / Decimal(fr.denominator) * 100
    return d.quantize(Decimal(1).scaleb(-decimals), rounding="ROUND_HALF_UP")


def binom_pmf(n, k, p):
    return comb(n, k) * p ** k * (1 - p) ** (n - k)


def err5(gamma):
    p = Fraction(1, 2) + Fraction(gamma)
    return sum(binom_pmf(5, k, p) for k in range(3))


b1 = err5("0.2")
report("B1", str(pct_round(b1, 1)) == "16.3", f"P(Bin(5,7/10)<=2) = {b1} = {float(b1)*100:.4f}%")

rows, ok = [], True
for g, pct, nmin in (("0.10", "31.7", 139), ("0.20", "16.3", 35), ("0.30", "5.8", 16), ("0.40", "0.86", 9), ("0.45", "0.12", 7)):
    e = err5(g)
    dec = len(pct.split(".")[1])
    gd = Decimal(g)
    # smallest integer n with 2*exp(-n g^2 / 2) < 1, i.e. n g^2 / 2 > ln 2
    n = 1
    while not (n * gd * gd / 2 > Decimal(2).ln()):
        n += 1
    good = str(pct_round(e, dec)) == pct and n == nmin
    ok &= good
    rows.append(f"g={g}: {pct_round(e, dec)}% n>={n} {'ok' if good else 'MISMATCH'}")
report("B4", ok, "; ".join(rows))

pa = {"0.7": Fraction(7, 10), "0.3": Fraction(3, 10), "0.2": Fraction(2, 10)}
acc = sum(binom_pmf(4, k, pa["0.7"]) for k in range(2))          # target accept: <2 of 4 agree
rej3 = sum(binom_pmf(4, k, pa["0.3"]) for k in range(2, 5))      # target reject: >=2 of 4 agree
rej2 = sum(binom_pmf(4, k, pa["0.2"]) for k in range(2, 5))
five = sum(binom_pmf(5, k, pa["0.2"]) for k in range(3, 6))
vals = [(acc, "8.4"), (rej3, "34.8"), (rej2, "18.1"), (five, "5.8")]
ok = all(str(pct_round(v, 1)) == s for v, s in vals)
report("B5", ok, ", ".join(f"{float(v)*100:.3f}%" for v, _ in vals))

# ---- B3: brute force over every integer adequate size k in (5, 1535]
path = ladder[:-1]  # through 1535
worst = Fraction(0)
worst_k = None
for k in range(6, 1536):
    j = next(i for i, n in enumerate(path) if n >= k)
    r = Fraction(sum(path[: j + 1]), k)
    if r > worst:
        worst, worst_k = r, k
sup = max(Fraction(sum(path[: j + 1]), path[j - 1]) for j in range(1, len(path)))
ok = worst == Fraction(4595, 770) and sup == Fraction(4595, 769) and worst < 6
ok &= str(Decimal(4595) / Decimal(769))[:6] == "5.9752" and round(4595 / 769, 4) == 5.9753 and round(4595 / 770, 4) == 5.9675
report("B3", ok, f"worst integer k={worst_k}: ratio {worst} ({float(worst):.4f}); supremum {sup} ({float(sup):.4f})")

all_ok = all(v["ok"] for v in out.values())
print(f"\n{sum(v['ok'] for v in out.values())}/{len(out)} figures verified")
with open(__file__.rsplit("/", 1)[0] + "/verify_results.json", "w") as f:
    json.dump(out, f, indent=2)
    f.write("\n")
sys.exit(0 if all_ok else 1)
