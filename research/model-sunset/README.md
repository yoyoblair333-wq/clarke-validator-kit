# Model sunset calendar: which GenLayer validator configs break when AI providers retire models, and when

> **Note for reviewers.** This is a maintenance study and a small offline tool, not a vulnerability report. It reads the providers' own deprecation pages (all read on December 4, 2026), GenLayer's docs and GenVM's default config, and the studionet validator list and receipts this kit already saved. It sends no transactions, needs no API keys and contains no prices. Third-party Bradbury and Clarke validators do not publish their models, so nothing here says what they run. If the team sees an error or would like any wording changed, I will correct it the same day: open an issue or message me on Telegram (@yoyofx333).

**A validator's LLM config names model ids, and providers retire model ids on their own published schedules. Nobody in the GenLayer stack tracks those dates. This study does. Of the 33 model ids that GenVM's default config, GenLayer's docs, studionet's 20 validators and this kit's examples name, 5 have an announced shutdown in the next 18 months and 1 is already retired. GenVM's own default config still enables `grok-3`, which xAI retired on May 15, 2026: requests to it are now answered by `grok-4.3` under the old name, so no fallback runs and nothing in the node shows the change. On studionet, 1 of the 14 configured model families has an announced retirement in the next 6, 12 or 18 months: `mistral-large-2512` on April 30, 2027, the first choice of 1 of 20 validators and 5.7% of the 2,037 seats that answered. The larger risk is unannounced. `claude-sonnet-5-5` is listed as not retired before September 28, 2027; it sits in 7 of 20 chains, and if it went, 3 validators would fall back to `gpt-6.1-sol`. That would put 8 of 20 validators (40%) on one first-choice model. 8 of the 14 studionet families have no published retirement schedule at all.**

Date: December 4, 2026 (UTC). Author: 3books / ForeignRiches Capital, Clarke validator operator. Code: [`sunsetkit/`](sunsetkit/) (Python), checker [`sunset.py`](sunset.py), independent verifier [`verify.py`](verify.py). Data: [`data/`](data/). Outputs: [`out/`](out/), including the calendar as [CSV](out/calendar.csv) and [iCalendar](out/calendar.ics). Tests: [`tests/`](tests/) (48, offline). Evidence: [`MANIFEST.json`](MANIFEST.json) (SHA-256 of every data, source and output file, and what produced it). Verifier result: **PASS, 10 of 10 checks** ([`out/verify.txt`](out/verify.txt)).

## Key numbers

| What | Number | Kind |
|---|---:|---|
| Model ids named by GenVM's default config, GenLayer's docs, studionet's validators and kit examples | **33** (each mapped to one registry row) | read from config, docs and saved files |
| ...with a dated entry on the provider's own page | 9 | provider pages, read Dec 4, 2026 |
| ...announced shutdown on or before June 4, 2028 | **5**: `gpt-5` (Dec 11, 2026), `gpt-4o` and `gpt-4o-mini` (Jan 14, 2027), `gpt-5.1` (Apr 1, 2027), `mistral-large-2512` (Apr 30, 2027) | provider pages |
| ...already retired but still in a GenLayer config | **1**: `grok-3`, in GenVM's default (rc7 release and `main`), retired May 15, 2026 and silently redirected to `grok-4.3` | xAI page; GenVM config |
| ...past the provider's earliest retirement date, nothing announced yet | **1**: `claude-haiku-4-5` ("not sooner than" Oct 15, 2026). It is in GenVM's default, in both of the docs' default greybox chains, and in the docs' examples | Anthropic page |
| Studionet: model families configured / validators | 14 / 20 | saved validator list |
| Studionet families with an announced retirement within 6 / 12 / 18 months | **1 / 1 / 1** (`mistral-large-2512`, 7.1% of families) | computed |
| ...validators with it as first choice / anywhere in the chain | 1 / 1 | computed |
| ...share of the 2,037 answering seats in 906 saved receipts | **5.7%** (116 seats) | computed |
| ...where that validator goes after Apr 30, 2027 | its next candidate, `gpt-oss-120b` (first-choice count 1 → 2) | read from its router policy |
| Studionet families whose "not sooner than" date falls within 18 months | 1: `claude-sonnet-5-5` (Sep 28, 2027): 7 chains, 3 first choices, 15.3% of seats | computed |
| Largest first-choice share if both drop out of every chain | **gpt-6.1-sol: 5 of 20 (25%) → 8 of 20 (40%)** | computed |
| ...flip rate at those shares on ai-monoculture's testnet-style curve | 7.1% → 27.0% of transactions accepted with a changed model's answer | cited, not re-measured |
| Studionet families with no published retirement schedule | **8 of 14** (5 checked with no notice, 2 not checked, 1 floating alias) | provider and OpenRouter pages |
| How retired ids behave | OpenAI and Anthropic **reject** them (the fallback chain moves on); xAI and DeepSeek **redirect** them to a newer model (no fallback runs); OpenRouter's `kimi-k2.7-code` "always redirects to the latest model in the Kimi Pro family" | provider pages |

