# How many GenLayer networks share chain 4221? A census: 17 staking deployments, not three

**My earlier survey found three GenLayer deployments on the testnet chain (Clarke, Bradbury and a retired one). A chain-wide scan by event signature finds 17 staking contracts that have run GenLayer staking events and 8 consensus contracts that have processed transactions. Two of the networks the survey missed each processed more transactions than Bradbury has.**

Data: [`data/census.json`](data/census.json) (full addresses and counts). This corrects my [three-deployments survey](../three-deployments/).

---

## TL;DR

1. **17 staking contracts on chain 4221 have emitted GenLayer staking events** since September 24. Three are the ones my survey described. Fourteen are not in it.
2. **8 consensus contracts have processed transactions.** Besides Bradbury (4,996) and the retired third deployment (60,647), two others handled 6,006 and 6,461.
3. **Ten of the 17 share an owner with Bradbury and Clarke.** Ownership of each was transferred to the same address, `0x913c8ca1…a2ee`, including both large networks the survey missed. The other seven each have their own owner.
4. **One of the missed networks is still running.** Staking contract `0xb1b7981c…` has 30 validators and has advanced 157 epochs since November 26; its latest epoch event is from December 3, the day of the scan. Its consensus contract processed 6,461 transactions on November 30 and December 1, more than Bradbury did in those two days.
5. **Another ran for 16 days alongside the retired deployment:** `0x46c7eab0…`, with 60 validators, 308 epochs, 6,006 transactions, 567 bans and 192 slashes. Its slashing contract emitted 1,193 strike events, more than any other network on the chain.
6. **One was a registration stress test:** `0x8848b083…` recorded 10,027 validator joins in under two hours on November 17.
7. **Most of the rest are short-lived:** six ran for a day or less with 20 to 22 validators, three of them created within 35 minutes of each other on October 9.
8. **So my survey's headline claims were wrong for part of the period.** "Three networks" undercounts, and "Bradbury does all the work" was not true on November 30 and December 1.

---

## 1. Method

- I took eight event signatures from genlayer-js: `NewTransaction`, `TransactionFinalized`, `EpochAdvance`, `ValidatorJoin`, `ValidatorPrime`, `ValidatorSlash`, `ValidatorBannedIdleness` and `InflationReceived`.
- I scanned every block of chain 4221 (0 to 807,573) for logs with any of those topics, from any address: 192,651 logs from 25 contracts.
- A contract that emits `ValidatorJoin`, `EpochAdvance`, `ValidatorPrime` or `InflationReceived` is counted as a staking contract (17). One that emits `NewTransaction` is a consensus contract (8).
- I paired each consensus contract with the staking contract active over the same dates. I did not read each deployment's registry to confirm the pairing.
- For each staking contract I read its `OwnershipTransferred` and `RoleGranted` events to see who controls it.
- The earlier survey found deployments by following the SDK's configured addresses and current traffic. That is why it saw only the networks that were configured or busy on the day.

## 2. The census

| # | Staking contract | Active (2026, UTC) | Validator joins | Epochs advanced | Slashes | Bans | Transactions | Known as |
|---:|---|---|---:|---:|---:|---:|---:|---|
| 1 | `0x5aa4ec50…` | 09-24 – 09-25 | 40 | 10 | 12 | 79 | 473 |  |
| 2 | `0xebeccd61…` | 10-01 – 10-03 | 80 | 27 | 0 | 0 | 0 |  |
| 3 | `0x23c3f1dc…` | 10-05 – 10-05 | 20 | 2 | 0 | 0 | 0 |  |
| 4 | `0x29cd04d3…` | 10-05 – 10-08 | 41 | 12 | 6 | 25 | 943 |  |
| 5 | `0x660122d4…` | 10-09 – 10-09 | 22 | 2 | 0 | 0 | 0 |  |
| 6 | `0x3df0c556…` | 10-09 – 10-09 | 22 | 2 | 0 | 0 | 0 |  |
| 7 | `0x774def8f…` | 10-09 – 10-09 | 22 | 2 | 0 | 0 | 0 |  |
| 8 | `0x6d77731f…` | 10-14 – 10-14 | 22 | 2 | 0 | 0 | 10 |  |
| 9 | `0xd8fba96c…` | 10-15 – 11-30 | 70 | 27 | 117 | 224 | 60,647 | Retired third deployment ("d3") |
| 10 | `0xa4322a9e…` | 11-05 – 11-06 | 0 | 5 | 0 | 0 | 0 |  |
| 11 | `0x46c7eab0…` | 11-09 – 11-25 | 60 | 308 | 192 | 567 | 6,006 |  |
| 12 | `0x8848b083…` | 11-17 – 11-17 | 10,027 | 2 | 0 | 0 | 1 |  |
| 13 | `0x4910dce3…` | 11-19 – 11-19 | 22 | 2 | 0 | 0 | 0 |  |
| 14 | `0xf1f26b72…` | 11-23 – 11-23 | 0 | 0 | 0 | 0 | 0 |  |
| 15 | `0xce16862e…` | 11-24 – 12-03 | 49 | 10 | 12 | 6 | 4,996 | Bradbury |
| 16 | `0x711d1115…` | 11-26 – 12-03 | 49 | 0 | 0 | 0 | 0 | Clarke |
| 17 | `0xb1b7981c…` | 11-26 – 12-03 | 30 | 157 | 48 | 115 | 6,461 |  |

