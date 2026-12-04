# Auditing GenLayer as a research judge: every ethpq verdict so far

> **Note for the team that runs ethpq.org / pnp.fun.** This is a constructive, read-only methods review. No write transaction was sent to studionet, no submission or challenge was made, and no contributor is named: GitHub accounts and wallets appear only as pseudonyms (A01, W01, ...) in the derived tables, and the README reports patterns, not people. One weakness is described here only in general terms; the details are in a private note for the team. If any number or wording is wrong, open an issue or message me on Telegram (@yoyofx333) and I will correct it the same day.

**The question: when GenLayer Intelligent Contracts judge Ethereum post-quantum research for ethpq.org, are the verdicts consistent, explained, within policy, and hard to game? Answer, from all 110 public submissions across the 4 tracks (27 Nov to 4 Dec 2026): the judges are within policy and explain themselves. Every one of 90 verdicts matches the live contract state, every award follows the stated formula, and all 90 reasons are 282 to 2,398 characters long. Two design choices limit what the scores mean. First, the bands carry little signal at both ends. All 25 accepted research notes got exactly 300 points, although 16 of them had bands that would have paid more without the cap. And when several leaders proposed a verdict for the same submission in one transaction, their awards differed by a median of 300 points (13 transactions, with 2 accept/reject flips). Second, most consensus retries were not disagreements: 44 of the 64 leader rotations happened because the leader's model returned malformed JSON. The 20% citation split works as coded, but 1,641 of the 1,701 points it paid went to the same GitHub account that wrote the citing result. One account wrote 52 of the 90 judged submissions and holds 61% of all points. The data shows this pattern; it does not show wrongdoing.**

Date: 4 December 2026 (UTC); raw data fetched 23:04–23:13 UTC. Network: GenLayer Studio (`https://studio.genlayer.com/api`, chain 61999), read-only `gen_call` views only. Code: [`audit/`](audit/). Independent verifier: [`verify.py`](verify.py) (55 of 55 offline checks PASS, plus 1 more with `--full-cache`, [`data/verify_report.json`](data/verify_report.json)). Tests: [`tests/`](tests/) (19, offline). Hashes: [`MANIFEST.json`](MANIFEST.json). Author: 3books / ForeignRiches Capital, Clarke validator operator.

## Key numbers

Every number is in [`data/summary.json`](data/summary.json) and recomputed by [`verify.py`](verify.py), which shares no code with `audit/`. "Two ways" means verify.py derives it both from the evidence branch and from the live Studio read, or from two different raw sources.

| What | Number | Two ways? |
|---|---:|---|
| Public submissions (evidence-branch index entries), 4 tracks | **110** | index + per-entry reports |
| ... rejected by the Lean verifier before any judging | 15 | |
| ... registration transaction failed / expired before registration | 4 / 1 | |
| Judged by GenLayer (verdict on chain) | **90** | evidence = live (90 = 90) |
| Accepted by the judge | **80 / 90 = 88.9%** [80.7–93.9] | evidence = live |
| Formal (Lean-checked) accepted | 55 / 64 = 85.9% [75.4–92.4] | |
| Research notes (not machine-checked) accepted | 25 / 26 = 96.2% [81.1–99.3]; note vs formal Fisher p = 0.27 | |
| Verdicts whose evidence-branch record differs from the live contract | **0 of 90** | yes |
| Total points awarded (index) = sum of live `credited_points` | **33,399** | yes |
| Formal awards equal to 100 × (novelty + significance + reusability) | 55 / 55; none above 900 | |
| Accepted notes paid exactly 300 / notes whose bands sum to more than 3 (cap binding) | **25 / 25** and **16 / 25** | |
| Adjudications with at least one leader rotation | 24 / 92 (36 rotation rounds) | receipts |
| Rotation rounds caused by the leader's own output failing the contract's schema check | **18 of 36** (adjudicate), **26 of 28** (impact review) | receipts |
| Adjudications where several leaders proposed on the same input | 13; award spread median **300** points, max 600; accept/reject flipped in **2** | decoded from receipts |
| ... where validators rejected a proposal and the final award was lower / higher than the rejected one | 8 / 2 | |
| Final-round validator seats that disagreed (adjudicate) | 43 of 249 = 17.3% | |
| Undetermined adjudications / validator appeal rounds | 1 / 2 | |
| Median consensus time, adjudication without / with rotation | 38 s (n = 67) / 86 s (n = 23) | |
| Challenges filed / upheld / filed by the submitter's own wallet | 2 / 0 / 2 (challenge window: 300 s on all 4 tracks) | |
| 20% reserve on settled results (51 formal, 16 notes with 0 reserve) / paid to earlier proofs / returned to author | 5,280 / **1,701 (32%)** / 3,579 | |
| ... of the 1,701, paid to an earlier result by the **same** GitHub account | **1,641 (96.5%)** | |
| Distinct GitHub accounts / wallets | 12 / 17; no wallet shared by two accounts | |
| Most active account: judged submissions / share of all points / top two accounts | 52 / 90 (57.8%) / **61.4%** / 84.9% | yes |
| Most claims by one account within 24 hours (one-active-claim rule in force) | 35 | |
| CONTROL: rotation rounds or disagree votes on 379 deterministic transactions | **0 / 0** | yes |
| Deployed judge code hash equals a pinned source file | 4 / 4 tracks | yes |

