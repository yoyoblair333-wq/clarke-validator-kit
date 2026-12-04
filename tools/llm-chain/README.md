# glv-llm-chain

An LLM fallback-chain linter, chain generator, and live health and credit guard for the GenVM LLM module on a GenLayer validator.

**Status:** tested here against mocked providers only (49 tests, see Tests). It has **not run on a live validator yet**, and no real provider was called while it was built.

## The problem

Each validator calls its own LLM. If that call fails because the provider rate-limits, errors, hangs or runs out of credit, the node cannot vote in time. The docs say that with only one provider there is no fallback: the node votes Timeout on transactions that need an LLM, and Timeout votes are penalized ([GenVM Configuration](https://docs.genlayer.com/validators/genvm-configuration)). Repeated Timeouts lead to idleness strikes.

Adding a second key does not fully solve this. Three things still go wrong in practice:

1. **The chain is not what the operator thinks.** A backend whose key variable is empty is switched off silently at start. A request type (text, JSON, image, image + JSON) can be left with no capable model, or with candidates that all sit on one provider.
2. **"Fallback" across models on one provider is not real fallback.** If every model goes through OpenRouter, one empty balance or one OpenRouter outage stops every call.
3. **Nothing warns before the credit runs out.** The provider returns 402 only when it is already too late.

## How GenVM picks a provider (what this tool is built on)

GenVM's LLM module **already supports ordered fallback**. So this tool does not add a proxy in the request path. It checks and builds the config that GenVM reads, and it probes the providers that config names. Sources: the official docs, and a static reading of `genlayerlabs/genvm` at commit `abb71bf8` (main, 25 June 2026). That is the newest public commit. The scripts that ship in node releases are not all public (see Limits).

| Fact | Source |
|---|---|
| Backends are defined in `genvm-module-llm.yaml`. A Lua script picks among them at runtime, and you choose the script with `lua_script_path`. | [GenVM Configuration](https://docs.genlayer.com/validators/genvm-configuration) |
| **Default strategy** (`genvm-llm-default.lua`): providers are ordered by `meta.priority`, higher first, with 0 if it is missing. Ties go to the provider name in reverse alphabetical order. Within a provider, models are tried alphabetically, and models without a needed capability are skipped. Any failure moves on to the next candidate. | docs, same page; `genvm-llm-default.lua` L109–125 (sort), L167–187 (loop) |
| **Greybox strategy** (`genvm-llm-greybox.lua`, node v0.5.7+): an ordered chain set by `meta.greybox: {text: N, image: N}` on each model. Lower numbers are tried first, the opposite of `meta.priority`. If no model has `meta.greybox`, the LLM module fails to start. | [Greybox Setup](https://docs.genlayer.com/validators/greybox-setup) |
| Requests come in four shapes: text or image input, and free-text or JSON output. "Your validator must support all combinations across your model set." | docs, GenVM Configuration |
| An enabled backend with an empty key, or with no enabled models, is switched off at start. If none are left, the module logs "no valid backend detected" and stops. | `modules/implementation/src/llm/mod.rs` L109–132 |
| Statuses 408, 429, 503, 504 and 529 are logged as "overloaded". Every other HTTP error is logged as "provider failed". **Both move on to the next candidate.** | `lib-llm.lua` L74–80; `genvm-llm-default.lua` L171–185 |
| Connection errors and timeouts become module errors, so they also fall through. A response body that is not JSON also falls through (`DESERIALIZING`). | `scripting/mod.rs` L254–269 and the JSON reader below it |
| **Exception:** if a 200 response is valid JSON but lacks the answer field (`choices[0].message.content` and its equivalents), the provider code raises a plain error. The stock default script then re-raises it ("non-user-error") **without trying the next candidate**. | `providers.rs` L360–362; `genvm-llm-default.lua` L171–175 |
| Per-call timeout: the stock script passes one only when it can work it out from the gas budget, capped at 60 s. Otherwise the HTTP client's default of 300 s applies. The `timeout` fields on backends and models are visible to Lua, but the stock default script does not pass them. | `genvm-llm-default.lua` L74–85, L99–143; `common/mod.rs` L656–659; `llm/ctx.rs` L111–112 |
| GenVM keeps no per-provider spending caps, and `gen_per_token` returns 0 ("per-model pricing is not configured yet"). | `genvm-llm-default.lua` L10–20 |
| GenVM writes per-provider/model error and token counters to `stats.sqlite` in its data dir when a session ends. | `genvm-llm-default.lua` L226–311 |
| `./bin/genlayernode doctor` probes each enabled backend live and warns when only one is usable. | docs, GenVM Configuration |

**The resulting design.** GenVM already orders the providers and falls back between them, so a proxy would duplicate that and add a hop. What GenVM does not have is a way to check that the chain is sound, a way to write a good chain, and an early warning before a provider fails or the credit runs out. This tool covers those three things.

**Why not a local proxy.** A proxy would add an extra hop and a new process that can itself fail. It would also hide which model answered, so GenVM's own stats and logs would be wrong. And it would put a component that can see and touch every prompt and response into the consensus path. GenVM's own loop already falls back on 429, 5xx, timeouts and network errors. The only case it does not cover, a 200 response without the answer field, is better found by a probe, which can then move that model down the chain.

## What it does

| Command | What it does | Network | Writes |
|---|---|---|---|
| `lint` | Static checks of `genvm-module-llm.yaml`, plus the order GenVM will try candidates in for each of the four request shapes | none | nothing |
| `order` | Prints only that try-order | none | nothing |
| `chain` | Writes a **new** config file with an ordered `meta.greybox` chain from a short spec. It can also add a backend, using an env-var name for the key. | none | the `-o` file only (refuses to overwrite the input) |
| `health` | Sends one tiny prompt to each model in the chain. Reports latency, result type, remaining-quota headers and remaining credit, checks the credit floors, and can write Prometheus metrics | one short call per model, plus one credit query per OpenRouter backend | `--prom` and `--state` files if given |
| `stats` | Reads GenVM's own `stats.sqlite` counters, opening it read-only | none | nothing |

### Lint checks

| Code | Severity | Check |
|---|---|---|
| L01 | FAIL | A literal API key is written in the YAML. The key value is never printed. |
| L02 | INFO | A backend is enabled but its key variable is empty, so GenVM turns it off. |
| L03 | FAIL / WARN | There are no usable backends, or only one (FAIL). WARN if every usable backend is on one host. |
| L04 | FAIL / WARN | A request shape has no capable model, which gives `NO_PROVIDER_FOR_PROMPT` (FAIL). WARN if all of its candidates are on one host. |
| L05 | FAIL | Greybox strategy is selected but no model has `meta.greybox`, so the module will not start. |
| L06 | WARN | Two chain entries share a position number. The order between them is not documented. |
| L07 | WARN | A chain entry will be skipped because its backend is disabled, its model is disabled or its key is missing. |
| L08 | INFO | `meta.greybox` is set, but the default strategy is active, so it is ignored. |
| L09 | WARN | A remote host uses plain http. |
| L10 | INFO | Two backends read the same key variable. |
| L12 | INFO | `lua_script_path` points to a custom script, so the order shown is the default-strategy order. |
| L13 | INFO | Timeout fields are set. The stock default script does not pass them. |
| L14 | FAIL | Unknown provider type. |
| L15 | WARN | An image-chain entry has `supports_image: false`. |

### Health results

Each model gets one of these results:

- `ok`
- `rate_limited` (429)
- `overloaded` (408, 503, 504, 529)
- `server_error`
- `no_credit` (402)
- `auth` (401 or 403)
- `client_error`
- `timeout`
- `network`
- `bad_json`
- `missing_content`

For each request shape, the report gives the position of the first healthy candidate and how many seconds the failing candidates ahead of it took in this probe.

Findings:

| Code | Severity | Meaning |
|---|---|---|
| H01 | FAIL | A request shape has no working candidate, so the node would vote Timeout. |
| H02 | WARN | The first candidate(s) fail, so every call spends time on them first. |
| H03 | FAIL | A key was rejected. |
| H04 | FAIL | A provider returned 402. |
| H05 | FAIL | A `missing_content` model sits ahead of the first healthy one. GenVM's stock script does not fall past it. |
| H06 | INFO | Some models were not probed because of `--max-probes`. |
| H07 | WARN | Only one provider host answered. |
| B01 / B02 | FAIL / WARN | Credit is at or below 0 (FAIL), or under `--min-credit` (WARN). |
| B03 | WARN | Credit lasts less than 3 days at the current burn rate. |
| B04 | INFO | The key has no limit, so the balance is not visible with a normal key. |
| B05 | WARN | Today's spend is above `--max-daily`. |

Exit codes: 0 means OK, 1 means at least one WARN, and 2 means at least one FAIL.

**Where remaining quota comes from:**

- **Rate-limit headers.** `x-ratelimit-remaining-*` (OpenAI-style), `anthropic-ratelimit-*-remaining` and `retry-after`, whenever the provider sends them.
- **OpenRouter credit.** `GET /api/v1/key` with the normal key returns `limit_remaining`, `usage` and `usage_daily` ([OpenRouter docs](https://openrouter.ai/docs/api-reference/limits)). If the key has no limit, the account balance needs a management key at `GET /api/v1/credits`. Pass the name of its variable with `--mgmt-key-env`.
- **Other providers.** For Heurist, Comput3, io.net and the rest, the tool reports headers only. I found no documented balance endpoint for them.
- **Burn rate.** It comes from the change in `usage` between runs at least an hour apart, stored in the `--state` file (no secrets in it). Before there is a second run, it falls back to today's `usage_daily`.

## Install

You need Python 3.8 or newer and PyYAML. The kit's `install.sh` already installs `python3-yaml`. The tool is one file.

```bash
cd /root/clarke-validator-kit && git pull
python3 tools/llm-chain/glv_llm_chain.py --help
```

Your node's LLM config is at `/opt/genlayer/current/opt/genvm/current/config/genvm-module-llm.yaml` with this kit's layout. Confirm it with `find /opt/genlayer -name genvm-module-llm.yaml`.

## Secrets

- Keys are read only from the tool's own environment, or from a `KEY=VALUE` file you name with `--keys-file`. That file must be mode 600, or the tool refuses it.
- The tool **refuses to open `/opt/genlayer/node.env`**. To probe with the node's real keys, let systemd load that file into the tool's environment. The tool itself never reads the file:

  ```bash
  sudo systemd-run --quiet --pipe --wait --collect -p EnvironmentFile=/opt/genlayer/node.env \
    /usr/bin/python3 tools/llm-chain/glv_llm_chain.py health /opt/genlayer/current/opt/genvm/current/config/genvm-module-llm.yaml
  ```

- Keys are never printed, logged or written. Provider error text is shown only after the exact key, its first 12 and last 8 characters, and common key patterns (`sk-…`, `AIza…`, `xai-…`) are replaced with `[REDACTED]`. The output, the JSON, the metrics file and the state file are all checked for leaks by a test, using a fake provider that echoes the key back in its error.
- The Google probe sends the key in the `x-goog-api-key` header, as GenVM does, so it never appears in a URL.
- `chain` refuses a spec that contains a key. It writes `key: ${ENV[NAME]}` only.

## Usage

**1. See what your node will actually do.** This needs no network.

```bash
sudo systemd-run --quiet --pipe --wait --collect -p EnvironmentFile=/opt/genlayer/node.env \
  /usr/bin/python3 tools/llm-chain/glv_llm_chain.py lint /opt/genlayer/current/opt/genvm/current/config/genvm-module-llm.yaml
```

Here is an example run against the stock `genvm-module-llm.yaml` at the pinned GenVM commit, with only `OPENROUTERKEY` set (the variable this kit's `setllm.sh` writes):

```
Strategy: default (lua_script_path: ${exeDir}/../config/genvm-llm-default.lua)
Try-order:
  text        (none)
  ...
[INFO] L02 backend 'dev' is enabled but OPENAIKEY is not set, so GenVM disables it at start
[FAIL] L03 no usable backend: GenVM's LLM module will not start
```

In that stock file, the OpenRouter `dev` backend reads `OPENAIKEY`. The docs say `OPENROUTERKEY` is read only by the release config once it has been copied over `genvm-module-llm.yaml` (Greybox Setup, step 3). Check which file your node runs. This tool shows it in one command.

**2. Write a chain** that crosses providers. See `examples/chain.example.yaml`.

```bash
python3 tools/llm-chain/glv_llm_chain.py chain CONFIG.yaml --spec my-chain.yaml -o /root/genvm-module-llm.new.yaml
```

This prints the new try-order and lints the result. YAML comments are not kept. To swap the file in:

1. Back up the current file: `cp CONFIG.yaml CONFIG.yaml.bak`.
2. Copy the new file over it.
3. Restart the node, or restart the LLM module as the docs describe.
4. Run `lint` again.

**3. Probe the chain.** Each model gets one prompt of under 20 tokens.

```bash
sudo systemd-run --quiet --pipe --wait --collect -p EnvironmentFile=/opt/genlayer/node.env \
  /usr/bin/python3 tools/llm-chain/glv_llm_chain.py health CONFIG.yaml --min-credit 3 --max-daily 2 --state /var/lib/glv-llm-chain.state
```

Options:

- `--timeout`: seconds per probe (default 20).
- `--max-probes`: cap on paid calls (default 12).
- `--credit-api BACKEND=openrouter`: treats a backend on another host as OpenRouter-compatible for the credit query.
- `--json`: machine-readable output.

**4. Look at GenVM's own counters** (if your GenVM version writes them):

```bash
sudo python3 tools/llm-chain/glv_llm_chain.py stats "$(sudo find /opt/genlayer -name stats.sqlite | head -1)"
```

## Metrics and alerts

`health --prom FILE` writes a node-exporter textfile atomically:

| Metric | Labels | Meaning |
|---|---|---|
| `glv_llm_probe_up` | backend, model | 1 if the model answered normally |
| `glv_llm_probe_latency_seconds` | backend, model | Probe round-trip time |
| `glv_llm_probe_result` | backend, model, kind | 1 for the result kind |
| `glv_llm_ratelimit_remaining` | backend, model, header | Numeric rate-limit headers |
| `glv_llm_credit_remaining` | backend | Remaining credit (USD on OpenRouter) |
| `glv_llm_credit_usage_daily` | backend | Today's spend |
| `glv_llm_credit_seconds_left` | backend | Remaining credit divided by burn rate |
| `glv_llm_route_healthy` | request_type | 1 if any candidate answered |
| `glv_llm_route_first_healthy_position` | request_type | Position of the first healthy candidate |
| `glv_llm_healthy_hosts` | | Distinct provider hosts with a model that answered |
| `glv_llm_last_run_timestamp_seconds` | | Time of the last run |

`prometheus/llm-chain.rules.yml` has six alerts:

- `LlmRouteDown`
- `LlmPrimaryFailing`
- `LlmNoSecondProvider`
- `LlmCreditLow`
- `LlmCreditRunningOut`
- `LlmHealthCheckStale`

They are unit-tested with promtool. Add the file to the monitoring pack's `rule_files`. For node exporter, point `--collector.textfile.directory` at the folder you give to `--prom`. `examples/llm-chain.cron` runs the check every 30 minutes. At about 5 models, that is roughly 240 tiny calls a day.

## Failure modes it catches, and how it shows them

| Situation | What GenVM does (pinned source) | What this tool reports |
|---|---|---|
| Primary returns 429 / 503 | Moves on to the next candidate | `rate_limited` / `overloaded`, H02, the quota headers |
| Primary returns 5xx | Moves on | `server_error`, H02 |
| Primary hangs | Waits up to its timeout (60 s budget cap, or the 300 s client default), then moves on | `timeout`, H02 with the seconds wasted |
| Primary out of credit | 402, moves on | `no_credit`, H04; B01/B02 before it happens |
| Key revoked | 401, moves on | `auth`, H03 |
| 200 without an answer field | **Re-raises, no fallback** | `missing_content`, H05 |
| Every candidate fails | `NO_PROVIDER_FOR_PROMPT`, node votes Timeout | H01, `LlmRouteDown` |
| Only one provider works | Works until it does not | H07 / L03, `LlmNoSecondProvider` |

## Limits

- **The greybox script is not public.** `genvm-llm-greybox.lua` ships only in node release tarballs, and I could not download one from this environment. Its order rules here come from the docs. That it filters a chain by `supports_json` for JSON requests is my assumption. How it orders entries that share a number is not documented, which is why L06 warns.
- **The default order follows the docs, which may differ from your version.** The docs say every model of a provider is tried alphabetically. At the pinned commit, the stock script takes only the first model of each provider (`get_first_from_table`). The node release you run may differ.
- **The H05 behaviour is from the pinned source**, not observed on a running node, and the release scripts may handle it differently.
- **A probe is not a real transaction.** A model can answer "OK" and still fail on a long prompt, JSON mode or images. The probe tests text only.
- **Credit is visible only on OpenRouter-style APIs.** Other providers expose headers at most.
- **Probes cost a little money** and count against rate limits. `--max-probes` caps them.
- **`chain` drops YAML comments**, because it re-serialises the file.
- **Name clash.** This repo's `research/greyboxing/` also contains a file called `genvm-llm-greybox.lua`. That is a different, unofficial hardening layer. It has the same name as the official release script. Don't confuse them when you set `lua_script_path`.
- **Side finding.** At the pinned commit, the Ollama text path builds the URL `"{host}/api/ generate"`, with a space (`providers.rs` L519). Text prompts to Ollama backends would likely fail there. I have not verified this at runtime.

## Tests

```bash
pip install pytest pyyaml
cd tools/llm-chain && python3 -m pytest      # 49 passed
```

Fake providers run on `127.0.0.1` (`tests/fakeprovider.py`). The tests cover:

- **Each failure mode:** rate limit, 500, 503, timeout, a dead port, non-JSON 200, 200 without an answer field, 402, a credit limit at 0, low credit and burn rate, over the daily cap, all providers down.
- **Probe request shapes** for openai-compatible, anthropic, google and ollama.
- **Ordering** for both strategies, plus every lint rule.
- **The generator**, including its refusals.
- **Secret handling:** the node.env refusal, the keys-file mode check, redaction, and no key in any output.
- **`stats.sqlite` is opened read-only.**
- **promtool**, if `promtool` is on PATH or in `tools/monitoring-pack/.tools/`: checks the metrics file format and unit-tests the six alert rules.
