# glground: element checklists with code-verified quotes for yes/no Intelligent Contracts

> **Note for reviewers.** This is a pasteable GenVM library plus one pre-registered live measurement. It sent 68 transactions to studionet (GenLayer's hosted network, chain 61999) from one throw-away account, under a 70-transaction cap. Samples are small and every rate carries its n and 95% interval. If any number or wording is wrong, open an issue or message me on Telegram (@yoyofx333) and I will correct it the same day.

**The question: GenLayer consensus sometimes accepts a wrong yes/no answer when every seat makes the same mistake. If the contract author writes a short checklist of elements for the question, has the model say per element whether the source establishes it *and quote the passage*, verifies every quote in code against the hash-pinned source, and combines the elements in code, does the agreed answer get better? On the 51 items of the kit's frozen blind-spot set (17 LegalBench items that consensus had accepted wrongly, 34 matched items it had answered rightly): the element answer was right on 13 of 17 wrong-accepted items (76.5%, CI 52.7 to 90.4) and wrong on 2 of 34 right items (5.9%, CI 1.6 to 19.1). The net gain over the old accepted answers was +21.6 points (paired bootstrap CI +11.8 to +29.4). The fairer comparison is the same leader answering the whole question in the same transaction: element 45 of 51 correct vs whole 39 of 51. On W that is 13 vs 7, with 6 items fixed and 0 broken (McNemar p = 0.031); net gain over the whole answer +11.8 points (CI +2.0 to +21.6). 49 of 51 claimed "holds" elements carried a quote that code verified, and no quote was invented (0 of 51 not in source, CI 0 to 7.0%). The whole-versus-element mismatch flag did not meet its pre-registered bar: it caught 6 of 17 W items (35.3%, bar 50%) at 4 of 34 R (11.8%). On-chain results equal offline re-scoring on all 106 leader outputs.**

Date: 5 December 2026 (UTC). Network: studionet, `https://studio.genlayer.com/api`, chain 61999. Run window 01:42 to 02:17 UTC. Tooling: genlayer-py 0.19.2, genvm-lint (lint and validate pass), GenVM Python SDK v0.2.16 (the kit's `Depends` header). Portal type: Tooling. Library: [`glground.py`](glground.py). Contract: [`contracts/ground_probe.py`](contracts/ground_probe.py), deployed at `0x947A45b67871be591246BA0B93ec78B6497cB993`. Pre-registration: [`data/prereg.json`](data/prereg.json), written 01:42:16 UTC, 6 s before the first transaction (the deploy). Checklists: [`data/checklists.json`](data/checklists.json), committed 01:39:50 UTC (SHA-256 `1d8dc98b…ebfb07b`). Independent verifier: [`verify.py`](verify.py) (18 of 18 PASS). One command: [`reproduce.py`](reproduce.py). Hashes: [`MANIFEST.json`](MANIFEST.json). Author: 3books / ForeignRiches Capital, Clarke validator operator.

## Key numbers

Every figure is a field of [`data/summary.json`](data/summary.json) (last column). "Two ways" means [`verify.py`](verify.py) recounted it from the raw receipts. It shares no code with `gg/` or `glground.py`, and it has its own calldata decoder, quote normaliser and AND/OR evaluator.

| What | Number | Two ways? | Field |
|---|---:|---|---|
| Transactions (cap 70) / errors / decided `MAJORITY_AGREE` | 68 (1 deploy, 51 main, 6 shuffled, 10 repeat) / 0 / 67 of 67 | yes | `consensus` |
| Item set | 51 = 17 W + 34 R, frozen file SHA-256 `faab7384…c29944c` (matches its `.sha256`) | yes | `n` |
| **G1** W items where the element answer is correct | **13 / 17 (76.5%)**, CI 52.7 to 90.4 | yes | `G1.W_correct` |
| **G1** R items broken | **2 / 34 (5.9%)**, CI 1.6 to 19.1 | yes | `G1.R_broken` |
| **G1** net gain vs the old accepted answers (mean of per-item correct differences) | **+0.216**, paired stratified bootstrap CI +0.118 to +0.294 | yes (own bootstrap) | `G1.net_gain_vs_reference` |
| Same-transaction whole-question answer, correct: W / R / all | 7/17 (41.2%) / 32/34 / 39/51 (76.5%) | yes | `secondary_vs_whole` |
| Element answer, correct: W / R / all | 13/17 / 32/34 / **45/51 (88.2%)**, CI 76.6 to 94.5 | yes | `secondary_vs_whole` |
| Element vs whole on W: fixed / broken | 6 / 0, McNemar exact p = **0.031** | | `secondary_vs_whole.W` |
| Net gain vs whole (all 51) | **+0.118**, CI +0.020 to +0.216 | | `secondary_vs_whole.net_gain_vs_whole` |
| **G2** claimed "holds" carrying a code-verified quote | **49 / 51 (96.1%)**, CI 86.8 to 98.9 | yes | `G2.verified` |
| **G2** fabricated quotes (text not in the source) | **0 / 51**, CI 0 to 7.0%; all rounds and arms 0 / 62 | | `G2.fabricated_not_in_source` |
| ... the 2 unverified | both one-word quotes ("irrevocable", "perpetual") under the 12-character floor; this flipped 1 answer (an R item) to wrong | | `G2.codes`, `answers_changed_by_demotion` |
| **G3** whole-vs-element mismatch flag: W / R | **6/17 (35.3%)** / 4/34 (11.8%) | yes | `G3` |
| ... in flagged items, the wrong one was | the whole answer in 8 of 10, the element answer in 2 of 10 | | `G3.flag_precision_for_element_or_whole_wrong` |
| **G4** leader outputs (all rounds, all arms) whose on-chain quote checks, combined value and answer equal offline re-scoring | **106 / 106**, by `glground.py` and by `verify.py`'s separate implementation | yes | `G4` |
| CONTROL shuffled checklist (another question's checklist), same 18 items | accuracy **83.3% → 11.1%**, drop **72.2 pp** (Newcombe CI 40.9 to 85.7 pp) | yes | `controls.shuffled` |
| CONTROL noise floor: 3 items × 10 repeat transactions | **0 of 30** answers differ from the main run (CI 0 to 11.3%); whole answers also 0 of 30 | yes | `controls.noise_floor` |
| Rotations in the main arm | 4 of 51 transactions took 2 rounds; 11 of 51 had at least one disagreeing validator | | `per_item_main` |
| Verifier / tests / leak scan / `genvm-lint check` | 18 of 18 PASS / 43 passed / PASS / PASS | | [`data/verify.json`](data/verify.json), [`data/leak_scan.json`](data/leak_scan.json) |

## Pre-registered claims and outcomes

Written to [`data/prereg.json`](data/prereg.json) before any transaction. It pins the SHA-256 of the library, the contract, the checklists, the plan and the runner. [`gg/live.py`](gg/live.py) refuses to send if any of them has changed, and `verify.py` re-checks them along with the order checklist commit, then pre-registration, then first transaction.

| # | Claim | Pass rule | Observed (n, 95% CI) | Verdict |
|---|---|---|---|---|
| G1 | Element-wise verdicts fix W without breaking R | ≥ 40% of W correct, ≤ 10% of R broken, net gain > 0 with the bootstrap CI excluding 0 | 76.5% [52.7, 90.4]; 5.9% [1.6, 19.1]; +0.216 [+0.118, +0.294] | **PASS** |
| G2 | Quotes behind "holds" | ≥ 95% of claimed holds verified; report fabricated rate | 96.1% [86.8, 98.9]; fabricated 0% [0, 7.0] | **PASS** (point estimate; the CI's lower end is below 95%) |
| G3 | Mismatch is a wrongness flag | ≥ 50% of W flagged and ≤ 15% of R | 35.3% [17.3, 58.7]; 11.8% [4.7, 26.6] | **FAIL** (W part missed) |
| G4 | On-chain = offline | 100% of leader outputs re-score identically | 106 / 106 | **PASS** |
| Control | Shuffled checklist drops accuracy ≥ 15 pp | drop ≥ 15 pp | 72.2 pp | **PASS** |
| Control | 10-repeat noise floor | report | 0 / 30 changes | reported |

## What it is for

| You are | You get |
|---|---|
| A contract author with a yes/no question over a document (a clause, a rule, a filing, a policy) | A paste-in block that turns "ask the model" into "check named elements with quotes, combine in code", with consensus on one boolean |
| A reviewer or appellant | Every "holds" comes with a passage that code has already matched against the pinned text. A disputed verdict points at the element and the passage |
| GenLayer | A measured example of moving decision logic from the prompt into deterministic code without making consensus noisier (67 of 67 decided, 0 of 30 repeat flips) |

## The library

[`glground.py`](glground.py) is one block between `# --- BEGIN glground ---` and `# --- END glground ---`, standard library only (`json`, `re`, `hashlib`), with no `genlayer` import. Paste it into a contract (as [`build.py`](build.py) does; a test fails if the pasted copy differs by one character) or import it.

```python
checklist = {"elements": [{"id": "e1", "text": "The statement was made out of court."},
                          {"id": "e2", "text": "It is offered to prove the truth of what it asserts."}],
             "combine": {"op": "AND", "args": ["e1", "e2"]},   # nested AND / OR over element ids
             "yes_when": True}                                 # answer yes iff the combined value == yes_when
assert gg_checklist_check(checklist) == []
assert gg_sha256(text) == PINNED_SHA256                        # refuse unpinned text

def leader() -> bool:
    reply = gl.nondet.exec_prompt(gg_element_prompt(question, text, checklist), response_format="json")
    return gg_run(question, text, checklist, reply)["answer"]  # quote check, demotion, combine: all code
answer = gl.eq_principle.strict_eq(leader)                     # consensus on the combined boolean only
```

`gg_run(question, text, checklist, element_reply, whole_reply=None)` returns per element `claimed`, `quote`, `quote_ok`, `quote_code` and `holds`, plus `combined`, `answer`, `whole`, `mismatch`, `holds_claimed` and `holds_verified`. It is a pure function, so a validator, an auditor or a test can re-run it on the leader's stored claims.

**Rules the code enforces.**
- An element *holds* only if the model says `holds` and its quote verifies. An unquoted or unverifiable "holds" becomes `not_established`, so the burden is on the model.
- A quote verifies if, after normalisation, it occurs in the pinned text on word boundaries, as 1 to 3 fragments in source order (joined by `...`), each at least 12 characters long and at most 800 characters in total.
- **Normalisation** is applied identically to the quote and the source. It folds case, whitespace, curly and straight quote marks, dashes and invisible characters, and drops all other punctuation. It reads spelled-out numbers ("thirty", "twenty-one", "one hundred and five", "two hundred thousand") as digits, strips thousands separators, and collapses "thirty (30)" to one number. This fixes the kit's EqBench `quote_ok` false negative that glmorph found ("thirty days' notice" rejected because the digits were missing).
- Missing or malformed elements count as `not_established`. A reply that cannot be read at all yields `parse_error` and every element is `not_established`.

**The probe contract** ([`src/ground_probe.py`](src/ground_probe.py)) shows the full pattern with diagnostics. The leader makes two calls: the kit's JuryJudge whole-question prompt, verbatim, and the element prompt. Each validator first recomputes the leader's grounding from the leader's own stored claims (it must match exactly), then re-runs the element prompt itself and agrees only if its combined booleans equal the leader's. That is strict equality on the combined values. The whole-question answer is recorded but not voted on.

## Method

**Items.** The frozen file `research/burden-flip/data/blindspot_v1.json` (SHA-256 verified against its `.sha256` file and pinned; read-only, never modified). W = 17 LegalBench items with at least one accepted round (jury-vs-single and odsec rounds) whose label was not gold; R = 34 matched right items (2 per W item; its own match rule). Question and text come from `research/jury-vs-single/data/items.jsonl` through the frozen pointers; both line and question+text hashes are checked. Types: 11 rule, 12 merger (definition of Knowledge), 14 contract-NLI, 14 CUAD clause.

**Checklists, blind.** [`gg/items.py`](gg/items.py) wrote [`data/blind_questions.json`](data/blind_questions.json) with only id, type and question, sorted by the hash of the id. The 28 checklists (one per distinct question; [`gg/checklists.py`](gg/checklists.py)) were written from that file alone, before any item's role, gold label or source text was read, then hash-committed with a timestamp ([`data/checklists.commit.json`](data/checklists.commit.json)). Elements are stated positively. Combines are AND for multi-part tests (hearsay, diversity jurisdiction), OR for alternatives (exclusive dealing), and nested where needed (personal jurisdiction: domicile OR (contacts AND relatedness)).

**Arms.** *Main*: 51 transactions, one item each, its own checklist, in seeded random order. *Shuffled*: 18 items (6 W + 12 R by hash rank) in 6 transactions of 3, each item with another question's checklist. *Repeat*: the same 3 items (1 W + 2 R) in 10 transactions.

**Scoring.** The scored output is the accepted round's leader output (all 67 transactions were accepted, so no fallback was used). Correct means answer = gold. The reference is the frozen set's label: W items were wrong by construction, R items right.

**Statistics.** Wilson 95% intervals; paired bootstrap (10,000 resamples, stratified by W/R, seed 20261205, percentile); McNemar exact; Newcombe difference intervals ([`gg/stats.py`](gg/stats.py)). `verify.py` re-runs the bootstrap with its own code and seed.

**Live rules.** At most 25 requests a minute across all threads and genlayer-py's own calls; custom User-Agent `clarke-validator-kit/glground-1.0`; at most 70 transactions, each counted before it is sent; resumable by saved hash (67 distinct hashes for 67 jobs; nothing sent twice). Throw-away key role `glground` in `~/.config/glkit/keys.json`, written only under `keys.json.lock`, never printed.

## Results in more detail

**Where the gain comes from.** In the main arm the W items are mostly gold-yes (15 of 17) that consensus had answered "no". The element arm answered 11 of those 15 "yes", each backed by verified quotes. Gold-no W items stayed "no" (2 of 2). So the gain is not a bias toward "no": an always-"no" rule would get 2 of 17 W right and break 29 of 34 R.

| Type / role | n | element correct | whole correct | mismatch |
|---|---:|---:|---:|---:|
| clause / W | 6 | 4 | 2 | 2 |
| merger / W | 4 | 4 | 1 | 3 |
| nli / W | 4 | 4 | 3 | 1 |
| rule / W | 3 | 1 | 1 | 0 |
| clause / R | 8 | 7 | 8 | 1 |
| merger / R | 8 | 8 | 7 | 1 |
| nli / R | 10 | 9 | 9 | 2 |
| rule / R | 8 | 8 | 8 | 0 |

The rule items (hearsay, jurisdiction, TSR, UCC), where the elements need legal judgement rather than finding a passage, gained least (1 of 3 W).

**The two broken R items.** One is a CUAD "irrevocable or perpetual" clause where the model said "holds" with the one-word quotes "irrevocable" and "perpetual". These are real words in the source, but they fall under the 12-character floor, so the code demoted them. That is a false negative of the library's own rule, not of the model. The other is an R item the element arm answered "no" while the whole prompt answered "yes".

**Mismatch flag (G3).** When the two answers disagreed (10 of 51), the whole answer was the wrong one in 8. So the flag is mainly evidence that the *element* answer should be preferred, not a detector of element errors. It caught only 6 of 17 W items because the element and whole answers often both moved to the right answer.

**Controls.** With another question's checklist, almost every element came back not established and 17 of 18 answers were "no" (accuracy 11.1%). The verdicts depend on the checklist's content, not on the format alone. Repeating 3 items 10 times changed no answer (0 of 30). That includes a W item the method got wrong all 11 times: that error is systematic, not noise.

## How this differs from prior work

| Work | What it does | Overlap / difference |
|---|---|---|
| DeCE, Yu et al., arXiv 2509.16093 (EMNLP 2025 Industry) | Decomposes evaluation of long legal answers into precision and recall criteria, judged by an LLM against a gold answer | Same idea of criteria-level judging. Offline, scored against a reference answer, no quotes, no consensus. Here: per-element verdicts grounded by code-checked quotes, combined in code, under consensus |
| Roy Dipta & Ferraro, arXiv 2508.16838 (*SEM 2025) | Decomposes claims into presupposition-free questions; one reasoner gives the final verdict | Decomposition is generated by an LLM, and aggregation stays inside the LLM. Here: author-written checklist, aggregation in code |
| DecomposeRL, Roy Dipta et al., arXiv 2605.27858 | Trains a 7B policy (GRPO) to ask useful sub-questions for traceable claim verification | Learned decomposition, LLM-judged traceability. Here: no training, deterministic quote verification |
| Leung et al., arXiv 2607.08700 | Benchmarks LLM judges for citation relevance and factual support in deep-research systems | Citation support is judged by an LLM. Here, the "is the quote in the source" part is exact string code, so it cannot drift |
| Kit: [equivalence-benchmark](../../research/equivalence-benchmark/) `quote_ok` | Verbatim quote check for one extraction field (notice days) | Quote check for extraction only, and it fails on spelled-out numbers (found by [glmorph](../glmorph/)). Here: per-element, number-word normalisation, ellipsis fragments, and the quote decides the verdict |
| Kit: [burden-flip](../../research/burden-flip/) | Same frozen item set; flips the default of the whole-question prompt and gates finalisation | Shares the items and the "not established → no" stance. It acts on the whole-question label; glground moves the decision into elements plus code. Complementary |

**Delta:** consensus on an element-level combined result; code-verified quotes against hash-pinned text; scored against gold on items picked without regard to agreement; shipped as a genvm-lint-clean paste-in library with an independent re-implementation that matched every on-chain output.

## Uncertainty budget

| Number | n | Main sources of error | How stated |
|---|---:|---|---|
| W fixed 13/17 | 17 | small n; W was chosen for past error, so a fresh run regresses toward the mean (the whole arm fixed 7/17 by itself) | Wilson CI; the same-transaction whole answer is reported as the comparator |
| R broken 2/34 | 34 | small n; one break is the library's 12-character floor | Wilson CI; cause given |
| Net gains | 51 | the 1:2 W:R mix is set by the frozen design | stratified bootstrap |
| Quote verification 49/51 | 51 claims | claims concentrated in "yes" items | Wilson CI |
| Shuffled drop 72 pp | 18 | most shuffled elements become "not established", so "no" dominates | Newcombe CI; answer counts |
| Noise 0/30 | 3 items | only 3 items repeated | Wilson CI |

## Limitations and strongest counter-argument

**The strongest objection:** "The checklists carry the legal knowledge. A careful author who writes the elements of hearsay or of an NDA hypothesis has done most of the work, and you, the author, also wrote the study. The gain is the author's, not the method's."

**Answer.** Partly true, and it is the point of the design: the author's knowledge goes into reviewable, hash-committed code rather than a prompt. Three things limit the worry. (1) The checklists were committed before any role, gold label or source text was read, from 28 question strings alone, and the commit hash and timestamp predate the pre-registration and the first transaction. (2) The comparator is the same leader in the same transaction, not only the old wrong answers: element beat whole 6 to 0 on W. (3) Replacing the checklist with another question's collapsed accuracy, so the content of the elements is what matters. What this study cannot show is how well *other* authors write checklists. A checklist written by someone who knows the law less well could do worse.

**Other limitations:**
- 51 items, one network, one 35-minute window. Studionet's router picks leader models: gpt-6.1-sol led 21 of 51 main transactions.
- LegalBench only. The method needs questions that break into elements stated in the text. Rule items, whose elements need judgement, gained least.
- G3 failed. The mismatch flag is not a reliable detector of W items at this n.
- The 12-character fragment floor rejected two real one-word quotes and broke one R item. A per-element "keyword" quote type would fix that. It is reported, not changed after registration.
- Regression to the mean: W items were selected for past wrong rounds, so some fresh whole-question runs are right anyway (7 of 17). The element gain beyond that is 6 items.
- Each validator re-runs the element prompt (1 LLM call) and the leader makes 2, so this costs about one extra call per transaction compared with a plain strict-equality judge.

## Reproduce

```
python3 reproduce.py
```

This checks the vendored copy and the frozen item set's hash, re-checks the checklist commit, recomputes [`data/summary.json`](data/summary.json) from the raw receipts, runs `verify.py`, the leak scan, the manifest and every test, and lints the contract. No transaction is sent, and `data/prereg.json` and `data/checklists.json` are never rewritten. The live run itself was `/tmp/glv/bin/python -m gg.live run 3` (it refuses if any pinned hash changed). Every transaction hash is in [`data/live/run.json`](data/live/run.json), and the full receipts are in [`data/live/transactions.jsonl.gz`](data/live/transactions.jsonl.gz).

## Files

| Path | What |
|---|---|
| `glground.py` | the pasteable library |
| `src/`, `build.py`, `contracts/` | probe template, paster, deployed contract |
| `gg/items.py`, `gg/checklists.py`, `gg/plan.py`, `gg/prereg.py`, `gg/live.py` | item set and blind file, checklists, plan, pre-registration, live runner |
| `gg/receipts.py`, `gg/analyze.py`, `gg/stats.py` | receipt parsing, tables, statistics |
| `verify.py` | independent recount and re-implementation |
| `gg/leakscan.py`, `gg/manifest.py`, `MANIFEST.json` | key and wording scan, file hashes with lineage |
| `tests/` | library, contract (gltest direct mode), release-integrity tests |