Brackets are 95% Wilson intervals. Small n: verified-ethereum has 7 judged submissions and pq-evm-blueprints 3; per-track rates for those two are not informative.

## Claims (written as what is measured; checked by tests and verify.py)

These claims were written after one exploratory pass over the data and before the final analysis run, so they are not pre-registered in the strict sense. The thresholds are exact identities wherever the policy states one.

| # | Claim (what is measured) | Test / command | Pass threshold | Observed |
|---|---|---|---|---|
| C1 | Evidence-branch verdicts equal live contract state | `verify.py` "LIVE vs evidence: verdict mismatches"; `tests/test_audit.py::test_live_read_agrees_with_evidence_branch` | 0 mismatches | 0 of 90 PASS |
| C2 | Every award follows the contract formula (formal = 100 × band sum ≤ 900; note = 300 if accepted; reject = 0) | `test_policy_caps_hold_on_every_verdict`; verify.py | 90 of 90 | 90 of 90 PASS |
| C3 | Research-note bands do not affect points | count of distinct note awards | 1 distinct value | 1 (all 300) PASS |
| C4 | The funnel is complete (every entry is invalid, failed, expired or judged) | `test_funnel_adds_up` | exact sum | 15+4+1+90 = 110 PASS |
| C5 | Leader schema failures are a measurable share of rotations | verify.py "leader-error rounds" | reported, no threshold | 44 of 64 rotation rounds |
| C6 | Deterministic transactions show no consensus disagreement (control) | `test_controls_show_no_effect`; verify.py CONTROL rows | 0 rotations, 0 disagree votes | 0 / 0 on 379 PASS |
| C7 | The citation reserve is conserved (paid + returned = reserve) | `test_citation_split_conserves_reserve` | exact | 1,701 + 3,579 = 5,280 PASS |
| C8 | The deployed code is the source analysed here | verify.py "deployed codeHash found" | 4 of 4 | 4 of 4 PASS |
| C9 | The two comparator designs differ in validator-rejection rate | Fisher exact on adjudicate-r0, verify.py | p < 0.05 to claim a difference | p = 0.77: **no difference shown** |
| C10 | Derived files and README contain no contributor IDs or wallets, and no secrets | `python3 -m audit.leakscan`, `test_leak_scan_clean` | 0 findings | CLEAN PASS |

## In plain language

ethpq.org (run on pnp.fun) asks researchers to open a GitHub pull request with a Lean proof or a written research note. Lean proofs are machine-checked first. Then a GenLayer Intelligent Contract, one per track, asks an AI model (the *leader*) for a verdict: accept or reject, three merit scores from 0 to 3 (novelty, significance, reusability), a written reason, and the IDs of the records it relied on. Other validators check that verdict. Points are 100 × the sum of the three scores for a formal result (so 300 to 900), and a flat cap of 300 for a note. Formal results hold back 20% for the earlier proofs they actually use.

I collected every public submission and every receipt the tracks have published, read the four contracts' live state, and asked a methods reviewer's questions. Does the judge follow its own rules? Yes, exactly. Do its scores mean the same thing every time? Less so. When the network let several models propose a verdict for the same submission, their awards differed by 300 points at the median. Do validators really disagree, or does the pipeline stumble? Mostly it stumbles: most retries happened because the model returned JSON the contract would not accept. And is the system being gamed? I found no sign of sock puppets: no wallet is shared, and only one account was younger than 60 days. Activity is very concentrated, though, and nearly all "citation" credit stays with the citing author. That is points-neutral under the contract, so it is a reporting issue, not an exploit.

