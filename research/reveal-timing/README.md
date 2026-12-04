# Who reveals last? Commit-reveal timing and leader predictability on GenLayer Bradbury

> **Note for reviewers.** This is a design audit and a measurement plan, not a vulnerability report. It reads data that earlier studies in this repository saved from chain 4221, GenLayer's public docs and the reference consensus contracts in genlayer-studio. It sends no transactions and names no operator: validators appear only as anonymous ranks. Two points about who can know a random draw early are summarised here at a high level; the details will be shared with the team privately. If the team sees an error or would like any wording changed, I will correct it the same day: open an issue or message me on Telegram (@yoyofx333).

**The one question only this study answers: does the validator that reveals its vote last gain anything from seeing the others first? On Bradbury, almost nothing. Votes are sealed by a hash before any reveal, so the last revealer cannot change its vote, and in at least 97.5% of the 4,945 five-seat rounds the other seats had already fixed the outcome before the final reveal. In the rest (between 0.5% and 2.5% of rounds) its only lever is to withhold, which costs a slash; 8 of 25,000 committed votes were never revealed. The real look-ahead sits earlier: one validator, the activator, can know a transaction's committee and leader before anyone else, and under the reference contracts anyone can compute the next leader after a rotation from public data. Leaders themselves are not predictable from public data before activation: within a committee they are uniform (cited, p = 0.50).**

![The last revealer almost never holds the deciding vote](charts/pivotality.png)

Date: December 4, 2026. Author: 3books / ForeignRiches Capital, Clarke validator operator. Network: Bradbury on chain 4221 (blocks to 807,454), with the retired third deployment for comparison and studionet as a control. Code: [`reveal/`](reveal/) (Python). Collector for round-level data: [`collector/`](collector/). Tests: [`tests/`](tests/) (54). Outputs: [`data/`](data/), charts in [`charts/`](charts/). Everything runs from saved files in under a minute (`./run_all.sh`), seeded `20261204`. No currency values: the study is about order and information, not money.

## Key numbers

| Question | Answer | Kind |
|---|---|---|
| Can the last revealer change its vote after seeing the others? | **No.** A reveal must open the commitment `keccak256(sender, voteType, nonce)` made before the reveal phase began, and reveals only open once every seat has committed | reference contract |
| Rounds where the final reveal could still decide the outcome (Bradbury, 4,945 five-seat rounds) | **0.52% to 2.53%** (lower: 25.8 expected rounds from the disagree counts; upper: at most 125 rounds with two or more non-agree seats) | exact bounds from saved counts |
| Same, retired deployment (21,627 rounds) | 0.95% to 7.40% | exact bounds |
| Rounds already decided before the final reveal (Bradbury) | **at least 97.5%** | from the bound above |
| Committed votes never revealed (the only lever a last revealer has) | **8 of 25,000** (0.03%), by 7 validators; if random, at most 0.2 of them in a round where it could matter. Retired deployment: 1,460 of 132,954 (1.1%) | observed (full-history) |
| Does commit order repeat? (who commits last, cited) | **Yes, strongly.** The even share of "alone last" is 16.6%; the ten most-often-last validators of 46 were alone last in 39% to 74% of their rounds, the ten least-often in 0.6% to 5.7%. All 20 differ from even after Holm correction | re-tested from consensus-timing |
| Is committing last linked to penalties? | **Not positively.** The ten most-often-last have 0 idleness strikes between them; the ten least-often-last have 14. Their timeout votes are similar (41 vs 42). Descriptive: these 20 are the extremes | joined saved data |
| Is lateness linked to being in the majority? | **The opposite.** In contested rounds dissenters commit later (mean position 0.587 vs 0.462, p = 0.0005), and a lone dissenter commits last in 22 of 54 rounds (speed-vs-dissent). A validator exploiting a late position would show the reverse | cited |
| Leader predictable from public data before activation? | **No** for anyone but the activator. Leaders are uniform within the committee (X² = 47.5, df 47, p = 0.50, 2,587 first leaders); activators uniform (p = 0.36) | cited (jury-fairness) |
| Who can know the committee and leader early? | **The activator**, between computing its VRF proof and publishing it. It cannot grind, but it can withhold once per strike | docs + reference contract |
| Next leader after a rotation predictable? | **Yes, from activation onwards, by anyone** under the reference contracts (all inputs are pinned at activation and public). Not yet tested on chain: 38 rotations on Bradbury | reference contract; testable with the collector |
| Control (studionet, 133 receipts) | No validator is systematically last (p = 0.46); the simulator drops the slowest seat once a quorum is reached (22 of 23 idle seats were the slowest); its leader is always the activator (131 of 131), unlike Bradbury | control |

