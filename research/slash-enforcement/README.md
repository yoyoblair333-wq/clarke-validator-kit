# Who enforces a slash? GenLayer's lazy slashing, measured and simulated on chain

**GenLayer applies an idleness slash lazily: no earlier than two epochs after the strikes, inside a `validatorPrime()` call that anyone may send. I measured how that worked on two deployments of chain 4221 and then simulated what is still owed. The timing rule held in every case. Every one of the 129 slashes was applied by a transaction from the address that registered the slashed validator, and no third party ever applied one. On the retired test deployment 479 of 702 strikes are still uncharged: 121 from five validators that stopped priming while the network ran normally, and 358 from its last three epochs. A simulation at today's state indicates all 479 are still pending and that a call from an unrelated address would apply them: 116 slashes that the simulation prices at about 1.07 million GEN from validators and 6.50 million GEN from their delegators (the delegator figure is unverified; see finding 4).**

Date: December 3, 2026. Data: chain 4221 via `rpc.testnet-chain.genlayer.com`. Scope: Bradbury (staking `0xce16862e…`) and the retired third deployment (staking `0xd8fba96c…`), a test network that ran older contracts. Docs: `genlayer-docs` at its November 26, 2026 commit.

## TL;DR

| | Bradbury | Retired deployment |
|---|---|---|
| Strikes recorded (`SlashedFromIdleness`) | 24 | 702 |
| Validator-epochs with at least one strike | 12 | 233 |
| Slashes applied (`ValidatorSlash`) | 12 | 117 |
| Strikes charged so far | 24 (100%) | 223 (32%) |
| Applied exactly two epochs after the strike epoch | 12 of 12 | 104 of 117 |
| Applied later, at the validator's first priming after that | 0 | 13 of the other 13 |
| Slash-applying transactions | 12 | 111 |
| Sent by the address that registered the validator | 12 | 111 |
| Sent by anyone else | 0 | 0 |
| Strikes not yet charged | 0 | 479 |
| Of those, still pending in simulation | n/a | 479 of 479 |

1. **The documented mechanism is exact.** Every slash is inside a `validatorPrime(validator)` transaction, never earlier than two epochs after the strikes. No slash exists without matching strikes, and no validator with an enactable slash was primed without being slashed.
2. **The permissionless backstop was never used to apply a slash.** In 123 slash-applying transactions the sender was always the validator's registering address.
3. **Not priming defers a slash; it does not erase it.** Five validators on the retired deployment avoided 121 strikes' worth of slashes for up to 24 epochs by not being primed. A simulated call from an unrelated address today applies every one of them.
4. **The outstanding bill is large.** Simulating `validatorPrime` for the 55 validators with uncharged strikes applies 116 slashes: 1,071,269 GEN of validator stake and 6,498,470 GEN of delegated stake. The delegator figure is dominated by epoch 25 and rests on the simulation alone (finding 4).
5. **I could not confirm payment to the caller.** An event in each slash transaction carries 1% of the slash, which matches the documented caller incentive. All 123 real transactions were sent by registering addresses, to which the docs promise nothing, so they cannot show whether an outsider is paid. In simulation on the retired deployment, a call from an unrelated address produces the same events as one from the validator's owner, and the transfer trace shows no native-token transfer to either.
6. **Slashes are filed under the strike event's epoch field,** while the ban counter appears to follow the epoch in which the strike is recorded.
7. **Validators that were not being primed were still struck for missed duties** on the retired deployment, from epoch 4 onward, which the current docs, written for a later contract version, say should not happen.

Bradbury shows none of the delays: its 12 slashes all landed on time. All 12 were also self-applied, eight of them in one block, so Bradbury gives no evidence about whether an outsider would act.

## The method, and where it comes from

When a penalty depends on some party choosing to send a transaction, the standard empirical questions are who sends it, how late, and whether the reward covers the cost.