## How this differs from existing kit work

I searched every README in `research/`, `tools/`, `integrations/` and `contracts/` for ethpq, pnp.fun, MuncleUscles, Open Mathematics and "research points". There are no hits outside this folder. **No kit study looks at this system.**

| Kit study | What it measures | What this audit adds |
|---|---|---|
| [jury-vs-single](../jury-vs-single/) | Jury vs one model on 88 gold-labelled legal items, on a contract the author deployed | A production judge nobody here controls, with no gold labels. I measure policy compliance, leader-to-leader spread on the same input, and why rounds rotate |
| [judge-bias-replication](../judge-bias-replication/) | Whether order/padding/authority framing moves verdicts | Not a manipulation test. Here: real submissions, score bands, points and citations |
| [comparator-greyboxing](../comparator-greyboxing/), [equivalence-benchmark](../equivalence-benchmark/) | Which equivalence principle is fast and stable on synthetic jobs | A natural comparison of two comparators in production (exact band match vs "defensible" audit). The result is no measurable difference in rejection rate, confounded by track |
| [consensus-verified-research](../consensus-verified-research/) | Validators re-check this kit's own numbers | The reverse direction: an outside research-credit system, audited from its receipts |
| [validator-accuracy](../validator-accuracy/), [speed-vs-dissent](../speed-vs-dissent/), [appeal-economics](../appeal-economics/) | Vote splits, dissent timing, appeal payouts on Bradbury | Vote splits only as context. The rotation causes (leader schema errors) are new here |
| [receipts-atlas](../receipts-atlas/) (in progress) | Normalised seat/round tables over the kit's receipts | Its receipt-shape knowledge was read; no code is shared. This study decodes leader proposals from `result` calldata to obtain same-input replicates |

## 1. Data

All raw inputs are in [`data/raw/`](data/raw/), with one SHA-256 per file in [`MANIFEST.json`](MANIFEST.json) and the fetch URL, time, status and full-body SHA-256 of every request in [`data/raw/fetch_log.json`](data/raw/fetch_log.json).

| Source | What | Shipped as |
|---|---|---|
| `raw.githubusercontent.com/MuncleUscles/<track>/evidence/index.json` (4) | every submission, status, points | byte-for-byte, `data/raw/index/` |
| `.../evidence/reports/<id>.json` (110) | claim, record, verdict, impact review, **full transaction receipts** | trimmed (see below), `data/raw/reports/` |
| `.../main/.open-math/{open-policy,open-deployment,open}.json` (12) | objective, policy version, contract address, code hash, 300 s window | byte-for-byte, `data/raw/policy/` |
| `pnp.fun` git: `contracts/research_v5.py` at the 4 deployed protocol commits, `scripts/initiative-pages.mjs` (the ethpq page text) | judge prompts and comparators | byte-for-byte, `data/raw/src/` |
| Studio `gen_call` views on the 4 judge contracts: `get_config`, `get_problem`, `count_contributions`, `list_contributions`, `get`, `get_impact` (186 reads) | live state | `data/raw/rpc/snapshot.json.gz` |

The four judge contracts are `0xEC885d…9E58` (post-quantum-signatures), `0x62Ac11…3760` (keccak-proving), `0xB02525…9CC1` (verified-ethereum) and `0x7529Ac…81C4` (pq-evm-blueprints). Their deployed `codeHash` values match the pinned sources (C8). PQ signatures runs source `8b4143a0…`; keccak-proving and verified-ethereum run `3909a5cb…`; blueprints runs `3545d3c3…`.

**Trimming.** The 110 reports total about 150 MB because each receipt repeats its calldata as an integer array and carries fee bookkeeping. [`audit/materialize.py`](audit/materialize.py) ships a deterministic projection of each report. It keeps every top-level field except the duplicated `evidenceJSON`/`attestation`, and for each transaction it keeps the hash, method, consensus outcome, rotation and appeal fields, timestamps, and per-round seats (mode, vote, execution result, processing time). The leader's `result` calldata, which holds the proposed verdict, is also kept. `python3 verify.py --full-cache DIR` re-reads the full fetched bodies and checks that records, impact reviews, statuses and every transaction outcome are unchanged (110 of 110 at collection time).

