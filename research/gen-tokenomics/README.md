# GEN tokenomics before the paper: what the guide, whitepaper, docs and Clarke contracts each say, and a reproducible yield and dilution model

> **Not financial advice.** This is a source comparison and an arithmetic model. It contains no price, no forecast and no recommendation. Every input that no public source fixes is labelled as an assumption, and you can change it in `calculator.py`.

**Headline, in plain English.** The four public sources agree on the staking basics: a 42,000 GEN validator minimum, a 42 GEN delegation minimum, 7-epoch unbonding, 1% idleness slashes, and no inflation to the DAO. Only the Clarke contract says *how* issuance falls from 9% to 4%. It follows an S-shaped curve with its midpoint at epoch 1,440. The rate is applied to a fixed 4.2B base, not to current supply, and the formula assumes a 360-epoch year while Clarke runs 365 one-day epochs. As a result, year one mints 8.63% of 4.2B rather than 9%, and the 4% floor is about 2.7% of supply by year 10. In the model, people who do not stake lose about a third of their share of supply over 10 years (34.6%). With no fees, delegators keep their share only if less than 83.3% of supply is staked, because validator owners receive a separate 15% of issuance. Fees would have to reach about 9% of 4.2B a year (384M GEN) to replace issuance in year one, and about 4.2% by year 10.

Key numbers (all sources accessed 2026-12-05 at pinned commits):

- **60 quotes and 14 bytecode constants, compared across 17 topics:** 5 consistent, 1 conflict, 7 gaps, 4 wording issues. The full side-by-side table is in [`RESULTS.md`](RESULTS.md) section 1.
  - **Conflict:** the guide says "9% a year at launch". The contract's rate at the first epoch is 8.934%, and one-day epochs mint 8.63% of 4.2B in year one.
  - **Gaps:**
    - the curve's shape, its fixed base and its 360-epoch year are only in the bytecode;
    - the 85/10/5 fee split is only in the docs, and its contract getters read storage;
    - the guide gives the leader's 5% fraud slash but not the 1% for other validators or the 10% per-epoch cap.
  - **Wording:**
    - the guide says every staked GEN "earns the same rate", but owners also receive the 15% operations share;
    - the whitepaper and the keeper-roles page name the DAO among recipients of epoch inflation, while the numbers give it 0%;
    - the docs give 1,000 maximum active validators, while the bytecode has `MAX_SAFE_VALIDATORS` = 1,543.
- **The Clarke issuance curve, read offline from the genlayer-networks artifacts:** `r = 4% + 5% / (1 + exp(0.003 (epoch + 1 - 1440)))`, paid per epoch as `4.2B x ((1 + r)^(1/360) - 1)`.
  - It matches the bytecode to 1e-12.
  - Its first 100 epochs sum to 99.73M GEN, matching the 99.7M Bradbury received for 100 inflation epochs.
- **Ten years, baseline** (labelled assumptions: 60% staked, 30% self-stake, fees 0.1% of 4.2B a year):
  - supply grows 52.9%;
  - a delegator's share of supply grows 19.1%;
  - a validator owner's share grows 76.4%;
  - a non-staker's share falls 34.6%.
- **Swept parameters:**
  - the curve shape (six shapes);
  - the staking ratio (20–100%);
  - fees (0–5% of 4.2B a year) and fee growth;
  - self-stake share, slashing frequency, epoch length, the reduction factor, and whether the rate applies to the fixed base or to supply.
  - The run count is 131: a 120-run grid plus 23 one-at-a-time runs, with overlaps.
- **Checks.** Eight negative controls pass, including zero issuance giving zero dilution and 100% staking giving the stake as a whole zero real yield. The year-level analytic cross-check agrees with the epoch simulation in 73 of 73 scenarios.
- **Three predictions for the forthcoming tokenomics paper**, registered 2026-12-05 and not yet scored. They are listed below.
- `verify.py`: **34/34** checks pass, standard library only.

## How the study was run

1. **Pre-registration first** (commit `e4f0663`, pushed before any model run). `PREREGISTRATION.md` and `prereg.json` freeze the source-extraction rule, the conflict rule, the model equations, the grid, the controls, the tolerances and the predictions. The scripts and input data were in the same commit; their SHA-256 values are in `PREREGISTRATION.sha256`. Section 2 of that file lists what had been looked at before freezing.
2. **Sources.** The guide, whitepaper, docs and Clarke artifacts were shallow-cloned at pinned commits. `scripts/collect_sources.py` records each quote with its file and line (whitepaper: text line and PDF page) and URL. The live guide and docs economic-model page were also fetched on 2026-12-05 and matched.
3. **Bytecode.** `scripts/read_bytecode.py` runs the contracts' constant getters and `epochInflation(e)` for 3,650 epochs on a small offline EVM (`scripts/minievm.py`, `scripts/keccak.py`). No RPC call and no transaction were made.
4. **Model.** `scripts/model.py` runs epoch by epoch (method A). `scripts/crosscheck.py` is an independent year-level analytic calculation (method B) that takes issuance from the bytecode series. `scripts/run_all.py` runs both, the controls and the sweep, and writes the data and charts.
5. **Source table.** `scripts/conflicts.py` places each topic side by side and applies the frozen status rule.
6. **Verification.** `verify.py` shares no code with `scripts/`. It checks:
   - the pre-registration hashes and the documented deviations;
   - every quote against the kit files, and every value inside its quote;
   - the whitepaper quotes, at their line and page, when the whitepaper text is present (it is git-ignored, see deviation D4);
   - the bytecode hashes, selectors and constants;
   - the curve, by its own closed form;
   - every model number, with its own epoch loop;
   - `calculator.py`, against the results;
   - every number in this README and in `RESULTS.md`;
   - `MANIFEST.sha256`.

## Predictions for the tokenomics paper (dated 2026-12-05)

- **P1.** The issuance schedule is a logistic in epochs: 9% start, 4% floor, midpoint 1,440 epochs, steepness 0.003.
- **P2.** Issuance is defined on a fixed 4.2B base, not on current supply.
- **P3.** The paper does not claim 9.0% of genesis is minted in year one; any first-year figure lies in [8.0%, 9.0%).

## Reproduce

```
python3 verify.py                    # everything below, offline, standard library only
python3 calculator.py --sigma 0.4 --fees 0.01   # your own assumptions
python3 scripts/run_all.py           # rebuild results, CSVs and charts
```

`RESULTS.md` section 9 lists the commands that rebuild `data/` from fresh clones.

## Files

- `PREREGISTRATION.md`, `prereg.json`, `PREREGISTRATION.sha256`: the frozen plan.
- `RESULTS.md`: the source table, curve facts, holder outcomes, sensitivity, controls, predictions, limitations and deviations.
- `data/`:
  - `sources.json`: 60 quotes;
  - `clarke_constants.json`;
  - `epoch_inflation_bytecode.json`;
  - `bytecode/`: the four deployedBytecode blobs, MIT, GenLayer Labs Corp., with provenance;
  - `conflicts.json`;
  - `results.json`, `baseline_years.csv`, `grid.csv`, `sensitivity.csv`;
  - `verify_results.json`.
- `charts/`: issuance by shape, and real delegator yield against staking ratio (SVG).
- `calculator.py`: a one-file offline calculator.
- `verify.py`, `MANIFEST.sha256`.
