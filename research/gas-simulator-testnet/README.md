# Gas Fees Simulator vs Testnet: 236 real settlements, address by address

**Question:** does GenLayer's fee simulator ([genlayer-fee-distribution-simulator](https://github.com/genlayerlabs/genlayer-fee-distribution-simulator), commit `101c31e`) predict what validators, leaders and appellants are **actually paid** on testnet?

**Method:** rather than sending a handful of new transactions, I took **every GenLayer transaction that settled on chain 4221 in a 3,923-block window** (blocks 797,452–801,374, 2026-12-02), read its real fee events and consensus record, rebuilt the same rounds in the simulator, and compared the payouts **address by address**.

## Result

| Scenario (as it happened on chain) | Compared | Exact match |
|---|---:|---:|
| Unanimous agree (5 validators) | 213 | **213** |
| Agree, with a timed-out minority burned | 16 | **16** |
| Majority timeout (agreeing minority burned) | 1 | **1** |
| Validator appeal, unsuccessful (5 → 7 validators, bond forfeited) | 3 | **3** |
| All validators idle (leader only) | 3 | 0, see Finding 1 |
| **Total** | **236** | **233 (98.7%)** |

- **The simulator's 24 economic invariants pass on all 236 rebuilt transactions.**
- **Every number matches:** 371,010 time units paid, 11,510 burned and 9,800 of appeal bonds, identical on chain and in the simulator for the 233 matching transactions. The only gap is the 660 units of leader fees in Finding 1.
- **Eight different fee settings were covered** (leaderTimeout/validatorsTimeout): 300/300, 60/60, 600/600, 120/120, 100/200, 130/230 and two leader-only settings. These include cases where the leader fee is *smaller* than the validator fee, which separates the two fee components cleanly.
- **2 transactions were skipped** because their round contained leader rotations; see Finding 2.
- Reproduce with `python compare.py <simulator-repo> data/settlements.compact.json` (≈1 s). The regression tests are in `test_comparison.py` (3 tests, passing).

Full per-transaction output: [`results/comparison.txt`](results/comparison.txt) and [`results/comparison.json`](results/comparison.json).

## What was validated, concretely