**Not reachable.** `ethpq.org` itself was refused by this host's egress policy, so the page text is pinned from its generator, `scripts/initiative-pages.mjs` at commit `e48e360`. The GitHub REST API returned 403 to the unauthenticated PR-list requests, so merge status comes from the reports (`merge` transaction and `mergeCommit`), not from the PR API. One live record (keccak-proving `pr-47-…`, status `submitted`) was still in flight and is not in the evidence index. It is reported, not analysed.

## 2. Method

[`audit/extract.py`](audit/extract.py) builds one row per submission ([`data/submissions.json`](data/submissions.json)) and one row per consensus round ([`data/rounds.csv`](data/rounds.csv), 606 rounds). GitHub IDs and wallets are replaced by pseudonyms numbered by first claim time. [`audit/calldata.py`](audit/calldata.py) decodes GenVM return calldata. Decoding the leader's `result` in each round shows what each leader proposed, including proposals the validators rejected. A rotated leader whose output failed the contract's own `check_verdict` leaves an error string instead, for example `malformed adjudication`. [`audit/analyze.py`](audit/analyze.py) computes everything in `summary.json`.

- **Policy compliance:** recompute each award from its bands and the source formula (`merit_award`).
- **Consistency:**
  - Leader replicates: two or more successful leader proposals inside one adjudication transaction. That means the same input, the same prompt and a different leader and model, which gives a free inter-rater sample.
  - The comparator natural experiment. PQ signatures' validators re-run the prompt and require identical accept and bands (`return all(leader[k] == other[k] …)`). The other three tracks' validators audit the leader's proposal ("A different defensible score is compatible with approval").
  - Near-duplicate claims: TF-IDF cosine over claim and title, threshold 0.45. I chose the threshold after viewing the similarity distribution (the 95th percentile is 0.14), so it is descriptive, not a test.
- **Reasons:** length, citations of prior records, and keyword categories for rejections (regexes in `analyze.py`; a rough tool).
- **Receipts:** rotations, rotation causes (leader error vs validator rejection), final-round votes, appeals, monitoring timestamps (PENDING to final round end).
- **Citation split:** settled impact reviews, paid vs returned, and whether the upstream record has the same GitHub account as the downstream one.
- **Patterns (no names):** concentration, wallets per account, account age at claim, the most claims in 24 h, near-duplicates.
- **Statistics:** Wilson intervals, two-sided Fisher exact tests, and a 10,000-shuffle permutation test (seed 20261204). [`audit/stats.py`](audit/stats.py).

## 3. Results

### 3.1 Funnel and acceptance

| Track | Entries | Verifier-invalid | Reg. failed / expired | Judged | Accepted | Points |
|---|---:|---:|---:|---:|---:|---:|
| post-quantum-signatures | 67 | 8 | 0 / 1 | 58 | 51 | 19,129 |
| keccak-proving | 28 | 5 | 1 / 0 | 22 | 20 (1 later expired unmerged) | 10,310 |
| verified-ethereum | 11 | 1 | 3 / 0 | 7 | 6 | 2,460 |
| pq-evm-blueprints | 4 | 1 | 0 / 0 | 3 | 3 | 1,500 |
| **All** | **110** | **15** | **4 / 1** | **90** | **80** | **33,399** |

The Lean verifier is the stricter filter: 15 of 110 failed before the judge saw them (timeouts, kernel rejections, canonical-form or size limits). The judge rejected 10 of 90. By keyword, rejection reasons mention duplication or repackaging (4), a known or classical result (4), being outside the objective (2), vacuity (2) and claims beyond the proof (2); one reason can match several. 79 of 90 reasons cite at least one earlier record by its exact ID.

### 3.2 Points against the stated policy

All 55 accepted formal awards equal 100 × the band sum: 14 at 300, 2 at 400, 14 at 500, 18 at 600, 4 at 700, 1 at 800, 2 at 900. All 10 rejections carry 0 points. **All 25 accepted notes are worth exactly 300.** Their band sums range from 3 to 9, and 16 of 25 exceed 3, so the cap, not the judge's grading, sets every note award. A minimal accepted note (all bands 1) earns the same total as the minimal formal result. It is also paid in full immediately, while the formal result pays 240 up front and holds 60 in reserve.