"Provider pages" means the deprecation or model page of the company that serves the model, read on December 4, 2026; the lines used are saved in [`data/sources/`](data/sources/) and every date in [`data/models.csv`](data/models.csv) names its source file and URL. "Computed" means counted from those dates and the saved studionet files by [`sunsetkit/build.py`](sunsetkit/build.py) and re-counted by [`verify.py`](verify.py). "Cited" means a figure from another study in this kit, not recomputed.

## In plain language

Each validator tells GenVM which AI models to call, by name, in a file called `genvm-module-llm.yaml` (or through a router policy on studionet). AI companies retire old model names on a schedule they publish on a "deprecations" page, usually months ahead. After the date, one of two things happens, depending on the company:

- **The request fails.** OpenAI and Anthropic do this. GenVM treats a failed call like any other error and tries the next model in the validator's chain. If there is no next model, the validator votes Timeout, which is penalised. If every validator on the default config loses the same model on the same day, they all fall back together.
- **The request is quietly answered by a different model.** xAI does this (`grok-3` is now answered by `grok-4.3`), and DeepSeek does the same for its legacy names. Nothing fails, so no fallback runs, and the validator now votes with a model nobody chose. The kit's [ai-audit-trail](../../tools/ai-audit-trail/) found one studionet execution billed to a different model than the one configured; a silent redirect is the kind of change that check exists for, except that here the bill shows the old name.

Some names never retire on a date because they are "floating": the name always points to the provider's newest model, so the model behind it can change with no warning at all.

This study lists every model name GenLayer software, docs and studionet use, looks each one up on its provider's page, and turns the dates into a calendar and a checker an operator can run against their own config.

## How this differs from existing kit work

No other tool or study in this kit looks at provider retirement dates. Overlap checked:

| Kit item | What it does | Overlap with this study |
|---|---|---|
| [tools/llm-chain](../../tools/llm-chain/) | Lints `genvm-module-llm.yaml`, builds greybox chains, probes each model live for errors, quota and credit | **None on dates.** It tells you a model answers *today*; this tells you when it will stop (or silently change) and what to replace it with. `sunset.py` reads the same config and chain-spec formats; it does not lint keys, hosts or capabilities |
| [tools/preflight](../../tools/preflight/) | Predicts whether validators will agree on a *contract's* LLM logic | None: contract side, not node config |
| [tools/glv-doctor](../../tools/glv-doctor/), [tools/glv-upgrade](../../tools/glv-upgrade/) | Host health checks; node version upgrades | None: neither reads model names |
| [research/ai-monoculture](../ai-monoculture/) | How many validators share a gateway, model or maker, and what an outage or behaviour change does to consensus | Reused, not repeated: this study reads its saved studionet validator list and seat counts, and cites its share curve for the consensus effect. What is new is *when* each shared model goes away and which way validators fall when it does |
| [tools/ai-audit-trail](../../tools/ai-audit-trail/) | Records after the fact which model each seat billed, and flags substitutions | Complementary: it detects a substitution once it has happened; this predicts the dated ones and lists the redirecting providers where the bill will not show it |

