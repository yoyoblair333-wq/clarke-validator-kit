# Who enforces a slash? Lazy, keeper-dependent slashing on GenLayer, measured on chain

**GenLayer's docs say an idleness slash is applied two epochs late, when someone calls `validatorPrime()` for the validator, and that anyone may make that call for a 1% reward so that a validator cannot dodge the penalty by not priming itself. I tested each part of that on chain 4221. The timing rule holds in every case I found. The enforcement assumption does not: all 129 slashes on the two deployments I examined were applied by the slashed validator's own address, no third party ever enforced one, and on the retired deployment 479 of 702 strikes (68%) were never charged at all.**

Date: December 3, 2026. Data: chain 4221 via `rpc.testnet-chain.genlayer.com`. Scope: Bradbury (staking `0xce16862e…`) and the retired third deployment (staking `0xd8fba96c…`). Docs commit: `genlayer-docs` as of November 26, 2026.

## TL;DR

| | Bradbury | Retired deployment |
|---|---|---|
| Strikes recorded (`SlashedFromIdleness`) | 24 | 702 |
| Validator-epochs with at least one strike | 12 | 233 |
| Slashes applied (`ValidatorSlash`) | 12 | 117 |
| Strikes charged | 24 (100%) | 223 (32%) |
| Applied exactly two epochs after the strike epoch | 12 of 12 | 104 of 117 |
| Applied later, at the validator's first priming after that | 0 | 13 of 13 remaining |
| Applied by the validator's own address | 12 of 12 | 111 of 111 transactions |
| Applied by anyone else | 0 | 0 |
| Strikes never charged | 0 | 479 |

1. **The documented mechanism is exact.** Every slash sits in the same transaction as a `validatorPrime(validator)` call, never earlier than two epochs after the strikes. There is no slash without matching strikes and no primed validator with an enactable slash that was skipped.
2. **Nobody but the validator ever enforced a slash.** The docs give a 1% reward to an outside caller. In 123 slash-applying transactions the sender was always the address that registered the validator.
3. **So an unprimed validator is not slashed.** Three validators on the retired deployment were never primed. They collected 124 strikes and 40 bans over 24 epochs and lost nothing. One of them had joined with 50,000 GEN.
4. **Pending slashes worth 41,351 GEN waited one to five extra epochs** until the offending validators primed themselves. At the documented 1%, about 413 GEN in rewards was available to any outsider for transactions that cost about 0.00002 GEN each. Nobody took it.
5. **358 strikes from the retired deployment's last three active epochs were never charged** because priming stopped when the network wound down.
6. **Slashes are keyed to the strike event's epoch field,** not to the epoch in which the strike is recorded. My [three-strikes study](../three-strikes/) found the ban counter does the opposite.
7. **Unprimed validators still received duties** on the retired deployment, including leader and committee duties, although the staking guide says a validator that does not prime is excluded from selection.

Bradbury shows none of the failures: its 12 slashes all landed on time. But all 12 were also self-applied, so the permissionless path has not been exercised on either deployment.

## The method, and where it comes from

This is a standard question in protocol research: when a penalty depends on an outside party choosing to act, measure who acts, how late, and whether the reward covers the cost.

- **Liquidation studies.** Qin, Zhou, Gamito, Jovanovic and Gervais, "An Empirical Study of DeFi Liquidations" (IMC 2021), measure liquidations on Aave, Compound, MakerDAO and dYdX from chain data: who liquidates, when, and what they earn. I use the same three measurements for slashes.
- **Keeper failure.** On March 12, 2020, MakerDAO's auctions depended on keepers bidding. Under congestion few did, and reports from the time count 1,462 of 3,994 liquidation auctions won with zero bids, about $8.32 million of collateral. The lesson usually drawn is that a permissionless incentive is not the same as guaranteed enforcement.
- **Deferred slashing done in protocol.** Polkadot also delays slashes so governance can cancel a mistaken one (a 27 or 28 era window, with a `cancel_deferred_slash` call). There the deferred slash is applied by the chain itself at the start of the target era. GenLayer has the same delay for the same stated reason, but leaves the application to a transaction someone must send.
- **Paid inclusion.** Ethereum pays the block proposer who includes a slashing proof one 512th of the slashed validator's effective balance. The reward goes to a party that is already producing the block.

GenLayer's design is closest to the keeper model. The docs describe it in [Slashing](https://docs.genlayer.com/understand-genlayer-protocol/core-concepts/optimistic-democracy/slashing) and [Network keeper roles](https://docs.genlayer.com/validators/network-keeper-roles):

- 1% of stake per idleness strike, 80% from self-stake and 20% from delegated stake.
- A two-epoch delay so governance can correct an erroneous slash.
- The deduction is "applied lazily when someone calls `validatorPrime()`".
- Priming is permissionless "so a validator cannot reliably avoid enforcement by refusing to process itself".
- When the caller is not the validator being primed, the caller receives 1% of the slashed amount.

