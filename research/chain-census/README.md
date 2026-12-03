# How many GenLayer deployments share chain 4221? A census: 17 staking contracts, not three

**My earlier survey found three GenLayer deployments on the testnet chain (Clarke, Bradbury and a retired one). A chain-wide scan by event signature finds 17 staking contracts that have emitted GenLayer staking events and 8 consensus contracts that have logged transactions. Two of the consensus contracts the survey missed each logged more transactions than Bradbury's.**

Data: [`data/census.json`](data/census.json) (full addresses and counts). This corrects my [three-deployments survey](../three-deployments/).

> These contracts are not in the SDK or the docs. Don't stake or send GEN to them.

---

## TL;DR

1. **17 staking contracts on chain 4221 have emitted GenLayer staking events** since September 24. Three are the ones my survey described. Fourteen are not in it.
2. **I count contracts, not networks.** The docs say a network's staking address can change and that Bradbury is on its third phase, so several of the 17 may be earlier phases of a known network.
3. **8 consensus contracts have logged transactions.** Besides Bradbury's (4,996 new-transaction events) and the retired third deployment's (60,647), two others logged 6,006 and 6,461.
4. **Ten of the 17 share an owner with Bradbury and Clarke.** Ownership of each was transferred to the same address, `0x913c8ca1…a2ee`, including both large ones the survey missed. The other seven each have their own owner.
5. **One of the missed deployments is still advancing epochs.** Staking contract `0xb1b7981c…` has 30 validator joins and has advanced 157 epochs since November 26, the latest on December 3. Its paired consensus contract logged 6,461 transactions on November 30 and December 1, about five times Bradbury's volume on those days, and none since.
6. **Another ran for 16 days alongside the retired deployment:** `0x46c7eab0…`, with 60 validator joins, 308 epochs, 6,006 transactions, 567 bans and 192 slashes.
7. **One looks like a registration stress test:** `0x8848b083…` recorded 10,027 `ValidatorJoin` events in under two hours on November 17.
8. **This changes the scope of my earlier reports.** "Three networks" undercounts the staking contracts on the chain. "Bradbury does all the work" held on the day I sampled, not on November 30 and December 1. And my idleness study, which says it checks every ban on the chain, checked 230 of 1,016.

---

## 1. Method

- I took eight event signatures from the genlayer-js 2.2.0 ABIs: `NewTransaction`, `TransactionFinalized`, `EpochAdvance`, `ValidatorJoin`, `ValidatorPrime`, `ValidatorSlash`, `ValidatorBannedIdleness` and `InflationReceived`.
- I scanned every block of chain 4221 (0 to 807,573) for logs with any of those topics, from any address: 192,651 logs from 25 contracts.
- A contract that emits `ValidatorJoin`, `EpochAdvance`, `ValidatorPrime` or `InflationReceived` is counted as a staking contract (17). One that emits `NewTransaction` is a consensus contract (8).
- **I count contracts, not networks.** One network can replace its staking contract: the docs say to resolve Staking through the AddressManager "instead of treating their initial addresses as permanent network identity". So 17 contracts may be fewer than 17 networks.
- I paired each consensus contract with the staking contract active over the same dates. I did not read each deployment's registry to confirm the pairing.
- For each staking contract I read its `OwnershipTransferred` and `RoleGranted` events to see who controls it.
- The earlier survey followed the SDK's configured addresses and the traffic on the day, which is why it saw only three.

## 2. The census

