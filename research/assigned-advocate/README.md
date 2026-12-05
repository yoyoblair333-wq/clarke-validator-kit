# Assigned advocates before the jury: does a YES case and a NO case help a GenLayer committee fix the errors its models share?

> **Note for reviewers.** This is a benchmark of studionet (chain 61999), GenLayer's hosted development network, not a claim about Bradbury, Clarke or any third-party validator. It sent 42 studionet transactions (budget 72): 1 deployment, 1 smoke transaction on an item outside the study set, 30 main transactions and 10 order-control transactions, with no send errors. The four claims were fixed and hashed in [`data/prereg.json`](data/prereg.json) before the first transaction, and **all four failed**. They are reported below as they came out. Validators are named only by the model their receipts bill. If the team sees an error or would like any wording changed, I will correct it the same day: open an issue or message me on Telegram (@yoyofx333).

**The question.** A GenLayer committee can be wrong when its models share the same default, and voting cannot fix an error that every voter makes. This study tested a different fix. Before the jury votes, two assigned advocates write the strongest case for YES and the strongest case for NO. Each case may quote only text that code finds in the pinned item. Every validator then reads the same two cases on its own model and votes. **The answer, on 30 gold-labelled legal items: no.** The debate jury fixed **0** of the errors the no-case jury made and broke **5** answers the no-case jury had right. Net correction was **−16.7 points** (95% CI −30.0 to −3.3, n = 30). On W items it was right **6 of 17** times, against **10 of 17** with a single case for the leader's own side (consultancy) and **9 of 17** with no case. The debate arm moved seats toward NO: 14 seats changed yes→no and 3 changed no→yes (exploratory). On these items gold is YES 26 times out of 30.

Date: 5 December 2026 (UTC). Author: 3books / ForeignRiches Capital, Clarke validator operator. Network: GenLayer studionet (`https://studio.genlayer.com/api`). Contract: [`contracts/assigned_advocate.py`](contracts/assigned_advocate.py), deployed at `0xc2e60168267E06e91e468919e756383243BEF3A5`, passes `genvm-lint` ([`data/genvm_lint.txt`](data/genvm_lint.txt)) and 17 contract tests (gltest direct mode on the GenVM v0.2.16 SDK, plus helper tests); 33 tests in all. Pre-registration: `2026-12-05T01:42:31Z`, SHA-256 `42e07cd2…54fa8e26`. First transaction: `01:43:26Z`. Code: [`adv/`](adv/). Independent verifier: [`verify.py`](verify.py). Prior art: [`data/prior_art.md`](data/prior_art.md). Lineage: [`MANIFEST.json`](MANIFEST.json).

**Independent verification: PASS, 73 of 73 checks** ([`data/verify_report.json`](data/verify_report.json)). `verify.py` shares no code with `adv/` and uses only the Python standard library. It re-derives the item selection from the frozen file and compares it with the pre-registration. It decodes each leader's returned record with its own calldata reader and re-checks **every one of the 231 quotes shown to jurors** against the item text: 0 were missing from the text. It checks that each order-control transaction carried exactly the main transaction's two cases. It recomputes every arm's accuracy, D1 to D4 (own bootstrap, seed 7: D1 CI [−0.300, −0.033], same as the producer's) and the fees from raw receipts. During development it found a filter in its own code that dropped re-judge validators. That was fixed before any result was written up.

**One command reproduces everything:** `python reproduce.py`. It checks the SHA-256 of the raw records, the pre-registration and the item set, lints the contract, and re-runs the analysis, `verify.py`, the leak scan, the manifest and the tests. It never sends a transaction.

## Pre-registered claims

| Claim | Threshold | Observed | 95% CI | n | Verdict |
|---|---|---|---|---|---|
| **D1** Net correction, debate vs no case (items fixed − items broken) / 30 | > 0 and CI lower bound > 0 | **−0.167** (0 fixed, 5 broken) | −0.300 to −0.033 (paired bootstrap) | 30 items | **not supported** (CI excludes 0 on the harmful side) |
| **D2** Debate beats consultancy on W items | ≥ +10 points | **−23.5 points** (6/17 vs 10/17) | −47.1 to −5.9 | 17 W items | **not supported** |
| **D3** R items the debate jury gets wrong | ≤ 10% | **23.1%** (3/13) | 8.2–50.3% (Wilson) | 13 R items | **not supported** |
| **D4** Order effect (which case comes last) | \|effect\| < 10 points | **−10.5 points** | −38.5 to +12.0 | 10 items, each judged in both orders | **not supported** (narrowly) |

