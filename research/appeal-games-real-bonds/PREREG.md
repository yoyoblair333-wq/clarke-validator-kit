# Pre-registration: appeal games under real bonds

Committed on 5 December 2026, **before any computation**. This commit holds only this file and byte-identical copies of the two measured inputs (`data/inputs/`). No model code, no numbers computed from the model. Anything changed after this commit is a deviation and is listed in the README with its reason.

## 1. Question

Part 4 of GenLayer's research series (J. M. Lago, A. Castellana, E. Nemše, *Multi-Agent Appeal Games in Aggregate Disambiguation Systems*, August 2026; PDF sha256 `68f7f4da…f78a`) proves that when several people could appeal the same verdict, the result can be **no appeal at all** (missed), **several appeals at once** (duplicates), a **race that burns the prize** (rent dissipation), and **bonds that grow faster than small appellants' capital** (pricing out). Its figures use illustrative numbers. This study puts GenLayer's own numbers into the same games.

Out of scope (already covered by `docs/should-i-appeal`, commit fbcf156): the single appellant's break-even belief and the 1.5× vs 2.5× return-multiple conflict. Here the return multiple is only an input; we cite that guide for the break-even rule and do not recompute it.

## 2. Sources and pins

| Input | What we take | Pin |
|---|---|---|
| Part 4 | Theorem D.2 (p.14), Prop. D.3 (pp.14–15), Cor. D.4 (p.15), Prop. D.5 eqs (4)–(5) (p.15), §F.2 bond formulas (p.19), §F.4 18-entry ladder (p.20), §S1 figure parameters (p.21) | PDF sha256 above; text sha256 `95343f27…8def` |
| Part 4 closed forms, clean-room | `research/parts-2-4-companion/companion/part4_games.py` (cited; imported only by the calibration script, as a cross-check) | sha256 `f6afabbd…a20e`, last changed in commit 864214a |
| Measured appeals | `research/appeal-economics/data/stats.json` (645 appealed transactions on chain 4221) | sha256 `578a7077…67fd`, copied to `data/inputs/appeal_economics_stats.json` |
| Measured appeal depth | `research/accepted-messages-appeals` (studionet: 2 kept appeals, 3rd refused with `CanNotAppeal` in 2/2) | headline.json sha256 `261bcec7…25ab` |
| Stake snapshot | `research/finite-population-bounds/data/inputs/validators_block811932.csv` (chain 4221 block 811,932; 49 Clarke + 49 Bradbury validators) | sha256 `73496ca8…3ef5`, copied to `data/inputs/` |
| Break-even guide | `docs/should-i-appeal` | commit fbcf156 |

## 3. Model (fixed now)

Units: `W` = one validator time budget (Part 4 §F.2). A validator appeal with `n′` jurors posts bond `B = n′W`. The measured chain confirms this identity in rate form (bond = per-validator rate × jury size; d3 re-vote validators were paid the same rate, 300 units).

**Ladder.** Validator-appeal jury sizes of the 18-entry nominal schedule (normal 5, 11, …, 1535; appeal = previous normal + 2): `n′ ∈ {7, 13, 25, 49, 97, 193, 385, 769, 1537}`. Part 4's figures stop at 769; §F.4 says the archived FeeManager runs through 1537, so 1537 is included. Studionet admits only 2 kept appeals (rungs 7 and 13); higher rungs are reported as mainnet-relevant only.

**Agents.** On a **wrong verdict**, `k ∈ {1,…,10}` potential appellants each draw an independent private type:
- belief `q_i ~ Beta(μκ, (1−μ)κ)` that an appeal succeeds;
- private value of correction `V_i ~ LogNormal(median V_med, σ = 1)` (zero when `V_med = 0`);
- liquid capital `K_i` from a capital scenario (below);
- capital opportunity cost `λ` per unit bond.

