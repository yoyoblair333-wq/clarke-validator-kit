# Who can change the rules? Upgrade authority on 30 staking, consensus and strike contracts on GenLayer's chain 4221

**All 30 staking, consensus and strike-event contracts I found on chain 4221 are upgradeable transparent proxies. For 23 of the 30 (77%) the address that can replace the code has no contract code, so whoever can sign for it (one key, or a threshold scheme the chain cannot show) can replace the logic in one transaction with no on-chain delay. One such address, `0x913c8ca1…a2ee`, holds that power over 13 contracts, including the Bradbury and Clarke staking contracts and Bradbury's consensus contract. The other seven are owned by contracts, and only the retired third deployment has used that route: three `Upgraded` events in two transactions, the only ones on these 30 contracts since creation. No facet was changed after setup on any of the 17 staking contracts. On all 17, the address that deployed the contract still holds a role I could not name.** This is a reading of what the chain permits, not a claim that anything was misused. A single operator address is normal on a testnet. I raise it as a question for mainnet.

Data: [data/contracts.csv](data/contracts.csv), [data/controller_contracts.csv](data/controller_contracts.csv), [data/upgrades.csv](data/upgrades.csv), [data/facets.csv](data/facets.csv), [data/role_holders.csv](data/role_holders.csv), [data/followup_reads.csv](data/followup_reads.csv). Script: [collect.js](collect.js) covers the per-proxy reads, the facet scan and the role check. The other follow-up reads (executor, controller contracts, upgrade receipts, selector scans) were run by hand in a browser console and are listed in followup_reads.csv. Snapshot: block 811,175, December 3, 2026, with a re-read at about block 811,300 the same day.

## 1. The published method

Three sources define how the question "who can change this contract" is measured.

- **Salehi, Clark and Mannan, "Not so immutable: Upgradeability of Smart Contracts on Ethereum" (arXiv 2206.00716).** They classify upgrade patterns, then for each upgradeable proxy they find the address authorised to change the implementation and classify it. They found 8,225 unique upgradeable proxies. About half were controlled by a single externally owned address and about 14% by a multi-signature wallet.
- **The Stages framework from L2BEAT (now ETHBEAT)** for rollups. It grades a system partly by who can upgrade it and how long users have to leave first. Stage 0 sets no upgrade-delay rule. Stage 1 allows upgrades from outside a Security Council only with an exit window: 7 days on the stages page, 5 days in the forum specification, which records a change on April 30, 2026. Stage 2 asks for 30 days.
- **"The Dark Side of Upgrades" (arXiv 2508.02145)** reports that in an existing dataset of 1,660 proxies on Ethereum and BSC, 1,523 (91.7%) had never performed an upgrade.

The method, stated as steps: (1) identify each proxy and its pattern from the ERC-1967 storage slots and creation events; (2) find the upgrade authority; (3) follow the authority until it ends at an address with no code or at a contract with rules; (4) classify the end point and record any delay; (5) count how often the power was used.

## 2. The same measurement on GenLayer

**Set.** The 25 contracts from my [contract census](../chain-census/README.md) (17 staking, 8 consensus) plus the 5 contracts that emit strike events: 30 in all. Thirteen are owned by the address that owns Bradbury and Clarke. Seven more are owned by contracts. The other ten are owned by seven addresses that appear nowhere else in this set, and I cannot say who deployed them.

**Step 1: pattern.**

- Each of the 30 has 1,159 bytes of runtime code, a non-zero ERC-1967 implementation slot and a zero beacon slot.
- Each emitted `Upgraded`, `OwnershipTransferred`, `Initialized(1)` and `AdminChanged(0, admin)` in its creation block.
- The admin named in `AdminChanged` is a different 1,063-byte contract for every proxy (30 proxies, 30 admins). In all 30 the ERC-1967 admin slot holds that same address, and the address is also embedded in the proxy's runtime code.
- The implementations contain no `upgradeTo`, `upgradeToAndCall` or `proxiableUUID` selector, so the upgrade function is not in the logic contract.

