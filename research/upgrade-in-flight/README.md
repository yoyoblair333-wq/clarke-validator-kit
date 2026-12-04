# Upgrade in flight: what happens to a GenLayer dispute that is mid-appeal when the network upgrades?

**The question: a transaction is accepted under version N, then appealed and re-executed after the network moves to N+1. Which version re-executes it, can the answer change, and did this ever happen on Bradbury? Answer: in the public code, the GenVM version is not stored with the transaction. It is chosen again at every run from three things: the contract's own header (runner hash and ABI major, fixed at deploy), a version schedule keyed by a timestamp the node sends, and whatever patch releases the node has installed. Studio sends the transaction's creation time, so an appeal in Studio re-runs on the same executor line as the original round. But public GenVM applies any newer patch of that line to every later run, old transactions included, so a behaviour-changing patch could reach an appeal. LLM models and the appeal window are read live, not pinned. In the saved Bradbury data, no on-chain upgrade or parameter change landed while Bradbury had transactions: 0 `Upgraded` events on Bradbury or Clarke, 0 facet changes after setup, and every `SetValidatorWeightParams` before the first transaction. The only implementation swaps on chain 4221 (blocks 762,887 and 788,583) hit the retired third deployment 14,655 and 40,351 blocks after its last transaction. What Bradbury did go through is a node release on its first day: the v0.6.0 and v0.6.1 changelogs were added to the docs about 30 minutes and about 3 hours after its first transaction, and both ship the same GenVM.**

![Consensus deployments and change events on chain 4221](charts/timeline.png)

Date: December 4, 2026 (UTC). Network data: chain 4221 scans this kit saved earlier (to block 807,454); no new transactions or RPC reads were made. Code: GenVM `v0.3.0-rc7` (`b84d5b83`), genlayer-studio `c9407295`, genlayer-docs `264e880c`. State table: [`STATE_TABLE.md`](STATE_TABLE.md) (9 upgrade kinds × 5 phases, 45 cells). Sources: 40 excerpts in [`data/sources/code/`](data/sources/code/), hashed in [`MANIFEST.json`](MANIFEST.json). Checker: [`verify.py`](verify.py). Tests: [`tests/`](tests/) (19, offline). Author: 3books / ForeignRiches Capital, Clarke validator operator.

## Key numbers

| What | Number | Source |
|---|---:|---|
| Cells in the state table / with a code or docs citation | 45 / 45 | [`data/state_table.csv`](data/state_table.csv) |
| ...cells where part of the answer is "not determinable from public code" | 8 | same |
| Execution-version fields in the published consensus `Transaction` struct / in Studio's `Receipt` | 0 / 0 | C1, S6 |
| `Upgraded` events after creation on Bradbury or Clarke proxies | **0** | [upgrade-keys](../upgrade-keys/) |
| ...on all 30 proxies of chain 4221 (2 transactions, retired d3 only) | 3 | same |
| Blocks from d3's last consensus event (748,232) to its first / second upgrade | 14,655 / 40,351 | full-history + upgrade-keys |
| `FacetSet` events after setup, 17 staking contracts | 0 | upgrade-keys |
| `SetValidatorWeightParams` before the first transaction (d3, Bradbury; Clarke has none) | all | [full-history](../full-history/) |
| Bradbury transactions / finalized / cancelled / still open at scan head | 4,988 / 4,982 / 1 / 5 | full-history |
| Bradbury appeals / overturned | 33 / 0 | full-history |
| d3 transactions / finalized / cancelled / left with neither event | 55,452 / 50,883 / 4,568 / **1** | full-history |
| Node v0.6.0 changelog added to docs, minutes after Bradbury's first transaction (first-transaction time has minute precision) | 30 | docs git log, full-history |

## In plain language

GenLayer has several things that can be upgraded, and they behave differently when a transaction is half-way through its life:

