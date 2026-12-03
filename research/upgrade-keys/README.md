# Who can change the rules? Upgrade authority on 30 staking, consensus and strike contracts on GenLayer's chain 4221

**All 30 staking, consensus and strike-event contracts I found on chain 4221 are upgradeable transparent proxies. For 23 of the 30 (77%) the address that can replace the code has no contract code, so at the snapshot whoever can sign for it (one key, or a threshold scheme the chain cannot show) could replace the logic with one call to the admin contract's `upgradeAndCall`, with no on-chain delay. That is a capability implied by the architecture I identified, not one I saw used on those 23, and off-chain controls, if any, are invisible to this method. One such address, `0x913c8ca1…a2ee`, holds that power over 13 contracts, including the Bradbury and Clarke staking contracts and Bradbury's consensus contract. The other seven are owned by contracts, and only the retired third deployment has used that route: three `Upgraded` events in two transactions, the only ones on these 30 contracts since creation. No `FacetSet` event appears after setup on any of the 17 staking contracts. On all 17, the address that deployed the contract still holds a role I could not name.** This is a reading of what the chain permits, not a claim that anything was misused. A single operator address is normal on a testnet. I raise it as a question for mainnet.

Data: [data/contracts.csv](data/contracts.csv), [data/controller_contracts.csv](data/controller_contracts.csv), [data/upgrades.csv](data/upgrades.csv), [data/facets.csv](data/facets.csv), [data/role_holders.csv](data/role_holders.csv), [data/followup_reads.csv](data/followup_reads.csv). Script: [collect.js](collect.js) covers the per-proxy reads, the facet scan and the role check. The other follow-up reads (executor, controller contracts, upgrade receipts, selector scans) were run by hand in a browser console and are listed in followup_reads.csv. Snapshot: block 811,175, December 3, 2026, with a re-read at about block 811,300 the same day.

## 1. The published method

Three sources define how the question "who can change this contract" is measured.

- **Salehi, Clark and Mannan, "Not so immutable: Upgradeability of Smart Contracts on Ethereum" (arXiv 2206.00716).** They classify upgrade patterns, then for each upgradeable proxy they find the address authorised to change the implementation and classify it. They found 8,225 unique upgradeable proxies. About half were controlled by a single externally owned address and about 14% by a multi-signature wallet.
- **The Stages framework from L2BEAT (now ETHBEAT)** for rollups. It bundles several requirements (proof system, data availability, exits, upgrades), so applying its upgrade rule to a non-rollup is an analogy, not a compliance test. It grades a system partly by who can upgrade it and how long users have to leave first. Stage 0 sets no upgrade-delay rule. Stage 1 allows upgrades from outside a Security Council only with an exit window. The stages page says 7 days. The forum specification says 5 days, and its changelog reads "30 April, 2026: Stage 1 minimum challenge period reduction from 7d to 5d". One of my reviewers could not confirm that amendment, so treat 7 days as the safe figure. Stage 2 asks for 30 days. An upgrade delay is not the same thing as an exit window: unbonding periods and censorship resistance also decide whether users can leave in time. I do not assign GenLayer a stage.
- **"The Dark Side of Upgrades" (arXiv 2508.02145)** reports that in an existing dataset of 1,660 proxies on Ethereum and BSC, 1,523 (91.7%) had never performed an upgrade. The paper also builds a taxonomy of eight upgrade-risk types from 37 incidents, which could structure a follow-up to this study.

The method, stated as steps: (1) identify each proxy and its pattern from the ERC-1967 storage slots and creation events; (2) find the upgrade authority; (3) follow the authority until it ends at an address with no code or at a contract with rules; (4) classify the end point and record any delay; (5) count how often the power was used.

## 2. The same measurement on GenLayer

**Set.** The 25 contracts from my [contract census](../chain-census/README.md) (17 staking, 8 consensus) plus the 5 contracts that emit strike events: 30 in all. Thirteen are owned by the address that owns Bradbury and Clarke. Seven more are owned by contracts. The other ten are owned by seven addresses that appear nowhere else in this set, and I cannot say who deployed them.

**Step 1: pattern.**

