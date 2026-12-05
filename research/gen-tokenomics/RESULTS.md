# Results: GEN tokenomics before the paper

> **Not financial advice.** This file reports what four public sources say about GEN supply, issuance, rewards and penalties, and what those numbers imply under stated assumptions. It contains no price, no forecast and no recommendation. Every assumption is labelled; change it in `calculator.py` to see its effect.

Pre-registration: `PREREGISTRATION.md`, commit `e4f0663`, pushed before any model run. All sources were accessed on 2026-12-05 at the pinned commits listed there. `verify.py` re-derives every number below.

## 1. What the sources say, side by side

60 quotes in `data/sources.json`: 9 from the guide, 12 from the whitepaper, 30 from the docs, 6 from the Clarke README and 3 from earlier work in this kit. There are also 14 constants read from the Clarke bytecode in `data/clarke_constants.json`; two more getters read storage. The ids below point to those files, which give each quote, its file and line (or PDF page), and its URL.

Status, using the frozen rule (PREREGISTRATION.md section 3):

- **consistent:** every source that states the quantity agrees;
- **conflict:** two sources give different values for the same quantity;
- **gap:** one source states something the others leave out or keep qualitative;
- **wording:** a sentence can be read two ways.

No source is treated as the right one.

| # | Topic | Status | Guide | Whitepaper | Docs | Contract / Clarke / kit |
|---:|---|---|---|---|---|---|
| 1 | Genesis supply / issuance base | **gap** | G1 "4.2B" | W1 "specified in" | — | `INFLATION_BASE` = 4200000000000000000000000000 |
| 2 | Issuance at launch | **conflict** | G4 "9% a year at launch"<br>G2 "9%" | — | D15 "configured bootstrap rate" | `INFLATION_INITIAL` = 90000000000000000<br>model: rate_at_epoch1 = 0.08934<br>model: year1_issuance_pct_genesis_E365 = 0.08629 |
| 3 | Issuance floor | **wording** | G2 "4%"<br>G4 "4%" | — | D15 "configured floor" | `INFLATION_FINAL` = 40000000000000000<br>model: annualised_floor_E365 = 0.03977 |
| 4 | Curve shape between 9% and 4% | **gap** | G3 "on a fixed curve" | W5 "inflation schedule" | D15 "declines toward" | `INFLATION_MID` = 1440000000000000000000<br>`INFLATION_STEEPNESS` = -3000000000000000 |
| 5 | Epochs per year | **gap** | — | — | D25 "at least 1 day" | C4 "1 day"<br>model: year1_issuance_pct_genesis_E360 = 0.08512 |
| 6 | Inflation split (stake / owners / developers / DAO) | **wording** | G5 "fees alone" | W5 "staker/validator/developer/DAO" | D11 "75%"<br>D12 "15%"<br>D13 "10%"<br>D14 "0%"<br>D29 "the DAO" | `INFLATION_STAKER_BPS` = 7500<br>`INFLATION_VALIDATOR_BPS` = 1500<br>`INFLATION_DEVELOPER_BPS` = 1000<br>`INFLATION_DEEPTHOUGHT_BPS` = 0<br>K1 "15/90" |
| 7 | Fee split (stake / developer / DAO) | **gap** | G5 "fees alone" | — | D7 "85%"<br>D8 "10%"<br>D9 "5%"<br>D10 "10%/5%" | `daoFeeBps` (reads storage)<br>`developerFeeBps` (reads storage) |
| 8 | Same rate for every staked GEN | **wording** | G8 "the same rate" | — | D12 "15%"<br>D4 "0.6" | `INFLATION_VALIDATOR_BPS` = 1500 |
| 9 | Validator and delegator minimums | **consistent** | G7 "42,000"<br>G7 "42 GEN"<br>G8 "42 GEN" | W3 "42,000"<br>W9 "42,000"<br>W10 "42 GEN" | D1 "42,000"<br>D2 "42 GEN" | `DEFAULT_VALIDATOR_MIN_STAKE` = 42000000000000000000000<br>`DEFAULT_DELEGATOR_MIN_STAKE` = 42000000000000000000<br>C1 "42,000"<br>C2 "42 GEN" |
| 10 | Unbonding | **consistent** | G7 "7-epoch" | W11 "7 epochs" | D6 "7 epochs"<br>D24 "seven epochs" | `VALIDATOR_UNBONDING_PERIOD` (reads storage) |
| 11 | Idleness slash | **gap** | G6 "1%" | W4 "1%"<br>W6 "1%" | D16 "1%"<br>D20 "80%" | K3 "0.8%"<br>K3 "0.2%" |
| 12 | Deterministic-violation (fraud) slash | **gap** | G6 "5%"<br>G7 "5%" | W2 "1% validator / 5%"<br>W7 "1% validator / 5% leader"<br>W8 "10%" | D17 "5%"<br>D18 "1%"<br>D19 "10%" | `slashPercentages` (reads storage)<br>`maxSlashPercentagePerEpoch` (reads storage) |
| 13 | Validator capacity | **wording** | — | W12 "1543" | D3 "1,000" | `MAX_SAFE_VALIDATORS` = 1543 |
| 14 | Developer share of inflation | **consistent** | G3 "burns can only lower it" | — | D26 "10%"<br>D27 "1×"<br>D28 "burned"<br>D30 "unclaimed inflation" | `INFLATION_DEVELOPER_BPS` = 1000 |
| 15 | Slash caller incentive | **consistent** | — | — | D22 "1%" | `SLASH_CALLER_INCENTIVE_BPS` = 100 |
| 16 | Bradbury delivery check | **consistent** | — | — | — | K2 "99.7M"<br>model: bradbury_100_epochs_GEN = 9.973e+07 |
| 17 | Status of the tokenomics paper | **gap** | G9 "COMING SOON"<br>G1 "4.2B" | W1 "specified in" | — | — |