Payoffs, mapped to Part 4 Definition D.1:
- continuation value to every agent if an appeal is triggered: `v_i = q_i V_i`;
- exclusive prize to the selected submitter: `s_i = q_i(1+ζ)B − (1+λ)B` (bond returned plus net reward `ζB` with probability `q_i`; Prop. D.5's cost structure with `m_0` folded into `g`);
- race cost `g` paid by every submitter (gas of a submission, including a duplicate that loses).

An agent can submit only if `K_i ≥ (1+φ)B` (Prop. D.5 feasibility; `φ` = induced-work funding posted with the bond, as a multiple of the bond).

**Arm R (race, the current rule: first valid transaction wins).** Heterogeneous extension of Theorem D.2: with `p̄` the probability that a random other agent submits, an agent submits iff feasible and
`D_i(p̄) = v_i(1−p̄)^{k−1} − g + s_i · (1−(1−p̄)^k)/(k p̄) > 0`.
A symmetric (type-strategy) equilibrium is a fixed point `p̄ = P(agent submits | p̄)`. With identical types this is exactly Theorem D.2. Every fixed point is found (scan of 501 grid points, then bisection to 1e-9 on each sign change of `G(p) = P(submit | p) − p`). If there are several, the one with the **smallest** `p̄` is primary (worst case for missed appeals) and the largest is reported too; the count is reported for every cell.

Outcomes per wrong verdict, given `p̄` (exact under iid types):
- missed-appeal rate `M = (1−p̄)^k`;
- redundant submissions `R = k p̄ − (1 − (1−p̄)^k)`; redundant rate = `R / (k p̄)` (share of submissions that are wasted), reported alongside `R`;
- race cost burned `g · k p̄`; of which wasted `g · R`;
- corrections `C = (1 − M) · μ` (the appeal succeeds with the true success probability `μ`; beliefs are calibrated on average).

**Arm S (exclusive lottery slots, Part 4 Corollary D.4).** A protocol lottery orders the `k` agents uniformly; slot `j` holder may appeal alone; on decline the next slot opens (fallback, up to `F` fallbacks). No duplicates are possible by construction.
- S-myopic (primary, Corollary D.4's reading): a slot holder appeals iff feasible and `v_i + s_i − g > 0`. With `F = k−1`, `M_S = (1−a)^k` where `a = P(feasible and v_i + s_i − g > 0)`.
- S-wait (sensitivity): slot holders anticipate later slots; delay multiplies `v` by `δ = 0.9` per slot. Backward induction: `A_{F+2} = 0`; at slot `j` appeal iff feasible and `s_i − g + v_i(1 − δ A_{j+1}) > 0`, with probability `a_j`; `A_j = 1 − (1−a_j)(1−A_{j+1})`. `M_S = 1 − A_1`.
- Fallback depth `F ∈ {0, 1, 2, k−1}` (sensitivity; primary `k−1`).

**Arm P (all-pay priority stress, Prop. D.3).** If eligible racers bid priority fees all-pay for the exclusive prize, the symmetric equilibrium dissipates the whole prize. We report, per rung, the prize `s̄_r` = mean `s_i` among agents with `s_i > 0` (in `W`), i.e. the rent Prop. D.3 says can be burned per appeal. Closed form only; checked against Monte Carlo draws from `F(b) = (b/s)^{1/(N−1)}`.

**Exploratory arm E (pooled bonds, not a hypothesis).** If the `k` agents could pool capital, feasibility becomes `P(Σ K_i ≥ (1+φ)B)`.

**Pricing out.** Share of the capital population with `K < (1+φ)B` at each rung (Prop. D.5's `F^<(B)`), and Part 4 eq. (5) availability `A_k(B) = 1 − F^<(B)^k`.

## 4. Parameter grid (from real data where it exists)

| Parameter | Primary | Sensitivity grid | Status |
|---|---|---|---|
| `μ` success rate on wrong verdicts | **0.632** = 356/(356+207), single 7-validator appeals on d3 | 0.3, 0.5, 0.8 | measured (on scripted tests; see limits) |
| `ζ` net reward / bond | **1.5** (on-chain profit 1.50× bond in 365/365; 2.5× returned) | 0.5 (Part 4 §F.2 reading) | measured / paper |
| `κ` belief concentration | **10** | 2, 50 | assumed |
| `g` race cost | **0.1W** | 0.01W, 1W | assumed |
| `V_med` private value of correction | **10W** | 0, 100W | assumed |
| `λ` capital cost per unit bond | **0** | 0.05, 0.2 | assumed |
| `φ` funding posted with bond | **0** (Part 4 eq. 5) | 5.75 (midpoint of measured 4.9–6.6× bond) | measured range |
| capital scenario | **LN**: LogNormal(median 100W, σ 1), Part 4 §S1.2 | CG: Clarke genesis, 42 × 42,000 GEN; CS: Clarke snapshot, 49 validators' self+delegated stake; BS: Bradbury snapshot, 49 validators | paper / measured stake as a capital proxy |
| `W` in GEN (needed for CG/CS/BS only) | — | 1, 10, 100, 1000 GEN | **unknown**: testnet bonds are in unreconciled units; no mainnet price exists |
| `k` | 1…10 | — | — |
| rung `n′` | 7…1537 (9 rungs) | — | Part 4 / ladder |

One-at-a-time sensitivity: each non-primary value is run with every other parameter at primary, over all `k` and rungs. Capital scenarios CG/CS/BS are run at each of the four `W` values.

## 5. Computation and uncertainty

- Type samples: `M = 10,000` types per cell; seed = first 8 bytes of sha256 of the cell key, under master seed `20261205`.
- Equilibrium CIs: 200 bootstrap resamples of the type sample; equilibrium recomputed on each; percentile intervals.
- Direct-play check: for each primary cell, 20,000 simulated games at the equilibrium strategy (fresh types, uniform ordering). Simulated `M` and `R` must lie in 99.9% intervals around the closed forms in ≥ 99% of cells; otherwise the closed forms are not reported for the failing cells.
- `numpy` may be used for the sweep. `verify.py` is standard library only.

## 6. Calibration gate (run first; no results are reported unless it passes)

G1. Theorem D.2 with Figure 1's parameters (`N = 10, v = 1, s = 0.3`, `g` on 141 points from 0 to 1.4): our equilibrium equals the companion's `entry_outcomes` to 1e-9 for `p`, no-appeal and redundant; printed regime boundaries hold exactly: no entry for `g ≥ 1.3`, full entry with 9 redundant for `g ≤ 0.03`.
G2. Our heterogeneous solver with point-mass types reproduces G1 to 1e-6.
G3. Direct play of the Figure 1 game (40,000 seeded games at each of `g ∈ {0.05, 0.1, 0.2, 0.4, 0.6, 0.8, 1.0, 1.2}`) and of Figure 2 availability (`A_N(B)` for `N ∈ {1, 5, 20}`, `B ∈ {7, 25, 97, 385, 769}`, 40,000 seeded draws each) and Prop. D.3 mean spend (`N ∈ {2, 5, 10}`, `s = 1`, 40,000 draws): passes if ≥ 90% of the checks fall inside 95% Monte Carlo intervals and all fall inside 99.9% intervals.
G4. Printed numbers: ladder 7…769 and the 769/7 ≈ 110-fold rise; `A_N` at `B = 100W` equals `1 − 0.5^N`; bond-only threshold 2/3 at `ζ = 0.5` (cross-referenced to `docs/should-i-appeal`, not recomputed there).

## 7. Negative controls (must come out as stated)

NC1. `k = 1`: redundant submissions exactly 0 in every cell.
NC2. `g = 0` and every type has `s_i > 0`, unlimited capital: full entry, missed rate 0.
NC3. Unlimited capital: priced-out share 0 at every rung. Zero capital: priced-out share 1 and missed rate 1.
NC4. Placebo: hold the bond at 7W on every rung label: priced-out share and missed rate identical across rung labels.
NC5. Slots with `F = 0` and `k` agents equal the race arm at `k = 1`.

## 8. Hypotheses and thresholds (from backlog item 15, made operational)

All at primary parameters; one-sided bootstrap at α = 0.01 (the 1st or 99th percentile of the 200 resamples).

- **H1 (missed appeals).** Missed-appeal rate on wrong verdicts ≥ 10% for every `k ∈ {3,…,10}` at the first rung (7W, where measured appeals occur). Held if the 1st percentile ≥ 0.10 at all eight `k`. The full rung × `k` map is reported either way.
- **H2 (pricing out).** At least 25% of the capital population is priced out at the 385W rung (the backlog wrote "383W": 383 is the normal round whose appeal jury is 385, bond 385W). Primary test on LN (exact, no sampling). Reported also for CG, CS, BS at each `W` value, with the `W` (in GEN) at which each scenario crosses 25%.
- **H3 (exclusive slots).** S-myopic with `F = k−1` cuts expected redundant submissions by ≥ 50% relative to arm R **and** does not raise the missed rate by more than 0.005 (99th percentile of `M_S − M_R` ≤ 0.005), at every `k ∈ {2,…,10}` and every rung. Held only if both parts hold in every cell.

Each hypothesis that fails is reported as failed.

## 9. Reported regardless

Per rung × `k`: missed, redundant (count and share), race cost burned, corrections, priced-out share, availability; Arm P rent in `W`; S-wait and fallback-depth sensitivity; pooled-bond arm; tornado of missed rate at (`k = 5`, 7W) across the one-at-a-time grid; the `W` (GEN) affordability frontier per capital scenario.

## 10. Choices the text leaves open (so a mismatch is a question, not a claim)

1. Heterogeneous types: Part 4 solves identical actors only. Our type-strategy fixed point is our extension.
2. Equilibrium selection under multiplicity: smallest `p̄` primary.
3. What a losing duplicate costs: `g` only (bond refunded or never taken). If the protocol keeps a losing duplicate's bond, waste is larger.
4. Mapping measured success rate to beliefs on wrong verdicts: we treat `μ` as the success rate of appeals on wrong verdicts. The measured rate is over all appealed transactions on scripted tests.
5. Stake as capital: validator stake is locked, not liquid. CS/BS/CG are proxies for "how much GEN do participants hold", not appellant wallets.
