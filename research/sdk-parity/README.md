# genlayer-js vs genlayer-py: which client methods exist on each side

Measured 20 Dec 2026 on the published packages, not the default branches:

- `genlayer-js` 2.2.1 (npm latest), type declarations: `inputs/genlayer-js-2.2.1-index.d.ts` (MIT).
- `genlayer-py` 0.19.2 (PyPI latest): `inputs/genlayer-py-0.19.2-genlayer_client.py` and `...-vesting_actions.py` (MIT).

Note: the `main` branch of `genlayerlabs/genlayer-js` (commit 1b7f50a, package.json 1.1.8) is far behind the 2.2.1 release. Counting from it would wrongly show no operator-transfer, vesting or lifecycle methods, so the published package is the only input used here.

## Counts (names on the client object)

| | JS 2.2.1 | Py 0.19.2 |
|---|---|---|
| core client | 45 | 58 (class `GenLayerClient`, staking included) |
| staking actions | 30 | (in the 58) |
| vesting | 59 methods on the client | 23 module-level functions, none on the class |

73 of the 134 JS names have a Py function of the same name once camelCase is converted to snake_case (and an optional `get_` prefix dropped). 61 JS names have none; 8 Py names have none on the JS side. `results.json` has the full lists.

## Present in JS, absent from the Py files (checked by text search)

- Transactions: `cancelTransaction`, `getTransactionQueuePosition`, `estimateTransactionGas`, `finalizeTransaction`, `finalizeIdlenessTxs`, `finalizeDecisions`, `resolveTransactions`, `getContractCode`, `transfer`.
- Staking reads: `getQuarantinedValidators`, `getQuarantinedValidatorsDetailed`, `getEpochInfo`, `getEpochData`, `getCurrentEpoch`, `isValidatorBelowMin`.
- NFT and rewards: `getContractNft`, `getDeveloperNft`, `getClaimableRewardsFromFees`, `getClaimableRewardsFromInflation`, `claimNftRewards`, `claimNftEpochs`.
- Vesting: all read accessors (`vestingName`, `vestingBeneficiary`, `vestingRevoked`, ...), plus the factory lookups (`getVestingForBeneficiary`, `getBeneficiaryVestings`, `isVestingAddress`, `getVestingFactoryAddress`).
- Browser only (expected): `connect`, `metamaskClient`.

## Present in Py, absent by name from JS

`get_transaction_lifecycle`, `get_appeal_quote`, `get_vesting_stake_info`, `fund_account` (JS has no such method; `request` can send `sim_fundAccount`). Three more look like renames, not gaps, and are not claimed as equivalent here: `validator_min_stake`, `delegator_min_stake` and `staking_epoch` (JS `getEpochInfo` returns these values) and `get_validator_join_context` (JS `getValidatorRegistrationContext`).

## Method

- JS: member names of `type GenLayerClient`, `interface StakingActions` and `interface VestingActions` in the declaration file.
- Py: public methods of class `GenLayerClient` (AST) plus public functions in `vesting/actions.py`.
- `verify.py`: 16 checks, including independent text searches for six sample methods and a planted-tree control.

## Limits

Name-level only: it does not compare arguments, return types or behaviour, and a renamed method counts as missing on one side. The Py vesting functions may be called as `vesting.fn(client, ...)`; this shows only that they are not methods on the class.

Run: `python3 -I parity.py inputs/genlayer-js-2.2.1-index.d.ts inputs/genlayer-py-0.19.2-genlayer_client.py inputs/genlayer-py-0.19.2-vesting_actions.py results.json`, then `python3 -I verify.py`.
