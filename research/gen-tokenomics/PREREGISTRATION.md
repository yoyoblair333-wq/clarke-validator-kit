# Pre-registration: GEN tokenomics before the paper

Frozen 2026-12-05, before any model scenario was run. The SHA-256 of this file, `prereg.json`, the scripts and the three input data files are in `PREREGISTRATION.sha256`.

> **Not financial advice.** This study compares published numbers and works out what they imply for holders under stated assumptions. It makes no price prediction and no recommendation.

## 1. Question and scope

GenLayer's research guide says a tokenomics paper is "coming soon". Until it appears, the numbers a GEN holder can check are spread over four places: the guide, the whitepaper, the docs and the Clarke contract artifacts in genlayer-networks. This study asks two things.

1. **Do those sources agree?** Every tokenomics number is collected into one table with a verbatim quote and a location. Disagreements and gaps are shown side by side. No source is declared right.
2. **What do the published numbers imply for holders over 10 years?** Nominal and real staking yield, delegator versus validator-owner returns, dilution of holders who do not stake, and the fee volume at which fees replace issuance. The parameters nobody publishes (staking ratio, fee volume, fee growth, curve shape where the source is vague) are swept.

Out of scope: how issuance is delivered over the bridge and its effect on governance supply (that is backlog item 29), prices, and any on-chain read.

## 2. What was looked at before freezing

Being explicit, so the reader can judge what the pre-registration protects.

- **Sources were collected first.** The three repositories were shallow-cloned at the pinned commits below, the guide and the docs page were also fetched live (both matched the pinned text), and the quotes in `scripts/collect_sources.py` were chosen while reading them. `data/sources.json` (59 entries) was produced before this file was written.
- **The Clarke bytecode was read first.** `scripts/read_bytecode.py` ran the constant getters of four artifacts on a small offline EVM (`scripts/minievm.py`) and ran `StakingInflation.epochInflation(e)` for e = 0..3649. While doing this I traced one call and found the form of the curve: annual rate `r(t) = 0.04 + 0.05 / (1 + exp(0.003 (t - 1440)))` with `t = epoch + 1`, converted to a per-epoch amount as `INFLATION_BASE x ((1 + r)^(1/360) - 1)`, then divided by the storage word that `inflationReductionFactor()` returns. I also saw that the sum of the first 100 epochs is about 99.73M GEN.
- **The negative controls in section 6 were run once on the frozen code** to check the code, before this file was hashed. Their output is quoted there. No grid, sensitivity or cross-check scenario was run.

## 3. Sources and extraction rule (frozen)

Pinned commits (accessed 2026-12-05):

| Repository | Commit | Used for |
|---|---|---|
| genlayerlabs/research | `9ffae92cf4d102a8527a074eafbbd830af2ea721` | the guide (`index.html`), the whitepaper PDF |
| genlayerlabs/genlayer-docs | `a171ba9e26f3210f72cc38c4e4e29db06c4fd519` | economic model, staking, slashing, unstaking, staking guide, Developer NFT, keeper roles |
| genlayerlabs/genlayer-networks | `f1f0c92ab7503eb127c1b55d8e300359a08a9242` | `clarke/README.md`, `clarke/abi/**` Hardhat artifacts |

The whitepaper is cited against `research/claims-ledger/papers/genlayer-whitepaper-v2.txt` in this repository, the `pdftotext -layout` output of the pinned PDF (sha256 `bed9c70a…58dc`, identical to a fresh extraction), with the PDF page.

**Rule.** An entry is a verbatim quote plus its file and line (or URL and page). The quote must occur in the pinned file; if a page repeats it, the first line is cited and the count is kept. Each value recorded for an entry must appear inside the quote as written. Nothing is inferred, rounded or translated. Contract values are recorded only if the getter returns a constant from bytecode with no storage read; getters that read storage are listed by ABI file and line with "value not in any public source".

**Conflict rule.** For each topic, the values of each source family are placed side by side. A topic is marked *consistent* if every family that states it gives the same value, *conflict* if two families state different values for the same quantity, and *gap* if a quantity one family states is absent or only qualitative in another. Wording that can be read two ways is marked *wording* and both readings are given. No winner is picked.

## 4. Model (method A, `scripts/model.py`, frozen)

One epoch at a time for `E x 10` epochs. Supply starts at `G = 4.2e9`.

- Annual rate `r(t)` at `t = e + 1`, by shape:
  - `C` (contract): `0.04 + 0.05 / (1 + exp(0.003 (t - 1440)))`;
  - `L4` and `L8`: linear from 9% to 4% over 1440 or 2880 epochs, then flat;
  - `X2`: `0.04 + 0.05 x 2^(-t/720)`;
  - `F9` and `F4`: flat 9% and flat 4%;
  - `Z`: zero (control only).
- Issuance `I_e = m x B x ((1 + r)^(1/360) - 1)`, where `B = G` (fixed base, as in the bytecode) or `B = S_e` (the alternative reading of "9% a year").
- Fees `F_e = phi0 x G x (1 + g)^y / E` in year `y`. Fees are transfers and do not change supply.
- Stake `P_e = sigma x S_e`, of which a share `omega` is validator self-stake. `sigma` is held constant: other holders' net flows are assumed to keep it there.
- Each epoch:
  - stake pools get `0.75 I + 0.85 F`, pro rata to stake;
  - validator owners get `0.15 I`;
  - developers get fees `0.10 kappa F` and inflation `min(0.10 I, 0.10 kappa F)`; the rest of the 10% is burned;
  - the DAO gets `0.05 F` and `0 x I`;
  - slashes per epoch remove `(n_idle x 0.8% + n_fraud x 4%) / E` of self-stake and `(n_idle x 0.2% + n_fraud x 1%) / E` of delegated stake. 1% of each slash goes to the caller; 99% is burned.
  - Supply: `S_{e+1} = S_e + I_e - dev burn - 0.99 x slashed`.