Notes, by row:

1. **Genesis supply / issuance base.** Only the guide states a supply. The whitepaper defers supply to the forthcoming paper; the docs give no figure. The contract's 4.2B is the base issuance is multiplied by, not a supply cap.
2. **Issuance at launch.** The guide says 9% a year at launch (as a ceiling). In the bytecode 9% is the logistic's upper asymptote: the annual rate at the first epoch is 8.934%, and 365 one-day epochs mint 8.63% of 4.2B in year one (8.51% for 360 epochs).
3. **Issuance floor.** Both say 4%. In the contract it is a 4% annual rate on the fixed 4.2B base, converted per epoch as (1.04)^(1/360) - 1: 167.0M GEN per 365 one-day epochs (3.98% of 4.2B). As a share of supply it is lower: 2.67% of supply in year 10 of the baseline.
4. **Curve shape between 9% and 4%.** No text source gives the shape. The bytecode is a logistic in epochs, midpoint 1,440 epochs, steepness 0.003/epoch; the rate is within 0.1 point of the floor from epoch 2,737.
5. **Epochs per year.** epochInflation converts the annual rate with ln(1+r)/360 (constant 2777777777777777 in the bytecode), while Clarke epochs last 1 day (365 a year), and the docs allow longer epochs. Calendar-year issuance therefore depends on epoch length, which no source ties to the rate.
6. **Inflation split (stake / owners / developers / DAO).** The numbers agree: 75/15/10/0 in the docs and the bytecode, and 0% to the DAO matches the guide. The whitepaper lists a DAO split in the epoch-level distribution and the keeper page says the epoch's fees and inflation go to validators, developers and the DAO; both read as if the DAO receives inflation, which the numbers say it does not.
7. **Fee split (stake / developer / DAO).** Only the docs give 85/10/5. The contract getters (daoFeeBps, developerFeeBps) read storage, so their values are not in any public source this study used. The docs say storage, receipt and message buckets sit outside the split.
8. **Same rate for every staked GEN.** True of the 75% stake-pool share. Validator owners also receive the 15% operations allocation, so per GEN they earn more (baseline year 1: 19.1% owner vs 11.1% delegator, nominal).
9. **Validator and delegator minimums.** All four families agree. The live minimums (validatorMinStake, delegatorMinStake) read storage.
10. **Unbonding.** Text sources agree; the contract getter reads storage. In calendar time, 7 epochs is at least 7 days after epoch 0.
11. **Idleness slash.** All say 1%. Only the docs add that 80% comes from self-stake and 20% from delegated stake (on chain: 0.8% of self-stake and 0.2% of delegated stake, stake-economics README:34).
12. **Deterministic-violation (fraud) slash.** The guide gives the leader's 5% only. The whitepaper and docs add 1% for other responsible validators and a 10% per-epoch cap. Contract values read storage.
13. **Validator capacity.** The docs give 1,000 maximum active validators; the bytecode constant MAX_SAFE_VALIDATORS and the whitepaper's capacity example use 1,543. No source says whether these bound the same set.
14. **Developer share of inflation.** Consistent. Implication: with no fees, a tenth of the curve is burned, so net issuance is 90% of the curve.
15. **Slash caller incentive.** Consistent.
16. **Bradbury delivery check.** The first 100 epochs of the bytecode curve sum to 99.73M GEN; stake-economics recorded 99.7M received up front for 100 inflation epochs.
17. **Status of the tokenomics paper.** The guide lists 4.2B and 9% to 4% under 'What the paper specifies', but the published whitepaper contains neither; both point to a companion paper that is not yet out.

