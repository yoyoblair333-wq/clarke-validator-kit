# Module 1. The four addresses and who holds what

**Time box: 15 minutes.** No server needed yet.

## Goal

By the end you can name the owner, the operator, the validator wallet and the staking contract, say which key signs what, and say where each key should live.

## Why it matters

Every command in this course takes one of these addresses. When I set up my first two Clarke validators, nearly every confusing moment came from mixing them up: a top-up that landed in the owner wallet and "didn't count", a dashboard pinned to the wrong address, a key sitting on the wrong machine. Ten minutes on this saves an hour later.

## Steps

1. Read this table slowly. It is the same split the official docs use (`validators/setup-guide.mdx`, "Understanding Validator Addresses").

   | Address | What it is | Who holds the key | Where it lives |
   |---|---|---|---|
   | **Owner** | Your money wallet. It pays the stake and controls the validator: join, deposit, exit, claim, identity, changing the operator. | You | Ideally off the server (your PC, a hardware wallet). The kit's path creates it on the server for convenience; module 6 covers what that means. |
   | **Operator** | The hot key the node signs consensus work with. It holds no stake. | The node | Imported into the node's keystore on the server. |
   | **Validator wallet** | A contract created when you join. Your stake and identity sit here. This is the address delegators, dashboards and explorers show. | Nobody. The owner controls it. | On chain. You get it from the join transaction. |
   | **Staking contract** | The network's staking contract. You never type it: the CLI already knows it for `testnet-clarke` (`--staking-address` only overrides it). | Nobody | On chain. |

2. Learn three rules that follow from the table:
   - **GEN sent to the owner wallet is only a balance.** It becomes stake only after `genlayer staking validator-deposit` moves it into the validator wallet (module 4).
   - **The operator must be a local CLI account when you join.** The CLI signs a proof of possession with the operator key. If it can't find that key, it stops with "must match a local CLI account so its proof of possession can be signed" (CLI v0.40.3, `src/commands/staking/validatorJoin.ts`).
   - **Never run two nodes with the same operator key at the same time.** That is double signing. The kit's `failover/` folder exists to make a standby safe; module 8 points to it.

3. Make an "address card" in your password manager or on paper, with four rows: name, address, where the key is, where the backup is. Leave the address column empty for now. You fill it in during modules 3 and 4.

## Exercise

**Find your operator address in three places and confirm they match.** Do this after module 5, then come back and tick it off.

```bash
grep operatorAddress /opt/genlayer/current/configs/node/config.yaml
genlayer account list
genlayer staking validator-info <VALIDATOR_WALLET> --network testnet-clarke
```

**Expected result:** the same 40-hex-digit address appears on the `operatorAddress:` line of the config, on the `operator` line of `account list`, and on the `Operator:` line under "Addresses" in `validator-info`. Upper and lower case may differ (one is checksummed); the digits must not.

## Self-check

```bash
sudo bash course-check.sh --module 1
```

Expected last line once module 5 is done:

```text
=> Module 1: PASS
```

Before module 5 it prints `=> Module 1: FAIL` because there is no `config.yaml` yet. That is expected.

## Quiz

1. Which address do delegators and dashboards show for your validator?
2. Which key must be inside the node, and which key would you rather keep off the server?
3. A 42,000 GEN top-up arrives in your owner wallet. Is your self-stake now 42,000 GEN?

Answers: [`../ANSWERS.md#module-1`](../ANSWERS.md#module-1).

Official reference: genlayer-docs `a171ba9`, `pages/validators/setup-guide.mdx`, "Create the Validator Wallet".
