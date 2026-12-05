# Pre-registration: two webdrivers, one render. The sidecar failover in GenVM v0.6.0-rc19, tested against six sidecar faults

Committed and pushed before the first measured render. Changes after this commit go to `PREREG_AMENDMENTS.md`, dated, with the reason. The sha256 of this file is in `PREREG.sha256`. Studionet budget: **0 transactions**. Nothing here renders an external page.

## Question

GenVM `v0.6.0-rc19` (4 Dec 2026) lets an operator list several webdriver sidecars in `webdriver_host`, and a render that fails on one is retried once on the next. Which sidecar failures does that actually absorb, and which still cost the render (an abstention, which on a live node becomes a Timeout vote)?

## Pins

| What | Pin |
|:--|:--|
| GenVM source | `genlayerlabs/genvm-manager` `81ffbf09c33744cd95134f830efe23b7a4cbf790` (5 Dec). The web path (`install/config/genvm-web-default.lua`, `install/lib/genvm-lua/lib-web.lua`, `implementation/src/web/`, `implementation/src/common/mod.rs`) is byte-identical to tag `v0.6.0-rc19` (`40eef3f`). |
| Release under test | `v0.6.0-rc19` asset `genvm-amd64-linux.tar.xz`, sha256 `76bd5554894106688471c944ce3bfce6b7e1a629bed55cbe89c351bf6563eed6` (`bin/genvm-modules` reports `v0.6.0-rc19-x86_64-linux-release`). Its `config/genvm-web-default.lua` has sha256 `54c8d3c2...32ef`, equal to the source file. The `genvm-universal.tar.xz` asset (sha256 `2485b7ea...8be2`) holds only runners and executors and is not needed for the web module. |
| Earlier release | `v0.6.0-rc17` (`56341a4`): its `genvm-web-default.lua` has no `next_host` (no failover); rc19 has 3 occurrences. |
| Sidecar | the `81ffbf0` webdriver (`webdriver/src/prj`, `npm ci && tsc`), run as a process with `/usr/bin/chromium`. |
| Docs | `genlayer-docs` `a171ba9`: `validators/changelog.mdx:58-59` (nodes ship rc17), `validators/genvm-configuration.mdx:371,375` (`webdriver_host`, `WEBDRIVER_UNAVAILABLE`; no list), `validators/setup-guide.mdx:1001-1003` (one webdriver, image `0.0.12`). |

### What the source says (the premises)

- Retry rule, `genvm-web-default.lua:8-24`: a failure is retried only if it is `SENDING_REQUEST` or `STATUS_NOT_OK` with status >= 500, **and not if the request timed out** (`:12`, "a timeout would cost a second full client timeout").
- `:42-51`: a sidecar failure stays fatal (abstain, not vote); one retry "so a single one being restarted costs no render".
- `:63-65`: the first sidecar is picked at random (`random_float() * #hosts`); `:68-79`: the retry goes to the next one in the list, once. With one sidecar, "the next one" is the same sidecar.
- `lib-web.lua:123-151`: `reraise_as_webdriver_unavailable` prepends `WEBDRIVER_UNAVAILABLE` and makes the error fatal. `implementation/src/common/mod.rs:246-262`: a fatal module error aborts the contract run, and a node turns it into a Timeout vote.
- `implementation/src/web/config.rs:37-39`: `webdriver_host` is one URL or a list; `docs/schemas/default-config.json:249`.
- **Client timeout.** The backlog said "read from the release config". It is not in the config: the module's HTTP client has a compiled-in 300 s timeout (`implementation/src/common/mod.rs:715-718`, `base_client_builder`). The Lua render call passes no `timeout`, so 300 s applies. F5's delay is therefore 450 s.
- **Correction to the backlog premise.** "Labs' own test only checks that a list parses" (`implementation/src/web/tests.rs:674-690`) is out of date at `81ffbf0`: `tests.rs:694-908` has eight failover tests against in-process stub sidecars (dead host, 500, 400 not retried, timeout flagged, one retry only, a lone host retried on itself, oversized page and page failure not retried). None runs a real Chrome sidecar or a frozen one, and none measures a share of renders.

## Set-up (frozen)

- **Driver.** Each render is one connection to the release `genvm-modules web` binary over its own wire protocol (length-prefixed calldata: a `GenVMHello`, then `{"Render": [payload, size_limit]}`), encoded with the manager's own Python test-host codec (`tests/runner/origin/calldata.py`). This replaces a full contract execution: the executor and runner are not in the loop, because the sidecar choice, the retry, the timeout and the fatal/non-fatal split all happen inside the web module. `scripts/wire.py`.
- **Control page.** `pages/control.html` (one paragraph, marker `webdriver failover control page v1`), served on `192.88.99.75:80`, an address added to the loopback interface, because the webdriver's SSRF guard refuses loopback and private addresses. The web module config lists it in `always_allow_hosts`. The page server waits 1.0 s before answering, so every render is in flight for at least a second (this is what makes F2 a mid-render kill).
- **Module config.** As the release `genvm-module-web.yaml`, with `webdriver_host` the list of sidecars and `always_allow_hosts: ["192.88.99.75"]`. A fresh module and fresh sidecars per cell.
- **Pacing.** 200 renders per cell, issued open-loop one every 0.5 s, each on its own connection with its own `genvm_id`. The module's own warning log ("retrying on the next one", with `host` and `next_host`) is joined by `genvm_id` to say which renders were retried and from where.
- **CPU.** `/proc/stat` busy % and `/proc/loadavg` sampled every second; the last sample at each render's issue time is stored with it, and each cell's mean/max are stored. The machine has 2 CPUs and 7 GiB, so the three-sidecar cells are kept to no-fault, F1 and F4.

