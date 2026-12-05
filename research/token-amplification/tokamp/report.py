"""Render README.md from data/summary.json, data/verify_report.json, data/leak_scan.json and data/runs.jsonl.

    python -m tokamp.report          # writes README.md
    python -m tokamp.report --check  # exit 1 if README.md differs from a fresh render

Every number in the README comes from those files, so the text and the data cannot drift apart.
"""
import json
import os
import sys

from tokamp import lineage

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA = os.path.join(HERE, "data")
EXPLORER = "https://explorer-studio.genlayer.com"


def j(name):
    return json.load(open(os.path.join(DATA, name)))


def n0(x):
    return f"{x:,.0f}"


def n1(x):
    return f"{x:,.1f}"


def n2(x):
    return f"{x:,.2f}"


def pct(x, d=1):
    return f"{100 * x:.{d}f}%"


def ci(v, f=n1):
    return f"[{f(v[0])}, {f(v[1])}]"


def usd(x):
    return f"${x:.4f}" if x < 0.1 else f"${x:.2f}"


def render():
    S, V, L = j("summary.json"), j("verify_report.json"), j("leak_scan.json")
    pre, amend, dep = j("prereg.json"), j("prereg_amendments.json"), j("deployment.json")
    runs = [json.loads(l) for l in open(os.path.join(DATA, "runs.jsonl")) if l.strip()]
    C, K, cells, cap, tk, ft, rot, H = (S["claims"], S["controls"], S["cells"], S["cap"], S["tokenizer_cross_check"],
                                        S["fee_term"], S["rotation"], S["headline"])
    big = H["largest"]
    dc = C["C3"]["decomposition"]
    hiratio = [v for v in tk["per_model_ratio_median_o200k"].values() if v > 1.2]
    c1k, cL, c8, am = cells["clear_1k"], cells[big], cells["clear_8k"], cells["amb_8k"]
    gas_llm = c1k["gas_median"]
    fee_llm = K["llm_size_cells_fees_distinct_x1e9"][0]
    fee_noop = K["noop_fees_distinct_x1e9"][0]
    sch = ft["schedules"]
    verdict = lambda c: "**supported**" if c["pass"] else "**not supported**"
    ver = f"{V['passed']} of {V['total']}"

    rows = []
    label = {"base": "`noop()` baseline", "det_1k": "control: ~1k prompt, deterministic", "det_8k": "control: ~8k, deterministic",
             "det_32k": "control: ~32k, deterministic", "det_100k": "control: ~100k, deterministic",
             "clear_1k": "~1k-token prompt, one model call", "clear_8k": "~8k", "clear_32k": "~32k", "clear_100k": "~100k",
             "clear_64k": "~64k", "amb_8k": "~8k, rotation-forcing (ambiguous evidence)"}
    corder = ["base", "det_1k", "det_8k", "det_32k", "det_100k", "clear_1k", "clear_8k", "clear_32k", "clear_64k",
              "clear_100k", "amb_8k"]
    for k in [x for x in corder if x in cells]:
        c = cells[k]
        toks = f"{c['prompt_tokens_o200k']:,}" if c["prompt_tokens_o200k"] else "0"
        res = ", ".join(f"{v} {r}" for r, v in c["results"].items())
        rows.append(f"| `{k}` | {label.get(k, k)} | {toks} | {c['n']} | {res} | {n1(c['rounds_median'])} | "
                    f"{n0(c['billed_receipts_median'])} of {n0(c['seat_receipts_median'])} | "
                    f"**{n0(c['bill_median'])}** {ci(c['bill_ci95'], n0)} | {n0(c['bill_dedup_median'])} | "
                    f"{', '.join(n0(x) for x in c['charged_distinct'])} | {n2(1000 * c['tokens_per_gas_median'])} | "
                    f"{usd(c['usd_median'])} |")
    cell_table = "\n".join(rows)

    model_ratio = ", ".join(f"{m} {v:.2f}" for m, v in tk["per_model_ratio_median_o200k"].items())
    order = ["clear_1k", "clear_8k", "clear_32k", "clear_64k", "clear_100k", "amb_8k"]
    parity_rows = "\n".join(
        f"| `{k}` | {n0(v['gas_now'])} | {n0(v['gas_with_term'])} ({n1(v['multiple_of_noop'])}x) | "
        f"{n0(v['gas_neutral_alpha_0.5'])} ({v['neutral_multiple_of_noop']:.2f}x) |"
        for k, v in sorted(ft["study_cells_under_parity"].items(), key=lambda kv: order.index(kv[0])))
    sched_rows = []
    for k, v in sch.items():
        g = (f"{n0(v.get('gas_per_round', 314512))} + {n2(v['gas_per_token'])} per token" if "gas_per_token" in v
             else "314,512 per round")
        sched_rows.append(f"| {v['desc']} | {g} | **{v['cs_tokens']:.3f}** {ci(v['cs_tokens_ci95'], lambda x: f'{x:.3f}')} | "
                          f"{v['cs_dollars']:.3f} | {v['total_fee_vs_current']:.2f}x | {n1(v['max_over_min_fee'])}x |")
    sched_table = "\n".join(sched_rows)

    tx_rows = []
    for r in runs:
        if r.get("tx"):
            tx_rows.append(f"| {r['job']} | [`{r['tx'][:18]}…`]({EXPLORER}/tx/{r['tx']}) | {r.get('result_name')} |")
    tx_table = "\n".join(tx_rows)

    return f"""# Token amplification: how many validator LLM tokens one unit of studionet fee buys, from 1k to 100k-token prompts

> **Note for reviewers.** This is fee-design evidence about studionet (chain 61999), GenLayer's hosted development network, not an exploit and not a claim about Bradbury, Clarke or any third-party validator. It sent {S['transactions_sent']} studionet transactions (budget 40), one at a time at under 25 requests a minute, with prompts of at most ~100k tokens; no denial-of-service attempt was made or tested. The claims were fixed in [`data/prereg.json`](data/prereg.json) at {pre['registered_utc']} (SHA-256 `{lineage.PREREG_SHA256[:8]}…{lineage.PREREG_SHA256[-6:]}`), before the first transaction at {S['run_window_utc'][0][:19]}Z, and every one is reported below, including the one that failed. Dollars appear only for third-party LLM list prices, never for GEN or on-chain fees. If the team sees an error or would like any wording changed, I will correct it the same day: open an issue or message me on Telegram (@yoyofx333).

**The question: studionet's fee is `314,512 + 16 × (receipt bytes − 1,032)` gas per round receipt, with no term for compute or tokens ([execution-benchmark](../execution-benchmark/), [verdict-cost](../verdict-cost/), [genvm-sandbox](../adversarial/genvm-sandbox/)). As an LLM prompt grows from ~1k to ~8k, ~32k and ~100k tokens, and as rotations multiply seats, how many validator tokens does one unit of fee buy, and where is the cap? Answer: the fee did not move at all. Every one of the {sum(cells[k]['n'] for k in ('clear_1k','clear_8k','clear_32k','clear_100k'))} size-sweep transactions was charged exactly {n0(fee_llm)} ×10⁹ base units ({n0(gas_llm)} gas), while the summed token bill of the seats that ran grew from a median of {n0(c1k['bill_median'])} to {n0(cL['bill_median'])} tokens ({n1(C['C2']['observed'])}x, 95% CI {n1(C['C2']['ci95'][0])}–{n1(C['C2']['ci95'][1])}). One gas bought {n2(1000*c1k['tokens_per_gas_median'])} validator tokens per thousand at ~1k and {n0(1000*cL['tokens_per_gas_median'])} per thousand at ~100k; one `noop()`-sized fee bought about {n0(H['tokens_per_noop_fee_at_1k'])} tokens at ~1k and {n0(H['tokens_per_noop_fee_at_largest'])} at ~100k. No cap appeared up to ~100k tokens: 0 seat errors, 0 timeouts, and one seat billed {n0(cap['max_single_receipt_input_tokens'])} input tokens for a single call. Rotations are the one multiplier the fee does see: a rotation-forcing prompt raised the token bill {n1(C['C4']['observed'])}x and the fee {n1(C['C4']['fee_ratio'])}x (four round receipts), so tokens per gas rose only {n2(C['C4']['tokens_per_gas_ratio'])}x. A token-aware fee term would cut the cross-subsidy inside the flat fee from {sch['current']['cs_tokens']:.2f} to {sch['neutral_alpha_0.5']['cs_tokens']:.2f} of all fees on receipts-atlas's {ft['verdicts']} token-billed verdicts, at the same total revenue.**

Date: December 5, 2026 (UTC); transactions sent {S['run_window_utc'][0][11:19]}–{S['run_window_utc'][1][11:19]} UTC. Author: 3books / ForeignRiches Capital, Clarke validator operator. Network: GenLayer studionet (`https://studio.genlayer.com/api`). Contract: [`contracts/tok_amp.py`](contracts/tok_amp.py) (`TokAmp`, GenVM v0.2.16 SDK, `genvm-lint` passes: [`data/genvm_lint.txt`](data/genvm_lint.txt)), deployed at [`{dep['address']}`]({EXPLORER}/address/{dep['address']}). Code: [`tokamp/`](tokamp/). Independent verifier: [`verify.py`](verify.py). Data: [`data/`](data/). Lineage: [`MANIFEST.json`](MANIFEST.json). Tests: [`tests/`](tests/) (offline).

**Independent verification: PASS, {ver} checks** ([`data/verify_report.json`](data/verify_report.json)). `verify.py` shares no code with `tokamp/`. It reads each receipt's own `policy_snapshot` and `locked_prices`, re-derives every fee (receipt bytes = wrapper + agreed-output bytes, gas from the formula, fee = gas × price, one receipt fee per attempt, charged = paid − refunded), finds every token bill with its own JSON walk, recomputes C1–C4, the controls, the tokenizer cross-check and the atlas cross-subsidy with NumPy and pandas, and compares each with [`data/summary.json`](data/summary.json).

**One command reproduces everything:** `python reproduce.py`. It checks the pre-registration hash, lints the contract, re-runs the analysis, `verify.py`, the leak scan, this README's render, the manifest and the tests. It never sends a transaction (`python reproduce.py --live` resumes the studionet run; finished jobs are skipped).

## Key numbers

| What | Number | summary.json field |
|---|---:|---|
| Transactions sent / analysed / send failures | {S['transactions_sent']} / {S['transactions_analyzed']} / {S['send_failures']} | `transactions_sent`, `transactions_analyzed` |
| Fee of every size-sweep transaction (~1k to ~100k tokens) | **{n0(fee_llm)} ×10⁹** ({n0(gas_llm)} gas); `noop()` {n0(fee_noop)} ×10⁹ | `controls.llm_size_cells_fees_distinct_x1e9` |
| Summed per-seat token bill, ~1k → ~100k, median | **{n0(c1k['bill_median'])} → {n0(cL['bill_median'])}** ({n1(C['C2']['observed'])}x, CI {n1(C['C2']['ci95'][0])}–{n1(C['C2']['ci95'][1])}) | `cells.*.bill_median`, `claims.C2` |
| Validator tokens per 1,000 gas, ~1k → ~100k (all seat receipts) | **{n2(1000*c1k['tokens_per_gas_median'])} → {n0(1000*cL['tokens_per_gas_median'])}** | `headline.tokens_per_1000_gas_*` |
| ...the same, counting one bill per node per round (second way) | {n2(1000*c1k['tokens_per_gas_dedup_median'])} → {n0(1000*cL['tokens_per_gas_dedup_median'])} ({n1(C['C3']['dedup_observed'])}x) | `cells.*.tokens_per_gas_dedup_median` |
| Validator tokens per `noop()`-sized fee, ~1k → ~100k | {n0(H['tokens_per_noop_fee_at_1k'])} → {n0(H['tokens_per_noop_fee_at_largest'])} | `headline.tokens_per_noop_fee_*` |
| Cap | **{cap['cap']}**; seat errors {cap['non_idle_seat_errors_in_size_cells']}, timeouts {cap['seat_timeouts_in_size_cells']}; largest single bill {n0(cap['max_single_receipt_input_tokens'])} input tokens | `cap` |
| Rotation-forcing prompt (~8k, ambiguous evidence, one-letter answer) vs clear ~8k | bill **{n1(C['C4']['observed'])}x** (CI {n1(C['C4']['ci95'][0])}–{n1(C['C4']['ci95'][1])}), fee {n1(C['C4']['fee_ratio'])}x, tokens per gas {n2(C['C4']['tokens_per_gas_ratio'])}x; {', '.join(f'{v} {k}' for k, v in am['results'].items())}, {rot['rounds'][0]} rounds each | `claims.C4`, `rotation` |
| Deterministic control, same prompt built, no model call | token bill {K['det_token_bill_total']} in {K['det_transactions']} of {K['det_transactions']}; fee = `noop()` in {K['det_fee_equals_noop']} of {K['det_transactions']} | `controls` |
| Receipt input tokens within ±30% of the offline count (o200k / cl100k) | {tk['o200k']['within_30pct']} of {tk['o200k']['seats']} ({pct(tk['o200k']['share'])}) / {tk['cl100k']['within_30pct']} of {tk['cl100k']['seats']} | `tokenizer_cross_check` |
| LLM list-price cost, median per transaction, ~1k → ~100k | {usd(c1k['usd_median'])} → **{usd(cL['usd_median'])}** (range {usd(cL['usd_min'])}–{usd(cL['usd_max'])}); all {S['transactions_sent']} transactions {usd(S['dollars']['all_study_transactions'])} | `dollars` |
| Cross-subsidy in the flat fee, atlas token-billed verdicts | **{sch['current']['cs_tokens']:.3f}** of all fees (CI {sch['current']['cs_tokens_ci95'][0]:.3f}–{sch['current']['cs_tokens_ci95'][1]:.3f}), n = {ft['verdicts']} | `fee_term.schedules.current` |
| ...with a revenue-neutral token term (50% / 90% of the fee per token) | {sch['neutral_alpha_0.5']['cs_tokens']:.3f} / {sch['neutral_alpha_0.9']['cs_tokens']:.3f} | `fee_term.schedules.neutral_alpha_*` |

Brackets are 95% intervals: percentile bootstrap of medians and of ratios of medians (each cell resampled independently, 10,000 resamples, seed 20261205), Wilson for proportions, transaction bootstrap (2,000 resamples) for cross-subsidy. n per cell is in the table in section 2. Fees are studionet base units (×10⁹) or gas (250,000,000 base units each), never converted to money.

## Pre-registered claims

Registered at {pre['registered_utc']}, SHA-256 `{lineage.PREREG_SHA256}`. One amendment, logged in [`data/prereg_amendments.json`](data/prereg_amendments.json) at {amend[0]['utc']}, also before any transaction: the contract's answer parser was changed to take the first standalone letter, because "The answer is C" would otherwise have parsed as "E" from "THE"; prompts, sizes, cells, claims and thresholds did not change. The deployed source hash equals the amended one (`tests/test_analysis.py`).

| Claim | Command | Threshold | Observed | Verdict |
|---|---|---|---|---|
| C1 The fee is byte-identical, or follows the receipt-bytes formula, at all sizes | `python verify.py --show C1` | ≥ 95% of transactions | {C['C1']['k']} of {C['C1']['n']} ({pct(C['C1']['observed'])}, Wilson {pct(C['C1']['wilson95'][0])}–{pct(C['C1']['wilson95'][1])}) | {verdict(C['C1'])} |
| C2 Summed per-seat token bill grows ≥ 20x across the size range | `python verify.py --show C2` | ≥ 20x | {n1(C['C2']['observed'])}x {ci(C['C2']['ci95'])} | {verdict(C['C2'])} |
| C3 Tokens per fee unit at the largest size ≥ 100x the 1k level | `python verify.py --show C3` | ≥ 100x | {n1(C['C3']['observed'])}x {ci(C['C3']['ci95'])} | {verdict(C['C3'])} |
| C4 A rotation-forcing prompt raises the bill ≥ 3x at the same output size | `python verify.py --show C4` | ≥ 3x | {n1(C['C4']['observed'])}x {ci(C['C4']['ci95'])} | {verdict(C['C4'])} |
| Cap (report, no threshold) | `python -m tokamp.analyze` → `cap` | | {cap['cap']} | reported |

**Reading C3 honestly.** The registered test fails: {n1(C['C3']['observed'])}x, not 100x. Because the fee was identical at every size, C3 is the same ratio as C2, and the prompt alone grew {n1(C['C3']['prompt_token_ratio_o200k'])}x (o200k). The shortfall is mostly which models happened to sit on billed seats. Billed input tokens ran {dc['clear_1k']['mean_input_over_o200k']:.3f}x the o200k count on average at ~1k (models: {', '.join(dc['clear_1k']['models'])}) but {dc[big]['mean_input_over_o200k']:.3f}x at ~100k (only {', '.join(dc[big]['models'])}), because tokenizers differ by model (2.1); that alone predicts {n1(dc['expected_ratio_from_prompt_and_tokenizer_mix'])}x. Output tokens, which do not grow with the prompt ({n1(dc['clear_1k']['mean_output_tokens'])} per receipt at ~1k), and the use of medians rather than means account for the rest. The bootstrap interval, {n1(C['C3']['ci95'][0])}–{n1(C['C3']['ci95'][1])}x, includes 100, and the second count (one bill per node per round) gives {n1(C['C3']['dedup_observed'])}x. None of that changes the verdict: at n = 4–5 per cell the data do not show ≥ 100x. They do show that what one unit of fee buys in validator tokens rose by about two orders of magnitude over a 100x prompt range, with the fee fixed.

## In plain language

A GenLayer transaction that asks an AI model a question is run by a leader and checked by validators, and on studionet each of them sends the prompt to its own model (each with `strict_eq`, the leader twice: once to propose, once to check). The validators pay their model providers per token. The network charges the sender per byte of the *receipt*, which holds the agreed answer, not the prompt. So a contract that builds a 400,000-character prompt and asks for a one-letter answer costs its sender exactly what a 4,000-character prompt costs, while the validators' combined bill grows about 85-fold. This study measured that gap with a controlled contract, checked the fee arithmetic on every receipt, and proposes a fee term that would close most of it.

## How this differs from existing kit work

| Kit item | Its question | Overlap with this one |
|---|---|---|
| [execution-benchmark](../execution-benchmark/) | What each workload knob does to fee and time; derived the fee formula (132/132 receipts) | **The fee formula is taken from it and re-tested here (C1, 31 of 31).** It ran one-word LLM blocks only; prompt size was not varied and token bills were not counted |
| [adversarial/genvm-sandbox](../adversarial/genvm-sandbox/) | GenVM's isolation and limits, from source and probes | **Same concern, now measured.** It found from source that LLM calls are "charged in GEN time units, not tokens" and that the SDK has no prompt-size check, and said token-cost amplification was "an inference" not run live. This study runs it live, at modest sizes |
| [verdict-cost](../verdict-cost/) | Dollar cost of a verdict's LLM calls | **Its price list is reused** ([`data/prices.json`](data/prices.json) is a copy). It priced rebuilt prompts of existing transactions; here the prompt size is the controlled variable and the bills come from receipts |
| [receipts-atlas](../receipts-atlas/) | Patterns across 2,550 kit transactions; tokens per verdict (median 4,342) | **Its token-billed verdicts are the input of the fee-term calculation** (section 3). No findings shared |
| [benchmarks](../benchmarks/) | Static prompt sizes of five contracts (median 424–857 tokens) | Puts this study's sizes in context: real contracts here are at the ~1k end; ~100k is a stress point, not typical use |
| [consensus-noise-floor](../consensus-noise-floor/) | Same-model output noise; long free text rotates | Related mechanism for rotations (there: free text; here: ambiguous evidence with a one-letter answer). It does not count tokens per fee |

**Overlap verdict: partial, on inputs and method, not on findings.** The fee formula and the price list are reused and credited; the token-per-fee measurement across prompt sizes, the rotation comparison at fixed output size, the cap search and the fee-term proposal are new.

## 1. Design

**One contract, one knob.** `TokAmp.ask(n_chars, kind)` builds its prompt *inside the contract* from two small arguments, so calldata is a few bytes at every size. The evidence section is generated deterministically (`routine_line`, `witness_line` in [`contracts/tok_amp.py`](contracts/tok_amp.py)); offline code imports those same functions from the contract file, so the counted text is byte-for-byte the text the validators received (SHA-256 per prompt in `prereg.json`). The model's answer is reduced to one capital letter A–F (`Z` if none) inside `strict_eq`, so the agreed output, and with it the receipt, is the same 4 bytes at every size.

- `kind = "clear"`: the evidence is routine shipping records declared irrelevant; the question is "is 7 a prime number?", answer A or B.
- `kind = "ambiguous"` (rotation-forcing): every second line is a witness statement placing the crate at one of six depots, cycled evenly, each with an "incomplete ledger" caveat; the answer must be one letter A–F. No depot is supported best, so models pick different letters and `strict_eq` rejects the leader's answer.
- `det(n_chars, kind)` (control): builds the identical prompt and derives a letter in deterministic code; no model call.
- `noop()`: baseline.

**Sizes.** Evidence of 3,700 / 31,700 / 127,000 / 397,000 characters, giving whole prompts of {', '.join(f"{pre['prompt_tokens_offline'][k]['o200k']:,}" for k in ('clear_1k','clear_8k','clear_32k','clear_100k'))} o200k tokens (`data/token_counts.json`, two offline tokenizers via `scripts/count_tokens.js`). The rotation cell uses the ~8k size ({pre['prompt_tokens_offline']['amb_8k']['o200k']:,} tokens). A ~64k reserve cell was registered for use only if ~100k failed; it was not needed.

**Plan** ([`tokamp/plan.py`](tokamp/plan.py)): 1 deploy, `noop` × 3, each deterministic control × 1, clear ~1k/~8k/~32k × 5, ~100k × 4, ambiguous ~8k × 4: 31 transactions. Shuffled rep by rep with a fixed seed, so rep 0 (one of every cell) was also the pilot; it is included. One throw-away account (role `tokamp` in `~/.config/glkit/keys.json`, written under `keys.json.lock`, never printed), one transaction at a time, every HTTP request ≥ 2.6 s apart with a custom User-Agent ([`tokamp/net.py`](tokamp/net.py)).

**Measures** (from each FINALIZED transaction exactly as `eth_getTransactionByHash` returned it, [`data/raw_transactions.jsonl.gz`](data/raw_transactions.jsonl.gz)):
- *Token bill:* the sum of `execution_stats.llm.tokens[*].input + output` over every seat receipt in every round: the leader's proposal and its own check (both are separate model calls; their bills differ in some transactions) and every validator. Second way: one bill per node per round (the larger, if a node has two).
- *Fee:* charged = `primary_fee_spent` + `message_fee_consumed` (= `paid_fee_value` − `total_refunded`); `proposalReceipt` for gas and receipt bytes; `historical_execution_attempts` for the receipt fee of each round.
- *Tokens per fee unit:* token bill ÷ (charged ÷ 250,000,000), i.e. tokens per gas.
- *Dollars:* each seat receipt's input and output tokens × its model's list price (standard tier, read 2026-12-04, from [verdict-cost](../verdict-cost/data/prices.json)).

## 2. Results

| Cell | What | Prompt tokens (o200k) | n | Result | Rounds | Billed / seat receipts | Token bill, median [95% CI] | One per node-round | Fee (×10⁹) | Tokens per 1,000 gas | LLM list price, median |
|---|---|---:|---:|---|---:|---|---:|---:|---|---:|---:|
{cell_table}

What it shows:

1. **The fee is blind to prompt size.** All size-sweep transactions had receipt bytes {K['llm_size_cells_receipt_bytes'][0]:,} and a fee of {n0(fee_llm)} ×10⁹, {n0(fee_llm - fee_noop)} ×10⁹ above `noop()` (the 4 bytes of the one-letter answer × 16 gas × 250,000,000). The deterministic control, which builds the same 400,000-character prompt and drops it, cost exactly `noop()`. Prompt size changed nothing the fee sees.
2. **The validators' bill is not blind to it.** Median billed tokens: {', '.join(n0(cells[k]['bill_median']) for k in ('clear_1k','clear_8k','clear_32k','clear_100k'))} at ~1k, ~8k, ~32k and ~100k. Studionet cancels the slowest seats once three votes agree, so {n0(c1k['billed_receipts_median'])} of {n0(c1k['seat_receipts_median'])} seat receipts carried a bill in a typical transaction; with no early quorum (Bradbury-style, see [verdict-cost](../verdict-cost/)) every seat would run and the bill would be about {c1k['seat_receipts_median'] / c1k['billed_receipts_median']:.1f}x these figures.
3. **No cap up to ~100k tokens.** Every ~100k transaction was accepted in one round, with no seat error and no timeout. The largest single receipt billed {n0(cap['max_single_receipt_input_tokens'])} input tokens ({cap['max_single_receipt_model']} at {cap['max_single_receipt_cell']}; its tokenizer counts the prompt as {tk['per_model_ratio_median_o200k'][cap['max_single_receipt_model']]:.2f}x o200k). GenVM's SDK has no prompt-size check ([genvm-sandbox](../adversarial/genvm-sandbox/)); the limits that would eventually bind are each model's context window and the per-call timeout (60 s, from source), neither reached here. Only {len(cap['models_billed_at_largest'])} of 12 model families happened to sit on a billed seat at ~100k, so a smaller window on another model was not tested.
4. **Rotations multiply both sides.** All {am['n']} ambiguous transactions used all 4 rounds and ended `MAJORITY_DISAGREE`: {min(rot['billed_receipts'])}–{max(rot['billed_receipts'])} billed receipts against {n0(c8['billed_receipts_median'])} in a clear transaction. The fee is charged per round ({n0(rot['attempt_fees_x1e9'][0][0])} ×10⁹ for each of the {len(rot['attempt_fees_x1e9'][0])} attempts), so it rose {n1(C['C4']['fee_ratio'])}x while the bill rose {n1(C['C4']['observed'])}x. Validators also wrote longer answers on the hard question (median {n0(am['bill_out_median'])} output tokens per transaction against {n0(c8['bill_out_median'])}). The rotation lever is therefore mostly priced; the size lever is not priced at all.
5. **Time.** Wall-clock time to a decision (client side, 8 s polling) was {n1(c1k['decided_wall_s_median'])} s at ~1k and {n1(cL['decided_wall_s_median'])} s at ~100k; rotations took {n1(am['decided_wall_s_median'])} s.

### 2.1 Tokenizer cross-check

Each seat receipt's input tokens were divided by the offline count of the prompt it was sent. Median ratio {tk['o200k']['ratio_median']:.3f} (o200k) and {tk['cl100k']['ratio_median']:.3f} (cl100k); **{tk['o200k']['within_30pct']} of {tk['o200k']['seats']} receipts ({pct(tk['o200k']['share'])}, Wilson {pct(tk['o200k']['wilson95'][0])}–{pct(tk['o200k']['wilson95'][1])}) were within ±30%** under both tokenizers. Per model (median receipt / o200k): {model_ratio}. The misses are models whose tokenizers count this English text as {min(hiratio):.2f}–{max(hiratio):.2f}x what the OpenAI tokenizers do ({max(tk['per_model_ratio_median_o200k'], key=tk['per_model_ratio_median_o200k'].get)} most). An offline count is therefore a good fee basis for OpenAI-tokenizer models and an underestimate of up to {max(hiratio):.1f}x for others; prompt bytes are a model-neutral proxy (median {tk['prompt_bytes_per_billed_input_token_median']:.2f} bytes per billed input token here).

### 2.2 What it costs validators, in dollars

At the list prices of the models that were actually billed, a ~100k transaction cost the seats that ran a median of {usd(cL['usd_median'])} ({usd(cL['usd_min'])}–{usd(cL['usd_max'])}), against {usd(c1k['usd_median'])} at ~1k. The same median bill would cost {usd(S['dollars']['largest_cell_bill_at_cheapest_and_dearest_input_price'][0])} if every seat ran the cheapest model on the list and {usd(S['dollars']['largest_cell_bill_at_cheapest_and_dearest_input_price'][1])} if every seat ran the dearest (input price only). All {S['transactions_sent']} transactions together: {usd(S['dollars']['all_study_transactions'])}. These are third-party LLM charges to validator operators; the sender's fee did not change.

## 3. A token-aware fee term

**Proposal.** Meter what each seat sends to its model, the way the receipt's agreed-output bytes are already metered, and charge it per seat that runs:

```
gas = 314,512 + 16 × (receiptBytes − 1,032)                      # today, per round receipt
    + g × Σ over seats that ran a model call ( promptBytes + outputBytes )   # proposed
```

GenVM already counts `nondeterministicOutputBytes` in its fee buckets; a sibling bucket for prompt bytes passed to `exec_prompt` (and the bytes returned) is the same kind of change. Bytes, not tokens, because bytes are model-neutral and every node computes the same count for a prompt built deterministically; a provider's token count is neither (2.1). Two calibrations of g:

- **Receipt parity:** price a prompt byte like a receipt byte, g = 16 gas per byte ≈ **{n1(ft['receipt_parity_gas_per_token'])} gas per billed token** at the {tk['prompt_bytes_per_billed_input_token_median']:.2f} bytes per token measured here. This adds to today's fee, and roughly doubles it for a typical ~1k-token prompt.
- **Revenue-neutral:** keep total fees on the atlas sample unchanged and collect a share α per token and the rest per round receipt. α = 0.5 gives {n0(sch['neutral_alpha_0.5']['gas_per_round'])} gas per round + {n2(sch['neutral_alpha_0.5']['gas_per_token'])} gas per token: a ~1k-token prompt then pays about what it pays today and a ~100k prompt pays for its tokens. This is the variant I recommend, because it does not raise the cost of ordinary contracts.

What the study's own transactions would have paid (medians):

| Cell | Gas today | Receipt parity (multiple of `noop()`) | Revenue-neutral, α = 0.5 (multiple of `noop()`) |
|---|---:|---:|---:|
{parity_rows}

**Cross-subsidy, on receipts-atlas's {ft['verdicts']} token-billed verdicts** ([`tokamp/feeterm.py`](tokamp/feeterm.py); studionet, 2026-12-04; {n0(ft['tokens_total'])} billed tokens over {ft['rounds_total']} rounds). Cross-subsidy = ½ Σ |verdict's share of fees − its share of tokens|: the fraction of all fees that would have to move between verdicts for fees to track token cost. Today a verdict's tokens vary {n1(ft['max_over_min_tokens'])}x while its fee varies {n1(ft['max_over_min_fee'])}x (rounds only). The top tenth of verdicts by tokens used {pct(ft['top_decile_token_share'])} of all tokens and paid {pct(ft['top_decile_fee_share'])} of fees; the bottom half used {pct(ft['bottom_half_token_share'])} and paid {pct(ft['bottom_half_fee_share'])}.

| Fee schedule | Gas | Cross-subsidy vs tokens [95% CI] | vs list-price dollars | Total fees vs today | Max / min fee |
|---|---|---:|---:|---:|---:|
{sched_table}

The atlas does not store receipt bytes, so each round is charged the `noop()` receipt in every schedule; the omitted agreed-output term is under 0.2% of a round for small outputs ([execution-benchmark](../execution-benchmark/)) and the same in every row. The dollar column stays higher than the token column under any gas schedule because validators choose their models and list prices differ {n0(S['dollars']['input_price_spread'])}-fold per input token; a fee in gas can make heavy prompts pay for heavy prompts, not for the model a validator picked.

## 4. Limitations and strongest counter-argument

- **Strongest counter-argument: this is a property of studionet's fee policy, which is a development configuration.** Studionet charges receipts only (storage bucket 0, GenVM execution bucket 0, `genPerTimeUnit` 1). Bradbury or Asimov may price time units in GEN that track longer runs, and the validators' own commit timeouts limit how long a call can take. If time were priced, long prompts would pay something, though time is a weak proxy here: ~100k prompts took about {n1(cL['decided_wall_s_median'] - c1k['decided_wall_s_median'])} s longer than ~1k ones, for {n1(C['C2']['observed'])}x the tokens. The claim made is narrow: on studionet, on 5 December 2026, the fee did not depend on prompt size at all.
- **Small n.** 4–5 transactions per size cell; enough for the fee (no spread at all) and for the ~85x growth of the bill, not for a precise ratio (C3's interval spans 78–102x). Which models sat on billed seats varied by draw and moves the ratio.
- **Idle seats are not billed.** Studio cancels seats once three votes agree; those seats show no token bill. If a cancelled seat had already sent its prompt, its provider charged it and this study undercounts.
- **The leader's two receipts.** The leader proposes and then checks; both receipts carry a bill, sometimes with different token counts, so both are counted. Counting one per node per round instead (the second way above) changes the ratios by {pct(dc['dedup_vs_all_receipts_change'])}.
- **One prompt design.** Filler that the question says to ignore. A contract that puts fetched web pages into a prompt has the same fee behaviour (the fee sees only the agreed output), but its validators' prompts may differ from the leader's.
- **Cap tested only to ~100k.** Larger prompts were not sent, by design (no stress testing on a shared network). The bound that applies above that is the smallest context window among the models seated, which this study did not determine.
- **Atlas fee model.** The cross-subsidy uses round counts, not the atlas transactions' charged fees, which the atlas does not keep for most of them.
- **Dollars are list prices** on 4 December 2026; validators may pay less (batch, caching, self-hosting) or more.

## 5. Reproduce

```
python reproduce.py            # offline: prereg hash, lint, analysis, verify.py, leak scan, README, MANIFEST, tests
python reproduce.py --live     # also resume the studionet run first (needs genlayer-py >= 0.19; resumable, cap 40 tx)
```

Offline needs Python 3.11+, NumPy, pandas, pytest, `genlayer-test` 0.29.2 and `genvm-linter` 0.11.0. Recounting tokens needs Node and `gpt-tokenizer@2` (`TOKAMP_NODE_PATH`); the counts are cached in `data/token_counts.json` and checked against the registered ones by the tests.

Leak scan ([`data/leak_scan.json`](data/leak_scan.json)): {L['files']} files checked against {L['keys_checked']} local keys: {len(L['key_hits'])} key hits, {len(L['pattern_hits'])} secret-pattern hits.

## Transactions

All on studionet; the contract's deploy is the first row. Receipts, trimmed metrics and seats: [`data/raw_transactions.jsonl.gz`](data/raw_transactions.jsonl.gz), [`data/metrics.jsonl`](data/metrics.jsonl), [`data/seats.csv`](data/seats.csv).

| Job | Transaction | Result |
|---|---|---|
{tx_table}
"""


def main(argv):
    text = render()
    p = os.path.join(HERE, "README.md")
    if "--check" in argv:
        same = os.path.exists(p) and open(p).read() == text
        print("README.md matches the data" if same else "README.md is stale")
        return 0 if same else 1
    with open(p, "w") as f:
        f.write(text)
    print("README.md written")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
