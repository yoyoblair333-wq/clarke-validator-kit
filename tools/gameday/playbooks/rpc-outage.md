# Chain RPC or WebSocket outage

**Default severity:** SEV2

The node reads and writes the chain through the GenLayer Chain RPC (HTTP and WebSocket) named in `config.yaml`. The kit uses a Conduit key, kept in `node.env` and passed as an environment variable, never in the URL ([setup guide](https://docs.genlayer.com/validators/setup-guide)). If the RPC is down, slow or refuses the key, the node cannot see new work or submit votes.

## Severity

| Situation | Severity |
|---|---|
| WebSocket flapping, node keeping up | SEV3 |
| RPC errors or 401, node falling behind | SEV2 |
| Provider-wide outage affecting most validators | SEV2, network event: coordinate, do not thrash |

## Detection signals

- `GenLayerChainRPCUnreachable`, `GenLayerRollupRPCErrors`, `GenLayerRollupWebsocketFlapping`, `GenLayerRPCSlow` (monitoring-pack).
- glv-doctor `rpc.upstream` ("Chain RPC reachable").
- Node log: `401 Unauthorized` means the key is wrong or expired (TROUBLESHOOTING item 4; glv-autopilot recognises it).

## First 5 minutes

1. Acknowledge. `sudo glv-doctor`: is it the upstream RPC, the local RPC, or the network?
2. `401`: the key. `403`: often the client or a block on your address. Timeouts: the provider or the route.
3. Check the provider's status page and the operator channel: are others affected?

## Mitigation

1. **Key problem:** `bash /root/setkey.sh` with a valid key, then restart the node once.
2. **Provider down:** if your network's docs list an alternative endpoint or you have an assigned provider endpoint, switch to it in `config.yaml` and restart once. Verify the network identity first (the docs warn against endpoints returning a previous genesis).
3. **Slow route:** test from another region; the `tech-rpc-slow-link` drill shows how much latency your node absorbs.
4. **Network-wide:** do not restart in a loop. Post a status, watch, and restart once when the provider recovers if the node does not reconnect on its own.

## Rollback

Restore the previous `config.yaml` (keep a copy before you edit) or the previous key, restart once.

## Comms template

```
[SEV2] <moniker>: chain RPC <errors / 401 / unreachable> since <HH:MM UTC>.
Impact: node cannot see or submit consensus work until resolved.
Action: <new key / alternate endpoint / waiting on provider>. Next update <HH:MM UTC>.
```

## Drill

`tt-rpc-outage` (tabletop), then `tech-rpc-slow-link` (glv-chaos: 300 ms added latency and 2% loss to the RPC addresses only, rolled back automatically).

## Related

[glv-doctor](../../glv-doctor/README.md) · [glv-autopilot](../../glv-autopilot/README.md) · [TROUBLESHOOTING.md](../../../docs/TROUBLESHOOTING.md) · [monitoring-pack RUNBOOK](../../monitoring-pack/RUNBOOK.md)
