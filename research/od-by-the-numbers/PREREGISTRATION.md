# Pre-registration: which printed figures will be checked, and how

Written 5 Dec 2026, before any derivation code was written or run. Its SHA-256 is recorded in `PREREGISTRATION.sha256` and it is committed on its own before the results.

## Sources (pinned)

- Repository `github.com/genlayerlabs/research`, commit `9ffae92cf4d102a8527a074eafbbd830af2ea721` (22 Oct 2026), the build of the series guide at `genlayerlabs.github.io/research`.
- `papers/genlayer-whitepaper-v2.pdf`, SHA-256 `ab2ec10a890d90daf3995cdbba83c7b33c92aa515c1bf4684fece0ae92d66974` ("WP").
- `papers/part-2-adaptive-economic-disambiguation.pdf`, SHA-256 `05650b5890d6b0394f99331728b9e28d1dbc9f73c33fe70490c7a08a69198a6b` ("P2").

Page numbers are PDF page indices (1-based).

## Tier A: the five figures in WP Appendix A (p. 15)

| id | printed figure | where | derivation to be used |
|---|---|---|---|
| A1 | Hoeffding-sufficient γ ≈ 0.0671 at n = 1535, δ = 10⁻⁶ | WP p. 9, 10, 15; P2 Example J.2 p. 24 | solve exp(−2nγ²) = δ in closed form; evaluate with exact rationals for the radicand and 50-digit arithmetic for the root |
| A2 | exact homogeneous binomial top-round margin ≈ 0.06043 | WP p. 9, 10, 15; P2 p. 24 | smallest γ with P(Bin(1535, ½+γ) ≤ 767) ≤ 10⁻⁶, by bisection on an exact binomial tail evaluated at 60 digits |
| A3 | nominal size entries 5, 7, 11, 13, …, 767, 769, 1535, 1537 | WP p. 7, 15; P2 Def. D.1 p. 17 | generate from appeal = normal + 2 and next normal = (normal − 1 leader) + appeal; compare every displayed entry |
| A4 | N = 1543 gives a 1535-member successor after eight juries (through 769) | WP p. 8, 15; P2 Remark D.2 p. 17 | count validators consumed along the path: 5 + Σ of the eight appeal juries; check that the ninth jury (1537) cannot be seated |
| A5 | successor threshold ⌊1535/2⌋ + 1 = 768 | WP p. 8, 15; P2 Remark D.11 p. 18 | integer arithmetic |

## Tier B: supporting figures printed nearby (checked with the same rules)

| id | printed figure | where |
|---|---|---|
| B1 | γ = 0.2: a 5-vote round disagrees with the population decision 16.3% of the time | WP p. 8; P2 p. 6, 20 |
| B2 | 772 = the strict-majority threshold of a frozen 1543 set (not used) | P2 Remark D.11 p. 18 |
| B3 | schedule coefficient χ = 4595/769 ≈ 5.9753 and integer ratio 4595/770 ≈ 5.9675 ("less than six times") | WP p. 8; P2 Cor. A.14 p. 12 |
| B4 | P2 §E.3 table: exact ε₀ at n = 5 for γ = 0.10/0.20/0.30/0.40/0.45 = 31.7%, 16.3%, 5.8%, 0.86%, 0.12%; Hoeffding "informative from n ≥" 139, 35, 16, 9, 7 | P2 p. 20 |
| B5 | P2 Prop. E.6: fixed-Agree leader, 8.4% (accept, 0.70), 34.8% (reject, 0.30), 18.1% (reject, 0.20); and 5.8% for five exchangeable seats at 0.20 | P2 p. 20 |

## Classification rule (fixed now)

- **Reproduced exactly**: the derived value, rounded the way the paper rounds it (same number of printed digits), equals the printed value; for integers and sequences, every printed entry equals the derived one.
- **Reproduced approximately**: differs by exactly one unit in the last printed digit, or matches only under a stated alternative reading (for example truncation instead of rounding).
- **Not reproduced**: anything else. The derivation that gives the different number is reported with the gap.

## Process rules

- `derive.py` (the teaching script) and `verify.py` (independent re-derivation) share no code and no imports from this folder. `verify.py` uses only the Python standard library (`fractions`, `decimal`, `math.comb`).
- Both must run offline in under 60 seconds and must agree on every Tier A and Tier B classification.
- Any figure that does not reproduce is reported as found, in neutral words, with no change to this file.
