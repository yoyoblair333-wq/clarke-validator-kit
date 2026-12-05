# Results: where ethpq research claims spend their time

Data: every saved version (6,430) of every claim report (225 claims) on the public `evidence` branches of the four tracks, from 27 November to 5 December 2026, 17:16 UTC. The tracks are `post-quantum-signatures`, `pq-evm-blueprints`, `verified-ethereum` and `keccak-proving`. Code: `MuncleUscles/pnp.fun` at `d0711977159006d59dc622f1a256c79339d7f727` (the worker every track pins today) and each track's workflows at its `main` head. Methods are frozen in [`PREREGISTRATION.md`](PREREGISTRATION.md). The dated additions are in [`AMENDMENTS.md`](AMENDMENTS.md), and every view they add is marked *exploratory* below. All numbers are in [`data/results.json`](data/results.json) and are re-derived by [`verify.py`](verify.py).

Durations are in minutes unless marked. Percentiles use the nearest-rank method.

## 1. Latency (M1)

| scope | claims | comment → worker start, median / p90 | worker start → indexed record, median / p90 | comment → terminal, median / p90 / max | open at cutoff |
|---|---:|---|---|---|---:|
| all four tracks | 225 | 3.3 / 9.5 | 1.8 / 12.2 | 15.8 / 38.6 / 946.9 | 25 |
| post-quantum-signatures | 82 | 3.1 / 15.3 | 2.4 / 14.0 | 18.7 / 75.9 / 946.9 | 7 |
| pq-evm-blueprints | 35 | 2.9 / 8.2 | 1.3 / 2.0 | 11.7 / 23.5 / 197.0 | 1 |
| verified-ethereum | 49 | 3.3 / 9.4 | 1.6 / 10.6 | 14.9 / 30.4 / 45.6 | 5 |
| keccak-proving | 59 | 3.5 / 10.1 | 3.4 / 13.3 | 20.4 / 48.1 / 407.8 | 12 |

The typical claim is fast: it starts within about 3 minutes and finishes in about 16. The problem is the tail. 25 claims (11%) were not terminal at the cutoff, and 45 had no indexed record. "Terminal" means completed, invalid, expired, or rejected at registration.

**Claims open at the cutoff** (A4, exploratory). The class is the one on the claim's latest snapshot.

| track | PR | status | class of latest error | age, h | since last write, h |
|---|---|---|---|---:|---:|
| keccak-proving | #45, #79, #80, #81, #82, #84, #86, #88, #91, #96 | registration-pending | STORAGE_BUDGET | 0.7–5.0 | 0.5–4.3 |
| keccak-proving | #66 | provisional | STORAGE_BUDGET | 5.3 | 3.8 |
| keccak-proving | #20 | credited (post-credit step) | STUDIO_SERVER | 35.1 | 13.0 |
| post-quantum-signatures | #123, #129, #133, #142, #143, #144 | verifying | RATE_LIMIT | 1.6–3.6 | 0.1–2.0 |
| post-quantum-signatures | #119 | credited, blocked post-credit step | CONSENSUS | 19.6 | 19.1 |
| verified-ethereum | #68, #70 | registration-pending | STORAGE_BUDGET | 0.7–0.8 | 0.7 |
| verified-ethereum | #59 | approved | STUDIO_SERVER | 3.7 | 3.5 |
| verified-ethereum | #9 | credited, blocked post-credit step | CONSENSUS | 40.9 | 40.7 |
| verified-ethereum | #66 | credited (finishing) | none | 0.3 | 0.1 |
| pq-evm-blueprints | #54 | provisional | NETWORK | 0.3 | 0.1 |

So 13 of the 25 open claims are waiting on Studio's per-contract storage budget, and 6 are stuck at `verifying` behind Studio rate limits.

## 2. Work versus waiting (M2, H1)

