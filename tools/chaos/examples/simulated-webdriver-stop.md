> **Simulated run.** Produced by the test suite's fake host (tests/fakehost.py), not by a live validator.

# Chaos report: webdriver-stop

The webdriver container is stopped. Fault: **Webdriver container stopped** (`webdriver-stop`). Mode: **live**. Run `20270115T080000Z-webdriver-stop`, 2027-01-15T08:00:10Z to 2027-01-15T08:07:50Z.

## Verdict: FAIL

| Measure | Value |
|---|---|
| Time to detect (first kit signal) | 310.0 s |
| Detected by | prometheus_alert:WebdriverContainerMissing at 310.0s |
| Harness saw the fault at | 0.0 s |
| Time to recover | 10.0 s |
| Recovered by | rollback |
| Fault start to steady state | 430.0 s |
| Node down | 0.0 s |
| Max blocks behind | not probed |
| Consensus submissions (failed / total) | 0 / 0 |
| Idleness strike risk | **low**: no failed submissions, no downtime, never far behind |

### Expectations

- FAIL `self-heal`: steady state 430.0 s after the fault, restored by rollback (limit 420 s, by self-healing)
- PASS `detect`: first kit detection after 310.0 s (limit 360 s) by prometheus_alert:WebdriverContainerMissing
- PASS `submissions`: failed consensus submissions: 0

### Rollback

Ran: True. Server clean afterwards: **True** (webdriver running).

- ok start the webdriver container if it is stopped: rc=0
- ok recreate the webdriver from the kit's compose file if it is gone: container exists

## Guards

| Guard | Status | Detail |
|---|---|---|
| named | pass | experiment named explicitly: webdriver-stop |
| consent | pass | --i-understand given |
| epoch | pass | epoch 3; next epoch no earlier than in 19h 00m |
| activity | pass | no GenVM executions and no consensus submissions in 10 s |
| baseline | pass | steady state holds (2 probe(s)) |

## Commands

Inject:

```
docker stop -t 10 genlayer-node-webdriver
```

Rollback:

```
docker start genlayer-node-webdriver
(compose_up_if_missing) recreate the webdriver from the kit's compose file if it is gone
```

## Timeline

| t (s) | Event | Detail |
|---:|---|---|
| 0.0 | deadman-armed | systemd fires the rollback script after 780 s |
| 0.0 | inject | ok: stop the webdriver container |
| 0.0 | fault-visible | webdriver=exited |
| 310.0 | detected | prometheus_alert:WebdriverContainerMissing |
| 420.0 | rollback | no self-healing within 420 s: repairing |
| 420.0 | rollback-step | ok: start the webdriver container if it is stopped |
| 420.0 | rollback-step | ok: recreate the webdriver from the kit's compose file if it is gone |
| 460.0 | recovered | steady state held for 30 s (by rollback) |
| 460.0 | deadman-disarmed | rc=0 |
| 460.0 | verify | clean: webdriver running |

Experiment file `webdriver-stop.yaml`, sha256 `236d6eb8656f0216`. glv-chaos 0.1.0.
