# What does a trustworthy AI verdict cost? The LLM compute bill of one finalized GenLayer decision, against one API call and against people

> **Note for reviewers.** This is a unit-economics study, not a pricing claim about GenLayer. It sends no transactions: it re-reads 408 studionet transactions this kit already saved, rebuilds every LLM call they made, and prices those calls at the public list prices of the models the validators actually used, read on December 4, 2026. Dollars appear only for third-party LLM compute, GPU rental and published human dispute fees. **Nothing here puts a dollar value on GEN, on validator rewards or on on-chain fees**; on-chain fees stay in base units and rounds, as in the studies linked below. If the team sees an error or would like any wording changed, I will correct it the same day: open an issue or message me on Telegram (@yoyofx333).

**The question only this study answers: what does it cost, in real dollars of LLM tokens, to get one decision that five independent AI validators agreed on, and is that cheap or expensive next to the alternatives? Answer: a GenLayer verdict on a 2,000-token dispute costs about 1.4 cents of LLM compute. That is 6 times one plain API call, and 1/2,100 of the cheapest California small-claims filing fee ($30). Measured on 408 real studionet transactions, a short verdict cost between $0.0004 and $0.0074, and all 408 together cost $0.81. The cost is set almost entirely by how a contract checks its answer: a code validator brings a verdict down to the price of a single call (1.0x), while `strict_eq` on free text used all four rounds and 16 LLM calls per transaction and produced no verdict at all (0 of 24).**

![What one decision costs: a single LLM call, a GenLayer verdict, and published human dispute fees](charts/cost_ladder.png)

Date: December 4, 2026 (UTC). Networks: studionet receipts (chain 61999) for measured calls; Bradbury (chain 4221) rates from earlier studies for rotations, appeals and load. Author: 3books / ForeignRiches Capital, Clarke validator operator. Code: [`verdictcost/`](verdictcost/) (Python), [`scripts/count_tokens.js`](scripts/count_tokens.js). Data: [`data/`](data/). Charts: [`charts/`](charts/). Tests: [`tests/`](tests/) (24, offline).

## Key numbers

| What | Number | Kind |
|---|---:|---|
| **One GenLayer verdict, reference case** (2,000-token evidence, `prompt_comparative`, 5 seats, studionet model mix, Bradbury's rotation rate, no appeal) | **$0.0143** | modelled from measured inputs |
| ...the same job as one plain API call | $0.0024 (verdict = **6.0x**) | modelled |
| ...human alternative: California small-claims filing fee, claim up to $1,500 | $30 = **2,100 verdicts** | published fee |
| ...AAA consumer arbitration, all forum fees plus 2 arbitrator hours | $2,600 = 182,000 verdicts | published fees + assumed hours |
| Studionet transactions re-read / LLM calls rebuilt and priced | 408 / **1,965** | measured |
| Measured cost per finalized verdict, the 13 cells that used an LLM and finalized | **$0.0004 to $0.0074** | measured |
| All 408 transactions together | **$0.81** | measured |
| `strict_eq` on free-text summaries: verdicts / cost per transaction | **0 of 24** / $0.0073 (16 LLM calls, 4 rounds) | measured |
| Verdict with a code validator (`run_nondet`, checks in code) | **1.0x** one call ($0.0024) | modelled |
| Same, cheapest model seen on studionet (gpt-oss-120b) | **$0.00007** | modelled |
| Appeals on 2% / 10% / 25% of verdicts (comparative) | +5% / +26% / **+64%** | modelled |
| Worst realistic stack (free-text rotations, 25% appeals, 45-seat re-votes, 1,500 thinking tokens per call) | $0.23 (16x reference) | modelled |
| Studionet seat-weighted model price (12 families, 2,037 answering seats) | $0.98 in / $4.99 out per million tokens | computed from list prices |
| Validator seats Studio cancelled at quorum (ran nothing, cost nothing) | 898 of 3,066 (29%) | measured |
| Bradbury load per validator / self-hosting a GPU instead of an API at that load | 2.9 seats an hour / **343x** more expensive | measured / modelled |
| Parametric model vs measured cells (11 cells, same inputs) | 0.78 to 1.04 | check |

"Measured" means counted from saved studionet receipts and rebuilt prompts. "Modelled" means the parametric verdict model in section 3, fed with measured rates and sizes; every assumption is listed there. "Published" means a price or fee read on an official page on December 4, 2026 ([`data/prices.json`](data/prices.json), [`data/human_fees.json`](data/human_fees.json)).

## In plain language

When a GenLayer contract asks an AI a question, one validator (the leader) asks its model and proposes an answer. Four more validators then check it, each with its own model. How they check is the contract's choice: re-run the question and compare exactly (`strict_eq`), re-run it and ask a model whether the two answers mean the same (`prompt_comparative`), ask a model whether the leader's answer fits the evidence (`prompt_non_comparative`), or check the answer in ordinary code (`run_nondet` with a code validator). If they disagree, a new leader tries again (a rotation), up to three times. Anyone can appeal an accepted answer to a larger, fresh committee.

Every one of those model calls is billed by an AI provider, per token. This study adds them up for real transactions, puts the bill in dollars at today's list prices, and compares it with the two things a buyer would otherwise use: one call to one model (cheap, but one model's opinion), or a person (trusted, but slow and priced in tens to thousands of dollars).

