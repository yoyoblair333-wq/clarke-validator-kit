# Parts 2 and 4, re-runnable: clean-room companion code for GenLayer's research series

**GenLayer's research Parts 2 and 4 tell readers to run simulation scripts that are not in the public repository. This folder rebuilds them from the paper text alone. One command regenerates all 11 figures of the two papers, Part 2's planner table and Part 4's seven test families. Of 122 pre-registered targets, 121 reproduce: 40 to every printed digit and 81 within the read precision of the figures. The one exception is a reading question, not an error: Part 2 says a plug-in score is "about 30%", the exact value is 29.46%, and the pre-registered rule demanded 29.5–30.5%. Two scripts that share no code reach the same verdict on every target.**

Plain-English version: the four-round planner table in Part 2 (8.7067 seats, error 0.09496, objective 18.2029 and the rest) is exactly right. So are the rule "buy another round only after a 2–3 or 3–2 vote" and every curve in the figures we could rebuild. Part 4's game-theory formulas pass the seven test families the paper says its own scripts check.

---

## Results at a glance

| group (paper, place) | targets | reproduced exactly | within tolerance | not reproduced |
|---|---:|---:|---:|---:|
| P2 §3.1 planner table (9 cells) | 9 | 9 | | |
| P2 Prop. A.8 round-0 stop / continue values + "two closest tallies" rule | 13 | 13 | | |
| P2 Fig. 1 right, objective vs. loss (incl. crossing at L ≈ 450) | 10 | | 10 | |
| P2 §3.3 p_H ≈ 0.891919; Fig. 3 committee tail exactly 0 at n = 191, 193, 199 | 2 | 2 | | |
| P2 Fig. 3 exact curves and bounds (heterogeneous population) | 17 | | 17 | |
| P2 Fig. 3 exact vs. 200,000-draw Monte Carlo (26 comparisons) | 1 | | 1 | |
| P2 Fig. S1 per-round errors + Monte Carlo coverage | 7 | | 7 | |
| P2 Fig. S2 end-to-end errors + "roughly 2.0%" watcher error | 6 | 1 | 5 | |
| P2 Fig. S5 expected seats | 5 | | 5 | |
| P2 Fig. S3 flip probabilities and plug-in score | 10 | | 10 | |
| P2 Example K.17 "about 30%" | 1 | | | 1 |
| P4 bond ladder 7 → 769, "about 109.9", 2/3 and 2/3 + 2m/(3B) | 4 | 4 | | |
| P4 Fig. 1B regime boundaries 0.03 / 1.3, nine redundant at full entry, 14 curve values | 17 | 3 | 14 | |
| P4 Fig. 2B availability (11 curve values + median point) | 12 | 1 | 11 | |
| P4 §S2 seven unit-test families | 7 | 7 | | |
| **total** | **122** | **40** | **81** | **1** |

Every row, with the printed value, the tolerance and the derived value, is in [`RESULTS.md`](RESULTS.md).

Exact values worth having in one place (all from `results.json`):

| quantity | printed | derived here |
|---|---|---|
| Stop after five: seats / error / objective | 5.0000 / 0.17009 / 22.0094 | 5 / 0.1700943 / 22.009425 |
| Bellman policy | 8.7067 / 0.09496 / 18.2029 | 8.7066567 / 0.0949620 / 18.202854 |
| Buy all rounds | 36.0000 / 0.10127 / 46.1273 | 36 / 0.1012735 / 46.127350 |
| Round-0 stop value, k₀ = 0…5 | 1.8055, 10.0695, 33.2975 (symmetric) | 1.805470, 10.069509, 33.297501 |
| Round-0 continuation value | 9.2098, 14.6123, 23.4671 (symmetric) | 9.209764, 14.612299, 23.467117 |
| Fresh-signal watcher error, γ = 0.2, p_a = 0.9 | "roughly 2.0%" | 1.9624% |
| Bellman objective at L = 500 (Fig. 1) | read ≈ 43.5 | 43.5398 |
| Stop-after-five and buy-all lines cross (Fig. 1) | read ≈ 450 | L = 450.45 |

## What we found, stated neutrally