"Exact bounds" means arithmetic on per-round vote counts that earlier studies saved, with every step proved by exhaustive enumeration in the tests. "Cited" means a figure measured by another study in this repository and not recomputed here.

## In plain language

Each GenLayer transaction is judged by a small committee, usually five validators. One of them, the **leader**, runs the contract and proposes a result. Then every member votes in two steps. First each **commits**: it posts a fingerprint (hash) of its vote mixed with a secret number, which shows nothing about the vote. When all five have committed, each **reveals** its vote and the secret number, and the chain checks it matches the fingerprint. The vote that matches the majority decides the round.

Commit-reveal exists so that nobody can copy anyone else. But the reveals still arrive one at a time, so somebody always reveals last and sees four votes first. This study asks whether that position is worth anything, whether some validator holds it systematically, and whether it goes with voting with the majority or with fewer penalties. It then asks a related question about the start of the round: can anyone tell in advance who will be on the committee, or who will lead, especially after a leader is replaced?

## How this differs from existing kit work

| Study | What it measured | What this study adds |
|---|---|---|
| [consensus-timing](../consensus-timing/) | Seconds and blocks from submission to finality; who **commits** last; the commit-to-last-reveal span in blocks. It states: "I did not measure who reveals last." | The **reveal** step: what the last revealer can and cannot do, how often its reveal can matter at all (pivotality bounds), and a collector and tests for reveal order itself |
| [vote-independence](../vote-independence/) | Whether failures and disagreements cluster in rounds | Uses its per-round vote counts as input to a different question: in how many rounds was the outcome already fixed before the final reveal |
| [speed-vs-dissent](../speed-vs-dissent/) | Commit position against dissent; the payment rule | Cited as the evidence that lateness goes with the minority, not the majority; this study adds the reveal-side mechanism and the withholding lever |
| [validator-reliability](../validator-reliability/) | A fair timeout score per validator | Its per-validator timeouts are joined to commit-lastness to test "late means penalised" |
| [jury-fairness](../jury-fairness/) | Whether seats and leaders are drawn as documented | Cited for "leaders are uniform within the committee"; this study adds **when** each draw becomes knowable and **to whom**, including the rotation successor |

What is new here: the pivotality bounds, the joined lastness-penalty comparison, the information timeline for activation and rotation, a reveal-order collector and analysis with power checks, and a studionet control. Nothing here re-measures commit timing or leader fairness; those figures are cited.

## 1. Data and coverage

The chain's RPC is not reachable from the machine this ran on. Every Bradbury figure comes from files earlier studies saved:

| Input | Source | Covers | Lacks |
|---|---|---|---|
| Per-round disagree and timeout counts, five-seat rounds | [vote-independence/data/stats.json](../vote-independence/data/stats.json) | 4,945 Bradbury and 21,627 retired-deployment rounds | Reveal order; joint disagree-timeout counts (hence bounds, not a point value) |
| Commits, reveals, unrevealed votes, rotations, timeouts | [full-history/data/stats.json](../full-history/data/stats.json) | All of Bradbury to block 807,454 | Per-round detail |
| Who commits last, phase lengths in blocks | [consensus-timing/data/stats.json](../consensus-timing/data/stats.json) | 4,829 ordinary rounds; the 10 most and 10 least often last of 46 validators | The other 26 validators; reveal order |
| Commit position vs dissent | [speed-vs-dissent](../speed-vs-dissent/) | 102 contested Bradbury rounds | Reveal order |
| Timeouts per validator; idleness strikes | [validator-reliability](../validator-reliability/), [slash-enforcement](../slash-enforcement/) | 46 validators; all Bradbury strikes | |
| Leader and activator fits | [jury-fairness/data/summary.json](../jury-fairness/data/summary.json) | 2,587 first leaders, 2,506 activations | Rotation successors |
| Contract rules | genlayer-studio `hardhat/contracts/v2_contracts` (commit c940729, July 2026); docs `protocol-randomness.mdx` (Nov 2026) | Commit-reveal, activation, rotation logic | Proof that the deployed v0.6 bytecode matches the reference code |
| Control network | studionet receipts fetched for this study ([`scripts/fetch_studionet.py`](scripts/fetch_studionet.py)) | See section 5 | Studionet is a simulator, not a validator network |