"Transactions" is the count of `NewTransaction` events on the consensus contract I paired with that staking contract. Rows with 0 had no consensus contract with transactions in their dates.

## 3. Who controls them

Bradbury's staking contract was deployed by one address and its ownership transferred 140 blocks later to `0x913c8ca13923bff9f6459e1f2630c39a1e15a2ee`. The same address appears as an owner of ten of the 17 staking contracts:

- Bradbury, Clarke and the retired third deployment;
- both large networks in the next section (`0x46c7eab0…` and `0xb1b7981c…`);
- five early ones (rows 1 to 4 and row 10).

So those ten were set up by whoever controls Bradbury and Clarke. The other seven (the three created on October 9, rows 8, 12, 13 and 14) each have a different pair of owner addresses that appears nowhere else in this set. They could be throwaway deployer keys for automated tests or deployments by someone else; the events don't say.

## 4. The two large networks the survey missed

**`0x46c7eab0…` (November 9 to 25).**

- 60 validators, 308 epoch advances in about 16 days, so epochs of roughly 75 minutes against Bradbury's day-long ones.
- 13,756 `ValidatorPrime` events, 192 slashes and 567 bans.
- Paired consensus contract `0xf9116c02…`: 6,006 transactions between November 12 and 24.
- A slashing contract active over the same blocks (`0x8ded63c3…`) emitted 1,193 strike events for 60 validators.
- Its last event is one day after Bradbury's staking contract first appears.

**`0xb1b7981c…` (November 26 to the scan).**

- 30 validators, 157 epoch advances in about seven days.
- 4,705 `ValidatorPrime` events, 48 slashes and 115 bans.
- Paired consensus contract `0xf8918705…`: 6,461 transactions on November 30 and December 1. Bradbury's consensus contract handled about 1,200 in the same two days.
- A slashing contract active over the same blocks (`0x1c51d292…`) emitted 204 strike events.
- Its staking contract was still advancing epochs at the scan head on December 3.

Both share Bradbury's owner address. Short epochs and heavy ban counts suggest internal staging or test networks. Nothing public that I found names them: neither address is in genlayer-js or in the docs' protocol manifests.

## 5. The rest

- **September 24 to 26** (`0x5aa4ec50…`): the first deployment on the chain. 40 validators, 10 epochs, 473 transactions, 79 bans.
- **October 5 to 9** (`0x29cd04d3…`): 41 validators, 943 transactions.
- **October 1 to 3** (`0xebeccd61…`): 80 validators and 27 epochs, no transactions.
- **October 9**: three deployments of 22 validators each (`0x660122d4…`, `0x3df0c556…`, `0x774def8f…`), created at 12:49, 12:55 and 13:23 UTC and each finished within minutes. These look like automated deployment tests.
- **November 17** (`0x8848b083…`): 10,027 `ValidatorJoin` events and 10,049 `ValidatorPrime` events in under two hours, two epochs, one transaction. A scale test of validator registration.
- Five more, each active for a day or less: three with 20 to 22 validators (one of which processed 10 transactions) and two with no validators at all.

## 6. Why this matters

- **For anyone measuring the testnet:** block space, RPC load and block production on chain 4221 are shared with networks that don't appear in the SDK. My timing study found that block counts don't track time on this chain; unseen networks producing thousands of transactions are part of why.
- **For my own earlier reports:** "the retired third deployment" was the largest of many, and analyses that say "both deployments" or "all three" describe the networks I knew about, not everything on the chain. The strike-event scan in my idleness study found five emitters for the same reason.
- **For the team:** the largest ban and strike counts on the chain are on a network no public document describes. If those networks test changes that later reach Bradbury and Clarke, their data would be useful context for validators.

## 7. Questions for the team

1. **What are `0x46c7eab0…` and `0xb1b7981c…`?** Staging networks, partner testnets or something else?
2. **Is `0xb1b7981c…` meant to keep running alongside Bradbury and Clarke?**
3. **Was the 10,027-validator registration on November 17 a planned scale test, and what did it show?**

## 8. Limits

- The scan finds contracts that emit these eight signatures exactly. A deployment built with different event definitions would not appear, so 17 is a lower bound.
- Staking and consensus contracts are paired by date overlap. Two short deployments on the same day could be paired wrongly.
- "Validator joins" counts events, not distinct validators, and I did not check whether the same operators appear across networks.
- I describe the unlisted networks from event counts and ownership events only. Their purpose is my guess.
- A shared owner address shows common control of the contract, not who the validators were.
- `NewTransaction` counts are events, not unique transaction ids. For the retired deployment the count here (60,647) is higher than the 55,452 distinct transactions in my full-history study.
- The strike-event scan behind the slashing-contract figures started at block 48,000, so the two earliest deployments with bans are not covered by it.

Part of [clarke-validator-kit](../../README.md) · Blair White / ForeignRiches Capital.