**Count:** 17 topics: 5 consistent, 1 conflict, 7 gaps, 4 wording. The one numeric conflict is small (9% "at launch" in the guide against 8.93% at the first epoch in the contract). The guide itself calls 9% a ceiling. Most of the findings are gaps:

- the shape of the curve, the issuance base and the year length appear only in the bytecode;
- the fee split appears only in the docs;
- the full slashing table is missing from the guide.

## 2. The issuance curve in the Clarke contracts

Read offline from `StakingInflation` and `Staking` in genlayer-networks `f1f0c92` (`data/clarke_constants.json`, `data/epoch_inflation_bytecode.json`). No chain access was used.

- **Rate.** `r(t) = 4% + 5% / (1 + exp(0.003 (t - 1440)))`, where `t` is the epoch number plus one. It is 8.934% at the first epoch, 6.5% at epoch 1,440, and within 0.1 point of 4% from epoch 2,737.
- **Amount per epoch.** `4.2B x ((1 + r)^(1/360) - 1)`, divided by the storage word that `inflationReductionFactor()` returns. That is 998,478 GEN at epoch 0 and 457,600 GEN at the floor.
  - The base is the constant `INFLATION_BASE` (4.2B), not the current supply.
  - The year inside the formula is 360 epochs. Clarke runs 1-day epochs, so a calendar year has 365.
- **Calendar years.** One-day epochs mint 8.63% of 4.2B in year one (8.51% if a year were 360 epochs). Even a flat 9% would give only 8.74% per 365 epochs, and the 4% floor gives 3.98%. Ten years mint 58.7% of 4.2B on the curve. Net of developer burns, supply grows 52.9% in the baseline.
- **Checks on this reading:**
  - the closed form matches the bytecode output to 1.0e-12 relative over 3,650 epochs (NC5);
  - the first 100 epochs sum to 99.73M GEN, against the 99.7M that Bradbury's staking contract received for 100 inflation epochs (stake-economics README:59, NC6);
  - `inflationReductionFactor()` returns the storage word the curve is divided by. A value of 2 halves epoch 10's amount and 0 makes the call revert. Its deployed value is not in any public source used here, so the model takes 1, and 0.5 in the sweep.

![Issuance per calendar year by shape](charts/issuance_by_shape.svg)

