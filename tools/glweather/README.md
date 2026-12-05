# glweather: LLM provider weather for GenLayer

> **Note for reviewers.** A working tool plus one pre-registered measurement on **studionet (chain 61999) only**, over the receipts atlas's UTC day (2026-12-04, 02:00 to 21:09 UTC). It sends no transactions except an optional heartbeat (4 of a 24-transaction cap used). Validators are named only by their public studionet addresses. If the team sees an error or would like any wording changed, I will correct it the same day: open an issue or message me on Telegram (@yoyofx333).

**The question: when GenLayer validators time out, get cancelled at early quorum, or dissent, is it the model provider, the gateway, or GenLayer? Answer for this day: the timeouts come in two bursts (03:45 to 04:45 and 18:45 to 21:15 UTC) that no published provider incident explains (0 of 2 within 15 minutes; the only incident published that day fell in hours with no validator data). The evening burst is claude-sonnet-5.5 and minimax-m3 seats, and claude-sonnet-5.5 times out through OpenRouter at a rate similar to GenLayer's router (3.8% vs 4.6%; same-round odds ratio 4.0, 95% CI 0.45 to 35.8, p = 0.37), so it is not a router-only fault. The detector caught 10 of the atlas's 13 timeout-cluster rounds at a 4.6% false-alarm rate: one short of the pre-registered 80%, reported as missed.**

Author: 3books / ForeignRiches Capital, Clarke validator operator. Dashboard: [`dashboard/index.html`](dashboard/index.html) (one static file, no external hosts). Pre-registration: [`data/prereg.json`](data/prereg.json) (SHA-256 pinned in [`reproduce.py`](reproduce.py)). Results: [`data/summary.json`](data/summary.json). Independent verifier: [`verify.py`](verify.py) (18 of 18 PASS). Lineage: [`MANIFEST.json`](MANIFEST.json).

## What it is for

| You are | You get |
|---|---|
| A contract author choosing models or timeouts | Per model family and per gateway: how often seats time out, are cancelled at early quorum, or dissent, bin by bin, with flagged periods |
| A validator operator | Whether your family / gateway is in a bad period right now (`glweather now`), and whether a public status page explains it |
| GenLayer | A record of timeout bursts that no provider published, i.e. candidates for router, gateway or node-side investigation |

## Key numbers

| What | Number | `summary.json` field |
|---|---:|---|
| Validator seats analysed (all with a time) | 8,891 | `seats` |
| Atlas rounds with 2+ timeouts flagged by the detector | **10 of 13 (76.9%)**, Wilson 95% CI 49.7% to 91.8% | `C1.detected` |
| False alarms on within-validator permuted days (fresh seed) | **23 of 500 (4.6%)**, 3.1% to 6.8%; independent re-run 48 of 1,000 (4.8%) | `C1.false_alarm` |
| Cluster rounds flagged by chance on permuted days | mean 0.09 of 13 (max 6; none of 500 reached 10) | `C1.null_cluster_rounds_flagged` |
| Flagged periods (detected clusters) | 2: 03:45 to 04:45 UTC (13 timeouts vs 5.1 expected) and 18:45 to 21:15 UTC (57 vs 40.1) | `episodes` |
| ...within 15 minutes of a published provider incident | **0 of 2** (Wilson 0% to 65.8%) | `C2` |
| Timeouts in flagged vs unflagged bins, observed / expected | 70 / 45.2 (O/E 1.55) vs 27 / 51.8 (O/E 0.52) | `controls` |
| Router seats cancelled at early quorum vs OpenRouter, same round | **OR 2.0832** [1.816 to 2.390], 1,288 of 2,891 vs 353 of 1,362 | `C3.router_cancelled` |
| claude-sonnet-5.5 timeouts vs round-mates | **OR 13.2** [6.39 to 27.26], 52 of 1,215 vs 12 of 2,942 | `C3.claude_sonnet_timeouts` |
| claude-sonnet-5.5 timeouts by gateway (validator's configured gateway) | router 39 of 842 (4.6%) / OpenRouter 17 of 448 (3.8%); same round OR 4.0 [0.45 to 35.8], p = 0.37, 127 rounds | `claude_sonnet_by_gateway` |
| Raw studionet receipts re-read with a separate parser | 4,684 of 4,684 matched seats carry the atlas's vote | `verify_report.json` |

## Claims (pre-registered in `data/prereg.json` before any timeline was computed)

| Claim | Pre-set threshold | Observed (n, 95% CI) | Verdict | Check |
|---|---|---|---|---|
| C1. Detector flags the atlas's timeout-cluster rounds | >= 80% of 13 flagged AND false alarms <= 5% on 500 fresh permutations | 10 of 13 = 76.9% [49.7 to 91.8]; false alarms 4.6% [3.1 to 6.8] | **Not met** (detection below 80%; false-alarm part met) | `python verify.py` rows "C1 ..." |
| C2. Share of detected clusters within ±15 min of a published provider incident; if < 25%, attribute to the GenLayer side | report share; < 25% means GenLayer side | 0 of 2 [0 to 65.8] | **< 25%**: not explained by any published incident on the pages that could be read (see counter-argument below) | rows "C2 ..." |
| C3. Reproduce the atlas's router OR 2.08 and claude-sonnet-5.5 OR 13.2 exactly | identical 2x2 margins and OR at 6 significant digits | 2.0832 and 13.2, margins identical | **Met**; also PASS in the atlas's own verifier (142 of 142), run from a scratch copy | rows "C3 ...", `data/atlas_verify_crosscheck.json` |

## Method

**Seats.** The receipts atlas's validator seats with an address and a vote (`research/receipts-atlas/data/atlas_seats.csv.gz`, read-only), each timed by its round's PENDING timestamp or, failing that, the transaction's creation time. All 8,891 have a time. Per-seat data exist only for 02:00 to 05:15 and 18:30 to 21:15 UTC; the hours between hold no per-seat receipts and are shown as a gap.

**Expected count.** For each 15-minute bin, the sum over the seats in it of that validator's own all-day rate of the event. This is exactly the mean under the null that the atlas used for timeout clustering (each validator's flags shuffled across the seats it held).