This is the shape of OpenZeppelin's version 5 transparent proxy. It creates its own `ProxyAdmin`, keeps that address as an immutable in the proxy code and also writes it to the admin slot. The sizes match a reference build made during review: OpenZeppelin Contracts 5.0.2 compiled with solc 0.8.24, optimizer at 200 runs, EVM version paris, gives 1,159 bytes for the proxy and 1,063 for `ProxyAdmin`. Sizes were compared, not the bytecode itself.

An earlier version of my script read the admin slot with a wrong constant and returned zero. The script is fixed and the slot was re-read with the correct constant.

**Step 2 and 3: authority.** I called `owner()` on all 30 admin contracts. In all 30 the admin's owner equals the proxy's own `owner()` at the snapshot. The two are set separately and could diverge. In this proxy design only the admin contract can change the implementation, and only the admin's owner can tell it to. So one address per contract holds both the owner functions and the upgrade.

**Step 4: classification.**

| Who can upgrade | Staking | Consensus | Strike emitter | Total |
|---|---|---|---|---|
| The shared address `0x913c8ca1…a2ee` (no code) | 6 | 4 | 3 | 13 |
| Another address with no code | 7 | 2 | 1 | 10 |
| A contract | 4 | 2 | 1 | 7 |
| **Total** | 17 | 8 | 5 | 30 |

- **23 of 30 (77%) end at an address with no code.** Counted by controller, that is 8 of 12. Salehi et al. found about half across 8,225 proxies from many Ethereum projects. The comparison is indicative only: this is 30 contracts on one testnet. I identified no multi-signature wallet among the controllers I reached.
- **The shared address controls Bradbury staking** (`0xce16862e…`), **Bradbury consensus** (`0x0f4f0e05…`), Bradbury's strike emitter (`0x3927c3a6…`) and **Clarke staking** (`0x711d1115…`). Its transaction count at the snapshot was 7,498, so it is in routine use.
- **The 30 contracts end at 12 distinct controllers.**
- **Handover.** Each contract was created by a different deployer address (30 contracts, 30 deployers) and handed over 59 to 1,336 blocks after creation. Ownership of each proxy moves in two steps (`OwnershipTransferStarted`, then acceptance 0 to 92 blocks later). Each proxy admin is a separate contract with its own owner, moved separately.
- **No delay on the 23.** On those 23 nothing stands between the signer and the upgrade: the admin contract is owned directly by an address with no code. For the other seven I could not determine whether a delay exists. The executor does not answer `getMinDelay()`; it is the only controller I tested.
- **No `pause()` found.** No implementation contains the `pause()` selector. For staking contracts this scan covers the router implementation only, not the facets.
- **The deployer still holds an unnamed role on all 17 staking contracts.** Staking and strike contracts use role-based access. I checked role `0x155e7f76…ec386f` with `hasRole` on every staking contract ([role_holders.csv](data/role_holders.csv)). The original deployer address holds it on 17 of 17. The current owner holds it on 17 of 17. That includes Bradbury (deployer `0xc33e643f…`) and Clarke (deployer `0x8abbd25e…`). The deployer addresses have sent 3 or 4 transactions each, so they look like keys used a handful of times for deployment. Bradbury's staking contract emitted one `RoleRevoked` in its first 400 blocks, so some grant was removed there; the deployer's grant of this role was not.
- **Two other contracts hold the role.** `0x72573ad1…` holds it on staking contract `0x46c7eab0…` and `0x8efb09b7…` holds it on Clarke. Both are proxies whose owner and proxy admin owner are the shared address.
- **I do not know what the role permits.** The hash matched none of 66 candidate names I tried, or about 500 more tried in review. It may be minor. It may also be the right to set facets, which would be a second way to change staking logic.

**The seven contract-controlled ones.** Four controller contracts hold them ([controller_contracts.csv](data/controller_contracts.csv)).

