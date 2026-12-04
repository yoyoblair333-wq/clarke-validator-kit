# LLM provider outage or 429 storm

**Default severity:** SEV2 (SEV3 while a working fallback on another provider is answering; SEV1 if you already have a strike this epoch)

Each validator calls its own LLM. When a provider fails, rate-limits (429) or runs out of credit, GenVM moves to the next candidate in its try-order. When the chain is exhausted, the node keeps running but votes Timeout on every transaction that needs an LLM, and Timeout votes are penalized ([GenVM Configuration](https://docs.genlayer.com/validators/genvm-configuration)). Nothing crashes, so the node can look healthy while it misses duties.

## Severity

| Situation | Severity |
|---|---|
| One provider failing, the next one on a **different** host answers | SEV3 |
| Every usable backend is on the failing provider or gateway | SEV2 |
| Chain exhausted and you already have a strike this epoch | SEV1 |
| `no valid backend detected` at start (keys or config wrong, not the provider) | SEV1, and see "Not an outage" below |

## Detection signals

- Monitoring-pack: `GenLayerConsensusSubmitFailing`, and a rise in GenVM execution errors on the dashboard ([RUNBOOK](../../monitoring-pack/RUNBOOK.md)).
- Node log: GenVM logs 408, 429, 503, 504 and 529 as "overloaded" and other HTTP errors as "provider failed" (both fall through to the next candidate).
- `glv_llm_chain.py stats` shows the per-provider error counters GenVM keeps in `stats.sqlite` (read-only).
- `glv_llm_chain.py health` probes every model in your chain and reports rate-limit headers and remaining credit.
- The provider's status page, or a burst of reports from other operators.
- glv-autopilot sends the "LLM backend is switched off" alert if the cause is a key mismatch.

## First 5 minutes

1. Acknowledge. Note the time.
2. Read the try-order you actually have: `sudo python3 tools/llm-chain/glv_llm_chain.py order <your genvm-module-llm.yaml>`.
3. Find which provider is failing: `glv_llm_chain.py stats` (counts per provider since the last start), then the provider's status page.
4. Decide: **is the next candidate on a different host, and is it answering?** If yes, this is SEV3: watch and wait. If no, go to Mitigation now.
5. Post the first update (template below) if SEV2 or worse.

## Mitigation

In order of speed:

1. **Reorder, if a healthy second provider is already in the config.** Change `meta.priority` (default strategy) or `meta.greybox` (greybox strategy) so it comes first, then reload only the LLM module with `POST /module/restart` as the GenVM Configuration page shows. A YAML change does not need a node restart.
2. **Add a provider whose key is already in `node.env`.** Write the chain with `glv_llm_chain.py chain` (it backs up the old file), lint it, reload the module.
3. **New key needed.** `bash /root/setllm.sh`, then a **full** node restart: a running process cannot see a new environment variable (docs). Avoid restarting during precompile.
4. **Out of credit.** Top up. Add auto top-up or a credit floor alert (`glv_llm_chain.py health` writes Prometheus textfile metrics for it).
5. **429 storm only on one model.** Move that model down the chain rather than removing the provider.

Do not point the node at an unknown free proxy to "get through". You would be routing every prompt and key through it.

## Not an outage: the key trap

If the log says `no valid backend detected` or `could not detect key for backend`, the provider is fine and the config cannot find its key. This kit's operators hit it with `OPENROUTERKEY` set while the active config read `OPENAIKEY` ([docs-vs-code F01/F02](../../../research/docs-vs-code/README.md#the-llm-key-trap-in-detail-f01-f02)). glv-autopilot detects it and offers the reviewed fix; `glv_gameday.py launch --gate llm` checks for it before launch.

## Rollback

- Config change: restore the backup the chain tool or autopilot wrote (`genvm-module-llm.yaml.orig-backup` or the timestamped copy), then `POST /module/restart`.
- New key: remove it with `setllm.sh`, full restart.
- Every change has its line in `/root/CHANGELOG`.

## Comms template

```
[SEV2] <moniker>: LLM provider <provider> failing (<429 / 5xx / credit>) since <HH:MM UTC>.
Impact: transactions that need an LLM may get Timeout votes from us. Non-LLM duties unaffected.
Action: switched to <provider 2> / adding a second provider. Next update <HH:MM UTC>.
```

Resolution: `Resolved <HH:MM UTC>: <provider 2> answering since <HH:MM>. Missed LLM duties: <n or unknown>. Follow-up: second provider on a different gateway.`

## Drill

`glv_gameday.py drill run tt-llm-429-storm` (tabletop), then `tech-llm-provider-down` and `tech-llm-rate-limited` (glv-chaos; dry run unless `--live`).

## Prevent it

Two usable providers on **different hosts**, every request type (text, JSON, image-text, image-JSON) covered by both. The [ai-monoculture study](../../../research/ai-monoculture/README.md) found 16 of 20 studionet validators reaching every model through one router; a shared gateway is a shared outage. `launch` gate 5 checks this.

## Related

[llm-chain](../../llm-chain/README.md) · [glv-autopilot](../../glv-autopilot/README.md) · [monitoring-pack RUNBOOK](../../monitoring-pack/RUNBOOK.md) · [GenVM Configuration](https://docs.genlayer.com/validators/genvm-configuration)