## Faults (sidecar A is the first in the list, port 4444)

| Fault | Injected as |
|:--|:--|
| F1 stopped | SIGTERM to A's process tree, SIGKILL after 10 s (what `docker stop` does), before the cell |
| F2 killed mid-render | 20 rounds of 10 renders (issued 0.05 s apart); SIGKILL to A's whole tree 0.75 s into the round, while all ten are in flight; A restarted before the next round |
| F3 answers 500 | A's port answered by a stand-in that returns HTTP 500 to everything |
| F4 frozen | SIGSTOP to every process of A after its warm-up render: the process-level equivalent of `docker pause` (the cgroup freezer), the hang in the kit's `docs/TROUBLESHOOTING.md` section 3 |
| F5 slow but alive | A's port held by a proxy that waits 450 s (1.5 x 300 s) before forwarding each request to a real sidecar |
| F6 all down | every sidecar stopped |

Cells (`prereg/plan.json`): release arm, no fault n=1,2,3; F1 n=1,2,3; F2, F3 n=1,2; F4 n=1,2,3; F5 n=1,2; F6 n=2. Patched arm: no fault n=1,2; F1, F2, F3 n=2; F4 n=1,2,3; F5 n=2; F6 n=2. 26 cells, 5,200 renders.

## Outcomes and statistics

- `ok`: an `Ok` answer whose text equals the marker. `abstain`: a `FatalError` containing `WEBDRIVER_UNAVAILABLE`. Anything else is reported separately. A harness failure is reported and never counted as either.
- Shares with Wilson 95% intervals. Time to answer: median (with a distribution-free 95% order-statistic interval), p95 and max, per cell and per outcome.

## Hypotheses (decision rules in `prereg/rules.json`)

- **H1.** With two sidecars, F1, F2 and F3 cost no render: 0 of 200 abstentions in each cell.
- **H2.** With two sidecars, F4 and F5 still cost about half the renders: in each, the 95% interval of the abstention share contains 50%. Reason: the first pick is random (`:63-65`) and a timeout is not retried (`:11-14`).
- **H3.** A frozen sidecar stays in the pick list: under F4 the abstention share equals 1/n (interval contains 1/n for n=2 and n=3), and abstentions occur in every quarter of the cell. **Not tested here:** the second half of the backlog wording ("until the kit's watchdog restarts it"); that needs Docker's health status and `docker restart`, and neither the node's image nor Docker Hub is reachable from the build machine. It is judged from the source only and labelled so.
- Also scored: every F4/F5 abstention ends at 300-310 s and is marked `timed_out`; with one sidecar every fault costs every render; with every sidecar down every render abstains, in under 5 s median.

## Negative controls

- **NC1.** No fault: every configuration (release n=1,2,3; patched n=1,2) succeeds 200 of 200.
- **NC2.** One sidecar and F1: every render abstains (200 of 200).
- **NC3.** The patch leaves no-fault, F1, F2, F3 (two sidecars) and the lone frozen sidecar (F4, n=1) unchanged: equal ok and abstain counts in each release/patched pair.

## The patch (written and frozen now, measured only as the patched arm)

`patch/0001-web-retry-a-timed-out-render-on-the-next-webdriver.patch` (to `install/config/genvm-web-default.lua`; the full patched file is `patch/genvm-web-default.patched.lua`). With more than one sidecar, the first attempt gets 150 s of the 300 s budget; a timed-out first attempt is retried on the next sidecar with what is left (at least 1 s). With one sidecar nothing changes (no `timeout` is passed, timeouts are not retried). The two numbers can be overridden from the module config's `meta` (`webdriver_total_timeout_s`, `webdriver_first_attempt_timeout_s`), which is how its tests use short budgets. Its cost, stated now: a legitimate render that takes longer than 150 s on a healthy but queued sidecar (the sidecar's own queue wait can reach 120 s, plus up to 30 s load and 60 s wait) is cut and re-run on the next sidecar instead of finishing. **PATCH**: with it, F4 (n=2, n=3) and F5 (n=2) cost no render, and renders retried after a timeout answer in 150-165 s.

## Pilot runs before this commit (not data)

Six renders through the release module with one live and one dead sidecar, two renders with a lone dead sidecar (to check the abstain classification: `{"causes":["WEBDRIVER_UNAVAILABLE","SENDING_REQUEST"],"fatal":true,...}`), four renders through the patched script with stub sidecars (hang + ok, 2 s / 4 s budget), and one direct sidecar render. They checked the harness, not the hypotheses, and are not used.

## Public write-up rule

This study is about failover behaviour when the operator's own sidecars fail. A related report about the shared webdriver went privately to the GenVM maintainers; the write-up here mentions that it exists and gives no detail from it.
