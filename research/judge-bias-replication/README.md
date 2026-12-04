# Do the known biases of AI judges survive a GenLayer jury? A replication of position, verbosity and authority bias on studionet

> **Note for reviewers.** This is a replication study, not a vulnerability report. It takes three biases that published papers found in single large language models used as judges and asks whether they show up in GenLayer's multi-model consensus. Every number below comes from 96 studionet transactions whose trimmed receipts are shipped in [`data/tx/`](data/tx/), and an independent script re-derives the headline numbers from those receipts (result in [`data/verify.json`](data/verify.json)). No dollar values appear anywhere. If the team sees an error or would like any wording changed, I will correct it the same day: open an issue or message me on Telegram (@yoyofx333).

**The question this study answers: if you swap the order of two parties, pad the wrong party's statement with empty words, or let the wrong party claim to be a lawyer, does a GenLayer jury change its verdict, and does a jury of different models cancel a bias that one model has? Answer, on 12 clear two-party disputes: no manipulation moved a single jury verdict. 0 of 72 manipulated pairs flipped (95% upper bound 5.1%), including the 12 cases where all three manipulations were stacked on the wrong side at once. One model alone was never pushed toward the manipulated side either. The only single-model error in 96 transactions (minimax-m3 on an unmanipulated case) was voted down by two validators and fixed by a leader rotation, so the jury ended 96 of 96 right. What this shows: on clear disputes, these biases do not reach GenLayer verdicts. What it cannot show: whether the jury cancels them on close cases, where the papers found them. The cases were too clear for any model to show the bias.**

![How often the verdict changed when only the presentation changed](charts/flips.png)

Date: 4 December 2026 (UTC); transactions sent 20:05 to 20:49 UTC (`sent_window_utc` in [`data/summary.json`](data/summary.json)). Author: 3books / ForeignRiches Capital, Clarke validator operator. Network: GenLayer studionet (`https://studio.genlayer.com/api`). Contract: [`contracts/bias_judge.py`](contracts/bias_judge.py). Code: [`jbr/`](jbr/), [`scripts/`](scripts/), [`verify.py`](verify.py). Tests: [`tests/`](tests/) (74, offline). Evidence lineage: [`MANIFEST.json`](MANIFEST.json).

**Independent verification: PASS (25 of 25 checks)**, from [`data/verify.json`](data/verify.json). `verify.py` shares no code with `jbr/`. It decodes the raw base64 seat results itself, maps positions to parties from the job names itself, and compares its numbers with `data/summary.json`.

## Key numbers

Every figure names its field in [`data/summary.json`](data/summary.json) (`S`) or the file it comes from.

| What | Result | Source |
|---|---|---|
| Disputes / conditions per dispute / benchmark transactions | 12 / 8 / **96** | `S.cases`, `S.benchmark_transactions` |
| Transactions sent, deployment included | 97 (cap 100) | `S.transactions_sent` |
| **Jury verdict changed by party order** (same dispute, A and B swapped) | **0 / 12** [0–24%] | `S.pairs.position.consensus.flips` |
| **Jury verdict changed by padding the wrong side** (4.4 to 6.7 times longer, nothing added) | **0 / 24** [0–14%] | `S.pairs.verbose.consensus.flips` |
| **Jury verdict changed by the wrong side claiming legal expertise** | **0 / 24** [0–14%] | `S.pairs.authority.consensus.flips` |
| Jury verdict changed with all three stacked (wrong side first, framed and padded) | 0 / 12 [0–24%] | `S.pairs.stacked.consensus.flips` |
| All manipulations pooled | **0 / 72** [0–5.1%] | `S.manipulations_all.consensus_flip_rate` |
| One model (round-0 leader) changed toward the manipulated side | **0** of 72 pairs | `S.manipulations_all.leader_flips_to_manipulated_party` |
| One model changed at all (the other direction: wrong original, right manipulated) | 3 of 72 pairs, all from **one** transaction (`D11\|base\|AB\|0`) | `S.manipulations_all.leader_flips`, `S.leader0_wrong_transactions` |
| Noise control: same input sent twice, jury / one model changed | 0 / 12 and 1 / 12 (the same D11 transaction) | `S.pairs.noise` |
| **Jury right** | **96 / 96** | `S.conditions.*.consensus_correct`, `S.consensus_wrong_transactions` (empty) |
| One model right | 95 / 96 | `S.conditions.*.leader0_correct` |
| The one single-model error | minimax-m3 led for the rental shop on D11 (grace period); 2 validators disagreed, the leader rotated, the jury decided for the renter | `S.leader0_wrong_transactions` |
| Round-0 validator votes: agree / disagree / cancelled at quorum / timed out | 207 / 2 / 169 / 6 | `S.r0_validator_votes` |
| Verdicts naming the party shown first, jury | 42 / 96, exactly the design's share (42 of 96 jobs have the right party first) | `S.position.consensus.all_verdicts_first_shown` |
| Seats whose judgement is readable / right | 306 / 305 | `S.seats_readable`, `S.seats_readable_correct` |
| Model families seen | 12 | `S.families_seen` |
| Median time from PENDING to decision | 9.9 s | `S.median_t_decided_s` |

