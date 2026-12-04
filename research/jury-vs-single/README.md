# Is a jury of different AI models more accurate than one model? 88 labelled legal judgements on GenLayer studionet

**The question only this study answers: when GenLayer's five-model jury decides a yes/no judgement that has a known correct answer, is it right more often than one model deciding alone, and what does it cost? On 88 contract and legal-rule questions with expert gold labels, the jury was right 86% of the time and a single model 84%: a gain of 2 points that the data cannot tell apart from zero (McNemar p = 0.63). The reason is one striking number: when the first model got a question wrong, the next model also got it wrong 65% of the time. So the jury fixed only 3 of the first model's 14 mistakes. The good news is in the same data: the jury got all 9 items right where a single model family erred, overturned only 1 of 74 correct first answers, and 11 of its 12 errors trace to one shared prompt default that contract authors can fix. The jury's safety net works; this study shows how to give it more to catch (recommendations below). Five models with this accuracy that erred independently would reach about 95%. The jury cost about the same fee as one model (1.06×) but took 3.3 times as long and used 5.8 times the compute.**

![Accuracy of the jury, one model, and each model family on the same items](charts/accuracy.png)

Date: 4 December 2026 (UTC). Author: 3books / ForeignRiches Capital, Clarke validator operator. Network: GenLayer studionet (`https://studio.genlayer.com/api`), 20 validators running 12 model families. Contract: [`contracts/jury_judge.py`](contracts/jury_judge.py). Code: [`jury/`](jury/) and [`scripts/`](scripts/). Tests: [`tests/`](tests/) (46). Every transaction hash: [`docs/LIVE_EVIDENCE.md`](docs/LIVE_EVIDENCE.md). Every number below is in [`data/summary.json`](data/summary.json) and can be recomputed from the shipped receipts in about a minute.

## Key numbers

| | Result |
|---|---|
| Items (4 task types × 22, each 11 yes / 11 no, CC BY 4.0) | 88 |
| **GenLayer consensus (the jury) correct** | **76/88 = 86.4%** [78–92] |
| One model: the round-0 leader of the same transaction, answering alone | 74/88 = 84.1% [75–90] |
| Jury minus one model, paired on the same 88 items | **+2.3 points** [−2.3, +6.8]; 3 items only the jury got right, 1 only the model; McNemar p = 0.63 |
| One model in a separate `leader_only` transaction (32-item subset) | 27/32 = 84.4% [68–93]; jury on the same 32: +3.1 points [−6.2, +12.5], p = 1.0 |
| Majority vote over every model family seen on the item | 73/88 = 83.0% [74–89] (3 ties count as no answer) |
| Five independent judges at the models' mean accuracy (80.6%), by Condorcet's formula | 94.6% (a model, not a measurement) |
| **A validator was wrong, given that the leader was wrong** | **26/40 = 65%** (item-bootstrap 49–83%) |
| A validator was wrong, given that the leader was right | 16/175 = 9.1% (item-bootstrap 4–15%) |
| A validator was wrong, overall (round 0) | 56/303 = 18.5% [15–23] |
| First model wrong → jury fixed it / kept it | **3 / 11** of 14 |
| First model right → jury overturned it | 1 of 74 |
| Jury right when exactly one model family was wrong / when every family seen was right | 9/9 and 63/63 |
| Jury errors that were "no" when the answer was "yes" | **11 of 12** (seats: 62 of 196 wrong on yes-items, 4 of 156 on no-items) |
| Accuracy when every round-0 vote agreed / when someone dissented | 63/69 = 91.3% / 13/19 = 68.4% |
| Fee charged, jury vs one `leader_only` transaction | **1.06×** mean (1.00× median, 2.00× with one leader rotation) |
| Compute time units consumed, jury vs one model | 23.1 vs 4.0 (**5.8×**) |
| Median time from PENDING to decision, jury vs one model | 10.7 s vs 3.3 s (**3.3×**) |
| Model families scored (≥ 15 items each) | 11; best claude-sonnet-5.5 29/31 = 93.5%, lowest deepseek-v4.1-flash 12/19 = 63.2% |
| GenLayer transactions sent | 132 of the 150 budget (6 deployments, 2 pilot, 120 benchmark, 4 re-sent) |