- **Liquidation studies.** Qin, Zhou, Gamito, Jovanovic and Gervais, "An Empirical Study of DeFi Liquidations: Incentives, Risks, and Instabilities" (IMC 2021), measure liquidations on Aave, Compound, MakerDAO and dYdX from chain data: who liquidates, when, and for what profit. I ask the same three questions of slashes. The analogy is methodological only; a liquidator competes on price, while priming pays a fixed share.
- **Keeper failure.** On March 12, 2020, MakerDAO's collateral auctions depended on keepers bidding. Contemporary analysis counts 1,462 of 3,994 liquidation auctions won with bids of 0 DAI, about $8.32 million of collateral, during network congestion and a price crash. The usual lesson is that a permissionless incentive is not the same as guaranteed execution.
- **Deferred slashing applied in protocol.** Polkadot also defers slashes (27 or 28 eras depending on the version, inside the bonding period) so governance can cancel a mistaken one with `cancel_deferred_slash`. After the deferral the chain applies the slash itself, without needing a volunteer.
- **Paid inclusion.** Ethereum rewards the block proposer who includes a slashing proof with a fraction of the slashed validator's effective balance: 1/4096 since the Electra upgrade, 1/512 before it. The reward goes to a party that is already producing the block.

GenLayer combines Polkadot's review delay with a keeper-style trigger. The docs ([Slashing](https://docs.genlayer.com/understand-genlayer-protocol/core-concepts/optimistic-democracy/slashing), [Network keeper roles](https://docs.genlayer.com/validators/network-keeper-roles), [Staking guide](https://docs.genlayer.com/developers/staking-guide)) say:

- Idleness or failure to reveal costs 1% of stake, 80% from self-stake and 20% from delegated stake. These values "can differ by deployment".
- A two-epoch delay lets governance correct an erroneous slash "before it can be enforced".
- The deduction is "applied lazily when someone calls `validatorPrime()`".
- Priming is permissionless "so a validator cannot reliably avoid enforcement by refusing to process itself".
- The caller receives 1% of an applied slash when "the caller is not the validator being primed".
- The keeper-roles table lists the risk if nobody primes: "Validator misses selection; pending slashes go unenforced." It also says the GenLayer Foundation operates a baseline set of keepers today.
- A validator cannot claim an exit until slashing for the epochs it backed has been settled.

So the docs already name the risk. This report measures how often it materialised and what is still outstanding.

## Data and definitions

- **Strike:** one `SlashedFromIdleness` event on the deployment's slashing contract, keyed by the epoch field inside the event (finding 6).
- **Slash:** one `ValidatorSlash` event on the staking contract: validator, amount taken from self-stake, amount taken from delegators, and the epoch the slash is for.
- **Epoch at a block:** the highest epoch number in an `EpochAdvance` event at or before the block.
- **Priming:** a transaction to the staking contract calling `validatorPrime(address)` (selector `0xfe276137`). I fetched every block containing a `ValidatorPrime` event and read the transactions: 388 direct calls on Bradbury and 1,167 on the retired deployment. Prime events emitted by other functions (49 and 77) are not counted as calls.
- **Registering address:** the first address in the validator's `ValidatorJoin` event. The docs describe three roles (owner, operator key, validator wallet contract). I did not resolve which role this address holds on each deployment, so I do not call it "the validator".
- **Simulation:** `eth_simulateV1` against the latest block, sending `validatorPrime(v)` repeatedly from `0x…dEaD`, an address with no relation to any validator, and reading the events. Nothing was sent to the chain.

Files: [`data/slashes.csv`](data/slashes.csv) (129 applied slashes), [`data/unenforced.csv`](data/unenforced.csv) (55 validators with uncharged strikes), [`data/pending_simulated.csv`](data/pending_simulated.csv) (116 simulated slashes), [`data/stats.json`](data/stats.json). Strike and prime-level data are not in the repository; they come from the event scans described in my earlier studies and can be re-fetched from the RPC.

## Findings

### 1. Timing: two epochs, then the first priming

For a strike epoch *e*, every slash was applied in epoch *e*+2 or later.

