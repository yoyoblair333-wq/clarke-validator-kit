# GenVM config files: what the loader reads, what the schema says, and which typos nobody reports

**In plain English.** A GenLayer validator runs GenVM with four YAML files: `genvm-module-llm.yaml`,
`genvm-module-web.yaml`, `genvm-manager.yaml` and the executor's `genvm.yaml`. Three things describe
them: the Rust code that loads them, Labs' JSON schema (`docs/schemas/default-config.json`, which each
shipped file names on its first line so editors can check it), and the shipped defaults. I compared
all three for genvm-manager `v0.6.0-rc17` (the GenVM in node v0.6.1), then mistyped every key of the
shipped defaults 301 ways and worked out, from the loader's source, what GenVM does with each typo.
Nothing was run: no GenVM binary, no Labs script.

**What an operator needs to know:**

- **Most typos stop GenVM at start, but 79 of 301 do not.** In the three module files GenVM ignores
  76 of 215 typos without a message and uses the default instead. Examples: `enbled: false` under a
  backend leaves that backend **on**; `permit:` instead of `permits:` drops your whole permits block,
  so `total` falls back to its default (null: derived from free memory); `log_levle: debug` keeps `info`. The loader reads
  every file into a YAML value and then into Rust structs (`executors/v0.4.x/executor/crates/common/src/lib.rs:105-120`,
  `implementation/src/manager/mod.rs:269-275`, `web/mod.rs:135-137`, `llm/mod.rs:210-212`), and of all
  the structs involved only the executor's fee buckets reject unknown keys (`executors/v0.4.x/executor/src/config.rs`,
  `FeesBucketConfig`). Serde ignores unknown keys everywhere else.
- **The schema would catch most of those, but no editor can reach it.** Labs' schema flags 60 of the
  76 ignored module typos. But the `$schema` line in every shipped file, in rc17 and in rc19, points to
  the `genlayerlabs/genvm` repository at a tag that does not exist there, and all four URLs return
  **HTTP 404**. The schema's own `$id` resolves, but to an older, different file. The schema lives in
  `genlayerlabs/genvm-manager` (that URL returns 200).
- **The schema and the loader disagree in four ways.** The schema allows provider
  `simulator` and log level `off`, which the loader refuses; it rejects log level `warn`, which the
  loader accepts. It omits `execution_retention`, `max_message_bytes` (manager) and `cache_dir`,
  `runners_dir`, `registry_dir` (executor, all three required). It marks 10 keys optional that the
  loader requires (`webdriver_host`, `signer_url`, `backends`, `prompt_templates`, `fees` and others),
  and requires `bind_address`, which the loader treats as optional.
- **Seven keys get no warning from anything:** `manager:permits`, `manager:log_level`,
  `manager:allow_two_workers`, `manager:execution_retention`, `manager:max_message_bytes`,
  `llm:timeout` and `genvm:log_level`. A typo in any of them is ignored by GenVM and is not flagged by
  the schema.

`scripts/config_lint.py` checks a config file against the loader's rules, not the schema's, and
names the key you probably meant:

```
$ python3 scripts/config_lint.py examples/genvm-manager.yaml
WARN  ignored-key  log_levle: GenVM ignores this key without a message and uses its default (did you mean `log_level`?)
WARN  ignored-key  permit: GenVM ignores this key without a message and uses its default (did you mean `permits`?)
2 finding(s) in examples/genvm-manager.yaml (manager)
```

On the real shipped rc17 files it reports 0 findings. Run it on your validator after every edit:
`python3 scripts/config_lint.py /path/to/genvm/config/genvm-module-llm.yaml` (needs PyYAML, which the
kit installs; `--json` takes a JSON copy instead). Exit code 2 = GenVM will refuse to start, 1 = something
will be silently ignored, 0 = clean. It complements [glv-llm-chain](../../tools/llm-chain/README.md),
which checks what an LLM chain means, not how the file is spelled.

