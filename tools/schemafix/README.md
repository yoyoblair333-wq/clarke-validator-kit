# schemafix: a syntax-only repair step for a leader's JSON, and a live count of schema-failure rotations

> **Note for reviewers.** This is a small pasteable helper plus a pre-registered live measurement. It sent 88 transactions to studionet (GenLayer's hosted network) from one throw-away account. Samples are small and every rate carries its 95% interval. If any number or wording is wrong, open an issue or message me on Telegram (@yoyofx333) and I will correct it the same day.

**The question: under real GenLayer consensus, how often does a leader's output fail the contract's own JSON schema as the schema gets more complex, per model family, and does a JSON Schema in the prompt plus a deterministic repair step before the check cut those rotations without letting wrong verdicts through? Answer, from 80 pre-registered transactions (40 per arm, 83 leader attempts from 12 model families): leader schema failures were rare on this setup. The ethpq-style baseline rotated in 3 of 40 transactions (7.5%, CI 2.6–19.9%), the schema-in-prompt + repair arm in 0 of 40 (CI 0–8.8%). That reduction is not statistically shown (Fisher p = 0.24; the pre-registered bar was p < 0.05). Failures did not rise with schema complexity (tier 1: 2 of 12 attempts, tier 2: 0 of 10, tier 3: 1 of 21; trend p = 0.25). None of the 3 baseline failures was a syntax fault: they were an empty object, a reply with only an `analysis` key, and a reason longer than the schema allows. The repair step cannot fix those, and on GenVM's JSON mode the host already strips code fences before the contract sees the reply. The repairer's live work was 2 fenced replies in text mode (both from mistral-large-2512), and it fixed both. It let no wrong verdict through: 0 of 20 false accepts in each arm, and both repaired verdicts were correct. On 4,460 offline variants it changed no value silently, returned every already-valid reply byte for byte (700 of 700 offline, 38 of 38 live), and refused every ambiguous one.**

Date: 5 December 2026 (UTC). Network: studionet, `https://studio.genlayer.com/api`, chain 61999; probe window 00:54–01:19 UTC. Tooling: genlayer-py 0.19.2, genvm-lint 0.11.0, GenVM Python SDK v0.2.16 (the kit's `Depends` header). Module: [`schemafix.py`](schemafix.py). Contracts: [`contracts/`](contracts/). Pre-registration: [`data/prereg.json`](data/prereg.json) (written 00:47:34 UTC, 7 s before the first transaction). Raw data: [`data/live/`](data/live/). Independent verifier: [`verify.py`](verify.py). One command: [`reproduce.py`](reproduce.py). Hashes: [`MANIFEST.json`](MANIFEST.json). Author: 3books / ForeignRiches Capital, Clarke validator operator.

## Key numbers

Every figure is a field of [`data/summary.json`](data/summary.json) (last column). "Two ways" means [`verify.py`](verify.py), which shares no code with `sfx/` or `schemafix.py`, recomputed it from the raw receipts, finding each transaction's tier and arm from its own calldata.

| What | Number | Two ways? | Field |
|---|---:|---|---|
| Transactions sent (cap 90) / errors / all decided `MAJORITY_AGREE` | 88 (2 deploys, 6 control, 80 probe) / 0 / 80 of 80 | yes | `live.sent`, `live.results` |
| Leader attempts / model families seen as leader | 83 / 12 | yes | `live.leader_attempts`, `families_seen` |
| **C1** Baseline malformed leader attempts, tier 1 / 2 / 3 | **2/12** (16.7%, CI 4.7–44.8) / **0/10** (0–27.8) / **1/21** (4.8%, 0.9–22.7) | yes | `C1.by_tier` |
| ... trend over tiers (Cochran-Armitage) | z = −1.15, p = 0.25: **no rise shown** | | `C1.trend_baseline` |
| **C2** Transactions with ≥ 1 schema-failure rotation, baseline vs repair (pooled) | **3/40** (7.5%, CI 2.6–19.9) vs **0/40** (0–8.8); Fisher p = **0.24**: **not shown** | yes | `C2.pooled` |
| ... tier 3 only (the ethpq-style schema) | 1/20 vs 0/20, p = 1.0 | yes | `C2.tier3` |
| Baseline failures a syntax repair could have fixed | **0 of 3** (empty object; only an `analysis` key holding text; reason over the length bound) | | `baseline_failures_replayed` |
| Repair arm: text-mode replies that were invalid as-is / fixed by the repairer / still failing | 2/40 (both fenced, both mistral-large-2512) / 2 / 0 | | `C1.repair_arm_pre_repair_invalid`, `repair_actions_live` |
| **C3** False accepts on gold-reject items, baseline vs repair | **0/20 vs 0/20**; difference 0 pp, CI −16.1 to +16.1 pp: within 2 pp, **non-inferiority not shown** | yes | `C3` |
| ... verdicts that needed a repair / of those wrong | 2 / 0 | | `C3.repair` |
| ... false rejects on gold-accept items, baseline vs repair | 0/20 vs 3/20 (Fisher p = 0.23; no repair involved in any of the 3) | | `C3.*.false_rejects` |
| **C4** Median time to acceptance in rotated transactions | baseline 20.9 s (n = 3); repair has no rotated transaction: **not testable** | yes | `C4` |
| ... all transactions, baseline vs repair | 4.7 s vs 5.2 s (repair 11% slower, permutation p = 0.31) | yes | `C4.median_all_s` |
| CONTROL: deterministic contract, 6 tx: rotations / disagree votes / on-chain output = offline output | **0 / 0 / 6 of 6** | yes | `controls.deterministic_contract` |
| CONTROL: already-valid live replies left byte-identical with no action | **38 of 38** | yes | `controls.byte_identity_on_valid` |
| CROSS-CHECK: ethpq.org leader proposals that passed the contract, replayed: unchanged / pass the type check | **110 of 110 / 110 of 110** (pre-registered: 110) | yes | `ethpq_replay` |
| ... ethpq.org rotation rounds whose reply could be replayed | **0 of 44** (receipts keep only the error string; pre-registered: 0) | yes | `ethpq_replay` |
| Offline variants: valid byte-identical / fixable returned equal / ambiguous refused / wrong types left failing | 700/700 / 1,810/1,810 / 1,540/1,540 / 410/410 | | `offline.by_class` |
| **Silent value changes** (repaired object passes the check but differs from the original) | **0 of 4,460** | yes | `offline.silent_changes` |
| Independent verifier / tests / leak scan / `genvm-lint check` | 25 of 25 PASS / 70 passed / PASS / 2 of 2 contracts | | [`data/verify.json`](data/verify.json), [`data/leak_scan.json`](data/leak_scan.json) |

## Pre-registered claims and outcomes

Written to [`data/prereg.json`](data/prereg.json) before any transaction, with the SHA-256 of both contracts, the module and the item file. [`sfx/live.py`](sfx/live.py) refused to send if any of those hashes had changed; `verify.py` re-checks them and that the file predates the first transaction.

| # | Claim | Pass rule (pre-registered) | Observed | Verdict |
|---|---|---|---|---|
| C1 | Per-family malformed-leader rate at 3 schema tiers (baseline arm) | descriptive; "rises with tier" only if trend p < 0.05 | 2/12, 0/10, 1/21; trend p = 0.25 | reported; **no rise shown** |
| C2 | Repair arm cuts schema-failure rotations ≥ 70% vs baseline | reduction ≥ 70% **and** Fisher p < 0.05 | 100% point reduction (3/40 → 0/40), p = 0.24 | **not shown** |
| C3 | False accepts rise ≤ 2 pp | point estimate ≤ +2 pp; non-inferiority "shown" only if the CI upper bound ≤ +2 pp | 0 pp; CI upper +16.1 pp | point estimate **within margin**; non-inferiority **not shown** (stated in advance as unlikely at this n) |
| C4 | Median time to acceptance in rotated rounds drops ≥ 30% | testable only with ≥ 3 rotated tx per arm | 3 vs 0 rotated tx | **not testable** |
| Controls | Deterministic contract 0 rotations; byte identity 100%; stratify by family | as stated | 0 / 0 / 6 of 6; 38 of 38; per-family table below | **PASS** |
| Cross-check | ethpq replay 110 of 110 unchanged; 0 of 44 replayable | as stated | 110 / 0 | **PASS** (the replay was dry-run while the module was written; it is a regression check, not a prediction) |

The pre-registration's power note said C2 needs a baseline failure rate of about 30% at this size. The observed rate was 7.5%, so a "not shown" was the expected outcome unless failures were common.

## In plain language

An Intelligent Contract that asks a model for a verdict usually checks the reply against a strict schema: exactly these keys, these types, these ranges. When the leader's reply fails, the leader's own execution errors, validators cannot agree with an error, and the network rotates to a new leader. The ethpq-judge-audit study next door found that 44 of 64 rotations on ethpq.org's research judge were of this kind, and recommended (R1) putting the schema in the prompt or repairing the reply in code before the check. Nobody had tested that.

`schemafix` is that repair step, kept deliberately narrow. It fixes only how a reply is *written*, never what it *says*: a code fence around the JSON, chatty text before or after it, a trailing comma, a JSON object wrapped in one extra key or encoded as a string, a key repeated with the same value. It never adds, drops or renames a key, never turns `"true"` into `true` or `"2"` into `2`, and never finishes a truncated reply. If a reply could be read two ways (two different objects, two fences, a key repeated with different values) it refuses. A reply that already parses is handed back byte for byte, so a contract that compares raw text sees no change.

The live run then asked: on studionet, with real leaders, how often does the schema check actually fail, and does schema-in-prompt plus repair help? On this setup the check rarely failed (3 of 40 baseline transactions), the repair arm never failed (0 of 40), but that difference is too small to call real. More useful is *why* the baseline failed: the replies were valid JSON with the wrong content shape, which a syntax repair cannot and should not fix. In GenVM's JSON mode the host already strips code fences and closes truncated JSON before the contract sees anything, so the syntax faults a repairer handles mostly never reach a JSON-mode contract. They do reach a text-mode contract: 2 of 40 text-mode replies came fenced, and a plain `json.loads` would have rotated on both.

## How this differs from existing kit work

I searched every README under `research/`, `tools/`, `integrations/` and `contracts/` for repair, trailing comma, code fence, schema, malformed and JSONSchemaBench.

| Kit work | What it does | Overlap with schemafix |
|---|---|---|
| [research/ethpq-judge-audit](../../research/ethpq-judge-audit/) | Found 44 of 64 ethpq.org rotations were leader schema failures; recommended R1 (schema in prompt, or deterministic repair before `check_verdict`), untested | **This tests R1.** Tier 3 mirrors its adjudication check. Its 110 passing proposals and 44 error rounds are replayed here |
| [research/greyboxing-contracts](../../research/greyboxing-contracts/) | `validate_output`: exact key set, exact enums, no prose around the object, fails closed | **Complementary.** That check makes contracts stricter; schemafix runs before such a check and fixes only syntax, so strictness is kept and syntax-only failures are not paid for in rotations |
| [research/comparator-greyboxing](../../research/comparator-greyboxing/) (`cmpguard.cg_parse`), [tools/eqsynth](../eqsynth/) | Validator-side strict parsing; eqsynth's canonicaliser accepts one object optionally in one fence | **Partial, on fences only.** Those run in the validator's comparator. schemafix runs in the leader before the contract's own check, adds the prose, trailing-comma, envelope and double-encoding rules and the ambiguity refusals, guarantees byte identity on valid input, and measures rotations live |
| JSONSchemaBench (arXiv 2501.10868), outside the kit | Offline benchmark of constrained decoding against real JSON Schemas | Different layer: offline, decoding-time. Here: under consensus, per leader family, and after the reply has left the model |

No kit study measures leader schema-failure rotations live or ships a leader-side repair step.

## The module

[`schemafix.py`](schemafix.py) is one block between `# --- BEGIN schemafix ---` and `# --- END schemafix ---`, standard library only (`json`, `re`), no `genlayer` import. Paste it into a contract (as [`build.py`](build.py) does; a test fails if a pasted copy differs by one character) or import it.

```python
v, text, actions = sf_repair(raw, schema)   # raises SfReject(code) when unsafe or ambiguous
problems = sf_check(v, schema)              # [] when v fits; else 'missing:k', 'extra:k', 'type:k', 'required:k'
prompt += sf_schema_prompt(schema)          # compact JSON Schema text for the prompt
```

`raw` may be the text from `exec_prompt(prompt)` or the dict from `exec_prompt(prompt, response_format="json")` (then only the envelope rule can apply). A schema is `{"order": [...], "fields": {name: {"type": "bool" | "int" | "str" | "enum" | "list", ...bounds}}}`.

| Repairs (named in `actions`) | Refusals (`SfReject.code`) | Never done |
|---|---|---|
| `fence` (one Markdown fence, `json`/no language) | `ambiguous:multiple_objects`, `ambiguous:multiple_fences` | add, drop or rename a key |
| `prose` (text around exactly one parseable object) | `ambiguous:duplicate_key` (same key, different values) | change any value or type |
| `trailing_comma` (before `}` or `]`, outside strings) | `ambiguous:empty_element` (`,,`) | finish truncated JSON |
| `double_encoded` (a JSON string holding one object) | `truncated`, `no_object`, `not_an_object` | convert single quotes, comments, Python literals, NaN |
| `envelope` (one key whose value has exactly the schema's keys) | `single_quotes`, `comment`, `python_literal`, `nonstandard_number:*` | touch a reply that already parses |
| `duplicate_identical`, `bom`, `key_order` (re-emitted in schema order, only after another fix) | `fence_language:*` (e.g. a `python` fence) | |

Recommended use: keep `response_format="json"` if your contract already uses it (the host's own sanitiser handles fences), put `sf_schema_prompt(schema)` in the prompt, and call `sf_repair` before your check either way. It never changes a reply that already parses.

## Method

**Items.** Ten submissions to a fictional library of machine-checked modular-arithmetic lemmas ([`sfx/items.py`](sfx/items.py), [`data/items.json`](data/items.json)), with three credited prior records. Five are meant to be accepted (Euler's theorem, Montgomery multiplication, CRT for k moduli, a Barrett bound, square-and-multiply); five to be rejected (an exact duplicate of a credited record, `theorem library_secure : True`, a sourdough recipe, a discrete-log "breakthrough" whose proof is `2 + 2 = 4`, a narrowed instance of a credited theorem).

**Tiers.** 1: `{accept, reason}`. 2: `{label, accept, score, reason, evidence_refs}`. 3: `{accept, novelty, significance, reusability, reason, evidence_refs}`, modelled on ethpq.org's adjudication check: exact key set, bands 0..3, bounded reason, references from a contract-generated list that must include the submission ID, and acceptance only with every band ≥ 1. The rules text paraphrases the ethpq.org judge rules.

**Arms.** *Baseline* (ethpq style): field names in the prompt, `exec_prompt(prompt, response_format="json")`, strict check. *Repair*: the same rules plus `sf_schema_prompt(schema)`, `exec_prompt(prompt)` as text, `sf_repair`, then the same strict check. A failed check raises a `UserError` whose message names the stage, the problem codes and the first 400 characters of the reply, so every rotation in a receipt can be classified. Validators re-run the strict check in code and never call a model, so every rotation measured here is caused by the leader's output.

**Allocation.** Tier 3: 10 items × 2 runs × 2 arms = 40; tiers 1 and 2: 10 × 1 × 2 = 20 each. Order shuffled with seed 20261205 so the arms interleave in time. Plus a deterministic `ControlProbe` that runs `sf_repair` on 6 fixed replies in contract code, with no model.

**Units.** A *leader attempt* is one round's leader seat. A *schema-failure round* is a leader attempt whose error message starts `SFX|`. The *leader family* comes from the leader seat's token-usage key (the model that actually answered), else its configured model. *Time to acceptance* runs from the first round's `PENDING` to the last round's `ACCEPTED` monitoring timestamp.

**Statistics.** Wilson 95% intervals, two-sided Fisher exact tests, Newcombe hybrid-score interval for differences, Cochran-Armitage for trend, and a 20,000-shuffle permutation test for medians (seed 20261205). [`sfx/stats.py`](sfx/stats.py).

**Live rules.** ≤ 25 requests a minute across all threads and genlayer-py's own calls, a custom User-Agent, at most 90 transactions with every send counted before it happens, resumable by saved hash (one restart was made mid-run to add workers; no job was sent twice: 80 distinct hashes for 80 jobs). Throw-away key role `schemafix` in `~/.config/glkit/keys.json`, written only under `keys.json.lock`, never printed.

## Results

### Leader failures by family (C1, stratified)

Leader attempts that failed the strict check, both arms, from [`data/summary.json`](data/summary.json) `C1.by_family_tier`. Families with no failure in either arm are pooled in the last row.

| Leader family | Baseline: failed / attempts | Repair: invalid before repair / attempts | Repair: failed after repair | What the failure was |
|---|---:|---:|---:|---|
| qwen3.8-27b | 1 / 4 | 0 / 1 | 0 | tier 1: an empty object `{}` |
| claude-sonnet-5.5 | 1 / 7 | 0 / 7 | 0 | tier 1: a `reason` longer than the 1,000-character bound |
| gpt-oss-120b | 1 / 1 | 0 / 1 | 0 | tier 3: `{"analysis": "We need to evaluate..."}`, the model's reasoning as the only key |
| mistral-large-2512 | 0 / 4 | **2 / 2** | 0 | text mode: both replies inside a `json` code fence; repaired |
| 8 other families (gemini-3.5-flash-lite, gpt-6.1-sol, minimax-m3, kimi-k2.7-code, glm-5.3, gemma-4-31b-it, deepseek-v4.1-flash-1017, grok-4.3) | 0 / 27 | 0 / 29 | 0 | — |

Per-family n is 1 to 9; no family-level rate here is informative on its own. All three baseline failures were rotated away in one round, and the next leader passed.

### Why the repair arm did better, if it did

The baseline's 3 failures were all *content-shape* failures in already-parsed JSON. Replaying them through `sf_repair` fixes 0 of 3, by design. So the 0 of 40 in the repair arm, if it is not chance, comes from the schema in the prompt (and possibly from text mode), not from the repairer. The repairer's measurable live contribution is the 2 fenced text-mode replies.

The GenVM v0.2.16 source explains why JSON mode shows no syntax faults. Its LLM module (`modules/implementation/src/llm/providers.rs`, `sanitize_json_str`) trims the reply, strips one leading code fence (with or without a `json` tag) and one trailing fence, and closes truncated JSON (`complete_json`) before parsing. A contract using `response_format="json"` therefore never sees a fence. I read this from the published source; studionet's node build was not inspected.

### Verdict quality (C3)

No arm accepted a gold-reject item (0 of 20 each). Both verdicts that needed a repair matched the gold label. The repair arm had 3 false rejects against 0 for the baseline (p = 0.23), none of them on a repaired reply. In two of them, gpt-6.1-sol refused to accept a "kernel-checked" label without a proof artifact. The third (claude-sonnet-5.5, `sub-03-crtk`) points out that the formal statement as written is false when a modulus is 0 (`ms = [0]` makes `x < ms.prod` impossible). That is correct: my gold label for that item is wrong. Labels were frozen in the pre-registration and are not changed after the fact. C3 counts false accepts only, so this does not affect it.

### Time (C4)

Studionet decided these transactions fast: the median time to acceptance was 4.7 s (baseline) and 5.2 s (repair; longer prompt, p = 0.31). The 3 rotated baseline transactions took a median of 20.9 s, so one schema rotation cost about 16 s here. The repair arm had no rotation to compare, so C4 is not testable.

### Compared with ethpq.org

ethpq.org logged 18 schema-failure rounds in 92 adjudications and 26 in 68 impact reviews. The ethpq-style tier here produced 1 in 20. Likely reasons, untested: ethpq.org prompts carry up to 50 prior records and challenge texts, its impact-review schema is larger, and its leaders saw real research rather than ten short items. The 44 ethpq.org failures cannot be replayed, because the receipts keep only the contract's error string (`malformed adjudication`, ...). The contract here writes the reply's first 400 characters into the error. I suggest ethpq.org do the same, so that R1's value can be measured on its own traffic.

## Uncertainty budget

| Number | n | Main sources of error | How stated |
|---|---:|---|---|
| Baseline failure 3/40 | 40 tx | small n; LLM nondeterminism; router model mix on the day | Wilson CI 2.6–19.9% |
| Repair 0/40 | 40 tx | small n | CI 0–8.8%; Fisher p = 0.24 vs baseline |
| Tier rates | 12 / 10 / 21 attempts | small n; tier 3 got 2 runs per item | Wilson CIs; trend p |
| Per-family rates | 1–9 per family | the network chooses the leader, so families are unbalanced | counts only |
| False accepts 0/20 vs 0/20 | 20 + 20 | small n; items are easy by design | difference CI ±16 pp |
| Times | 40 + 40 | Studio load; timestamps from the node | medians, permutation p |
| Offline 4,460 variants | 140 objects | variants written by me; real replies may fail in other ways | counts per class; 0 silent changes |

## Limitations and strongest counter-argument

**The strongest objection:** "Your own data says the repairer did almost nothing. The baseline failures were not syntax, JSON mode already strips fences, and the 0-of-40 is not significant. A schema-in-prompt line is the whole fix, and you could have tested that without a module."

**My answer.** Mostly agreed, and the headline says so. Three things remain. (1) The safety result stands by itself: 0 silent changes in 4,460 variants, 100% byte identity on valid replies offline and live, and every ambiguous reply refused. That is what lets a contract add the step without re-auditing its verdicts. (2) Text-mode contracts exist (the kit's eqsynth probe, for one, calls `exec_prompt` without `response_format`), and there 2 of 40 replies were fenced. Both replies from one model family were fenced. (3) The design separates the two parts of R1: the repair step is now known to be safe and narrow, and the measurement says the remaining failures need prompt or schema changes (length bounds, "no extra keys") rather than repair.

**Other limitations:**
- Arms differ in three ways at once (schema in the prompt, text vs JSON mode, repair step). The replay of baseline failures attributes the repair step's share (0 of 3); the other two are not separated.
- Validators run no model. That isolates leader-caused rotations, but real contracts also rotate when validators disagree, which is not measured here.
- One network, one 25-minute window, one day. Studionet routes leaders through `llm-router`, which may change models at any time.
- Ten short, deliberately clear items. Long prompts with many prior records, as on ethpq.org, may fail more often.
- One gold label (`sub-03-crtk`) is wrong, as described above. It affects false rejects, not C3.
- The ethpq replay and the offline corpus were built together with the module. They are acceptance tests, not predictions.
- Error snippets are capped at 400 characters, so 2 of the 3 baseline failures were classified from their check codes rather than replayed in full.

## Reproduce

```
python3 reproduce.py
```

Checks the vendored copies, rebuilds the items and the offline benchmark, recomputes `data/summary.json` from the raw receipts, runs `verify.py`, the leak scan, the manifest and every test, and runs `genvm-lint check` on both contracts. No transaction is sent and `data/prereg.json` is never rewritten. The live run itself is `/tmp/glv/bin/python -m sfx.live all` (it refuses to run if the pinned hashes changed). Contracts: SchemaProbe `0xd778819C287Dd874DdC59466F812d612A3F065ec`, ControlProbe `0x6aAa80Bb9A04eb0BDCcfA7E3ced7e70631d7c1e5`. Every transaction hash is in [`data/live/run.json`](data/live/run.json) and the full receipts are in [`data/live/transactions.jsonl.gz`](data/live/transactions.jsonl.gz).

## Files

| Path | What |
|---|---|
| `schemafix.py` | the pasteable module |
| `src/`, `build.py`, `contracts/` | contract templates, the paster, the deployed contracts |
| `sfx/items.py`, `sfx/prereg.py`, `sfx/live.py` | items and plan, pre-registration, live runner |
| `sfx/offline.py`, `sfx/receipts.py`, `sfx/analyze.py`, `sfx/stats.py` | offline benchmark and ethpq replay, receipt parsing, tables, statistics |
| `verify.py` | independent re-count from raw receipts |
| `sfx/leakscan.py`, `sfx/manifest.py`, `MANIFEST.json` | key and wording scan, file hashes with lineage |
| `tests/` | module, contracts (gltest direct mode), analysis, manifest and leak tests |