**Coverage in one line:** reveal *order* on Bradbury is not in any saved file (the full-history scan kept blocks but not log positions, and nobody saved per-round reveal lists). Everything about the reveal step that can be derived without it is derived here, exactly. The rest runs automatically once the collector's file is added (section 1.1); its code and tests are in place and its status is **not yet run against the chain**.

### 1.1 The collector

[`collector/index.html`](collector/index.html) is a static page. Open it in a browser and press *Collect*. It reads, with `eth_getLogs` only, every `VoteCommitted`, `AllVotesCommitted`, `VoteRevealed`, `TransactionActivated`, `TransactionReceiptProposed`, `TransactionLeaderRotated`, `TransactionLeaderTimeout`, `AppealStarted`, replacement and `NewTransaction` event of the Bradbury consensus contract, the staking contract's slashes, and (optional) the timestamps of the blocks that hold commits and reveals. It keeps each log's **index within its block**, which the earlier scan dropped and which is what orders reveals mined in the same block. Save the file into [`data/collected/`](data/collected/) and run `./run_all.sh`. [`reveal/collected.py`](reveal/collected.py) then reports its coverage and runs:

1. **Who reveals last:** per-validator counts against a uniformly random order (expected 1/n per round), X² with a Monte Carlo p, Holm per validator.
2. **Commit order vs reveal order:** mean Spearman correlation per round, and how often the last committer is also the last revealer.
3. **Last revealer and the majority:** in contested rounds, is the last revealer in the majority more often than a random member of the same round would be?
4. **Pivotal rounds and withheld reveals,** counted directly.
5. **Leader predictability:** hit rates of public-data guesses (the previous leader of the same contract, the activator, the lowest address) against chance, and whether a rotation's new leader came from the previous committee (the reference code predicts so in 4 of 5 cases for five seats).

The tests run the page's JavaScript against a mocked RPC (including an oversized range that must be retried and two reveals listed out of order within a block), and run the analysis on synthetic files drawn from known models: it passes a fair file, flags a validator moved to the end of the reveal order half the time, and flags a last revealer that always matches the majority ([`tests/test_collected.py`](tests/test_collected.py)).

## 2. Question 1: what does revealing last give?

### 2.1 What the protocol allows

From the reference contracts (`ConsensusMain.sol`, `Transactions.sol`):

- `commitVote` stores a hash per seat; when the last seat commits, the round moves to *Revealing*. No reveal is accepted before that.
- `revealVote` recomputes `keccak256(abi.encodePacked(sender, voteType, nonce))` and rejects any reveal that does not match the stored hash. A validator's vote is fixed at commit time.
- The round is decided when the last reveal arrives.

So the last revealer learns the other votes before revealing, but the only choice left to it is **reveal or don't**. A copying strategy is impossible within a round. What remains is a withholding option, and it can matter only if the other seats have not already formed a majority.

### 2.2 How often the final reveal can matter

A seat is *pivotal* if the other seats' votes do not already contain a majority of the committee (3 of 5). If the reveal order is random, the chance that the round's final reveal is pivotal is the share of the round's seats that are pivotal. For a 3–2 round that is 3/5; for 4–1 or 5–0 it is zero.

The saved files give, for every five-seat round, the number of disagree votes and, separately, the number of timeout votes, but not the two jointly. Two exact bounds follow ([`reveal/model.py`](reveal/model.py)):

- **Lower bound:** treat every non-disagree seat as agree. Replacing an agree vote with a timeout never removes a majority from the other seats (checked over all 243 five-seat vote patterns), so this can only undercount.
- **Upper bound:** a pivotal seat needs at least two of the other four seats to be non-agree, so the round has at least two non-agree seats: two or more disagrees, two or more timeouts, or one of each in a contested round (17 such rounds on Bradbury). The union of the three is an upper bound.