A run window is the span between a run's first and last evidence write for a claim. For the 79 claims that ever carried an error, **92% of their elapsed time was waiting between runs** (work 15.8 h, waiting 186.0 h). For the 146 claims with no error, waiting was 38% (NC1). If each run is given 5 extra minutes of setup that leaves no trace in the evidence, the shares become 88% and 37%. H1 holds.

**Where the waiting goes** (A4, exploratory). Each gap between runs is attributed to the class of the last snapshot before it. Total: 207.0 h.

| class before the gap | waiting, h | claims |
|---|---:|---:|
| CONSENSUS (an unresolved review, or a blocked post-credit step) | 59.9 | 4 |
| STUDIO_SERVER (Studio JSON-RPC failures) | 55.4 | 7 |
| STORAGE_BUDGET (Studio's daily per-contract budget) | 42.4 | 18 |
| no error, status `credited` (post-credit steps) | 21.3 | 3 |
| AMBIGUOUS (ambiguous broadcast) | 17.0 | 5 |
| RATE_LIMIT (`-32029`) | 8.4 | 6 |
| other | 2.6 | 8 |

## 3. Failure taxonomy (M3, frozen classes)

| class | snapshots | claims | episodes | median gap to the next run (A2) | snapshots with `temporaryFailure: true` |
|---|---:|---:|---:|---:|---:|
| NETWORK | 492 | 17 | 17 | 5.7 | 431 |
| OTHER | 328 | 31 | 33 | 9.5 | 39 |
| AMBIGUOUS | 129 | 7 | 7 | 2.4 | 129 |
| CONSENSUS | 46 | 8 | 8 | 2.6 | 0 |
| RATE_LIMIT | 40 | 9 | 9 | 3.3 | 40 |
| VERIFIER | 17 | 17 | 17 | terminal | 0 |
| BASE_MOVED | 5 | 5 | 5 | terminal | 0 |
| AWAIT_WALLET, REGISTRATION_REJECTED | 0 | 0 | 0 | | |

OTHER split (A1, exploratory): STUDIO_SERVER 180 snapshots / 8 claims, STORAGE_BUDGET 108 / 18, RECEIPT_CHECK 30 / 1, MERGE_GATE 7 / 1, CONTRACT_LIMIT 3 / 3. Every OTHER string is listed verbatim in `data/results.json` (`M3_other_verbatim`). NC3 passes: every snapshot with an error gets exactly one class, and none without an error gets one.

## 4. Runs, retries and resumes (M4, M5, M6)

- **Runs.** 282 distinct worker runs wrote evidence. Claims saw a median of 1 run (p90 2, max 8). The 57 gaps between consecutive runs of one claim have a median of 17.0 min, a p90 of 5.5 h and a max of 15.3 h. 28 of the 57 are within one 15-minute cron interval.
- **Rate limits (M5, H2).** 9 RATE_LIMIT episodes (40 snapshots), all on 5 December from 14:00 UTC. Retry-after values ran from 1 to 46 s (median 37 s). Inside a run, the next attempt came a median 61 s later. That is the 15 s and 45 s steps of the outer retry, and each step restarts the run from the top. 6 of the 9 episodes ended in a later run (H2 holds). There the gap to the next run had a median of 44.8 min, against a retry-after of under a minute. **34 of the 40 rate-limited snapshots had no saved attestation and no transaction.** The claim was still at the proof check, so every retry ran the isolated verifier again. Six post-quantum-signatures claims are in this state at the cutoff.
- **Ambiguous broadcasts (M6, H3).** 7 episodes: 6 on `register`, 1 on `merge`. Each one followed a failed send: 3 followed a rate limit and 4 followed an OTHER error (Studio storage or server). When the error first appeared, the saved intent was younger than the 120 s grace in all 5 episodes that had a `signedAt` (median 44 s). 2 episodes resolved in the same run, so the prediction of 0 fails and **H3 is rejected**. The median episode lasted 126 s, but the p75 was 5.6 h, because 5 of the 7 spanned runs.

## 5. Moving base (M7, H4)

The `research` branch moved 153 times in the window (median 53 min apart). 4 of 5 expiries and 4 of 5 BASE_MOVED errors came after a move inside the claim's open interval: 8 of 10 events, exactly the 0.8 threshold, so **H4 holds narrowly**. Under the placebo shift (NC2), the mean share was 0.46, and 56 of 1,000 shifts reached 0.8. But exposure is weak: claims open during a move ended expired or base-moved in 4 of 168 cases (2.4%), against 1 of 57 (1.8%) for the rest. **Base moves explain at most 5 of 225 outcomes (2.2%).** They are a real cost to the contributor (rebase, re-sign, resubmit), but they are not a driver of latency in this data. Claims that never got a report, because the base moved before the worker picked them up, cannot be seen here (see Limitations).

## 6. The executor (M8, H5, H6)

- **One executor per track (H5 holds).** No two run windows overlap within a track (NC4), and windows in different tracks overlap 209 times. Each track has its own `research-executor` group and its own verifier and executor keys.
- **The challenge window holds the lock (H6 fails narrowly).** 151 of 152 runs that took a claim through `provisional` lasted at least 300 s (median 12.0 min). The worker sleeps through the 5-minute window inside the run (`open-worker.mjs:600-604`, `:704-707`) while the track's only executor slot is held. One run lasted less than 300 s, so the frozen "all" prediction fails.
- Busy time per track over the window: post-quantum-signatures 22.3 h in 110 runs, keccak-proving 13.6 h in 81, verified-ethereum 9.4 h in 55, pq-evm-blueprints 5.5 h in 36.

## 7. Skipped runs (M9, structural only)

The Actions API was not reachable from this environment, so skipped runs are not counted. The workflow files fix where they come from (line numbers from `post-quantum-signatures` `main`; the other tracks' files are the same apart from the cron minutes and pins):

1. `research.yml` runs on every `issue_comment` in the repo (`research.yml:4-5`). Its job `if` passes only Claim, Process and Retry comments on PRs, the schedule and dispatches (`:25-28`), so every other comment gives a skipped run. `preflight.yml` has the same trigger and passes only `Open-Mathematics-Check` (`preflight.yml:17-25`), so every claim comment also gives one skipped preflight run.
2. `recover-research.yml` runs on every completed "Open research adjudication" run, whatever its conclusion (`recover-research.yml:3-6`). Its job passes only on `failure` or `timed_out` (`:15-20`). The research workflow is scheduled 4 times an hour (`research.yml:16-17`), so each track gets about 96 skipped "Resume interrupted research" runs a day from the schedule alone, plus one per successful claim run.
3. Each failed research run dispatches one "Automatic research recovery" run (`recover-research.yml:26-32`). That run joins the same `research-executor` queue (`cancel-in-progress: false`, `queue: max`).

A job skipped by its `if` never starts, so it never takes the executor slot. The skipped runs are noise in the Actions list, not a cause of latency. The recovery and scheduled runs that do start are real queue entries.

## 8. Root causes (file:line at `pnp.fun@d071197` unless noted)

The excerpts and their hashes are in `data/source_citations.json`.

**R1. A short rate limit ends the run instead of being waited out.** `runtime.retry` throws on the first `-32029`, whatever the retry-after (`github/runtime.mjs:25-40`, throw at `:34`). Every native read (`read`, `:117`) and every finality poll (`finalized`, `:100-115`) goes through it. The batch reader waits out cooldowns of up to 60 s, but only for reads it wraps, and at most 3 attempts within 150 s (`batch-studio-client.mjs:24-28`, `:49-62`). The outer `recoverResearchOperation` retries the whole of `main()` after 15 s and then 45 s, or after the retry-after if that is longer (`research-recovery.mjs:23-35`; entry point `open-worker.mjs:764`). So two more rate limits inside a minute end the run. *Measured:* 9 episodes; next attempt a median 61 s later; 6 of 9 waited for a later run, a median 44.8 min.

**R2. A rate limit before registration throws away the finished proof check.** The attestation is assigned to the report only after the prior-context reads (`open-worker.mjs:639-654`). Those reads fetch up to 12 credited records plus every credited note, one by one (`src/note-cap.mjs:57-67`), and a temporary error there is not skipped (`open-worker.mjs:646`). The failure is then recorded as `verifying` (`:217`), and the next attempt runs the isolated verifier again (`freshClaim`, `:633-637`). *Measured:* 34 of 40 rate-limited snapshots had no attestation and no transaction; 6 claims sit at `verifying` at the cutoff.

**R3. A failed send leaves an intent that only a later run can settle.** The intent (nonce, `signedAt`) is saved inside `signTransaction`, before the raw transaction is sent (`src/studio-client.mjs:48-62`). If the send fails (for example with `-32029`), the next attempt finds the intent and no history match. Within the 120 s grace (`journaled-transaction.mjs:12`), and with the nonce not yet used, it throws "Ambiguous broadcast" (`:117-149`). That error is classed as temporary (`research-recovery.mjs:15-16`). The in-run retries come 15 s and 45 s later, so a young intent usually outlives the run. *Measured:* 7 episodes, all after a failed send; 5 spanned runs; p75 5.6 h.

**R4. Studio's per-contract daily storage budget caps throughput, and the sweep keeps retrying into it.** Studio refuses writes once a contract has used its 268,435,456-byte (256 MiB) daily snapshot budget. The refused writes cost 2.7 to 4.3 MB each, which allows 62 to 98 writes a day per contract at today's state size. A credited claim needs a median of 6 worker writes, so **each track can credit only about 10 to 16 claims a day**. keccak-proving and verified-ethereum averaged about 27 new claims a day since they opened. keccak-proving made 137 writes in the 24 h before its first refusal. The refusal is not a temporary failure, so the claim is recorded as `registration-pending` (`claim-recovery.mjs:19`), and failed-run recovery skips it (`open-select.mjs:262-266`). The 15-minute sweep then picks the oldest such claim first (`open-select.mjs:291-303`), runs it into the same refusal, and repeats. The budget freed up again 1 to 5 hours later in the cases observed. *Measured:* 18 claims, 42.4 h of waiting, 13 of the 25 open claims. This is mainly a capacity limit. A worker change can only stop it from wasting runs.

**R5. Every new transaction stage reads the operator's whole Studio history first.** For a stage with no hash yet, `journaledTransaction` calls `recoverReceipt` (`journaled-transaction.mjs:94-98`). That reads every operator transaction to the contract from the explorer, 4 rows a page, and refuses more than 1,000 rows (`studio-history.mjs:24-44`). *Measured (A3, exploratory):* the executor keys have 130 to 327 calls each, which is 33 to 82 pages for every stage of every claim, through an unpaced client. NETWORK errors such as `Studio history HTTP 500/503` and 30 s timeouts are the most common error class (492 snapshots, 17 claims), consistent with this load. That link is code-only. At about 1,000 calls per key (about 110 more credited claims on post-quantum-signatures, at 6 per claim), the read will refuse, and every new stage will fail.

**R6. The challenge window is spent holding the executor.** See section 6 (`open-worker.mjs:600-604`, `:704-707`). It adds at least 5 minutes of queue time for every claim behind a credited one.

**R7. Any merge to `research` expires every other open claim.** Expiry is by design: a claim is valid only on its signed base (`claim-recovery.mjs:22-31`, `open-select.mjs:141-142`). *Measured:* 5 of 225 outcomes, with only a weak link to exposure (section 5).

## 9. Patches (against `pnp.fun@d071197`)

Each patch passes `git apply --check` on a clean checkout. With all four applied, the repository's own suite passes: `node --test tests/*.test.mjs`, 639 of 639, on Node 22.23.5 (`data/patch_tests_summary.txt`). New tests are included in the patches.

| patch | fixes | change |
|---|---|---|
| [`0001-runtime-wait-out-short-studio-rate-limits.patch`](patches/0001-runtime-wait-out-short-studio-rate-limits.patch) | R1 | `retry()` waits out a minute-window limit (retry-after of 1 to 60 s), plus up to 15 s of random jitter, up to 3 times per call, without using ordinary attempts. Hour-window or longer limits still stop at once, as the existing test requires. +2 tests. |
| [`0002-open-worker-keep-attestation-before-studio-reads.patch`](patches/0002-open-worker-keep-attestation-before-studio-reads.patch) | R2 | Saves the verifier's signed attestation as `verifiedAttestation` right after the proof check, and reuses it on resume. It uses a separate field, so the `verifying`/`invalid` outcome rules and `awaitingFirstVerification` are unchanged. |
| [`0003-journal-wait-out-grace-for-young-intent.patch`](patches/0003-journal-wait-out-grace-for-young-intent.patch) | R3 | Opt-in `graceWait`. When the only open question is a young intent's grace period (no transport failure, no ambiguous history), the journal waits it out once inside the run, then re-checks the history and the nonce. The worker passes the wait with 0 to 5 s jitter. Existing tests keep the strict behaviour. +1 test. |
| [`0004-defer-claims-on-studio-storage-budget.patch`](patches/0004-defer-claims-on-studio-storage-budget.patch) | R4 (mitigation) | Recognises the storage-budget refusal and records `deferredUntil` (now + 1 h) in the report and index. The sweep skips the claim until then, and the PR tracker says the claim is waiting for Studio storage capacity. +3 tests. |

**Not patched, with reasons.**

- **A separate concurrency group per PR for the whole job.** This is unsafe as it stands. Each track signs with one executor key, and the journal assumes "the caller serializes independent processes" (`journaled-transaction.mjs:29`). Parallel jobs per PR would race on that key's nonce, which is the condition that produces ambiguous broadcasts. A safe version moves only the isolated proof check out of the lock: `preflight.yml` already has a per-PR group, so its result could be reused. In the model (P3) this gives a 2% to 10% p90 cut on its own.
- **Holding a claim's base.** It touches the exact-base merge guarantee, and it would have saved at most 5 of 225 outcomes here. That is a design decision for the team. The data does not make a strong case for it.
- **R4 capacity and R5 history reads.** These need contract or Studio-side changes: fewer or smaller state writes per claim, or a narrower history query such as by nonce or a time cursor. I could not test them offline.

## 10. Queue model (a model, not a measurement)

`scripts/model.py` simulates one track's executor for 14 days, 200 replications per cell, seed 20261205. Its inputs are measured: arrival rate per track; first-run proof-check and chain times; per-run failure rates by class (282 runs); and resume gaps by class (`data/model_params.json`). The latencies below are comment to completion, in minutes, as medians over replications. **Calibration:** the baseline gives a post-quantum-signatures median of 14.4 and p90 of 37.8, against an observed pooled median of 15.8 and p90 of 38.6.

| policy (calibrated scenario, no storage budget) | pq-signatures median / p90 | pq-evm median / p90 | verified-eth median / p90 | keccak median / p90 | p90 change |
|---|---|---|---|---|---|
| baseline | 14.4 / 37.8 | 17.1 / 52.8 | 16.4 / 46.0 | 16.3 / 47.8 | |
| P1 retry-after in-run (patch 0001; assumes 90% of limited runs then succeed) | 13.6 / 30.9 | 16.8 / 43.9 | 16.0 / 39.0 | 16.0 / 38.2 | −15% to −20% |
| P2 ambiguous settled in-run (patch 0003) | 13.8 / 32.3 | 16.8 / 45.2 | 16.1 / 40.3 | 16.1 / 41.0 | −12% to −15% |
| P1 + P2 | 13.5 / 28.7 | 16.6 / 38.8 | 15.8 / 34.2 | 15.8 / 34.5 | **−24% to −28%** |
| P3 proof check outside the lock | 13.9 / 35.9 | 16.7 / 47.5 | 16.1 / 45.3 | 16.2 / 45.0 | −2% to −10% |
| P1 + P2 + P3 | 13.4 / 27.4 | 16.0 / 34.2 | 15.2 / 31.1 | 15.2 / 31.2 | −27% to −35% |

The pre-registered prediction was that P1+P2 would cut modelled p90 by at least 30%. The model gives 24% to 28%, so **the prediction fails**. The effect of patch 0002 (no repeated proof check) is not modelled.

**Stress scenario** (exploratory, A6): the storage budget at today's measured write cost applies from day 0. pq-evm-blueprints has no measured cost, so it uses the lowest measured one. Here the latency fixes change almost nothing (p90 within ±1%), because capacity binds. Halving the snapshot bytes per write (P5) brings post-quantum-signatures back to its calibrated latency (p90 38.6). It cuts keccak-proving's modelled p90 from 263 h to 29 h, and verified-ethereum's from 239 h to 3.4 h. **The storage budget, not the worker's retry logic, sets the ceiling as the tracks grow.**

## 11. Cross-check (second method)

- `t_start` from the first evidence commit instead of `startedAt`: median comment-to-start is 204 s against 195 s.
- The final status of all 225 claims equals the status in each track's head `index.json`, a separate file.
- The sets of claims that ever carried RATE_LIMIT (9), AMBIGUOUS (7), BASE_MOVED (5) and the storage budget (18) are identical when found by `git log -G` text search of the evidence history (`data/crosscheck/`) instead of JSON parsing.

## 12. Hypotheses

| | prediction | result |
|---|---|---|
| H1 | wait share ≥ 0.5 with errors, < 0.5 without | **holds** (0.92 vs 0.38) |
| H2 | > 50% of RATE_LIMIT episodes end in a later run | **holds** (6 of 9) |
| H3 | 0 AMBIGUOUS episodes resolve in the same run; median ≥ 120 s | **fails** (2 of 7 resolve in-run; the median of 126 s does pass) |
| H4 | ≥ 80% of expiries follow a base move; exposure raises expiry | **holds narrowly** (8 of 10; 2.4% vs 1.8%; placebo 56/1000) |
| H5 | no within-track overlap, some cross-track overlap | **holds** (0 and 209) |
| H6 | all runs through `provisional` last ≥ 300 s | **fails narrowly** (151 of 152) |
| model | P1+P2 cut p90 ≥ 30% | **fails** (24% to 28%) |

## 13. Limitations

- **No Actions or PR-comment API.** Runs that wrote nothing (skipped, cancelled, or a sweep with no work) are invisible, and so are claim comments that never produced a report. The latencies cover only claims that reached the worker.
- **Run windows are lower bounds on work.** They start at a run's first evidence write, so checkout, `npm ci` and the Lean build are not counted. A 5-minute allowance per run changes the wait shares only slightly (section 2).
- **Short history.** Most of the data is from 3 to 5 December. The rate limits and storage refusals all fall on the last 1 to 2 days, just as the tracks grew and the worker pin changed (`b273f4e`, `e24a447` on post-quantum-signatures `main`). Whether the rate limits continue under the Studio API key added at 16:38 UTC cannot be judged yet. Rate-limited attempts appear in the data after that change.
- **The model** uses resampled empirical gaps. It assumes that a fixed run succeeds 90% of the time after waiting out a short limit. It does not model contributor behaviour or patch 0002.
- **The A3 page counts and the R5 link to NETWORK errors come from code reading**, not from request logs.