- Each of the 30 has 1,159 bytes of runtime code, a non-zero ERC-1967 implementation slot and a zero beacon slot.
- Each emitted `Upgraded`, `OwnershipTransferred`, `Initialized(1)` and `AdminChanged(0, admin)` in its creation block.
- The admin named in `AdminChanged` is a different 1,063-byte contract for every proxy (30 proxies, 30 admins). In all 30 the ERC-1967 admin slot holds that same address, and the address is also embedded in the proxy's runtime code.
- The implementations contain no `upgradeTo`, `upgradeToAndCall` or `proxiableUUID` selector, so the upgrade function is not in the logic contract.

This is the shape of OpenZeppelin's version 5 transparent proxy. It creates its own `ProxyAdmin`, keeps that address as an immutable in the proxy code and also writes it to the admin slot. The sizes match a reference build made during review: OpenZeppelin Contracts 5.0.2 compiled with solc 0.8.24, optimizer at 200 runs, EVM version paris, gives 1,159 bytes for the proxy and 1,063 for `ProxyAdmin`.

The identification rests on four things: the slot reads, the creation events, the admin address embedded in the proxy code and the size match. It does not rest on verified source or a full bytecode comparison.

For staking contracts the implementation behind the proxy is a selector-to-facet router resembling the diamond pattern. I do not claim ERC-2535 compliance. That routing layer is custom and sits on top of the OpenZeppelin proxy.

ERC-1967 defines storage slots only, not who is authorised. The admin slot could in theory diverge from the immutable admin if logic overwrote it, which is why I checked both the slot and the address embedded in the code.

An earlier version of my script read the admin slot with a wrong constant and returned zero. The script is fixed and the slot was re-read with the correct constant.

**Step 2 and 3: authority.**

- **What this step identifies.** The standard `ProxyAdmin` upgrade route. In OpenZeppelin v5 the proxy accepts `upgradeToAndCall` from its admin contract, and the authority acts by calling `upgradeAndCall` on that `ProxyAdmin`, which only the admin's owner may do. On that route the upgrade authority is the owner of the admin contract. This is a capability implied by the identified architecture; exact bytecode equivalence was not established.
- **What it cannot exclude.** An implementation-level or facet-level path that writes the implementation slot or changes routing, such as a custom function or an assembly write. Selector scans cannot rule that out.
- **Two ownership systems.** The application contracts use `Ownable2Step`: a two-step transfer, which is not a delay, a multisig or a timelock. The OpenZeppelin v5 `ProxyAdmin` uses plain `Ownable`, one step. The two are independent even where both resolve to the same address.
- **What I read.** I called `owner()` on all 30 admin contracts and on all 30 proxies. A plain transparent proxy has no `owner()` of its own. The call passes through to the implementation, so the value is the implementation's `Ownable2Step` owner, held in the proxy's storage. That owner governs the contract's owner-only functions, not the `ProxyAdmin` route.
- **Result.** In all 30 the admin's owner equals that contract owner at the snapshot. So one address per contract holds both the owner functions and the standard upgrade route.

**Step 4: classification.**

| Who can upgrade | Staking | Consensus | Strike emitter | Total |
|---|---|---|---|---|
| The shared address `0x913c8ca1…a2ee` (no code) | 6 | 4 | 3 | 13 |
| Another address with no code | 7 | 2 | 1 | 10 |
| A contract | 4 | 2 | 1 | 7 |
| **Total** | 17 | 8 | 5 | 30 |

