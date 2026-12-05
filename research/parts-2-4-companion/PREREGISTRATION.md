# Pre-registration: clean-room companion code for Parts 2 and 4

Written 5 Dec 2026, before any derivation code was written or run. The machine-readable list of every target is `prereg.json` (122 targets). Its SHA-256 and the SHA-256 of this file are in `PREREGISTRATION.sha256`. Both are committed on their own, before any results.

## Sources (pinned)

- `github.com/genlayerlabs/research` at commit `9ffae92cf4d102a8527a074eafbbd830af2ea721`.
- P2 = `papers/part-2-adaptive-economic-disambiguation.pdf`, SHA-256 `05650b5890d6b0394f99331728b9e28d1dbc9f73c33fe70490c7a08a69198a6b`.
- P4 = `papers/part-4-multi-agent-appeal-games.pdf`, SHA-256 `68f7f4dae2e666da50624006ad4f77c003bae4c18a95c1a5706f7a4ac554f78a`.

Both papers say their figures come from scripts in `simulations/` folders (P2 §S3, P4 §S2). Those folders are not in the repository at this commit. Everything here is rebuilt from the paper text alone.

## What will be checked

| group | targets | kind |
|---|---|---|
| P2 §3.1 planner table (3 policies × seats, error, objective) | 9 | printed digits |
| P2 Prop. A.8 round-zero stop / continue values, k₀ = 0…5 | 12 | printed digits |
| P2 "continue only after the two closest tallies" (k₀ ∈ {2, 3}) | 1 | set equality |
| P2 Fig. 1 right (objective vs. loss), digitized + one manual read | 12 | figure read |
| P2 §3.3 p_H ≈ 0.891919 | 1 | printed digits |
| P2 Fig. 3 (heterogeneous finite population) exact curves, bounds, plotting limit | 19 | figure read |
| P2 Fig. 3 committee tail is zero at n = 191, 193, 199 | 1 | exact |
| P2 Fig. 3 exact vs. 200,000-draw Monte Carlo, 26 comparisons | 1 | stochastic |
| P2 Fig. S1 per-round errors (6 reads) + Monte Carlo coverage | 7 | figure read / stochastic |
| P2 Fig. S2 end-to-end errors (5 reads) + "roughly 2.0%" text | 6 | figure read / printed |
| P2 Fig. S5 expected seats (5 reads) | 5 | figure read |
| P2 Fig. S3 flip probabilities and plug-in score (10 reads) + "about 30%" | 11 | figure read / printed |
| P4 bond ladder 7…769, ratio "about 109.9", 2/3 threshold, cost-adjusted threshold | 4 | exact |
| P4 Fig. 1B regime boundaries 0.03 and 1.3, nine redundant at full entry | 3 | exact |
| P4 Fig. 1B and 2B curve values (digitized) + 2B median point | 25 | figure read / exact |
| P4 §S2 seven unit-test families | 7 | pass / fail |

Tolerances per target are in `prereg.json`: printed numbers must match at every printed digit; digitized linear-axis reads ±0.015 (P4 Fig. 2B ±0.02, P2 Fig. 1 ±0.5 units); manual log-axis reads ±0.15 decade (Fig. 3: ±0.2 decade); Fig. S5 ±3%.

## Not re-targeted (already reproduced in this kit)

- P2 §E.3 table and the Fig. S4 stars (31.7%, 16.3%, 5.8%, 0.86%, 0.12%): `research/od-by-the-numbers`, B1 and B4.
- P2 Fig. 2 legend "≈ 5.968" and χ = 4595/769: `research/od-by-the-numbers`, B3.
- P2 Fig. S6 lines 0.0671 and 0.06043: `research/od-by-the-numbers`, A1 and A2.

Figures S4, S6 and 2 are still regenerated here, but their numbers are not scored again.

## Choices the paper text leaves open

Listed in full in `prereg.json` → `open_modelling_choices` (15 items: tie rule, error definition, panel sizes read from Fig. 3, strictness of the Fig. 3 right-hand event, bound optimiser, random generator, schedule cap, S1 replication count, watcher rule, margin grid, flip direction, root finder, lognormal parameters, and how figure values were read). If a target fails, the matching choice is reported as a question about the text, not as an error in the paper.

## Classification

- **Reproduced exactly**: the derived value rounded to the printed digits equals the printed value, or the set / sequence / identity matches.
- **Within tolerance**: a figure read or an "about" value inside its stated tolerance; a stochastic check inside its stated interval.
- **Not reproduced**: anything else, reported with the derivation that differs.

## Process rules

- `figure_readings/digitize.py` ran before any derivation code existed. Its output, `figure_readings/digitized.json`, is frozen in this commit.
- `companion/` (NumPy + Matplotlib) is the reference implementation. `verify.py` re-derives every deterministic printed number with the Python standard library only (`fractions`, `math`), and shares no code with `companion/`.
- Stochastic results use fixed seeds and report 95% Wilson intervals. The paper's own random streams are not claimed to be reproduced.
- This file and `prereg.json` are not edited after this commit. Any failure is reported as found.
