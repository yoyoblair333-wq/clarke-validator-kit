# Why ethpq research claims sit unscored for hours, and what would shorten the wait

**In plain English:** Most claims on the four ethpq research tracks are handled quickly: the worker picks a claim up about 3 minutes after the signed comment, and the median claim is finished in about 16 minutes. The long waits come from a small set of claims that fail partway and then wait for a later run. For claims that ever hit an error, 92% of their elapsed time was spent waiting between runs, not being worked on. At the data cutoff (5 December, 17:16 UTC), 25 claims were still open, and two causes accounted for 19 of them. **13 were blocked by Studio's per-contract daily storage budget.** At today's contract size, that budget allows each track's contract about 62 to 98 writes a day, which is only about 10 to 16 credited claims a day, while two tracks have averaged about 27 new claims a day. **6 were stuck at `verifying` behind Studio rate limits (`-32029`).** The worker gives up on a short rate limit instead of waiting out its 30 to 45 second retry-after. And because the proof check's result is not saved before the Studio reads that hit the limit, each retry runs the whole proof verifier again. "Ambiguous broadcast" errors are a side effect: a send fails, and the next attempt arrives inside the journal's 120-second grace window. A moving `research` base expired only 5 of the 225 claims.

The four patches here fix the worker side and pass the repository's own test suite (639 of 639 tests). They make the worker wait out short rate limits with jitter, keep the proof-check result across retries, settle a young ambiguous broadcast inside the same run, and stop retrying a claim against a used-up storage budget. In a queue model calibrated to the observed latencies, the first and third patches together cut the 90th-percentile time to a score by 24% to 28%. That is less than the 30% I pre-registered. The model also shows that the storage budget, not the retry logic, will set the ceiling as the tracks grow. Halving the bytes each write snapshots removes most of the modelled backlog.

> **Note for the team that runs ethpq.org / pnp.fun.** This is a read-only, help-the-team diagnosis from public data: the four tracks' `evidence`, `research` and `main` branches, and the pinned `pnp.fun` source. No comment, issue, PR or Studio transaction was sent. PR numbers appear only as rows in tables that list all PRs. The worker is careful code: its exact-call journal never double-sends, and every failure here is recoverable. The findings are about where that caution costs time. If any number or wording is wrong, open an issue on this repo or message me on Telegram (@yoyofx333), and I will correct it the same day.

Date: 5 December 2026 (UTC). Branch heads fetched 17:16 UTC. Code: `MuncleUscles/pnp.fun@d0711977159006d59dc622f1a256c79339d7f727`. Author: 3books / ForeignRiches Capital, Clarke validator operator.

## Key numbers

| | value | where |
|---|---|---|
| Claims (report ids) on the four tracks, 27 Nov to 5 Dec | 225 (6,430 saved report versions) | RESULTS §1 |
| Comment → worker start, median / p90 | 3.3 / 9.5 min | §1 |
| Comment → terminal, median / p90 / max | 15.8 / 38.6 min / 15.8 h | §1 |
| Open at the cutoff | 25 claims: 13 Studio storage budget, 6 rate limit, 2 blocked post-credit steps, 4 others | §1 |
| Share of elapsed time spent waiting between runs | 92% for claims with any error, 38% for claims with none | §2 |
| Studio daily snapshot budget per contract | 268,435,456 bytes; 2.7 to 4.3 MB per refused write, so 62 to 98 writes a day | §8 R4 |
| Worker writes per credited claim (median) | 6, so about 10 to 16 credited claims per track per day | §8 R4 |
| Rate-limited snapshots with no saved proof-check result | 34 of 40 (each retry re-runs the verifier) | §4 |
| Rate-limit episodes resolved in the same run | 3 of 9; the rest waited a median 44.8 min | §4 |
| Ambiguous broadcasts | 7, all after a failed send; 5 spanned runs | §4 |
| Outcomes explained by a moving base | at most 5 of 225 | §5 |
| Runs that hold the executor through the 5-minute challenge window | 151 of 152 lasted at least 300 s | §6 |
| Modelled p90 change, patches 0001 + 0003 (a model) | −24% to −28% | §10 |

## What to fix first

1. **Storage capacity (R4).** Reduce the snapshot bytes per write (store digests and keep the evidence JSON off-chain), merge stages so a claim needs fewer than 6 writes, or run each track's contract on a Studio without the shared-sandbox budget. Patch 0004 only stops the worker from wasting runs while the budget is used up.
2. **Rate limits (R1, R2).** Apply patches 0001 and 0002.
3. **Ambiguous broadcasts (R3).** Apply patch 0003.
4. **History reads (R5).** Every new stage reads the operator's full Studio history, 4 rows a page, and the read refuses more than 1,000 rows. The busiest executor key has 327 calls. A narrower query (by nonce, or with a time cursor) would remove most of that load and the hard ceiling.
5. **Executor time (R6).** The worker sleeps through the 5-minute challenge window while holding the track's only executor slot. A separate group per PR for the whole job would race on the executor nonce, so it is not safe as it stands. Moving only the proof check out of the lock (preflight already runs per PR) is safe, but it gives only a small gain (§9).

## Patches (`patches/`, against `pnp.fun@d071197`)

| file | what it does |
|---|---|
| `0001-runtime-wait-out-short-studio-rate-limits.patch` | `retry()` waits out a minute-window `-32029` (retry-after of 60 s or less) plus random jitter, up to 3 times; hour-window limits still stop at once |
| `0002-open-worker-keep-attestation-before-studio-reads.patch` | saves the signed proof-check result before the prior-context reads, so a resume does not re-run the verifier |
| `0003-journal-wait-out-grace-for-young-intent.patch` | opt-in, bounded in-run wait for a young unbroadcast intent, then a nonce and history re-check |
| `0004-defer-claims-on-studio-storage-budget.patch` | records `deferredUntil` on a storage refusal, the sweep skips the claim until then, and the tracker says why |

Check: `git -C pnp.fun checkout d0711977 && git apply --check patches/*.patch` (each patch alone, or all four in order), then `npm ci --ignore-scripts && node --test tests/*.test.mjs`.

## Reproduce

```
python3 -I verify.py                                        # offline, stdlib only: 23/23
# from scratch (needs full clones of the four tracks and pnp.fun under DIR):
python3 scripts/extract_evidence.py DIR .                   # data/raw/*
python3 scripts/crosscheck_capture.py DIR .                 # data/crosscheck/*
python3 scripts/cite_sources.py DIR/pnp.fun DIR             # data/source_citations.json
python3 -I scripts/analyze.py && python3 -I scripts/model.py
```

`extract_evidence.py` keeps only scheduling fields from each report: times, status, error text, run id and per-stage journal flags. It drops signatures, attestations, wallets, receipts and calldata. Each row keeps the public git blob id, so the full file can be re-read.

## Files

- [`PREREGISTRATION.md`](PREREGISTRATION.md): frozen before analysis, sha256 in `PREREGISTRATION.sha256`. [`AMENDMENTS.md`](AMENDMENTS.md) holds the dated exploratory additions A1 to A6.
- [`RESULTS.md`](RESULTS.md): all tables, root causes with file:line, patches, model, cross-check and limitations.
- `data/raw/`: per-track snapshots, research-branch moves, workflow history and heads. `data/results.json`, `data/model_*.json`, `data/crosscheck/`, `data/source_citations.json`, `data/patch_tests_summary.txt`.
- `scripts/`: extraction, analysis, model, cross-check capture and source citations. `verify.py` shares no code with them.
- `MANIFEST.sha256`: hashes of every file.