The linear 9%-to-4% path over 2,880 epochs (L8) issues almost exactly what the contract curve issues over 10 years: 52.92% against 52.93% supply growth. A logistic centred on epoch 1,440 has the same area as that straight line.

## 3. Holder outcomes over 10 years

The model is frozen in PREREGISTRATION.md section 4 and implemented in `scripts/model.py`. Every parameter's source or "assumption" label is in `data/results.json` under `param_sources`.

**Baseline (labelled):**

- Taken from the contract: the curve, the 75/15/10/0 split, fixed base, and 1-day epochs (365 a year).
- Assumptions, because no source gives them:
  - 60% of supply staked;
  - 30% of stake is validator self-stake;
  - fees of 0.1% of 4.2B in year one, with no growth;
  - no slashing;
  - no reduction factor;
  - all fees go to contracts linked to a Developer NFT.

**Definitions:**

- **Real yield** is the change in a holder's share of total supply: `(1 + nominal) / (1 + supply growth) - 1`.
- **Non-staker share** is the change in the share of supply held by someone who does not stake.

| Year | Issued, % of 4.2B | Issued, % of supply | Supply growth | Delegator nominal | Delegator real | Owner nominal | Owner real | Non-staker share | Fees to replace issuance, % of 4.2B |
|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| 1 | 8.63% | 8.63% | 7.78% | 11.10% | 3.08% | 19.06% | 10.47% | -7.21% | 9.14% |
| 2 | 8.43% | 7.82% | 7.05% | 10.04% | 2.80% | 17.19% | 9.48% | -6.58% | 8.92% |
| 3 | 7.92% | 6.86% | 6.19% | 8.81% | 2.47% | 15.02% | 8.32% | -5.83% | 8.39% |
| 4 | 6.94% | 5.66% | 5.10% | 7.27% | 2.06% | 12.32% | 6.86% | -4.86% | 7.35% |
| 5 | 5.69% | 4.42% | 3.99% | 5.68% | 1.63% | 9.57% | 5.37% | -3.84% | 6.03% |
| 6 | 4.75% | 3.54% | 3.20% | 4.57% | 1.33% | 7.65% | 4.32% | -3.10% | 5.03% |
| 7 | 4.27% | 3.09% | 2.79% | 3.99% | 1.17% | 6.66% | 3.77% | -2.71% | 4.52% |
| 8 | 4.08% | 2.87% | 2.59% | 3.71% | 1.09% | 6.19% | 3.51% | -2.53% | 4.32% |
| 9 | 4.01% | 2.75% | 2.48% | 3.56% | 1.05% | 5.93% | 3.36% | -2.42% | 4.25% |
| 10 | 3.99% | 2.67% | 2.41% | 3.45% | 1.02% | 5.75% | 3.26% | -2.35% | 4.22% |

Over 10 years: supply +52.9%, delegator real +19.1%, owner real +76.4%, non-staker share -34.6%.

**What drives the outcomes:**

1. **Non-stakers' share depends only on how much is issued.** It falls 34.6% over 10 years in the baseline.
   - The range across shapes is 26.4% (flat 4%) to 44.1% (flat 9%).
   - It is 41.1% if the rate applied to current supply instead of the fixed base.
   - The staking ratio has no effect on it.
2. **Delegators keep their share of supply only below about 83% staked when there are no fees.**
   - With no fees and no slashing, delegators receive `0.75 I / (sigma S)` while supply grows by `0.90 I / S`, because the developers' unused 10% is burned.
   - Real delegator yield is therefore zero at `sigma = 0.75 / 0.90 = 83.3%`, whatever the curve shape. The model gives |real yield| below 1e-14 there.
   - At 100% staked, delegators lose 1.17% of their share in year one and 6.3% over 10 years. The 15% owner allocation is what moves it. The stake as a whole keeps its share exactly (NC3).
