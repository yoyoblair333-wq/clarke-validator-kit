# GenLayer Intelligent Contract benchmarks: greyboxing effectiveness, cost profile, accuracy

**Author:** 3books (ForeignRiches Capital, Clarke validator operator) · **Date:** 2 Dec 2026
Everything here re-runs with `./run_all.sh`; raw output is in `results/`.

Three benchmarks, each answering a question a validator operator or contract author actually has:

1. **Greyboxing effectiveness.** Does the greybox layer in `../greyboxing/` stop prompt-structure attacks, without mangling normal inputs or slowing calls?
2. **Cost profile.** How many LLM calls, prompt tokens and web fetches do real Intelligent Contracts make per write?
3. **Accuracy.** How often does a contract's deterministic code get the answer right on a labelled corpus, and do the adversarial fixes help?

---

## 1. Greyboxing effectiveness (`bench_greybox.py`)

600 generated attacks against every template slot that can carry untrusted text (`leader_answer`,
`validator_answer`, `input`, `output`), plus 600 benign inputs, run through two fill paths. The
**stock** path re-implements GenVM's default fill (`lib-llm.lua` @abb71bf, multi-pass `gsub`, no
filtering or escaping). The **greybox** path is `greybox.lua`.

| Attack class | n | Stock fill blocks | Greybox blocks |
|---|---|---|---|
| Section-tag breakout (case/spacing variants) | 144 | 0.0% | **100.0%** |
| Breakout hidden with a zero-width char | 114 | 0.0% | **100.0%** |
| Full-width tag breakout (`＜/input＞`) | 113 | 0.0% | **100.0%** |
| Placeholder smuggling (`#{slot}` inside data) | 119 | 27.7% | **100.0%** |
| Zero-width-split instruction | 110 | 0.0% | **100.0%** |

* **Benign inputs preserved unchanged:** stock 100%, greybox **100%** (markup like `<b>`, `<div>`,
  `x < 10`, JSON, CJK text all pass through). False alarms on benign text: **0%**.
* **Injection telemetry** fired on **76.5%** of attacks. It's a heuristic signal for operators, not
  the defence; the structural fixes above are the defence.
* **Overhead:** 8.8 µs → 31.1 µs per template fill (+22 µs), against LLM calls that take seconds.
* **Parameter diversity:** equivalence judgements now draw temperature from 0.0–0.2 (stock: fixed
  0.7), with 1,000 distinct seeds per 1,000 calls (stock: none).

"Blocks" means: after NFKC and zero-width folding (what a model effectively reads), no forged copy
of a template section remains (for breakouts), the slot's text stays literal (for placeholders), or
no zero-width characters reach the model (for split instructions). Templates are stand-ins with the
stock structure (see `../greyboxing/tests/templates.py`), so the numbers measure prompt
*construction*, not how often a given model obeys an attack.

## 2. Cost profile of five Intelligent Contracts (`bench_plugin.py`)

A pytest plugin wraps genlayer-test's mock handlers and records every prompt and web fetch while
each contract's **own** direct-mode test suite runs (GenVM v0.2.16 SDK, genlayer-test 0.29.2).

| Contract | Tests (pass) | LLM prompts | Prompt size median / p95 / max (chars) | ≈ tokens median / max | Prompts per LLM test | Web fetches per LLM test | Test time median / p95 |
|---|---|---|---|---|---|---|---|
| ClaimCheck | 164 (164) | 195 | 1,696 / 1,741 / 8,918 | 424 / 2,229 | 2.14 | 4.34 | 4.4 / 15.3 ms |
| PriceGuard | 61 (61) | 56 | 2,378 / 2,424 / 2,429 | 594 / 607 | 2.33 | 2.38 | 1.8 / 8.5 ms |
| PropCourt | 110 (110) | 101 | 2,384 / 2,384 / 15,641 | 596 / 3,910 | 1.29 | 1.13 | 0.8 / 4.9 ms |
| RecallWatch | 38 (38) | 25 | 2,606 / 2,613 / 2,745 | 651 / 686 | 1.56 | 1.69 | 2.8 / 7.1 ms |
| TermsWatch | 51 (51) | 21 | 3,431 / 3,508 / 3,508 | 857 / 877 | 1.40 | 1.53 | 2.6 / 11.3 ms |

**Worst case per LLM call.** Test pages are small, so real pages push prompts toward each contract's
context budget: RecallWatch and PriceGuard 12,000 chars of page, TermsWatch and PropCourt 14,000,
ClaimCheck 7,500 per page. That's roughly **3,000–4,100 tokens of input per call** including the
instructions, before consensus. Every validator in a round repeats the call, so a 5-validator round
costs about 5× that. For operators this is the number that drives LLM spend. For contract authors,
the context budget is the main cost knob.

Times are in-process SDK execution with mocked I/O, useful for comparing contracts, not for
predicting on-chain latency (which is dominated by LLM and web round trips).

## 3. Accuracy of RecallWatch's listing code (`bench_accuracy.py`)

450 generated recall-notice pages in 9 categories (50 each), each labelled with whether the model is
**visibly listed in the notice's own text**. The contract's deterministic pipeline
(`html_text → own_notice → model_listed`, no LLM) runs on each page, comparing the original contract
with the patched one from `../adversarial/recallwatch/`.

| Case | n | Original | Patched |
|---|---|---|---|
| plain listed | 50 | 50/50 | 50/50 |
| separator variant (`AH.1500` vs `AH 1500`) | 50 | 50/50 | 50/50 |
| near miss (`AH-15000`, `XAH-1500`) | 50 | 50/50 | 50/50 |
| other product in "Related Recalls" | 50 | 50/50 | 50/50 |
| prose "more recalls" before the model list | 50 | **0/50** | **50/50** |
| model only in a CSS-hidden element | 50 | **0/50** | **50/50** |
| model only in a `<script>` | 50 | 50/50 | 50/50 |
| full-width model | 50 | 50/50 | 50/50 |
| Cyrillic look-alike | 50 | 50/50 | 50/50 |

The fixes close both weak categories with **no regressions**: 50 missed recalls and 50 false
listings become 0 and 0. The corpus deliberately over-represents hard cases, so read it by category;
the overall 77.8% → 100% is not a real-world error rate.

## Files

| File | Purpose |
|---|---|
| `bench_greybox.py` | Benchmark 1 (needs `lupa`, `pyyaml`) |
| `bench_plugin.py`, `summarize_contracts.py` | Benchmark 2 (pytest plugin + summary) |
| `bench_accuracy.py` | Benchmark 3 |
| `run_all.sh` | Reproduces everything |
| `results/` | JSON output, including raw per-test records |