**Detector.** Two detectors on each stream, either one flags a bin:
1. Poisson CUSUM tuned to a doubling of the rate: `S_b = max(0, S_(b-1) + O_b ln 2 - E_b)`, alarm at `S_b >= h_c`.
2. Poisson scan over every window of 1 to 8 bins (15 minutes to 2 hours): `LLR = O ln(O/E) + (N-O) ln((N-O)/(N-E))` for `O > E`, alarm at `LLR >= h_s`.

`h_c = 3.868` and `h_s = 5.140` are the 97.5th percentiles of each detector's maximum over 500 within-validator permutations (seed 101); with Bonferroni over the two, the family-wise false-alarm rate is at most 5%. The false-alarm rate is then measured on 500 **fresh** permutations (seed 202), and again by `verify.py` with its own code on 1,000 (seed 777). Contiguous flagged bins form one detected cluster.

**Incident correlator.** A detected cluster matches an incident if `[cluster start, cluster end]` intersects `[incident start - 15 min, incident end + 15 min]`. Incidents come from public status histories read on 2026-12-05 and saved with dates in [`data/status/fetches.json`](data/status/fetches.json).

**Weather map.** The same detector, calibrated per stream (200 permutations), for each model family and each gateway, for timeouts, early-quorum cancellations and dissent (dissent among answering seats only). These panels are descriptive. Family and gateway are each validator's own configured values: every one of the 20 validators has exactly one (checked in code; the atlas reports the same), so seats whose receipt copy lacked the label get it from their validator. C3 uses only the atlas's own labels.

## Status pages: what could be read

| Provider | Read (route, date) | Second read | Incidents 2 to 4 Dec |
|---|---|---|---|
| OpenAI | Statuspage JSON, 2026-12-05 | RSS: agrees | 1 on 2 Dec (ChatGPT conversations, 00:23 to 01:38 UTC); none on 3 or 4 Dec |
| Anthropic | RSS (status.claude.com), 2026-12-05 | Atom: agrees on 3 and 4 Dec (nothing); disagrees on a 2 Dec billing incident present only in the RSS read | none on 4 Dec |
| Google Cloud (Vertex AI / Gemini) | incidents.json (first 100,000 of 292,026 characters; newest entry 20 Oct) | Atom: newest entry 5 Nov | none |
| Mistral | Statuspage JSON | RSS and Atom both refused | 1 on 4 Dec: "Elevated errors on Workflows API", 10:17 to 10:32 UTC |
| DeepSeek | status page (Flashduty), single read | none | none |
| OpenRouter | **could not be read** (JSON refused; page renders client-side) | | unknown |
| xAI | **could not be read** (robots / client error) | | unknown |
| Moonshot, Zhipu, MiniMax, Alibaba, GenLayer router | no public machine-readable history known | | unknown |

The command shell's egress policy refused every status host, so these pages were read with a web reader that returns an extract of the page rather than its bytes; the extracts are saved as returned. `python -m glweather status` fetches the same JSON directly where the network allows and saves the raw files.

## Limitations and strongest counter-argument