- **The contract's runtime (runner) never changes under it.** A contract names its runner by exact content hash in its first line, and GenVM refuses `:latest` outside debug mode (G8). The ABI major is read from the contract's own first line or package (G1), written once at deploy and checked on every load (G6).
- **The GenVM executor is picked per run, not stored per transaction.** The run request carries a timestamp, and the manager picks the newest executor of the contract's major that was "available after" that time (G2, G3, G4). Today's nodes ship several executor lines side by side and pick one by a fork schedule (D6). If the node sends the transaction's own time, as Studio does (S1, S2), an appeal re-runs on the same line as the original round. Which time Bradbury's node sends is not public.
- **Patch releases are the exception.** Public GenVM always moves forward to the newest patch it has installed, whatever its date (G2, G5). A fix in a patch therefore reaches appeals and replays of old transactions.
- **Models and LLM settings are never pinned.** They are each validator's local config (G11). An appeal committee judges the original leader's recorded answer with its own current models (S5, G10). A model change between acceptance and appeal works like ordinary model diversity.
- **Time windows are read live.** In the published consensus contracts the appeal window is read from the Idleness contract at the moment of finalization, and the owner can change it at any time (C3, C4). Shortening it would close the window early for transactions already accepted.
- **A network "upgrade" on testnet has so far meant a new deployment.** The v0.6 node runs only on the v0.6 contracts, and a v0.5 node cannot serve them (D1). Transactions left on the old contracts move only while old-version validators keep running.

## How this differs from existing kit work

| Study | Its question | Overlap with this study |
|---|---|---|
| [upgrade-keys](../upgrade-keys/) | Who can swap the consensus and staking logic, and how often they did | **Material.** Its `upgrades.csv` and `facets.csv` are the whole on-chain upgrade record used here. New here: placing those events against transaction activity, and the code question of what a swap does to a transaction already stored |
| [glv-upgrade](../../tools/glv-upgrade/) | How an operator moves one node to a new release safely | Operator side only. It already waits for a quiet moment between rounds and epochs; this study does not duplicate that and adds only the version-straddling reasons (below) |
| [determinism-replay](../determinism-replay/) | Does deterministic code reproduce under one GenVM build? | None on data. That study held the version fixed; this one asks what happens when it changes. Its result (no contract-caused differences) is why a patch that changes behaviour would show up as disagreement |
| [appeal-window](../appeal-window/) | How long Bradbury's appeal window is in practice | Uses its fact that the window is a governance parameter; adds the code finding that the window is read live at finalization |
| [docs-vs-code](../docs-vs-code/) | Where the docs and shipped software disagree | Shares its limit: node v0.6 ships GenVM `v0.6.0-rc17`, which has no public source |
| [chain-census](../chain-census/), [full-history](../full-history/) | Which deployments exist; every consensus event | Their saved counts are the transaction side of the timeline; nothing re-scanned |

What is new: the version-straddling state table, the reading of GenVM's executor selection (timestamp gate plus unconditional patch walk), the list of what a transaction carries versus reads live, and the check of upgrade events against in-flight transactions.

## 1. Method

1. **Code.** I cloned GenVM, genlayer-studio and genlayer-docs at the commits above and read how an execution is matched to a version: contract parsing, the manager's version resolution, the run request, Studio's host, Studio's consensus loop, and the Solidity consensus contracts Studio publishes in `hardhat/contracts/v2_contracts/`. The node itself (genlayer-node) and the consensus contracts as deployed on Bradbury are not public, so they appear only through their docs.
2. **Citations.** Every claim about GenLayer behaviour in the table names an excerpt id. [`data/citations.json`](data/citations.json) gives, for each id, the repo, commit, file, an anchor line and the exact phrases the claim rests on. [`scripts/fetch_sources.py`](scripts/fetch_sources.py) finds the anchor, saves the lines around it with their line numbers to `data/sources/code/<id>.txt`, refuses if a phrase is missing, and records the SHA-256 of the excerpt and of the whole source file.
3. **Table.** Nine kinds of upgrade (rows) against five phases of a transaction: pending, first round, accepted inside the appeal window, appeal in progress, finalized and later replayed. Each cell says what happens and on what basis: `code`, `docs`, `inference` (follows from cited facts) or `unknown` (not determinable from public code).
4. **Chain data.** No new reads. I copied five saved kit files into [`data/sources/kit/`](data/sources/kit/) and placed every on-chain change event they hold (`Upgraded`, `FacetSet`, `SetValidatorWeightParams`) against each deployment's first and last consensus event. [`scripts/build.py`](scripts/build.py) produces [`data/numbers.json`](data/numbers.json), [`data/timeline.json`](data/timeline.json), the chart and `STATE_TABLE.md`.
5. **Release dates.** Node release dates are not on chain. I use the date each changelog file was first committed to genlayer-docs, which is a docs date, not the moment operators upgraded.