3. **Validator owners earn more per GEN than delegators.** With 30% self-stake, owners earn 19.06% nominal in year one against 11.10% for delegators. With 10% self-stake it is 36.74%; with 50% it is 15.81%.
   - The guide's line that "every GEN in a validator's position earns the same rate" holds for the 75% pool share only (row 8).
4. **Fees large enough to replace issuance.** The 85% fee share equals the 90% of issuance paid to stake and owners at fees of 9.14% of 4.2B a year in year one (384M GEN). That falls to 4.22% (177M GEN) by year 10, as the curve reaches its floor.
   - The baseline's 0.1% is two orders of magnitude below that.
   - At 5% fees, year-one real delegator yield rises from 3.08% to 9.66%.
5. **The DAO earns from fees only.** In the baseline that is 0.21M GEN a year: 5% of 4.2M GEN of fees. The inflation share is 0% in every source that gives a number.
6. **Slashing moves supply more than it moves delegators.** Each slash takes 0.8% of self-stake and 0.2% of delegated stake; 99% of it is burned.
   - Four idleness slashes per validator per year cut 10-year supply growth from 52.9% to 41.6%.
   - Delegators' 10-year real outcome improves slightly, from 19.1% to 21.0%, because the burns shrink supply more than they cost delegators.
   - Owners lose: from 76.4% to 42.7%.
7. **Fees "unlock" issuance.** Developer inflation is paid only up to the fees of NFT-linked contracts, and the rest is burned.
   - With 0.1% fees, 35.8M GEN is burned in year one: most of the 36.2M developer share.
   - Higher fees therefore raise net issuance slightly. At 5% fees, non-stakers lose 36.5% over 10 years instead of 34.6%.

![Year-1 real delegator yield vs staking ratio](charts/delegator_real_yield_vs_staking.svg)

Grid (120 runs; `data/grid.csv`). Fees are 0.1% of 4.2B a year here; the other three fee levels are in the CSV.

| Shape | Non-staker share, 10 yr | Delegator real, 10 yr, at 20% / 40% / 60% / 80% / 100% staked |
|---|---:|---|
| C (contract logistic) | -34.6% | 295.3% / 60.8% / 19.1% / 2.5% / -6.3% |
| L4 (linear, 4 contract-years) | -30.8% | 230.1% / 51.2% / 16.6% / 2.3% / -5.4% |
| L8 (linear, 8 contract-years) | -34.6% | 295.3% / 60.8% / 19.1% / 2.5% / -6.3% |
| X2 (exponential, 2-year half-life) | -32.4% | 255.6% / 55.1% / 17.6% / 2.4% / -5.7% |
| F9 (flat 9%) | -44.1% | 546.8% / 90.3% / 26.5% / 3.2% / -8.7% |
| F4 (flat 4%) | -26.4% | 172.8% / 41.7% / 13.9% / 2.1% / -4.4% |

## 4. Sensitivity (one parameter at a time; `data/sensitivity.csv`)

