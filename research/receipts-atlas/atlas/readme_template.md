# Receipts atlas: GenLayer on top of GenLayer

> **Note for reviewers.** This is a measurement study of studionet (chain 61999), GenLayer's hosted development network, not a claim about Bradbury, Clarke or any third-party validator. **All data comes from one UTC day ({{S["time_span_utc"][0][:10]}}, {{S["time_span_utc"][0][11:16]}} to {{S["time_span_utc"][1][11:16]}} UTC) on studionet only.** It re-reads transactions that {{S["origin_studies"]}} other studies in this kit had already saved, sends {{sent_total}} new studionet transactions of its own (one contract, nine claims, two repeats, plus two aborted attempts described below), and names validators only by their public studionet addresses, which are GenLayer's own test configuration. No dollar values appear anywhere. Every number in this README is filled in from the data files by [`atlas/report.py`](atlas/report.py) when `run_all.sh` runs. If the team sees an error or would like any wording changed, I will correct it the same day: open an issue or message me on Telegram (@yoyofx333).

**The question only this study can answer: with {{n(S["transactions"])}} studionet transactions saved by {{S["origin_studies"]}} separate studies, are there patterns in how GenLayer's validators behave that no single study had the data to see, and can GenLayer itself certify them? Answer: yes, five. (1) A validator disagrees less often with a leader that runs its own model family: {{pct(S["same_family_affinity"]["exposed_rate"])}} against {{pct(S["same_family_affinity"]["rest_rate"])}} of votes on the same contract, stratified odds ratio {{f(S["same_family_affinity"]["or_all"])}} (95% CI {{ci(S["same_family_affinity"]["or_ci95"])}}), held out in both splits. (2) claude-sonnet-5.5 seats time out {{f(S["claude_sonnet_timeouts"]["or_all"], 1)}} times the odds of their round-mates ({{S["claude_sonnet_timeouts"]["exposed"][0]}} of {{n(S["claude_sonnet_timeouts"]["exposed"][1])}} against {{S["claude_sonnet_timeouts"]["rest"][0]}} of {{n(S["claude_sonnet_timeouts"]["rest"][1])}}). (3) Seats behind the LLM router are cancelled at early quorum about twice as often as OpenRouter seats in the same round (odds ratio {{f(S["router_cancelled"]["or_all"])}}), so the votes that are kept over-represent OpenRouter validators. (4) Timeouts cluster: {{S["timeout_clustering"]["observed_rounds_with_2plus_timeouts"]}} rounds had two or more, against {{f(S["timeout_clustering"]["null_mean"], 1)}} expected from each validator's own rate. (5) Once round difficulty is controlled, no model family disagrees more than another ({{S["family_disagree_differences_surviving"]}} of 12 differences survive), although raw disagree shares range from {{pct(S["family_disagree_raw_share_range"][0], 0)}} to {{pct(S["family_disagree_raw_share_range"][1], 0)}}. An Intelligent Contract then had studionet's validators recompute each statistic from a hashed data slice and judge the sentence: {{S["onchain"]["true_certified"]}} of {{S["onchain"]["true_claims"]}} true claims were certified, {{S["onchain"]["false_rejected"]}} of {{S["onchain"]["false_controls"]}} false controls were rejected (one by the recomputed statistic, one by the models' reading of the wording), and {{S["onchain"]["repeats_same_outcome"]}} of {{S["onchain"]["repeats"]}} repeats gave the same outcome.**

