# Where GenLayer's docs and shipped software disagree: a docs-versus-implementation audit for validators and contract developers

**Author:** 3books (ForeignRiches Capital, operator of two GenLayer Clarke validators)
**Date:** 3 December 2026 (UTC)

**I compared the official GenLayer docs with the software they describe: the GenVM source and its latest public release, the node's `install.sh` and `.env` template, the `genlayer` CLI 0.40.3, genlayer-js 2.2.0 and genlayer-py 0.19.2. I found 21 verified discrepancies: 3 high, 7 medium and 11 low severity. The three high-severity ones are all in LLM setup. The node's `.env` template lists `OPENROUTERKEY` first as "required", but the default LLM config never reads it. The setup guide's `OPENAIKEY` line sends an OpenAI key to openrouter.ai. And the Ollama example cannot load. Each finding comes with a docs patch that applies cleanly to genlayer-docs `264e880c`. I also confirm 16 areas where the docs and the software agree. Where I could not verify something, it is listed separately as suspected.**

Nothing here was filed upstream. The patches are proposals for the maintainers to accept, change or drop.

## Key numbers

| | |
|---|---:|
| Verified discrepancies | **21** |
| … high / medium / low | **3 / 7 / 11** |
| … where the fix belongs in code rather than in the docs | 2 (F04, F05), plus a code side to F01 and F02 |
| Docs patches (all apply to `264e880c`, alone and together) | 9 files, 50 docs files changed + 27 new CLI pages |
| CLI commands in 0.40.3 / with a reference page | 97 help nodes, 85 leaf commands / 58 |
| CLI command lines in docs prose that were checked / that fail | 165 / 4 |
| genlayer-js client methods named in docs / missing in 2.2.0 | 19 / 0 |
| genlayer-py client methods named in docs / missing in 0.19.2 | 28 / 0 |
| Areas confirmed correct | 16 |
| Suspected, not verified | 6 |

## Sources, pinned

| Source | Version | Commit / hash |
|---|---|---|
| genlayer-docs | main, 26 Nov 2026 | `264e880c4b432e29166db62d8d6d6266b65ebfd5` |
| GenVM source | tag `v0.3.0-rc7` (newest public release) | `b84d5b83b54a90ae40070636f285b8e0321abfbe` |
| GenVM release artifact | `genlayer-linux-amd64.tar.xz`, v0.3.0-rc7 | sha256 `029df682…4cb5` |
| genlayer CLI | npm `genlayer@0.40.3` | tag `v0.40.3` = `ed27b718` |
| genlayer-js | npm `genlayer-js@2.2.0` | tag `v2.2.0` = `87ddb682` |
| genlayer-py | PyPI `genlayer-py==0.19.2` | tag `v0.19.2` = `0a87db36` |
| genlayer-test | PyPI `genlayer-test==0.30.2` | wheel |
| node `install.sh` v0.6.1 | captured by [ReleaseAttest](../../contracts/release-attest/) | sha256 `2fd89182…3ce4` (matches the signed SHA256SUMS) |
| node `.env` template and `config.yaml` | as mirrored in genlayer-docs `content/validators/` | same docs commit |