## 2. Findings

### Q1. Which version re-executes an appealed transaction?

**Not pinned in any transaction record; re-derived at each run.**

- The published consensus `Transaction` struct stores sender, recipient, committee size, random seed, timestamps, read-state block range, receipt and rounds, and no version (C1). Studio's `Receipt` has no version field either (S6), although the GenVM manager reports the major and minor that ran (G12).
- The executor is resolved per run from `(major, timestamp)` (G3, G4). `get_version` takes the highest version of that major whose `available_after` is not later than the timestamp (G2).
- Studio passes the transaction's `created_at` as that timestamp for every execution (S1, S2), so in Studio the leader, the validators and a later appeal committee all resolve the same line. Studio also hard-codes `major: 0` with a `FIXME` (S2).
- Current nodes keep several executor lines installed and choose one by a fork schedule computed from the deployment's genesis (D6); Clarke, a separate deployment on the same chain, is documented as running GenVM v0.4 (D9). Nodes keep each line precompiled because replay uses it (D7). That design only makes sense if history is replayed on the line it first ran on, so the schedule is most likely keyed by something fixed per transaction. Which key node v0.6 uses (creation time, activation block or current time) is **not determinable from public code**: the node and GenVM `v0.6.0-rc17` are not public (D3).
- **The exception: patches.** After choosing the version, `get_version` steps to `patch + 1`, `+ 2`, ... as long as that version is in the manifest, without checking `available_after` (G2). The manifest comment says so: "new major.minor.* versions will override older ones" (G5). Any patch installed on a node therefore runs every later execution of that line, including appeals and replays of transactions that first ran on the older patch.

### Q2. Can re-execution under a new version give a different result, and how would appeal treat it?

- **Deterministic part.** Only if the executor differs, which by Q1 means a new patch, or a node whose schedule key gives a different line. An appeal validator re-runs the contract with the original leader's recorded non-deterministic outputs (G10) and compares results. A changed deterministic result would read as disagreement with the leader, the same signal as a dishonest leader. In Studio a validator appeal re-checks the original leader receipt (S5). v0.6 nodes also re-run past executions as tribunal jurors (D5), which raises the same version question for tribunals.
- **Non-deterministic part (LLM and web).** These are never re-generated for the leader: validators check the leader's recorded output. For prompt templates the agree/disagree decision is made inside the node's LLM Lua script with the validator's own model (G11). So a model or provider change between acceptance and appeal changes who judges, not what is judged.
- **Missing pieces fail loudly, not silently.** A contract whose runner is absent from the active manifest is refused (G7), and a contract whose major the running GenVM does not support fails at load (G6, G13). An upgraded node that dropped an old runner would fail the run, which in consensus is a timeout or error vote, not a wrong answer.
- On Bradbury none of this can be observed in the saved data: no on-chain upgrade overlapped Bradbury's activity, and its 33 appeals overturned nothing.

### Q3. What does a pending transaction carry, and what is read live?

