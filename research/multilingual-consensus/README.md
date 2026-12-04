# Does a GenLayer verdict change with the language of the dispute? 12 cases in 6 languages on studionet

> **Note for reviewers.** This is a measurement, not a claim that any model or language is weak. It sends 127 transactions to studionet (GenLayer's hosted simulator, chain 61999), all from throw-away accounts, and stores every receipt. The cases are short, invented disputes; the translations are my own and have **not** been checked by native speakers (section 6 lists what each one should check first). Studionet runs about 20 validators on a dozen model families; Bradbury or a future mainnet may run others. If the team sees an error or would like wording changed, I will correct it the same day: open an issue or message me on Telegram (@yoyofx333).

**The question: if the same dispute is written in Spanish, Mandarin, Arabic, Hindi or Swahili instead of English, does GenLayer consensus still agree, and on the same answer? Answer, on 12 cases x 6 languages: yes for clear cases, and the language effect is smaller than the run-to-run noise on hard ones. On 10 cases with a clear answer, every first-round leader in every language gave the expected verdict (60 of 60), validators cast zero disagree votes, and the network finalized the expected verdict in 59 of 60; the one miss was three validator seats failing with a GenVM internal error on an Arabic case, and the rerun returned the expected verdict. On the two borderline cases, English was not the stable reference: it gave four different outcomes in six runs of one case, while the other five languages gave the same modal outcome as each other. No difference between English and the other languages is statistically significant (smallest p = 0.31), and with 10 clear cases per language only a drop to 5 of 10 or worse could have been detected.**

![Per-language accuracy, consensus status and latency](charts/per_language.png)

Date: December 4, 2026 (UTC). Network: studionet, `https://studio.genlayer.com/api`, chain 61999. Author: 3books / ForeignRiches Capital, Clarke validator operator. Contract: [`contracts/mlc_judge.py`](contracts/mlc_judge.py). Cases: [`data/cases/`](data/cases/). Code: [`mlc/`](mlc/), [`scripts/`](scripts/), [`verify.py`](verify.py). Charts: [`charts/`](charts/). Tests: [`tests/`](tests/) (offline). Lineage: [`MANIFEST.json`](MANIFEST.json).

## Key numbers

Every figure here is a field of [`data/summary.json`](data/summary.json) (path in the right-hand column) or of a CSV named there, and every one is re-derived from the raw receipts by [`verify.py`](verify.py) (section 8).

| What | Number | Source |
|---|---:|---|
| Transactions sent (1 deployment + 126 calls) | **127** of a 150 budget | `transactions_sent` |
| Main run: 12 cases x 6 languages, one call each | 72 | `main_phase_tx` |
| Clear cases: first-round leader gave the expected verdict | **60 / 60** | `pooled.all_r1_leader_correct` |
| Clear cases: network finalized the expected verdict | **59 / 60** | `pooled.all_clear_correct` |
| ...English / the other five languages | 10/10 / 49/50 (Fisher p = 1.0) | `pooled.en_clear_correct`, `pooled.non_en_clear_correct`, `pooled.fisher_p_en_vs_non_en_clear` |
| Disagree votes on the 60 clear-case calls / on the 12 borderline calls (main run) | **0** / 24 | `pooled.dissent_votes_clear_main`, `pooled.dissent_votes_borderline_main` |
| Main-run calls without a majority | 2 of 72: 1 validator timeout (Arabic, C07), 1 disagreement (English, B2) | `pooled.all_main_timeouts`, `pooled.all_main_disagree` |
| Clear-case verdicts that differ from English | 1 of 50 (the timeout) | `pooled.flips_vs_en_clear_total` |
| Borderline B2 (disability vs satire), 6 runs per language: English outcomes | NO 3, YES 1, UNCLEAR 1, no verdict 1 | `borderline.per_case.B2.en_counts` |
| ...the other five languages pooled, 30 runs | NO 23, UNCLEAR 6, no verdict 1 | `borderline.per_case.B2.non_en_counts` |
| ...English vs others, share matching the common outcome | 3/6 vs 23/30 (Fisher p = 0.32) | `borderline.per_case.B2.fisher_p_modal_en_vs_non_en` |
| Borderline B1 (cracked vase), 3 runs per language | UNCLEAR in 17 of 18 (one Spanish YES) | `borderline.per_case.B1` |
| Translate-then-judge (10 runs) matching the same language's native modal outcome | 6 of 10; 2 gave no verdict | `borderline.translate_matching_native_modal_same_lang`, `borderline.translate_no_verdict` |
| Median seconds pending to decided, main run (per language 9.1 to 10.7) | 9.5 | `latency.median_t_decided_s_all_main`, `per_language.*.median_t_decided_s` |
| Smallest clear-case score a language would need for Fisher to flag it against 10/10 | 5 / 10 | `pooled.min_detectable_correct_of_10_vs_10` |
| Independent verifier | **PASS, 91 / 91 checks** | [`data/verify.json`](data/verify.json) |

## In plain language

GenLayer is meant for people everywhere, and Intelligent Contracts will be asked to judge text that users write in their own language. A verdict on chain is only fair if it does not depend on which language the dispute was written in. Nobody had measured that.

I wrote twelve short disputes: a late parcel, a parcel signed for and then "lost", a refund on opened headphones, a subscription cancelled in the cooling-off period, two match reports against a claimed result, two contract clauses (a notice period, a "written permission" pet clause), two content-moderation calls (a posted home address, a "this cake is getting destroyed tonight" caption), and two cases where reasonable people disagree (a vase that arrived cracked in an undamaged box; a cartoon of a wheelchair-using mayor stuck under a staircase labelled "Budget plan"). Each was written in English, Spanish, Mandarin Chinese, Arabic, Hindi and Swahili with the same facts and the same numbers, and sent to the same contract. The contract asks for one of three answers (YES, NO, UNCLEAR) and a short reason, and validators only have to agree on the answer.

For clear cases, the language made no difference at all: every language got every answer right, and no validator disagreed. For the two hard cases, the answers wobbled from run to run, and they wobbled about as much in English as anywhere else.

## How this differs from existing kit work

No other study in this kit varies the language of the input. Checked against every folder in `research/`:

| Study | Its question | Overlap with this one |
|---|---|---|
| [ai-monoculture](../ai-monoculture/) | Which model providers consensus depends on | None in method. Its finding that studionet seats run on 12 families is why a language effect could show up as dissent here; no seats are re-analysed |
| [equivalence-benchmark](../equivalence-benchmark/) | Which equivalence principle reaches consensus | Reuses its conclusion (compare a small canonical value) as the design choice for this contract; all tasks there are English |
| [jury-fairness](../jury-fairness/) | Whether validator selection matches the stake rule | None (committee selection, not content) |
| [jury-vs-single](../jury-vs-single/) | Whether a jury beats one model on LegalBench items | Also scores LLM verdicts against expected answers, but English only and on published legal items; no case or item is shared. This study's two contract clauses are original and in plain language |
| [determinism-replay](../determinism-replay/) | Whether the deterministic part of contracts reproduces | None |
| [prediction-market-resolution](../prediction-market-resolution/), `integrations/bountyjudge` | Real-world market questions; bug-bounty reports | None: different topics, no shared cases |
| [greyboxing-contracts](../greyboxing-contracts/), `integrations/glshield` | Prompt-injection attacks, some written in other languages | Those test **attacks** in other languages (one category of 14); this tests **honest** disputes in other languages. Not a material overlap |

What is new: a six-language parallel case set with alignment tests, an enum-only equivalence contract with a language tag and a translate-then-judge mode, and the first per-language consensus, dissent, latency and flip measurements on GenLayer.

## 1. Method

**Cases** ([`data/cases/`](data/cases/), one JSON file per case). 10 clear cases (5 expected YES, 5 expected NO) across five topics, plus 2 borderline cases with no expected answer. Each states a rule, the facts and a yes/no question, in about 60 English words. No money amounts. The translations keep every number (a test checks that the multiset of numbers is identical in all six languages, allowing for Chinese numeric months), are in the right script, and end with the question. Swahili was chosen as the lower-resource language.

**Contract** ([`contracts/mlc_judge.py`](contracts/mlc_judge.py), same SDK header as the rest of the kit, `genvm-lint check` passes). `judge(case_text, lang, mode)` returns `{"outcome": "YES"|"NO"|"UNCLEAR"|"INVALID", "reason_short": "..."}` as a JSON string. Instructions to the model are in English; the prompt names the case's language and tag. In `native` mode the model reads the case as written; in `translate` mode it first translates the case to English in one call, then judges its own translation. Equivalence uses `gl.vm.run_nondet` with a validator in code: each validator re-runs the same steps on its own model and agrees only if its **outcome enum** equals the leader's. The reason is never compared, so wording and language of the reason cannot split a vote. Anything that is not one of the three words is `INVALID`, not a guess.

**Runs** ([`scripts/run.py`](scripts/run.py), [`data/runs.jsonl`](data/runs.jsonl)). One deployment; three throw-away senders (roles `mlc-0..2`). Every RPC request went through one limiter (at most 36 a minute for this study; observed about 20 to 30), with a descriptive User-Agent. Phases, in order:

| Phase | Calls | Why |
|---|---:|---|
| pilot | 1 | C01 English, to check the pipeline (not counted in the tables) |
| main | 72 | every case in every language, once, native |
| repeat | 24 | B1 and B2 twice more in every language |
| translate | 10 | B1 and B2 in the five non-English languages, translate-then-judge |
| followup | 1 | the one clear cell that missed (C07 Arabic) |
| repeat2 | 18 | B2 three more times per language, **added after** English B2 split three ways in its first three runs |

**Measures** ([`mlc/analyze.py`](mlc/analyze.py)). Per transaction ([`data/txs.csv`](data/txs.csv)): consensus status (`MAJORITY_AGREE`, `MAJORITY_DISAGREE`, `TIMEOUT`), rounds, the first and final leader outcome, disagree and timeout votes per round, and seconds from `PENDING` to the decision (studionet's own timestamps). The final verdict is the leader output of the round that reached `MAJORITY_AGREE`, otherwise "no verdict". A flip is a final verdict that differs from English for the same case in the main run ([`data/flips.csv`](data/flips.csv)). Tests are exact: Fisher's exact test (two-sided) between English and each language or the pooled other five, and exact McNemar on the paired clear cases ([`mlc/stats.py`](mlc/stats.py)).

## 2. Results: clear cases

![Final verdict per case and language](charts/verdict_grid.png)

Per language ([`data/per_language.csv`](data/per_language.csv)):

| Language | Clear correct | First-round leader correct | Majority reached (of 12) | Disagree votes (all 12 cases) | Median s to decide | Flips vs English (clear / all) |
|---|---:|---:|---:|---:|---:|---:|
| English | 10/10 | 10/10 | 11 | 10 | 10.72 | n/a |
| Spanish | 10/10 | 10/10 | 12 | 2 | 9.12 | 0 / 1 |
| Mandarin | 10/10 | 10/10 | 12 (1 after a rotation) | 6 | 10.72 | 0 / 1 |
| Arabic | 9/10 | 10/10 | 11 | 3 | 9.20 | 1 / 2 |
| Hindi | 10/10 | 10/10 | 12 | 2 | 9.80 | 0 / 1 |
| Swahili | 10/10 | 10/10 | 12 | 1 | 9.71 | 0 / 1 |

Every disagree vote in this table was cast on a borderline case: on the 60 clear-case calls there were none (`pooled.dissent_votes_clear_main`). The Arabic miss (C07, the 30-day notice clause) is not a judgement error: the leader answered YES with the right reason, two validators agreed, and the other three seats ended in `GenVM internal error` with zero processing time, so the transaction ended `TIMEOUT` ([`data/flips.csv`](data/flips.csv), row C07/ar). The same call sent again reached YES by majority (`followup`). All "flips vs English" outside C07 are B2, where English itself reached no majority.

Statistics, with the caveat that matters: per language there are 10 clear cases, so Fisher's test can only call a language different from a perfect 10/10 if it scores 5/10 or less (`pooled.min_detectable_correct_of_10_vs_10`). Every per-language Fisher and McNemar p-value is 1.0 (`per_language.*.fisher_p_clear_vs_en`, `mcnemar_p_clear_vs_en`); pooled, English 10/10 against the others 49/50 also gives p = 1.0. Read this as "no sign of a language effect on clear cases, at a resolution of large effects only", not as proof that there is none.

## 3. Results: borderline cases

![Borderline cases: outcomes over repeated runs](charts/borderline.png)

From [`data/borderline.csv`](data/borderline.csv) and `borderline.per_case` in the summary:

- **B1, cracked vase in an undamaged box.** 17 of 18 native runs, in all six languages, finalized UNCLEAR; one Spanish run finalized YES. All five translate-then-judge runs gave UNCLEAR. The models treat it as undecidable from the text, and they do so in every language.
- **B2, cartoon of a wheelchair-using mayor.** The five non-English languages pooled gave NO (satire allowed) in 23 of 30 runs; Mandarin and Arabic gave NO in 6 of 6. **English was the least stable:** NO 3, YES 1, UNCLEAR 1 and one run with no majority after four rounds, the only `MAJORITY_DISAGREE` in the main run. Hindi and Swahili were next (Swahili split NO 3 / UNCLEAR 3). English against the others: Fisher p = 0.32 on matching the common outcome, p = 0.31 on reaching any verdict. With 6 runs per language this cannot separate a real English effect from chance; what it does show is that the instability on this case is not something the translations introduced.
- **Dissent tracks difficulty, not language.** First-round disagree votes over all native runs: B1 0 to 6 per language, B2 7 to 13 per language, with English and Hindi highest on B2 (13 each).
- **Translate-then-judge did not help.** On the borderline cases it matched the same language's native modal outcome in 6 of 10 runs and produced no verdict twice (Arabic B2, Hindi B2), against 1 no-verdict in 30 native non-English B2 runs. It also costs a second LLM call per seat. Ten runs is too few to call it worse, but there is no sign that translating first makes consensus easier.

One receipt worth reading: in the English B2 run with no majority, the four successive leaders answered YES, UNCLEAR, an unparseable reply (`INVALID`) and NO, and each was voted down. That is the enum doing its job: the network refused to settle a case its models genuinely disagree on.

## 4. Recommendations

**For contract authors**

1. **Normalise to an enum and compare only the enum.** Free-text reasons from different models (and, here, about texts in six languages) cannot be expected to match word for word; [equivalence-benchmark](../equivalence-benchmark/) found strict comparison of free text reached no verdict in 0 of 24 runs. Comparing only `YES/NO/UNCLEAR` gave zero dissent on all 60 clear-case calls. (Validators' own reasons are not stored in receipts, so this study does not measure how much they differed.)
2. **Give the model an explicit "cannot decide" value.** UNCLEAR absorbed most of the borderline disagreement (B1 finalized UNCLEAR in 17 of 18 runs) instead of forcing an arbitrary YES or NO that would flip between runs.
3. **Pass a language tag and keep the instructions in one language.** English instructions plus a named source language worked in all six languages, including Swahili. Rejecting unknown tags in code (as this contract does) keeps the prompt predictable.
4. **Judge in the original language by default.** Translate-then-judge added a call per seat and two no-verdicts in ten runs, with no gain in agreement. Translate first only if downstream code needs the English text.
5. **Treat "no majority" as an answer.** On a hard case the right on-chain outcome may be undetermined; design the contract's next step (appeal, human review, refund default) for it rather than retrying until it passes.

**For GenLayer**

1. **Publish a multilingual case set as part of validator onboarding or model approval.** This one (72 aligned case texts, offline tests) is small and free to reuse; a larger one with native-checked translations would catch a model that fails in one language before it votes on chain.
2. **Separate infrastructure failures from disagreement in receipts and explorers.** The only clear-case miss here was three seats with `GenVM internal error`; the receipt marks them `timeout`, which an explorer could read as a slow or dissenting validator.
3. **Expect English not to be the "gold" language on contested questions.** On B2, English was the noisiest of the six; dispute UIs should not present the English run as the reference for other languages.

## 5. Limits

- **Small sample.** 10 clear cases per language: only large language effects (5/10 or worse) were detectable. Borderline: 2 cases, 3 to 6 runs per language.
- **Translations not checked by native speakers** (section 6). A translation error would show up as a language effect; none appeared on clear cases, but subtler shifts on B1/B2 cannot be ruled out.
- **Short, simple cases.** About 60 English words each, one rule, one question. Longer documents, legal register, dialect, code-switching and transliterated text (for example Hindi in Latin script) were not tested.
- **Studionet only.** Its validators, models and fallback routes are GenLayer's hosted setup ([ai-monoculture](../ai-monoculture/)): most seats reach models through one router. A network with other models may behave differently. Studionet also cancels idle seats once a quorum is reached, so dissent counts are lower bounds.
- **Validators' own outcomes are not in the receipt.** Under `run_nondet` a validator records only agree or disagree, so a dissenting seat's own answer is unknown.
- **One prompt design.** English instructions with a language tag; instructions written in the case's language were not tried.
- **repeat2 was added after seeing data** (English B2 split three ways); its purpose and timing are recorded in [`scripts/run.py`](scripts/run.py). The B1 repeats and the translate runs were planned before the run.
- **Latency** is studionet's queue and model time on a shared network with about a dozen other agents sending at the same time; it says little about language and nothing about mainnet.

## 6. What a native speaker should check

Each case file has a `review_notes` field. The ones most likely to matter:

| Language | Check first | Why |
|---|---|---|
| Swahili | All of B1, B2, C10, and terms such as `kampuni ya usafirishaji` (courier), `usajili` (subscription), `kuwekewa lebo (tag)` | Lower-resource language; my confidence is lowest |
| Arabic | B2: `النقد الساخر` for "satire" next to `تسخر` for "mock" | Arabic uses one root for both; the distinction is the whole case |
| All | C10: the "destroyed tonight" idiom (`acabar con`, `消灭`, `سأقضي على`, `सफ़ाया`, `itaangamizwa`) | Each idiom carries a different strength of "violence" wording |
| Mandarin, Arabic, Swahili | B1: "arrived cracked" (`已有裂痕`, `وصلت وبها شرخ`, `kilifika kikiwa na ufa`) | May lean slightly toward the customer's account |
| Spanish, Arabic, Hindi | C08: generic masculine "tenant" in the clause, feminine in the facts | Should not read as two people |

## 7. Reproduce

```bash
cd research/multilingual-consensus
pip install -r requirements.txt
./run_all.sh               # lint, re-analyse the saved receipts, charts, verify, manifest, tests (offline, under a minute)
LIVE=1 ./run_all.sh        # also send the transactions (resumable, capped at 140; keys in ~/.config/glkit/keys.json)
```

Files: [`data/runs.jsonl`](data/runs.jsonl) (every sent call, with hash), [`data/tx/`](data/tx/) (126 trimmed receipts, leader results kept as raw base64), [`data/deployment.json`](data/deployment.json), run logs `data/run_log_*.txt`, derived tables [`data/txs.csv`](data/txs.csv), [`data/per_language.csv`](data/per_language.csv), [`data/flips.csv`](data/flips.csv), [`data/borderline.csv`](data/borderline.csv), [`data/summary.json`](data/summary.json). Charts are drawn by [`mlc/charts.py`](mlc/charts.py) from the CSV files only.

## 8. Verified and not verified

[`verify.py`](verify.py) shares no code with `mlc/`: it decodes each leader's raw base64 result itself, counts votes itself, recomputes Fisher's test with log-gamma, and compares 91 headline numbers with [`data/summary.json`](data/summary.json). Result: **PASS, 91 of 91** ([`data/verify.json`](data/verify.json)). [`MANIFEST.json`](MANIFEST.json) records the SHA-256 of every data, receipt and chart file, the script that produced it (with its hash) and the hashes of its inputs; a test recomputes all of them.

| Claim | Status |
|---|---|
| Every count, share, p-value and median in this README | **Verified**: re-derived from the receipts by `verify.py` (PASS) |
| Receipts are what studionet returned for these hashes | Verified by re-fetching every transaction by hash (`scripts/collect.py`); anyone can do the same on studionet |
| The contract behaves as described (enum-only comparison, language tag, translate mode, input checks) | Verified offline in genlayer-test direct mode with mocked LLMs (`tests/test_contract.py`), and `genvm-lint check` passes |
| Translations mean the same as the English | **Not verified**: written by the author, numbers and structure checked by tests, meaning not checked by native speakers |
| The C07 Arabic miss was infrastructure, not the language | Supported by the receipt (three zero-time seats with `GenVM internal error`, leader correct) and the rerun; the cause of the internal error is **not known** |
| Results carry over to Bradbury or mainnet | **Not tested** |
| Throw-away keys never left `~/.config/glkit/keys.json` | Verified by the leak-scan test over every file in this folder |