The node release tarball itself could not be downloaded from this machine (storage.googleapis.com is not on its allow-list), and the GenVM that node v0.6.x bundles (`v0.6.0-rc17`, per the v0.6.0 changelog) has no public source or release. See [Limits](#limits).

## Method

1. **CLI.** `scripts/cli_help_dump.py` walks `genlayer <cmd> --help` for every command and subcommand, with `HOME` pointed at a throwaway directory. `scripts/cli_docs_compare.py` compares each reference page's options table with the help output: options found on only one side, defaults and descriptions. `scripts/cli_usage_in_docs.py` finds every `genlayer …` line in the rest of the docs (165 lines in 10 files) and checks that the command exists and that every flag is accepted. Each failure was then run for real to capture the CLI's error message.
2. **SDKs.** `scripts/js_surface.mjs` and `scripts/py_surface.py` list the installed packages' exports, chain presets (id, name, RPC) and client methods. Neither makes a network call; the Python one reads the class dictionaries. `scripts/js_docs_compare.py` checks every `client.<method>(` and every `import {…} from "genlayer-js…"` in the docs against those lists.
3. **GenVM.** `scripts/genvm_checks.sh` prints the source lines at tag `v0.3.0-rc7`, plus the files and binary strings in the release artifact, that each GenVM finding rests on (output: `data/genvm_evidence.txt`). Each LLM-config claim in the docs was followed by hand from YAML through the env templater (`templater.rs`) and backend filtering (`llm/mod.rs`) to the provider (`providers.rs`).
4. **Node files.** `install.sh` v0.6.1 (a byte-exact capture, hash-checked against the signed checksum file) and the `.env` and `config.yaml` templates mirrored in the docs repo were read against the setup guide.
5. **Chain facts.** Minimum stakes, epoch lengths and AddressManager registries were not re-read from the chain: chain 4221's RPC is not reachable from this machine. They are taken from the [three-deployments](../three-deployments/) survey's chain reads and cited as such.
6. **Rules.** A discrepancy counts as verified only if both sides were read at a pinned version. Each one has a docs location (link plus a quote under 15 words) and a code location (file plus line at a pinned commit). Anything that rests on a version I could not read is listed under suspected. Severity is about what an operator or developer loses: **high** means the node stops answering LLM transactions or a credential is sent to the wrong party; **medium** means a documented step fails or a required step is undocumented; **low** means friction or a misleading description.

## Findings

Full detail, with links and line numbers, is in [`findings.csv`](findings.csv).

| ID | Sev. | What the docs say | What the software does | Fix |
|---|---|---|---|---|
| F01 | High | `.env` template: "LLM API Keys (required…)", with `OPENROUTERKEY=` first | No backend in the default `genvm-module-llm.yaml` reads `OPENROUTERKEY`. An unset key becomes `""`, the backend is switched off with a warning, and with none left the module fails: "no valid backend detected" | [01](patches/01-env-example-openrouterkey-not-read-by-default-config.patch) |
| F02 | High | Setup guide: `export OPENAIKEY='your_openai_api_key'`, listed as "read by the default config" | The only enabled reader is the `dev` backend, which calls `openrouter.ai` with priority 100; the `openai` backend is `enabled: false`. GenVM's own release build deletes `dev`, but node releases still ship it | [02](patches/02-openaikey-is-read-by-openrouter-dev-backend.patch) |
| F03 | High | Ollama example: "No API key needed", with no `key:` | `key` is a required field (no serde default; required in the schema). The example does not load, and an empty key disables the backend | [03](patches/03-ollama-example-needs-key.patch) |
| F04 | Medium | "the Conduit chain RPC does not provide" `gen_*`; "select … with the `testnetClarke` preset" | The js/py/CLI testnet presets use the Conduit RPC as their only endpoint, so `gen_call`, `gen_getContractSchema` and `gen_getContractCode` go there unless `endpoint` is passed | [04](patches/04-sdk-presets-need-node-endpoint-for-gen-methods.patch) + SDK fix |
| F05 | Medium | `ollama`: "Ollama's native `/api/generate` endpoint" | Text prompts go to `"{host}/api/ generate"` (with a space); JSON prompts go to `/api/generate`. Both strings are in the released binary | code fix |
| F06 | Medium | `genlayer receipt --status <status>` | Option removed; it is now `--wait-until decided\|finalized` ("error: unknown option '--status'") | [10](patches/10-cli-reference-regenerate.patch) |
| F07 | Medium | `genlayer account create --output ./my_key.json` | `--name` is required and there is no `--output` | [05](patches/05-cli-prose-examples.patch) |
| F12 | Medium | No reference pages for 27 commands | Includes every `vesting validator …` command, `staking initiate/complete-operator-transfer`, `network add/remove`, `estimate-fees`, `wallet …` | [11](patches/11-cli-reference-missing-pages.patch) |
| F13 | Medium | `validator-join`: `--amount` not required; `--operator`: "defaults to signer" | `--amount` is a required option. The operator must be an imported CLI account, because it signs the proof of possession. `--operator-password`, `--force` and `--wallet` are undocumented | [10](patches/10-cli-reference-regenerate.patch) |
| F15 | Medium | `deploy`/`write` pages list only `--contract`/`--rpc` | `--args`, six fee flags and `--max-fee` exist; `--max-fee` refuses any fee deposit above 10 GEN by default | [10](patches/10-cli-reference-regenerate.patch) |
| F08 | Low | `genlayer transactions trace` | The command is `genlayer trace` | [05](patches/05-cli-prose-examples.patch) |
| F09 | Low | `network set testnet` / `mainnet` | "Network testnet not found" | [05](patches/05-cli-prose-examples.patch) |
| F10 | Low | `init --branch develop` | "unknown option '--branch'" | [05](patches/05-cli-prose-examples.patch) |
| F11 | Low | `--localnet-version v0.10.2` | The minimum is v0.65.0, so init refuses | [05](patches/05-cli-prose-examples.patch) |
| F14 | Low | `set-identity`: "must be validator operator" | CLI help: "must be validator owner" (the setup guide also uses `--account owner`) | [10](patches/10-cli-reference-regenerate.patch) |
| F16 | Low | `staking wizard`: 5 options | 24 options, including `--non-interactive` | [10](patches/10-cli-reference-regenerate.patch) |
| F17 | Low | `--network`: "(localnet, testnet-bradbury)" | 5 built-ins (including `testnet-clarke`) plus custom aliases | [05](patches/05-cli-prose-examples.patch), [10](patches/10-cli-reference-regenerate.patch) |
| F18 | Low | `create-random --count`: garbled text, default `[]` | Default 1; `--providers` and `--models` are missing from the page | [10](patches/10-cli-reference-regenerate.patch) |
| F19 | Low | Greybox guide: "There is no atomic restart" | The manager has `POST /module/restart`, which reads the YAML before it stops the old module | [06](patches/06-greybox-atomic-module-restart-exists.patch) |
| F20 | Low | "GenVM ships with two Lua scripts" | A GenVM release ships only `genvm-llm-default.lua`; the greybox script comes in the node tarball | [07](patches/07-greybox-script-ships-with-node-not-genvm.patch) |
| F21 | Low | Studionet explorer: `explorer-studio.genlayer.com` | genlayer-js `studionet` preset: `genlayer-explorer.vercel.app` | owner to pick one |

### The LLM-key trap in detail (F01, F02)

What each key variable feeds, read from the default config in GenVM's source (`modules/install/config/genvm-module-llm.yaml` at `v0.3.0-rc7`):

| Variable | Backend that reads it | Host it is sent to | Enabled by default |
|---|---|---|---|
| `OPENAIKEY` | `dev` | `https://openrouter.ai/api` | yes, priority 100 (tried first) |
| `OPENAIKEY` | `openai` | `https://api.openai.com` | **no** (`enabled: false`) |
| `HEURISTKEY`, `ANTHROPICKEY`, `XAIKEY`, `GEMINIKEY` | heurist, anthropic, xai, google | their own APIs | yes |
| `ATOMAKEY` | atoma | api.atoma.network | no |
| `OPENROUTERKEY`, `COMPUT3KEY`, `IOINTELLIGENCEKEY`, `LIBERTAI_API_KEY`, `MORPHEUS_API_KEY`, `UNHARDCODED_API_KEY` | none | n/a | n/a |

The docs' own key table on the GenVM Configuration page (lines 150–162) gets most of this right. The trouble is the two places an operator actually copies from: the `.env` template and the `export` block in the setup guide. The template calls every key "required" and starts with `OPENROUTERKEY`. The export block files `OPENAIKEY` under "read by the default config" with an OpenAI placeholder.

One part of the overnight report does not hold up, and I am correcting it here. A backend whose key is empty is **not** dropped silently. GenVM logs `could not detect key for backend` at warn level (`llm/mod.rs` L120; the string is in the released binary), and the docs say so. What I cannot check is whether that line survives the docs' recommended operator filter (`audience == "operator"`). The public source has no `audience` field. That is listed as suspected S2.

## Top 10 fixes, in order

1. **Mark which `.env` keys the default config reads** (patch 01). This is the cheapest way to stop new validators from running with no LLM backend. The same text belongs in the node repo's `env.example`, which the docs mirror.
2. **Stop telling operators to put an OpenAI key in `OPENAIKEY`** while `dev` routes it to OpenRouter (patch 02). On the code side, ship GenVM's release LLM config in the node tarball. GenVM's own build already deletes `dev`.
3. **Add `key:` to the Ollama example** (patch 03).
4. **Fix the Ollama text endpoint**: `/api/ generate` → `/api/generate`, `providers.rs` L519 (code).
5. **Tell SDK users to pass a node `endpoint` for `gen_*` on testnet** (patch 04). In the SDKs, route `gen_*` to a node RPC or fail with a clear message instead of `-32601`.
6. **Regenerate the CLI reference from 0.40.3** (patch 10). This fixes F06, F13–F18 in one step; `scripts/render_cli_pages.py` does it in the existing page format.
7. **Add the 27 missing CLI pages** (patch 11), starting with vesting-validator and operator-transfer.
8. **Fix the five broken CLI examples in the overview pages** (patch 05).
9. **Document `/module/restart` in the greybox guide** (patch 06), so operators stop using stop+start.
10. **State which GenVM version each GenVM page describes and where its source is** (no patch). The node ships `v0.6.0-rc17`, but the newest public GenVM release is `v0.3.0-rc7`, so operators cannot check several of these pages against code (see S1).

## Confirmed correct

These were checked and agree. Most of the docs are accurate, and this list is meant as evidence of that.

1. Chain IDs: 4221 (Clarke and Bradbury share it), 61999 (Studionet), 61997 (Studio dev), 61127 (localnet). Same in networks.mdx, genlayer-js 2.2.0 and genlayer-py 0.19.2.
2. CLI built-in network aliases on the network-configuration page match `genlayer network list`.
3. The dApp-workflow table of CLI aliases and GenLayerJS chain names matches both tools; `testnet_clarke` and `testnet_bradbury` exist in genlayer-py and genlayer-test 0.30.2.
4. All 19 genlayer-js client methods named in the docs exist in 2.2.0.
5. All 28 genlayer-py client methods named in the docs exist in 0.19.2.
6. 160 of the 165 `genlayer …` command lines in docs prose are accepted by CLI 0.40.3, including every staking command in the validator setup guide. The 5th "failure" is a generic usage template.
7. Validator minimum 42,000 GEN and delegator minimum 42 GEN (staking guide) match the chain reads in the [three-deployments](../three-deployments/) survey.
8. Epoch 0 lasts at least 14 days "by default" and later epochs at least 1 day: Clarke's epoch-0 minimum is 14 days, and every deployment's later minimum is 1 day (same survey).
9. Clarke and Bradbury AddressManager addresses are the same in the setup guide and networks.mdx, and the SDK presets' staking and consensus addresses agree with those registries (same survey).
10. An enabled backend with no key logs a warning and is switched off (`llm/mod.rs` L119–121), as genvm-configuration.mdx says.
11. `POST /module/restart` exists and reads the YAML before replacing the module, as the Hot-Reload section says.
12. Provider types `openai-compatible`, `ollama`, `anthropic` and `google` match the config enum (kebab-case).
13. The OpenRouter example host `https://openrouter.ai/api` is correct, because GenVM appends `/v1/chat/completions`.
14. `llm.overloaded_statuses` = {408, 429, 503, 504, 529} (`lib-llm.lua` L74 in the release).
15. `install.sh --install-dir … --tarball …` as documented; it runs `setup.py` in the final location, as the setup guide warns.
16. `patchelf` is needed only when the host lacks the musl interpreter (system requirements), which matches `install.sh` and the kit's own troubleshooting log.

## Suspected, not verified

| ID | What | Why it is not verified |
|---|---|---|
| S1 | Several GenVM pages describe behaviour that is not in any public GenVM. Examples: the default script charges `tokens × rate × 1/4` (`meta.time_units_per_1k_tokens`), while the public v0.3.0-rc7 `genvm-llm-default.lua` L11–20 always charges 0; the manager keys `permits.total` and `permits.per_gib`; log `audience`. | The docs follow the GenVM v0.6.0-rc17 that node v0.6.x bundles, which has no public source or release. The public code differs, but that does not show the docs are wrong. |
| S2 | The "could not detect key for backend" warning may be hidden by the docs' recommended `audience == "operator"` filter. | The public source has no `audience` field. |
| S3 | `gen_getContractSchema` and `gen_getContractCode` return `-32601` on `rpc.testnet-chain.genlayer.com`. | Reported from a live node tonight. Chain 4221's RPC is not reachable from this machine, so I could not re-run it. F04 rests on the SDK code and on the docs' own statement instead. |
| S4 | The node release's `genvm-modules-llm-release.yaml` reads `OPENROUTERKEY`. | The node tarball could not be downloaded here, and the file is not in GenVM's repo. |
| S5 | `install.sh` says `setup.py` "does not precompile" and runs `genlayernode doctor precompile` itself, while the setup guide's manual step 5 says `setup.py` precompiles. A manual install may then precompile a second time at first start. | The node-bundled `setup.py` is not public. |
| S6 | The appeal reference describes `--bond` as the "Total appeal charge (bond + induced-work funding)"; CLI help calls it the "Appeal bond amount". The CLI sends the value as is. | Which description matches the contract was not tested. The appeal-economics study suggests the docs' wording is closer. |

**Not a discrepancy, for the record:** the docs write contracts with `gl.Contract`, `gl.get_contract_at` and `gl.vm.run_nondet_unsafe`. GenVM's public std library at v0.3.0-rc7 and main exports `gl.contract.Contract` and `gl.contract.get_at`, and has no `run_nondet_unsafe` (it was removed in May 2026, commit `96349f8b`). Contracts pinned to the current runner hash still use the old names, and they work: this kit's ReleaseAttest contract does exactly that and ran on studionet with `MAJORITY_AGREE`. The names depend on the runner version, so a docs page cannot be judged against `main`. `data/contract_api_v0.3.0-rc7.json` lists the 8 names the public std library lacks.

## Separate bug reports worth filing

- **F05, Ollama text endpoint has a space** (GenVM). One line, verified in source and in the released binary.
- **F04, SDK testnet presets send `gen_*` to a chain RPC that does not serve them** (genlayer-js, genlayer-py, CLI).
- **F02, node releases ship GenVM's `dev` backend**, which sends `OPENAIKEY` to OpenRouter (node packaging). GenVM's own release build removes it.
- **F01, `env.example` in the node repo** lists keys the default config ignores, under "required".
- **Kit-side, not upstream:** this kit's `scripts/setllm.sh` writes only `OPENROUTERKEY`. That is right only after the greybox release config has been copied in. It should either do that copy or write the key the active config reads, and `glv-llm-chain lint` (L02/L03) already detects the mismatch.

## How to reproduce

```bash
cd research/docs-vs-code
WORK=/tmp/dvc scripts/run_all.sh     # about 2 minutes; needs git, node/npm, python3, curl
```

`run_all.sh` clones every repo at the pinned commit, fetches the GenVM release and checks its hash, installs the CLI and SDKs into `$WORK`, regenerates everything in `data/`, and checks that every patch applies to the pinned docs commit, alone and together. A run on 3 December reproduced all eight data files byte for byte. To try a patch:

```bash
git -C genlayer-docs checkout 264e880c && git -C genlayer-docs apply ../patches/01-*.patch
```

To regenerate the CLI pages for a newer CLI: dump its help with `cli_help_dump.py`, then run `render_cli_pages.py DOCS HELP.json --update` (existing pages) or `--add` (missing pages).

## Limits

- **Node-bundled GenVM is not public.** Node v0.6.x ships GenVM `v0.6.0-rc17`; the newest public GenVM release is `v0.3.0-rc7` (19 June 2026), and `main` stops at 25 June. GenVM findings are verified against rc7, and where the shipped config is known to differ (the `dev` backend) I say so. F03 and F05 could in principle have been fixed in rc17. Operators can check in one command: `grep -n "api/ generate" -a opt/genvm/current/bin/genvm-modules`, and `grep -n "key:" opt/genvm/current/config/genvm-module-llm.yaml`.
- **No chain or node RPC access.** chain 4221, storage.googleapis.com and Docker Hub's registry were blocked from this machine, and the connected computer had no network. Chain facts come from earlier kit studies.
- **CLI "Required" column.** Commander's help does not mark required options, so `render_cli_pages.py` takes them from `.requiredOption(...)` in the CLI source (16 cases, listed in the script).
- **Static SDK checks.** Method names were checked, not argument shapes or return types.
- **Scope.** Validator and developer pages only. Protocol and economics pages are covered by earlier kit studies ([stake-economics](../stake-economics/), [fee-split](../fee-split/), [full-history](../full-history/) for the β = 0.4 deployment, [staking-events](../staking-events/) for the SDK ABI), and those findings are not repeated here.

## Files

| Path | What |
|---|---|
| `findings.csv` | 21 verified findings: severity, docs link and quote, code link, impact, fix, bug-report flag |
| `patches/01…07-*.patch` | Hand-written docs fixes, each against genlayer-docs `264e880c` |
| `patches/10-cli-reference-regenerate.patch` | 40 CLI reference pages regenerated from CLI 0.40.3 help |
| `patches/11-cli-reference-missing-pages.patch` | 27 new CLI pages plus navigation (`_meta.json`) |
| `scripts/run_all.sh` | End-to-end reproduction |
| `scripts/cli_help_dump.py`, `cli_docs_compare.py`, `cli_usage_in_docs.py`, `render_cli_pages.py` | CLI extraction, comparison and page rendering |
| `scripts/js_surface.mjs`, `py_surface.py`, `js_docs_compare.py` | SDK surfaces and docs check |
| `scripts/genvm_checks.sh`, `contract_api_check.py` | GenVM evidence and contract-API name scan |
| `data/` | Outputs of the scripts above |