- **23 of 30 (77%) end at an address with no code.** Counted by immediate controller, that is 8 of 12. Salehi et al. found about half across 8,225 proxies from many Ethereum projects. The comparison is indicative only: this is 30 contracts on one testnet. I identified no multi-signature wallet among the controllers I reached.
- **The shared address controls Bradbury staking** (`0xce16862e…`), **Bradbury consensus** (`0x0f4f0e05…`), Bradbury's strike emitter (`0x3927c3a6…`) and **Clarke staking** (`0x711d1115…`). It has sent 7,498 transactions as of the snapshot.
- **The 30 contracts have 12 distinct immediate controllers.** Three contract-owned chains were not followed to their end, so the number of ultimate controllers may differ.
- **Handover.** Each contract was created by a different deployer address (30 contracts, 30 deployers) and handed over 59 to 1,336 blocks after creation. Ownership of each contract moves in two steps: `OwnershipTransferStarted`, then `OwnershipTransferred`, which is emitted when the new owner accepts, 0 to 92 blocks later. There is no separate acceptance event. The two-step transfer adds no delay, multisig or timelock. Each proxy admin is a separate contract with its own plain `Ownable` owner, moved separately in one step.
- **No delay on the 23.** On those 23 nothing on chain stands between the signer and the call to `upgradeAndCall`: the admin contract is owned directly by an address with no code. For the other seven I could not determine whether a delay exists. The executor does not answer `getMinDelay()`; it is the only controller I tested.
- **No `pause()` found.** No implementation contains the `pause()` selector. For staking contracts this scan covers the router implementation only, not the facets.
- **The deployer still holds an unnamed role on all 17 staking contracts.** Staking and strike contracts use role-based access. I called `hasRole(role, account)` for role `0x155e7f76…ec386f` on every staking contract at the snapshot ([role_holders.csv](data/role_holders.csv)). This is a direct read, not an inference from missing `RoleRevoked` events. The original deployer address holds it on 17 of 17. The current owner holds it on 17 of 17. That includes Bradbury (deployer `0xc33e643f…`) and Clarke (deployer `0x8abbd25e…`). The deployer addresses have sent 3 or 4 transactions each. `hasRole` shows membership, not what the role authorises, so the severity is undetermined. Bradbury's staking contract emitted one `RoleRevoked` in its first 400 blocks. It is for role `0x00`, the default admin role, as part of the handover. The logs show no `RoleRevoked` for any other role, so the deployer's grant of `0x155e7f76…` was left in place.
- **Two other contracts hold the role.** `0x72573ad1…` holds it on staking contract `0x46c7eab0…` and `0x8efb09b7…` holds it on Clarke. Both are proxies whose owner and proxy admin owner are the shared address.
- **I do not know what the role permits.** The hash matched none of 66 candidate names I tried, or about 500 more tried in review. It may be minor. It may also be the right to set facets, which would be a second way to change staking logic. I have no evidence either way.

**The seven contract-controlled ones.** Four controller contracts hold them ([controller_contracts.csv](data/controller_contracts.csv)).

- **The retired third deployment.** Its staking, consensus and strike contracts are owned by `0x14b647be…`, which is owned by an executor contract `0xf4fbb5c9…`, which is owned by `0x14b647be…`. Both are themselves upgradeable proxies. The proxy admin of each is owned by `0x14b647be…`. So no address without code appears in the chain, by `owner()` and proxy-admin ownership. Other privileged paths inside the executor were not examined.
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
- No staking contract has a later one. There is no `FacetSet` event after initial setup, on Bradbury, Clarke or any other.

I did not scan the consensus or strike contracts for `FacetSet`.

## 3. Where GenLayer differs

- **One address spans networks.** It reaches the staking contracts of two live testnets and four other deployments on the same chain. A problem with it would not be contained to one network.
- **Staking contracts hold the stake.** Per the docs and my earlier staking studies, these contracts custody validator and delegator deposits and decide slashing and bans (see [slash-enforcement](../slash-enforcement/README.md) and [three-strikes](../three-strikes/README.md)). This study did not read balances, custody paths or token permissions, so financial exposure is not established. An implementation swap can change the rules a contract enforces. On a testnet the funds have no market value; on mainnet they would.
- **A contract-based route already exists on this chain.** The retired deployment's upgrades went through an executor contract called with a numbered action, and no address without code sits in its `owner()` and proxy-admin chain. I have not established that it is safer, because its calling rule and any delay are unread. The two live testnets (created at blocks 694,504 and 713,931) are owned directly by the shared address. The retired deployment also started that way and was handed to its controller afterwards. I found no public statement of the upgrade policy for either live network.
- **No upgrade delay can be measured on the 23** because none exists on chain. A delay is only one part of an exit window. By analogy with the Stage 1 upgrade rule they would fall short of it. I do not assign GenLayer a stage. That framework is for rollups and I use its upgrade rule only as an analogy for upgrade power, not as a compliance test.
- **Deployer addresses keep a role.** On all 17 staking contracts the deployer still holds role `0x155e7f76…`. What the role authorises, and what the deployer addresses are meant for after deployment, are not established.

## 4. Recommendations