| Applied in | Bradbury | Retired |
|---|---|---|
| *e*+2 | 12 | 104 |
| *e*+3 | 0 | 5 |
| *e*+4 | 0 | 1 |
| *e*+5 | 0 | 3 |
| *e*+6 | 0 | 1 |
| *e*+7 | 0 | 3 |

All 13 late slashes were applied in the first epoch at or after *e*+2 in which the validator was primed. They sit in 9 transactions for 6 validators.

"On time" here means the right epoch. Within the epoch, Bradbury's 12 slashes landed 128 to 361 blocks in (median 226). On the retired deployment 87 of 104 landed within 100 blocks (median 23), and four took more than 9,000 blocks (9,534, 9,538, 30,256 and 42,922).

The reconciliation closes in both directions. Of 233 validator-epochs with strikes on the retired deployment, 117 were slashed and 116 were not, and none of the 116 had a priming at or after *e*+2. No slash exists without strikes in its epoch.

### 2. Who sent the transactions

| | Bradbury | Retired |
|---|---|---|
| Slash-applying transactions | 12 | 111 |
| Sent by the validator's registering address | 12 | 111 |
| All direct `validatorPrime` calls | 388 | 1,167 |
| Sent by the validator's registering address | 372 | 1,167 |
| Sent by another address | 16 | 0 |

On the retired deployment every one of 1,167 priming calls came from the registering address of the validator being primed. Each of the 62 senders primed exactly one validator.

On Bradbury 16 calls came from six other addresses:

- 8 from `0x57030e28…`, which primed the same validator (`0x9d9a0390…`) once per epoch from epoch 3 to 10. That looks like the validator's own second key.
- 7 from four addresses priming validators for which I have no `ValidatorJoin` event, so I cannot classify them.
- 1 from `0x913c8ca1…`, the address that owns ten of the chain's staking contracts, priming `0x866b5946…` in epoch 3.

The last is the only case I found where the sender is identifiably not the validator's registering address or an apparent second key. I did not establish that the two are controlled by different parties; the sender looks like a deployer address. No slash was pending at the time. So calls from non-registering addresses are accepted, but none has ever applied a slash.

This sample could hardly show a keeper at work. Nodes prime themselves early in each epoch, so an outsider's chance came only before the 9 late transactions, for the five validators in finding 3, and for the epoch 23 to 25 slashes left pending since the network stalled.

### 3. Five validators that deferred their slashes

| Validator | Stake at join | Primed in epochs | Uncharged strike epochs | Uncharged strikes |
|---|---|---|---|---|
| `0xd27ed8f2…` | 50,000 GEN | never | 2 to 25 (13 epochs) | 40 |
| `0xf00f26f5…` | 0.01 GEN | never | 2 to 25 (13 epochs) | 42 |
| `0x4f6ed768…` | 0.01 GEN | never | 2 to 25 (14 epochs) | 42 |
| `0x41a3a5ab…` | 24,850 GEN | 2–4, 11–16 | 16 to 25 (6 epochs) | 20 |
| `0x52838f0c…` | 24,850 GEN | 2–4, 11–16 | 16 to 25 (6 epochs) | 20 |

Counting only strike epochs up to 22, when the rest of the network was still producing 45 to 60 prime events per epoch, these five account for all 42 uncharged validator-epochs and 121 uncharged strikes.

The first three joined in epoch 0 and have no other staking events except their bans (14, 14 and 12). They were struck, banned for two epochs, struck again on return, and so on.

The last two show the mechanism directly. Their slashes for epochs 4, 6 and 8 were all applied in epoch 11, in consecutive blocks, when they resumed priming.

Were the deferred slashes lost? No. Simulated today:

- `0xd27ed8f2…` needs 15 consecutive `validatorPrime` calls to catch up. Together they apply 13 slashes totalling 13,839 GEN, starting at 1,200 GEN (2.4% of 50,000 for three strikes) and shrinking as the stake does.
- The two 0.01 GEN validators catch up in 16 and 17 calls, for slashes of a fraction of a thousandth of a GEN each.
- `0x41a3a5ab…` and `0x52838f0c…` owe 17,541 and 17,204 GEN of self-stake across six epochs each, plus 330 GEN from delegators between them.