Material overlap: none. Three kit example files name models that are retiring; they are listed under Results (6.4) for whoever maintains them, and are not changed here.

## 1. Data and method

**Which model ids (read from files).** [`data/references.csv`](data/references.csv) lists every place a model id is named, with the id exactly as written:

- **GenVM's default LLM config**: the v0.3.0-rc7 release artifact this kit pinned ([ai-monoculture/data/genvm_rc7_llm_backends.json](../ai-monoculture/data/genvm_rc7_llm_backends.json), with its file hashes), checked against `main` on GitHub on December 4 ([S10](data/sources/S10_genvm_main_llm_yaml.txt)): same six models.
- **GenLayer's docs**: the default greybox text and image chains and the YAML examples on *Greybox Setup* and *GenVM Configuration* ([S09](data/sources/S09_genlayer_docs.txt)). Two models named only in prose (GPT-5, Claude Sonnet 4.6) are included and labelled `docs_prose`.
- **Studionet**: the 20 validators' chains from Studio's validator list saved by [ai-monoculture](../ai-monoculture/data/studionet_validators_raw.json). A router validator's order is read from its policy's fixed family weights (100, 10, 1); an OpenRouter validator's from its model list. Seat counts per family are ai-monoculture's `answering_family_counts` (2,037 seats billed for tokens in 906 saved receipts). Derived file: [`data/studionet_exposure.json`](data/studionet_exposure.json), with the input hashes inside.
- **This kit's own example files** (llm-chain example chain, glv-autopilot and gameday test fixtures).

**Which dates (read from provider pages).** For each model, the provider's deprecation or model page was read on December 4, 2026: OpenAI ([S01](data/sources/S01_openai_deprecations.txt)), Anthropic ([S02](data/sources/S02_anthropic_deprecations.txt)), Google ([S03](data/sources/S03_google_gemini_deprecations.txt)), xAI ([S04](data/sources/S04_xai_may15_retirement.txt)), Mistral ([S05](data/sources/S05_mistral_models.txt)), DeepSeek ([S06](data/sources/S06_deepseek_pricing.txt)), and, for models sold mainly through aggregators, OpenRouter's model pages ([S07](data/sources/S07_openrouter_pages.txt)) and Heurist's list ([S08](data/sources/S08_heurist_models.txt)). [`data/models.csv`](data/models.csv) holds one row per model: aliases, lifecycle, announcement date, shutdown date, the provider's "not sooner than" date where it gives one, what happens to requests after retirement, the replacement, the source id and URL. A row with a date and no source is refused when the file is loaded (tested).

| Lifecycle | Meaning | Models |
|---|---|---:|
| `deprecated` | Shutdown date announced | 5 |
| `retired_redirect` | Retired; the name now returns another model | 1 |
| `active_window` | Active; provider lists a "not sooner than" retirement date | 3 |
| `active_no_date` | Active; no retirement listed | 6 |
| `preview_no_date` | Preview with a listed replacement, no date | 1 |
| `no_schedule` | No notice on the pages read; the provider publishes no schedule for it | 8 |
| `floating_alias` | The name follows the provider's newest model | 2 |
| `not_listed` | Not found on the provider's pages; status not verified | 2 |
| `unchecked` | No page was checked | 4 |
| `local` | Runs on the operator's machine (Ollama) | 1 |

**Date logic** ([`sunsetkit/checker.py`](sunsetkit/checker.py)). On a given day and look-ahead of N days, a model is RETIRED (shutdown on or before today), RETIRED_REDIRECTED (same, but the provider redirects), RETIRING (shutdown within N days), DEPRECATED (announced, later than N days), WINDOW_OPEN (its "not sooner than" date has passed with nothing announced), WINDOW_SOON (that date falls within N days), FLOATING, PREVIEW, NO_SCHEDULE, UNCHECKED, NOT_LISTED, UNKNOWN or OK. A "not sooner than" date is never treated as a retirement: it is the earliest date the provider says retirement can happen.