- **The retired third deployment.** Its staking, consensus and strike contracts are owned by `0x14b647be…`, which is owned by an executor contract `0xf4fbb5c9…`, which is owned by `0x14b647be…`. Both are themselves upgradeable proxies. The proxy admin of each is owned by `0x14b647be…`. So no address without code appears anywhere in the ownership or proxy-admin chain. Changing the pair must also pass through the pair.
- **What is unread.** The executor is driven by calls to `execute(uint256)` and has emitted 86 logs since block 48,269. I did not decode its rule for who may call it or whether it enforces a delay. One address with no code, `0x6003244c…`, sent both upgrade calls.
- **The other three controllers** (`0x55af47c2…`, `0xbd1f43ac…`, `0x60223bae…`) have the same shape. Each owns its own proxy admin and is owned by a second 1,159-byte proxy contract. I did not read those second contracts further.
- **History.** These seven were first owned by the shared address and handed to their controller contracts afterwards.

**Step 5: use.** Across all 30 contracts and 811,175 blocks there are three `Upgraded` events after creation, in two transactions, both on the retired third deployment and both sent by `0x6003244c…` to the executor ([upgrades.csv](data/upgrades.csv)):

- `execute(7)` at block 762,887 pointed the staking proxy at a 6,528-byte implementation and back to the original inside the same transaction. This may be a one-off migration; I did not decode it.
- `execute(8)` at block 788,583 replaced the consensus implementation with another of identical size.

The other 28 contracts, including Bradbury and Clarke, have emitted no `Upgraded` event since creation: 28 of 30 (93%). The Ethereum and BSC figure is 91.7%, for much older contracts, so the two are not like for like.

**Facets.** My [staking-events](../staking-events/README.md) study found the staking logic split across 7 facet contracts registered with `FacetSet(bytes4,address)`. A facet change would alter staking logic without an `Upgraded` event, so I scanned all 17 staking contracts for `FacetSet` over the whole chain ([facets.csv](data/facets.csv)):

- Each contract has 239 to 261 `FacetSet` events, in exactly 7 distinct blocks.
- All of them fall within 1,404 blocks of the contract's creation.
- No staking contract has a later one. No facet was changed after initial setup, on Bradbury, Clarke or any other.

I did not scan the consensus or strike contracts for `FacetSet`.

## 3. Where GenLayer differs

- **One address spans networks.** It reaches the staking contracts of two live testnets and four other deployments on the same chain. A problem with it would not be contained to one network.
- **Staking contracts hold the stake.** Per the docs and my earlier staking studies, these contracts custody validator and delegator deposits and decide slashing and bans (see [slash-enforcement](../slash-enforcement/README.md) and [three-strikes](../three-strikes/README.md)). I read no balances here. An implementation swap can change any of those rules or move funds. On a testnet the funds have no market value; the same layout on mainnet would.
- **A contract-based route already exists on this chain.** The retired deployment's upgrades went through an executor contract called with a numbered action, and no address without code sits in its ownership chain. I have not established that it is safer, because its calling rule and any delay are unread. The two live testnets (created at blocks 694,504 and 713,931) are owned directly by the shared address. The retired deployment also started that way and was handed to its controller afterwards. I found no public statement of the upgrade policy for either live network.
- **No exit window can be measured on the 23** because no delay exists to measure. Against the Stage 1 upgrade rule they would not qualify. That framework is for rollups and I use it only as a yardstick for upgrade power.
- **Deployment keys keep a role.** On all 17 staking contracts the deployer still holds role `0x155e7f76…`. A key meant for one deployment is an odd place for a standing permission, whatever the permission is.

## 4. Recommendations

