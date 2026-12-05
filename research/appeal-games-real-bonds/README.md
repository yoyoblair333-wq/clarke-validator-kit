# Appeal games under real bonds: when do GenLayer's appeals go missing, double up, or price out small appellants?

**When several people can appeal the same wrong verdict, GenLayer's "first valid transaction wins" rule produces two failures at once, and which one dominates depends on the ladder rung. On the cheap first rung (a 7-validator appeal, bond 7W), appeals almost never go missing, but most submissions are wasted duplicates: 64% of submissions with 3 would-be appellants and 78% with 5. On the expensive rungs the bond, not the game, decides. Under Part 4's own capital law, 91.1% of would-be appellants cannot post the 385W bond, and with 5 of them a wrong verdict goes unappealed 63.2% of the time (94.6% at 769W with 3). Part 4's proposed fix, a lottery-assigned exclusive appeal slot with fallbacks, removed every duplicate and never raised the missed rate in any of 2,340 cells. Letting appellants pool one bond lifted the chance that an appeal is affordable at 385W from 37.0% to 89.2%.**

Independently verified: `python3 verify.py` (standard library only) re-derives every number below from the measured inputs and stored results.

---

## What this is

Part 4 of GenLayer's research series (*Multi-Agent Appeal Games in Aggregate Disambiguation Systems*, August 2026) proves four effects with illustrative numbers:

- with several potential appellants there can be **missed** and **duplicate** appeals in the same equilibrium (Theorem D.2, p.14);
- a priority race can **burn the whole prize** (Proposition D.3, pp.14–15);
- bonds that grow along the ladder **exclude appellants with less capital** (Proposition D.5, p.15);
- **exclusive lottery slots** remove the coordination failure (Corollary D.4, p.15).

This study runs the same games with GenLayer's own numbers:

- the bond formula `B = n′W` (§F.2, p.19) on the 18-entry jury ladder, appeal juries 7 … 1537 (§F.4, p.20);
- the success rate and payout measured on chain by [`appeal-economics`](../appeal-economics/): 356 of 563 single 7-validator appeals succeeded (63.2% of them), and appellants received bond + 1.5× bond profit in 365 of 365 returns;
- the funding appellants posted with the bond, measured at 4.9–6.6× the bond;
- the Clarke and Bradbury stake snapshot at block 811,932 (from [`finite-population-bounds`](../finite-population-bounds/)) as capital scenarios, next to Part 4's own capital law (lognormal, median 100W).

It does **not** redo the single appellant's break-even belief or the 1.5× vs 2.5× question. Those are in [`docs/should-i-appeal`](../../docs/should-i-appeal/); here the return is an input (2.5× measured; Part 4's 1.5× as a sensitivity).

Everything was pre-registered before computation ([`PREREG.md`](PREREG.md), commit d85fe44).

## Findings

### 1. The cheap rung wastes; the expensive rungs go missing