None of these validators has claimed a withdrawal. One validator with a pending slash (`0xa003e629…`) started an exit in epoch 27 and has not claimed. So I found no case of stake leaving with a slash outstanding, which is what the docs promise. I did not test whether a claim would be refused.

### 4. What is still owed

| Strike epochs | Validator-epochs | Strikes | Self-stake slash | Delegator slash |
|---|---|---|---|---|
| 2 to 22 (network priming normally) | 42 | 121 | 33,178 GEN | 330 GEN |
| 23 to 25 (network stalled) | 74 | 358 | 1,038,091 GEN | 6,498,141 GEN |
| Total | 116 | 479 | 1,071,269 GEN | 6,498,470 GEN |

The simulation returned a slash for every one of the 116 uncharged validator-epochs and for no others. Self-stake amounts are computed on the validator's stake at the time of application, so they would differ slightly after other changes. Delegator amounts appear to depend on the delegated stake of the strike epoch (two validators show a delegator slash for epoch 16 and none for any later epoch), and I did not establish exactly how they are computed.

The last three epochs dominate. My stake-economics study describes epoch 25, which ran from block 446,826 to 736,562 during a leader-timeout storm. Prime events fell from 52 in epoch 24 to one in epoch 25 and one in epoch 27, so slashes for epochs 23 to 25 had almost no chance to be applied: 4 of 362 strikes were. The delegator figure needs caution. 6.29 million of the 6.50 million GEN comes from epoch-25 slashes, and at the documented 0.2% per strike those amounts imply about 571 million GEN delegated against about 20 million GEN of self-stake. For the ten validators with slashes in both epochs 24 and 25, the delegated base implied by the epoch-25 amount is about four times the base implied one call earlier. The likely cause is a burst of test delegations: `DelegatorJoin` events total about 130 million GEN in epoch 21 and 450 million GEN in epoch 23, against about 12 million in all earlier epochs, and a deposit made in epoch 23 becomes active in epoch 25. The one epoch-25 slash that was really applied shows the same proportion (6,595 GEN from the validator, 34,849 GEN from its delegators). My stake-economics study could not reconcile delegated stake on this deployment, so treat the delegator total as what the simulation reports, not as a confirmed liability.

For comparison, the 117 slashes actually applied took 375,019 GEN from validators and about 66,370 GEN from delegators (the delegator total is from the event scan, not `slashes.csv`).

### 5. The caller incentive

Each slash transaction carries an event with topic `0xc37acea6…`. Its amount equals 1% of the sum of the self-stake and delegator slashes in 12 of 12 Bradbury slashes and 111 of 117 retired ones. The other six are in transactions that apply two or three slashes and differ by under 0.1%. That matches `SLASH_CALLER_INCENTIVE_BPS = 100` in the docs.

Three observations about payment:

- In all 123 real transactions the sender's balance changed by exactly the gas paid (0.000011 to 0.000022 GEN). Those senders were registering addresses, for which the docs promise nothing.
- In simulation on the retired deployment, a call from an unrelated address and a call from the validator's owner produce the same events, the same amounts and the same gas, and the transfer trace shows no payment to either.
- The event is emitted in both cases.

So the 1% is computed on both deployments. On the retired deployment I see no sign it is paid to an outside caller within the transaction. It may be credited somewhere I did not look, or the retired contracts may predate the payment. The transfer trace records only native-token transfers, so a credit held in contract storage would not appear; the docs say the reward is "deducted from the epoch's slashed pool before the remainder is burned". The comparison also cannot tell the two callers apart if the contract's rule tests for the validator's wallet contract, since neither the owner nor the unrelated address is that contract. I could not test Bradbury because it has no pending slash to simulate.

