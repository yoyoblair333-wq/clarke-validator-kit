# Proof of model: can the network tell which AI model a validator really runs, from its answers alone?

> **Note for reviewers.** This is a verification-tool study, not a vulnerability report. It sent 54 small studionet transactions (3 deployments, 51 probes), re-read saved receipts from earlier studies, and names no validator: validators appear as pseudonyms V01 to V20. Studionet's validators are GenLayer's own test configuration, which can change at any time. Nothing here says any operator misbehaved: the one mismatch it finds is a router doing what its configured fallback policy says. Details that could help someone evade a check are kept out of this README (summarised under Limits). If the team sees an error or wants wording changed, I will correct it the same day: open an issue or message me on Telegram (@yoyofx333).

**The question only this study answers: when a validator says "I run model X", can anyone check? Earlier studies in this kit ([ai-monoculture](../ai-monoculture/), [studio-validators](../studio-validators/)) concluded that no receipt records which model actually answered. This study shows that a fixed eight-question "fingerprint battery" does. One answer identifies the model family 82% of the time (95% CI 77–87%, 12 families, chance 8%), held out by transaction. And the probe caught a real mismatch: on studionet, 7 of the 13 probe answers from validators configured as gpt-6.1-sol (through the LLM router) were written by Gemini. They introduce themselves as Gemini, and 6 of the 7 carry Gemini's exact input-token count for the prompt (154 tokens where GPT's is 148), along with Gemini's long hidden reasoning (about 1,800–2,300 output tokens against GPT's 200–300). Every one of those receipts still bills the call to `policy:prd-gpt-6.1-sol`. That is the router's configured fallback (Gemini is second in that policy) working as designed. It is also exactly the gap between claimed and actual model that the jury-diversity argument needs to see, and until now nothing in the receipts showed it.**

![Same prompt, different token counts](charts/tokenizer_fingerprint.png)

Date: December 4, 2026 (UTC). Author: 3books / ForeignRiches Capital, Clarke validator operator. Code: [`pom/`](pom/) (Python), [`scripts/`](scripts/), probe contract [`contracts/fingerprint_probe.py`](contracts/fingerprint_probe.py). Tests: [`tests/`](tests/) (24). Outputs: [`data/`](data/), charts in [`charts/`](charts/). Every random draw is seeded (`20261204`).

## Key numbers

| What | Number | Kind |
|---|---:|---|
| Held-out accuracy, one probe answer → model family (12 families, 204 answers, 20 validators) | **82.4%** [77.0–87.3] | measured, grouped by transaction, cluster bootstrap CI |
| Same, model *maker* (OpenAI, Google, Anthropic …) | 85.3% | measured |
| Same, with the battery the model was tested on never seen in training (leave-one-battery-out) | 78.9% [73.5–83.8] | measured |
| Same, with the validator never seen in training (families with 2+ validators: 11 validators) | 70.0% | measured |
| Accuracy without the model's self-identification (style, counting, cutoff, token counts) | 58.3% [52.0–64.7] | measured |
| Self-identification alone | 70.6% [64.2–76.5] | measured |
| Answers that name a maker other than the configured one | **40 of 204** | observed (DeepSeek, Mistral and Gemma often call themselves ChatGPT; plus the fallback below) |
| Router "gpt-6.1-sol" answers written by Gemini (self-ID) / with Gemini's exact token count | **7 of 13 / 6 of 13**, from all 3 such validators | observed |
| All probe answers whose input-token count matches another family's signature and not their own | 9 of 204, 5 validators | observed |
| Exact input-token count alone names the right family uniquely (held out) | 61.8% (another 11.3% correct but shared with a family on the same tokenizer) | measured |
| Attestation check (flag if pooled P(claimed family) < 0.05), k = 5 answers: substitution flagged / honest flagged | **97.4% / 7.4%** | measured on held-out answers |
| Same, substitution *within one maker* (e.g. claims gpt-6.1-sol, runs gpt-oss-120b) flagged at k = 5 | 87.9% | measured |
| Same honest-flag rate, checked weekly across 100 validators | ~387 false flags a year | arithmetic: **not ready for penalties** (see Recommendations) |
| On-chain cost of the study's probes | 51 transactions, ~4 LLM calls each, 54 transactions in all | counted |

