# Verdict Relay: Ethereum apps can now act on AI verdicts

**Ethereum apps can now act on AI verdicts. A GenLayer Intelligent Contract decides something only a model can judge, such as "was this order delivered?". Verdict Relay carries that decision, once it is FINALIZED and never before, to any EVM chain (Ethereum, Base, Arbitrum, a local anvil). There a Solidity contract can release or refuse funds on it. The parts: a `VerdictInbox` contract that accepts k-of-n relayer signatures (EIP-712) and holds each verdict through a confirmation delay and a one-relayer veto window; a TypeScript relayer that refuses to sign anything short of GenLayer finality; and an example `VerdictEscrow`.**

Headline run (December 4, 2026, [evidence](docs/LIVE_EVIDENCE.md)). Three real model verdicts on GenLayer studionet settled three escrows on an anvil chain: **2 released to the seller, 1 refunded to the buyer.** Three independent relayers watched each transaction. All three saw it ACCEPTED and declined to sign. The relayers signed only after FINALIZED. Each order then met four attacks: a single rogue signer, settling before finality, replaying the attestation, and settling inside the delay. **All 12 were refused on chain.** The EIP-712 digest the TypeScript relayer signed matched the one the Solidity contract computed in 3 of 3 cases.

Tests: **40 Foundry tests** (`forge test`, two of them fuzz tests at 512 runs) and **38 relayer tests** (`node --test`), all passing. `genvm-lint check` passes on the GenLayer contract. `forge lint src`: 0 warnings.

---

## The problem it solves

GenLayer is good at verdicts: is this claim true, was this delivered, does this text breach the policy. The money that wants to act on those verdicts mostly sits on Ethereum and its rollups. No Solidity contract can read GenLayer, and the obvious bridge is a script that polls a transaction and posts its result. That script has a timing problem. It posts too early:

- GenLayer reports a verdict as **ACCEPTED** about 17 seconds after submission, and as **FINALIZED** only after the appeal window: 30 seconds on studionet, about 30 minutes on chain 4221 ([research/appeal-window](../../research/appeal-window/)).
- Between the two, anyone can appeal. On the retired third chain 4221 deployment, appeals overturned **356** results ([research/appeal-economics](../../research/appeal-economics/)). An escrow that paid out on ACCEPTED would have paid on verdicts that later changed.
- A payout on Ethereum cannot be clawed back when GenLayer changes its mind.

Verdict Relay makes "only after finality" the rule in two places: the relayer, which will not sign, and the inbox, which will not let a contract act. It also refuses to let a single key decide.

## Architecture

```
 GenLayer (studionet 61999 / chain 4221)                      EVM chain (anvil here; Ethereum/Base in principle)
 ┌──────────────────────────────┐
 │ DeliveryJudge.judge(case,    │   PENDING → ACCEPTED ──(appeal window)──→ FINALIZED
 │   evidence) → "case:approved"│                │                              │
 └──────────────┬───────────────┘                │ relayers WAIT                │ relayers SIGN
                │ getTransaction (x2 reads)      ▼                              ▼
     ┌──────────┴─────────┬────────────────────┐
     │ relayer 1          │ relayer 2          │ relayer 3        each: own GenLayer client, two identical
     │ (own RPC client)   │                    │                  FINALIZED reads, EIP-712 sign
     └──────────┬─────────┴─────────┬──────────┘
                └─── k-of-n signatures (2 of 3), sorted by signer ───┐
                                                                     ▼
                                     ┌──────────────────────────────────────────────────────┐
                                     │ VerdictInbox.submit(verdict, resultBytes, sigs)      │
                                     │  • keccak(result) == resultHash                      │
                                     │  • ≥ k distinct relayers, strictly ascending, low-s  │
                                     │  • one record per GenLayer tx (replay → revert,      │
                                     │    conflicting quorum → frozen as Disputed)          │
                                     │ isFinal(tx) = Recorded                               │
                                     │   && now ≥ finalizedAt + confirmationDelay           │
                                     │   && now ≥ recordedAt + challengeWindow              │
                                     │ veto(tx): ANY one relayer, inside the window         │
                                     └───────────────┬──────────────────────────────────────┘
                                                     │ isFinal / recordOf / resultOf
                                     ┌───────────────▼──────────────────────────────────────┐
                                     │ VerdictEscrow.settle(order, glTxId)                  │
                                     │  source must be (61999, DeliveryJudge, "judge")      │
                                     │  "case:approved" → seller · "case:rejected" → buyer  │
                                     │  anything else / not final → revert                  │
                                     └──────────────────────────────────────────────────────┘
```