| # | Staking contract | Staking events (2026, UTC) | Validator joins | Epochs advanced | Slashes | Bans | New-transaction events | Finalized | Shares Bradbury's owner | Known as |
|---:|---|---|---:|---:|---:|---:|---:|---:|---|---|
| 1 | `0x5aa4ec50…` | 09-24 – 09-25 | 40 | 10 | 12 | 79 | 473 | 465 | yes |  |
| 2 | `0xebeccd61…` | 10-01 – 10-03 | 80 | 27 | 0 | 0 | 0 | 0 | yes |  |
| 3 | `0x23c3f1dc…` | 10-05 – 10-05 | 20 | 2 | 0 | 0 | 0 | 0 | yes |  |
| 4 | `0x29cd04d3…` | 10-05 – 10-08 | 41 | 12 | 6 | 25 | 943 | 942 | yes |  |
| 5 | `0x660122d4…` | 10-09 – 10-09 | 22 | 2 | 0 | 0 | 0 | 0 | no |  |
| 6 | `0x3df0c556…` | 10-09 – 10-09 | 22 | 2 | 0 | 0 | 0 | 0 | no |  |
| 7 | `0x774def8f…` | 10-09 – 10-09 | 22 | 2 | 0 | 0 | 0 | 0 | no |  |
| 8 | `0x6d77731f…` | 10-14 – 10-14 | 22 | 2 | 0 | 0 | 10 | 10 | no |  |
| 9 | `0xd8fba96c…` | 10-15 – 11-30 | 70 | 27 | 117 | 224 | 60,647 | 50,883 | yes | Retired third deployment |
| 10 | `0xa4322a9e…` | 11-05 – 11-06 | 0 | 5 | 0 | 0 | 0 | 0 | yes |  |
| 11 | `0x46c7eab0…` | 11-09 – 11-25 | 60 | 308 | 192 | 567 | 6,006 | 6,005 | yes |  |
| 12 | `0x8848b083…` | 11-17 – 11-17 | 10,027 | 2 | 0 | 0 | 1 | 0 | no |  |
| 13 | `0x4910dce3…` | 11-19 – 11-19 | 22 | 2 | 0 | 0 | 0 | 0 | no |  |
| 14 | `0xf1f26b72…` | 11-23 – 11-23 | 0 | 0 | 0 | 0 | 0 | 0 | no |  |
| 15 | `0xce16862e…` | 11-24 – 12-03 | 49 | 10 | 12 | 6 | 4,996 | 4,986 | yes | Bradbury |
| 16 | `0x711d1115…` | 11-26 – 12-03 | 49 | 0 | 0 | 0 | 0 | 0 | yes | Clarke |
| 17 | `0xb1b7981c…` | 11-26 – 12-03 | 30 | 157 | 48 | 115 | 6,461 | 6,461 | yes |  |

- The two transaction columns come from the consensus contract I paired with that row by date. Rows with 0 had none.
- Row 9: staking events start October 15; its first consensus transaction is October 22, as in my full-history study.
- Row 14 emitted only `InflationReceived`. I count it as a staking contract on that alone.
- "Validator joins" counts events. It is close to the number of validators on the networks I can check (Clarke: 49 joins, 48 validators) but is not the same thing.

## 3. Who controls them

Bradbury's staking contract was deployed by one address and its ownership transferred 140 blocks later to `0x913c8ca13923bff9f6459e1f2630c39a1e15a2ee`. The same address appears as an owner of ten of the 17 staking contracts:

- Bradbury, Clarke and the retired third deployment;
- both large ones in the next section (`0x46c7eab0…` and `0xb1b7981c…`);
- five early ones (rows 1 to 4 and row 10).

So those ten were set up by whoever controls Bradbury and Clarke. The other seven (rows 5 to 8 and 12 to 14) each have a different pair of owner addresses that appears nowhere else in this set. They could be throwaway deployer keys for automated tests or deployments by someone else; the events don't say.

## 4. The two large ones the survey missed

**`0x46c7eab0…` (November 9 to 25).**

- 60 validator joins and 308 epoch advances in about 16 days, so roughly 75 minutes per epoch against Bradbury's day-long ones.
- 13,756 `ValidatorPrime` events, 192 slashes and 567 bans.
- Paired consensus contract `0xf9116c02…`: 6,006 new-transaction events and 6,005 finalized, November 12 to 24.
- A slashing contract active over the same blocks (`0x8ded63c3…`) emitted 1,193 strike events for 60 validators, more than any other slashing contract in my scan (which starts at block 48,000).
- Its last event is one day after Bradbury's staking contract first appears.

**`0xb1b7981c…` (November 26 to the scan).**

- 30 validator joins and 157 epoch advances in about seven days, roughly 64 minutes per epoch.
- 4,705 `ValidatorPrime` events, 48 slashes and 115 bans.
- Paired consensus contract `0xf8918705…`: 6,461 new-transaction events, all finalized, on November 30 and December 1. Bradbury logged roughly 1,100 to 1,200 in those two days (520 to 610 per day-long epoch in my timing study).
- A slashing contract active over the same blocks (`0x1c51d292…`) emitted 204 strike events.
- Its staking contract was still advancing epochs on December 3, with no transactions since December 1.