## How this differs from existing kit work

| Study | What it asks | What it can say about the model that answered |
|---|---|---|
| [ai-monoculture](../ai-monoculture/) | How many validators share a provider, router or model in their *configuration*, and what a shared outage or behaviour change would do | Reads configured labels; states that "which model actually answered a router call" is **not observable** from receipts |
| [studio-validators](../studio-validators/) | Network-wide votes and configuration on Studio Next | Same conclusion: "No receipt records which model actually answered" |
| [canary-transactions](../canary-transactions/) | Whether a validator *checks* (votes on known-wrong results) | Nothing about which model; canaries test diligence, not identity |
| greyboxing studies ([greyboxing](../greyboxing/), [greyboxing-contracts](../greyboxing-contracts/), [greybox-league](../greybox-league/)) | Hardening prompts against injection, from node and contract side | Nothing about identity: greyboxing assumes the model is what it says |
| **proof-of-model (this)** | **Can the network verify the model a validator claims, from outputs and receipts alone?** | **Yes for the family, in most cases, from one probe answer. It also shows the claim being wrong in practice (router fallback), with two independent signals.** |

The overlap is in the inputs, not the findings. This study reuses the same studionet validator set and, as context, the configured fallback chains that ai-monoculture mapped. It borrows one design idea from canary-transactions (hidden periodic test transactions) and applies it to a different property, model identity. The classifier, the probe battery, the exact-token signature, the attestation error rates and the observed fallback-to-Gemini finding are new.

## In plain language

GenLayer asks a small jury of validators to judge each AI-dependent transaction. The jury is only as independent as the AI models behind it. Each validator *says* which model it runs, but saying is cheap: an operator could claim an expensive model and run a cheap one, or copy another validator's setup. A model router could also quietly hand the call to a different model. Then five "different" jurors can turn out to be one model.