The contract's merit prompt says "Novelty means incremental to this repository" and "Existing textbook results may earn modest integration credit, never discovery credit". These can pull in different directions. 17 of the 32 accepted formal results with novelty ≥ 2 use known-mathematics or formalization wording in their own reason (regex `KNOWN_WORDS`). This does not mean the 17 verdicts are wrong. Novelty relative to the repository can legitimately be high for a formalization. It means one number currently encodes two different ideas.

### 3.3 Consensus: why rounds rotate

| | Adjudicate | Impact review | Deterministic tx (control) |
|---|---:|---:|---:|
| Transactions | 92 | 68 | 379 |
| With ≥ 1 rotation | 24 | 14 | 0 |
| Rotation rounds | 36 | 28 | 0 |
| ... leader output failed the contract's schema check | **18** | **26** | 0 |
| ... leader succeeded but validators rejected the proposal | 18 rounds in 13 tx | 2 tx | 0 |
| Final-round disagree seats | 43 / 249 | 10 / 170 | 0 |
| Validator-appeal rounds | 2 | 0 | 0 |

Leader error messages: `malformed adjudication` 14, `invalid evidence references` 2, `explicit challenge finding and latest evidence reference required` 2, `malformed impact review` 26. A rotation caused by a schema failure took a median of 19.7 s. The 28 such rounds that have timestamps added 627 s in total. One adjudication ended UNDETERMINED (worker error string). The control behaves as it should: no deterministic transaction ever rotated or drew a disagree vote.

### 3.4 Same input, different leader

In 13 adjudications, two or more leaders produced a valid verdict for the same submission in the same transaction. The proposed awards were, in order: [800, 300], [400, 900, 300], [300, 300], [300, 300, 300, 300], [reject, 300], [600, 500], [600, reject], [600, 500, 300], [300, 300], [900, 500], [900, 500, 400], [800, 500], [400, 700]. The median spread is 300 points (max 600), and 2 of 13 flipped between accept and reject. Validators tended to reject the higher proposal: in 8 of 10 cases with a comparable rejected award, the accepted award was lower, and in 2 it was higher. This sample is small and selected, because it only includes transactions where the first leader failed. It is the only direct evidence here of how much an award depends on which validator leads.

### 3.5 The comparator natural experiment

| Comparator (tracks) | Initial adjudications | Validator rejected a proposal | Leader schema error | Formal accepted at the 300 minimum | Mean formal award |
|---|---:|---:|---:|---:|---:|
| Exact band match (PQ signatures) | 58 | 9 (15.5%) [8.4–26.9] | 8 | 10 / 27 (37%) | 478 |
| Audit "defensible" (other three) | 32 | 4 (12.5%) [5.0–28.1] | 6 | 4 / 28 (14%) | 546 |

Fisher p = 0.77 for rejections and 0.56 for schema errors; permutation p = 0.062 for a higher mean award under the audit comparator. **No difference is shown.** This is not a controlled comparison either, because comparator, track, objective, contributor mix and prompt version all change together. Requiring exact equality of four fields would plausibly push verdicts toward the most reproducible answer (all 1s). The higher share of 300-point formal awards on the exact-match track fits that idea, but this data cannot separate it from the track difference.

### 3.6 The 20% citation split

There are 67 settled impact reviews: 51 for formal results, holding 5,280 points in reserve, and 16 for notes with a zero reserve. 29 declared verified proof-body dependencies, and every one of those 29 received an allocation. Of the reserve, 1,701 points (32%) went to earlier results and 3,579 returned to the authors. **1,641 of the 1,701 points went to an earlier result by the same GitHub account.** The contract treats self-reuse the same as reuse across accounts. Unallocated reserve returns to the author anyway, so self-citation moves points between one person's own records and creates none. "Impact points" on the leaderboard therefore mostly measure an author building on their own work, not uptake by others. Notes have no reserve (0 points), so they never enter the split.

### 3.7 Gaming patterns (reported as patterns only)