| Carried with the transaction | Read live when used |
|---|---|
| Initial committee size, random seed, timestamps (C1) | Phase timeouts and the appeal (accept) window (C3, C4); Studio's window from its environment (S3, S4) |
| Rotations left and appeal bond per round (C2) | Appeal committee size, from a contract-level table when the appeal round is created (C5, C6) |
| Read-state block range (C1); v0.6 runs a replacement leader "at the validators' block" (D4) | LLM provider, model and greybox script on each validator (G11) |
| Fees, from v0.6 "pinned at activation" (D2) | GenVM patch level (G2) |
| Runner hash and ABI major, with the contract, not the transaction (G6, G8) | GenVM line: by timestamp in public code; key not public for node v0.6 (G4, D6) |

In the published version the minimum appeal bond is a stub that returns 0 (C8) and the sender's max-rotations argument is ignored (C9). Bradbury runs v0.6 contracts that may differ; their source is not public.

### Q4. Were there upgrades on Bradbury while transactions were pending or in appeal?

**Not on chain, as far as the saved data shows.**

- **Implementation swaps.** 3 `Upgraded` events after creation on chain 4221, in 2 transactions, both on retired d3 proxies, at blocks 762,887 and 788,583. d3's last consensus event was at block 748,232, so both came 14,655 and 40,351 blocks after it. At that point d3 had 55,452 transactions: 50,883 finalized and 4,568 cancelled, which leaves 1 with neither event, assuming the two categories do not overlap. That one transaction was stranded on the old deployment before the swaps, not by them.
- **Facets.** 0 `FacetSet` events after setup on all 17 staking contracts.
- **Parameters.** `SetValidatorWeightParams` was emitted at block 48,380 on d3 (first transaction 48,833) and at 695,044 on Bradbury (first transaction 705,773). Clarke's two (714,456 and 714,804) came on a deployment with 0 transactions. The saved scans did not include the Idleness `TimeoutsSet` event, so timeout changes are **not determinable from saved data**.
- **Node releases.** Bradbury's first consensus event was at 2026-11-25 12:18 UTC. The v0.6.0 changelog (Phase 3 contracts, GenVM `v0.6.0-rc17`) was added to the docs at 12:47:36 UTC, and the v0.6.1 changelog, which opens with "Upgrade now", at 15:25 UTC. Validators therefore moved from v0.6.0 to v0.6.1 while Bradbury was running. Both releases list the same GenVM, so by Q1 no transaction's executor should have changed. Per-transaction timing of individual operators' upgrades is not on chain.
- **Deployments.** Eight consensus contracts on chain 4221 ran transactions, with mostly short, non-overlapping lives (chart, top). The census counts events, not transactions: d3's event gap is 9,764, but its per-transaction count leaves 1 open. Only d3 and Bradbury have per-transaction counts in the kit. The other six gaps (0 to 8 events) are not stranded-transaction counts.

### Q5. What this means for operators

Use [glv-upgrade](../../tools/glv-upgrade/) for the mechanics. It already stages the release while the node runs, waits until the node is not busy in a round and the epoch boundary is not near, and rolls back on failure. This study adds four points:

1. **Treat a GenVM patch inside a node release as network-wide.** Because a patch applies to every later run, including appeals of older transactions (G2), a committee split between patches can disagree on deterministic output. Move with the network's announced schedule, not ahead of it. Check the GenVM version line of each release's changelog.
2. **Do not delete old executor lines or skip their precompile.** Replay uses them (D6, D7). glv-upgrade has a `--no-precompile` flag; use it only if you know replay is not needed.
3. **On a deployment change, check what is left on the old one.** The v0.6 node cannot serve v0.5 contracts (D1). If you sit on an old-deployment committee or appeal, an early switch makes you miss those slots.
4. **An LLM config change is safe in the consensus sense but not neutral.** Nothing pins your model, so a change mid-appeal is allowed. Your vote on appeals of older transactions will come from the new model.

## 3. Recommendations

**For GenLayer**