If the incentive were paid as documented, the 13 late slashes (41,351 GEN of self-stake) would have offered about 414 GEN plus 1% of the delegator share, against gas near 0.00002 GEN per call. Gas is not a keeper's whole cost, and testnet GEN has no market value, so the absence of keepers on a test network is unsurprising.

### 6. Slashes follow the strike's epoch field

Nine of the retired deployment's 702 strikes carry an epoch field one behind the epoch in which they were recorded (my [three-strikes study](../three-strikes/) covers this). Counting strikes by recording epoch leaves 3 slashes with no strikes and 5 primed validator-epochs with no slash. Counting by the field removes all 8. So the pending slash is filed under the field's epoch. The three-strikes study found the ban counter fits the recording epoch better, though that was inferred from events and not read from the contract. If both readings are right, a strike near an epoch boundary counts toward a ban in one epoch and a slash in the previous one. This is also why this report counts 233 validator-epochs and that one 236.

### 7. Strikes for validators that were not being primed

The Staking concept page says "A validator that is not primed is excluded from the next selection set until processing catches up", and the staking guide says an epoch-0 joiner that does not prime in epoch 2 is excluded from selection in epoch 4. Epoch-0 joiners with at least the minimum stake are active in epoch 2 without priming, so epoch-2 strikes are expected for `0xd27ed8f2…`. For the two 0.01 GEN validators even the epoch-2 strikes are unexpected under the current docs.

Strikes after that are not:

- The three never-primed validators were struck in 12 or 13 later epochs each, through epoch 25.
- `0x6d3fc241…` was struck in epochs 19 and 21 while its slashes for epochs 16 and 17 sat unapplied until epoch 23, which means it was not primed from epoch 18 to 22.
- Two of the three never-primed validators held 0.01 GEN, far below the 42,000 GEN minimum that the docs say an epoch-0 validator needs to be active.

The strike type codes match transaction-status codes, which suggests the phase in which a duty was missed:

| Validator | Pending (1) | Proposing (2) | Committing (3) | AppealCommitting (10) |
|---|---|---|---|---|
| `0xd27ed8f2…` | 11 | 9 | 20 | 0 |
| `0xf00f26f5…` | 37 | 0 | 4 | 1 |
| `0x4f6ed768…` | 37 | 0 | 4 | 1 |

85 of the 124 strikes are in the Pending phase (activation). Proposing and Committing strikes suggest leader and committee duties, but I inferred the type mapping and did not confirm it.

I cannot tell which of these explains it: the retired contracts did not remove unprimed or under-minimum validators from selection; a ban's expiry put them back; or older node software issued strikes wrongly. I have only seen this on the retired deployment.

## What this means

- **For the protocol:** delay and lazy application work as written, and in simulation pending slashes are still enactable months after the network stalled. The weak point is the one the docs already list: when nobody primes, slashes wait. On the retired deployment they waited up to 24 epochs while the validators kept being struck and banned.
- **For operators on Bradbury:** your own node applies your slash. All 12 Bradbury slashes were sent by the validator's registering address within 361 blocks of the epoch start.
- **For anyone considering a keeper:** `genlayer staking prime-all` exists. A long-unprimed validator needs many calls to catch up (15 for 24 epochs here). Confirm the incentive is actually paid before relying on it.
- **For delegators:** on the retired deployment the delegators of 49 validators face pending slashes that the simulation prices at about 6.5 million GEN, a figure I could not fully reconcile (finding 4). A delegator looking at stake there today sees a balance that overstates what they would keep.

## Recommendations