1. **Every printed digit of Part 2's planner reproduces.** That covers the 9-cell table, the 12-cell round-zero table in the proof of Proposition A.8, and the stopping pattern {2, 3}. Two implementations agree: floating point in `companion/`, and exact rational arithmetic in `verify.py`. For example, the Bellman policy's expected seat count is the exact rational 8.706656713437…
2. **The scripts the papers cite are missing.** Part 2 §S3 names `simulations/ladder_validation.py`, `simulations/structural_validation.py` and `test_*.py`. Part 4 §S2 names `papers/part4-gametheory/simulations/mechanism_design_figures.py`. None of these is in `genlayerlabs/research` at `9ffae92`. This package is written so it can stand in for them (see [Adopting this as the companion code](#adopting-this-as-the-companion-code)).
3. **One reading question: "about 30%" (Part 2, Example K.17).** The plug-in score after a 3–2 vote is Φ(−0.1·√7/√0.24) = 29.46%. Our pre-registration said that "about 30%" must round to 30% at whole-percent precision, and 29.46% rounds to 29%. At one significant figure it is 30%, and Fig. S3 plots the same 0.2946. We count it as not reproduced because that was the rule fixed in advance. We do not think it is an error in the paper. A wording such as "about 29%" would remove the ambiguity.
4. **Monte Carlo agrees, within the expected chance misses.** In Fig. 3, 24 of 26 exact values fall inside the 95% interval of their 200,000-draw simulation, against about 1.3 misses expected by chance. All 26 fall inside the 99.9% interval. The two misses are the committee tail at n = 5 and the panel error at n = 49. A diagnostic run that was not pre-registered (2,000,000 draws, seed 1) lands within 0.1% and 0.6% of the exact values: 0.187348 vs. 0.187476, and 0.0013185 vs. 0.0013112. For Fig. S1, 69 of 72 cells fall inside 95% and 72 of 72 inside 99.9%.
5. **Two parameters had to be read from the figures,** because the text does not state them:
   - Fig. 3 uses the panel sizes 5, 7, 11, 13, 23, 25, 47, 49, 95, 97, 191, 193 and 199.
   - Figs. S2 and S5 use an 18-point margin grid from 0.02 to 0.45.
   - Fig. S1's Monte Carlo appears to use 400,000 draws per round. The plotted event counts are whole multiples of 1/400,000, which fits §S3's "200,000 or 400,000".

   With these readings every curve matches. Stating them in the text would make the figures reproducible from the text alone.

The paper's own random streams (NumPy seed 42 and seed 20260804) cannot be matched exactly without the original scripts. The order of draws is unknown. We use the same seed values with NumPy's `default_rng` and test statistical agreement only.

## How to run

```
python3 -m pip install -r requirements.txt     # numpy, matplotlib (pillow only for the figure reader)
python3 run_all.py                             # ~15 s: figures/, results.json, RESULTS.md, run_log.txt
python3 verify.py                              # ~5 s, standard library only; exit 0 = verdicts agree
python3 -m unittest discover -s tests -p 'test_*.py'   # Part 4 §S2 families + Part 2 checks
```

Everything runs offline and needs no keys or network access. Runs are deterministic: fixed seeds, and identical output files on re-run.

## What is in the folder

| file | what it is |
|---|---|
| `companion/part2_planner.py` | §3.1 / App. A.4 four-round planner: exact posterior over (D, p), Bellman recursion, policy evaluation, Bellman gaps |
| `companion/part2_hetero.py` | §3.3 / Fig. 3 / §S1 second pipeline: hypergeometric committee law × Poisson–Binomial tails, Serfling and two-stage bounds, seeded Monte Carlo |
| `companion/part2_ladder.py` | §S1 first pipeline: 18-round statistical schedule, no-appeal / perfect-oracle / fresh-signal-watcher policies (exact recursions + Monte Carlo), plug-in flip score |
| `companion/part4_games.py` | Part 4 closed forms: Thm C.2, Cor C.3, Thm D.2 (with brute-force check), Prop D.3, Prop D.5, Prop B.3, Prop C.4 |
| `companion/figures.py` | regenerates P2 Figs 1, 2, 3, S1–S6 and P4 Figs 1, 2 into `figures/` |
| `tests/test_part4.py` | the seven §S2 families (T1 Bellman-gap identity … T7 joint dispersion) |
| `tests/test_part2.py` | planner values and stopping pattern, population mean, bounds dominate exact error |
| `run_all.py` | runs everything and scores each target in `prereg.json` → `RESULTS.md`, `results.json` |
| `verify.py` | independent standard-library re-derivation of every deterministic printed number, plus agreement check |
| `PREREGISTRATION.md`, `prereg.json`, `PREREGISTRATION.sha256` | targets, tolerances and open choices, committed before any derivation code (commit `3d69fdc`) |
| `figure_readings/` | `digitize.py` (colour-trace reader of the embedded PDF figures, run before any derivation) and its frozen output |
| `MANIFEST.sha256` | SHA-256 of every file in this folder |

The Bellman-gap test (T1) ties the two papers together. On Part 2's planner, it checks Part 4's performance-difference identity, Reg(π) = J(π) − J(π*) = E_π[Σ gaps], for stop-after-five, buy-all and five random policies. For example, stop-after-five has regret 22.0094 − 18.2029 = 3.8066, and the sum of its Bellman gaps gives the same 3.8066.

## Already covered elsewhere in this kit (cited, not re-scored)

[`research/od-by-the-numbers`](../od-by-the-numbers/) already reproduced these Part 2 figures exactly:

- B1 and B4: the §E.3 table, which is also the Fig. S4 stars (31.7%, 16.3%, 5.8%, 0.86%, 0.12%).
- B3: χ = 4595/769 and the "≈ 5.968" legend in Fig. 2.
- A1 and A2: the Fig. S6 lines at 0.0671 and 0.06043.

This package redraws Figs. 2, S4 and S6, but does not count those numbers again.

## Method

- **Pre-registration first.** Before any derivation code existed, we wrote and committed (commit `3d69fdc`) the full list of 122 targets, the tolerance for each, the seeds, and the 15 modelling choices the text leaves open. SHA-256 of `prereg.json`: `07c47348…250a77e9`. The full hashes are in `PREREGISTRATION.sha256`.
- **Figure values were read before any derivation code existed.** `figure_readings/digitize.py` traces curve colours in the PNGs embedded in the PDFs. Axes are calibrated from each figure's own grid lines. Log-scale panels were read by hand from the same images, with pixel calibration. Tolerances reflect read precision:
  - linear panels: ±0.015 (P4 Fig. 2B: ±0.02; P2 Fig. 1: ±0.5 units);
  - log panels: ±0.15 decade (Fig. 3: ±0.2 decade);
  - Fig. S5: ±3%.
- **Independent verification.** `verify.py` imports nothing from `companion/`. It re-solves the planner in exact rationals and recomputes the heterogeneous errors at 60 digits; they agree with the companion to a relative 1.9 × 10⁻¹³. It re-derives every exact Part 4 identity, and then checks that its verdicts match `run_all.py` target by target.
- **Uncertainty.** Every Monte Carlo comparison reports Wilson 95% and 99.9% intervals.

## Limitations

- **Clean-room means "from the text", not "identical to the original".**
  - Where the text is silent, we chose and pre-registered an option. The choices are listed in `prereg.json`, and all of them reproduce the printed figures.
  - Exact random streams, plot styling and file names of the original scripts cannot be recovered.
- **Figure reads are limited by raster precision.** They can confirm a curve to about 1% (linear) or 0.15 decade (log), not to printed-digit precision.
- **The Part 4 figures are illustrative by the paper's own statement.** That includes the lognormal capital law, N = 10, v = 1 and s = 0.3. Reproducing them confirms the algebra, not any claim about live appellants.
- **Part 2 Figs. S2, S3 and S5 use the homogeneous fresh-round model.** That is the model the paper declares, and the paper itself says it is not a deployed-network estimate.
- **Part 2 §S3 also mentions tests not reconstructed here.** They cover distinguished-leader sensitivity values and a weighted-bound calibration table. The text does not give their printed values, so there is nothing to score them against.

## Adopting this as the companion code

The package uses only NumPy and Matplotlib (the papers say the same), runs in about 20 seconds and is deterministic. To ship it with the papers:

1. Copy `companion/`, `tests/` and `run_all.py` into `papers/part2…/simulations/` and `papers/part4-gametheory/simulations/`, or keep them together as one shared folder.
2. Point §S3 and §S2 at `python3 run_all.py` and `python3 -m unittest discover -s tests`.
3. Optionally, state in the text the three parameters this package had to read from the figures (point 5 above).

Licence: the kit's licence (see the repository root).

---

Sources: `github.com/genlayerlabs/research` @ `9ffae92cf4d102a8527a074eafbbd830af2ea721`. Part 2 PDF SHA-256 `05650b58…a69198a6b`, Part 4 PDF SHA-256 `68f7f4da…ac554f78a` (full hashes in `PREREGISTRATION.md`). Page numbers are PDF pages. All results independently verified.