Both share Bradbury's owner address. Short epochs and heavy ban counts are consistent with staging or test networks, or with earlier phases of Bradbury, which the docs' upgrade guide mentions. I can't tell which from events alone.

No public source I found names these addresses: none is in genlayer-js (1.1.8 source or the 2.2.0 bundle), the docs or the protocol manifests. The docs do acknowledge that other deployments exist. The node configuration notes that "another network on the same chain" can raise the block rate, and the upgrade guide says Bradbury Phase 3 is "a new deployment" whose earlier-phase validators "are not carried over". Neither says how many there have been or what each was for.

## 5. The rest

- **September 24 to 25** (row 1): the earliest matching contract. 40 validator joins, 10 epochs, 473 transactions, 79 bans.
- **October 5 to 8** (row 4): 41 validator joins, 943 transactions on a consensus contract active October 7 to 9.
- **October 1 to 3** (row 2): 80 validator joins and 27 epochs, no transactions.
- **October 9** (rows 5 to 7): three contracts with 22 validator joins each, first seen at 12:49, 12:55 and 13:23 UTC, with all their events inside a few minutes. These look like automated deployment tests.
- **November 17** (row 12): 10,027 `ValidatorJoin` and 10,049 `ValidatorPrime` events in under two hours, two epochs, one transaction. This looks like a scale test of validator registration.
- Five more, each with events on a single day: three with 20 to 22 validator joins (one paired with 10 transactions) and two with no `ValidatorJoin` events (one still advanced five epochs).

## 6. Why this matters

- **For anyone measuring the testnet:** block production on chain 4221 is shared with deployments that don't appear in the SDK. My timing study found that block counts don't track time on this chain, and other deployments' traffic is a likely contributor. Bradbury's transactions per 10,000 blocks fell by more than half (from about 570 to 720 down to about 180 to 340) over the blocks where `0xb1b7981c…`'s consensus contract was busy. I have not tested the link beyond that overlap.
- **For my own earlier reports:** analyses that say "both deployments", "all three" or "every ban on the chain" describe the contracts I knew about. My idleness study checked 230 of the chain's 1,016 ban events. The full-history, stake-economics and staking-events reports need the same scope note, and I have added one to each.
- **For the team:** the largest ban and strike counts on the chain are on contracts no public document names. If those deployments test changes that later reach Bradbury and Clarke, their data would be useful context for validators.

## 7. Questions for the team

1. **What are `0x46c7eab0…` and `0xb1b7981c…`?** Earlier Bradbury phases, staging networks or something else?
2. **Is `0xb1b7981c…` meant to keep advancing epochs alongside Bradbury and Clarke?**
3. **Were the 10,027 validator joins on November 17 a planned scale test, and what did it show?**

## 8. Limits

- I count contracts. Proxies, upgrades and replaced staking contracts could make one network appear as several rows. Rows 3 and 4 both start October 5, and row 10 sits inside the retired deployment's lifetime.
- The scan finds contracts that emit these eight signatures exactly. A deployment with different event definitions would be missed entirely, and one with some changed definitions would appear with zeros in some columns. So the direction of the error in "17" is unknown.
- Staking and consensus contracts are paired by date overlap. Two short deployments on the same day could be paired wrongly, and the strike contract I pair with row 12 overlaps row 11 as well.
- I did not check whether Asimov or the earlier Bradbury phases correspond to any row. The addresses the SDK lists for them match none.
- A shared owner address shows common control of the contract, not who the validators were.
- `NewTransaction` counts are events, not unique transaction ids. For the retired deployment the count here (60,647) is higher than the 55,452 distinct transactions in my full-history study.
- Scan heads differ slightly between my reports (807,573 here, 807,454 in full-history), which is why Bradbury shows 4,996 here and 4,988 there.
- The purpose I suggest for any unlisted deployment is a guess from event counts and ownership.

Part of [clarke-validator-kit](../../README.md) · Blair White / ForeignRiches Capital.