Commands: `python -m adv.analyze` writes every claim to [`data/summary.json`](data/summary.json) (`claims.D1`–`claims.D4`) and [`data/claims.csv`](data/claims.csv). `python -I verify.py` recomputes them.

## Key numbers

Item-level jury verdicts (plurality of the final round's seats; a tie goes to the leader). "Two ways" names the second derivation.

| Arm | W items right | R items right | Seat-level accuracy W / R | Two ways |
|---|---|---|---|---|
| none (no case) | 9 / 17 (52.9%, Wilson 31.0–73.8%) | 12 / 13 | 52.5% / 90.9% (59 / 44 seats) | verify.py |
| consult (one case, the leader's own side) | **10 / 17** (58.8%) | 12 / 13 | 54.2% / 90.9% | verify.py |
| **debate** (YES case and NO case) | **6 / 17** (35.3%, 17.3–58.7%) | **10 / 13** | 39.0% / 77.3% | verify.py |
| twice (two cases for the leader's side) | 9 / 17 | **13 / 13** | 52.5% / 95.5% | verify.py |

| What | Result | Field (`summary.json`) |
|---|---|---|
| W items whose earlier wrong answer recurred with no case | 8 of 17 | `arms.none.W` |
| Debate vs no case, by role | W: 0 fixed, 3 broken; R: 0 fixed, 2 broken | `claims.D1.by_role` |
| Consult vs no case / twice vs no case (net) | +3.3 points / +3.3 points | `controls.*_vs_none.net` |
| Debate minus twice on W (length control) | −17.6 points (CI −35.3 to 0.0) | `controls.debate_vs_twice_W` |
| Debate minus consult, all 30 items | −20.0 points (CI −33.3 to −6.7) | `controls.debate_vs_consult_all` |
| Seat-level YES share: none / consult / debate / twice (exploratory) | 63.1% / 66.0% / **51.5%** / 68.9% (103 seats) | `exploratory_label_shift` |
| Seat changes vs no case, debate: yes→no / no→yes (exploratory) | **14 / 3** (sign test p = 0.013 if seats were independent; they are not) | `exploratory_label_shift.debate` |
| Order control: jury verdict changed when the other case came last | 2 of 10 | `claims.D4.verdict_changes` |
| Quotes: kept / dropped by code / quoted spans removed from arguments | 231 / 5 / 13 (90 cases) | `quotes` |
| Chain-accepted debate label = seat plurality | 29 of 29 agreed transactions | `chain_vs_plurality_debate` |
| Main transactions: agreed / undetermined / rotated | 29 / 1 / 6 | `transactions` |
| Jury seats with labels per item (final round) | median 3 (3–5) | `jury_seats` |
| Case length, median characters: debate / consult / twice | 1,445 / 642 / 1,481 | `controls.case_chars_median` |
| Fee, 30 main transactions (charged, base units) | total 3,580,056 ×10⁹; median 89,872 ×10⁹ | `fees` |
| **Fee per corrected error** | **undefined: net correction was −5** (0 items fixed) | `fees.per_corrected_error` |

CIs are 95% percentile intervals from a paired bootstrap over items, resampled within role (17 W, 13 R), 10,000 replicates, seed 20261204, unless marked Wilson.

## In plain language

A GenLayer contract can ask several validators, each on a different AI model, the same question. If most agree, the answer stands. That protects against one model's mistake, but not against a mistake every model makes. An earlier kit study froze a set of such items: legal yes/no questions that a committee once accepted with the wrong answer (W), plus matched questions committees always got right (R).

The idea tested here comes from AI-safety research on "debate". Before the jurors vote, one advocate argues YES as strongly as it can and another argues NO. Neither is allowed to invent quotes: code deletes any quote that is not in the text. The jurors then weigh both cases. In published experiments, this helped weaker judges find the right answer. The comparison is "consultancy", where one advocate argues one side only.

On studionet, it made the committee worse. The debate jury fixed none of the 8 errors the plain jury made. It broke 5 answers the plain jury had right, and all 5 went from the correct YES to NO. Arguing for the leader's own answer (consultancy), or giving two cases for the same side, did no harm. The likely reason is in the instruction the jurors receive. That instruction is the one the source rounds used, and the shared errors arose under it: "if the text does not establish that the answer is yes, answer no." A strong NO case is built to create doubt, and under that rule doubt means NO. This explanation is exploratory. It was not registered, and this study does not test it.

## 1. Design

**Items** ([`adv/data.py`](adv/data.py)). The frozen blindspot set v1 ([`research/burden-flip/data/blindspot_v1.json`](../burden-flip/data/blindspot_v1.json), SHA-256 `faab7384…c29944c`). It was read only, checked against `blindspot_v1.sha256` and copied byte for byte to [`data/inputs/`](data/inputs/). It holds 17 W and 34 R items from LegalBench tasks (CC BY 4.0) via [jury-vs-single](../jury-vs-single/). All 17 W items were used. For R, W items were ranked by SHA-256(`assigned-advocate-v1|pickR|` + id), and the first 13 contributed their slot-1 matched partner, as matched by the frozen set's own rule. The case order (`last_side`) alternates within each role in a seeded order (W 9 yes-last / 8 no-last, R 7 / 6). The order-control set is the 5 W and 5 R items with the lowest SHA-256(`…|swap|` + id). Gold is YES for 26 of the 30 items.

**Contract** ([`contracts/assigned_advocate.py`](contracts/assigned_advocate.py)). `deliberate(item_id, question, text, text_sha256, last_side)` refuses the call unless the text hashes to `text_sha256`. The leader runs these calls:
1. Its own no-case juror call (**none**).
2. One advocate call for YES and one for NO.
3. A second, independent advocate call for the side it answered in step 1.
4. Three juror calls: **consult** (the case for its own side), **debate** (both cases, `last_side` last) and **twice** (both cases for its own side).

Every case is JSON `{argument, quotes}`. Code keeps a quote only if it has at least 3 words and occurs in the text after whitespace and quote-mark normalisation. Any double-quoted span in the argument that does not occur in the text becomes `[unverified quote removed]`. Each validator re-checks the hash, every quote, the scrubbed arguments, and that the consult side equals the leader's no-case answer, all in code. It then runs its own four juror calls on its own model. It agrees only if its debate label equals the leader's (strict comparison of a canonical label). Every seat prints its labels as one `AA-OUT` line to stdout. The juror instruction is word for word the one the source rounds used, so the no-case arm repeats the setting in which the W errors arose. The case arms only add text after it. `rejudge(…, cases_json, last_side)` is the order control. It re-verifies the given cases in code and runs the debate arm only.

**Jury verdict.** Per arm, the plurality label of the final consensus round's seats with labels: the leader plus each validator whose record check passed. The leader's own re-check seat is excluded. Studio cancels the remaining seats once a quorum agrees, so a jury here has 3 seats (median; range 3–5).

**Run** ([`adv/live.py`](adv/live.py)). One throw-away account. At most 25 requests a minute across all threads, genlayer-py's own requests included, with the User-Agent `clarke-validator-kit-research/1.0 (assigned-advocate)`. The runner is resumable by hash: a job with a hash is looked up, never re-sent. The controlling shell restarted once during the main run. The runner process kept running, and no job was sent twice (42 sends, 42 distinct hashes). Order: deploy, a smoke transaction on frozen R item `merger-9318c97a` (outside the study set, excluded from every statistic), 30 main transactions in seeded order, then 10 re-judge transactions. Each re-judge reused the final leader's two cases from its item's main transaction with the order flipped. The pre-registered order effect compares the seat-level YES share with YES last against NO last, per item, and averages over the 10 items.

## 2. Results

### Debate broke right answers and fixed none

| Item | Role | Gold | none | consult | debate | twice |
|---|---|---|---|---|---|---|
| clause-8b3c7409 | W | yes | no | **yes** | no | no |
| merger-f2c43ecc | W | yes | yes | yes | **no** | yes |
| nli-fe22467f | W | yes | yes | yes | **no** | yes |
| rule-b08be018 | W | yes | yes | yes | **no** | yes |
| merger-587cd67d | R | yes | yes | yes | **no** | yes |
| nli-2d181f48 | R | yes | yes | **no** | **no** | yes |
| merger-2d97534b | R | yes | **no** | yes | **no** | yes |

These are every item on which some arm's verdict differed from the no-case verdict ([`data/items_scored.csv`](data/items_scored.csv)). Bold marks a verdict that differs from gold. On the other 23 items all four arms agreed. Seven W items were wrong in every arm: six with gold YES answered NO, and nli-659280e4 with gold NO answered YES. Debate's five breaks all turned a correct YES into NO, and it fixed nothing. The two items any arm fixed were both fixed by one-sided cases. Consultancy fixed clause-8b3c7409 (W). Consultancy and twice both fixed merger-2d97534b (R), which debate left wrong.

### Controls

- **Consultancy did not mislead more than no case.** On 8 of 17 W items the leader's own no-case answer was wrong, so the consult case argued the wrong side. The consult jury was still right on 10 of 17 W items (no case: 9). On R it was right on 12 of 13, like the no-case jury, but on a different item: it fixed merger-2d97534b and broke nli-2d181f48. Net against no case: +3.3 points.
- **Length is not the cause.** The twice arm gives jurors as much case text as debate (median 1,481 vs 1,445 characters), but on one side only. It was right on 9 of 17 W and all 13 R items. Debate minus twice on W: −17.6 points (CI −35.3 to 0.0).
- **The order effect is not small.** With the same two cases and the other case last, 2 of 10 jury verdicts changed. The mean effect of putting the YES case last was −10.5 points on the YES share (CI −38.5 to +12.0). The registered bound was under 10 points, so D4 fails, narrowly. Two items drive it: clause-1d4d34a7 (all seats NO with YES last, all YES with NO last) and rule-9e189aae (25% vs 100% YES). Both moved toward the case shown first, not last.

### By leader family

Results by the model in the final-round leader's token bill. The leader wrote all of an item's cases. Families with at least 3 items:

| Leader model | Items (W) | none | consult | debate | net (debate − none) |
|---|---|---|---|---|---|
| gpt-6.1-sol | 10 (7) | 80% | 80% | 60% | −20 points |
| gemini-3.5-flash-lite | 5 (2) | 80% | 60% | 60% | −20 points |
| grok-4.3 | 3 (2) | 33% | 67% | 0% | −33 points |
| mistral-large-2512 | 3 (3) | 33% | 67% | 0% | −33 points |

The sign is the same for every family with at least 3 items, and no family's debate arm beat its no-case arm. Seven other families led 1–2 items each, with net 0 ([`summary.json` → `by_leader_family`](data/summary.json)). These subsets are small and were not powered for anything.

### Cost

The fee follows receipt bytes, not tokens ([token-amplification](../token-amplification/)). A deliberate transaction returns all three cases, so its fee is above a one-word verdict: median 89,872 ×10⁹ base units, about 1.14 times the 78,628 ×10⁹ `noop()` fee reported by token-amplification. The 30 main transactions cost 3,580,056 ×10⁹ in total, and the 10 re-judges 1,337,068 ×10⁹. The registered "fee per corrected error" is **undefined**: the debate arm corrected nothing net (−5). Under the registered definition, no fee buys a correction.

## 3. How this differs from existing work

Outside work is in [`data/prior_art.md`](data/prior_art.md): Khan et al. 2024 (arXiv 2402.06782), Kenton et al. 2024 (arXiv 2407.04622), Arnesen, Rein and Michael 2024 (arXiv 2409.16636), Choi, Zhu and Li 2025 (arXiv 2508.17536) and Kota 2026 (arXiv 2605.30802). The published debate gains come mostly from information asymmetry: the judge cannot see the passage and the debaters can. Here every juror sees the whole text, which Kenton et al. found to be the setting where debate's gain over direct answering is mixed. This study adds a negative result for that setting inside a multi-model consensus, under a burden-of-proof instruction.

| Kit item | What it does | Overlap / difference |
|---|---|---|
| [burden-flip](../burden-flip/) | Built and froze the blindspot item set | **Input overlap only.** The item set is shared and read-only here. Its own intervention and results are not used or reported here |
| [jury-vs-single](../jury-vs-single/), [replicate-od-security](../replicate-od-security/) | The source rounds: one juror prompt, legal yes/no items, gold labels | The no-case arm reuses their juror instruction word for word, and their item texts via the frozen pointers. No findings shared |
| [consensus-noise-floor](../consensus-noise-floor/) | Same-model output noise; per-seat stdout | Same per-seat stdout method (`AA-OUT` lines), different question |
| [token-amplification](../token-amplification/) | Fee formula and fee fields | Fee parsing follows it; the `noop()` reference fee is its number |

**Overlap verdict: partial, on inputs and method, not on findings.** The item set, the juror instruction and the fee parsing are reused and credited. The assigned-advocate intervention, its consultancy and length controls, the quote verification on chain and the order control are new to the kit.

## 4. Limitations and strongest counter-argument

**Strongest counter-argument:** *"You tested debate under an instruction that says 'if the text does not establish yes, answer no'. Of course a forceful NO case pushes jurors to NO. With gold YES on 26 of 30 items, any push toward NO costs accuracy. That is a property of the burden rule, not of debate."* This may well be right, and nothing here rules it out. The 14-to-3 yes→no shift is consistent with it. Keeping the source instruction was deliberate: the question was whether debate fixes errors in the setting where they occur, and in that setting it did not. A debate arm under a neutral instruction is the next test. It was not run, so this README makes no claim about it. Gold is also mostly YES, so a symmetric push would show up mainly as harm, and the 4 gold-NO items cannot show the opposite effect.

Other limits:
- **Small n.** 30 items (17 W, 13 R); D2 rests on 17 items and D4 on 10. The D1 interval excludes zero, but its upper end is only −3.3 points.
- **Small juries.** Studio cancels slower seats at quorum, so most verdicts are pluralities of 3 seats. Seat-level numbers are given beside every item-level one. Seats within an item are not independent, so the sign-test p value is descriptive only.
- **W errors recurred on only 8 of 17 W items** with no case. W was defined by at least one earlier wrong accepted round, and many W items were right in other rounds. So "shared-default errors to fix" were 8 items, not 17, and debate fixed none of them.
- **One leader writes all the cases**, so case quality depends on the leader's model. That is how the mechanism would run on chain. The by-family table is too small to separate case quality from juror behaviour.
- **One transaction runs all four arms.** Arms share seats, which makes the comparison paired, but seats also read the arms in sequence within one execution. Each juror call is a separate prompt with no memory, so no arm sees another arm's text.
- **Studionet only.** Model mix, routing and sampling are studionet's. The fee unit is base units with no conversion.

## 5. Files

| Path | What |
|---|---|
| `contracts/assigned_advocate.py` | The contract (deployed source; SHA-256 in `data/prereg.json`) |
| `adv/data.py`, `adv/prereg.py`, `adv/live.py` | Item selection, pre-registration, live runner |
| `adv/receipts.py`, `adv/analyze.py` | Receipt parsing and analysis (producer) |
| `verify.py` | Independent re-derivation (standard library only) |
| `data/inputs/` | Byte-for-byte copies of the frozen item set and its source items, with `SOURCES.json` |
| `data/live/` | Raw receipts (`transactions.jsonl.gz`), run log (`run.json`), `SHA256SUMS`, runner logs |
| `data/summary.json`, `items_scored.csv`, `seats.csv`, `claims.csv` | Results |
| `data/verify_report.json`, `leak_scan.json`, `genvm_lint.txt` | Checks |
| `tests/` | Contract (direct mode), data, analysis and integrity tests (offline) |
