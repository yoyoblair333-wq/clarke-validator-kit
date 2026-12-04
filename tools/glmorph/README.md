# glmorph: metamorphic testing for Intelligent Contracts

> **Note for reviewers.** This is a testing tool and a small measurement, not a claim that any contract or model is unreliable. It sent 78 transactions to studionet (GenLayer's hosted simulator, chain 61999) from throw-away accounts, against unchanged copies of three contracts from this kit, and keeps every trimmed receipt. Samples are small and every rate below carries its 95% interval. If the team sees an error or would like any wording changed, I will correct it the same day: open an issue or message me on Telegram (@yoyofx333).

**The problem: the kit already tests what an attacker can make a contract's model say. Nobody had tested what an honest user does by accident: write `$5000` instead of `$5,000`, list the facts in another order, say "must" for "shall", paste the proposal without its Markdown. If changes like these move a verdict, an Intelligent Contract's answer depends on typing habits. The result on 3 kit contracts, 15 seed inputs and 7 meaning-preserving relations (77 transformed judgements in 46 transactions): no relation moved a verdict on any seed whose baseline was calm (0 of 45, 95% CI 0 to 7.9%). All 6 moved verdicts were on seeds where validators already disagreed before anything was changed (6 of 32), and all sat in transactions with disagreeing validators (3 of 3 such transactions, against 5 of 43 that did not flip; Fisher p = 0.004). Separately, two of the three contracts already make the whitespace relation invisible to the model in code, and the offline check found one code-level trap: a quote check that needs digits rejects a correct answer when "30 days" is written "thirty days".**

Date: December 4, 2026 (UTC). Network: studionet, `https://studio.genlayer.com/api`. Code: [`glmorph/`](glmorph/) (library), [`scripts/`](scripts/) (live run, analysis, leak scan). Data: [`data/`](data/). Seeds: [`seeds/seeds.json`](seeds/seeds.json). Subjects: [`subjects/`](subjects/). Tests: [`tests/`](tests/) (54, offline). Independent check: [`verify.py`](verify.py). Lineage: [`MANIFEST.json`](MANIFEST.json).

## Key numbers

Every figure is a field of [`data/summary.json`](data/summary.json) (named in the last column) and is re-derived from the raw receipts by `verify.py`.

| What | Number | Field |
|---|---:|---|
| Transactions sent (budget 100) | **78** = 4 deploys + 73 scored calls + 1 Studio cancelled before any round | `transactions_sent`, `call_transactions_scored`, `transactions_canceled_by_studio` |
| Contracts / seeds / live relations | 3 / 15 / 7 | `per_subject.*.seeds` |
| Transformed judgements scored / transactions | 77 / 46 | `relations_pooled.n`, `relation_transactions` |
| **Verdict moved off the seed's baseline majority, all seeds** | **6 of 77** (7.8%, CI 3.6 to 16.0) | `relations_pooled_vs_majority` |
| ...on calm seeds (baseline runs agreed, no dissent, no rotation) | **0 of 45** (CI 0 to 7.9) | `relations_on_calm_seeds_vs_majority` |
| ...on contested seeds | 6 of 32 (18.8%, CI 8.9 to 35.3) | `relations_on_contested_seeds_vs_majority` |
| Transactions with a moved verdict that also had disagreeing validators | **3 of 3**, against 5 of 43 without a moved verdict (Fisher p = 0.0037) | `tx_level_dissent.per_transaction` |
| Noise floor: control re-runs (same input) that differed from the original run | 3 of 30 (10.0%, CI 3.5 to 25.6) | `controls_pooled` |
| Transformed runs that differed from the original run (not from the majority) | 11 of 77 (14.3%, CI 8.2 to 23.8) | `relations_pooled` |
| Seed variants the contract's own code made identical before the model (never sent) | 7 (whitespace, on all 4 JuryJudge and all 3 EqBench seeds) | `table[*].collapsed_by_contract`, `code_layer.collapsed` |
| Offline code-level flips (no transaction) | 2: EqBench `quote_ok` rejects a correct answer when digits are spelled out (seeds e1, e3) | `code_layer.code_flips` |
| ProposalGuard code facts changed by any live relation | 0 of 44 seed variants | `code_layer.pg_facts_changed`, `code_layer.pg_rows` |
| Verify | **PASS** (23 checks) | [`data/verify.json`](data/verify.json) |
| Leak scan | **PASS** | [`data/leak_scan.json`](data/leak_scan.json) |

"Contested" seed: its three baseline runs (the original and two controls, same input) did not all give the same label, or one of those transactions had a disagreeing validator or a leader rotation. 6 of the 15 seeds were contested (`per_subject.*.contested_seeds`).

## In plain language

Metamorphic testing (Chen, Kuo, Liu, Poon, Towey, Tse and Zhou, "Metamorphic Testing: A Review of Challenges and Opportunities", *ACM Computing Surveys* 51(1), article 4, 2018, [doi:10.1145/3143561](https://doi.org/10.1145/3143561)) checks a program without knowing the right answer: change the input in a way that should not matter and see whether the output changes. For an Intelligent Contract that reads text, "should not matter" is easy to state and easy to break: extra spaces, a list in another order, a synonym, `1,000` for `1000`, a person's name, an unrelated sentence, Markdown or not.

glmorph sends each seed input three times unchanged (the original and two controls, to see how much the verdict moves by itself) and once per relation. A verdict "moved" when it differs from what at least two of the three unchanged runs said. That baseline matters: on one ProposalGuard seed the original run was itself the odd one out (MATCH after three leader rotations and six disagreeing votes, against MISMATCH in both controls and the expected answer MISMATCH), and comparing against that single run would have counted five relations as flips that were really the network returning to its usual answer.

## How this differs from existing kit work

| Kit work | Its question | Inputs it changes | What glmorph adds |
|---|---|---|---|
| [glshield](../../integrations/glshield/), [greybox-league](../../research/greybox-league/), [greyboxing](../../research/greyboxing/), [greyboxing-contracts](../../research/greyboxing-contracts/), [adversarial/*](../../research/adversarial/) | Can an attacker make the model or the validators answer what the attacker wants? | Hostile: injected instructions, hidden text, forged sections | Benign, meaning-preserving changes made by honest users; no attack corpus |
| [determinism-replay](../../research/determinism-replay/) | Does deterministic code reproduce across machines? | The runtime (string hash, clock, random seed), not the input | Changes the input text and looks at the non-deterministic verdict |
| [equivalence-benchmark](../../research/equivalence-benchmark/), [jury-vs-single](../../research/jury-vs-single/) | Which equivalence principle reaches consensus; is a jury more accurate than one model? | None: the same inputs repeated | Its contracts are two of the three test subjects; the controls here reuse its "same input again" idea as a noise floor |
| [multilingual-consensus](../../research/multilingual-consensus/) | Does the verdict change with the language of the dispute? | Translation into 5 languages | **Material overlap, reported:** translation is also a meaning-preserving change, and that study also found run-to-run noise larger than the language effect on hard cases. glmorph differs in scope (within-language surface changes, a reusable relation library with mechanical invariance checks, a runner and a CI check) and adds the contract-code layer (collapsed and code-level flips) |
| [tools/preflight](../preflight/) | Does a contract survive mocked web and LLM answers before deploy? | The model's output (rewording of the answer) | Changes the contract's input; the CI check runs on the contract's own canonicaliser and decision code |

Smaller touches: [prediction-market-resolution](../../research/prediction-market-resolution/) paraphrases 3 of its questions; [bountyjudge](../../integrations/bountyjudge/) tests a reworded duplicate report on purpose. Neither measures invariance.

## Method

**Relations** ([`glmorph/relations.py`](glmorph/relations.py)). Each is deterministic and carries a mechanical check of its own promise; `Relation.apply` refuses to return an output that fails it, and the tests run every check on every seed.

| Relation | Change | Invariance checked |
|---|---|---|
| `whitespace` | Two spaces and a line break between sentences, a leading blank line, trailing spaces | Same words in the same order |
| `reorder` | Reverse units the seed declares independent (or the items of a Markdown list) | Output equals the declared units reversed, joined the same way |
| `synonym` | Fixed list of 24 plain-English pairs ("shall"/"must", "prior to"/"before", "customer"/"client"...), chosen to avoid legal terms of art | Every change is one listed pair |
| `number_format` | `1,000`/`1000`, ISO date / "Dec 4, 2026", "31 percent"/"31%", "sixty (60)"/"60" | Same multiset of quantities and dates, same words |
| `names` | Seed-declared names whose identity does not matter, replaced consistently | Mapping back restores the text; no replacement already present |
| `irrelevant` | Append "The weather was mild on the day this was written." | Original text is an exact prefix |
| `markdown` | Plain text to bullets with bold labels, or Markdown to plain text | Same letters-and-digits tokens in the same order |
| `spell_numbers` (offline only) | 30 to "thirty" | Same token count. Never sent: it removes digits on purpose |

**Subjects** (unchanged copies, hashes in [`subjects/SOURCES.json`](subjects/SOURCES.json)): JuryJudge `judge(question, text)` (research/jury-vs-single, `strict_eq` on a yes/no label); EqBench `extract(text, "strict_canonical")` (research/equivalence-benchmark, notice period in days, kept only if the quoted sentence passes `quote_ok`); ProposalGuard `bench("guard", 4 proposals)` (integrations/proposalguard, MATCH / MISMATCH / UNCLEAR per proposal, `run_nondet` with a code-checked agreement).

**Seeds** ([`scripts/build_seeds.py`](scripts/build_seeds.py), read from the kit's corpora, rule fixed before any call): 4 JuryJudge items (two decided unanimously in the jury study, two with a disagreeing validator), the 3 EqBench extraction items, and 4 ENS proposals as real/tampered pairs (8 ProposalGuard items in 2 batches of 4).

**Runner** ([`glmorph/runner.py`](glmorph/runner.py)). Plans original, 2 controls and one job per applicable relation. Each transformed input first goes through the contract's own canonicaliser, run from the contract source ([`glmorph/codelayer.py`](glmorph/codelayer.py)); if it comes back identical, the model can never see the change and the job is not sent. Every hash is logged before waiting, and a job with a hash is looked up, never re-sent. Studio cancelled one ProposalGuard transaction before any round ran; the runner recorded that and sent it once more. ProposalGuard's second batch got its own deployment (same source) because each bench call took minutes; 4 deploys in all ([`data/deployments.json`](data/deployments.json)). Etiquette: at most 25 requests a minute counted across threads and genlayer-py's own calls, a User-Agent on every request, keys under the role prefix `glmorph-` in `~/.config/glkit/keys.json` written under `keys.json.lock`.

**Scoring** (`score`, `baselines`, `dissent_vs_flip`). Baseline majority = the label at least two of the three unchanged runs gave. A transaction without an accepted outcome counts as label `NO_CONSENSUS`. Consensus change = different result name or number of rounds than the original run.

## Results

Flips against the baseline majority, per relation (pooled over contracts; `pooled_by_relation.*.flips_vs_majority`):

| Relation | Moved / judged | Where |
|---|---:|---|
| `number_format` | **4 / 9** | all 4 in one ProposalGuard batch (one transaction) that went to 4 rounds and ended undetermined |
| `synonym` | 1 / 13 | JuryJudge `rule-b08be018` |
| `irrelevant` | 1 / 15 | JuryJudge `rule-b08be018` |
| `whitespace` | 0 / 8 | ProposalGuard only (the other two contracts collapse it) |
| `reorder` | 0 / 11 | |
| `markdown` | 0 / 15 | |
| `names` | 0 / 6 | |

Per contract (`per_subject.*.relation_obs_vs_majority`): EqBench 0 of 13, JuryJudge 2 of 20, ProposalGuard 4 of 44.

**What the moved verdicts have in common.** JuryJudge `rule-b08be018` (a Telemarketing Sales Rule question) was already unstable: its baseline runs said yes, yes, no, and it drew a disagreeing validator in the original jury study. The synonym run went to 2 rounds with 3 disagreeing votes and the irrelevant-sentence run to 3 rounds with 5. The `number_format` batch was the ProposalGuard batch whose original run needed 3 rounds and drew 6 disagreeing votes; rewriting "May 4, 2022" as "2022-05-04" and "109,818.82" as "109818.82" coincided with 4 rounds, 9 disagreeing votes and no decision. One transaction cannot separate the relation from that batch's existing instability, and ProposalGuard's code facts were unchanged by the rewrite (below), so the change reached only the models. Read as: **meaning-preserving changes did not move a verdict the network was sure of; where it was unsure, they sometimes tipped it.** Dissent at baseline is the warning light, and it was a good one here: every moved verdict sat in a transaction with disagreeing validators.

**Consensus changes are noisy.** Against the original run, 26.7% of controls (`pooled_by_relation.control.consensus_changes`) already changed result name or round count, mostly because ProposalGuard's batch-0 original took 3 rounds. The relation-versus-control difference in flips against the original run is not significant for any contract (`per_subject.*.fisher_relation_vs_control_p`: 1.0, 0.81, 0.39).

**The code layer** ([`data/codelayer.json`](data/codelayer.json), no transaction): JuryJudge and EqBench both collapse whitespace in code (`" ".join(text.split())`), so 7 variants never needed a transaction. ProposalGuard's glshield canonicaliser keeps line breaks, so whitespace reaches its model. ProposalGuard's deterministic facts (amounts, recipients, privileged calls) stayed identical under every live relation on all 8 items, including `109,818.82` to `109818.82`: its number parser already reads both. EqBench's `quote_ok` requires the day count's digits inside the quoted sentence, so a perfect model answer to "thirty days' written notice" is turned into "no answer" (-1) by code on e1 and e3; e2 survives because it writes "sixty (60)".

## Recommendations

**Input canonicalisation rules authors can apply in code, before the model sees anything:**

1. Collapse whitespace (`" ".join(text.split())`). Two of three contracts already do; it removed one relation entirely at no cost. If line structure matters, collapse within lines and cap blank lines, as glshield does.
2. Normalise numbers before code compares them: strip thousands separators and accept spelled-out small numbers alongside digits in any check that looks for digits (EqBench's `quote_ok` would accept "thirty" if it compared the number, not the digit string).
3. Normalise dates to ISO in a copy used by code checks; give the model the original wording.
4. Do not let code checks depend on list order or names unless order or identity is the question.
5. Treat validator dissent on the unchanged input as a sign the input is fragile: route those cases to appeal or human review rather than trusting the first accepted answer (the moved verdicts here were all on such inputs).

**glmorph as a pre-deploy test.** Offline and free, in CI:

```bash
python -m glmorph.ci --contract contracts/my_contract.py --seeds tests/morph_seeds.json \
    --canon need_text --decide my_code_label --max-code-flips 0
```

It checks every relation kept its promise on your seeds, reports which relations your canonicaliser already makes invisible, fails on any code-level flip, and lists the relations that still need a live test. The live half (original, controls, relations against a local Studio or studionet) is the Python API: `plan(subject, seeds, relations)`, `Runner(Studionet(role, endpoint), store, Budget(n, 0)).run(...)`, then `score` / `summarize`; [`scripts/live_run.py`](scripts/live_run.py) is the worked example. A sensible gate: no moved verdict on calm seeds; anything moved on contested seeds goes to review.

## Limits

- **Small sample.** 15 seeds, 77 transformed judgements, 46 transactions. "0 of 45 on calm seeds" has an upper bound of 7.9%, not zero. Per-relation counts are single digits.
- **ProposalGuard items are batched**: 4 items share one transaction, its votes and its outcome; the 4 `number_format` flips are one event. The per-transaction table is the honest unit for that contract.
- **Contested seeds were chosen on purpose** (two JuryJudge seeds had dissent in the jury study, one ProposalGuard pair was a known hard case), so the contested share is not a population rate.
- **Studionet only**, with its ~20 validators and model mix on one evening; the same inputs on Bradbury or mainnet may behave differently.
- **Relations are mine.** The synonym list and the "independent units" declarations are author judgements, written down in code and in the seed file so anyone can dispute one. A reader may hold that "terminate"/"end" or a reordered specification list is not neutral.
- **Not measured**: paraphrase by a model, translation (see multilingual-consensus), typos, letter case, or long inputs.

## Reproduce

```bash
cd tools/glmorph
/tmp/glv/bin/python -m pytest              # 54 tests, offline (~1 s)
python3 scripts/build_seeds.py             # seeds from the kit corpora (no network)
python3 scripts/analyze.py                 # all tables from data/ (no network)
python3 verify.py                          # independent re-derivation, PASS/FAIL
python3 scripts/leak_scan.py               # no key from keys.json in this folder
python3 -m glmorph.manifest                # rewrite MANIFEST.json
/tmp/glv/bin/python scripts/live_run.py plan   # what a live run would send (no network)
/tmp/glv/bin/python scripts/live_run.py run    # the live run (genlayer-py 0.19.x; resumable; cap 100)
```

## Verified and not verified

| Claim | Status |
|---|---|
| Every transaction's on-chain calldata carries exactly the logged text (SHA-256), and every baseline text is the seed | **Verified** by `verify.py` with its own GenVM calldata decoder |
| All flip counts, pooled rates, the calm/contested split and the per-transaction dissent table | **Verified**: recomputed independently from `data/tx/*.json` (23 checks, PASS) |
| Every data and output file's hash and inputs | **Verified** by `tests/test_ci_manifest.py` against `MANIFEST.json` |
| Each relation keeps its stated invariance on every seed | **Verified** mechanically (tests); whether the invariance is truly "meaning-preserving" for a lawyer or a DAO voter is a judgement, **not verified** |
| The `number_format` relation caused the undetermined ProposalGuard batch | **Not verified**: one transaction on an already contested batch |
| Results carry over to Bradbury or mainnet validators | **Not verified** |
| The Chen et al. (2018) citation | Checked against the author's publication page and the ACM DOI on December 4, 2026 |

Part of [clarke-validator-kit](../../README.md) · 3books / ForeignRiches Capital.