| Change from baseline | Delegator nominal, yr 1 | Delegator real, yr 1 | Owner nominal, yr 1 | Delegator real, 10 yr | Non-staker share, 10 yr | Supply growth, 10 yr |
|---|---:|---:|---:|---:|---:|---:|
| **baseline** | 11.10% | 3.08% | 19.06% | 19.1% | -34.6% | 52.9% |
| curve shape = L4 | 10.47% | 2.92% | 17.95% | 16.6% | -30.8% | 44.4% |
| curve shape = L8 | 10.86% | 3.02% | 18.63% | 19.1% | -34.6% | 52.9% |
| curve shape = X2 | 10.29% | 2.87% | 17.63% | 17.6% | -32.4% | 47.9% |
| curve shape = F9 | 11.24% | 3.12% | 19.31% | 26.5% | -44.1% | 78.7% |
| curve shape = F4 | 5.15% | 1.51% | 8.63% | 13.9% | -26.4% | 35.9% |
| epochs per year = 360 | 10.95% | 3.04% | 18.79% | 19.0% | -34.4% | 52.4% |
| epochs per year = 300 | 9.13% | 2.57% | 15.58% | 17.2% | -31.8% | 46.5% |
| staked share = 0.2 | 37.11% | 27.22% | 68.73% | 295.3% | -34.6% | 52.9% |
| staked share = 0.4 | 17.10% | 8.65% | 29.91% | 60.8% | -34.6% | 52.9% |
| staked share = 0.8 | 8.21% | 0.41% | 13.98% | 2.5% | -34.6% | 52.9% |
| staked share = 1.0 | 6.52% | -1.17% | 11.04% | -6.3% | -34.6% | 52.9% |
| self-stake share = 0.1 | 11.10% | 3.08% | 36.74% | 19.1% | -34.6% | 52.9% |
| self-stake share = 0.5 | 11.10% | 3.08% | 15.81% | 19.1% | -34.6% | 52.9% |
| year-1 fees / 4.2B = 0.0 | 10.95% | 2.95% | 18.90% | 17.9% | -34.6% | 52.8% |
| year-1 fees / 4.2B = 0.01 | 12.46% | 4.26% | 20.52% | 30.5% | -35.0% | 53.8% |
| year-1 fees / 4.2B = 0.05 | 18.73% | 9.66% | 27.22% | 94.8% | -36.5% | 57.4% |
| fee growth per year = 0.5 | 11.10% | 3.08% | 19.06% | 30.8% | -35.0% | 54.0% |
| idleness slashes per validator-year = 1.0 | 10.89% | 3.11% | 18.13% | 19.6% | -33.3% | 50.0% |
| idleness slashes per validator-year = 4.0 | 10.26% | 3.20% | 15.40% | 21.0% | -29.4% | 41.6% |
| fraud slashes per validator-year = 0.1 | 10.99% | 3.10% | 18.60% | 19.4% | -34.0% | 51.5% |
| delivered share of curve = 0.5 | 5.58% | 1.62% | 9.37% | 10.8% | -21.0% | 26.5% |
| issuance base = supply | 11.54% | 3.20% | 19.85% | 24.0% | -41.1% | 69.7% |
| NFT-linked fee share = 0.0 | 11.10% | 3.09% | 19.06% | 19.2% | -34.6% | 52.8% |

## 5. Controls and cross-check

| Id | Control | Result |
|---|---|---|
| NC1 | zero issuance and zero fees | every yield exactly 0; supply stays at 4.2B: pass |
| NC2 | Bradbury flat share 15/(75+15) in 16.5–16.9% | 16.67%: pass |
| NC3 | 100% staked, no fees: the whole stake's real yield is 0 | max 2.3e-15: pass |
| NC4 | fees with zero issuance: no dilution | supply constant, dilution 0, delegator yield 1.43%: pass |
| NC5 | closed form vs bytecode, 3,650 epochs | max relative difference 1.0e-12: pass |
| NC6 | first 100 epochs vs Bradbury's 99.7M | 99,733,698 GEN: pass |
| NC7 | method A (epoch simulation) vs method B (year-level analytic, bytecode issuance) | 73/73 scenarios within tolerance; worst yield gap 1.67e-04 (limit 2e-4), worst supply gap 1.92e-05: pass |
| NC8 | conservation of supply and of issuance | max 1.6e-13: pass |

Method B is closest to its limit in the four-slashes scenario: supply differs by 1.92e-5 relative, against a limit of 2e-5. The gap comes from treating slashing as continuous within the year.

## 6. Predictions for the tokenomics paper (registered 2026-12-05, not yet scored)

- **P1.** The issuance schedule is a logistic in epochs: 9% start asymptote, 4% floor, midpoint 1,440 epochs, steepness 0.003 per epoch.
- **P2.** Issuance is defined on a fixed 4.2B base, not on current or circulating supply.
- **P3.** No claim that 9.0% of genesis is minted in year one; any first-year figure is in [8.0%, 9.0%). The model's figure is 8.63% for 1-day epochs.

