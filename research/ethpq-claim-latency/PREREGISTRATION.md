# Pre-registration: why do ethpq research claims wait so long for a score?

Frozen before any quantitative analysis of the evidence history. Its sha256 is in `PREREGISTRATION.sha256` and is checked by `verify.py`. Later changes go in a dated `AMENDMENTS.md`, never into this file.

Date: 5 December 2026 (UTC).

## 1. Question

Claims on the Open Mathematics research tracks (ethpq / pnp.fun) sometimes sit for hours at `verifying` or `registration-pending` with no indexed outcome. Where does that time go, which failure classes cause it, and which changes to the worker and workflows would shorten it? This is a help-the-team diagnosis: read-only, public data only, no comments, issues, PRs or Studionet transactions.

## 2. Scope and what was read before freezing

Programme repositories (owner `MuncleUscles`): `post-quantum-signatures`, `pq-evm-blueprints`, `verified-ethereum`, and `keccak-proving`. `keccak-proving` is included because the research changelog (`https://pnp.fun/changelog.json`, entries of 2026-12-03 and 2026-12-04) lists it as a sibling track, and its `research.yml` checks out the same worker (`MuncleUscles/pnp.fun` at `d071197`).

Before freezing I read, for scoping only: the four repos' workflow files at their `main` heads; the worker files `github/open-worker.mjs`, `github/open-select.mjs`, `github/journaled-transaction.mjs`, `github/runtime.mjs`, `github/research-recovery.mjs`, `github/batch-studio-client.mjs`, `github/claim-recovery.mjs`, `src/studio-client.mjs` and `src/rpc-errors.mjs` at the pinned commit `d0711977159006d59dc622f1a256c79339d7f727`; one report file; and the current `index.json` status counts of each repo. I also saw that each repo has its own verifier and executor address, so a nonce shared across repos is not a candidate cause and is not tested. No latency, error-class or run statistic had been computed when this file was frozen.

**Data limitation known at freezing.** The GitHub REST API for these repositories (Actions runs and jobs, PR comments) is not reachable from the environment used for this study. Git data is reachable. So:

- Workflow runs are reconstructed from the evidence branch. Every `save()` in the worker writes the report with `run: …/actions/runs/<id>` and commits it (`open-worker.mjs` `putFile`). A run that wrote nothing (skipped, cancelled, or selected no claim) leaves no trace. The share of skipped runs and the reasons for skips are therefore analysed **structurally from the workflow YAML only**, not counted.
- Claim comment times come from the `commentCreatedAt` field the worker copies into each report. Claims that never got a report (never selected, base moved before pickup, wallet never submitted) are not observable and are outside the denominator.

Data snapshot (branch heads fetched 2026-12-05 17:16 UTC):

| repo | `evidence` | `research` | `main` |
|---|---|---|---|
| post-quantum-signatures | `8b792ef0` | `5a0da8a2` | `0e5ab496` |
| pq-evm-blueprints | `9efd76d4` | `7fc2224b` | `4f856d4f` |
| verified-ethereum | `997fe73b` | `acb4e020` | `3a8cdbde` |
| keccak-proving | `9b615aa6` | `92526148` | `7aebae83` |

Whole evidence history is used (it starts 2026-11-27, so it is shorter than 14 days).

## 3. Units and timestamps

Unit: one claim = one report id (`pr-<N>-<head12>-<digest12>`). A *snapshot* is one version of `reports/<id>.json` in the `evidence` history. Timestamps:

- `t_comment` = `commentCreatedAt`.
- `t_start` = `startedAt` (the worker's first save of the report). Second method: commit time of the first evidence commit that adds the report.
- `t_registered` = first snapshot in which `transactions.register.receipt` exists.
- `t_indexed` = first snapshot in which `record.status` exists (the contract holds a record; before this the index shows no indexed outcome).
- `t_terminal` = first snapshot with `completedAt` set, or status in {`invalid`, `expired`}, or status `rejected` with a `registrationRejection`.
- A *run window* = the first and last evidence commit times carrying the same `run` id for the same claim.

Claims that have not reached a milestone by the snapshot are right-censored and reported as a count, not dropped silently.

## 4. Pre-registered metrics

- **M1 Latency distributions:** `t_start − t_comment`, `t_indexed − t_start`, `t_terminal − t_comment`; n, median, p75, p90, max, censored n. Per repo and pooled.
- **M2 Work vs wait:** for each claim, active time = sum of run-window lengths; wait = (`t_terminal` or snapshot time) − `t_start` − active time. Report the pooled wait share.
- **M3 Failure taxonomy:** every snapshot `error` string classified by the frozen rules in §6. Per class: snapshots, distinct claims, episodes (maximal runs of consecutive snapshots of one claim with the same class), and stuck time (from the first snapshot of an episode to the next snapshot of that claim with a different class or no error).
- **M4 Runs per claim:** distinct run ids per claim; gap between consecutive run windows of the same claim (resume spacing); whether a resume follows within one 15-minute cron interval.
- **M5 Retry spacing vs retry-after:** for snapshots whose error contains `Retry after N seconds`, the time to the next snapshot of the same claim in the same run and in any run, compared with N.
- **M6 Ambiguous-broadcast resolution:** for each `Ambiguous broadcast` episode, whether it resolves in the same run or in a later run, and its duration, compared with the 120 s grace `UNBROADCAST_GRACE_MS` (`journaled-transaction.mjs:12`).
- **M7 Base moves and expiry:** research-branch first-parent commit times. For each claim with terminal status `expired`, or with an error of class BASE_MOVED, whether `research` moved between `t_comment` and that snapshot. Exposure: the share of claims open (between `t_comment` and `t_terminal`) during at least one research move, by outcome.
- **M8 Executor occupancy:** run windows per repo; overlap of run windows within a repo and across repos; time spent with a record `provisional` inside one run (the worker sleeps through the 300 s challenge window, `open-worker.mjs` `waitWindow`).
- **M9 Skipped runs (structural):** list every trigger and job-level `if` in `research.yml`, `recover-research.yml` and `preflight.yml` that yields a run with conclusion `skipped`, and the expected number of skipped runs per claim comment and per research run. Not counted from data (see §2).

## 5. Hypotheses and predictions

- **H1 (wait dominates).** Most of comment-to-terminal time is waiting between runs, not work. Prediction: pooled wait share (M2) ≥ 0.5 over claims that had at least one error snapshot, and < 0.5 over claims that had none (NC1).
- **H2 (rate limit aborts the run).** `-32029` is surfaced at once by `runtime.retry` and caught only by the 15 s / 45 s outer retry, so a rate-limited claim usually loses the rest of its run. Prediction: most RATE_LIMIT episodes (> 50%) end in a later run, not the same run.
- **H3 (ambiguous broadcast always costs a run).** The in-run retry budget (15 s + 45 s) is shorter than the 120 s grace, so an `Ambiguous broadcast` cannot resolve in the same run. Prediction: 0 AMBIGUOUS episodes resolve within the run in which they first appear; their median duration is ≥ 120 s.
- **H4 (moving base causes expiry).** Prediction: ≥ 80% of `expired` claims and BASE_MOVED errors are preceded by a research-branch move inside the claim's open interval; and claims open during a move expire more often than claims not open during a move.
- **H5 (serial executor).** Run windows never overlap within a repo (one `research-executor` group per repo) and do overlap across repos.
- **H6 (challenge window holds the lock).** Runs that take a claim through `provisional` last at least 300 s.

## 6. Error classes (frozen; first match wins)

Applied to the snapshot `error` string. A snapshot with `registrationRejection` and no other match is REGISTRATION_REJECTED.

| class | regex (Python, case-sensitive unless noted) |
|---|---|
| RATE_LIMIT | `-32029` or `(?i)rate limit` |
| AMBIGUOUS | `^Ambiguous broadcast for journal stage` |
| AWAIT_WALLET | `Awaiting the contributor wallet` |
| BASE_MOVED | `PR changed\|Canonical PR changed\|Stale PR expired\|rebase and sign` |
| VERIFIER | `Proof verifier rejected\|Isolated verifier rejected\|reached its limit tracing` |
| CONSENSUS | `UNDETERMINED\|CANCELED\|LEADER_TIMEOUT\|VALIDATORS_TIMEOUT\|Finalized execution failed\|Finality timeout\|Challenge blocks merge\|awaits a resolved contract decision` |
| NETWORK | `fetch failed\|Network unavailable\|GitHub (408\|429\|5\d\d)\|Studio history HTTP\|ECONNRESET\|ETIMEDOUT\|(?i)timed? ?out\|aborted` |
| OTHER | anything else; listed verbatim (truncated to 160 characters) in the results |

## 7. Negative controls

- **NC1** Claims with no error snapshot: wait share should be lower than for claims with errors (H1 contrast).
- **NC2 Placebo base moves.** Shift every research-move time by a uniform random offset in ±(6 h to 24 h) (seed 20261205, 1,000 shifts). The H4 association (share of expiries preceded by a move inside the open interval) should be lower on average under the shift than observed.
- **NC3 Classifier sanity.** Snapshots without an `error` must get no class; every snapshot with an error must get exactly one class.
- **NC4 Run reconstruction.** Within-repo overlap of run windows must be 0 (the concurrency group is a fact about the platform; if overlap appears, the reconstruction is wrong).

## 8. Root causes, patches and model

Root causes are argued from the code at the pinned commits with file:line citations; each must be consistent with at least one measured pattern above, or is labelled "code-only".

Patches are drafted against `pnp.fun` at `d0711977159006d59dc622f1a256c79339d7f727` (and the track repos' `main` for workflow patches), checked with `git apply --check`, and the pnp.fun unit tests for touched files run if the toolchain allows.

A stdlib discrete-event **model** (not a measurement) of one repo's executor queue: Poisson arrivals at the observed rate; per-run work time resampled from observed run windows; per-run failure probabilities by class from M3; failed runs wait for the next 15-minute cron slot (or the observed resume gap); base moves expire open claims as observed. Policies: baseline; P1 honour retry-after with full jitter in-run; P2 wait out the grace and reconcile the nonce in-run for ambiguous broadcasts; P3 run proof verification outside the global group (signing stays serialized); P4 hold a claim's signed base (expire only on real conflict, with the conflict rate as a swept parameter). Output: median and p90 comment-to-terminal latency and expiry share, 200 replications each, seed 20261205. Prediction: P1+P2 cut modelled p90 latency by ≥ 30%.

## 9. Cross-check

Key numbers (claim counts, M1 medians, class counts) are re-derived by a second method: `t_start` from first commit time instead of `startedAt`; class counts from the current `index.json` statuses and from a separate `git log -S` text search of the evidence history.