1. **Record the executor that ran in every receipt.** The manager already returns `version_major` and `version_minor` (G12). Storing them, plus the patch and runner hash, in the receipt and in `gen_getTransactionReceipt` would make every appeal and tribunal re-run checkable against the original.
2. **Decide the patch rule on purpose.** Either gate patches by `available_after` like minors, so an old transaction keeps its patch, or document that patches must not change deterministic results and test that each one reproduces history. The [determinism-replay](../determinism-replay/) harness could run that test.
3. **Publish which key node v0.6 sends for the fork schedule** (creation time, activation block or current time). It decides whether an appeal can straddle a GenVM line.
4. **Snapshot the appeal window per transaction, or announce changes before they apply.** It is read live at finalization (C3), so a change by the owner (C4) moves the deadline of transactions already accepted.
5. **Give a drain rule for deployment changes**: how long old-version validators should keep serving the old contracts, and what happens to transactions still open there. d3 left 1.

**For contract authors**

1. Pin the runner hash, as the docs examples do; never rely on `:latest`.
2. Avoid relying on a timestamp-sensitive or version-sensitive detail in deterministic code. The [determinism-replay](../determinism-replay/) clock-perturbation result shows which constructs that means.
3. If a decision matters, read its receipt after finalization rather than after acceptance. The appeal window length is a live parameter.

## Limits

- **The node is not public.** The consensus algorithm lives in the node (G9). Every statement about Bradbury's actual behaviour relies on the docs, not on code. The consensus contracts I read are the copies Studio publishes; I did not compare them with Bradbury's bytecode, which has no verified source.
- **GenVM `v0.6.0-rc17` is not public.** The executor-selection code I read is `v0.3.0-rc7`. The fork schedule (`chainforks`) described in the docs is not in that code, so it may have replaced the `available_after` rule, including the patch walk.
- **Release times are docs commit times.** When each operator upgraded is unknown.
- **No per-transaction chain timing.** The kit's saved scans hold counts and block ranges, not each transaction's blocks, so I cannot list transactions that were open at a given block, only show that no change event fell inside the active ranges.
- **Not scanned:** `TimeoutsSet`, fee-parameter events, and contract-level upgrades of intelligent contracts themselves (GenVM upgraders, G13).
- No studionet transactions were sent. A live test would need two GenVM versions on one network, which Studio does not offer.

## Reproduce

```
bash run_all.sh          # clones the 3 repos at the pinned commits, re-extracts excerpts, rebuilds, verifies, runs tests
python3 verify.py        # offline: excerpts, phrases, hashes, table, numbers
python3 -m pytest -q     # offline tests
```

`run_all.sh` needs git access to github.com. Everything else runs offline from the files in this folder.

## Verified and not verified

| Claim | Status |
|---|---|
| Every cited phrase is present in its saved excerpt, and every excerpt and kit file matches its SHA-256 in `MANIFEST.json` | verified by `verify.py` and tests |
| Excerpts match the pinned commits | verified at build time by `fetch_sources.py` (refuses on any missing phrase); `verify.py --online WORKDIR` re-checks |
| Every number in Key numbers and Q4 recomputed from the saved kit files | verified by `verify.py` (independent recomputation) |
| Executor selection by `(major, timestamp)` and the unconditional patch walk | verified in GenVM `v0.3.0-rc7` source; not verified for the GenVM the node ships |
| Studio re-runs appeals at the transaction's creation time | verified in Studio source |
| Appeal window and committee size read live | verified in Studio's published Solidity; not verified against Bradbury's deployed contracts |
| Which key node v0.6 uses for the fork schedule | **not determinable** |
| No on-chain upgrade overlapped Bradbury's activity | verified for `Upgraded`, `FacetSet` and `SetValidatorWeightParams` in the saved scans; timeouts not scanned |
| Validators upgraded v0.6.0 to v0.6.1 while Bradbury ran | inferred from docs dates, not observed |

If the GenLayer team sees an error, I will correct it: open an issue or message me on Telegram (@yoyofx333).