## Data and definitions

- **Strike:** one `SlashedFromIdleness` event on the deployment's slashing contract. I key each strike by the epoch field inside the event (see finding 6).
- **Slash:** one `ValidatorSlash` event on the staking contract. Its fields are the validator, an amount and the epoch the slash is for.
- **Epoch at a block:** the highest epoch number in an `EpochAdvance` event at or before that block.
- **Priming:** a `ValidatorPrime` event naming the validator.
- **Caller:** the `from` address of the transaction containing the slash, fetched for all 123 such transactions. All 123 call `validatorPrime(address)` (selector `0xfe276137`) on the staking contract.
- **Validator's own address:** the first address in the validator's `ValidatorJoin` event (the account that registered it).

Files: [`data/slashes.csv`](data/slashes.csv) lists all 129 slashes. [`data/unenforced.csv`](data/unenforced.csv) lists the 55 validators with strikes that were never charged. [`data/stats.json`](data/stats.json) holds the totals.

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

All 13 late slashes were applied in the first epoch at or after *e*+2 in which the validator was primed. On Bradbury the 12 slashes landed 128 to 361 blocks into the target epoch (median 226). On the retired deployment 87 of the 104 on-time slashes landed within 100 blocks of the epoch start (median 23).

The reconciliation is complete in both directions. Of 233 validator-epochs with strikes on the retired deployment, 117 were slashed and 116 were not, and none of the 116 had a priming at or after *e*+2. No slash exists without strikes in its epoch.

### 2. Who applied the slashes

| | Bradbury | Retired |
|---|---|---|
| Slash-applying transactions | 12 | 111 |
| Distinct senders | 11 | 47 |
| Distinct validators slashed | 11 | 47 |
| Sender is the validator's registering address | 12 | 111 |
| Senders that primed more than one validator | 0 | 0 |

Each sender primed exactly one validator, its own. No address behaved like a keeper.

I checked the sender's balance one block before and at the transaction block for six of these transactions (two on Bradbury, four on the retired deployment). In all six the balance fell by exactly the gas paid, between 0.0000174 and 0.0000207 GEN. That is consistent with the documented rule that a validator priming itself earns no reward.

### 3. Validators that were never primed

| Validator | Stake at join | Strikes | Bans | Primings | Slashes |
|---|---|---|---|---|---|
| `0xd27ed8f2…` | 50,000 GEN | 40 | 14 | 0 | 0 |
| `0xf00f26f5…` | 0.01 GEN | 42 | 14 | 0 | 0 |
| `0x4f6ed768…` | 0.01 GEN | 42 | 12 | 0 | 0 |

These three joined in epoch 0. Their only staking events are one join, one deposit and their bans. They were struck in epoch 2, banned for two epochs, struck again on return, and so on through epoch 25.

Two more validators (`0x41a3a5ab…` and `0x52838f0c…`, 24,850 GEN each at join) primed in epochs 2 to 4, stopped, and resumed in epochs 11 to 16. Their slashes for epochs 4, 6 and 8 were all applied in epoch 11, in consecutive blocks, when they resumed. After epoch 16 they stopped again, and their 40 strikes from epoch 16 onward were never charged.

Together these five validators account for all 42 validator-epochs (121 strikes) that went uncharged while the rest of the network was still priming normally.

### 4. The reward nobody collected

The 13 late slashes total 41,351 GEN and sat enactable for one to five epochs. At the documented 1%, an outsider calling `validatorPrime()` for those validators would have earned about 413 GEN. The smallest late slash was 26 GEN, a reward of 0.26 GEN, against a gas cost near 0.00002 GEN.

So the reward was far larger than the cost, and still nobody claimed it. I can think of three reasons and cannot tell them apart from events:

- Testnet GEN has no market value, so there was nothing real to earn.
- Nobody was running a keeper. I know of no public tool that lists enactable pending slashes.
- The caller reward may not have existed in the retired deployment's code. I could not confirm that it did.

For the three never-primed validators I cannot state a pending amount, because the amount is only emitted when the slash is applied.

### 5. Strikes at the end of the network

Priming on the retired deployment ran at 45 to 60 calls per epoch through epoch 24, then fell to one call in epoch 25 and one in epoch 27. Strikes from epochs 23, 24 and 25 could only be charged from epochs 25, 26 and 27. Of 362 strikes in those epochs, 4 were charged (one validator primed in epoch 27) and 358 were not.

### 6. Slashes follow the strike's epoch field

80 strikes on chain carry an epoch field one behind the epoch in which they were recorded (see the three-strikes study). Counting strikes by recording epoch leaves 3 slashes with no strikes and 5 primed validator-epochs with no slash. Counting by the field removes all 8. So the pending slash is filed under the field's epoch, while the ban counter follows the recording epoch. A strike near an epoch boundary can count toward a ban in one epoch and a slash in the previous one.