Date: December 4, 2026 (UTC). Atlas inputs: the kit at commit [`{{S["kit_commit"][:7]}}`](https://github.com/yoyoblair333-wq/clarke-validator-kit/tree/{{S["kit_commit"]}}) ({{n(S["input_files"])}} receipt files). Contract: [`contracts/atlas_claims.py`](contracts/atlas_claims.py), deployed at [`{{S["onchain"]["contract"]}}`](https://explorer-studio.genlayer.com/address/{{S["onchain"]["contract"]}}). Code: [`atlas/`](atlas/) (Python). Independent verifier: [`verify.py`](verify.py). Data: [`data/`](data/). Lineage: [`MANIFEST.json`](MANIFEST.json). Tests: [`tests/`](tests/) ({{tests}}, offline). Author: 3books / ForeignRiches Capital, Clarke validator operator.

## Key numbers

Every number below is in [`data/summary.json`](data/summary.json) and is re-derived from the raw receipts by [`verify.py`](verify.py), which shares no code with the producer, re-reads the kit's git objects with its own parser, and re-runs the multiple-comparison protocol and the permutation test with separate code ([`data/verify_report.json`](data/verify_report.json): {{VR["passed"]}} of {{VR["passed"] + VR["failed"]}} checks PASS).

| What | Number | summary.json field |
|---|---:|---|
| Studionet transactions in the atlas, de-duplicated / with per-seat data | **{{n(S["transactions"])}}** / {{n(S["transactions_with_per_seat_data"])}} | `transactions`, `transactions_with_per_seat_data` |
| Consensus rounds / validator seats | {{n(S["rounds"])}} / {{n(S["seats"])}} | `rounds`, `seats` |
| Studies the transactions came from / receipt files read | **{{S["origin_studies"]}}** / {{n(S["input_files"])}} | `origin_studies`, `input_files` |
| Hypotheses tested, in {{S["test_families"]}} families, with discovery and held-out halves | {{S["hypotheses_tested"]}} | `hypotheses_tested` |
| **Same-family affinity:** disagree share with a same-family leader / other leaders, same contract | **{{S["same_family_affinity"]["exposed"][0]}} of {{S["same_family_affinity"]["exposed"][1]}} ({{pct(S["same_family_affinity"]["exposed_rate"])}}) vs {{n(S["same_family_affinity"]["rest"][0])}} of {{n(S["same_family_affinity"]["rest"][1])}} ({{pct(S["same_family_affinity"]["rest_rate"])}})**, OR **{{f(S["same_family_affinity"]["or_all"])}}** [{{ci(S["same_family_affinity"]["or_ci95"])}}] | `same_family_affinity` |
| **claude-sonnet-5.5 timeouts** vs round-mates | **{{S["claude_sonnet_timeouts"]["exposed"][0]}} of {{n(S["claude_sonnet_timeouts"]["exposed"][1])}} vs {{S["claude_sonnet_timeouts"]["rest"][0]}} of {{n(S["claude_sonnet_timeouts"]["rest"][1])}}**, OR {{f(S["claude_sonnet_timeouts"]["or_all"], 1)}} [{{ci(S["claude_sonnet_timeouts"]["or_ci95"], 1)}}] | `claude_sonnet_timeouts` |
| **Router seats cancelled at early quorum** vs OpenRouter seats, same round | **{{pct(S["router_cancelled"]["exposed_rate"])}} vs {{pct(S["router_cancelled"]["rest_rate"])}}**, OR {{f(S["router_cancelled"]["or_all"])}} [{{ci(S["router_cancelled"]["or_ci95"])}}] | `router_cancelled` |
| grok-4.3 seats cancelled vs round-mates | {{S["grok_cancelled"]["exposed"][0]}} of {{S["grok_cancelled"]["exposed"][1]}} vs {{S["grok_cancelled"]["rest"][0]}} of {{n(S["grok_cancelled"]["rest"][1])}}, OR {{f(S["grok_cancelled"]["or_all"])}} [{{ci(S["grok_cancelled"]["or_ci95"])}}] | `grok_cancelled` |
| Validators cancelled unusually often or rarely (of {{S["validators"]}}), surviving both splits | {{S["validators_with_unusual_cancellation"]}} | `validators_with_unusual_cancellation` |
| **Rounds with 2+ timeouts:** observed / expected from each validator's own rate | **{{S["timeout_clustering"]["observed_rounds_with_2plus_timeouts"]}} / {{f(S["timeout_clustering"]["null_mean"], 1)}}** (permutation p = {{S["timeout_clustering"]["p_perm"]}}; independent re-run p = {{f(VR["permutation"]["p"], 4)}} with {{n(VR["permutation"]["n_perm"])}} shuffles) | `timeout_clustering` |
| Model-family differences in disagreeing, once the round is controlled | **{{S["family_disagree_differences_surviving"]}} of 12** survive (raw shares {{pct(S["family_disagree_raw_share_range"][0])}} to {{pct(S["family_disagree_raw_share_range"][1])}}) | `family_disagree_differences_surviving` |
| ...the family with the highest raw share ({{S["top_raw_disagree_family"]}}), within the same round | OR {{f(S["top_raw_disagree_within_round"]["or"])}}, p = {{f(S["top_raw_disagree_within_round"]["p"])}} | `top_raw_disagree_within_round` |
| Complete single-round accepted rounds where exactly 2 of 5 votes were cancelled | **{{n(S["early_quorum"]["exactly_two_cancelled"])}} of {{n(S["early_quorum"]["rounds"])}} ({{pct(S["early_quorum"]["share_two"])}})** [{{ci(S["early_quorum"]["wilson95"], 2, True)}}] | `early_quorum` |
| Receipts where rotation count = rounds - 1 (the others are appeal rounds) | {{n(S["rotations"]["rotation_equals_rounds_minus_1"])}} of {{n(S["rotations"]["with_both_fields"])}} | `rotations` |
| LLM tokens per verdict ({{S["tokens_per_verdict"]["n"]}} decided transactions with token bills): median / 90th percentile | {{n(S["tokens_per_verdict"]["median"])}} / {{n(S["tokens_per_verdict"]["p90"])}} | `tokens_per_verdict` |
| Validators whose configured model never changed during the day / token bills naming another family | {{S["model_mix"]["validators_with_one_family_all_day"]}} of {{S["model_mix"]["validators"]}} / {{S["model_mix"]["bill_family_differs_from_label"]}} of {{n(S["model_mix"]["seats_with_token_bill_and_label"])}} seats | `model_mix` |
| **On chain: true claims certified / false controls rejected / repeats unchanged** | **{{S["onchain"]["true_certified"]}} of {{S["onchain"]["true_claims"]}} / {{S["onchain"]["false_rejected"]}} of {{S["onchain"]["false_controls"]}} / {{S["onchain"]["repeats_same_outcome"]}} of {{S["onchain"]["repeats"]}}** | `onchain` |
| Live transactions sent, all attempts | {{sent_total}} ({{sent[0]}} + {{sent[1]}} + {{sent[2]}}; budget 100) | `onchain.transactions_sent` + attempt files |

"OR" is the Mantel-Haenszel odds ratio, stratified so that every comparison is between seats that judged the same round (or, for same-family affinity, the same contract with the same validator family). Brackets are 95% confidence intervals (Robins-Breslow-Greenland for odds ratios, Wilson for rates); section 3 adds intervals that resample whole transactions.

## Claims

Each discovery was tested against thresholds fixed before the held-out halves were looked at: Benjamini-Hochberg q < 0.05 in the discovery half, then Holm p < 0.05 with the same direction in the held-out half, for **both** a split by time and a split by study. The on-chain claims also carry a machine-readable hypothesis that the contract checks against the recomputed statistic. Every row can be checked with the command shown (run inside this folder).

| Claim | Command that checks it | Pre-set threshold | Observed (all data) | Held out: time split / study split |
|---|---|---|---|---|
| C1. Validators disagree less with a same-family leader | `python verify.py --show same-family` | OR < 1; BH q < 0.05, then Holm p < 0.05 in both held-out halves; on chain: `less`, alpha 0.05 | OR {{f(S["same_family_affinity"]["or_all"])}} [{{ci(S["same_family_affinity"]["or_ci95"])}}], p = {{sci(S["same_family_affinity"]["p_all"])}} | OR {{f(S["same_family_affinity"]["or_held_out_session_B"])}} (p = {{sci(S["same_family_affinity"]["p_held_out_session_B"])}}) / {{f(S["same_family_affinity"]["or_held_out_study_split"])}} (p = {{sci(S["same_family_affinity"]["p_held_out_study_split"])}}) |
| C2. claude-sonnet-5.5 seats time out more | `python verify.py --show claude-sonnet` | OR > 1; same protocol; on chain: `greater`, alpha 0.05 | OR {{f(S["claude_sonnet_timeouts"]["or_all"], 1)}} [{{ci(S["claude_sonnet_timeouts"]["or_ci95"], 1)}}], p = {{sci(S["claude_sonnet_timeouts"]["p_all"])}} | OR {{f(S["claude_sonnet_timeouts"]["or_held_out_session_B"], 1)}} (p = {{sci(S["claude_sonnet_timeouts"]["p_held_out_session_B"])}}) / {{f(S["claude_sonnet_timeouts"]["or_held_out_study_split"], 1)}} (p = {{sci(S["claude_sonnet_timeouts"]["p_held_out_study_split"])}}) |
| C3. Router seats are cancelled more | `python verify.py --show router` | OR > 1; same protocol; on chain: `greater`, alpha 0.05 | OR {{f(S["router_cancelled"]["or_all"])}} [{{ci(S["router_cancelled"]["or_ci95"])}}], p = {{sci(S["router_cancelled"]["p_all"])}} | OR {{f(S["router_cancelled"]["or_held_out_session_B"])}} (p = {{sci(S["router_cancelled"]["p_held_out_session_B"])}}) / {{f(S["router_cancelled"]["or_held_out_study_split"])}} (p = {{sci(S["router_cancelled"]["p_held_out_study_split"])}}) |
| C4. grok-4.3 seats are cancelled more | `python verify.py --show grok` | OR > 1; same protocol; on chain: `greater`, alpha 0.05 | OR {{f(S["grok_cancelled"]["or_all"])}} [{{ci(S["grok_cancelled"]["or_ci95"])}}], p = {{sci(S["grok_cancelled"]["p_all"])}} | OR {{f(S["grok_cancelled"]["or_held_out_session_B"])}} (p = {{sci(S["grok_cancelled"]["p_held_out_session_B"])}}) / {{f(S["grok_cancelled"]["or_held_out_study_split"])}} (p = {{sci(S["grok_cancelled"]["p_held_out_study_split"])}}) |
| C5. No model family disagrees more once the round is controlled (shown for {{S["top_raw_disagree_family"]}}) | `python verify.py --show "top raw"` and `--show "protocol re-run disagree"` | no family passes BH q < 0.05 in discovery; on chain: `none`, alpha 0.05 | {{S["family_disagree_differences_surviving"]}} of 12 survive; OR {{f(S["top_raw_disagree_within_round"]["or"])}}, p = {{f(S["top_raw_disagree_within_round"]["p"])}} | 0 of 12 pass discovery in either split |
| C6. Early quorum keeps three of five votes in most rounds | `python verify.py --show "early quorum"` | share within [{{C["C6"]["params"]["low"]}}, {{C["C6"]["params"]["high"]}}] | {{pct(S["early_quorum"]["share_two"])}} [{{ci(S["early_quorum"]["wilson95"], 2, True)}}] | session A {{pct(D["early_quorum"]["session_A"]["share_two"])}} / session B {{pct(D["early_quorum"]["session_B"]["share_two"])}} (intervals overlap) |
| C7. Rotation count = rounds - 1 | `python verify.py --show rotations` | share within [{{C["C7"]["params"]["low"]}}, {{C["C7"]["params"]["high"]}}] | {{n(S["rotations"]["rotation_equals_rounds_minus_1"])}} of {{n(S["rotations"]["with_both_fields"])}} | deterministic field rule; not split |
| Timeouts cluster within rounds (offline only) | `python verify.py --show "timeout clustering"` | permutation p < 0.05 on all data and in each session | {{S["timeout_clustering"]["observed_rounds_with_2plus_timeouts"]}} rounds vs {{f(S["timeout_clustering"]["null_mean"], 2)}} expected, p = {{S["timeout_clustering"]["p_perm"]}} | session A {{D["timeout_clustering"]["by_session"]["A"]["observed_rounds_with_2plus_timeouts"]}} vs {{f(D["timeout_clustering"]["by_session"]["A"]["null_mean"], 2)}} / session B {{D["timeout_clustering"]["by_session"]["B"]["observed_rounds_with_2plus_timeouts"]}} vs {{f(D["timeout_clustering"]["by_session"]["B"]["null_mean"], 2)}} |

## In plain language

Every GenLayer transaction is judged by a small jury: a leader proposes an answer and four validators vote on it. Each of the kit's studies saved the receipts of the transactions it sent, but each looked only at its own. Put together, they hold {{n(S["seats"])}} validator seats from the same {{S["validators"]}} studionet validators, on dozens of different contracts and prompts, over one day. That is enough to ask questions about the validators themselves rather than about any one contract.

The strongest pattern: when the leader happens to run the same AI model family as a validator, that validator is less likely to vote against it. Leaders are drawn at random, so on the same contract the only thing that changes is who leads. A jury is meant to be independent; this is a measurable way in which it is not. A second pattern is about what gets recorded: studionet stops waiting once three votes agree and marks the rest "idle". Validators that reach their model through the shared LLM router are cut off about twice as often as those on OpenRouter, so the votes that count lean towards OpenRouter validators.

Finally, GenLayer certified these findings itself. A contract received each claim with the small table of counts it rests on. Every validator recomputed the statistic from that table, checked its fingerprint, and asked its own model whether the sentence says what the numbers say.

## How this differs from existing kit work

I read every README under `research/`, `tools/`, `integrations/` and `contracts/`. Three studies overlap in inputs, one in mechanism; none in findings.

| Kit item | What it does | Overlap / difference |
|---|---|---|
| [ai-monoculture](../ai-monoculture/) | Re-read 906 kit receipts from 10 folders; maps provider and model concentration; reports a descriptive disagree share by family | **Input overlap, stated first:** its seat table is one of this atlas's {{n(S["input_files"])}} inputs (it supplies seat addresses for some equivalence-benchmark copies). This atlas is larger, de-duplicated across {{S["origin_studies"]}} studies, and controls for the round: once that is done, **no family differs** in disagreeing. Same-family affinity, gateway cancellation and timeout clustering are not in it |
| [proof-of-model](../proof-of-model/) | Re-reads receipts and sends probes to tell which model really answered | Uses token bills to identify models; here token bills serve only as a model and cost field. No findings shared |
| [studio-validators](../studio-validators/) | Network-wide Studio sample: idle votes are cancellations at quorum | Same quorum mechanism. This study measures it on the kit's own receipts and adds **who** gets cancelled (router seats, grok-4.3, individual validators) |
| [verdict-cost](../verdict-cost/) | Prices 408 re-read transactions in dollars | Overlapping inputs; tokens per verdict here are counted over {{S["tokens_per_verdict"]["n"]}} transactions with token bills, in tokens, not dollars |
| [vote-independence](../vote-independence/), [jury-vs-single](../jury-vs-single/) | Correlated votes on Bradbury; correlated *errors* against gold labels | Neither relates a validator's vote to the leader's model family; this does, on studionet |
| [consensus-verified-research](../consensus-verified-research/) | Validators fetch a study's data file from GitHub and an LLM judges whether a README number is in it | **Same idea, extended, not duplicated:** here the statistic is recomputed deterministically on every node from a slice carried in calldata and pinned by SHA-256, a machine-readable hypothesis is checked in code (direction, significance, interval), and the model judges only the wording. A wrong-direction claim fails in code before any model sees it (F1) |
| All other studies | Each reports its own numbers | They are the {{S["origin_studies"]}} inputs. Their folders were read at commit `{{S["kit_commit"][:7]}}` and not modified |

What is new: a unified, de-duplicated receipts atlas across the kit with an independent decoder; within-round tests with held-out replication for validator, family and gateway effects; and a contract that certifies dataset-backed statistical claims about GenLayer on GenLayer.

## 1. The atlas

**Inputs.** [`atlas/build.py`](atlas/build.py) lists every `.json`, `.jsonl` and gzipped variant under `research/`, `tools/`, `integrations/` and `contracts/` **at commit `{{S["kit_commit"][:7]}}`** (read through `git cat-file`, never the working tree, because other studies were being written while this one ran), skipping test and fixture folders (they may hold hand-edited receipts), files named for a testnet, and run logs whose own `network` field names a testnet. {{n(S["input_files"])}} files contain transaction records; their paths and SHA-256 are in [`MANIFEST.json`](MANIFEST.json) (`inputs`).

**Decoder.** [`atlas/decode.py`](atlas/decode.py) recognises the shapes the studies saved: full `gen_getTransaction` dumps with every round (`raw_history`, {{n(kinds["raw_history"])}} transactions), compact per-study round files (`compact_rounds`, {{n(kinds["compact_rounds"])}}), per-seat tables (`seat_rows`, {{kinds["seat_rows"]}}), `last_round` vote arrays ({{kinds["last_round_votes"]}}), runner step logs with a vote list ({{kinds["step_votes"]}}), vote maps ({{kinds["final_votes_only"]}}) and outcome-only lines ({{kinds["outcome_only"]}}), plus final-round-only receipts. It also reads Python-repr strings that some studies saved instead of JSON. For each seat it keeps role (leader, leader's own check, validator), address, configured model, gateway, the model and node named in the LLM token bill (`execution_stats.llm.tokens`, keys `node-<address>/<model>`), tokens in and out, vote, execution result and processing time.

**De-duplication.** One transaction can appear in several studies ({{n(S["transactions_in_several_studies"])}} do). The copy with the most per-seat detail wins; every other field takes the first non-empty value across copies. A transaction is kept if any copy carries Studio-only fields or a studionet `network` label, or if all its seat addresses are among the {{S["validators"]}} validators seen in full studionet histories. {{n(S["hashes_seen"])}} hashes were found and {{n(S["transactions"])}} kept.

**What the receipts did not hold** ([`data/field_coverage.json`](data/field_coverage.json), per study). Token bills exist for {{pct(cov["seat"]["billed_model"], 0)}} of seats (only full histories and some compact files keep them); seat addresses for {{pct(cov["seat"]["address"], 0)}}; per-round timing for {{pct(cov["tx"]["accepted_ts"], 0)}} of transactions; fees for {{pct(cov["tx"]["deposit"], 0)}}; the transaction type for {{pct(cov["tx"]["tx_type"], 0)}}. Validators' own answers are never published, only their votes. Round counts come only from copies that list every round: Studio leaves `last_round.round` at 0 even after rotations, as the full histories show, so it is not used (the independent verifier caught an early version of the builder that did).

**Outputs.** `data/atlas_{tx,rounds,seats,sources}.csv.gz` and the same four tables in `data/atlas.sqlite.gz` (SQLite, gzipped). The atlas root, SHA-256 over the four CSV hashes, is `{{claims["atlas_sha256"][:8]}}…{{claims["atlas_sha256"][-4:]}}` and is stored on chain with every claim. Rebuilding gives byte-identical files.

## 2. Method for discoveries

Each question is a family of hypotheses (one per validator, family or gateway), tested with the Mantel-Haenszel odds ratio and the Cochran-Mantel-Haenszel test, **stratified by consensus round**: a seat is compared only with the other seats that judged the same leader output, which removes differences in contracts, prompts and difficulty between studies. Same-family affinity is stratified by contract and validator family instead, because leaders are drawn at random, so on one contract the leader's family is the only thing that varies.

**Held-out protocol** ([`atlas/analyze.py`](atlas/analyze.py), fixed before the held-out numbers were looked at):

1. Discovery half: transactions created before 12:00 UTC (session A); held-out half: after (session B). Different studies and contracts ran in the two sessions.
2. In the discovery half, each family is corrected with Benjamini-Hochberg; q < 0.05 passes.
3. Each passing hypothesis is re-tested in the held-out half with Holm correction; it **survives** if the direction is the same and Holm p < 0.05.
4. The whole protocol is repeated with a second split, by study (alternate studies in name order). Only findings that survive **both** splits are reported as discoveries.

Timeout clustering uses a permutation test instead (each validator's timeout flags shuffled across the rounds it sat in, {{n(D["timeout_clustering"]["n_perm"])}} times), run on all data and on each session separately.

**Independent re-run.** `verify.py` rebuilds every family from its own seat table and applies `statsmodels.stats.multitest.multipletests` (`fdr_bh`, then `holm`) for both splits: the passing and surviving sets agree with the producer's in all {{len([c for c in VR["checks"] if c["check"].startswith("protocol re-run") and c["check"].endswith("survivors")])}} family-split comparisons. Its own permutation test (NumPy, a different seed, {{n(VR["permutation"]["n_perm"])}} shuffles) finds the same observed count, a null mean of {{f(VR["permutation"]["null_mean"], 2)}} against the producer's {{f(S["timeout_clustering"]["null_mean"], 2)}}, and p = {{f(VR["permutation"]["p"], 4)}} (no shuffle reached the observed count; the producer's p = {{S["timeout_clustering"]["p_perm"]}} is the same floor for {{n(D["timeout_clustering"]["n_perm"])}} shuffles). Confidence intervals for the odds ratios are recomputed with `statsmodels`' `StratifiedTable` and match.

## 3. Results

| Family (tests) | Pass discovery (time split) | Survive both splits | Discovery → held-out OR (time split) |
|---|---:|---|---|
| Timeouts by model family ({{fam["timeout_by_family"]["by_session"]["tests"]}}) | {{fam["timeout_by_family"]["by_session"]["passing_discovery"]}} | **claude-sonnet-5.5** | {{f(surv("timeout_by_family", "claude-sonnet-5.5", "by_session")["discovery"]["or_mh"], 1)}} → {{f(surv("timeout_by_family", "claude-sonnet-5.5", "by_session")["held_out"]["or_mh"], 1)}} |
| Timeouts by validator ({{fam["timeout_by_validator"]["by_session"]["tests"]}}) | {{fam["timeout_by_validator"]["by_session"]["passing_discovery"]}} | {{len(fam["timeout_by_validator"]["survives_both_splits"])}} | |
| Cancelled (idle) by model family ({{fam["idle_by_family"]["by_session"]["tests"]}}) | {{fam["idle_by_family"]["by_session"]["passing_discovery"]}} | **grok-4.3** | {{f(surv("idle_by_family", "grok-4.3", "by_session")["discovery"]["or_mh"])}} → {{f(surv("idle_by_family", "grok-4.3", "by_session")["held_out"]["or_mh"])}} |
| Cancelled by validator ({{fam["idle_by_validator"]["by_session"]["tests"]}}) | {{fam["idle_by_validator"]["by_session"]["passing_discovery"]}} | **{{len(fam["idle_by_validator"]["survives_both_splits"])}} validators** ({{len([a for a in fam["idle_by_validator"]["survives_both_splits"] if surv("idle_by_validator", a, "by_session")["held_out"]["or_mh"] > 1])}} more often, {{len([a for a in fam["idle_by_validator"]["survives_both_splits"] if surv("idle_by_validator", a, "by_session")["held_out"]["or_mh"] < 1])}} less often) | |
| Cancelled by gateway ({{fam["idle_by_gateway"]["by_session"]["tests"]}}) | {{fam["idle_by_gateway"]["by_session"]["passing_discovery"]}} | **LLM router** | {{f(surv("idle_by_gateway", "llm-router", "by_session")["discovery"]["or_mh"])}} → {{f(surv("idle_by_gateway", "llm-router", "by_session")["held_out"]["or_mh"])}} |
| Disagree by validator family ({{fam["disagree_by_validator_family"]["by_session"]["tests"]}}) | {{fam["disagree_by_validator_family"]["by_session"]["passing_discovery"]}} | {{len(fam["disagree_by_validator_family"]["survives_both_splits"])}} | |
| Disagree by gateway ({{fam["disagree_by_gateway"]["by_session"]["tests"]}}) | {{fam["disagree_by_gateway"]["by_session"]["passing_discovery"]}} | {{len(fam["disagree_by_gateway"]["survives_both_splits"])}} | |
| Same-family affinity ({{fam["same_family_affinity"]["by_session"]["tests"]}}) | {{fam["same_family_affinity"]["by_session"]["passing_discovery"]}} | **yes** | {{f(surv("same_family_affinity", "same", "by_session")["discovery"]["or_mh"])}} → {{f(surv("same_family_affinity", "same", "by_session")["held_out"]["or_mh"])}} |
| Leader family draws a disagree vote, within contract ({{fam["leader_family_draws_disagree"]["by_session"]["tests"]}}) | {{fam["leader_family_draws_disagree"]["by_session"]["passing_discovery"]}} | {{len(fam["leader_family_draws_disagree"]["survives_both_splits"])}} | |
| Timeouts, evening vs morning, within validator (1; study split only) | {{fam["timeout_time_of_day"]["by_study"]["passing_discovery"]}} | {{len(fam["timeout_time_of_day"]["survives_both_splits"])}} | |

Full results with every odds ratio, p, q and Holm value: [`data/discoveries.json`](data/discoveries.json). The leader-by-validator family disagreement matrix is in [`data/disagreement_matrix.csv`](data/disagreement_matrix.csv) (descriptive; only its diagonal is tested).

**Uncertainty.** All intervals are 95%. "Cluster bootstrap" resamples whole transactions 1,000 times (seeded), which allows for the correlation between rounds and seats of one transaction; it is the more conservative interval and the one to quote.

| Quantity | Estimate | 95% CI (stratified) | 95% CI (cluster bootstrap) | Held-out half (time split), 95% CI |
|---|---:|---|---|---|
| Same-family affinity, OR | {{f(S["same_family_affinity"]["or_all"])}} | {{ci(S["same_family_affinity"]["or_ci95"])}} | {{ci(S["same_family_affinity"]["or_ci95_cluster_bootstrap"])}} | {{f(S["same_family_affinity"]["or_held_out_session_B"])}} ({{ci(S["same_family_affinity"]["or_held_out_session_B_ci95"])}}) |
| ...disagree share, same-family leader / others | {{pct(S["same_family_affinity"]["exposed_rate"])}} / {{pct(S["same_family_affinity"]["rest_rate"])}} | {{ci(S["same_family_affinity"]["exposed_rate_ci95"], 2, True)}} / {{ci(S["same_family_affinity"]["rest_rate_ci95"], 2, True)}} | | |
| claude-sonnet-5.5 timeouts, OR | {{f(S["claude_sonnet_timeouts"]["or_all"], 1)}} | {{ci(S["claude_sonnet_timeouts"]["or_ci95"], 1)}} | {{ci(S["claude_sonnet_timeouts"]["or_ci95_cluster_bootstrap"], 1)}} | {{f(S["claude_sonnet_timeouts"]["or_held_out_session_B"], 1)}} ({{ci(S["claude_sonnet_timeouts"]["or_held_out_session_B_ci95"], 1)}}) |
| ...timeout rate, claude-sonnet-5.5 / round-mates | {{pct(S["claude_sonnet_timeouts"]["exposed_rate"], 2)}} / {{pct(S["claude_sonnet_timeouts"]["rest_rate"], 2)}} | {{ci(S["claude_sonnet_timeouts"]["exposed_rate_ci95"], 3, True)}} / {{ci(S["claude_sonnet_timeouts"]["rest_rate_ci95"], 3, True)}} | | |
| Router cancellation, OR | {{f(S["router_cancelled"]["or_all"])}} | {{ci(S["router_cancelled"]["or_ci95"])}} | {{ci(S["router_cancelled"]["or_ci95_cluster_bootstrap"])}} | {{f(S["router_cancelled"]["or_held_out_session_B"])}} ({{ci(S["router_cancelled"]["or_held_out_session_B_ci95"])}}) |
| ...cancelled share, router / OpenRouter | {{pct(S["router_cancelled"]["exposed_rate"])}} / {{pct(S["router_cancelled"]["rest_rate"])}} | {{ci(S["router_cancelled"]["exposed_rate_ci95"], 2, True)}} / {{ci(S["router_cancelled"]["rest_rate_ci95"], 2, True)}} | | |
| grok-4.3 cancellation, OR | {{f(S["grok_cancelled"]["or_all"])}} | {{ci(S["grok_cancelled"]["or_ci95"])}} | {{ci(S["grok_cancelled"]["or_ci95_cluster_bootstrap"])}} | {{f(S["grok_cancelled"]["or_held_out_session_B"])}} ({{ci(S["grok_cancelled"]["or_held_out_session_B_ci95"])}}) |
| Early quorum: rounds keeping three of five votes | {{pct(S["early_quorum"]["share_two"])}} | {{ci(S["early_quorum"]["wilson95"], 2, True)}} (Wilson) | | session B {{pct(D["early_quorum"]["session_B"]["share_two"])}} ({{ci(D["early_quorum"]["session_B"]["wilson95"], 2, True)}}) |

What the tables show:

1. **The jury is less independent when the leader shares a validator's model.** Same-family pairs exist only for the three families that more than one validator runs (gpt-6.1-sol, gemini-3.5-flash-lite, claude-sonnet-5.5); the effect holds when any one of them is left out (OR {{f(S["same_family_affinity"]["leave_one_family_out"]["gpt-6.1-sol"]["or_mh"])}} without gpt-6.1-sol, {{f(S["same_family_affinity"]["leave_one_family_out"]["claude-sonnet-5.5"]["or_mh"])}} without claude-sonnet-5.5, {{f(S["same_family_affinity"]["leave_one_family_out"]["gemini-3.5-flash-lite"]["or_mh"])}} without gemini-3.5-flash-lite). A same-family leader's answer is more likely to match a validator's own answer, so the validator agrees. That is the correlated-error risk the jury design is meant to avoid, measured directly.
2. **Who gets cancelled is not random.** Studio stops waiting once three votes agree; the slowest seats become "idle". Router seats, grok-4.3 seats and some validators are cut off far more often than their round-mates; others almost never. Their opinions, including any dissent, are missing from the record more often.
3. **Timeouts are a property of one model and they arrive together.** claude-sonnet-5.5 seats account for {{S["claude_sonnet_timeouts"]["exposed"][0]}} of the {{S["claude_sonnet_timeouts"]["exposed"][0] + S["claude_sonnet_timeouts"]["rest"][0]}} timeouts in rounds where such a seat sat. Rounds with two or more timeouts happen about {{f(S["timeout_clustering"]["observed_rounds_with_2plus_timeouts"] / S["timeout_clustering"]["null_mean"], 0)}} times as often as independent seats would produce, in both sessions.
4. **No model family is a contrarian.** Raw disagree shares by family range from {{pct(S["family_disagree_raw_share_range"][0])}} to {{pct(S["family_disagree_raw_share_range"][1])}}, but every family's excess disappears when it is compared with seats judging the same round. The raw spread reflects which contracts each family happened to judge.
5. **Rounds and rotations.** Rotation count equals rounds minus one in {{n(S["rotations"]["rotation_equals_rounds_minus_1"])}} of {{n(S["rotations"]["with_both_fields"])}} transactions; all {{len(D["rotations"]["exceptions"])}} exceptions are appeal rounds from gas-simulator-scenarios, whose receipts still say `appealed: false`. {{S["rotations"]["four_round_results"]["MAJORITY_DISAGREE"]}} of the {{S["rotations"]["rounds_hist"]["4"]}} four-round transactions end `MAJORITY_DISAGREE`.
6. **Cost per verdict.** Median {{n(S["tokens_per_verdict"]["median"])}} LLM tokens and {{n(S["llm_calls_per_verdict"]["median"])}} model calls per decided transaction (90th percentile {{n(S["tokens_per_verdict"]["p90"])}} tokens, {{n(S["llm_calls_per_verdict"]["p90"])}} calls). One-round transactions: median {{n(D["cost"]["tokens_by_rounds"]["1"]["median"])}} tokens; four-round: {{n(D["cost"]["tokens_by_rounds"]["4"]["median"])}}. The contract mix differs between these groups, so this is descriptive.
7. **No drift within the day.** The atlas covers one UTC day, so a shift over weeks cannot be tested. Within the day, all {{S["model_mix"]["validators"]}} validators kept one configured model family, and only {{S["model_mix"]["bill_family_differs_from_label"]}} of {{n(S["model_mix"]["seats_with_token_bill_and_label"])}} token bills named another family (a glm-5.3 seat billed gpt-6.1-sol, a fallback). Timeouts did not differ between sessions within a validator.

## 4. GenLayer certifies the findings

**Contract** ([`contracts/atlas_claims.py`](contracts/atlas_claims.py), GenVM v0.2.16 Python SDK, same runner header as the kit's other contracts, `genvm-lint` passes: [`data/genvm_lint.txt`](data/genvm_lint.txt)). `certify(claim_id, claim, test, params_json, slice_csv, slice_sha256, atlas_sha256)`:

1. **Deterministic, identical on every node.** The SHA-256 of the slice must equal `slice_sha256` (otherwise the call reverts). The slice is a few hundred bytes to 2 KB of integer rows: for `cmh`, each row is one 2x2 stratum table with a weight (identical strata merged, which leaves the statistic unchanged); for `prop`, one `k,n` row. The contract recomputes the odds ratio, chi-square and p (or the share and Wilson interval) and checks the machine-readable hypothesis (`direction` less, greater or none at `alpha`; or an interval). This is the **gate**.
2. **Non-deterministic.** Each node's model is shown the recomputed numbers and the sentence and answers `{"faithful": bool, "direction": higher|lower|none}`. Validators agree with the leader only if both fields are equal.
3. **certified = gate and faithful.** The record stores the statistics, slice hash, atlas root, verdict and sender.

The slices are in [`data/slices/`](data/slices/); [`data/claims.json`](data/claims.json) holds each sentence, its hypothesis and its slice hash.

| ID | Truth | Gate | Faithful | Sentence direction (models) / computed | Certified | Final votes a/d/t/i | Rounds | Tx |
|---|---|---|---|---|---|---|---|---|
{{"\n".join(f'| {r} | {"true" if C[LR[r]["claim_id"]]["truth"] else "false"} | {"pass" if ret(r).get("gate") else "**fail**"} | {yes(ret(r).get("faithful"))} | {ret(r).get("claim_direction")} / {ret(r).get("expected_direction")} | {"**yes**" if ret(r).get("certified") else "no"} | {votes(r)} | {H[r]["rounds_count"] if r in H else "?"} | [{short(LR[r]["tx"])}](https://explorer-studio.genlayer.com/tx/{LR[r]["tx"]}) |' for r in LR)}}

Claim sentences: [`data/claims.json`](data/claims.json). Full hashes, returned records and every seat: [`data/live_run.json`](data/live_run.json); every round of every certify transaction, with the leader's own verdict and each seat's vote and model: [`data/history.json`](data/history.json). All {{len(LR)}} reached `MAJORITY_AGREE`, {{len([r for r in H if H[r]["rounds_count"] == 1])}} of them in one round. F2 needed one leader rotation: the first leader also judged it unfaithful but read its direction as "{{H["F2"]["rounds"][0]["leader_verdict"]["direction"]}}", and validators who read "{{H["F2"]["rounds"][1]["leader_verdict"]["direction"]}}" voted against; the second leader's verdict was accepted.

What it shows:

1. **The two layers catch different errors.** F1 was stopped by arithmetic: the recomputed odds ratio is below 1, so a "greater" hypothesis fails in code whatever any model says. F2 passes the gate (claude-sonnet-5.5 seats do time out more) but overstates it; the models read the counts and rejected "every". Neither layer alone would have caught both.
2. **Stable on repeat.** C1 and C5 gave the same outcome when sent again, and C1 to C5 had also been certified in an earlier attempt against the same slices (below).
3. **C5 exposes a gap in the certification rule, and the fix is a one-line contract change.** C5 is a claim of *no* significant difference. The contract computed direction "none", but the models reported the sentence's direction as "{{ret("C5").get("claim_direction")}}" in every run (attempt 2: "{{(A2.get("C5", {}).get("returned") or {}).get("claim_direction")}}", final: "{{ret("C5").get("claim_direction")}}", repeat: "{{ret("C5-r2").get("claim_direction")}}"), because the sentence also mentions the high raw share. The deployed rule (`certified = gate and faithful`) still certified it. **Recommended change** for the next deployment of `AtlasClaims.certify`:

   ```python
   # current
   "certified": bool(gate and v.get("faithful") is True),
   # recommended: the direction the models read in the sentence must equal the direction the numbers show
   "certified": bool(gate and v.get("faithful") is True
                     and v.get("direction") == ac_expected_direction(test, st, prm)),
   ```

   Applied offline to every stored record ([`data/summary.json`](data/summary.json) `onchain.strict_rule_changes`), the stricter rule changes exactly {{" and ".join(sorted(S["onchain"]["strict_rule_changes"]))}}: {{S["onchain"]["true_certified_strict"]}} of {{S["onchain"]["true_claims"]}} true claims stay certified, both false controls stay rejected, and C5 would be refused until it is reworded as a plain null statement ("did not disagree significantly more often than other validators in the same round"). The change is not deployed here, because the recorded run must match the contract source whose hash it stores; it is the default I recommend for anyone reusing the contract.

**Attempts.** Attempt 1 ({{sent[0]}} transactions, [`data/live_run_attempt1.json`](data/live_run_attempt1.json)) failed because the contract returned floats, which calldata cannot encode; every node agreed on the error. Attempt 2 ({{sent[1]}} transactions, [`data/live_run_attempt2.json`](data/live_run_attempt2.json)) certified C1 to C5 and was stopped on purpose when the independent verifier found that the builder had inferred round counts from `last_round.round`; that changed the C6 and C7 slices and the atlas root, so the final run redeployed and re-sent everything. The five slices sent in attempt 2 are byte-identical to the final ones. View calls (`get_claim`) to the deployed contract returned "contract not found" from Studio's `gen_call`; records are therefore read from the transaction receipts, which carry the full returned record.

## 5. What this means

1. **Seat committees by model family.** The same-family effect is the clearest evidence in the kit that model diversity inside one committee matters. A committee draw that avoids seating a validator with a same-family leader, or appeals that bring in other families, would remove it.
2. **Record cancelled votes, or cancel at random.** Early quorum is safe for the outcome but not neutral for the record: it systematically drops slower gateways and models. Studies that count dissent on studionet undercount it for those validators.
3. **Treat a model's timeouts as correlated.** Timeouts concentrate on one model and arrive together; a committee with two such seats is more fragile than independent rates suggest.
4. **Certify statistics in code, wording with models, and direction in both.** Putting the arithmetic in deterministic code made the false-direction control fail with no model involved; with the stricter rule above, the model's reading of the sentence must also match the numbers' direction.

## Limitations and strongest counter-argument

**The case a skeptical GenLayer engineer would make.** "Same-family affinity is not model kinship. Your studies used different prompts and task mixes, and same-family leader-validator pairs could simply be more common on easy tasks, where everyone agrees; or the leader draw could be correlated with who else is seated (for example, if the five gpt-6.1-sol validators tend to be drawn together on some contracts). Either would produce an odds ratio below 1 with no model kinship at all. And everything is one day on a development network with Studio's own router."

**Honest answer, with the data.**

1. *Task mix.* The test never compares across tasks: it is stratified by contract and validator family, so a same-family leader is only compared with other leaders on the same contract. A stronger check holds the task exactly fixed: in the {{S["counter_checks"]["within_transaction_transactions"]}} transactions that ran more than one round, the *same transaction* was judged by leaders of different families in different rounds. Stratified by transaction and validator family, validators disagreed with a same-family leader in {{S["counter_checks"]["within_transaction"]["exposed_events"]}} of {{S["counter_checks"]["within_transaction"]["exposed_n"]}} votes and with other leaders in {{S["counter_checks"]["within_transaction"]["unexposed_events"]}} of {{S["counter_checks"]["within_transaction"]["unexposed_n"]}} (OR {{f(S["counter_checks"]["within_transaction"]["or_mh"])}}, 95% CI {{ci([S["counter_checks"]["within_transaction"]["ci95_low"], S["counter_checks"]["within_transaction"]["ci95_high"]])}}). Prompt, contract and inputs are identical inside each stratum. The caveat: multi-round transactions are a selected, contested subset, and later rounds can differ from earlier ones (the leader's answer changes), so this is supporting evidence, not a clean experiment.
2. *Leader-selection correlation.* If the leader were drawn uniformly among the five seated members, the expected number of (validator, same-family leader) pairs follows from each round's seating alone. Over {{n(S["counter_checks"]["leader_draw_check"]["rounds"])}} rounds with five seated members and known families, that expectation is {{f(S["counter_checks"]["leader_draw_check"]["expected_if_uniform"], 1)}} pairs; {{S["counter_checks"]["leader_draw_check"]["observed_same_family_pairs"]}} were observed (ratio {{f(S["counter_checks"]["leader_draw_check"]["ratio"], 3)}}). The leader draw shows no family preference, so the effect is not produced by who leads when.
3. *Gateway, not family.* Same-family pairs often share a gateway too (most same-family pairs are two LLM-router seats). The data cannot fully separate "same model" from "same route to the model"; disagreement by gateway alone does not survive ({{len(fam["disagree_by_gateway"]["survives_both_splits"])}} of 1), which points to the model, but does not prove it.
4. *What would settle it.* A designed run: a fixed set of prompts with known answers, each sent many times so that every leader family judges every item, with the validators' own answers recorded (a probe contract that prints each seat's output, as proof-of-model did). That would measure same-family agreement on identical inputs and separate model from gateway. It needs about 200 to 400 transactions and was out of this study's budget.

**Other limitations.**

- **One UTC day, one network.** All data is studionet, {{S["time_span_utc"][0]}} to {{S["time_span_utc"][1]}}. Studio's validators, router and quorum shortcut are not Bradbury's. The session and study splits are the only held-out checks; there is no later period, and nothing here says the effects persist.
- **Confounds beyond the round.** Stratification removes what a round or contract shares, not what differs between validators for other reasons (for example a router seat's network path, which can explain cancellation).
- **Seats within a transaction are correlated.** The stratified p-values treat strata as independent; the cluster-bootstrap intervals above do not, and are wider. Every headline interval excludes 1 under both methods.
- **Cancelled seats are censored.** An idle seat has no vote; its opinion is unknown, and the disagreement tests use only agree and disagree votes.
- **Missing fields** (section 1): token bills for {{pct(cov["seat"]["billed_model"], 0)}} of seats, addresses for {{pct(cov["seat"]["address"], 0)}}. Results that need them use only the seats that have them.
- **Prompt and model.** The certification prompt shows the numbers and the sentence inside a fence; that limits, but does not prove absence of, prompt injection from claim text. Validator models on other networks may judge differently.
- **Not every finding was sent on chain.** Timeout clustering (a permutation test) and the validator-level cancellation results are verified offline only; the contract supports stratified 2x2 and proportion tests.

## Reproduce

```bash
cd research/receipts-atlas
pip install -r requirements.txt
./run_all.sh                       # offline: lint, atlas, analysis, verify, leak scan, README, MANIFEST.json, tests
LIVE=1 ./run_all.sh                # also new slices + claims and a studionet run (resumable)
python -m atlas.build              # atlas only (ATLAS_REF=<commit> to rebuild from another commit)
python verify.py --show grok       # independent re-derivation; --show prints the matching checks
python -m atlas.report --check     # is README.md in sync with the data?
sqlite3 <(gunzip -c data/atlas.sqlite.gz) 'select vote, count(*) from seats group by vote'
```

`run_all.sh` regenerates every data file, renders this README from [`atlas/readme_template.md`](atlas/readme_template.md) (every number is a placeholder filled from the data), and then rewrites `MANIFEST.json`, so the README, the data and the hashes cannot drift apart; a test fails if they do. The throw-away signing key is created on first use in `~/.config/glkit/keys.json` under the role `receipts-atlas`, outside the repository, written only under an exclusive lock on `keys.json.lock`, and never printed. Every studionet request goes through one throttle (at least 2.6 s apart, under 25 a minute) with the User-Agent `glkit-receipts-atlas/1.0`. `python -m atlas.lineage leaks` scans this folder and all {{n(LK["input_receipts"]["files"])}} candidate input files for any of the {{LK["input_receipts"]["keys_checked"]}} keys in that file and for common secret patterns ([`data/leak_scan.json`](data/leak_scan.json): {{len(LK["study_folder"]["key_hits"]) + len(LK["input_receipts"]["key_hits"])}} key hits, {{len(LK["study_folder"]["pattern_hits"]) + len(LK["input_receipts"]["pattern_hits"])}} pattern hits).

## Verified and not verified

| Statement | Status | How |
|---|---|---|
| Atlas counts, every discovery's counts, odds ratios and confidence intervals, early quorum, rotations, tokens per verdict | **Verified** | `verify.py` re-reads the raw receipts at commit `{{S["kit_commit"][:7]}}` with its own parser and recomputes them with pandas, scipy and statsmodels: {{VR["passed"]}} of {{VR["passed"] + VR["failed"]}} PASS ([verify_report.json](data/verify_report.json)) |
| Benjamini-Hochberg and Holm steps, both splits, all families | **Verified** | `verify.py` re-runs the protocol with `statsmodels` `multipletests`; passing and surviving sets match |
| Timeout clustering permutation test | **Verified** | `verify.py`: own NumPy permutation, different seed, {{n(VR["permutation"]["n_perm"])}} shuffles; same observed count, p = {{f(VR["permutation"]["p"], 4)}} |
| The slices reproduce the reported statistics; their hashes equal the ones stored on chain | **Verified** | `verify.py` |
| On-chain gate and certification follow from the recomputed slice statistics; the stricter rule changes only C5 | **Verified** | `verify.py`, per claim |
| Deployed contract source equals `contracts/atlas_claims.py` | **Verified** | SHA-256 in `live_run.json` (deploy step) |
| Contract logic (statistics, gate, agreement rule, hash check, no floats in calldata) | **Verified offline** | `tests/test_contract.py`, GenVM v0.2.16 SDK in genlayer-test direct mode with real slices and mocked model replies |
| Cluster-bootstrap intervals and the counter-argument checks (within-transaction test, leader-draw check) | **Computed, not independently re-run** | `atlas/analyze.py`, seeded |
| Why same-family leaders draw less dissent | **Not verified** | Validators' own answers are not published; section "Limitations" says what data would settle it |
| Behaviour on Bradbury or mainnet, or on other days | **Not tested** | |

## Files

| Path | What |
|---|---|
| `atlas/decode.py` | Independent receipt decoder |
| `atlas/build.py` | Atlas builder: pinned-commit inputs, de-duplication, studionet gate, tables, coverage |
| `atlas/analyze.py`, `atlas/stats.py` | Discovery tests, held-out protocol, confidence intervals, counter-argument checks, slices, summary |
| `atlas/claims.py` | Claim sentences and hypotheses from the slices, false controls |
| `atlas/live.py` | Resumable studionet runner (`submit`, `history`, `fixup`) |
| `atlas/report.py`, `atlas/readme_template.md` | Renders this README from the data |
| `atlas/lineage.py` | `MANIFEST.json` and leak scan |
| `contracts/atlas_claims.py` | The Intelligent Contract (deployed as is) |
| `verify.py` | Independent verifier (no shared code) |
| `data/atlas_*.csv.gz`, `data/atlas.sqlite.gz` | The atlas |
| `data/field_coverage.json`, `data/inputs.json` | Field availability per study; input files and their hashes |
| `data/discoveries.json`, `data/summary.json`, `data/disagreement_matrix.csv` | All tests; headline numbers; family matrix |
| `data/slices/`, `data/claims.json` | Hashed data slices and the claims sent on chain |
| `data/live_run*.json`, `data/history.json` | Every live transaction; every round of every certify transaction |
| `data/verify_report.json`, `data/leak_scan.json`, `data/genvm_lint.txt` | Checks |
| `MANIFEST.json` | SHA-256 of every output, the README, the code, and all {{n(S["input_files"])}} inputs |
| `tests/` | {{tests}} offline tests (decoder, atlas, statistics, held-out protocol on planted and null data, contract in direct mode, README sync, lineage, leak scan) |
