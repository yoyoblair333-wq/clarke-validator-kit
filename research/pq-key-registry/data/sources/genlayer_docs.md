# Source notes: GenLayer validator and staking docs

Read December 4, 2026, through a web-fetch tool (the sandbox's HTTP client is refused by its proxy
for docs.genlayer.com, so raw pages are not saved or hashed). Paraphrase, short quotes marked.

## https://docs.genlayer.com/validators/setup-guide

- Three addresses. Owner: the only address that can withdraw stake; keep it in a cold wallet.
  Operator: the "hot wallet on your server that signs blocks". Validator Wallet: a smart contract
  created on join, "your validator's on-chain identity".
- The operator keystore is a geth-compatible encrypted file; its passphrase goes in
  GENLAYERNODE_PASSWORD, not on the command line.
- Phase 3 registration needs the operator public key and a proof of possession bound to the owner,
  the chain and the validator-wallet factory; the old validatorJoin(address) flow is not to be used.
- Replacing a node: stop the old one first; never run two nodes with the same operator key.

## https://docs.genlayer.com/understand-genlayer-protocol/core-concepts/optimistic-democracy/staking

- The owner joins, deposits, exits, claims, changes the operator and controls identity. Losing the
  owner key can permanently block exits, claims and operator changes.
- The operator signs activations, proposals, commits and reveals.
- The owner can replace the operator through a "delayed two-step operator transfer".
- Deposits become active two epochs later. Minimums: 42,000 GEN for a validator, 42 GEN for a
  delegator (governance-configurable). Validators can be banned or quarantined.

## https://docs.genlayer.com/developers/staking-guide

- `validatorJoin(operatorPubKey uint256[2], possessionProof bytes)`; the proof is the operator key's
  signature over a possession message "bound to the wallet factory and the caller". The exact
  message format is not given on the page.
- Rotation: the owner calls `initiateOperatorTransfer` on the ValidatorWallet; after a delay the owner
  or the pending operator calls `completeOperatorTransfer`; only the owner can
  `cancelOperatorTransfer`. The delay length is not stated.
- Epochs last at least 14 days by default (later epochs at least 1 day). Exits unlock at exitEpoch + 7.

## How this study uses it

The registry binds a PQ key to (ValidatorWallet, owner, operator): the owner sends, the operator
co-signs, which mirrors the existing Phase 3 proof-of-possession pattern for the operator key. The
cut-over plan is expressed in epochs and reuses the documented 2-epoch activation and 7-epoch exit.
None of these docs mention post-quantum keys.