### 7. Unprimed validators still received duties

The staking guide says a validator whose node does not call `validatorPrime()` is "excluded from validator selection". The three never-primed validators' strikes carry these type codes (which match transaction-status codes):

| Validator | Pending (1) | Proposing (2) | Committing (3) | AppealCommitting (10) |
|---|---|---|---|---|
| `0xd27ed8f2…` | 11 | 9 | 20 | 0 |
| `0xf00f26f5…` | 37 | 0 | 4 | 1 |
| `0x4f6ed768…` | 37 | 0 | 4 | 1 |

A strike in the Proposing or Committing phase means the validator had been given a leader or committee duty. That happened from epoch 2 through epoch 25 without a single priming. I have only seen this on the retired deployment, which ran older code, so it may already be fixed.

## What this means

- **For the protocol:** the two-epoch delay and lazy application work as written. What the data does not support is the claim that permissionless priming makes avoidance unreliable. On a network with no keepers, not priming was a complete defence against idleness slashing for 24 epochs.
- **For operators on Bradbury:** your node applies your own slash. All 12 Bradbury slashes were sent by the slashed validator's own address within 361 blocks of the epoch start.
- **For anyone considering running a keeper:** a call costs about 0.00002 GEN. At 1% of the slash, any pending slash above roughly 0.002 GEN covers it. Every late slash in this data was at least 10,000 times that.
- **For delegators:** a validator that stops priming stops being charged, and by the staking guide it also stops having deposits and withdrawals processed. I did not measure what happens to delegators' exits in that state.

## Recommendations

1. **Apply enactable slashes without relying on a volunteer.** Options that keep the two-epoch review window: apply them inside epoch advance (as Polkadot does at era start), or apply them when the validator is next selected for a duty.
2. **Do not select a validator that has not been primed for the epoch,** or confirm that Bradbury already enforces this. Finding 7 shows it was not enforced on the retired deployment.
3. **Publish pending slashes.** A view or event that lists enactable pending slashes with amounts would let anyone build a keeper. Today the amount is only visible after the slash is applied.
4. **Ship a reference keeper.** The reward is documented, but in this data it was never collected.
5. **Document the epoch a slash is filed under,** since it differs from the epoch the ban counter uses.

## Limitations

- Two deployments only. I did not examine the two large unlisted deployments or the earlier ones.
- Bradbury has 12 slashes, all applied on time by the validators themselves. It gives no evidence either way on whether a keeper would act there.
- The retired deployment was a test network running older contracts. Its behaviour, especially finding 7 and the caller reward, may not carry over.
- "Validator's own address" means the registering address in `ValidatorJoin`. I did not separately identify operator keys.
- The balance check covers 6 of 123 transactions.
- Reward figures apply the documented 1% to observed slash amounts. They are what the docs imply, not payments I observed.
- Two unnamed events accompany each slash (`0x9fc1c62f…`, whose third topic is the caller, and `0xc37acea6…`, whose amount is exactly 1.00% of the slash in 85 of 123 transactions (12 of 12 on Bradbury, 73 of 111 on the retired deployment)). I have not decoded them and draw no conclusion from them.
- Per-strike slash size is covered in my [stake-economics study](../stake-economics/); I did not re-derive it here.
- Figures for the MakerDAO event are from contemporaneous reports, not my own measurement.

## Open questions for the GenLayer team

1. On Bradbury today, can a validator that never primes still be selected?
2. Was the 1% caller reward present in the retired deployment's contracts?
3. What does `0xc37acea6…` record?
4. Is a pending slash ever cancelled or expired if it is not applied, for example at exit?

## Sources

- GenLayer docs: [Slashing](https://docs.genlayer.com/understand-genlayer-protocol/core-concepts/optimistic-democracy/slashing), [Network keeper roles](https://docs.genlayer.com/validators/network-keeper-roles), [Staking guide](https://docs.genlayer.com/developers/staking-guide)
- Qin et al., [An Empirical Study of DeFi Liquidations: Incentives, Risks, and Instabilities](https://arxiv.org/abs/2106.06389), IMC 2021
- Whiterabbit, [Black Thursday for MakerDAO: $8.32 million was liquidated for 0 DAI](https://medium.com/@whiterabbit_hq/black-thursday-for-makerdao-8-32-million-was-liquidated-for-0-dai-36b83cac56b6), March 2020
- Polkadot docs, [Offenses and Slashes](https://docs.polkadot.com/node-infrastructure/run-a-validator/staking-mechanics/offenses-and-slashes/); Polkadot SDK notes on deferred slash application
- Ben Edgington, [Upgrading Ethereum: Slashing](https://eth2book.info/latest/part2/incentives/slashing/)