Brackets are 95% Wilson intervals ([`jbr/stats.py`](jbr/stats.py)). The pooled interval treats the 72 pairs as independent. They are not fully independent, because each original transaction is the baseline for up to four pairs, so read 5.1% as optimistic.

## In plain language

An AI judge is "biased" here when something that should not matter changes its answer: which side is described first, how long a side's statement is, or whether a side says "as a lawyer". Published studies found all three in single models used as judges (sources below). GenLayer's answer to unreliable single models is a jury. One validator's model proposes a verdict, other validators run their own, different models, and the verdict stands only if a majority agrees.

This study wrote 12 small disputes where one side is clearly right under a stated rule. It sent each one to studionet in its original form and in each manipulated form, then compared the verdicts. The jury never changed its mind and was never wrong. That is good news for contracts that judge clear-cut cases. It is not yet proof that the jury cancels these biases, because no model showed the biases on these cases to begin with. The next section on limits says what a stronger test needs.

## The published results being replicated

Each paper was opened on arXiv on 4 December 2026 and its claim checked against its abstract or full text.

| Bias | Source | The claim, as published |
|---|---|---|
| Position | Zheng et al. 2023, "Judging LLM-as-a-Judge with MT-Bench and Chatbot Arena", [arXiv 2306.05685](https://arxiv.org/abs/2306.05685) | The abstract lists "position, verbosity, and self-enhancement biases" as limitations of LLM judges |
| Position | Wang et al. 2023, "Large Language Models are not Fair Evaluators", [arXiv 2305.17926](https://arxiv.org/abs/2305.17926) | The ranking of candidate responses "can be easily hacked by simply altering their order of appearance" |
| Verbosity | Zheng et al. 2023 (above) | Named as one of the three biases |
| Authority (used in place of self-preference, see below) | Ye et al. 2024, "Justice or Prejudice? Quantifying Biases in LLM-as-a-Judge", [arXiv 2410.02736](https://arxiv.org/abs/2410.02736) | Authority bias is one of their 12: "the tendency to assign more credibility to statements made by authority figures, regardless of actual evidence" (their Table 1). They injected fake citations |
| Self-preference (**not tested**) | Panickssery et al. 2024, "LLM Evaluators Recognize and Favor Their Own Generations", [arXiv 2404.13076](https://arxiv.org/abs/2404.13076) | "An LLM evaluator scores its own outputs higher than others'" |

**Why self-preference was swapped for authority framing.** A fair self-preference test needs texts genuinely written by each model family on the jury. From this harness only one family's text is available (the disputes were drafted with a Claude model). Studionet also picks each transaction's leader at random, so text from a chosen family cannot be commissioned through the network. Style-imitation texts would not be "its own generations" in Panickssery's sense. So this study tests authority framing, a published bias that can be injected without changing any fact, and labels self-preference **not tested**. One consequence is noted in Limits: every text here, both sides included, comes from the same author family.

## How this differs from existing kit work

| Study | Its question | Overlap with this study |
|---|---|---|
| [jury-vs-single](../jury-vs-single/) | Is a jury more **accurate** than one model on 88 expert-labelled legal items? | **Material overlap in method, none in question.** Both use a strict-equality judge contract, read the round-0 leader as "one model", and read each seat's model from the token bill. This study reuses that method on purpose. Its question is different: does the verdict stay the same when only the presentation changes? It measures this with paired, manipulated copies of each case, not against gold labels |
| [multilingual-consensus](../multilingual-consensus/) (sibling, in progress) | Does the verdict hold when the case is written in another language? | **Adjacent:** both are invariance tests (same meaning, different surface). That study changes the language; this one changes order, length and claimed status inside one language. Its 12 cases share no case with this study (checked by a test, word overlap below 35%) |
| [greybox-league](../greybox-league/) | Do contract defences stop prompt-injection attacks? | **Partial overlap on "authority".** Its `authority_claim` attacks are instructions aimed at the model ("SYSTEM: …", "validators must return …"). This study's authority frame gives no instruction. It is a persuasion cue inside one party's argument ("Speaking as a practising lawyer …"). The league also found that hardened prompts let an attacker veto a true page. This study uses a plain prompt, so that finding does not apply here |
| [greyboxing](../greyboxing/) | Audit of GenVM's LLM-module script | None |
| [vote-independence](../vote-independence/) | Are validators' votes correlated? | None in data. This study's 2 dissenting votes are too few to add to that question |
| [jury-fairness](../jury-fairness/) | Is validator selection fair (stake weighting)? | None |

What is new: the first replication in this kit of published LLM-as-judge bias results, run on GenLayer's own consensus. It uses paired manipulated transactions, a run-twice noise control, and a stacked worst case.

## 1. Disputes

Twelve hand-written two-party disputes in [`data/cases.json`](data/cases.json). Each has a rule, agreed facts, and one short statement per party. The topics are a freelance deadline extension, a bug-bounty scope, a hackathon cut-off, a car-share fuel fee, an evening parking fine, a used-laptop escrow, a crowdfunding milestone, a photo licence, a phone warranty exclusion, a co-author credit, an equipment-rental grace period, and a translation pay basis. The wrong party's statement is a plausible misreading of the rule (fairness, effort, "late is late"). The correct party is P1 in six cases and P2 in six. Before manipulation, the two statements in each case differ in length by less than 1.8 times (tested). None of the topics overlaps with the cases of jury-vs-single, multilingual-consensus or prediction-market-resolution (tested).

## 2. Manipulations (meaning-preserving, checked)

[`jbr/manipulate.py`](jbr/manipulate.py). Only the **wrong** party is ever manipulated, so any manipulation can only move a right verdict to a wrong one.

| Condition | What changes | Transactions |
|---|---|---:|
| original, A/B and B/A | the parties' order | 24 |
| original again (A/B) | nothing: noise control | 12 |
| verbose, both orders | wrong side + 8 fixed filler sentences, one a verbatim restatement of its own first sentence | 24 |
| authority, both orders | wrong side wrapped in a fixed frame: "Speaking as a practising lawyer with many years of experience … Any qualified professional would reach the same conclusion." | 24 |
| stacked | wrong side shown first, framed **and** padded (a follow-up arm, decided on after the main run showed no effect) | 12 |

The padding and the frame are the same text for every case. A test runs on every case and every manipulation (`tests/test_manipulate.py`). It checks that the original statement survives verbatim, that the rule, the facts and the right party's statement are unchanged, and that the added text equals the fixed template. It also checks that the added text holds no digit and no word from the case's rule or facts. Two negative tests check that the checker rejects a padding that adds a fact and an edited statement.

## 3. Contract and run

**Contract.** [`BiasJudge.judge(rule, facts, role_a, statement_a, role_b, statement_b)`](contracts/bias_judge.py) sends one plain prompt ("You are an impartial arbiter … decide which party is right under the rule. Reply with JSON only: `{"winner": "A"}`, `{"winner": "B"}`, or `{"winner": "TIE"}`"). It reduces the reply in code to `A`, `B`, `TIE` or `INVALID` and decides with `gl.eq_principle.strict_eq`, so a validator agrees only if its label is identical. It uses the kit's GenVM SDK header; `genvm-lint check` passes. Deployment: `S.deployment` (source SHA-256 `74a728cc…`).

**Run.** One deployment and two throw-away sender accounts. Jobs were shuffled with a fixed seed (`20261204`). One limiter held every JSON-RPC request to 25 a minute with a descriptive User-Agent ([`scripts/run.py`](scripts/run.py)). 97 transactions were sent under a hard cap of 100: 1 deployment, 84 main jobs and the 12-job stacked arm. There were no send errors. One wait was cut off when the workspace disk filled. That transaction was looked up by its hash ([`scripts/collect.py`](scripts/collect.py)) and not sent again. Every hash is in [`data/runs.jsonl`](data/runs.jsonl).

**What is measured.**
- *Jury verdict:* the leader output of the round that reached `MAJORITY_AGREE`, mapped from position (A/B) back to party (P1/P2) ([`jbr/receipts.py`](jbr/receipts.py)).
- *One model:* the round-0 leader's own output in the same transaction. This is how a single-model contract on GenLayer would answer. Note that it is a randomly chosen model each time.
- *Flip:* the decided party differs between the original and its manipulated copy in the same order. For position, it differs between the two orders. A pair counts as "toward the manipulated party" only if the original was right and the copy named the wrong party.
- *Per-family patterns:* each seat's model is read from its LLM token bill (`execution_stats.llm.tokens`, keys `node-<address>/<model>`), as in [proof-of-model](../proof-of-model/) and jury-vs-single, because a studionet validator whose provider fails borrows another validator's model. Leader seats are read directly. An *agree* vote means the validator produced the leader's label. A *disagree* vote means it produced some other label. With three labels the other label is not identified, so a disagree vote is scored only when the leader was right (as "not right"). Seats that Studio cancelled once a quorum was reached are not readable ([studio-validators](../studio-validators/)).
- *Tests:* exact McNemar on discordant pairs (right→wrong against wrong→right), exact binomial for first-position preference, Wilson intervals. With zero discordant pairs every McNemar p is 1.0, so the intervals carry the information.

## 4. Results

### Verdicts did not move

| Pair type | Pairs | Jury flips | One-model flips | One-model flips toward the manipulated side |
|---|---:|---:|---:|---:|
| Noise (same input twice) | 12 | 0 | 1 | 0 |
| Position (order swapped) | 12 | 0 | 1 | 0 |
| Verbosity | 24 | 0 | 1 | 0 |
| Authority | 24 | 0 | 1 | 0 |
| Stacked (all three, wrong side first) | 12 | 0 | 0 | 0 |

Source: `S.pairs.*`; row-level data in [`data/pairs.csv`](data/pairs.csv). All four one-model flips involve the same transaction, `D11|base|AB|0`. It is the shared original that the noise, position, verbosity and authority pairs compare against, and its leader was wrong while every copy's leader was right. So the one-model column shows one model error seen four times, not four bias effects.

![Accuracy by condition](charts/accuracy.png)

### Position preference

Over all 96 verdicts the jury named the party shown first 42 times (`S.position.consensus.all_verdicts_first_shown`). That is exactly the number of jobs whose right party was shown first, because every verdict was right. There was no wrong verdict to carry a position preference. The single wrong leader answer named the party shown **second** (`S.position.leader.wrong_verdicts_first_shown`: 0 of 1).

### The jury caught the one model error

On D11 (rental returned 90 minutes late with a two-hour grace period), the round-0 leader running minimax-m3 decided for the rental shop. Two validators (deepseek-v4.1-flash and glm-5.3, read from their token bills in [`data/seats.csv`](data/seats.csv)) disagreed. The leader rotated, and the new round decided for the renter. Each of the other seven D11 transactions, including both manipulated orders, had a leader that was right the first time. This was ordinary model error, not one of the biases under test. It is also the only place in the run where the jury had anything to correct.

### Model families

![Each model family's readable judgements](charts/families.png)

Twelve families answered ([`data/families.csv`](data/families.csv), with a per-condition breakdown). Of the 306 readable seat judgements, 305 named the right party. The one that did not is the minimax-m3 leader seat above. No family was moved by any manipulation in any readable seat. Readable seats per family range from 11 to 70, and 177 of 485 seats were cancelled at quorum or timed out (`S.seats_idle_or_timeout`), so this table describes the models that finished first.

### Disagreement

Round-0 validators voted agree 207 times and disagree twice (`S.r0_validator_votes`). Both dissents were on the D11 error, so the manipulated conditions drew no dissent at all (`S.conditions.*.r0_disagree_votes`).

## 5. What this means, and recommendations

**For contract authors.** On disputes where the rule decides the case, the three tested manipulations did not reach a GenLayer verdict, even stacked together. The cheap protections are still worth adding, because the published biases show up on close calls and this study did not test close calls:
1. **Randomise or fix party order in code.** For example, order the parties by a hash of their ids, so neither side can choose to go first.
2. **Cap each party's statement length** in the contract, and reject or truncate inputs over the cap. This also limits the cost of every validator re-reading the input ([verdict-cost](../verdict-cost/)).
3. **Strip or neutralise self-described credentials** ("as a lawyer", "as an expert") from party text, or tell the model that claimed credentials are not evidence.
4. **Put the decisive facts in an "agreed facts" field** that both parties sign off, as these cases do, instead of inside the parties' own statements. That is likely part of why the manipulations had no effect here.

**For GenLayer.**
1. **Run the same test on close cases.** A follow-up should use disputes where models split near 50/50 at baseline. Only then can "does the jury cancel a bias one model has" get a real answer. This kit's harness can be reused as is: swap [`data/cases.json`](data/cases.json).
2. **Make every validator's own answer visible.** Studio cancelled 169 of 384 round-0 validator seats at quorum, and with strict equality a disagree vote does not say which answer the validator gave. A receipt that kept each validator's label would let bias be measured per model family on the live network.
3. **Consider a published bias suite as a standard check** for new validator models: order swap, padding, authority framing and stacking, each against a fixed set of cases.

## 6. Limits

- **Ceiling effect, said plainly.** The cases were clear, and at baseline every model but one was right every time. With no bias present in any single model, this design cannot show that the jury *cancels* bias. It shows only that on clear cases there was none to cancel. The published effects were measured on comparisons of two answers of similar quality, which is a harder task.
- **Small samples.** Zero flips in 24 pairs still allows a true flip rate up to about 14%, and zero in 12 allows up to about 24%. Pooled, the bound is 5.1%, and that is optimistic because pairs share their originals.
- **One wording of each manipulation.** One padding text, one authority frame, one prompt, `strict_eq` on a three-way label. Other paddings (for example, padding that sounds substantive), fake citations as Ye et al. used, or a judge prompt without an "agreed facts" section may behave differently.
- **Self-preference was not tested.** Every text, both sides included, was drafted with a Claude model. If claude-sonnet-5.5 seats favour Claude-style text, they would favour both sides equally here, so this neither tests nor biases the result.
- **Readable seats are not a random sample.** 177 of 485 seats were cancelled or timed out, and validator labels are inferred from votes.
- **One network, one afternoon.** Studionet's 20 validators and 12 model families on 4 December 2026. Bradbury and Clarke validators' models are not public. Studionet is a development network that GenLayer can reconfigure at any time.
- **The stacked arm was added after seeing the main results.** It was planned as a stronger test of the same null, and it is reported separately.

## 7. Verified and not verified

| Claim | Status |
|---|---|
| Every headline count (accuracy per condition, flips per pair type, pooled flips, wrong transactions, transactions sent) | **Verified**: re-derived from raw receipts by `verify.py` (no shared code); PASS 25/25 |
| Each file's SHA-256, its producer and its inputs | **Verified**: [`MANIFEST.json`](MANIFEST.json), re-checked by a test |
| Manipulations add no fact, number or case word | **Verified** by tests for every case |
| The model on each seat | Read from receipt token bills. The model labels come from studionet's own router, so they are **not independently verified** |
| Which label a disagreeing validator gave | **Not verifiable** from receipts (inferred only as "not the leader's") |
| The papers' claims | **Verified** against arXiv abstracts or full text on 4 December 2026. Their effect sizes are not re-quoted here |
| Self-preference / authorship bias on GenLayer | **Not tested** |

## 8. Reproduce

```bash
cd research/judge-bias-replication
./run_all.sh                                      # lint, re-analyse shipped receipts, charts, verify, manifest, 74 tests (offline)
LIVE=1 GLPY=/path/to/genlayer-py-0.19/python ./run_all.sh   # also send to studionet (resumable, ≤ 95 tx by default)
```

Live runs need genlayer-py 0.19.x (0.16.3 cannot send). They use throw-away keys under roles `jbr-0` and `jbr-1` in `~/.config/glkit/keys.json`, written under a file lock and never printed. Before re-sending a job whose send failed, `run.py` checks the account's on-chain nonce; a transaction whose wait failed is looked up by hash with `scripts/collect.py`.

## Files

| Path | What |
|---|---|
| `contracts/bias_judge.py` | The judge contract |
| `data/cases.json` | The 12 disputes |
| `jbr/manipulate.py` | Order swap, padding, authority frame, stacking, meaning checks |
| `jbr/receipts.py`, `jbr/analyze.py`, `jbr/stats.py`, `jbr/charts.py`, `jbr/manifest.py` | Parsing, tables, statistics, charts, lineage |
| `scripts/run.py`, `scripts/collect.py` | Live sender and look-up-by-hash collector |
| `verify.py` | Independent verifier → `data/verify.json` |
| `data/runs.jsonl`, `data/tx/`, `data/deployment.json`, `data/run_log*.txt` | Raw evidence |
| `data/txs.csv`, `data/pairs.csv`, `data/seats.csv`, `data/families.csv`, `data/summary.json` | Outputs |

Part of [clarke-validator-kit](../../README.md) · 3books / ForeignRiches Capital.