1. **Publish the upgrade policy for each network**: who holds `0x913c8ca1…a2ee`, whether it is a single key or a threshold-signature wallet (the chain cannot tell these apart), and what the mainnet arrangement will be. Cost: one docs page. Finding: 23 of 30 contracts end at an address with no code.
2. **For mainnet, and for Bradbury and Clarke if they carry on, put upgrade authority behind a threshold wallet and a delay.** The Stage 1 exit window (5 to 7 days, see section 1) is a public benchmark. The executor on the retired deployment may be a starting point once its rules are published. Finding: no on-chain delay on the 23.
3. **Split the controllers by network.** Bradbury, Clarke and the unlisted deployments should not share one. Finding: one address controls 13 contracts across six deployments.
4. **Revoke or document role `0x155e7f76…` on the deployer addresses**, starting with Bradbury (`0xc33e643f…`) and Clarke (`0x8abbd25e…`), and publish the role's name so its power can be audited. Finding: the deployer holds it on 17 of 17 staking contracts.
5. **Make upgrades visible before they happen.** I found no public notice of the two upgrade transactions; I searched the docs once. An event such as `UpgradeScheduled(proxy, implementation, earliest)`, to give one example, or the executor's own queue, would let operators watch for changes. Until then, a watcher on `Upgraded`, `FacetSet` and `OwnershipTransferred` for the staking and consensus proxies would tell operators when the rules change. This kit does not include one yet.

## How this was reviewed

An independent reviewer, who did not write the study, checked the first draft. The reviewer:

- recounted every number in this README from the CSV files with separate code and found no arithmetic mismatch;
- compiled OpenZeppelin Contracts 5.0.2 and matched the two byte sizes (1,159 and 1,063);
- found that my script read the admin slot with a wrong constant, which is why the draft said the slot was zero;
- found that the draft counted only `Upgraded` events and ignored facet changes;
- found that the lead contradicted the table on how many contracts are owned by contracts;
- found that I had put the exit-window rule in Stage 0 when it belongs to Stage 1;
- found over-claims: "one private key", "no timelock anywhere", "no key sits above them", "the safer design" and the comparison with the Ethereum figures.

All were fixed. I then re-read the chain: the admin slot on all 30 proxies, `FacetSet` on all 17 staking contracts, `hasRole` for deployers and owners, and the proxy admins of the controller contracts. The role finding came out of that re-read. The reviewer recounted the final numbers against the data files.

ChatGPT and Gemini reviews: pending

## Limits

- "No code" means the address has no contract code at the snapshot. It may be a single key, a hardware key or a threshold-signature scheme off chain. I cannot tell which. A zero code length also means no EIP-7702 delegation was active at the snapshot; it says nothing about later.
- The proxy pattern is inferred from slot values, events, code sizes and selector scans, not from verified source. No source for these contracts is published on an explorer I could use.
- Selector scans look for 4-byte patterns in bytecode and can miss a function reached another way. For staking contracts they cover the router implementation, not the 7 facets.
- I did not decode the executor's 86 logs or its rules, so I do not know who may propose or execute, or whether it enforces a delay. `0x6003244c…` sent both upgrades; whether others could is unknown.
- The second contracts that own the three other controllers (`0xa428bace…`, `0xe4fd53de…`, `0x77398300…`) were not read further. So "a contract" in the table means the chain ends at a contract as far as I followed it.
- `FacetSet` was scanned on staking contracts only. Whether consensus or strike contracts use facets is unknown.
- I do not know what role `0x155e7f76…` permits. I checked `hasRole` for deployers and owners only, not for every address ever granted it, and only on staking contracts.
- The set is the 30 contracts found by event signature in my census. Other protocol contracts (token, registries, fee managers) are not covered. Clarke's consensus contract is absent because it had logged no transaction. The strike scan began at block 48,000, so strike contracts of earlier deployments are missing.
- Ten contracts are owned by addresses that appear nowhere else. They may be the team's test deployments or someone else's.
- For one admin contract the owner-history query failed on rate limits; its current owner was still read directly.
- The follow-up reads were run by hand in a browser console. [followup_reads.csv](data/followup_reads.csv) lists each one, but the raw responses are not in this folder.
- I searched the public docs once for an upgrade or governance policy and found none. I did not read every page.

Part of [clarke-validator-kit](../../README.md) · Blair White / ForeignRiches Capital.
