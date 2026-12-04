# Live evidence: three studionet verdicts settled three escrows on an anvil chain

Run on December 4, 2026, with `scripts/demo.sh`. Full machine record, every event with its time:
[`live/run.json`](live/run.json).

- GenLayer side: studionet (chain id 61999). `DeliveryJudge` ([`../genlayer/delivery_judge.py`](../genlayer/delivery_judge.py)) deployed at `0x097f430Be796ddefb2635a0176Fd9d244A2B3C71`, deploy transaction `0xbb61fb04…e4531`.
- EVM side: a fresh local anvil chain (chain id 31337). `VerdictInbox` with 3 relayers, threshold 2, `confirmationDelay` 120 s, `challengeWindow` 60 s, clock skew 60 s. `VerdictEscrow` bound to studionet, the `DeliveryJudge` address and method `judge`. Accounts are anvil's public dev accounts; amounts are 1 test ETH per order on the local chain.
- Three relayer processes, each with its own GenLayer client, watched every transaction independently and each needed two identical FINALIZED reads before signing.

## The three verdicts

| Order | GenLayer transaction | Model verdict (5 validators) | Relayed result | Escrow outcome | Seller received |
|---|---|---|---|---|---|
| A: signed-for delivery, buyer confirms | `0x5f9e885e…cd05174` | 3 agree, 2 idle, `MAJORITY_AGREE` | `order-A-r1:approved` | **Released** | 1 test ETH |
| B: "returned to sender", buyer says nothing arrived | `0xb7a3f4b7…f41840c` | 3 agree, 2 idle, `MAJORITY_AGREE` | `order-B-r1:rejected` | **Refunded** to buyer | 0 |
| C: locker pickup with buyer's code | `0xbebb934e…160668eb` | 3 agree, 2 idle, `MAJORITY_AGREE` | `order-C-r1:approved` | **Released** | 1 test ETH |

## What each relayer saw (order A)

| Time (UTC) | Relayer 1 | Relayer 2 | Relayer 3 |
|---|---|---|---|
| 18:48:13 | PENDING: wait | PENDING: wait | PENDING: wait |
| 18:48:39 | ACCEPTED: **not final, wait** | ACCEPTED: **not final, wait** | (COMMITTING) |
| 18:48:54 | | | ACCEPTED: **not final, wait** |
| 18:49:12 to 18:49:27 | FINALIZED: sign | FINALIZED: sign | FINALIZED: sign |

GenLayer's own record gives `finalizedAt` = 18:48:48 (the appeal deadline of the accepted decision, 30 s after acceptance). Orders B and C followed the same pattern: ACCEPTED observed by all three relayers, signatures only after FINALIZED.

## Refusals observed on the EVM chain

Every one of these happened for each of the three orders (12 of 12 attempts refused, none accepted):

| Attempt | When | Revert |
|---|---|---|
| A rogue relayer forges a "final" attestation from the ACCEPTED data and submits it with only its own signature | while ACCEPTED | `BelowThreshold(1, 2)` |
| Settle the escrow with the GenLayer transaction id | while ACCEPTED (nothing recorded) | `VerdictNotFinal(txId)` |
| Re-submit the identical 2-of-3 attestation | right after recording | `AlreadyRecorded(txId)` |
| Settle the escrow | right after recording, inside the delay | `VerdictNotFinal(txId)`; `secondsUntilFinal` 74, 60, 60 |

After anvil's clock was advanced past `secondsUntilFinal`, `settle` succeeded: 2 releases, 1 refund.

## Cross-language check

For each verdict the TypeScript relayer's EIP-712 digest equalled `VerdictInbox.digest(v)` read from the deployed contract (`digest_parity: true`, 3 of 3), and the inbox accepted the viem signatures.

## Gas on anvil

| Call | Gas |
|---|---|
| `VerdictInbox.submit` (2 signatures, about 20-byte result) | 206,680 to 206,700 |
| `VerdictEscrow.settle` (release) | 118,673 |
| `VerdictEscrow.settle` (refund) | 114,626 |

## What did not happen live

- **The appeal.** Order C was meant to be appealed the moment it was accepted. `appealTransaction` (genlayer-js 2.2.0) failed with "Invalid parameters were provided to the RPC method" and the transaction finalized unappealed. This matches the kit's earlier experience on studionet ([fee-estimate-accuracy](../../../research/fee-estimate-accuracy/), 8 attempts, no appeal round ran). The appealed and overturned path is tested offline only (relayer test "appealed then overturned before finality", and the inbox's veto and equivocation tests).
- **A first attempt** (judge transaction `0x74b9ea76…c6f5193`, case `order-A`) was stopped after the ACCEPTED probes because one probe called a wallet-client method that does not exist. Nothing was relayed from it. It is kept in `run.json` under `superseded_attempt_1`.
- **Chain 4221.** Its RPC is not reachable from this machine; that path ran only in unit tests.

Studionet transactions used: 1 deploy, 4 `judge` calls, 1 appeal request that the RPC rejected.