**Windows.** 6, 12 and 18 calendar months from December 4, 2026 (June 4, 2027; December 4, 2027; June 4, 2028).

**Consensus effect.** For each scenario, every validator's first choice is replaced by the first model left in its own chain once the retired families are removed. The consequence for consensus is read from ai-monoculture's share curve ([share_sweep.csv](../ai-monoculture/data/share_sweep.csv), committee 5, Bradbury stakes, "changed" mode), not re-simulated.

## 2. The calendar

[`out/calendar.csv`](out/calendar.csv) and [`out/calendar.ics`](out/calendar.ics) (import into any calendar app). Every row that touches a GenLayer config, from today to June 4, 2028, plus the one retirement that already happened and is still configured:

| Date | Event | Model | Where GenLayer uses it | Replacement | On retirement |
|---|---|---|---|---|---|
| 2026-05-15 | **already retired** | `grok-3` (xAI) | GenVM default (enabled, last in priority) | `grok-4.3` | redirected to `grok-4.3` |
| 2026-10-15 | earliest retirement passed, nothing announced | `claude-haiku-4-5` (Anthropic) | GenVM default, docs greybox text and image chains, docs examples, kit examples | none stated (current Haiku: `claude-haiku-5-5`) | rejected (404), at least 60 days' notice |
| 2026-12-11 | shutdown | `gpt-5` (OpenAI) | docs prose only | `gpt-6.2-sol` | rejected |
| 2027-01-14 | shutdown | `gpt-4o` snapshots (OpenAI) | GenVM default, `openai` backend (disabled) | `gpt-6-luna` | rejected |
| 2027-01-14 | shutdown | `gpt-4o-mini` snapshot (OpenAI) | kit example (glv-autopilot fixture) | `gpt-6-luna` | rejected |
| 2027-02-17 | earliest possible, not announced | `claude-sonnet-4-6` (Anthropic) | docs prose only | (current Sonnet: `claude-sonnet-5-5`) | rejected |
| 2027-04-01 | shutdown | `gpt-5.1` (OpenAI) | kit example (gameday fixture) | `gpt-6.2-sol` | rejected |
| 2027-04-30 | shutdown | `mistral-large-2512` (Mistral) | studionet, 1 validator's first choice | Mistral Large 4 | not stated on the page read |
| 2027-09-28 | earliest possible, not announced | `claude-sonnet-5-5` (Anthropic) | studionet, 7 validators (3 first choice) | none stated | rejected |

Each event in the `.ics` file carries the source URL and the date it was read.

## 3. The checker

```bash
python3 sunset.py /path/to/genvm-module-llm.yaml            # your node's LLM config
python3 sunset.py chain.yaml --days 365                       # a tools/llm-chain chain spec
python3 sunset.py models.txt --json                           # one model id per line
python3 sunset.py validators.json                             # Studio's sim_getAllValidators output
```