1. **Strongest counter-argument to "GenLayer side".** Status pages under-report: slow responses that never become a published incident look exactly like these bursts. The evening burst is 37 claude-sonnet-5.5 and 20 minimax-m3 timeouts, and claude-sonnet-5.5 times out through OpenRouter at a rate similar to the router's. That points at the model's response time, or at GenLayer's own per-call time limit, which both gateways share, rather than at the router alone. The pre-registered rule says to attribute to the GenLayer side when fewer than 25% match; here that means "not explained by any incident on the pages that could be read", not "proven to be GenLayer's fault".
2. **Coverage.** OpenRouter's and xAI's histories could not be read at all, Mistral's only once, Google's only partly. The one incident published during the day (Mistral, 10:17 to 10:32 UTC) fell in the hours with no validator seats, so C2 could not have matched it.
3. **C1 missed by one round.** The three misses (02:10, 02:59, 05:10 UTC) are isolated pairs of timeouts in otherwise normal periods. A detector on 15-minute bins does not react to one round; the atlas's round-level permutation test remains the right tool for that question.
4. **n = 2 for C2.** Its interval runs from 0% to 66%.
5. **Dissent is workload.** Dissent flags appear for almost every family in the same bins: they follow which contracts were running, not provider health.
6. **One day, one network.** Studionet only; nothing here is about Bradbury or Clarke.

**Changes after registration (both disclosed, neither changes C1 to C3):** (a) a bin with no seats can no longer be flagged (the CUSUM carries its value across empty bins; without the rule, the router timeout panel showed the empty midday hours "in alarm"); the primary stream's result was identical before and after (10 of 13, 23 of 500). (b) Family and gateway labels are filled in from each validator's configuration for the weather map and the per-cluster breakdowns.

## Use it

```bash
pip install -r requirements.txt
python -m glweather now            # refresh studionet receipts (read-only), analyse, rebuild the dashboard
python -m glweather refresh --address 0xYourContract   # add your own contract's transactions
python -m glweather status         # direct status-page fetch, where your network allows it
python3 reproduce.py               # every number in this README, then verify, leak scan, manifest, tests
```

`refresh` makes one `sim_getAllValidators` call and one `sim_getTransactionsForAddress` call per address (each returns full transactions with every consensus round), spaces requests at least 2.5 s apart, sends the User-Agent `glkit-glweather/0.1`, and stops at 40 requests. It appends; it never rewrites stored receipts.

**Heartbeat (optional).** [`contracts/glweather_heartbeat.py`](contracts/glweather_heartbeat.py) asks every seat the same fixed one-word question with strict equality, so its receipts measure providers and gateways under a constant workload, free of the contract mix that drives dissent. `python -m glweather heartbeat --beats 23 --every 3600` sends one per hour; the hard cap is 24 transactions including the deploy. Deployed at [`0xF777B11F3C2D177d53DcC4913dd4bDDd4BEEc2c1`](https://explorer-studio.genlayer.com/address/0xF777B11F3C2D177d53DcC4913dd4bDDd4BEEc2c1); 4 transactions sent (deploy + 3 beats, all MAJORITY_AGREE, answer "YES"). The throw-away key is kept under role `glweather` in `~/.config/glkit/keys.json`, written only under `keys.json.lock`, never printed.

## Verification

| Check | Result |
|---|---|
| [`verify.py`](verify.py): pandas + statsmodels + own detector and permutation code, imports nothing from `glweather/` | 18 of 18 PASS ([`data/verify_report.json`](data/verify_report.json)) |
| Atlas's own `verify.py`, re-reading raw receipts from git objects at commit `8fded9a`, run from a scratch copy | 142 of 142 PASS, including the router and claude-sonnet rows ([`data/atlas_verify_crosscheck.json`](data/atlas_verify_crosscheck.json)) |
| Fresh raw studionet receipts (815 transactions, [`data/studionet/`](data/studionet/)) re-read with a separate parser | votes identical on all 4,684 seats shared with the atlas |
| Status histories read twice by different routes | OpenAI, Anthropic, Google: yes; Mistral, DeepSeek: once only |
| Leak scan (every key value in the shared key file, plus authorship wording) | clean ([`data/leak_scan.json`](data/leak_scan.json)) |
| `pytest` | 13 passed |

## Files

| Path | What |
|---|---|
| `glweather/ingest.py` | atlas loader; studionet receipt decoder (`eth_getTransactionByHash` / `sim_getTransactionsForAddress` shape) |
| `glweather/detect.py` | CUSUM, scan, permutation calibration |
| `glweather/incidents.py` | status-page fetch and normalisation |
| `glweather/analyze.py` | pre-registered analysis, controls, weather streams |
| `glweather/live.py` | read-only refresh; heartbeat sender |
| `glweather/dashboard.py` | builds `dashboard/index.html` |
| `glweather/crosscheck.py` | runs the atlas verifier from a scratch copy |
| `glweather/release.py` | leak scan, manifest |
| `data/` | prereg, status extracts, summary, weather series, verifier reports, studionet receipts |