Brackets are 95% Wilson intervals unless marked; paired differences use a 10,000-sample paired bootstrap over items.

## In plain language

GenLayer's safety argument is a jury: one validator (the *leader*) runs an AI model on a question and proposes an answer, four more validators run their own models, and the answer stands only if a majority agrees. If it does not, another validator becomes leader and the jury tries again. GenLayer describes this as an extension of the Condorcet jury theorem (["Making AI on the blockchain safe"](https://www.genlayer.com/news/making-ai-on-the-blockchain-safe)): if each juror is right more often than not, and jurors make their mistakes independently, a majority is right more often than any one juror.

This study takes questions where the right answer is known and checks both halves of that sentence on the live network. The first half holds: every model family was right on most items (63% to 94%). The second half mostly does not, on these items: the models tend to be wrong on the *same* questions, and when they are, the jury agrees with the wrong answer. The jury still helped where models disagreed (it was right in all 9 items where exactly one model family was wrong), and it never did worse than one model by a measurable amount. It simply did not add much, because most of the mistakes were shared.

## How this differs from existing kit work

| Study | What it measures | What it cannot say, and this study can |
|---|---|---|
| [validator-accuracy](../validator-accuracy/) | Latent-class models fitted to Bradbury/d3 vote splits; "no transaction's correctness was checked" | Measured accuracy against gold labels, for the jury and for each model |
| [vote-independence](../vote-independence/) | Whether votes are correlated (they are: 38% conditional dissent) | Whether **errors** are correlated, conditioned on the true answer (65% vs 9%). Correlated votes can be correlated truth; correlated errors are the part that hurts a jury |
| [equivalence-benchmark](../equivalence-benchmark/) | Which equivalence principle reaches consensus, how fast, how stable, on 4 hand-written jobs | Whether the accepted answer is **right**; it uses its recommended pattern (strict equality on a canonical label) as a fixed instrument |
| [ai-monoculture](../ai-monoculture/) | Provider and model concentration, and simulated outages | Observed, per-model judgement accuracy and shared errors |
| [prediction-market-resolution](../prediction-market-resolution/) (sibling) | Resolves live prediction markets from the web and compares the final answer with the first leader's | **Overlap, said plainly:** both compare consensus with the round-0 leader. This study differs in using static expert-labelled items (no web fetch, so no source noise), scoring each model family separately from votes, adding a `leader_only` single-model arm with its on-chain cost, and conditioning error correlation on the gold answer |

This study does not repeat their analyses: it reads their findings where they explain what is seen here (idle seats, model labels, the equivalence pattern).

## 1. Data