| Network | Five-seat rounds | Final reveal can matter, lower | upper | Already decided before the final reveal |
|---|---:|---:|---:|---:|
| Bradbury | 4,945 | 25.8 rounds (0.52%) | 125 rounds (2.53%) | **≥ 97.5%** |
| Retired deployment | 21,627 | 204.6 (0.95%) | 1,600 (7.40%) | ≥ 92.6% |

([`data/pivotality.csv`](data/pivotality.csv)). The retired deployment disagreed more (2.1% of votes against 1.0%), so contested rounds and pivotal reveals were more common there. The position has value only in contested rounds, and contested rounds are rare on Bradbury.

### 2.3 Is the lever used?

The lever is to commit and then not reveal. On Bradbury **8 of 25,000** committed votes were never revealed, by 7 different validators (full-history), and the docs attach a 1% slash and a strike to a missed reveal. If those 8 fell at random, the expected number in a round where the reveal could have mattered is at most 0.2. On the retired deployment the rate was 1.1% (1,460 of 132,954), in a period with many failing transactions. Round-level data would say exactly where each missing reveal fell; that is collector test 4.

### 2.4 Does anyone hold the late position systematically?

Reveal order is not in the saved data, but **commit** order is, and the reveal phase is short (median 5 blocks from the last commit to the last reveal, 90th percentile 9: consensus-timing), so a validator that is habitually slow to commit is the natural candidate to reveal last as well. Whether it does is collector test 2.

Commit order is strongly habitual ([`data/commit_lastness_ranked.csv`](data/commit_lastness_ranked.csv), ranks C01 to C46 by how often a validator was alone last):

![Commit order is habitual](charts/commit_lastness.png)

- With ties removed, the even share of "alone last" is 16.6%. The ten most-often-last validators were alone last in 39.5% to 74.1% of their 247 to 371 rounds; the ten least-often-last in 0.6% to 5.7%. Every one of the 20 is different from even after Holm correction over all 46.
- The pattern is by group: the 11 developer-run validators were alone last in 5.1% of their rounds and first in 32.5%; the 35 independent validators were last in 29.6% and first in 4.0%. In mixed committees the last committer was independent in 3,070 of 3,094 rounds (consensus-timing). That points to infrastructure (location, model, node settings), not tactics.
- The leader was alone last in 7.7% of rounds, below even, which fits a leader that already has the result.

### 2.5 Is lateness linked to the majority, or to fewer penalties?

- **Majority:** no sign of the pattern a strategic late revealer would leave. Lateness goes with dissent, which is the minority side most of the time: dissenters commit later than agreers in the same rounds (mean position 0.587 against 0.462, permutation p = 0.0005), and a lone dissenter is the last to commit in 22 of 54 rounds, twice chance ([speed-vs-dissent](../speed-vs-dissent/)). A validator that waited to see the others and then joined them would show the reverse. With sealed votes it cannot do that anyway.
- **Penalties:** the habitually late are not penalised more. The ten most-often-last validators have **0** idleness strikes between them; the ten least-often-last have **14**, most of them in the network's first epochs. Their timeout votes are about equal (41 against 42), and one of the late ten has most of them (31). Across the 20, the share of rounds alone last correlates negatively with strikes (Spearman −0.65) and weakly with timeout excess (−0.35, p = 0.12). These 20 are the extremes of 46, so the correlations are descriptive only.

**Answer to question 1.** Somebody does reveal last in every round, and on Bradbury commit lateness is concentrated in a set of independent validators. But the position carries no vote-changing power, decides nothing in at least 97.5% of rounds, goes with dissent rather than the majority, and is not associated with more penalties. Under random order, no single validator could expect more than a few pivotal last reveals over the whole history.

## 3. Question 2: can the leader or committee be predicted?

### 3.1 From public data, before activation: no

The cited tests are clear. Leaders are uniform among committee members (X² = 47.5, df 47, p = 0.50 over 2,587 first leaders; a stake-weighted leader fits 85 log-likelihood units worse), activators are uniform (p = 0.36 over 2,506 activations), and committee seats follow √stake exactly ([jury-fairness](../jury-fairness/)). A uniform draw from a fresh VRF output cannot be predicted from public data. Collector test 5 adds three simple public-data guesses as a check; on synthetic fair data they hit at chance (about 20%), as they should.