- **Sock puppets: none indicated.** There are 12 accounts and 17 wallets. No wallet is used by two accounts, and at most 2 wallets belong to one account. Only one account was younger than 60 days at claim time (35 days; the rule is 30).
- **Concentration:** one account wrote 52 of 90 judged submissions and holds 61.4% of points. The top two hold 84.9%, and the Gini coefficient across accounts is 0.76. The one-active-claim rule limits parallelism, not throughput: adjudication takes minutes, and one account opened 35 claims within 24 hours.
- **Near-duplicates:** 6 of 4,005 judged pairs have cosine ≥ 0.45. 5 are same-author sequences, 3 of them linked by declared dependencies, and 5 pairs were both accepted. The one cross-author pair is a later note tightening an earlier note's bound, and the verdict reason says so. None of this shows duplicate payment. Mechanically, the exact-duplicate fences work on hashes. Semantic duplicates are left to the model, which sees only a bounded slice of earlier work.
- **Challenges:** there were 2 in total. Both were the submitter appealing their own rejection, and neither was upheld. The challenge window is 300 seconds on every track, so third-party review is effectively absent.

### 3.8 Ambiguities in the judge prompt and policy

1. The note cap makes the note bands decorative (3.2).
2. Novelty mixes "new to this repository" with "not a known result" (3.2).
3. The audit comparator records no scores of its own. Validators only say "supported", so agreement on the bands cannot be measured on three of four tracks.
4. Prior context is the last 50 credited records plus declared links, with each earlier claim truncated to 800 characters. PQ signatures already has 51 credited records.
5. **One weakness on the research-note path** (exact-hash fences plus a bounded semantic view of earlier notes) is described only generically here. Details went to the team in a private note. I did not test it live and found no historical instance of it.

## 4. Recommendations (each with a test the team can run)

| # | Change | Why (evidence above) | Test of success |
|---|---|---|---|
| R1 | Constrain the leader's output with a JSON schema in `exec_prompt`, or repair it deterministically before `check_verdict` (e.g. always insert `required_submission_reference`) | 44 of 64 rotations were schema failures | leader-error rounds per adjudication drop from 18/92 toward 0, and the median adjudication time with rotation falls toward 38 s |
| R2 | Grade notes, e.g. `round(300 × band_sum / 9, to 50)`, or require kernel-checkable claims above a lower note cap | 25/25 notes paid 300 whatever their bands | distinct note awards > 1; see the demo below |
| R3 | Split novelty into `discovery` (0–3) and `repository_novelty` (0–3), and add `known_result: bool`; cap awards when `known_result` is true | 17/32 high-novelty formal reasons use known-math wording | the share of `known_result` verdicts with discovery ≥ 2 is 0 by construction; disagreement on the new fields can be measured |
| R4 | Have audit validators return their own bands alongside `supported` (keep accepting within ±1 per band) | Agreement is unmeasurable on 3 tracks; the same-input spread has a median of 300 | the per-band validator–leader difference is reported per verdict; track its distribution weekly |
| R5 | Calibration set: freeze 10–15 settled verdicts (both accepts and rejects, notes and formal) and re-judge them weekly with `leader_only` on a shadow contract | Leader-to-leader spread is the main source of variance | the share of re-judged items within ±100 points of the frozen award; alert below a threshold |
| R6 | Worker-side similarity check against **all** credited records (shingles or embeddings), passing the top matches into `prior` with their IDs | 50-record window, 800-character claim view, hash-only fences | a planted rephrased duplicate in the calibration set is cited and rejected |
| R7 | Lengthen the challenge window for third-party challenges (e.g. 24–72 h before merge), or allow post-settlement corrections with an explicit trigger | 300 s window; 0 third-party challenges | non-submitter challenges > 0, and upheld rate reported |
| R8 | Show self-impact and cross-author impact separately on the leaderboard | 96.5% of paid impact is self-reuse | both columns are published |

### Offline demonstration of R2 against the historical verdicts

Applying `round(300 × (novelty + significance + reusability) / 9, to 50)` to the judge's own recorded bands for the 25 accepted notes gives 100 ×9, 150 ×9, 200 ×5, 250 ×1, 300 ×1. That is 5 distinct awards instead of 1, and 3,800 points instead of 7,500. No model is re-run; this re-uses the judge's own scores. Whether these bands are reliable enough to pay on is exactly what R4 and R5 would measure.

## 5. Uncertainty budget