| Simulator rule | Observed on chain | Example tx (open in the [Clarke Explorer](https://yoyoblair333-wq.github.io/clarke-network-dashboard/explorer.html), `#/gltx/<id>`) |
|---|---|---|
| Normal round, majority agree: leader earns `leaderTimeout + validatorsTimeout`; each majority validator earns `validatorsTimeout` | ✅ 213/213 | `0xbd88ef53a93e484ef99c29e1f7c90749509acc73aa95e17dc7b2b424fcc054e3` (300/300) |
| Leader and validator fees are independent amounts | ✅ leader 100 + 200, validators 200 | `0x8aca6d529a04d1e1d175947be3109e53a5d883bdcddc2449e840c89124497e8d` (100/200) |
| A minority that timed out or disagreed is burned `validatorsTimeout` each | ✅ 16/16 | `0x47d8e3bdf1bad959e8f6d57594931bd26b9344f07d4ab162941df16e1502eea0` (2 of 5 burned 120 each) |
| Majority TIMEOUT: the timeout majority is paid and the agreeing minority (the leader included) is burned, while the leader still earns its leader fee | ✅ | `0x18c346982481be215f4a16677f0e57b65970cccf6497bd3359d980ca6e42b474` |
| Validator appeal bond = appeal-round size × `validatorsTimeout` | ✅ 4,200 = 7 × 600; 1,400 = 7 × 200 | `0x2c8edd85ae672bae9dedd8a60564a5011e4cdbe0f50a8dc6b718f630f10960d3` |
| Unsuccessful validator appeal: the forfeited bond plus the round's fees are split among the appeal round's majority, and the original round keeps its payouts | ✅ 5 × 1,680 = 4,200 + 7 × 600; 6 × 1,400; 7 × 400 | `…10960d3`, `0x77911ff20c916c782f511c24791447727ecf7f037f8ef08e5c903382d04d092b`, `0x57d6360b5204c0ba2210bb78a2f67505459d73946d7fc37afeb2ff34df669294` |
| Burns in an appeal round (timed-out appeal validators) | ✅ | `…10960d3` (2 burned in round 1, 1 in round 0) |

## Findings

### 1. All-idle round: the chain pays the leader, the simulator doesn't (3 transactions)
In three transactions every validator's vote is `NOT_VOTED` and the consensus result is `IDLE`. On chain, **only the leader is paid, exactly its `leaderTimeout`** (300, 60, 300), and nothing is burned.

The simulator has no way to produce that. With validators as `IDLE` or `NA`, it labels the round `EMPTY_ROUND` and pays the leader nothing (with `IDLE` it also applies its idle stake slash). With the leader as `AGREE` it pays the validators too. None of the translations I tried gives "leader fee only".

- Transactions: `0x8c79d36decedaacdaa5215b52682953006e42dd1cc819cfa5bd7b9390f5f3f09`, `0x81d0e158eef70a0e985f69152ab33ae78b7a0fb8f505f9d2de055debd68586ec`, `0x4fb3f842ac603e3ace1f4f5879832589904994fc841626eb1a46d86b3d08f6a9`.
- **Caveat:** idleness slashing (if any) happens in the staking and idleness contracts, not in FeesProcessor events, so this study can't see it. The mismatch is about the **leader fee** only.
- **Suggested action:** either add an "all validators idle, leader receipt present" case to the simulator's path graph (leader earns `leaderTimeout`), or confirm the contract behaviour is unintended.

### 2. Leader rotations: rotated-out leaders receive half the leader fee (2 transactions, observed but not rebuilt)
Two transactions rotated their leader inside round 0 (four leaders paid). On chain, **each rotated-out leader received `leaderTimeout / 2`** (300 when L = 600), while the final leader received the full fee. This matches the simulator's `LEADER_TIMEOUT_50_PERCENT` rule (in its own example, `leaderTimeout` 300 pays 150).

The payout events don't record **which rotation** each payment belongs to, so these rounds can't be rebuilt vote for vote. They are reported, not scored.

- Transactions: `0xf49f0ffe41634b87d8c1c4a4c04bcabc21f4c4d710e1ec9439ffabdc40bf6819`, `0x2bf0957c7366ba1fdb736c90de20a86424069169bf5c0d3c2b190dbe36074edc` (`NO_MAJORITY`).
- **Suggested action:** add the rotation index to the FeesProcessor payout event. That would make every settlement independently auditable.

### 3. The fee layer is fully auditable from events, but undocumented
None of the fee events below appear in `genlayer-js` or in public docs. I identified them by structure and confirmed each one against the simulator:

| Contract (Bradbury registry key) | Topic | Meaning (inferred, then confirmed by the 233 matches) | Layout |
|---|---|---|---|
| FeesProcessor `0x0c74…ea4` | `0x1a575cc1…` | per-participant payout | topics: txId, round, recipient · data: amount, isLeaderFee |
| FeesProcessor | `0xb53a9a42…` | burn (minority penalty) | topics: txId, round, recipient · data: amount |
| FeesProcessor | `0xa013a557…` | appeal bond settlement | topics: txId, round, appellant · data: bond, …, … |
| FeeManager `0x8e8b…33c3` | `0x6f494c1f…` | GEN-denominated fee summary per settlement | 5 uint256 (not modelled, see Scope) |

**Suggested action:** publish these event ABIs (in `genlayer-js` or the docs) so explorers and validators can show fee earnings without reverse-engineering them.

## Scope and limits

- **Time-unit layer only.** The simulator's README says it doesn't model GEN conversion, gas, storage or message fees, so this study compares time units (the FeesProcessor amounts) and doesn't check GEN amounts.
- **Deployment.** Every settlement in the window came from the **Bradbury** deployment, which shares chain 4221 with Clarke. Clarke is still in epoch 0 and hasn't processed any transactions yet. The same `compare.py` will work for Clarke once it does: the deployment is part of each record.
- **Earlier rounds of appealed transactions.** On-chain consensus data only exposes the *last* round's votes. For the first round of the 3 appealed transactions, votes were rebuilt from that round's own fee events (paid = agree, burned = timeout, leader = the leader-fee recipient). The simulator burns DISAGREE and TIMEOUT minorities identically, so this choice can't change any payout. Appeal rounds themselves use the real on-chain votes.
- **`validatorsTimeout` for the three all-idle transactions** is unknown, because no validator fee was paid. It is reported as 0; only the leader fee is compared there.
- **Addresses in the data file are pseudonymised by position** (positions keep identities consistent inside each transaction). Full transaction IDs above can be opened in any explorer. `collect.js` re-collects everything with real addresses.

## Reproduce it

1. Open the [Clarke Explorer](https://yoyoblair333-wq.github.io/clarke-network-dashboard/explorer.html). Its console exposes the live clients as `clarkeExplorer`.
2. Paste [`collect.js`](collect.js) into the browser console. It scans the last 4,000 blocks for `finalizeTransaction` calls, reads each receipt's fee events, and reads each GenLayer transaction with `genlayer-js`. This takes about 25 minutes on the rate-limited public RPC.
3. Export it as `data/settlements.compact.json` (the encoding is described in `compare.py` → `load()`). The published snapshot has sha256 `d7b3dcb2…bb5264`.
4. Run the comparison and the tests:
   ```bash
   git clone https://github.com/genlayerlabs/genlayer-fee-distribution-simulator sim && pip install -r sim/requirements.txt
   python compare.py sim data/settlements.compact.json
   SIM=sim pytest -q test_comparison.py
   ```

---
Part of [clarke-validator-kit](../../README.md) · by Blair White / ForeignRiches Capital (Clarke validators "ForeignRiches Capital | I" and "| II").