1. **Apply matured slashes without relying on a volunteer,** for example during epoch advance with a bounded batch per block. Polkadot's deferred slashes are applied by the chain, and its SDK notes discuss the cost of doing that in one block, so the batch bound matters.
2. **Confirm that Bradbury excludes unprimed and under-minimum validators from selection.** Finding 7 shows the retired deployment did not, or that strikes were issued wrongly.
3. **Expose pending slashes.** A view or event listing enactable pending slashes with amounts would let delegators see their real exposure and let keepers find work. Today the amount appears only when the slash is applied or simulated.
4. **Verify the caller incentive on Bradbury** and document where it is paid, and whether the validator's owner and operator keys count as "the validator" for the rule that excludes it.
5. **Check that `prime-all` targets validators with pending slashes that have stopped priming,** and that it repeats the call until a long-unprimed validator has caught up.
6. **Document which epoch a slash is filed under,** since it appears to differ from the epoch the ban counter uses.

## Limitations

- Two deployments. I did not examine the two large unlisted deployments or the earlier ones.
- The retired deployment was a test network with older contracts, scripted traffic and validators below the documented minimum stake. Its behaviour may not carry over, and its tokens had no value.
- Bradbury has 12 slashes, all on time, 8 of them in a single block. It says nothing about third-party enforcement.
- The uncharged strikes are uncharged as of today. They are pending, not cancelled.
- The simulation runs against current state from one unrelated address. It shows what a call would do now. It does not prove a real transaction would be accepted, and it is not a test on Bradbury.
- I did not test whether a withdrawal claim is refused while a slash is pending.
- I did not identify who controls the sending addresses. 62 senders are not necessarily 62 independent operators.
- Strike-type meanings are inferred from the documented status codes.
- "Never primed" means no `validatorPrime` call or `ValidatorPrime` event naming the validator in the blocks I scanned.
- The MakerDAO, Polkadot and Ethereum figures are from the cited sources and were not measured by me.
- My idleness-bans report says the retired deployment's slashes were "worth about 219 strikes". The exact count is 223; that estimate is superseded. My stake-economics report says nothing was primed in epoch 25; one validator was primed in its last block, with no slash.

## Open questions for the GenLayer team

1. Is the 1% caller incentive paid in the same transaction on Bradbury, and to which address?
2. Do the owner and operator keys count as "the validator" for that rule?
3. On Bradbury today, can a validator that is not primed, or is below the minimum, still be selected?
4. Should the 116 pending slashes on the retired deployment be applied or cancelled?

## How this was reviewed

An independent reviewer with access to the data files and the docs recomputed every figure in the first draft and found no arithmetic errors, but required thirteen changes to the claims, and a second pass on the revised draft required fifteen more, mostly to soften what the simulation can show and to flag the delegator total. A second reviewer checked the reasoning and the prior-research section. Both objected that the draft called deferred slashes "never charged" without testing whether they still existed, treated an undecoded event as irrelevant, and cited an out-of-date Ethereum figure. The simulation, the full scan of priming calls, the balance check on all 123 transactions and the decoding of the incentive event were added in response. A third reviewer could not open the file.

## Sources

- GenLayer docs: [Slashing](https://docs.genlayer.com/understand-genlayer-protocol/core-concepts/optimistic-democracy/slashing), [Network keeper roles](https://docs.genlayer.com/validators/network-keeper-roles), [Staking guide](https://docs.genlayer.com/developers/staking-guide), [Staking](https://docs.genlayer.com/understand-genlayer-protocol/core-concepts/optimistic-democracy/staking)
- Qin et al., [An Empirical Study of DeFi Liquidations: Incentives, Risks, and Instabilities](https://arxiv.org/abs/2106.06389), IMC 2021
- Whiterabbit, [Black Thursday for MakerDAO: $8.32 million was liquidated for 0 DAI](https://medium.com/@whiterabbit_hq/black-thursday-for-makerdao-8-32-million-was-liquidated-for-0-dai-36b83cac56b6), March 2020
- Polkadot docs, [Offenses and Slashes](https://docs.polkadot.com/node-infrastructure/run-a-validator/staking-mechanics/offenses-and-slashes/), and Polkadot SDK notes on deferred slash application
- Ethereum consensus specifications (Electra, EIP-7251) for the whistleblower reward quotient; Ben Edgington, [Upgrading Ethereum: Slashing](https://eth2book.info/latest/part2/incentives/slashing/) for the earlier value