## How this differs from existing kit work

No other study in this kit converts consensus into dollars of LLM compute or compares it with a non-blockchain alternative.

| Study | Its question | Its unit | What this study adds |
|---|---|---|---|
| [validator-earnings](../validator-earnings/) | How Bradbury's GEN rewards are divided among validators | GEN | Nothing on rewards. This study is about the validators' third-party *costs* per verdict, in dollars, and never prices GEN |
| [fee-split](../fee-split/) | Whether on-chain fees follow the 85/10/5 split | fee base units | The off-chain bill that on-chain fees do not show |
| [timeout-economics](../timeout-economics/), [appeal-economics](../appeal-economics/) | Who pays and who is paid on-chain when transactions time out or are appealed | GEN / event units | Reuses their counts (committee sizes, re-vote sizes) only as inputs, to price the LLM calls an appeal triggers |
| [fee-estimate-accuracy](../fee-estimate-accuracy/), gas-simulator studies | Whether the SDK's fee estimate and the Labs simulator match what the network charges | base units | Fees are out of scope here; tokens and dollars are in |
| [equivalence-benchmark](../equivalence-benchmark/) | Which equivalence principle reaches consensus, how fast, and with what on-chain fee | rounds, seconds, base units | Reuses its 408 transactions as raw material, rebuilds the prompts of every seat, and prices them. That study said, in its limits, that it "could not measure what an LLM judgement costs the validator operator in tokens or money"; this is that measurement |
| [ai-monoculture](../ai-monoculture/) | Which model providers consensus depends on | seats | Reuses its seat counts per model family as the weights of the price mix |

What is new: token-level accounting of every seat, list-price conversion, the single-call / self-hosted / human comparisons, the appeal-rate sensitivity in dollars, and the break-even points.

## 1. Data and method

**Transactions.** The 408 measured transactions of the [equivalence-benchmark](../equivalence-benchmark/) (studionet, December 4, 2026, 02:34 to 03:57 UTC): four jobs (a BTC price read, a support-ticket label, a 40-word summary, a contract notice period with a quote), each under every equivalence principle GenVM v0.2.16 offers, 24 times. Each saved record holds every round's leader result, the leader's own check, every validator's vote, the model each seat used, and each seat's processing time.

**Which seats made calls (measured).** Studio runs the leader, then the leader again as a validator, then four validators: six seats per round, 3,066 seats in all. A seat counts as having called its model if it ran (processing time above zero). The 898 seats with zero time (892 that Studio cancelled once the outcome was fixed, recorded `idle` with `CONSENSUS_VALIDATOR_QUORUM_REACHED`, and 6 zero-time timeouts) made no call. Bradbury does not cancel seats this way: 1,149 + 6 of its 1,196 vote slots in a nine-hour sample voted ([bradbury-consensus](../bradbury-consensus/)), so the Bradbury-style model below charges every seat.

