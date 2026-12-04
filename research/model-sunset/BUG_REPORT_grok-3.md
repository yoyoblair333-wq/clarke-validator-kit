# Bug report: GenVM's default LLM config still lists `grok-3`, which xAI retired on May 15, 2026

**Component:** GenVM, `modules/install/config/genvm-module-llm.yaml` (v0.3.0-rc7 release artifact and `main`, read 2026-12-04)
**Severity:** medium. No crash, but a validator can vote with a different model than its config says, and nothing records it.

## What happens

1. The default config ships an `xai` backend that is enabled (no `enabled: false`), priority -5, with one model: `grok-3`.
2. xAI retired `grok-3` on May 15, 2026. Its migration page says requests to the retired slug **automatically redirect to `grok-4.3`** and are billed at grok-4.3's rate.
3. A validator that sets `XAIKEY` therefore believes it votes with grok-3 but is answered by grok-4.3.
4. The request succeeds, so GenVM's fallback never triggers, and nothing in the logs or receipts shows the substitution.

## Why it matters

- Operators can't see which model actually votes.
- It weakens model-diversity assumptions: the kit's `proof-of-model` and `ai-monoculture` studies show how much consensus safety depends on knowing the real model mix.

## How to reproduce

1. Open `genvm-module-llm.yaml` in the GenVM repo or the rc7 release tarball: the `xai` block lists `grok-3`.
2. Open xAI's retirement page, https://docs.grok.com/developers/migration/may-15-retirement: `grok-3` → `grok-4.3`.
3. Optional: run `python sunset.py examples/genvm-module-llm.default.yaml` in this folder. It prints `FAIL RETIRED_REDIRECTED grok-3 [xai]`.

## Evidence

- `data/sources/S04_xai_may15_retirement.txt`: key lines from xAI's page, with the fetch date.
- `data/sources/S10_genvm_main_llm_yaml.txt`: the GenVM `main` config.
- `../ai-monoculture/data/genvm_rc7_llm_backends.json`: the parsed rc7 release config, which shows `xai` enabled.

## Suggested fix

1. Replace `grok-3` with a current xAI model id, or ship the `xai` backend disabled by default.
2. Add a release-time check that flags retired or retiring model ids. `sunset.py` in this folder is an example.

Not verified live: the redirect itself is taken from xAI's documentation. No request was sent to xAI.