- Holders (each starts with 1 GEN):
  - the delegator compounds by `pool / P - delegator slash rate`;
  - the validator owner also gets `0.15 I / (omega P)` and bears the owner slash rate;
  - the aggregate staker compounds by `(pool + 0.15 I - slashed) / P`;
  - the non-staker holds 1 GEN.
- Per year:
  - nominal yield is end over start, minus 1;
  - real yield is `(1 + nominal) / (1 + supply growth) - 1`, which is the change in share of supply;
  - non-staker dilution is `1 / (1 + supply growth) - 1`;
  - fee level to replace issuance is `(0.90 / 0.85) x I_y / G`: fees per year, as a share of genesis supply, at which the 85% fee share equals the 90% issuance share paid to stake and owners. The level at which fees equal gross issuance (`I_y / G`) is also reported.

Every parameter's source or "assumption" label is in `PARAM_SOURCES` in `scripts/model.py`.

## 5. Scenarios (frozen in `prereg.json`)

### 5.1 Baseline, grid and one-at-a-time sensitivity

- **Baseline.** Curve `C`, 365 epochs a year (Clarke's 1-day epochs), `sigma` 0.6, `omega` 0.3, year-1 fees 0.1% of genesis, no fee growth, no slashing, `m` 1, fixed base, `kappa` 1.
  - The staking ratio, self-stake share and fee volume are assumptions. No source publishes them.
- **Grid.** 6 shapes x 5 staking ratios (0.2 to 1.0) x 4 fee levels (0%, 0.1%, 1%, 5% of genesis per year). That is 120 runs.
- **One at a time.** Each parameter moves to the values in `prereg.json` while the rest stay at baseline.
- **Sensitivity table.** Year-1 nominal and real delegator yield, year-1 owner yield, the 10-year real delegator outcome, 10-year non-staker dilution and 10-year supply growth.

### 5.2 Independent cross-check (method B, `scripts/crosscheck.py`)

Method B works one year at a time and shares no code with `model.py`.

- **Issuance.** For curve `C` it takes issuance from the bytecode execution series, not from `math.exp`.
- **Supply.** It moves supply forward with the exact solution of `dS/dt = Q - kS` over each year.
- **Holder growth.** It integrates reward over stake through the log-mean of supply, and adds a second-order compounding term.

Scope: every fixed-base scenario with curve `C`, `F9`, `F4` or `Z`. Pass if, in every year:

- delegator and owner annual yields agree within 0.0002 (absolute);
- supply agrees within 1e-6 relative with no slashing, or 2e-5 with slashing.

## 6. Negative controls (frozen), with the code check run before freezing

| Id | Control | Pass rule | Result of the code check |
|---|---|---|---|
| NC1 | zero issuance and zero fees | every yield exactly 0, supply exactly 4.2B | max abs 0.0, supply 4.2e9 |
| NC2 | Bradbury flat share from the docs' splits, 15/(75+15) | in 16.5–16.9% (stake-economics README:31) | 16.67% |
| NC3 | 100% staked, no fees, no slashing | aggregate staker real yield 0 within 1e-12 (nominal yield equals supply growth) | 2.3e-15 |
| NC4 | fees with zero issuance | supply constant, dilution exactly 0, delegator yield above 0 | pass |
| NC5 | closed-form curve vs bytecode, 3,650 epochs | max relative difference 1e-9 | 1.0e-12 |
| NC6 | first 100 epochs of the bytecode curve vs Bradbury's 99.7M GEN for 100 inflation epochs (stake-economics README:59) | 99.65M–99.75M | 99.734M |
| NC7 | method A vs method B | section 5.2 | not run before freezing |
| NC8 | conservation: supply change = issuance − burns, and issuance fully allocated, in four scenarios | 1e-9 relative | 1.6e-13 |

## 7. Predictions for the tokenomics paper (dated 2026-12-05)

They are scored when the paper appears, against its text only. The pass, fail and unscorable rules are in `prereg.json`.

- **P1.** The issuance schedule is a logistic in epochs with a 9% start asymptote, a 4% floor, a midpoint at 1,440 epochs and steepness 0.003 per epoch. These are the Clarke bytecode constants.
- **P2.** Issuance is defined on a fixed 4.2B GEN base, not as a percentage of current or circulating supply.
- **P3.** The paper does not claim that 9.0% of genesis supply is minted in year one. Any first-year issuance figure it gives is at least 8.0% and below 9.0% of 4.2B GEN.

## 8. Budget and limits

- 0 transactions.
- No RPC call, Portal action, issue or pull request.
- The optional arm (reading `inflationReductionFactor`, the fee splits and the other storage-backed getters from a Clarke node) is **not** run here. The model treats the reduction factor as 1, with 0.5 in the sweep.

## 9. Deviations

Any change after this file is hashed is listed in `RESULTS.md` under "Deviations", with its reason. `verify.py` checks the hashes and fails on any change that is not documented.