**Which calls each seat makes (read from code).** From the benchmark contract and the GenVM v0.2.16 SDK (`genlayer/gl/eq_principle.py`):

| Principle | Leader | Each validator |
|---|---|---|
| `strict_eq` | the task | the task again |
| code validator (`run_nondet`) | the task | nothing, or the task again if the code asks for it (the extraction validator re-runs it after checking the quote) |
| `prompt_comparative` | the task | the task again, then a judge call comparing the two answers (`EqComparative` template) |
| `prompt_non_comparative` | the task, wrapped in the `EqNonComparativeLeader` template | one judge call that reads the evidence and the leader's answer (`EqNonComparativeValidator`) |

For the price task the "task" is a web read with no LLM, so strict, canonical and code checks of a price make no LLM call at all.

**Prompts and tokens (rebuilt exactly).** Every prompt is rebuilt character for character: the contract's own prompt text, the benchmark's input texts (imported from its corpus file), GenVM's templates (pinned verbatim from the v0.2.16 source in [`data/genvm_templates.json`](data/genvm_templates.json), with the "respond with a valid json object" system line GenVM adds to JSON prompts). Tokens are counted exactly with OpenAI's `o200k_base` tokenizer ([`scripts/count_tokens.js`](scripts/count_tokens.js), cached by text hash in [`data/token_counts.json`](data/token_counts.json); 0 texts missing).

**Outputs (partly assumed).** A leader's output is rebuilt from the value in its receipt (the summary text, `{"label": ...}`, `{"days": ..., "quote": ...}`, the price with two decimals). A validator re-running the task is assumed to answer at the same length as that round's leader. A judge's verdict is assumed to be 30 tokens (`{"reason": "...", "result": true}`); receipts do not keep it. Hidden reasoning tokens are set to zero in the measured numbers and varied in section 4.

**Prices (published).** The model on each seat is read from its receipt (`policy:prd-gpt-6.1-sol` is `gpt-6.1-sol`) and priced at its list price, standard tier, read December 4, 2026:

| Model | $ per M in / out | Source |
|---|---|---|
| gpt-6.1-sol | 2.00 / 10.00 | OpenAI, [developers.openai.com/api/docs/pricing](https://developers.openai.com/api/docs/pricing.md) |
| claude-sonnet-5.5 | 2.00 / 10.00 | Anthropic, [platform.claude.com pricing](https://platform.claude.com/docs/en/about-claude/pricing.md) |
| gemini-3.5-flash-lite | 0.30 / 2.50 | Google, [ai.google.dev/pricing](https://ai.google.dev/pricing) (output includes thinking tokens) |
| grok-4.3 | 1.25 / 2.50 | xAI, [docs.grok.com](https://docs.grok.com/developers/models/grok-4.3) |
| deepseek-v4.1-flash-1017 | 0.30 / 1.20 | DeepSeek, [api-docs.deepseek.com](https://api-docs.deepseek.com/quick_start/pricing) (peak rate; the benchmark ran at peak) |
| mistral-large-2512 | 0.50 / 1.50 | [OpenRouter](https://openrouter.ai/mistralai/mistral-large-2512/pricing), Mistral as provider (no longer on Mistral's own page) |
| kimi-k2.7-code | 0.60 / 3.00 | [OpenRouter](https://openrouter.ai/moonshotai/kimi-k2.7-code) |
| minimax-m3 | 0.23 / 0.96 | [OpenRouter](https://openrouter.ai/minimax/minimax-m3/pricing) |
| glm-5.3 | 0.0697 / 1.40 | [OpenRouter](https://openrouter.ai/z-ai/glm-5.3) |
| qwen3.8-27b | 0.035 / 1.50 | [OpenRouter](https://openrouter.ai/qwen/qwen3.8-27b/providers) |
| gemma-4-31b-it | 0.10 / 0.34 | [OpenRouter](https://openrouter.ai/google/gemma-4-31b-it/pricing) |
| gpt-oss-120b | 0.03 / 0.15 | [OpenRouter](https://openrouter.ai/openai/gpt-oss-120b/pricing) (listed default; weighted average paid 0.11 / 0.38) |

OpenRouter is used where the maker has no page for that exact model id; 4 of studionet's 20 validators reach their models through OpenRouter ([ai-monoculture](../ai-monoculture/)). Weighted by the 2,037 answering seats per family in 906 studionet receipts, the mix is **$0.98 in / $4.99 out per million tokens**. Reference rows used for levers: claude-haiku-4.5 (1 / 5) and gemini-2.5-flash (0.30 / 2.50), both in GenVM's default backend list; claude-haiku-5.5 and gpt-6-luna (0.10 / 0.50), the small models on the same official pages.

## 2. Measured: what 408 real transactions cost

![Measured cost per 1,000 verdicts by task and principle](charts/measured_cells.png)

| Task / principle | Calls per tx | Tokens in / out per tx | $ per verdict | x one call |
|---|---:|---:|---:|---:|
| classify / strict | 4.2 | 312 / 25 | 0.00040 | 4.2 |
| classify / comparative | 7.9 | 1,328 / 130 | 0.00219 | 22.5 |
| classify / non-comparative | 4.1 | 1,476 / 95 | 0.00175 | 27.0 |
| extract / strict on day count (canonical) | 4.0 | 473 / 143 | 0.00102 | 4.0 |
| extract / code validator | 4.0 | 478 / 144 | 0.00125 | 3.2 |
| extract / comparative | 7.1 | 1,589 / 235 | 0.00261 | 8.3 |
| extract / non-comparative | 4.2 | 1,705 / 125 | 0.00222 | 10.3 |
| price / code, strict or canonical | **0** | 0 / 0 | **0** | no LLM needed |
| price / comparative | 3.0 | 961 / 91 | 0.00123 | (a single call needs no LLM) |
| price / non-comparative | 4.2 | 1,481 / 99 | 0.00178 | (same) |
| summarize / code validator | 1.25 | 157 / 230 | **0.00073** | **1.4** |
| summarize / non-comparative | 4.9 | 2,182 / 170 | 0.00295 | 7.9 |
| summarize / comparative | 12.8 | 3,236 / 559 | 0.00739 | 15.2 |
| summarize / strict | 16.3 | 2,048 / 888 | **no verdict** (0 of 24; $0.0073 spent per tx) | infinite |

Every row is 24 transactions; full table in [`data/cells.csv`](data/cells.csv), every transaction in [`data/per_tx.csv`](data/per_tx.csv). "x one call" divides by one call of the bare task prompt answered with the final leader's answer at the final leader's model.

Three things stand out:

1. **LLM judges cost more than the job they judge, when the job is short.** On a one-word classification, the judge templates (279 to 291 tokens of instructions) dwarf the 30-token task, so `prompt_comparative` and `prompt_non_comparative` cost 22 to 27 times one call against 4.2 for `strict_eq`. On longer inputs the overhead fades (section 4).
2. **Checking in code is nearly free.** The summary's code validator (length and "every number appears in the source") made no LLM call on any validator. A verdict cost 1.4 times one call, and the 0.4 is the extra rounds it forced by rejecting bad leader output.
3. **`strict_eq` on free text burns money and returns nothing.** Every summary under strict comparison used all four rounds, 16 LLM calls on average, and ended undetermined.

## 3. The verdict model

To move from these short benchmark tasks to a realistic dispute, [`verdictcost/model.py`](verdictcost/model.py) prices one verdict from its parts:

- **Per round:** the leader's task call, plus each validating seat's calls for the chosen principle (the table in section 1), on a committee of 5 (Bradbury: 235 of 238 rounds had 5 seats). Every seat runs, as on Bradbury. Template overheads are the exact token counts of GenVM's templates.
- **Rotations:** a round fails with probability *q*; up to 3 rotations; a transaction with 4 failed rounds yields no verdict. *q* = 0.6% from Bradbury (30 leader rotations in 4,988 transactions, [consensus-timing](../consensus-timing/)) or the round-1 failure measured on free text on studionet (17% to 21%, 100% for `strict_eq`).
- **Appeals:** a share *a* of verdicts is appealed to 7 fresh validators (N + 2, as in 617 of 681 appeals on chain 4221, [appeal-economics](../appeal-economics/)). An assumed half of appeals succeed (the retired deployment's scripted appeals: 63%), each triggering a new round of 11 seats (the documented size) or 45 (what the retired deployment ran).
- **Reference dispute (assumed):** 2,000 evidence tokens, 120 instruction tokens, a 60-token answer, 30-token judge verdicts, studionet's price mix, no hidden reasoning.

**Check.** Fed the measured cells' own sizes, idle shares and failure rates, the model reproduces the measured cost of 11 LLM cells within 0.78 to 1.04 ([`data/model_check.csv`](data/model_check.csv)); the two low ones are the summary cells where one leader dumped 2,180 words of its own reasoning.

## 4. Sensitivity

![Appeal rate and evidence size](charts/sensitivity.png)

**Appeals** (US dollars per 1,000 verdicts, reference dispute, Bradbury rotation rate; [`data/sensitivity_appeals.csv`](data/sensitivity_appeals.csv)):

| Appeal rate | strict_eq | comparative | non-comparative | code validator |
|---|---:|---:|---:|---:|
| 0% | 12.0 | 14.3 | 13.0 | 2.4 |
| 2% | 12.6 | 15.0 | 13.6 | 2.4 |
| 10% | 15.0 | 17.9 | 16.2 | 2.5 |
| 25% | 19.5 | 23.4 | 21.1 | 2.7 |
| 25%, re-votes of 45 seats | 29.6 | 36.0 | 32.0 | 2.7 |

**Model price tier** (reference dispute, no appeals; [`data/sensitivity_price_tiers.csv`](data/sensitivity_price_tiers.csv)):

| Every seat on | $ per M in / out | comparative verdict | code-validator verdict |
|---|---|---:|---:|
| gpt-oss-120b | 0.03 / 0.15 | $0.00043 | $0.00007 |
| claude-haiku-5.5 or gpt-6-luna | 0.10 / 0.50 | $0.0014 | $0.00024 |
| gemini-2.5-flash (GenVM default) | 0.30 / 2.50 | $0.0048 | $0.00079 |
| studionet mix | 0.98 / 4.99 | $0.0143 | $0.0024 |
| gpt-6.1-sol or claude-sonnet-5.5 | 2.00 / 10.00 | $0.0290 | $0.0049 |

**Evidence size** ([`data/sensitivity_evidence.csv`](data/sensitivity_evidence.csv)): from 100 to 32,000 evidence tokens a comparative verdict goes from $0.0049 to $0.163, and its multiple of one call falls from 9.5x to 5.1x: on long evidence the fixed judge overhead stops mattering and the bill is simply "the evidence, read once per seat". A code validator stays at 1.0x at every size.

**Hidden reasoning** ([`data/sensitivity_reasoning.csv`](data/sensitivity_reasoning.csv)): reasoning models bill thinking as output. At 1,500 thinking tokens per call a comparative verdict costs $0.082 (5.7x the reference), because the comparative path makes two calls per validator; strict and non-comparative make one.

**Committee size** ([`data/sensitivity_committee.csv`](data/sensitivity_committee.csv)): 3 seats instead of 5 cut a comparative verdict from $0.0143 to $0.0083; one seat is one call.

## 5. Where costs explode

![Multipliers on the reference verdict](charts/explode.png)

| Driver | $ per verdict | x reference |
|---|---:|---:|
| Reference | 0.0143 | 1.0 |
| Free-text rotation rate (21% of rounds fail) | 0.0179 | 1.26 |
| 25% of verdicts appealed, 11-seat re-vote | 0.0234 | 1.64 |
| 25% appealed, 45-seat re-vote | 0.0360 | 2.52 |
| 1,500 thinking tokens per call | 0.0821 | 5.75 |
| 32,000-token evidence | 0.163 | 11.4 |
| All of the above together | 0.638 | 44.7 |
| `strict_eq` on free text | no verdict | infinite (3.3x reference spent per transaction) |

Rotations and appeals are the expensive-sounding items, but at measured rates they are the smallest. The big multipliers are what the contract author controls: how much evidence every seat must read, whether the model thinks out loud on every call, and whether the check can succeed at all.

## 6. Break-even comparisons

**Against one API call.** A GenLayer verdict buys five independent model opinions and a dispute process for 5 to 6 times one call with LLM checks, and for 1.0 times one call with a code check. The premium is the price of not trusting one model.

**Against people** ([`data/human_breakeven.csv`](data/human_breakeven.csv)), at the reference verdict ($0.0143):

| Human route (published fee) | Fee | Verdicts for the same money |
|---|---:|---:|
| California small claims, up to $1,500 ([Statewide Civil Fee Schedule eff. Jan 1 2026](https://courts.ca.gov/system/files/file/statewide-civil-fee-schedule-eff-01012026.pdf), item 81) | $30 | 2,100 |
| California small claims, $5,000 to $12,500 (item 83) | $75 | 5,251 |
| AAA consumer arbitration, consumer filing fee ([2026 Consumer Fee Schedule](https://www.adr.org/media/1oxencgd/2026_consumer-feeschedule.pdf)) | $225 | 15,753 |
| JAMS consumer arbitration, consumer's share ([Consumer Minimum Standards](https://www.jamsadr.com/consumer-minimum-standards/)) | $250 | 17,504 |
| AAA arbitrator, one hour | $300 | 21,004 |
| AAA consumer, all forum fees + 2 arbitrator hours | $2,600 | 182,038 |

England and Wales money claims start at £35 (claims up to £300) and reach £455 (£5,000 to £10,000) ([gov.uk](https://www.gov.uk/make-court-claim-for-money/fees)); GBP is not converted. Fees are what a party pays the forum; they leave out lawyers, time and, except where stated, the neutral's pay, so the human side is understated. The comparison is cost, not equivalence: a court's judgment and a contract's verdict carry different weight.

**Against self-hosting** ([`charts/self_host.png`](charts/self_host.png)). A validator could run an open model on its own GPU instead of paying per token. On Bradbury today a validator sits on about 2.9 verdict seats an hour (238 transactions in 8.9 hours, 5 seats each, 47 validators seated). An H100 at $2.89 an hour ([RunPod Secure Cloud](https://www.runpod.io/gpu-cloud/pricing)) then costs $1.01 per seat, **343 times** the API seat at the studionet mix ($0.0030). Break-even is about 980 seats an hour against the mix, and about 10,100 against the same open model bought through an API (gemma-4-31b at $0.10 / $0.34). Under an assumed throughput for a ~30B model on one H100 (15,000 prompt and 1,500 output tokens a second), one GPU could serve about 15,800 seats an hour, so self-hosting needs testnet load to grow several hundredfold before it pays.

![Self-hosting break-even](charts/self_host.png)

## 7. Levers that cut the cost

1. **Check in code where you can.** A code validator turned a 5-to-27x verdict into 1.0 to 1.4x on the measured tasks. Length, schema, allowed labels, "every number or quote appears in the source" are all checkable without a model.
2. **Canonicalise, then compare strictly.** Comparing a day count or a rounded number instead of text keeps `strict_eq` at one call per validator and avoids the 0-of-24 failure of strict free text.
3. **Pick comparative or non-comparative by input size.** On short inputs `prompt_non_comparative` is cheaper (one judge call per validator, no re-run: $1.75 against $2.19 per 1,000 labels); with hidden reasoning it stays near strict while comparative pays it twice. On long evidence the two converge, because the non-comparative judge re-reads the evidence.
4. **Send less evidence.** Cost is the evidence times the seats that read it. Extract the relevant paragraph first; cache agreed facts on chain instead of re-reading them.
5. **Turn thinking off for checks.** A judge answering `{"result": true}` gains little from 1,500 tokens of thought and pays for it on every seat.
6. **Use smaller committees, or smaller models, for low-value calls.** Three seats cost 0.58x five; a small frontier model costs about a tenth of the mix. Keep the full committee and appeals for decisions where the money at stake justifies them.
7. **Keep Studio's quorum shortcut in mind when reading studionet bills.** It cancelled 29% of seats; Bradbury runs every seat, so a studionet bill understates a testnet one by roughly that much.

## Limits

- **Prices are list prices on one day.** Negotiated, cached, batch or off-peak rates are lower; providers change prices often. Studionet's own router (`llm-router`) may pay different rates than any public page. Every price has its source and date in [`data/prices.json`](data/prices.json); several open-weight prices come from OpenRouter listings, not makers' pages.
- **Tokens are counted with one tokenizer.** `o200k_base` is OpenAI's; other makers' tokenizers differ (Anthropic's page says its newer tokenizer produces about 30% more tokens for the same text). Treat every dollar figure as roughly plus or minus 30%.
- **Some outputs are assumed.** Validators' re-run answers are assumed as long as the leader's, judge verdicts 30 tokens, hidden reasoning zero in the measured tables. Receipts keep none of these. GenVM's provider fallbacks and retries (a failed call tried on another model) are not counted and would add cost.
- **The benchmark's inputs are short.** The measured tasks read 30 to 120 tokens of input; the 2,000-token dispute is a modelled case, checked against the measured cells but not run.
- **Rates come from test networks.** Bradbury's rotation (0.6%) and appeal (0.7%) rates come from a young testnet with little organic AI traffic; appeal success and re-vote sizes come from the retired deployment, whose appeals look scripted. The 0% to 25% appeal scenarios bracket this rather than predict it.
- **Self-hosting throughput is assumed**, not benchmarked, and ignores operator time, idle redundancy and model quality.
- **Compute only.** Web fetches, storage, node hardware, bandwidth and operator time are excluded, as are on-chain fees and rewards (in GEN, deliberately not priced here).

## Reproduce

```bash
cd research/verdict-cost
pip install -r requirements.txt
./run_all.sh              # rebuild every table and chart from saved data, run 24 tests (~20 s, no network)
./run_all.sh --recount    # also re-count tokens (needs node and `npm install gpt-tokenizer@2`)
python -m pytest          # tests only
```

Inputs read from sibling studies (no copies): `../equivalence-benchmark/data/` (receipts, corpus, contract), `../ai-monoculture/data/summary.json` (seats per model family), `../bradbury-consensus/data/stats.json`, `../consensus-timing/data/stats.json`, `../appeal-economics/data/stats.json`. The `execution-benchmark` folder had no finalized measurements when this was written and is not used.

## Files

| Path | What |
|---|---|
| `verdictcost/prompts.py` | Rebuilds every prompt (contract text, corpus, GenVM templates) |
| `verdictcost/measure.py` | Walks each receipt, decides which seats ran and which calls each made |
| `verdictcost/model.py` | Prices calls; the parametric verdict model (rotations, appeals, reasoning, committee) |
| `verdictcost/report.py`, `verdictcost/charts.py` | All tables in `data/`, all charts in `charts/` |
| `data/prices.json`, `data/human_fees.json` | Every price and fee with its source URL and the date read |
| `data/genvm_templates.json`, `data/token_counts.json` | Pinned GenVM templates; exact token counts by text hash |
| `data/per_tx.csv`, `data/cells.csv`, `data/model_check.csv` | Measured results and the model check |
| `data/sensitivity_*.csv`, `data/explode.csv`, `data/human_breakeven.csv`, `data/summary.json` | Scenarios and break-evens |

Part of [clarke-validator-kit](../../README.md) · 3books / ForeignRiches Capital.