1. **Publish the upgrade policy for each network**: who holds `0x913c8ca1…a2ee`, whether it is a single key or a threshold-signature wallet (the chain cannot tell these apart), and what the mainnet arrangement will be. Cost: one docs page. Finding: 23 of 30 contracts end at an address with no code.
2. **For mainnet, and for Bradbury and Clarke if they carry on, put upgrade authority behind a threshold wallet and a delay.** The Stage 1 exit window (7 days, or 5 in the amended forum text; see section 1) is a public benchmark. The executor on the retired deployment may be a starting point once its rules are published. Finding: no on-chain delay on the 23.
3. **Split the controllers by network.** Bradbury, Clarke and the unlisted deployments should not share one. Finding: one address is the immediate controller of 13 contracts across six deployments.
4. **Revoke or document role `0x155e7f76…` on the deployer addresses**, starting with Bradbury (`0xc33e643f…`) and Clarke (`0x8abbd25e…`), and publish the role's name so its power can be audited. Finding: the deployer holds it on 17 of 17 staking contracts.
5. **Make upgrades visible before they happen.** I found no public notice of the two upgrade transactions; I searched the docs once. An event such as `UpgradeScheduled(proxy, implementation, earliest)`, to give one example, or the executor's own queue, would let operators watch for changes. Until then, a watcher on `Upgraded`, `FacetSet` and `OwnershipTransferred` for the staking and consensus proxies would tell operators when the rules change. This kit does not include one yet.

## What an auditor would check next

1. Compare the full proxy and admin bytecode against the reference build.
2. Decode the executor `0xf4fbb5c9…` (who may call `execute(uint256)`, its 86 logs, any delay) and the three second-hop controllers.
3. Trace the two retired-deployment upgrades: what the temporary implementation did before the original was restored.
4. For role `0x155e7f76…`: `getRoleAdmin(role)`, the full grant and revoke history, which reachable functions check it, and whether it can grant other roles.
5. List the holders of `DEFAULT_ADMIN_ROLE`.
6. Read `pendingOwner()`, staked balances, custody paths and token permissions at the snapshot.
7. Scan the consensus and strike contracts for `FacetSet`.
8. Check the initialisation state of proxies and implementations, and storage-layout compatibility.
9. Look for emergency or pause controls beyond selector scans.
10. Preserve raw RPC responses with block hashes.

## How this was reviewed

An independent reviewer, who did not write the study, checked the first draft. The reviewer:

- recounted every number in this README from the CSV files with separate code and found no arithmetic mismatch;
- opened arXiv 2206.00716 and arXiv 2508.02145 and confirmed the figures quoted from them (8,225 proxies, about half, about 14%; 1,523 of 1,660, 91.7%);
- compiled OpenZeppelin Contracts 5.0.2 and matched the two byte sizes (1,159 and 1,063);
- found that my script read the admin slot with a wrong constant, which is why the draft said the slot was zero;
- found that the draft counted only `Upgraded` events and ignored facet changes;
- found that the lead contradicted the table on how many contracts are owned by contracts;
- found that I had put the exit-window rule in Stage 0 when it belongs to Stage 1;
- found over-claims: "one private key", "no timelock anywhere", "no key sits above them", "the safer design" and the comparison with the Ethereum figures.

All were fixed. I then re-read the chain: the admin slot on all 30 proxies, `FacetSet` on all 17 staking contracts, `hasRole` for deployers and owners, and the proxy admins of the controller contracts. The role finding came out of that re-read. The reviewer recounted the final numbers against the data files.

Gemini review (December 3, 2026, given the full text): 9 points applied.

- Stated how an upgrade is performed: one call to the admin contract's `upgradeAndCall`, owner-only.
- Stated that `owner()` read through a proxy is the implementation's `Ownable2Step` owner.
- Corrected the two-step wording: `OwnershipTransferStarted`, then `OwnershipTransferred` on acceptance.
- Stated that the role finding is a direct `hasRole` read, and that the one `RoleRevoked` on Bradbury is for role `0x00`.
- Added the limit that logic could change by a path that emits neither `FacetSet` nor `Upgraded`, and that the facet router is custom.
- Added "at the snapshot" and the off-chain-controls caveat to the lead.
- Put the basis for the proxy identification in one sentence.
- Marked the Stages comparison as an analogy, not a compliance test.
- Added the list of what an auditor would check next (since extended).

