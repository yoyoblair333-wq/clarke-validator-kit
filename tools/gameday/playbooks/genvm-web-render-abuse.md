# GenVM web-render abuse (heavy or hostile pages)

**Default severity:** SEV2 (SEV3 if the webdriver recovers on its own and no duty was missed)

Intelligent Contracts can ask GenVM to fetch or render web pages. Rendering runs in the GenVM webdriver container (headless Chrome). A contract, or a page it points at, can make that expensive: very large pages, endless scripts, many renders at once, or pages built to look different to different visitors. This playbook is about keeping your node healthy and honest when that happens. It deliberately contains no technique for causing it.

## Severity

| Situation | Severity |
|---|---|
| Webdriver hung or restarting, node still voting | SEV3 |
| Memory pressure on the host, GenVM permits at 0, or `WEBDRIVER_UNAVAILABLE` on many transactions | SEV2 |
| Host out of memory, node killed | SEV1 (also see [resource-exhaustion](resource-exhaustion.md)) |
| Evidence that a contract reaches internal services on your host or network | SEV1: report privately to the GenLayer team |

## Detection signals

- `WebdriverContainerRestartingOften`, `WebdriverContainerMissing`, `HostMemoryLow`, `GenVMPermitsExhausted` (monitoring-pack).
- glv-doctor `webdriver.health` unhealthy; the kit's watchdog restarting it in `journalctl -t gl-watchdog`.
- `WEBDRIVER_UNAVAILABLE` / `GenVM internal error` on contract executions.
- The webdriver's CPU or memory in `docker stats genlayer-node-webdriver` far above its usual level.

## First 5 minutes

1. Acknowledge. Check the host is not about to run out of memory: `free -h`, `docker stats --no-stream`.
2. If the webdriver is hung or unhealthy: `docker restart genlayer-node-webdriver` (or approve glv-autopilot's `restart-webdriver`).
3. Check the node itself is still active and synced (`glv-doctor`).
4. Note which transactions were executing, from the node log, for your report. Do not copy page contents.

## Mitigation

1. **Contain the render.** Give the webdriver a memory cap and a restart policy, so a heavy page kills Chrome inside its container, not the node. `launch` checks for both.
2. **Keep the guards on.** Leave `always_allow_hosts` in `genvm-module-web.yaml` empty: `Request` calls to hosts listed there bypass GenVM's SSRF guard (GenVM Configuration, Web Module). Do not widen schemas or TLDs to make a failing contract work.
3. **Abstain rather than guess.** GenVM's web module re-raises a failure of your own webdriver as `WEBDRIVER_UNAVAILABLE`, so the node abstains instead of voting on a page it never saw. Keep that behaviour; do not patch around it.
4. **Capacity.** If renders legitimately need more memory, add RAM or swap and set `genvm.permits` explicitly (system requirements page) rather than raising limits blindly.
5. **Report** a suspected abuse pattern privately to the GenLayer team with transaction hashes and times, not with reproduction steps in public channels.

## Rollback

`docker restart` has no rollback. A container limit you added: remove it from the compose override and `docker compose up -d` the webdriver. Every change goes in `/root/CHANGELOG`.

## Comms template

```
[SEV2] <moniker>: GenVM webdriver under heavy load since <HH:MM UTC> (restarts / memory pressure).
Impact: some web-reading transactions may see our node abstain (WEBDRIVER_UNAVAILABLE).
Action: webdriver restarted and capped; monitoring memory. Next update <HH:MM UTC>.
```

Keep public updates to impact and action. Send transaction details to the GenLayer team privately.

## Drill

`tt-web-render-abuse` (tabletop), then `tech-webdriver-hang` and `tech-webdriver-crash` (glv-chaos).

## Related

[glv-doctor](../../glv-doctor/README.md) · [glv-autopilot](../../glv-autopilot/README.md) · [webdriver-watchdog.sh](../../../scripts/webdriver-watchdog.sh) · [web-dependencies study](../../../research/web-dependencies/README.md) · [GenVM Configuration](https://docs.genlayer.com/validators/genvm-configuration)