| Number | n | Main sources of error / variance | How stated |
|---|---:|---|---|
| Acceptance 88.9% | 90 | small n per track (3 and 7 on two tracks); a policy change mid-period (PQ worker commits changed; contract code did not) | Wilson 95% CI 80.7–93.9 |
| Note acceptance 96.2% | 26 | small n | CI 81.1–99.3; vs formal Fisher p = 0.27 (no difference shown) |
| Rotation causes 44/64 | 64 rounds | leader errors are counted from the receipt's error string; a validator-side cause is inferred when the leader succeeded | exact counts; verified twice (extract and verify.py) |
| Same-input spread, median 300 | 13 tx | **small and selected** (only transactions where a first leader failed); LLM nondeterminism | full list printed in 3.4 |
| Comparator difference | 58 vs 32 | confounded by track; small n | Fisher p = 0.77; no claim made |
| Latency medians | 67 / 23 | Studio load at the time; monitoring timestamps from the node | medians only; no comparison across networks |
| Concentration and self-impact | 90 / 1,701 pts | snapshot of one week; ledgers keep moving | exact on the snapshot; re-run `reproduce.py --collect` for current |
| All numbers | — | studionet (chain 61999) is a hosted test network, not a mainnet with staked validators; validator models and counts may differ elsewhere | stated here |

There are no reruns of the judge (that would need write transactions). Variance across leaders comes only from the natural replicates in 3.4.

## 6. Limitations and strongest counter-argument

**The strongest objection a GenLayer engineer would make:** "This is a pilot. The award bands are explicitly 'bounded MVP point-award bands, not claims of objective scientific value', and research notes are capped on purpose so that unverified prose cannot earn more than the minimum formal result. A 300-point spread between leaders is the reason for having validators at all. Your own data shows validators rejecting the higher proposal 8 times out of 10. And most retries being schema errors means consensus is cheap to recover, not unreliable."

**My answer.** I agree with most of it, and the audit says so: every rule is followed, validators do pull awards down, and schema failures only cost time. Two points remain. (1) Points are the product, and the leaderboard ranks people by them. A 300-point spread on the same input and flat note awards mean the ranking partly reflects which leader was drawn and how many notes someone filed. R4 and R5 cost little and would let the team measure this instead of trusting it. (2) The cap stops notes earning *more* than 300, but it also makes notes pay *as much as* a verified proof while they skip the Lean check. With 96% of notes accepted, that is the one incentive I would change first (R2).

**Other limitations:**
- No gold labels: "consistency" is internal consistency, not correctness.
- The keyword categories for reasons are rough.
- The near-duplicate threshold was chosen after looking at the data.
- The comparator comparison is observational.
- PR merge status comes from the evidence reports, because the GitHub API was unavailable.
- The ethpq.org page was read through its generator source.

## 7. Reproduce

```bash
cd research/ethpq-judge-audit
python3 reproduce.py          # offline, ~5 s: extract -> analyze -> MANIFEST -> verify.py -> leak scan
./run_all.sh                  # same, then the 19 offline tests
python3 verify.py             # independent re-derivation only (55 checks; 56 with --full-cache DIR)
python3 reproduce.py --collect   # re-fetch everything read-only (≤ 25 req/min per host; ~10 min;
                                 # numbers will move with the live ledgers). Needs requests, Node 22+,
                                 # genlayer-js 2.0.0-rc.3 (GENLAYER_JS=<its dist dir>), NODE_USE_ENV_PROXY=1 behind a proxy
```

## 8. Verified vs not verified

| Verified (by code in this folder) | Not verified |
|---|---|
| 90 of 90 verdicts identical in the evidence branch and the live contract | Whether any verdict is *scientifically* right (no gold labels) |
| Award arithmetic and caps on every verdict | The judge models' identities (the receipts in these reports carry no token bills) |
| Deployed code hash equals the analysed source on 4 of 4 tracks | Anything about ethpq.org beyond its generator source text (the site was unreachable from this host) |
| Rotation causes, votes, appeals and timings from 606 decoded consensus rounds | PR states from the GitHub API (403); merge status taken from the reports instead |
| Trimmed reports keep the record, impact, status and every tx outcome of the full bodies (110/110, `--full-cache`) | The private-note weakness has not been exploited or tested live |
| No contributor identity in derived files; no secrets ([`data/leak_scan.json`](data/leak_scan.json)) | That the 12 accounts are 12 different people (the system cannot know this either, as ethpq.org states) |