All items come from [LegalBench](https://github.com/HazyResearch/legalbench) (Guha et al., 2023, NeurIPS Datasets and Benchmarks), pinned at commit `b46bf4ff`, using only tasks whose README states **CC BY 4.0**. The licence line is re-read and asserted by [`scripts/build_corpus.py`](scripts/build_corpus.py). Four task types mirror real Intelligent Contract judgements:

| Type | Source (original dataset) | The question a contract would ask | Pool → used |
|---|---|---|---|
| `clause` | CUAD (Hendrycks et al., 2021, Atticus Project), 38 clause categories | "Does this clause grant a right of first refusal / cap liability / …?" | 224 → 22 from 11 categories |
| `nli` | ContractNLI (Koreeda & Manning, 2021), NDA hypotheses | "Does this NDA excerpt let the recipient share information with employees / …?" (claim vs evidence entailment) | 108 → 22 from 11 hypotheses |
| `merger` | MAUD (Wang et al., 2023), "What counts as Knowledge" | "Does this merger-agreement definition include constructive knowledge?" | 139 → 22 |
| `rule` | LegalBench rule tasks: hearsay, personal jurisdiction, diversity jurisdiction, UCC vs common law, Telemarketing Sales Rule | "Under the stated rule, is there hearsay / jurisdiction / a violation?" (consumer- and dispute-style) | 25 → 22 |

**Keeping only unambiguous gold labels.** CUAD and ContractNLI items come from LegalBench's hand-picked example split. I read every selected item and dropped 15 whose label I could not defend from the text alone (a cut-off sentence, a label that rests on a cross-reference, a clause about a different topic); MAUD segments were kept only when they were under 900 characters and the gold label matched an explicit textual cue ("after reasonable inquiry", "should have known", …), which dropped 9 more (5 for length, 4 for the cue). Every exclusion and its reason is in [`data/excluded.csv`](data/excluded.csv). Selection is deterministic and balanced: items are ordered by a seeded hash, so dropping one item only brings in the next. After the run, reading the jury's errors, I found one MAUD item whose text says "actual (and not the constructive or imputed) knowledge, after reasonable inquiry" but whose gold label is *constructive*; the cue filter let it through. It stays in the main results, which were fixed before the run; dropping it moves the jury to 87.4% and one model to 85.1% (`sensitivity_excluding_contested`).

**Attribution.** CUAD © The Atticus Project, ContractNLI © Koreeda and Manning, MAUD © Wang et al., LegalBench rule tasks © their LegalBench contributors; all CC BY 4.0, used here unchanged except for whitespace and, for one CUAD question, a shorter second sentence (`SHORTER` in the build script). The question wording is the task creator's own (the opening line of each LegalBench prompt).

## 2. Method

**Contract.** [`JuryJudge.judge(question, text)`](contracts/jury_judge.py) sends one prompt ("answer only from the text and any rule stated in it; if the text does not establish yes, answer no; reply `{"answer": "yes"}` or `{"answer": "no"}`"), reduces the reply in code to `yes`, `no` or `invalid`, and decides with `gl.eq_principle.strict_eq`: each validator re-runs the prompt with its own model and agrees only if its label is identical. This is the pattern [equivalence-benchmark](../equivalence-benchmark/) found fastest and most stable ("compare a small canonical value strictly"). It stores nothing but a counter, so the receipt's leader output is the measured answer. `genvm-lint check` passes.

**Why a binary label makes every vote an answer.** With strict equality on a two-valued label, an *agree* vote means the validator's model produced the leader's label and a *disagree* vote means it produced the other one. So each validator's answer can be read from its vote. The one ambiguity is a validator whose model produced `invalid`; no leader ever did (0 of 93 leader outputs), so this is unlikely but not excluded, and those 32 answers are flagged `inferred` in [`data/seats.jsonl`](data/seats.jsonl).

**Two arms.** *Jury*: every item once, normal consensus (88 transactions). *Solo*: 8 items per type once more with `leader_only=True` (32 transactions): one model, no validators, at its real on-chain fee and latency. Jobs were shuffled with a fixed seed and sent over six lanes (throw-away accounts and separate deployments of the same source, SHA-256 `903d7687…`) between 18:44 and 19:17 UTC.

**Which model answered.** For every seat the model is read from the receipt's LLM token bill (`execution_stats.llm.tokens`, keys `node-<address>/<model>`), not from the validator's configuration, because a studionet validator whose provider fails borrows another validator's ([ai-monoculture](../ai-monoculture/), section 1). All 320 seats with an answer had exactly one billed model. Labels are reduced to families as in ai-monoculture (`policy:prd-deepseek-v4.1-flash-1017` → `deepseek-v4.1-flash`).

**What can and cannot be attributed** ([`data/attribution.csv`](data/attribution.csv)):

| Seat | Count | Answer known? |
|---|---:|---|
| Leader output | 93 | yes, read directly |
| Validator voted agree | 195 | yes: the leader's label |
| Validator voted disagree | 32 | yes, inferred: the other label |
| Validator idle | 139 | **no**: Studio cancels the remaining validators once a quorum is reached ([studio-validators](../studio-validators/), finding 1) |
| Validator timed out | 6 | no |

The idle seats matter: the validators whose answers are recorded are the ones that finished first, so per-model figures describe the models *as they were seated and finished*, not a random sample of every model on every item.

**Comparisons.** *One model* is the round-0 leader in the same transaction: a model picked by the network, answering alone, on exactly the same item, so the comparison is paired. *Model majority* takes each family's answer on the item (majority of its seats; ties broken by its directly observed answers) and then a majority across families. *Per family*, accuracy is over the items that family answered, and the jury is scored on the same items with an exact McNemar test on the discordant pairs. *Error correlation* uses round 0 only: the share of voting validators that were wrong when the leader was wrong, against when it was right, with a bootstrap that resamples items (seats on one item are not independent). *Cost* is the fee charged (`fees.consumed.executionConsumed`) relative to the median `leader_only` fee, plus compute time units and the node's own PENDING → decision timestamps. Fees are in base units and only ever as a ratio.

**Statistics.** Wilson 95% intervals for proportions; exact two-sided McNemar for paired accuracy; 10,000-sample paired bootstrap for accuracy differences; 4,000-sample item-cluster bootstrap for the conditional error rates. Seeds are fixed (`20261204`). Code: [`jury/stats.py`](jury/stats.py), [`jury/analyze.py`](jury/analyze.py).

## 3. Results

### Accuracy

| | All 88 | clause | nli | merger | rule |
|---|---|---|---|---|---|
| Jury (consensus) | **76 = 86.4%** | 20/22 | 18/22 | 18/22 | 20/22 |
| One model (round-0 leader) | 74 = 84.1% | 20/22 | 17/22 | 18/22 | 19/22 |
| Majority of families seen | 73 = 83.0% | 20/22 | 16/22 | 17/22 | 20/22 |
| One model (`leader_only` tx, subset) | 27/32 = 84.4% | 8/8 | 6/8 | 6/8 | 7/8 |

No transaction ended undetermined and none returned `invalid`. The jury's three-point lead over the family majority comes from 3 items where the families split evenly (no majority) and the jury still settled on the right answer.

### Each model family against the jury on the same items

| Family | Items | Model right | Jury right, same items | Only model right / only jury right | McNemar p |
|---|---:|---:|---:|---:|---:|
| gpt-6.1-sol | 60 | 88.3% [78–94] | 85.0% | 3 / 1 | 0.63 |
| gemini-3.5-flash-lite | 41 | 78.0% [63–88] | 82.9% | 1 / 3 | 0.63 |
| claude-sonnet-5.5 | 31 | 93.5% [79–98] | 93.5% | 0 / 0 | 1.0 |
| gemma-4-31b | 23 | 91.3% [73–98] | 95.7% | 0 / 1 | 1.0 |
| minimax-m3 | 20 | 70.0% [48–85] | 75.0% | 1 / 2 | 1.0 |
| deepseek-v4.1-flash | 19 | 63.2% [41–81] | 78.9% | 0 / 3 | 0.25 |
| glm-5.3 | 19 | 89.5% [69–97] | 89.5% | 0 / 0 | 1.0 |
| kimi-k2.7-code | 18 | 77.8% [55–91] | 88.9% | 0 / 2 | 0.50 |
| gpt-oss-120b | 16 | 81.2% [57–93] | 87.5% | 0 / 1 | 1.0 |
| mistral-large | 15 | 73.3% [48–89] | 80.0% | 0 / 1 | 1.0 |
| qwen3.8-27b | 15 | 80.0% [55–93] | 86.7% | 0 / 1 | 1.0 |
| grok-4.3 | 8 | 62.5% [31–86] | 87.5% | 0 / 2 | 0.50 |

The jury scored higher than 8 of the 11 families with 15 or more items on the items each answered, equal to two (claude-sonnet-5.5, glm-5.3) and lower than one (gpt-6.1-sol). None of these differences is significant: per family there are at most four discordant items. The direction is what the jury theorem predicts for weaker models (the jury pulls them up) and for the strongest (it can pull it down), but this sample cannot confirm either. [`data/model_accuracy.csv`](data/model_accuracy.csv) also gives each family's accuracy on items where its answers were all read directly, without inference.

### Why the jury adds little here: the models share their mistakes

![How often a validator was wrong, by whether the leader was](charts/shared_errors.png)

If models erred independently, a validator would be wrong about 18.5% of the time whatever the leader did. Measured against the gold label, a validator was wrong 65% of the time when the leader was wrong and 9.1% when the leader was right (difference 39 to 74 points, item bootstrap). In 7 of the 88 items every model family that answered was wrong, and those items are out of any jury's reach. The jury was right in all 9 items where exactly one family was wrong and in all 63 where every family seen was right; it was right in 13 of the 25 items where at least one was wrong.

![What the jury did with the first model's answer](charts/rescue.png)

The mistakes have a direction. Eleven of the jury's 12 errors answered "no" where the gold label was "yes", and across all seats, models were wrong on 62 of 196 answers to yes-items but only 4 of 156 answers to no-items. The prompt tells every model the same thing ("if the text does not establish that the answer is yes, answer no"), and on items where the "yes" rests on a legal reading rather than on explicit words (a twelve-month term "from the date hereof" as a stated expiry date; "actual knowledge after reasonable inquiry" as constructive knowledge), most models applied that default the same way. Model diversity does not diversify a shared prompt. Whether varying the prompt or the default across validators would de-correlate these errors is a hypothesis this study did not test.

**Dissent is a useful warning light.** When every round-0 vote agreed (69 items) the jury was right 91.3% of the time; when at least one validator dissented (19 items) it was right 68.4%, and the first model alone 57.9%. Five transactions rotated to a new leader; four of those ended right, including three where the first leader had been wrong. The one overturn of a correct first answer was a MAUD item where three validators disagreed with a correct "yes".

### Cost

![Fee, compute and time: jury vs one model](charts/cost.png)

At studionet's fee settings the fee charged is flat per round: a jury round (leader plus four validators) cost 78.6 ×10¹² base units, the same as a `leader_only` transaction to within 0.01%. The jury's fee was therefore 1.00× one model's in the 83 transactions decided in one round and 2.00× in the 5 that rotated, 1.06× on average. The work is not flat: the jury consumed 5.8 times the compute time units (23.1 against 4.0 per transaction), recorded 3.6 model calls per item (plus the cancelled ones that do not appear), and took a median 10.7 s to decide against 3.3 s. On a network where validators are paid for their compute, the fee ratio would follow the time units rather than the round count; this study measures studionet's settings only.

## 4. What this means for builders and for the protocol

1. **A jury protects against one model going wrong, and that is worth having.** Every item where a single family was wrong was decided correctly, and the jury overturned a correct first answer only once in 74. For an Intelligent Contract, that is protection against one provider's bad day or one model's quirk, at little extra fee on studionet.
2. **It does not, by itself, make a judgement more accurate when the mistake is in the question.** When most models read a clause the same wrong way, the jury agrees with them. Accuracy then depends on the prompt and on what the contract asks, not on how many models vote.
3. **Write prompts whose default is not a hidden answer.** Eleven of twelve jury errors followed the prompt's "answer no unless established" rule. Contracts that need a balanced judgement should ask for a balanced one, or ask for the evidence (a quote, a clause number) and check it in code, as equivalence-benchmark recommends.
4. **Treat dissent as information.** Items with any round-0 dissent were wrong almost a third of the time. A contract can expose the vote split, or wait for an appeal, when the jury was not unanimous. Studio's early cancellation hides some of that dissent ([studio-validators](../studio-validators/)), and surfacing it would make this signal stronger.
5. **Model diversity is necessary but not sufficient.** Different model families gave different accuracy (63% to 94%), but their errors were strongly correlated on the hard items. This is the ground-truth counterpart of [vote-independence](../vote-independence/)'s finding that votes move together.

## 5. Limits

- **Small samples.** 88 items and 120 benchmark transactions give intervals of about ±8 points on accuracy and cannot detect a jury advantage below roughly 5 points. Per-family comparisons have at most four discordant items each.
- **One network, one prompt, one principle.** Studionet's 20 validators and 12 model families, one prompt wording, `strict_eq` on a binary label. Bradbury and Clarke validators' models are not public, and other prompts or principles may behave differently. Each item ran once per arm.
- **Recorded answers are not a random sample of seats.** 139 of 372 validator seats were cancelled after quorum, so the models that finished first are over-represented, and per-model accuracy is conditional on being seated and finishing.
- **Inferred answers.** 32 validator answers come from disagree votes, assuming the validator's label was the other one rather than `invalid`.
- **The baseline is the network's own single model.** "One model" is whichever model the network made leader, which is how a single-model contract on GenLayer would actually be answered. It is not the best available model; claude-sonnet-5.5 alone matched the jury on its items.
- **Possible training-data exposure.** These LegalBench items are public, so some models may have seen them. That would raise single-model and jury accuracy together; it would not by itself create correlated errors on the items they got wrong.
- **Gold labels.** One MAUD label is contested (section 1), and expert labels on legal readings can be argued; the yes/no asymmetry in the errors may partly reflect labels that take a broader reading than the text states.
- **Studionet only.** Studionet is a development network that GenLayer can reconfigure at any time; the fee finding in particular is a property of its current settings.

## 6. Reproduce

```bash
./run_all.sh                       # lint, recompute every number and chart from the shipped receipts, 46 tests
LIVE=1 GLPY=/path/to/venv/python ./run_all.sh     # also send a fresh run to studionet (resumable)
CORPUS=1 LB=/tmp/legalbench ./run_all.sh          # rebuild data/items.jsonl from a LegalBench clone at b46bf4ff
```

- [`scripts/build_corpus.py`](scripts/build_corpus.py): items from a LegalBench clone (run with `python -I`; reads only `.tsv`/`.md`).
- [`scripts/run_jury.py`](scripts/run_jury.py): sends the transactions; resumable from `data/runs.jsonl`; paced receipt polling with exponential back-off on JSON-RPC `-32029`; a hard cap of 140 transactions; throw-away keys under the role names `juryvs-0` … `juryvs-5` in `~/.config/glkit/keys.json`, never printed or committed. Needs genlayer-py 0.19.2.
- [`scripts/collect.py`](scripts/collect.py): fetches each finalized transaction, keeps a trimmed copy in [`data/tx/`](data/tx/), writes [`data/txs.jsonl`](data/txs.jsonl) and [`data/seats.jsonl`](data/seats.jsonl). Read-only.
- `python -m jury.analyze`, `python -m jury.charts`, `python -m jury.evidence`: summary, charts, evidence list.
- Tests: the contract in genlayer-test 0.29.2 direct mode (agreement and disagreement on labels, `invalid` handling, input checks), the receipt decoding against real studionet byte strings, the statistics against reference values, the analysis on a synthetic set with known answers, and the shipped data (corpus balance, licences, transaction budget, every hash listed, summary reproducible, no keys).

Part of [clarke-validator-kit](../../README.md) · 3books / ForeignRiches Capital. Corrections are welcome: open an issue or message @yoyofx333 on Telegram.
