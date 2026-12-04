# Incident playbooks

Eight playbooks for one GenLayer validator, all built the same way, so that at 3 a.m. you only have to find the right one: severity, detection signals, first 5 minutes, mitigation, rollback, a comms template and the drill that rehearses it.

They tell you *what to decide*. The commands and checks they point at already exist in this kit: [glv-doctor](../../glv-doctor/README.md) for diagnosis, [glv-autopilot](../../glv-autopilot/README.md) for approved fixes, the [monitoring-pack](../../monitoring-pack/RUNBOOK.md) alert paragraphs for what each alert means, [docs/OPERATIONS.md](../../../docs/OPERATIONS.md) for day-2 procedures, and [glv-rotate](../../glv-rotate/README.md) for key rotation.

| Playbook | Default severity | Rehearse with |
|---|---|---|
| [llm-provider-outage](llm-provider-outage.md): LLM provider outage or 429 storm | SEV2 | `tt-llm-429-storm`, `tech-llm-provider-down`, `tech-llm-rate-limited` |
| [genvm-web-render-abuse](genvm-web-render-abuse.md): heavy or hostile web rendering | SEV2 | `tt-web-render-abuse`, `tech-webdriver-hang` |
| [node-falling-behind](node-falling-behind.md): falling behind, idleness-strike risk | SEV2 | `tt-falling-behind-strikes`, `tech-rpc-slow-link`, `tech-cpu-saturation` |
| [key-compromise](key-compromise.md): operator or owner key exposed | SEV1 | `tt-key-compromise` |
| [resource-exhaustion](resource-exhaustion.md): disk or memory running out | SEV2 | `tt-disk-memory-exhaustion`, `tech-disk-fill-critical` |
| [bad-upgrade](bad-upgrade.md): an upgrade that will not start or misbehaves | SEV1 | `tt-bad-upgrade`, `tech-node-restart` |
| [rpc-outage](rpc-outage.md): chain RPC or WebSocket down | SEV2 | `tt-rpc-outage`, `tech-rpc-slow-link` |
| [stuck-appeal](stuck-appeal.md): a transaction stuck in an appeal your node sits on | SEV3 | `tt-stuck-appeal` |

Print one on the server: `python3 tools/gameday/glv_gameday.py playbook key-compromise`.

## Severity scale

Severity is about **duties and funds**, not about how alarming the logs look.

| Level | Meaning | Examples | Acknowledge | First update |
|---|---|---|---|---|
| **SEV1** | Funds or keys at risk, or the validator cannot perform any duty right now | key exposed; node will not start after an upgrade; banned | 5 min | 15 min |
| **SEV2** | Duties are being missed or will be within the epoch; strikes are possible | LLM chain exhausted (Timeout votes); 100+ blocks behind; disk under 10% | 15 min | 30 min |
| **SEV3** | Redundancy lost, no duty missed yet | one LLM provider down with a working fallback; webdriver restarted twice; one appeal slow | 1 hour | when resolved |
| **SEV4** | Informational, fix in working hours | warning-level doctor checks; certificate or credit expiring this month | next working day | none |

Raise the severity when the clock matters. Three idleness strikes in one epoch ban a validator for that epoch and the next ([slashing docs](https://docs.genlayer.com/understand-genlayer-protocol/core-concepts/optimistic-democracy/slashing); every first ban in this repo's [three-strikes study](../../../research/three-strikes/README.md) fell on exactly the third strike). Once you have one strike this epoch, treat any further duty risk as SEV1.

## Rules that hold in every playbook

1. **Stop the bleeding before the root cause.** A known-good rollback now beats a clever fix later.
2. **One change at a time,** each written in `/root/CHANGELOG` with the time and the undo.
3. **Do not restart in a loop.** A restart during GenVM precompile starts the precompile over, and a crash loop hides the error you need.
4. **Never paste secrets** into a chat, ticket or comms message. glv-doctor, glv-autopilot and glv-gameday output is safe to paste; `node.env`, keystores and the ntfy topic are not.
5. **Never run two nodes with the same operator key** (setup guide). A standby must be fenced first.
6. **Tell people early.** A short, honest update beats silence. Templates: [../templates/comms.md](../templates/comms.md).
7. **Write the after-action report** within 48 hours: [../templates/after-action.md](../templates/after-action.md).