It reads only the file you give it and [`data/models.csv`](data/models.csv): no network, no keys (a test checks the source for network imports and for the kit's key directory). Disabled backends are reported but cannot fail the run. Exit code 0 means nothing to do, 1 warnings, 2 a model is retired or retires within `--days` (default 180), so it can run from cron or before an upgrade. Each flagged line prints the date, the provider's replacement (marked when it is only the current model of the same line rather than a stated replacement) and the source URL.

GenVM's default config, today:

```
FAIL RETIRED_REDIRECTED grok-3  [xai]
     retired 2026-05-15; requests are now answered by grok-4.3 under the old name, ...
WARN WINDOW_OPEN        claude-haiku-4-5-20251001  [anthropic]
     provider's earliest retirement date (2026-10-15) has passed: retirement may be announced at any time ...
INFO RETIRING           gpt-4o  [openai (disabled)]
     shuts down 2027-01-14 (41 days); announced 2026-10-14
...
6 entries: 1 FAIL, 1 WARN, 3 INFO, 1 OK
```

Saved runs: [GenVM default](out/check_genvm_default.json) (exit 2), [docs default greybox chains](out/check_docs_greybox_default.json) (exit 1: one open window, one preview, nothing retiring), [studionet's 20 validators](out/check_studionet_validators.json) (exit 2: the Mistral validator).

## 4. Results

### 4.1 Studionet: what retires, and where validators fall

| Window (from Dec 4, 2026) | Announced retirements | First choice of | In chains of | Answering seats | "Not sooner than" dates in the window |
|---|---|---:|---:|---:|---|
| 6 months (to Jun 4, 2027) | `mistral-large-2512` | 1 of 20 | 1 | 5.7% | none |
| 12 months (to Dec 4, 2027) | `mistral-large-2512` | 1 of 20 | 1 | 5.7% | `claude-sonnet-5-5` (7 chains, 3 first choices, 15.3% of seats) |
| 18 months (to Jun 4, 2028) | `mistral-large-2512` | 1 of 20 | 1 | 5.7% | same |

- **The announced part is small.** One validator loses its first choice on April 30, 2027 and moves to `gpt-oss-120b`, its next candidate. No other studionet family has a published shutdown.
- **The unannounced part is where concentration grows.** `claude-sonnet-5-5` is one of the three most-used families (311 of 2,037 seats). Its row says only "not sooner than September 28, 2027", and Anthropic gives at least 60 days' notice. The three validators that put it first all fall back to `gpt-6.1-sol`, which is already in all 20 chains. If it retired, `gpt-6.1-sol`'s first-choice share would go from 5 of 20 to 8 of 20. On ai-monoculture's testnet-style curve that is the step from 7.1% to 27.0% of transactions accepted with one model's changed answer (cited; that curve is drawn on Bradbury's stakes, not studionet's). Retirement does not create the monoculture; it moves validators onto the model they all share.
- **Most families have no schedule at all.** 8 of 14: five open-weight or third-party models whose OpenRouter pages show no notice (`gpt-oss-120b`, `gemma-4-31b-it`, `qwen3.8-27b`, `glm-5.3`, `minimax-m3`), two router fallbacks not checked (`gemma-4-26b-a4b-it`, `minimax-m3.1-flash`), and `kimi-k2.7-code`, a floating name. For these, a calendar cannot warn; only a probe that records which model answered can (llm-chain's health check and ai-audit-trail).

### 4.2 GenVM's default config

| Backend | Model | State on Dec 4, 2026 |
|---|---|---|
| heurist (enabled) | `meta-llama/llama-3.3-70b-instruct` | no schedule; listed by Heurist with no notes |
| google (enabled) | `gemini-2.5-flash` | active, not deprecated, but Google is "limiting access to the 2.5 models to users who have actively used them in the past": a new operator's key may not reach it (not tested) |
| anthropic (enabled) | `claude-haiku-4-5-20251001` | past its earliest retirement date (Oct 15, 2026); can be announced at any time |
| xai (enabled, priority −5) | `grok-3` | **retired May 15, 2026; answered by `grok-4.3`** |
| openai (disabled) | `gpt-4o` | dated snapshots shut down Jan 14, 2027; the page does not name the bare alias |
| atoma (disabled) | `meta-llama/Llama-3.3-70B-Instruct` | not checked (Atoma) |

`grok-3` sits last in the default order, so it answers only when the models above it fail. When it does, the validator is not using the model its config names. A validator on the default config with all four keys therefore has one fallback that has silently changed, one first-tier model that may be closed to new keys, and one model whose retirement can be announced any day.

### 4.3 The docs' default greybox chains

No entry has an announced shutdown. `claude-haiku-4.5` appears in both chains (text position 3, image position 3) and is past its earliest retirement date; `gemini-3-flash` (taken as `gemini-3-flash-preview`, the only Gemini 3 Flash id on Google's page) is a preview with a listed replacement (`gemini-3.6-flash`). Two entries (`kimi-k2`, `glm-5`) were not checked. The docs' YAML examples use `openai/gpt-5.1-mini`, which is not on OpenAI's deprecations page; whether it exists was not checked.

### 4.4 Kit example files that name retiring models

Not changed here (outside this folder); listed for the maintainers:

| File | Model | Date |
|---|---|---|
| tools/glv-autopilot/tests/fixtures/genvm-module-llm.active-incident.yaml | `openai/gpt-4o-mini` | shuts down Jan 14, 2027 |
| same | `grok-3-mini` | not on xAI's current pages; status not verified |
| tools/gameday/tests/fixtures/healthy.json (embedded config) | `openai/gpt-5.1` | shuts down Apr 1, 2027 |
| tools/llm-chain/examples/chain.example.yaml | `anthropic/claude-haiku-4.5`, `google/gemini-3-flash-preview` | open window; preview |

These are test fixtures and examples, so nothing breaks; an operator copying them would inherit the dates.

### 4.5 Retirement is two different failures

| Provider behaviour | Providers (source) | What a validator sees | What saves it |
|---|---|---|---|
| Request rejected | OpenAI (S01: "no longer accepts requests"), Anthropic (S02: 404 `not_found_error`) | An error; GenVM moves to the next candidate | A second model in the chain, ideally on another provider |
| Request answered by a newer model under the old name | xAI (S04, `grok-3` → `grok-4.3`), DeepSeek (S06, legacy names → V4.1-Flash-1017), Google for `gemini-3.5-flash` (S03, routes to `gemini-3.6-flash`) | Nothing: a normal answer | Nothing in the chain. Only first-choice diversity across validators (ai-monoculture) or a check of which model answered |
| Floating name | OpenRouter `kimi-k2.7-code` (S07) | Nothing, at any time | Same as above |

ai-monoculture showed that fallback chains do nothing against a model that changes its answers. A redirect is exactly that change, made on a known date. Among the 6 referenced models with a shutdown on or before June 4, 2028, 4 are rejected, 1 is redirected and 1 (Mistral) is not stated.

## 5. Recommendations

**For GenLayer:**

1. **Replace `grok-3` in GenVM's default `genvm-module-llm.yaml`** (it is a silent redirect today), and decide whether the default should keep `gpt-4o` (disabled, snapshots shut down Jan 14, 2027) and `claude-haiku-4-5-20251001` (retirement can be announced at any time). Pin dated ids where the provider offers them.
2. **Add retirement fields to each model entry**, for example `meta: {retires: 2027-04-30, source: <url>}`, and have `genlayernode doctor` warn when a configured model retires within 90 days. The provider pages already publish the dates; the config just has nowhere to put them.
3. **Fallback disclosure rule.** When a validator's answer came from a model other than its first choice, or the provider reports a different model id than the one requested (OpenAI-compatible responses carry a `model` field; not checked for every provider here), record it in the receipt. Studionet receipts currently record the configured label, not the answering model (ai-monoculture), so a redirect is invisible.
4. **Coordinate default-chain changes before a retirement date,** not after. If many validators run the docs' default chain, a retirement in it moves all of them to the same next candidate on the same day; staggering or varying the replacement keeps first choices diverse.
5. **Keep `gpt-6.1-sol` from becoming everyone's fallback** on studionet: it is in all 20 chains, so every retirement on studionet pushes validators towards it.

**For operators:**

1. Run `python3 sunset.py <your genvm-module-llm.yaml>` after every config change and monthly (exit code 2 means act now).
2. Prefer providers that reject retired ids over those that redirect, for at least one model in your chain, and avoid floating names (`*-latest`, `openrouter/auto`, "always redirects") as a first choice.
3. Import [`out/calendar.ics`](out/calendar.ics) and plan replacements in the provider's notice period (OpenAI: at least 6 months for generally available models; Anthropic: at least 60 days).
4. Use [tools/llm-chain](../../tools/llm-chain/) `health` after you swap a model, to confirm the new one actually answers.

## 6. Limits

- **Pages were read through a page reader, not downloaded.** Direct HTTP from this machine was refused by its proxy, so each page was read with a web-fetch tool that returns the page's text through a reader; [`data/sources/`](data/sources/) keeps the key lines it returned, with the URL and date. Anthropic's table came back verbatim; OpenAI, Google and Mistral rows came back as quoted rows or exact ids and dates. The hashes in MANIFEST.json are of these saved lines, not of the original pages.
- **Provider pages change.** Every date is as of December 4, 2026. A rerun needs a fresh read; the checker uses whatever `data/models.csv` says.
- **Bradbury and Clarke validators' models are not public**, so no testnet share is given. GenVM's default and the docs' chains are the best public proxy for what a new operator starts with.
- **Studionet is a simulator** whose setup GenLayer can change at any time; its validators reach models through a router whose behaviour after a provider retirement (for example, Mistral's) is not documented. The fallback model in 4.1 is read from the router policy, not observed.
- **Alias coverage is not always stated.** OpenAI's page names the dated `gpt-4o` snapshots, not the bare `gpt-4o` alias; the registry treats the alias as covered and says so.
- **"Not sooner than" is not a retirement.** Anthropic's page does not define it; it is used here only as the earliest date a retirement could take effect.
- Four registry models were not checked against any page (`gemma-4-26b-a4b-it`, `minimax-m3.1-flash`, `kimi-k2`, `glm-5`), and the docs' bare names (`qwen3-235b`, `gemini-3-flash`, `llama-3.3`) were mapped to the closest exact id.
- The consensus figures in 4.1 are cited from ai-monoculture's curve, which is drawn for Bradbury's stake distribution; they show direction and scale, not a studionet measurement.

## 7. Reproduce

```bash
cd research/model-sunset
pip install -r requirements.txt     # pyyaml, pytest
./run_all.sh                        # build, manifest, independent verify, 48 tests; under 5 seconds, no network
```

`run_all.sh` rebuilds [`data/studionet_exposure.json`](data/studionet_exposure.json) and everything in [`out/`](out/) from `data/models.csv`, `data/references.csv` and ai-monoculture's saved files, writes [`MANIFEST.json`](MANIFEST.json), runs [`verify.py`](verify.py), then the tests. The study date is fixed (2026-12-04), so the outputs are byte-identical on every run; `sunset.py` uses the real date unless `--today` is given.

To refresh the registry: re-read the pages listed in `data/sources/`, edit `data/models.csv` (the loader refuses a date without a source), and rerun.

## Verified and not verified

| Claim | Status |
|---|---|
| Each announced, shutdown and "not sooner than" date (14 dates) | **Verified**: `verify.py` V1 finds the model id and the date in the saved source lines for every dated row; those lines are as returned from the provider page on Dec 4, 2026 |
| Studionet counts (14 families, 20 validators, 1 retirement in each window, 5.7% of seats, 8 of 20 after removal) | **Verified**: re-derived by `verify.py` V2–V5 from Studio's validator list with its own parser |
| Calendar (9 events) and ICS file | **Verified**: rebuilt independently (V6); ICS structure, line folding and CRLF tested |
| GenVM default still names `grok-3` and `gpt-4o` | Verified against the pinned rc7 artifact and `main` (read Dec 4, 2026) |
| `grok-3` requests are answered by `grok-4.3` | Stated on xAI's page; **not tested** with a live call |
| Retired OpenAI and Anthropic ids are rejected, and GenVM then tries the next model | Rejection stated by both providers; fall-through on errors read from GenVM source by tools/llm-chain; **not tested live** |
| `gemini-2.5-flash` may be closed to new keys | Stated on Google's page; **not tested** |
| What studionet's router or OpenRouter do after Mistral retires `mistral-large-2512` | **Not verified** |
| Flip rates 7.1% → 27.0% | **Cited** from ai-monoculture, not re-measured |
| Bradbury or Clarke validators' exposure | **Not measured**: their models are not public |