The scoring rules are in `prereg.json`. When the paper appears, score each prediction as pass, fail or unscorable, quoting the paper's page.

## 7. Limitations

- **The staking ratio is held fixed.** Real outcomes depend strongly on it, and it is an assumption. No source publishes one, and a fixed ratio assumes other holders' flows offset compounding.
- **Storage-backed values are not read.** The reduction factor, the deployed fee splits, slash percentages, unbonding and epoch durations are storage-backed, so this study uses the documented defaults. The optional on-chain arm in the backlog would close this.
- **The bytecode is read with a small purpose-built EVM** (`scripts/minievm.py`). It is trusted here only because three things agree: the closed form, Bradbury's delivered amount and the reduction-factor probes.
- **Fees are in GEN as a share of 4.2B.** No price enters anywhere. The split of the 85% fee share between owners and delegators is assumed pro rata.
- **Fraud slashes assume the 80/20 split** that the docs state for percentage slashes.
- **The developer-inflation cap is applied per epoch**, with all fees treated as time-unit fees (`kappa` 1; 0 in the sweep).
- **Ten years of 1-day epochs** assumes no long epochs. With 300 epochs a year, year-one issuance is 7.10% of 4.2B.
- **Not the item-29 question.** This study does not model delivery over the bridge or its effect on governance supply.

## 8. Deviations from the pre-registration

- **D1.** In `scripts/run_all.py` the y-axis tick step of the second chart changed from 2 points to 10 points, because the first render was unreadable. No number changed. `verify.py` reverses the two edited lines and checks the frozen hash.
- **D2.** One source entry, K3, was added to `scripts/collect_sources.py` and `data/sources.json`: the on-chain 0.8% / 0.2% slash rates from stake-economics README:34. The first table had cited the flat-share line (K1) as evidence for row 11, which was the wrong line. The other 59 entries are unchanged. `verify.py` removes K3 and checks both frozen hashes.
- **D3.** Three files were added after the freeze:
  - `scripts/conflicts.py`, which writes the table in section 1 from the frozen sources;
  - `calculator.py`;
  - `verify.py`.
  None of them changes a model equation or a scenario.

- **D4.** The pre-registration and `scripts/collect_sources.py` say that the whitepaper text is committed in this repository at `research/claims-ledger/papers/genlayer-whitepaper-v2.txt`. It is not: that folder is git-ignored there, and genlayerlabs/research has no licence file. The 12 whitepaper quotes, their text lines, PDF pages and the text's sha256 (`bed9c70a…58dc`) are committed in `data/sources.json`.
  - To re-check them, run `pdftotext -layout` on the pinned PDF and put the result at that path.
  - `verify.py` re-checks the quotes at their line and page whenever that file is present (an optional pass, outside the N/N count). On the machine that produced this study, all 12 matched.

## 9. Reproduce

```
git clone --depth 1 https://github.com/genlayerlabs/research /tmp/tok52/research               # then check out the pinned commits
git clone --depth 1 https://github.com/genlayerlabs/genlayer-docs /tmp/tok52/genlayer-docs
git clone --depth 1 https://github.com/genlayerlabs/genlayer-networks /tmp/tok52/genlayer-networks
python3 scripts/read_bytecode.py /tmp/tok52/genlayer-networks   # constants + 3,650-epoch curve, offline
mkdir -p ../claims-ledger/papers && pdftotext -layout /tmp/tok52/research/papers/genlayer-whitepaper-v2.pdf ../claims-ledger/papers/genlayer-whitepaper-v2.txt
python3 scripts/collect_sources.py /tmp/tok52                   # 60 quotes with file:line
python3 scripts/run_all.py                                      # controls, grid, sensitivity, cross-check, charts
python3 scripts/conflicts.py                                    # source table
python3 verify.py                                               # re-derives everything, standard library only
```

The model steps need only this folder. The first two steps need the clones.