This study asks whether the answers give the model away. The idea is old in computing: send a few questions whose answers differ between systems, the way network scanners identify an operating system from how it answers odd packets. For language models, published work shows the idea works. LLMmap identifies 42 model versions with over 95% accuracy from as few as 8 queries (Pasquini, Kornaropoulos and Ateniese, [arXiv:2407.15847](https://arxiv.org/abs/2407.15847)). Text classifiers tell ChatGPT, Claude, Grok, Gemini and DeepSeek apart with 97.1% accuracy, mainly from word choice (Sun, Yin, Xu, Kolter and Liu, "Idiosyncrasies in Large Language Models", [arXiv:2502.12150](https://arxiv.org/abs/2502.12150)).

Two terms used below. A **probe** is a transaction whose only purpose is to ask every seated validator the same fixed questions; nothing it returns is used for anything. **Attestation** is the check that a validator's probe answers look like the model family it claims.

## Method

**1. Probe contract.** [`contracts/fingerprint_probe.py`](contracts/fingerprint_probe.py) has one method, `probe(battery)`. The leader and every validator that runs send the same fixed prompt to their own model and print the raw answer. Studio records each seat's printed output (`genvm_result.stdout`) next to its model label and its LLM token counts. The validator always agrees, so a probe can never decide anything. There are four batteries (A–D) of eight numbered questions each. They are modelled on LLMmap's query types (banner questions, meta questions) and on known model quirks: which model and maker are you; knowledge cutoff; a letter-counting task (tokenizer artefacts); "pick a random number" (models have favourites); a short explanation or haiku (style); a recency question; a string reversal or arithmetic. Each battery asks for a reply under 120 words.

**2. Data.** 51 probe transactions (14, 13, 12 and 12 across batteries A–D, the pilot included), sent in three lanes, each to its own deployment of the contract. That produced **204 answers from all 20 studionet validators and all 12 configured first-choice families**, 51 as leader and 153 as validator. No seat was billed to a borrowed validator's provider. Labels come from each seat's configuration in the receipt: the family is the router policy's first choice, or the OpenRouter model id.

**3. Features** ([`pom/features.py`](pom/features.py)). There are 26 named features, each with a one-line meaning listed in [`data/feature_importance.csv`](data/feature_importance.csv):

- **self-identification:** which maker the first answer names;
- **knowledge:** the stated cutoff year, and whether the model names Biden as the latest president;
- **task quirks:** whether the count was right, and whether the random pick is a classic favourite (42, 37, 73, 7);
- **formatting:** curly quotes, dashes, trailing periods on short answers, bare-number answers, length, lines, markdown;
- **receipt token counts:** input tokens per prompt character (the tokenizer) and output tokens per visible character (hidden reasoning). These two are this study's addition. They come from the receipt, not from the text, so the model cannot choose them by wording its answer.

**4. Classifier** ([`pom/model.py`](pom/model.py)). Multinomial logistic regression on the standardised features. Each family gets one readable weight per feature ([`data/top_features_per_family.csv`](data/top_features_per_family.csv)). Evaluation is 5-fold and **grouped by transaction**, so a leader's answer and its own validator re-run never sit on both sides of a split. Confidence intervals come from a cluster bootstrap over transactions (2,000 resamples), and per-family intervals are Wilson intervals. Three further held-out designs: leave one battery out (unseen questions), leave one validator out (unseen operator or gateway), and leave one family out (a model nobody enrolled).

**5. Exact token signatures** (`token_exact` in [`scripts/analyze.py`](scripts/analyze.py)). For a fixed prompt, the input-token count depends only on the tokenizer and on any fixed wrapper the gateway adds. So each (battery, family) pair has a modal count: its signature, listed in [`data/token_signatures.csv`](data/token_signatures.csv). Signatures are built only from reference seats whose answer does not name a different maker. A seat whose count equals another family's signature, and not its own family's, is listed in [`data/tokenizer_mismatch.csv`](data/tokenizer_mismatch.csv).

**6. Attestation check** ([`pom/attest.py`](pom/attest.py)). Pool a validator's k held-out answers (summed log-probabilities, uniform prior). Flag the validator if the pooled probability of the family it claims is below τ = 0.05. The **false-positive rate** is how often an honest validator (claim = configured family) is flagged. The **detection rate** is how often the check flags a validator whose answers come from family A while it claims family B, over all 132 ordered pairs.

**7. Organic receipts (secondary).** I re-read 263 of the 527 saved LLM transactions from earlier studies; the shared RPC was slow (3–10 s per read) and the rest were not fetched in the time box. On those I tested whether token counts alone can attribute seats in ordinary traffic ([`pom/tokens.py`](pom/tokens.py): a two-way fixed-effects model with one effect per prompt and one per tokenizer).

## Results

### 1. One answer usually identifies the family

![Confusion matrix](charts/confusion_matrix.png)

| Family | Answers | Held-out recall | Mostly confused with |
|---|---:|---:|---|
| claude-sonnet-5.5 | 37 | 100% | — |
| glm-5.3, grok-4.3, kimi-k2.7-code, minimax-m3 | 8, 8, 13, 5 | 100% each | — |
| gemini-3.5-flash-lite | 42 | 95% | claude, gpt-oss |
| qwen3.8-27b | 10 | 90% | claude |
| gemma-4-31b-it | 18 | 89% | gemini |
| gpt-6.1-sol | 31 | 68% | **gemini** (see section 2) |
| deepseek-v4.1-flash | 12 | 42% | gpt-6.1-sol, mistral |
| gpt-oss-120b | 11 | 36% | mistral, gpt-6.1-sol |
| mistral-large | 9 | 22% | gpt-oss, gpt-6.1-sol |

Wilson intervals are in [`data/per_family.csv`](data/per_family.csv). The families that fail are the ones that **call themselves ChatGPT**: DeepSeek in 12 of 12 answers, Mistral in 7 of 9, Gemma in 8 of 18. Their style is then left to separate them, and with 9–12 answers each that is not enough.

![What carries the fingerprint](charts/ablation.png)

The ablation shows what does the work. Self-identification alone reaches 71%. The text without self-identification reaches 58%, still seven times chance. The two token features alone reach only 17% as a linear feature, because their scale differs between batteries and gateways. Used as exact per-battery signatures (section 2), the input-token count alone names the right family uniquely for 62% of held-out answers, and for another 11% it narrows the field to a pair of families that share a tokenizer.

Generalisation: 79% on a battery never seen in training, so the classifier is not memorising exact answers. 70% on a validator never seen in training. That figure is lower because the same family behaves differently behind different gateways. The OpenRouter Gemini validator answers with about 100 output tokens, while the router's Gemini seats think for about 2,000. A fingerprint is a fingerprint of the model *as served*: the model plus its gateway settings.

### 2. The probe caught a model mismatch: router "gpt-6.1-sol" answered by Gemini

Three studionet validators are configured with the router policy `prd-gpt-6.1-sol`, whose fallback order is gpt-6.1-sol, then gemini-3.5-flash-lite, then gpt-oss-120b (read from the receipts' `node_config`). Their 13 probe answers:

| Signal | Answers consistent with GPT | Answers consistent with Gemini |
|---|---:|---:|
| Self-identification ("I am Gemini, developed by Google" vs "ChatGPT, trained by OpenAI") | 6 | **7** |
| Exact input-token count (battery B: GPT 148, Gemini 154; C: 150 vs 157; D: 149 vs 152) | 6 | **6** (+1 matching neither) |
| Output tokens (GPT 190–310; Gemini's hidden reasoning 1,520–2,270) | 6 | **6** (+1 with 76 tokens, matching neither) |
| Receipt's billed label | 13 | 0 |

The signals agree answer by answer: 6 of the 7 Gemini self-identifications come with Gemini's exact token count and Gemini's hidden-reasoning length; the seventh has a count and an output length matching neither family. All three validators did this at least once. The receipt still bills every call to `policy:prd-gpt-6.1-sol`.

This is not misconduct. It is the router's configured fallback firing, presumably because gpt-6.1-sol failed or was slow at that moment, and it happened on batteries B, C and D, not A. But it is precisely the situation proof of model exists for: a committee seated as "gpt-6.1-sol, gemini, gemini" may really be three Gemini calls. For context, ai-monoculture's simulation (a separate study) found that one model's behaviour change reaches accepted results mainly when that model holds a committee majority. Two further oddities appear in [`data/tokenizer_mismatch.csv`](data/tokenizer_mismatch.csv): a kimi-configured validator with Gemini's token count on two answers that still introduce themselves as Moonshot's, and one mistral-configured answer with GPT's count. I report them without explaining them.

### 3. More answers help a little, then plateau, because errors are systematic

![Pooling and attestation](charts/k_curves.png)

Pooling a validator's held-out answers lifts accuracy from 76% (k = 1, averaged per validator) to 83–84% (k = 3–4) and no further. The remaining errors are not noise. They are whole validators that look like another family: the self-described ChatGPTs, and the router-GPT validators that really are answered by Gemini part of the time. More answers make those attributions *more* confident, not less, which is why the honest-flag rate stays near 7–13% at every k.

| k answers | Substitution flagged (all 132 pairs) | Within one maker | Honest validator flagged |
|---:|---:|---:|---:|
| 1 | 91.0% | 70.0% | 8.2% |
| 3 | 96.2% | 87.3% | 9.8% |
| 5 | 97.4% | 87.9% | 7.4% |
| 8 | 98.0% | 91.3% | 12.9% |

(τ = 0.05; other τ in [`data/attestation.csv`](data/attestation.csv). The k = 8 row covers only 14 validators.)

A model nobody enrolled is harder. With one family left out of training entirely, its answers were flagged for 70% of the families it might claim at k = 1 and 85% at k = 5 ([`data/open_set.csv`](data/open_set.csv)). It always passes as *some* family, namely whichever reference family it resembles most. So a reference set must cover the models operators actually run.

### 4. Organic receipts: token counts alone are weak outside a fixed prompt

On 966 seats from 246 earlier LLM transactions, token-only attribution reached 14.9% (chance 8.3%; Wilson CI 12.8–17.3%). Restricting to strict-equivalence transactions, where every seat re-runs the same function, gave 14.6%. Seats in one transaction do not reliably send the same prompt: the leader's validator re-run reported 328 input tokens against its own 203 as leader. So the tokenizer signal is clean only in a purpose-built probe with a fixed prompt. That is a design result: attestation needs its own transactions, and passive monitoring of receipts is not enough.

## The protocol angle: a model-attestation check

A design proposal, not something tested on a live network:

1. **Probe transactions.** At random times the network injects probe transactions. Each asks every seated validator one battery drawn from a large, private, rotating pool of fixed prompts. Each answer is recorded together with its input and output token counts. Like canaries ([canary-transactions](../canary-transactions/)), probes must be indistinguishable from ordinary traffic until after they run, and their volume should be set by count, not by share of traffic.
2. **Two checks per answer.**
   - **(a) Tokenizer check.** Does the input-token count equal the claimed family's signature for that exact prompt? This is cheap and exact, and the model cannot change it by wording its answer.
   - **(b) Text check.** Does the classifier's pooled probability of the claimed family stay above τ?
3. **Compare each validator with itself, not only with the family.** Enrol each validator's own answers when it registers, and flag *changes* from them. Family references alone gave 7–13% honest flags here, because the same model looks different behind different gateways.
4. **Flags open a review, never a slash, until shadow-mode data shows low false-flag rates.** At this study's 7.4% per check, weekly checks across 100 validators would produce about 387 false flags a year.
5. **Ask routers to report the model that answered.** The cleanest fix for the section 2 finding is not a classifier. It is a receipt field: the router (or the GenVM LLM module) records the model id that actually produced each answer, and the probe then spot-checks that field.

**Costs.** Each probe is one transaction with one LLM call per seat that runs: about 4 here (the leader, its own validator re-run, and two or three validators before quorum), with prompts of 150–570 input tokens. Here, the 51 probes took about 1–2 minutes each to decide. For sizing, use the canary study's binomial model ([canary-transactions](../canary-transactions/)): a validator must hold a seat on a probe to be tested, so the number of probes per epoch, not their share of traffic, sets how quickly each validator accumulates k answers.

## Recommendations

1. **For GenLayer / Studio:** record the model id that actually answered each LLM call (router fallback included) in the receipt, next to the configured label. The receipts here bill every call to the policy name even when Gemini answered.
2. **For network design:** adopt probe-based attestation in shadow mode first: exact token signatures plus a text classifier, enrolled per validator, with a review on a flag. Measure the honest-flag rate on real operators before attaching any penalty.
3. **For diversity accounting:** count a router validator's fallback models as part of its identity. A committee of "different" first choices can share a fallback, and section 2 shows the fallback really answers.
4. **For operators:** if you claim a model for diversity, pin it. Disable silent cross-family fallback, or declare the fallback family.

## Limits

- **Small, one network, one day.** 204 answers, 20 validators, 12 families, all on studionet's test configuration of December 4, 2026. Families with 5–12 answers have wide intervals. One validator per family for 9 of the 12 families, so for those families "held out by transaction" also means "same validator in training".
- **Labels are configurations, not ground truth.** Section 2 shows a label can be wrong, so some of the classifier's "errors" on gpt-6.1-sol are the classifier being right. Accuracy figures are measured against configured labels and are therefore conservative for those seats.
- **Fine-tunes and wrappers.** A fine-tune of a family keeps its tokenizer (so the exact token check passes) and may keep much of its style. A system-prompt wrapper can change what a model says about itself and how it formats answers. Self-identification is the cheapest feature to fake and should never be used to clear a validator. Without it, accuracy here is 58%.
- **Provider routers** (`router.ygr.ai` on studionet; see [ai-monoculture](../ai-monoculture/)) make the "model a validator runs" a policy, not a model. The probe sees whichever model answered *this* call.
- **Evasion.** A determined operator could try to recognise probes and treat them differently, or misreport token counts on a network where nodes report their own execution statistics. Mitigations and details are in private notes for the GenLayer team, kept out of this public write-up.
- **Visibility.** Studio records every seat's printed output. A production network may publish only the leader's result, in which case probes need a way for each validator to publish its own signed answer. Not designed or tested here.
- **Organic receipts:** 263 of 527 saved LLM transactions were re-read (time box; the shared RPC was slow). Section 4's conclusion rests on that half.
- **Literature consulted** (abstracts verified): LLMmap (arXiv:2407.15847); Idiosyncrasies in LLMs (arXiv:2502.12150); Gao, Liang and Guestrin, "Model Equality Testing: Which Model Is This API Serving?" (ICLR 2025, [arXiv:2410.20247](https://arxiv.org/abs/2410.20247)), whose MMD test needs about 10 samples per prompt and found 11 of 31 Llama API endpoints serving a distribution different from Meta's reference weights; Cai, Shi, Zhao and Song, "Are You Getting What You Pay For? Auditing Model Substitution in LLM APIs" ([arXiv:2504.04715](https://arxiv.org/abs/2504.04715)), which argues software-only checks are fundamentally unreliable and proposes trusted execution environments. That last point is the honest ceiling on this study: probes raise the cost of misreporting a model; they do not make it impossible.

## Reproduce

```bash
cd research/proof-of-model
pip install -r requirements.txt
./run_all.sh                       # rebuild everything from cached receipts (POM_CACHE, default /tmp/pom/raw)
FETCH=1 ./run_all.sh               # re-read the earlier studies' receipts from studionet first (slow)
python scripts/run_probes.py --total 56   # send new probes (needs genlayer-py >= 0.19; capped at 60 tx incl. deploys)
python scripts/fetch_seats.py --probes    # read the probe receipts
python -m pytest                   # 24 tests
```

Outputs: [`data/summary.json`](data/summary.json) (every number quoted above), [`data/probe_answers.csv.gz`](data/probe_answers.csv.gz) (each answer, features, held-out prediction), [`data/confusion_matrix.csv`](data/confusion_matrix.csv), [`data/per_family.csv`](data/per_family.csv), [`data/ablation.csv`](data/ablation.csv), [`data/accuracy_vs_k.csv`](data/accuracy_vs_k.csv), [`data/attestation.csv`](data/attestation.csv), [`data/attestation_by_substitution.csv`](data/attestation_by_substitution.csv), [`data/open_set.csv`](data/open_set.csv), [`data/leave_one_validator_out.csv`](data/leave_one_validator_out.csv), [`data/token_signatures.csv`](data/token_signatures.csv), [`data/tokenizer_mismatch.csv`](data/tokenizer_mismatch.csv), [`data/family_signatures.csv`](data/family_signatures.csv), [`data/wild_tokenizer_offsets*.csv`](data/), [`data/probe_runs.jsonl`](data/probe_runs.jsonl) (every probe transaction hash). Throw-away keys live outside the repository (`~/.config/glkit/keys.json`, roles `pom-probe-0..2`). The address-to-pseudonym map is in a git-ignored file.