Gemini also asked for the two paper figures to be re-verified. The independent reviewer had already opened both papers; see above.

ChatGPT review (December 3, 2026): it opened the README and the six data files and asked for a major revision.

Applied:

- Scoped the method to the standard `ProxyAdmin` route and said selector scans cannot exclude an implementation-level or facet-level path.
- Said ERC-1967 defines slots, not authorisation, and why both the slot and the embedded address were checked.
- Separated the two ownership systems: `Ownable2Step` on the application contracts, plain `Ownable` on the proxy admins.
- Stated that `hasRole` shows membership, not authority, and that severity is undetermined. Removed the remark about what a deployment key is meant for.
- Described the staking implementation as a selector-to-facet router resembling the diamond pattern, with no ERC-2535 claim. Changed "no facet was changed" to "no `FacetSet` event after setup".
- Changed "in routine use" to "has sent 7,498 transactions".
- Changed "12 distinct controllers" to "12 distinct immediate controllers".
- Limited the retired pair's mutual ownership to `owner()` and proxy-admin ownership.
- Phrased the single-call upgrade as a capability implied by the identified architecture.
- Said financial exposure is not established.
- Said a delay is not an exit window and that I do not assign GenLayer a stage.
- Extended the check-next list to 10 items.
- Added the paper's taxonomy of 37 incidents as a possible structure for a follow-up.

Not adopted: dropping the 5-day figure. ChatGPT could not verify it, but the forum changelog line could be quoted with its date, so it stays beside the 7-day figure with that caveat.

## Limits

- "No code" means the address has no contract code at the snapshot. It may be a single key, a hardware key or a threshold-signature scheme off chain. I cannot tell which. A zero code length also means no EIP-7702 delegation was active at the snapshot; it says nothing about later.
- What I identified is the standard `ProxyAdmin` upgrade route. Selector scans cannot exclude an implementation-level or facet-level path that writes the implementation slot or changes routing (a custom function, an assembly write).
- The proxy pattern is inferred from slot values, events, code sizes and selector scans, not from verified source. No source for these contracts is published on an explorer I could use.
- Selector scans look for 4-byte patterns in bytecode and can miss a function reached another way. For staking contracts they cover the router implementation, not the 7 facets.
- I did not decode the executor's 86 logs or its rules, so I do not know who may propose or execute, or whether it enforces a delay. `0x6003244c…` sent both upgrades; whether others could is unknown.
- The second contracts that own the three other controllers (`0xa428bace…`, `0xe4fd53de…`, `0x77398300…`) were not read further. So "a contract" in the table means the chain ends at a contract as far as I followed it.
- `FacetSet` logs show facet registrations. Staking logic could also change by a path that emits neither `FacetSet` nor `Upgraded`. I cannot rule that out without source.
- A transparent proxy pointing at a router that delegates to facets is a custom routing layer on top of OpenZeppelin. The reference build says nothing about that layer.
- `FacetSet` was scanned on staking contracts only. Whether consensus or strike contracts use facets is unknown.
- Off-chain controls on any signing address (policies, co-signers, hardware) are invisible to this method.
- I read no balances, custody paths or token permissions. Financial exposure is not established.
- An upgrade delay is not an exit window. I do not assign GenLayer a stage.
- `hasRole` shows membership only. I do not know what role `0x155e7f76…` permits. I checked `hasRole` for deployers and owners only, not for every address ever granted it, and only on staking contracts.
- The set is the 30 contracts found by event signature in my census. Other protocol contracts (token, registries, fee managers) are not covered. Clarke's consensus contract is absent because it had logged no transaction. The strike scan began at block 48,000, so strike contracts of earlier deployments are missing.
- Ten contracts are owned by addresses that appear nowhere else. They may be the team's test deployments or someone else's.
- For one admin contract the owner-history query failed on rate limits; its current owner was still read directly.
- The follow-up reads were run by hand in a browser console. [followup_reads.csv](data/followup_reads.csv) lists each one, but the raw responses are not in this folder.
- I searched the public docs once for an upgrade or governance policy and found none. I did not read every page.

Part of [clarke-validator-kit](../../README.md) · Blair White / ForeignRiches Capital.