### 3.2 Who can know it early, and when

![What is knowable at each step](charts/knowledge_timeline.png)

The randomness design (docs, *Protocol Randomness*, v0.6) and the reference contracts give this timeline:

| Step | What becomes known | To whom |
|---|---|---|
| Submission | The activator, from the contract's seed and the transaction's queue slot | everyone |
| Activator computes its ECVRF proof | The new seed, and so the committee and first leader | **the activator only** |
| Activation | Committee and leader | everyone |
| Activation | Who would lead after a rotation (the seed and the inputs are pinned at activation) | **everyone** who reads the chain, under the reference code |
| Proposal | The leader's result | everyone |
| Commits | That each seat has voted, not how | everyone |
| Reveals | Each vote | everyone, one reveal at a time |

Two things follow, stated here at a high level:

1. **The activator's look-ahead.** The ECVRF output is unique, so the activator cannot grind. The docs are explicit that its remaining choice is to publish or withhold, with withholding handled as a liveness failure. A withheld activation is re-done by a replacement, whose proof gives a fresh draw, so withholding is a re-roll that costs a strike. Bradbury had 3 transactions with a replaced activator in 4,988, consistent with ordinary failures.
2. **The rotation successor is public in advance.** Under the reference code, a rotation draws the new leader from the transaction's pinned seed and other values fixed at activation, so anyone can compute who leads if the current leader times out. Bradbury saw 80 leader timeouts and 38 rotations. Whether the deployed v0.6 contracts behave the same is not verified here; collector test 5 checks one testable consequence (a successor from the previous committee in about 4 of 5 rotations).

Neither is an observed problem. Both are places where one party knows a draw before it matters, which is worth closing before mainnet stakes are real. Specific suggestions are in section 6 and, in more detail, will go to the team privately.

## 4. Practical implications

- **For validators.** Revealing last is not an advantage to chase and not a fault. It is mostly a matter of infrastructure. What costs money is not revealing at all (a 1% slash), so a node should keep its salt and its pending reveals across restarts, as the v0.6 node now does.
- **For the protocol.** Commit-reveal is doing its job on Bradbury: the late position cannot copy, rarely decides anything, and is not used to withhold. The information edge that remains is at the start of a round (activation and rotation), not at the end.
- **For anyone monitoring the network.** Three cheap public signals would show if this changes: unrevealed votes per validator, activator replacements per validator, and how often rotations land on the same validator. All three come from events the collector already reads.

## 5. Control: studionet

Studionet is GenLayer's hosted simulator: one process runs every validator, and each receipt carries microsecond timestamps for each validator's execution. It is not a validator network, so it cannot stand in for Bradbury; it is used to check the method and to show a design that behaves very differently. Coverage: **133 receipts** from transactions this kit's own studies sent (of 922 listed in [`data/studionet_hashes.txt`](data/studionet_hashes.txt); the API answered one request every few seconds and the fetch was stopped at the time limit), 119 single-round receipts with at least three timed seats, 20 validators running 9 model configurations ([`data/studionet_last_finisher.csv`](data/studionet_last_finisher.csv)).

![Studionet control](charts/studionet_control.png)

| Check | Result |
|---|---|
| Is any validator systematically the last to finish? | No: X² = 18.9, df 19, p = 0.46 over 119 rounds. With about 25 seats per validator the test can only see large differences; it is a check that the method does not invent a late validator, not a power test (the synthetic tests in section 1.1 do that) |
| What happens to the slowest seat? | **Studionet stops waiting for it.** Once a quorum is reached the remaining seat is recorded as idle (`VALIDATOR_QUORUM_REACHED`). The idle seat was the slowest timed seat in 22 of 23 cases. On Bradbury every seat must commit and reveal; there is no early stop |
| Does the seat index in the timestamps match the receipt's validator list? | Yes in 113 of 114 receipts with an idle seat, which is what lets the analysis attribute timings to validators |
| Is the leader predictable? | **Completely, on studionet:** the leader was the activator in 131 of 131 receipts, always at index 0, and the random seed is zero. On Bradbury neither holds: leaders are uniform within the committee (section 3.1). Studionet is a simulator and makes no claim otherwise; the contrast shows what the Bradbury test would see if leader choice were predictable |
| Are commitments freshly salted? | **Not on studionet.** 88 commitment hashes recur across transactions, each time for the same validator casting the same vote, so the simulator's commitments hide nothing from someone who has seen that validator vote before. Harmless in a simulator whose receipts publish the votes anyway, but it is exactly the property recommendation 5 asks real signers to guarantee |

