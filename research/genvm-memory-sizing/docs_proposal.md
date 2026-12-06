# Docs proposal: one consistent story for GenVM permits

Against `genlayer-docs` `a171ba9`. Three pages describe permits in three ways. Measured on GenVM `v0.6.0-rc17` (this folder), they can be reconciled as below. Wording is offered as a starting point. Every number comes from `data/results.json`.

## What the pages say now

| Page | Statement |
|:--|:--|
| `validators/system-requirements.mdx:15` | "1 permit per GiB of free RAM plus free swap ... every 8 GiB of free memory admits 1 non-deterministic execution". Swap counts too. |
| `validators/genvm-configuration.mdx:415` | `32` admits 4 nondeterministic executions; empty `permits` = free (not available) RAM plus free swap at 1 permit per GiB. |
| `validators/setup-guide.mdx:595-610` | The node caps `permits` at max(2, min(CPUs × 8, memory GiB − 2)); the example sets `permits: 32` ("4 duty runs"). |

## What was measured

- Every run's peak resident memory (executor process tree) was 20-180 MiB for ordinary Python and Rust contracts. Two exceptions: about 1,021 MiB for a contract that loads the bundled embedding model (`vecdb`), and 1,174 MiB for a control contract that builds a 1 GiB buffer. Median over 80 duty (validator) runs: 165.5 MiB. Max: 1,021.4 MiB. The ADR-017 bound (*a* + 2*b* ≈ 9 GiB) was never approached, and the process cost *a* was about 150 MiB, not 1 GiB.
- A sync replay used the same memory as a duty run of the same contract (`vecdb`: 1,021.2 vs 1,021.3 MiB) but is priced at half the permits (4 vs 8).
- The manager's autodetection counts `MemFree` (+ free swap), not `MemAvailable`. In 5 starts where the two differ (`per_gib: 4`), permits followed free memory every time (8, where available memory would have given 20).
- The admission rule works as documented: with 8 permits a second duty run waits, and with 32 permits four start at once and the fifth waits.

## Proposed text

**`system-requirements.mdx`, replace the permits bullet with:**

> - GenVM limits how many contract executions run at once with *permits*. A non-deterministic (duty) execution costs 8 permits and a sync (replay) execution costs 4. When the node starts the GenVM manager, the node sets the budget from `genvm.permits`, capped at max(2, min(CPUs × 8, memory GiB − 2)). On a 16 GB server that is 14 permits: one duty execution at a time, plus replay. A permit is a scheduling unit, not a measurement: typical executions use 0.15-0.2 GiB, and executions that load an embedding model use about 1 GiB. See [GenVM Configuration](/validators/genvm-configuration#advanced-genvm-manager).

**`genvm-configuration.mdx:415`, add after the first sentence:**

> When the node starts the manager (`genvm.start_manager: true`, the default), the node's cap from the setup guide applies and swap does not raise it. The free-memory-plus-swap rule below applies only to a manager started on its own with `permits.total: null`. On the recommended 16 GB + 128 GB swap host that rule gives about 132-142 permits (16-17 duty executions). That is more than the RAM holds if each execution loads a model. Set `permits.total` explicitly on such a manager.

**`setup-guide.mdx:610`, change the example comment to:**

> `permits: 32 # Upper limit. On a 16 GB host the node lowers it to 14 (1 duty run); 32 takes effect only from about 34 GiB and 4 CPUs.`

## Sizing (from `README.md`)

Leave `genvm.permits` empty on servers from 4 to 32 GiB. The node's cap is the binding limit, and it is conservative: on these contracts, RAM held 2-30 model-loading runs (worst case) and 12-184 typical runs, against the cap's 1-3 duty runs. Swap never raises the node's cap. It only inflates the standalone manager's autodetected budget, which then admits more model-loading runs than the RAM can hold.