## Quick start

Needs [Foundry](https://github.com/foundry-rs/foundry/releases) (forge, anvil, cast) and Node 22.18 or later (the relayer runs TypeScript directly, with no build step).

```bash
cd integrations/verdict-relay

# 1. Contracts: build and test (no submodules, no network)
cd evm && forge test && cd ..

# 2. Relayer: install and test
cd relayer && npm ci && npm test && cd ..

# 3. The live demo: studionet verdicts → local anvil → escrow (about 7 minutes)
./scripts/demo.sh            # writes docs/live/run.json
```

The demo sends 4 studionet transactions (1 deploy, 3 verdicts) from a throw-away key that it creates in `~/.config/glkit/keys.json` (role `verdict_relay`, outside the repository, never printed). On the EVM side it uses only anvil's public dev accounts on a local chain.

Relaying a single transaction by hand:

```bash
cd relayer
node src/cli.ts check --network studionet --contract 0xGLContract --method judge --tx 0xGLTx
node src/cli.ts sign  --network studionet --contract 0xGLContract --method judge --tx 0xGLTx \
     --inbox 0xInbox --evm-chain-id 31337 --key-role relayer_1 --wait > sig1.json
# … relayers 2 and 3 do the same on their own machines …
node src/cli.ts submit --inbox 0xInbox --rpc http://127.0.0.1:8545 --evm-chain-id 31337 \
     --key-role submitter --threshold 2 --relayers 0xR1,0xR2,0xR3 sig1.json sig2.json
```

`check` exits 0 only when the verdict may be signed, and 2 while it must wait or is refused.

## What gets signed

```solidity
Verdict(uint256 glChainId, address glContract, bytes32 txId, string method, bytes32 resultHash, uint64 finalizedAt)
// domain: name "VerdictInbox", version "1", EVM chainId, verifyingContract = the inbox
```

| Field | Where the relayer gets it |
|---|---|
| `glChainId` | 61999 for studionet, 4221 for the testnet chain (Bradbury and Clarke) |
| `glContract`, `method` | the transaction's recipient and its GenVM calldata method. The relayer refuses any other contract or method than the one it watches |
| `txId` | the GenLayer transaction id |
| `resultHash` | `keccak256` of the canonical result bytes. A string return is its UTF-8 bytes. Anything else is canonical JSON: keys sorted, big integers as decimal strings. The inbox stores the bytes, so `resultOf(txId)` returns the value itself |
| `finalizedAt` | studionet: the accepted decision's `appealDeadline`, read from the transaction. Chain 4221: last-vote time plus the 1,800-second window. Both are **derived from chain data, not from a relayer's clock**, so independent relayers sign byte-identical messages |

The domain binds every signature to one inbox on one EVM chain. The test suite shows that a signature is useless on another inbox or after a chain-id change.

## The finality rule, from the kit's settlement policy

The relayer does not invent its own confirmation rule. It loads the machine-readable policy of the [settlement-safety study](../../research/settlement-safety/) ([`settlement-policy.v1.json`](../../research/settlement-safety/policy/settlement-policy.v1.json)) and runs under its tier **`T3_BRIDGE`**, "cross-chain release, mint or unlock". That tier waits for stored status **Finalized (7)**, a successful return and a latest-final read. `src/policy.ts` refuses to start under any tier that does not wait for FINALIZED, so a configuration mistake cannot turn the relay into a fast lane.

What the relayer does on each read:

| GenLayer state | Relayer |
|---|---|
| PENDING, PROPOSING, COMMITTING, REVEALING | wait |
| **ACCEPTED** | **wait**: the appeal window is open |
| APPEAL_COMMITTING, APPEAL_REVEALING | wait: the result may change |
| LEADER_TIMEOUT, VALIDATORS_TIMEOUT, UNDETERMINED | wait. The policy's rule for "no result" verdicts is to never act before FINALIZED; their two Bradbury appeals came late, at 1,240 s and 1,407 s |
| FINALIZED, `MAJORITY_AGREE`, returned value | hold the safety margin (5 s on studionet, 120 s on chain 4221), read again, sign only if both reads agree |
| FINALIZED as undetermined or with an error, or CANCELED | refuse: there is no verdict to relay |
| Two FINALIZED reads with different values | refuse, and report |

The study's main finding concerns the fast lane: on Bradbury, an accepted verdict still unchallenged after 180 seconds was appealed later only 1 time in 4,903. Verdict Relay deliberately does **not** use that lane. Its consumers move value that cannot be clawed back, which is exactly the case the policy sends to FINALIZED.

## Trust model

**What a k-of-n relayer set trusts.** The inbox does not verify GenLayer. It verifies that k of the n listed keys signed the same statement. So:

- **Safety (no false verdict is acted on)** needs fewer than k relayers to be dishonest **and** at least one honest relayer watching during the challenge window. A forged verdict needs k signatures to be recorded, and then any single honest relayer can `veto` it before `isFinal` turns true. k must be a strict majority of n (the constructor enforces `2k > n`), so two disjoint quorums cannot both exist. If one quorum signs two different results for the same transaction, the inbox freezes that record as Disputed. The conflicting submission itself is the evidence of equivocation.
- **Liveness (true verdicts arrive)** needs k honest, online relayers with working GenLayer RPC. Fewer than k means verdicts stop arriving; escrows then fall back to their deadline refund.
- **The owner** can change the relayer set, the threshold and the delays, and resolves disputes. In production that must be a timelock or multisig whose delay exceeds the challenge window. It is a single key in the demo.
- **The relayers trust their GenLayer RPC.** Each relayer reads twice, and the set should use independent endpoints and operators. A relayer pointed at a lying RPC signs a lie. That is why k is greater than 1 and one honest veto is enough.

**What the delays buy.** `isFinal` requires both `finalizedAt + confirmationDelay` and `recordedAt + challengeWindow`.

- The **confirmation delay** is a margin beyond GenLayer's own finality, against clock skew and against chain 4221's settlement on its parent chain lagging behind.
- The **challenge window** gives honest relayers time to compare the recorded verdict with their own read and veto it. It applies even to a verdict that finalized days ago, because the window is what makes "one honest relayer" sufficient.

**Safe confirmation depth (recommendation).**

| Network | Relayer signs at | `confirmationDelay` | `challengeWindow` | Why |
|---|---|---|---|---|
| studionet (demo) | FINALIZED + 5 s | 120 s | 60 s | Studio is a test environment; its window is 30 s |
| chain 4221 (Bradbury/Clarke) | FINALIZED + 120 s | ≥ 600 s | ≥ 1,800 s | FINALIZED comes about 30.5 min after submission, worst seen 40.1 min ([settlement-safety](../../research/settlement-safety/)). One appeal window of veto time is enough for a relayer on a 5-minute poll to catch a bad record |
| Future mainnet, high value | FINALIZED + the parent chain's own finality | ≥ the rollup's L1 finalization | ≥ 1 h, and owner timelock ≥ 24 h | Until the inbox checks state roots (below), the window is what stands behind a payout |

Never configure `confirmationDelay` as a substitute for waiting for FINALIZED. The relayer must not sign before it, whatever the delay.

**How this upgrades past trusting relayers.** Chain 4221 is an Arbitrum Orbit chain (as GenLayer's docs describe it; see [research/consensus-timing](../../research/consensus-timing/)): consensus runs in contracts (`ConsensusMain` and `ConsensusData`) on an EVM chain that settles to a parent chain. That opens two upgrades that remove the relayer from the trust path:

1. **State-root verification.** Replace "k signatures" with a Merkle-Patricia proof that the transaction's stored status in `ConsensusData` is Finalized (7), and that the contract's verdict storage holds the result, against a chain 4221 state root. The `Verdict` struct stays the same. Only `submit`'s check changes.
2. **Settled roots only.** Accept that state root only once the rollup's assertion containing it is confirmed on the parent chain (Orbit's assertion and challenge period), via the parent chain's rollup contract or a canonical cross-chain message. Relayers then become untrusted couriers: anyone can submit, and a lie fails the proof.

Neither is built here. The RPC for chain 4221 is not reachable from this machine, and its storage layout would have to be pinned per deployment. The k-of-n inbox with a one-honest veto is the practical step before that, and it fits the same interface.

## The reverse path: glevm

[glevm](../glevm/) is the opposite direction: a GenLayer Intelligent Contract reads Ethereum, Base, Arbitrum and Optimism at finalized blocks, with every validator agreeing on the exact answer. Its `CrossChainEscrow` releases GEN on GenLayer once a finalized Base payment is seen. The two together give a round trip. glevm lets a GenLayer contract judge on EVM facts; Verdict Relay lets an EVM contract act on that judgement. Both refuse non-final input for the same reason: an action on another chain cannot be undone.

## How this differs from existing kit work

| Closest kit item | What it does | What Verdict Relay adds |
|---|---|---|
| [integrations/glevm](../glevm/) (and glfeeds, glfx, gledgar, glgit, glsat, glshield) | Bring outside data **into** GenLayer contracts | The only item that carries GenLayer results **out** to another chain, and the kit's only Solidity/Foundry code |
| [research/settlement-safety](../../research/settlement-safety/) | Measures when an accepted verdict is safe to act on; publishes a policy file | Consumes that policy as executable configuration (`T3_BRIDGE`) and enforces it twice: in the relayer and in the inbox's delay and veto |
| [contracts/release-attest](../../contracts/release-attest/) | Validators attest facts about node releases, stored on GenLayer | Attestations here are relayer signatures over a GenLayer result, verified by an EVM contract |
| [integrations/genlayer-mcp](../genlayer-mcp/) | Read-only GenLayer chain reader for AI assistants | Reads one transaction's finality and turns it into a signed, on-chain-verifiable statement |
| [research/appeal-window](../../research/appeal-window/), [appeal-economics](../../research/appeal-economics/) | Why ACCEPTED is not final, and how often appeals overturn results | The rule in code: `ACCEPTED → wait`, tested state by state |

## Tests

**Foundry** (`evm/`, 40 tests, no forge-std or submodules: a 20-line cheatcode interface in `test/utils/Base.sol`):

- **Signatures:** the EIP-712 digest equals a hand-built encoding; an outsider is refused; a tampered `resultHash` is refused; result bytes that do not match the hash are refused; a bad-length signature is refused; a malleable high-s copy of a valid signature is refused; a signature after an EVM chain-id change is refused; a signature for another inbox is refused.
- **Threshold:** below threshold; the same signer twice; unsorted signers; a removed relayer; a raised threshold; the strict-majority rule (1 of 3 and 2 of 4 refused); only the owner can administer. Fuzz: any subset of relayers records if and only if its size ≥ k.
- **Replay and conflict:** the same attestation, and the same verdict under another quorum, revert `AlreadyRecorded`; a conflicting quorum freezes the record; a rejected record can never be rewritten.
- **Delay:** not final one second before `finalizedAt + delay`, final at it; the challenge window applies to old verdicts; `finalizedAt` in the future (beyond the skew) is refused; a single-relayer veto in the window, upheld or not; a veto after the window or by an outsider is refused. Fuzz: `isFinal` flips exactly at `max(finalizedAt + delay, recordedAt + window)`.
- **Escrow:** approved releases; rejected refunds; unrelayed, recorded-but-not-final and vetoed verdicts are refused; a verdict for another case, another contract, another method or another GenLayer network is refused; an unclear result is refused; settling twice is refused; deadline refund; duplicate case; a re-entrant seller cannot be paid twice.

**Relayer** (`relayer/`, 38 tests): a real, trimmed studionet FINALIZED transaction attests correctly, and its GenVM return value decodes; every non-final state waits (ACCEPTED, the appeal states, the timeouts, UNDETERMINED); the safety margin; canceled, undetermined and error outcomes are refused; wrong contract or method is refused. A synthetic **appealed-then-overturned** sequence (ACCEPTED approved → appeal → ACCEPTED rejected → FINALIZED rejected) signs only `rejected`. Two disagreeing FINALIZED reads are refused, and a lagging second read waits. The chain 4221 path: finality time is derived from the last vote plus 1,800 s, the value is read with `latest-final`, nothing is read while ACCEPTED, the 120-second margin applies, and a missing view method is refused. Canonical JSON, EIP-712 digest and domain separation, low-s signatures, aggregation (sorting, threshold, duplicates, outsiders, conflicts, signer mismatch), and the settlement policy loader (T3_BRIDGE accepted; T0 and T1 refused).

## Limits

- **The relayer set is trusted, as described above.** Nothing verifies GenLayer state on the EVM side yet.
- **Chain 4221 is verified offline only.** Its RPC was unreachable from this machine, so that code path (`readContract` at `latest-final`, `lastVoteTimestamp + 1,800 s`) ran against hand-built transactions in unit tests, not against the live chain. On 4221 the attested `method` is the view method that serves the verdict from finalized state, because receipts there carry no return value. That ties the verdict to the contract's finalized state rather than to the transaction's own return value.
- **The appeal was not exercised live.** Studionet's RPC rejected the appeal request (see the [evidence](docs/LIVE_EVIDENCE.md)), so the overturn path is tested with a synthetic sequence and with the inbox's veto and equivocation tests.
- **`finalizedAt` on chain 4221 is derived** from the observed 1,800-second window, which the docs make a governance parameter. Read it from the lifecycle when that is available; the policy file says the same.
- **The demo is one anvil chain, one GenLayer contract, three verdicts.** Not run against a public EVM network, by design: no real chain, no real funds.
- **Single-owner admin** in the demo; it must be a timelock or multisig anywhere real.
- **`string method` and canonical JSON** are conventions of this project. A consumer that needs a typed result should return a string from its Intelligent Contract, as `DeliveryJudge` does, or decode the JSON off chain.

## Files

| Path | What |
|---|---|
| `evm/src/VerdictInbox.sol` | k-of-n EIP-712 inbox, confirmation delay, challenge window, veto, equivocation freeze |
| `evm/src/VerdictEscrow.sol` | example consumer |
| `evm/test/` | 40 Foundry tests |
| `genlayer/delivery_judge.py` | the Intelligent Contract that produces the verdicts |
| `relayer/src/genlayer.ts` | reads GenLayer and applies the finality rule (studionet and chain 4221) |
| `relayer/src/verdict.ts` | the attestation format, signing, aggregation |
| `relayer/src/policy.ts` | loads the kit's settlement policy and pins tier T3_BRIDGE |
| `relayer/src/cli.ts` | `check`, `sign`, `submit` |
| `relayer/scripts/live-demo.ts`, `scripts/demo.sh` | the end-to-end run |
| `docs/LIVE_EVIDENCE.md`, `docs/live/run.json` | the recorded run |

Part of [clarke-validator-kit](../../README.md) · Blair White / ForeignRiches Capital.
