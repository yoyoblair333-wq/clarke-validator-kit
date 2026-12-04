> **Simulated run.** Produced by the test suite's fake host (tests/fakehost.py), not by a live validator.

# Chaos report: llm-provider-down

The primary LLM provider is unreachable. Fault: **LLM provider unreachable (egress to its addresses rejected)** (`llm-blackhole`). Mode: **live**. Run `20270115T080000Z-llm-provider-down`, 2027-01-15T08:00:10Z to 2027-01-15T08:10:40Z.

## Verdict: PASS

| Measure | Value |
|---|---|
| Time to detect (first kit signal) | n/a |
| Detected by | nothing in the kit noticed |
| Harness saw the fault at | n/a |
| Time to recover | 0.0 s |
| Recovered by | rollback |
| Fault start to steady state | 600.0 s |
| Node down | 0.0 s |
| Max blocks behind | 0 |
| Consensus submissions (failed / total) | 0 / 21 |
| Idleness strike risk | **low**: no failed submissions, no downtime, never far behind |

### Expectations

- PASS `recover`: steady state 0.0 s after rollback (limit 120 s)
- PASS `fault-effective`: provider reachable in 0 of 60 samples while blocked (a leak means more addresses than DNS gave)
- PASS `during`: 0 sample(s) broke node_active, health_http, provider_reachable while the fault was on
- PASS `submissions`: failed consensus submissions: 0

### Rollback

Ran: True. Server clean afterwards: **True** (0 glv-chaos rule(s) left).

- ok remove the reject rule for 104.18.2.115: removed 1
- ok remove the reject rule for 2606:4700::6812:273: removed 1

## Guards

| Guard | Status | Detail |
|---|---|---|
| named | pass | experiment named explicitly: llm-provider-down |
| consent | pass | --i-understand given |
| epoch | pass | epoch 3; next epoch no earlier than in 19h 00m |
| activity | pass | no GenVM executions and no consensus submissions in 10 s |
| baseline | pass | steady state holds (2 probe(s)) |
| fault.fallback | pass | other provider host(s) configured: 1 |

## Commands

Inject:

```
iptables -I OUTPUT 1 -d 104.18.2.115 -p tcp --dport 443 -m comment --comment glv-chaos:20270115T080000Z-llm-provider-down -j REJECT --reject-with tcp-reset
ip6tables -I OUTPUT 1 -d 2606:4700::6812:273 -p tcp --dport 443 -m comment --comment glv-chaos:20270115T080000Z-llm-provider-down -j REJECT --reject-with tcp-reset
```

Rollback:

```
iptables -D OUTPUT -d 104.18.2.115 -p tcp --dport 443 -m comment --comment glv-chaos:20270115T080000Z-llm-provider-down -j REJECT --reject-with tcp-reset
ip6tables -D OUTPUT -d 2606:4700::6812:273 -p tcp --dport 443 -m comment --comment glv-chaos:20270115T080000Z-llm-provider-down -j REJECT --reject-with tcp-reset
```

## Timeline

| t (s) | Event | Detail |
|---:|---|---|
| 0.0 | deadman-armed | systemd fires the rollback script after 960 s |
| 0.0 | inject | ok: reject new connections to 104.18.2.115 |
| 0.0 | inject | ok: reject new connections to 2606:4700::6812:273 |
| 600.0 | rollback | fault held for 600 s |
| 600.0 | rollback-step | ok: remove the reject rule for 104.18.2.115 |
| 600.0 | rollback-step | ok: remove the reject rule for 2606:4700::6812:273 |
| 630.0 | recovered | steady state held for 30 s (by rollback) |
| 630.0 | deadman-disarmed | rc=0 |
| 630.0 | verify | clean: 0 glv-chaos rule(s) left |

Experiment file `llm-provider-down.yaml`, sha256 `53dc359d55c47737`. glv-chaos 0.1.0.