Pre-registered: [`PREREG.md`](PREREG.md) (commit `7ce5f6f9`). Tables: [`RESULTS.md`](RESULTS.md).
Check: [`verify.py`](verify.py).

## Results against the pre-registration

| | Prediction | Result |
|:--|:--|:--|
| H1 loader paths = schema paths | fails for at least one section | **failed, as predicted**: manager and executor sections each have keys the schema omits; required-ness differs in 3 sections; 3 enum values differ |
| H2 shipped keys all read by the loader | holds | **held**: 0 unknown keys in 140 shipped keys |
| H3 ≥ 50% of module typos silently ignored | holds | **not supported**: 76 / 215 (35.3%). Most typos hit a required key, so GenVM stops with "missing field" |
| H4 schema flags < half of the ignored typos | holds | **not supported**: it flags 60 / 76 (78.9%), because backends, models and permits are closed objects in the schema. It just cannot be reached (H5) |
| H5 `$schema` URL returns 200 | fails | **failed, as predicted**: 4 / 4 distinct URLs return 404 |
| NC1–NC4 | | all pass: shipped files 0 findings; a fee-bucket typo is an unknown-key error; a removed required key is a missing-key error; provider `simulator` is a bad-value error |

The corpus counts every key occurrence, so the 6 backends and their 6 models weigh heavily; by
distinct key, the loader ignores typos in 18 of 87 keys (RESULTS.md, section 4).

## How the typos were classified

For each key of the shipped file (map keys like backend and model names excluded), three typos: drop
the middle letter, swap the two letters around the middle, switch the first `_`/`-`. A typo that
produces another valid key is skipped. The renamed file then loses the original key and gains an
unknown one. From the loader's struct: if the containing struct has `deny_unknown_fields`, GenVM
refuses to start (unknown field); else if the original key is required (no `#[serde(default)]`, and not
an `Option` without a custom deserializer), it refuses to start (missing field); else GenVM ignores the
typo and uses the default. That is serde's documented behaviour; the structs and attributes were
extracted by `scripts/extract_rust.py` with file and line in `data/rust_structs.json`. The schema
"flags" a typo if the key is required there or its parent object is closed (`additionalProperties: false`).

## What this does not show

- That GenVM behaves exactly this way at runtime. This is a source reading of serde attributes, not an
  execution; no GenVM binary was started.
- Anything about the node's own `config.yaml`, which is not GenVM's.
- rc18 and rc19 structs. Their shipped file bodies equal rc17's apart from the first line, but the
  Rust source compared here is rc17's.
- The linter shares its rules with the classification above, so its 301 / 301 is a consistency check,
  not independent evidence. Its independent checks are NC1–NC4 and 0 findings on the real files.

## Reproduce

```bash
python3 -I verify.py      # offline, standard library, from the committed data
# rebuild the data (needs a genvm-manager v0.6.0-rc17 checkout with submodules, the small files
# streamed out of the rc17 and rc19 release tarballs by ../runner-pins/scripts/fetch_release.py, PyYAML):
python3 -I scripts/build_data.py GM_CHECKOUT SMALL_RC17 SMALL_RC19
python3 -I scripts/check_urls.py && python3 -I scripts/analyze.py && python3 -I scripts/render_results.py
```

## Files

| Path | What |
|:--|:--|
| `data/rust_structs.json` | Every config struct field with type, serde attributes, file and line; the two value enums |
| `data/model.json` | Key paths per section from the loader, the schema and the shipped rc17/rc19 files (keys and value kinds, not file contents) |
| `data/url_checks.json` | HTTP status of each `$schema` URL, with time |
| `data/results.json` | Everything `analyze.py` computes, including all 301 typos |
| `scripts/config_lint.py` | The linter |
| `examples/` | Two small configs with typical mistakes and the linter's output |
| `tests/` | 9 unit tests |

Sources: genvm-manager `v0.6.0-rc17` (`56341a44`) with `executors/v0.4.x` (`441e5745`); the published
rc17 and rc19 `genvm-amd64-linux.tar.xz`.
