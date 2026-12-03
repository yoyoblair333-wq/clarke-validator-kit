# One chain, three GenLayer networks: a field survey of chain 4221

> **Update, Dec 3:** a chain-wide scan for the strike event `SlashedFromIdleness` finds it emitted by five contracts, not three, including two with 1,193 and 204 strikes that belong to none of the deployments below. I have not identified those two: they could be further deployments or earlier slashing contracts of the known ones. See the [idleness-bans study](../idleness-bans/), section 5.

**GenLayer's testnet RPC (`rpc.testnet-chain.genlayer.com`, chain ID 4221) hosts three separate GenLayer deployments: Clarke, Bradbury, and a third one that isn't in `genlayer-js`. This report maps all three from on-chain reads, compares their validator sets, economics and contract registries, and lists what that means for validators, builders and tooling.**

Snapshot: block **807,042**, 2026-12-03. Raw numbers: [`data/snapshot.json`](data/snapshot.json). Every figure is re-checkable live in the [Clarke Explorer](https://yoyoblair333-wq.github.io/clarke-network-dashboard/explorer.html) (`window.clarkeExplorer` in the browser console).

> **Update (Dec 3):** the [full-history study](../full-history/) shows what the third deployment is: a network that ran from Oct 22 to Nov 30 (55,452 transactions) and stopped when Bradbury took over. That explains its quarantined validators. Its weight exponent was β = 0.4, not the documented 0.5.

---

## TL;DR

1. **Three independent staking systems share one chain and one GEN token.** Clarke and Bradbury are the two that `genlayer-js` 2.2.0 knows. The third ("d3": staking `0xD8fB…7113`) is the **largest by far**: 603.6M GEN staked, 70 validators, epoch 27. No SDK chain config points to it.
2. **Bradbury does all the work.** In a 100-block sample Bradbury had 109 transactions, d3 had 5 and Clarke had 0. All **477 consensus `finalize` calls** in blocks 797,452–801,374 were Bradbury's.
3. **Clarke has not started.** It is still in **epoch 0**, whose minimum length is **14 days** (`epochZeroMinDuration` = 1,209,600 s, vs 62,903 s on Bradbury). Its 48 validators have all joined, but none can be selected for consensus until epoch 1.
4. **d3 reports a contradiction:** 55 validators are quarantined, 54 are selectable, and **52 are on both lists**. A quarantined validator should not be selectable.
5. **Bradbury is missing the whole governance suite.** Nine registry keys (Governance, voting, voting power, GES and class registries, clock, L1 bridge, Security Council, council elections) exist on Clarke and d3 but not Bradbury. The network that carries the traffic is the one that can't govern itself on chain.
6. **The same teams run all three.** 19 operator names appear on every deployment, but **no wallet is shared**, so each network's validator set looks independent while the operators behind it are not.
7. **Below-minimum validators persist:** 1 on Bradbury, 16 on d3 and 15 on Clarke hold less than the 42,000 GEN validator minimum.

---

## 1. How the three were found

`genlayer-js` 2.2.0 ships `testnetClarke` and `testnetBradbury` (plus `testnetAsimov`, also chain 4221, whose RPC `rpc-asimov.genlayer.com` no longer resolves). Each config names a staking and consensus contract. Reading each consensus contract's **AddressManager** (`getAllContractAddresses()`, selector `0x3b33b61a`) gives the full registry of named contracts.

Following transaction traffic on chain 4221 to contracts outside both registries turned up a third AddressManager (`0x3F71…`) with its own staking (`0xD8fB…7113`), consensus main (`0x2e27…a019`) and data contracts. Its registry uses the same key names, and it pays out in the same GEN token (`0x4242…52ea`). It is a full GenLayer deployment.

| | Bradbury | d3 (unnamed) | Clarke |
|---|---|---|---|
| In `genlayer-js` | yes | **no** | yes |
| Staking | `0xcE16…e346` | `0xD8fB…7113` | `0x711d…ffce2` |
| Consensus main | `0x0f4F…0926` | `0x2e27…a019` | `0xa442…` |
| AddressManager | `0x0192…` | `0x3F71…` | `0xA79d…` |
| Registry keys | 89 | 97 | 98 |

## 2. Economics and timing

| | Bradbury | d3 | Clarke |
|---|---:|---:|---:|
| Current epoch | 10 | 27 | **0** |
| Inflation epoch | 100 | 1,854 | 15 |
| Minimum epoch length | 1 day | 1 day | 1 day |
| **Epoch 0 minimum length** | 17.5 h | 6.8 days | **14 days** |
| Validator minimum stake | 42,000 GEN | 42,000 GEN | 42,000 GEN |
| Delegator minimum stake | 42 GEN | 42 GEN | 42 GEN |
| Validators | 49 | 70 | 48 |
| Total staked | 9.38M | **603.6M** | 1.39M |
| Delegated stake | 0 | **582.5M** (to 49 validators) | 0 |
| Stake Gini | 0.278 | **0.492** | 0.313 |
| Top-10 share | 41% | 38% | 30% |
| Below 42k minimum | 1 | **16** | **15** |

**What stands out**
- **d3's stake is 96.5% delegated.** Self-stake is only ~21M of 603.6M. Validator weight there is decided by delegators, which explains the higher Gini despite a lower top-10 share: a long tail of tiny validators sits beside heavily delegated ones.
- **Inflation epochs run far ahead of consensus epochs on d3** (1,854 vs 27). Inflation is being minted on a much faster clock than validator-set rotation, which matters to anyone estimating rewards from epoch counts.
- **Clarke's 14-day epoch 0** means a validator who joined Clarke on day one cannot earn or be selected until that window passes. Bradbury's was under a day.

## 3. The d3 quarantine contradiction

`getValidatorQuarantineList()` on d3 returns 55 addresses, and `validatorQuarantineCount()` agrees (55). The selectable (active) list has 54 entries. **52 addresses appear on both.**

Either the quarantine list isn't pruned when validators are released, or selection doesn't check quarantine. Either way, an explorer or a validator dashboard that trusts one list will show the wrong status for almost every d3 validator. Bradbury and Clarke both report zero quarantined.

## 4. The registries: what each network can do

Clarke has 98 named contracts, d3 has 97 (missing only `FeeClassificationHelpers`), and Bradbury has 89. **Bradbury lacks:**

`Governance` · `GovernanceVoting` · `GovernanceVotingPower` · `GovernanceGESRegistry` · `GovernanceClassRegistry` · `GovernanceClock` · `GovernanceL1Bridge` · `SecurityCouncil` · `GovernanceCouncilElections`

So the newer deployments carry on-chain governance, a Security Council and an L1 bridge for governance; Bradbury, the one in active use, doesn't. Parameter changes on Bradbury must therefore happen outside the governance flow the other two networks implement.

## 5. The operators

Matching validator monikers across networks:

| Pair | Shared operator names |
|---|---:|
| Bradbury ∩ d3 | 37 |
| d3 ∩ Clarke | 21 |
| Bradbury ∩ Clarke | 19 |
| **All three** | **19** |

The 19 on all three include established staking teams (e.g. fairstaking, 5elementsnodes, itrocket, stakely, 01node) and the GenLayer Foundation's own validators. **No validator wallet is reused across deployments**, so on-chain data alone treats them as unrelated. For decentralisation metrics this matters: per-network Gini and top-10 figures understate how concentrated the operator base is across the testnet.

## 6. What the docs say vs what the chain says

| Claim in GenLayer's docs | On chain | Verdict |
|---|---|---|
| Chain 4221 hosts Clarke and Bradbury, told apart by AddressManager ([networks](https://docs.genlayer.com/developers/networks)) | **Three** AddressManagers; the third holds 98% of all stake | **Undocumented deployment** |
| Epoch 0 lasts at least 14 days ([staking guide](https://docs.genlayer.com/developers/staking-guide)) | Clarke: 14 days ✓ · d3: 6.8 days · **Bradbury: 17.5 hours** | Holds only on Clarke |
| Validator minimum 42,000 GEN, delegator minimum 42 GEN | 42,000 / 42 on all three ✓ | Holds, but 32 validators sit below 42,000 |
| Parameters are "governance-configurable" | Governance, voting, Security Council and L1-bridge contracts registered on Clarke and d3; **none named anywhere in the docs**; absent on Bradbury | Governance exists on chain but not in the docs |
| Quarantined validators are never selected | d3: 52 validators are both quarantined and selectable | Contradiction (see section 3) |

## 7. Implications

**For validators**
- Check *which* staking contract your node registered on. A node set up from `genlayer-js` defaults joins Clarke or Bradbury; d3 is invisible to the SDK.
- On Clarke, nothing happens before epoch 1. Uptime checks that expect consensus duties will report failures that aren't failures.

**For builders**
- Traffic and finalisation live on Bradbury. Deploy there if you want real validator consensus today.
- Governance-dependent features (anything reading `GovernanceClock` or the Security Council) only exist on Clarke and d3.

**For tooling**
- An explorer that assumes one GenLayer per chain ID will mislabel contracts. The Clarke Explorer now resolves every address through all three AddressManagers and tags each with its deployment.
- Read quarantine and selectable lists together; don't trust either alone on d3.

## 8. Recommendations to the GenLayer team

1. **Name d3 publicly and add it to `genlayer-js`** (or document that it's internal). It holds 98% of the stake on chain 4221.
2. **Remove or update `testnetAsimov`** in `genlayer-js`: its RPC no longer resolves, yet it still claims chain 4221.
3. **Fix or explain the d3 quarantine/selectable overlap** (52 validators on both lists).
4. **Reconcile epoch-0 lengths with the docs.** The docs promise at least 14 days; Bradbury used 17.5 hours and d3 6.8 days. Either the docs or the deployments should change, and each network's epoch-0 start date should be published.
5. **Decide Bradbury's governance story**: either deploy the governance suite there or document that its parameters are changed off chain.
6. **Enforce or surface the 42,000 GEN minimum.** 32 validators across the three networks sit below it.

---

## Method and reproduction

- All values are `eth_call` reads at block 807,042 against the public RPC: `epoch()`, `inflationEpoch()`, `epochMinDuration()`, `epochZeroMinDuration()`, `validatorMinStake()`, `delegatorMinStake()`, `validatorQuarantineCount()`, `getValidatorQuarantineList()`, plus the validator and stake views in the `genlayer-js` staking ABI.
- Stake distribution, Gini and top-10 share use each validator's total stake (self + delegated).
- Operator overlap matches lower-cased validator monikers; the wallet comparison uses exact addresses.
- Traffic counts classify each transaction by which deployment's contracts it touches.
- To re-run, open the Clarke Explorer, then in the console: `await clarkeExplorer.loadRegistry('d3')`, `await clarkeExplorer.loadValidators('bradbury')`, etc.

**Limits:** testnet state changes daily; monikers are self-chosen, so name matching can miss renamed operators or (rarely) merge unrelated ones; "d3" is my label, not an official name.

Part of [clarke-validator-kit](../../README.md) · Blair White / ForeignRiches Capital.