Primary parameters, race arm (today's rule). `k` = number of would-be appellants. Full table: [`results/summary.md`](results/summary.md). "Can't afford it" is Part 4's lognormal capital law (median 100W). † = cell flagged by the pre-registered direct-play check (see Deviations); shown for completeness, not used in the headline.

| Bond | can't afford it | missed, k=3 | missed, k=5 | duplicates per appeal, k=5 |
|---|---:|---:|---:|---:|
| 7W | 0.4% | 0.05% | <0.01% | 3.53 |
| 97W | 48.8% | 13.9% | 3.7% | 1.45 |
| 193W | 74.5% | 45.2% † | 25.0% | 0.46 |
| 385W | 91.1% | 76.8% | 63.2% | 0.07 |
| 769W | 97.9% | 94.6% | 89.7% † | 0.005 |

- **Missed appeals (H1, failed).** We pre-registered that at least 10% of wrong verdicts go unappealed at 7W once there are 3 or more would-be appellants. It is far lower (0.05% at k = 3), because at the measured 2.5× return an appeal is privately worth it for anyone who thinks it succeeds more than 40% of the time, and the measured success rate is 63.2%. Missed appeals at 7W pass 1% only if the true success rate is near 30% (9.0% at k = 5) or the return is Part 4's 1.5× (1.6% at k = 5).
- **Duplicates.** At 7W, 64% of submissions are losing duplicates with 3 appellants and 78% with 5. Each costs its sender gas for nothing.
- **Pricing out (H2, held).** Under Part 4's capital law, 91.1% of appellants cannot post a 385W bond (threshold 25%). On real stake it depends entirely on what one `W` costs in GEN, which no network has fixed yet (see Recommendation 4).

### 2. Exclusive slots fix the duplicates and never hurt (H3, held)

With a lottery-assigned exclusive slot and fallbacks to the next holder (Corollary D.4), duplicates are zero by construction. The missed rate never rose by more than 4e-9 in any of the 81 primary cells or 2,250 sensitivity cells. Where the return is lower or beliefs are more pessimistic, slots also recover missed appeals: at 7W with 5 appellants, 9.0% → 1.0% when the success rate is 30%; at 97W, 20.4% → 16.1% under Part 4's 1.5× return. Slots need fallbacks: with only one slot (no fallback), 51.1% of wrong verdicts go unappealed at 97W, against 3.5% with full fallback.

### 3. Capital, not strategy, drives the high rungs

- **Pooled bonds.** If the 5 appellants could pool one bond, an appeal at 385W is affordable 89.2% of the time, against 37.0% when one of them must post it alone.
- **Funding posted with the bond.** If an appellant must also post the measured induced-work funding (midpoint 5.75× the bond) up front, the missed rate at 97W with 5 appellants rises from 3.7% to 86.9%.
- **The all-pay limit.** If appellants instead race with priority fees, Proposition D.3 says the expected prize is burned. That prize grows with the bond: about 4.4W per appeal at 7W and 238–246W at 385W ([`results/summary.md`](results/summary.md)).

### 4. No multiple equilibria were found

Every one of the 2,340 cells has a single equilibrium, so the results do not depend on the selection rule.

## Recommendations GenLayer could adopt

1. **Assign appeal rights by lottery, with fallback slots (Corollary D.4).** This removes all duplicate submissions (64–78% of submissions at 7W) at no cost in missed appeals. Use at least as many fallback slots as there are likely appellants; one slot alone misses 51.1% at 97W. The fallback delay must fit the appeal window: the [`gas-simulator-scenarios`](../gas-simulator-scenarios/) study measured a 30-second window that public-RPC clients already find hard to hit.
2. **Allow pooled (crowdfunded) bonds from the 97W rung up.** Pooling raises affordability at 385W from 37.0% to 89.2% with 5 appellants.
3. **Do not require the induced-work funding as up-front capital.** Bill it from the bond, the sender's deposit (as Studio does for the appellant's profit) or after the outcome. Requiring it up front moves the missed rate at 97W from 3.7% to 86.9%.
4. **Fix W in GEN with the top rung in mind.** For a holder with the Clarke genesis stake (42,000 GEN), the bond stays affordable at 1537W only if W ≤ 27.3 GEN, at 769W only if W ≤ 54.6 GEN, and at 385W only if W ≤ 109.1 GEN. Publish the per-validator bond rate per deployment (as `appeal-economics` also asks) so this can be checked.
5. **Keep the 2.5× return that the chain pays, or say why not.** At Part 4's 1.5×, missed appeals at 97W with 5 appellants rise from 3.7% to 20.4%. [`docs/should-i-appeal`](../../docs/should-i-appeal/) covers the single-appellant side of this question.

## Method