## 6. Recommendations for mainnet

1. **Decide a round on the revealed votes when the reveal window closes,** and treat a missing reveal as a forfeited seat. Then withholding can only cost the withholder, never change a result.
2. **Remove the activator's private look-ahead** or make it worthless: mix in entropy the activator cannot know when it computes its proof (for example a block hash from after its activation transaction), or keep a replacement activator on a selection the withholder could not have changed.
3. **Draw a rotation successor from randomness that does not exist until the rotation,** so it cannot be computed while the current leader still has time to act.
4. **Publish three monitoring counters per validator:** unrevealed votes, activator withholds, and rotations received. They are cheap, public and make any future abuse of timing visible.
5. **Tell custom signers to use a cryptographically random nonce.** With five vote codes, a commitment with a guessable nonce can be opened by trying them; the contract cannot check nonce quality.
6. **Document the reveal rules,** including what happens to a round with a missing reveal, in the protocol pages next to the commit-reveal description.
7. **Run the collector once** and publish who reveals last. If reveal order mirrors commit order, as expected, the answer will be "independent validators, for infrastructure reasons", and it will close the question with data.

## 7. Limits

- **Reveal order on Bradbury is not measured here.** Everything about it is either a bound that holds for any order (section 2.2) or a test that waits for the collector's file. The bounds assume nothing about order except where stated ("if the order is random").
- The pivotality bounds use five-seat rounds only (appeal rounds are larger and rare: 33 on Bradbury).
- The contract reading comes from the reference contracts in genlayer-studio and the v0.6 docs, not from the deployed bytecode. The commit-hash format, the "reveal only after all commit" rule and the rotation rule should be confirmed by the team for the deployed version.
- Vote codes follow this repository's empirical reading (1 and 2 agree, 3 timeout, 4 disagree; full-history).
- The lastness-penalty comparison covers the 20 validators whose figures consensus-timing saved, chosen as the extremes; it is descriptive.
- Bradbury is a testnet in its second week with test tokens; behaviour under real stakes may differ.

## 8. Reproduce

```bash
cd research/reveal-timing
pip install -r requirements.txt
./run_all.sh            # analysis, charts, tests (under a minute, no network)
```

Optional, with network: refresh the studionet control with `python3 scripts/fetch_studionet.py data/studionet_hashes.txt data/studionet_rounds.jsonl.gz`, and add Bradbury round-level data by running `collector/index.html` in a browser and saving its file into `data/collected/`.

Files: [`data/summary.json`](data/summary.json) (every figure in this README), [`data/pivotality.csv`](data/pivotality.csv), [`data/commit_lastness_ranked.csv`](data/commit_lastness_ranked.csv), [`data/studionet_last_finisher.csv`](data/studionet_last_finisher.csv), [`data/studionet_rounds.jsonl.gz`](data/studionet_rounds.jsonl.gz) (the trimmed receipts); charts drawn by [`reveal/charts.py`](reveal/charts.py) from those files only.

## Verified and not verified

| Claim | Status |
|---|---|
| Pivotality bounds | Verified: exact arithmetic on saved counts; both bound arguments checked over all 243 vote patterns in the tests |
| 8 unrevealed of 25,000; commit-lastness figures; leader uniformity | Verified against the saved files; measured by the cited studies |
| Lastness vs penalties | Verified join of saved files; descriptive (extremes only) |
| Votes sealed by `keccak256(sender, voteType, nonce)`; reveals only after all commits | Read in the reference contracts; **not verified** against deployed bytecode |
| Activator look-ahead and withholding | Stated in the v0.6 docs; mechanism read in reference code |
| Rotation successor computable after activation | Read in the reference code; **not verified** on chain (collector test 5) |
| Who reveals last on Bradbury | **Not measured**; collector ready and tested on synthetic data |