- **Race arm (today's rule).** This is Theorem D.2 extended to appellants who differ in belief, value and capital. Each would-be appellant submits if what they gain by submitting beats waiting for someone else to submit. We solve the equilibrium by scanning all 501 grid points and then bisecting.
- **Slots arm.** This is Corollary D.4. We run a version where slot holders take the best action for themselves now (primary), and a version where they look ahead (δ = 0.9). We vary the number of fallback slots: 0, 1, 2 or k−1.
- **All-pay arm.** This is Proposition D.3: the rent a priority-fee race would burn.
- **Pooled-bond arm.** Exploratory only; it tests no hypothesis.
- **Sample sizes.** Each cell draws 10,000 appellant types, has 200 bootstrap resamples (one-sided tests at α = 0.01), and replays 20,000 games directly.
- **Calibration gate**, passed before any result was computed:
  - Our Theorem D.2 solver matches the companion's clean-room closed forms ([`parts-2-4-companion`](../parts-2-4-companion/)) to 2.8e-13 on 141 Figure 1 points.
  - Part 4's printed boundaries are reproduced: no entry when g ≥ 1.3; full entry with 9 redundant submissions when g ≤ 0.03.
  - Monte Carlo replays of Figures 1 and 2 and Proposition D.3: 33 of 34 checks fall inside 95% intervals and all 34 inside 99.9%.
  - The ladder runs 7 → 769, a rise of about 110×.
- **Negative controls.** All 5 passed:
  - one appellant produces no duplicates;
  - zero cost with sure profit gives full entry;
  - unlimited capital means no one is priced out;
  - zero capital means everyone is priced out and every appeal is missed;
  - a placebo with a flat bond is flat;
  - slots with no fallback equal a single appellant.
- **Sensitivity.** We changed each unknown one at a time and recomputed all rungs and all k: success rate, return, belief spread, gas, private value, capital cost, funding, and the three stake scenarios at W = 1, 10, 100 and 1000 GEN.

## Deviations from the pre-registration

1. **One pre-registered check failed: direct play.**
   - The check required 99% of cells to fall inside 99.9% game-noise intervals; 73.3% did.
   - The cause is that the interval ignored the sampling error of the equilibrium itself, which comes from 10,000 drawn types.
   - Two other checks agree with the closed forms in 100% of cells: play by agents drawn from the cell's own types, and a post-hoc interval that adds the bootstrap error.
   - As pre-registered, the 24 failing cells are flagged († in [`results/summary.md`](results/summary.md)) and none is used in this README's headline numbers.
   - Two of the flagged cells (7W, k = 7 and 10) are among H1's eight. H1 fails in every one of the eight cells, so the verdict does not change.
2. **NC1 tolerance.** With one appellant, duplicates are 0 up to 6e-17 (floating point), not exactly 0. The check uses |x| < 1e-12.
3. **Root-finding fix.** In the first run, NC2 (full entry) failed. Bisection stopped 1e-9 short of an exact fixed point at p = 1. We fixed it by taking a grid point where G = 0 as an exact root, then reran everything. The hypothesis verdicts were the same in both runs.
4. **"383W" in the backlog is the 385W rung.** 383 is the size of the normal round; its appeal jury has 385 members. This was stated in the pre-registration.

## Files

| Path | What |
|---|---|
| [`PREREG.md`](PREREG.md) | Hypotheses, grid, metrics, thresholds, gate, controls (committed before computing) |
| `data/inputs/` | Byte-identical copies of the measured inputs (hashes checked by `verify.py`) |
| `scripts/model.py` | The model (heterogeneous Theorem D.2, slots, all-pay, pricing out) |
| `scripts/calibrate.py` | Calibration gate; imports the companion's `part4_games.py` only as a cross-check |
| `scripts/run.py`, `scripts/analyze.py` | Sweep, hypotheses, controls, sensitivity; tables and headline |
| `results/` | `calibration.json`, `primary.json`, `hypotheses.json`, `negative_controls.json`, `sensitivity.json`, `headline.json`, `summary.md` |
| `verify.py` | Standard-library verification |
| [`LIMITATIONS.md`](LIMITATIONS.md) | What this does not show |
| `MANIFEST.sha256` | Hashes of every file |

Reproduce with `python3 scripts/calibrate.py && python3 scripts/run.py && python3 scripts/analyze.py` (Python 3, numpy; about 4 minutes), then `python3 verify.py`.
