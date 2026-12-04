# Proof of independent execution: can anyone tell, from receipts alone, whether a GenLayer validator really redid the work?

**The question only this study answers: GenLayer's Optimistic Democracy assumes every validator re-runs the leader's non-deterministic step (a web fetch, an LLM call). A validator that skips the work and votes "agree" looks exactly like an honest one in normal traffic. Can a contract make skipped work visible? Yes, with a *blind web canary*: a contract whose leader function, on a secret half of transactions, proposes a decoy value instead of a digest of the fetched page. Which transactions are canaries depends on the page bytes, so only a validator that actually fetched the page can tell. On GenLayer studionet, 20 of 20 validators (12 model families) caught 358 of 358 canary seats [98.9–100%] and passed 95 of 95 control seats [96.1–100%], over 90 probe transactions. Every one of the 453 voting seats also printed a correct proof-of-fetch witness, and all 222 seats in the LLM arm carry a model bill. No validator was run maliciously. Instead I replayed copy-the-leader voting offline on the same 453 real seats, through the same detector. It flagged 20 of 20 lazy validators. The same detector flagged 0 of 20 on the real (honest) votes. One canary seat is enough to catch an always-agree validator at a 1% false-flag budget (2 seats under a more conservative bound). On Bradbury's seat rates that is about 53–84 canaries per detection window for the median outside validator. A canary costs 4× a control's fee at default rotations, and 1× with `consensus_max_rotations=0` (3 + 3 transactions).**

Date: 4 December 2026 (UTC). Author: 3books / ForeignRiches Capital, Clarke validator operator. Network: GenLayer studionet (`https://studio.genlayer.com/api`). Contract: [`contracts/independence_canary.py`](contracts/independence_canary.py) (passes `genvm-lint`). Code: [`iex/`](iex/). Tests: [`tests/`](tests/) (48, offline). Every number is in [`data/summary.json`](data/summary.json). Each one is re-derived from the raw receipts by [`verify.py`](verify.py), which shares no code with `iex/` (69 checks, all agree, saved in [`data/crosscheck.json`](data/crosscheck.json)). One command rebuilds everything: `python reproduce.py`.

## Key numbers

| | Result | `data/summary.json` field | Kind |
|---|---|---|---|
| Studionet transactions (1 deploy + 90 probes; cap 100) | 91, 0 errors, 0 re-sends | `transactions.sent_total`, `transactions.probes` | measured |
| **Honest canary seats caught** (voted disagree on a decoy) | **358 / 358** [98.9–100%] | `honest.canary_caught` | measured, live |
| **Honest control seats passed** (voted agree on the true digest) | **95 / 95** [96.1–100%] | `honest.control_passed` | measured, live |
| ...by arm: web only / web + LLM / web, no rotation | 175/175 and 44/44 · 177/177 and 45/45 · 6/6 and 6/6 | `honest.by_arm` | measured, live |
| Canary transactions rejected / control transactions accepted | 45 / 45 · 45 / 45 | `tx_level.canary_rejected`, `tx_level.control_accepted` | measured, live |
| Validators / model families that caught every canary they sat | 20 of 20 · 12 of 12 | `validators_all_canaries_caught`, `families_all_canaries_caught` | measured, live |
| Voting seats that printed the correct proof-of-fetch witness | 453 / 453 [99.2–100%]; leaders that printed one: 0 of 216 | `evidence.witness_correct`, `leaders.printed_witness` | measured, live (Studio receipts) |
| LLM-arm seats with a model bill / that copied the access code | 222 / 222 · 222 / 222 | `evidence.webllm_seats_with_bill`, `evidence.webllm_copy_ok` | measured, live |
| Upper 95% bound on the honest canary miss rate: per seat / per transaction | 0.83% / 6.44% | `honest.canary_miss_upper95`, `lazy_conservative.honest_rate_used_m0` | measured |
| **Copy-the-leader (always agree) validators flagged**, vote detector | **20 of 20** | `lazy.flagged_expected.always_agree.votes` | simulated on real seats |
| Same detector on the real votes (the null) | **0 of 20** | `lazy.flagged_expected.honest.votes` | measured |
| Validators skipping 50% / 25% / 10% of the work, expected number flagged | 19.9 / 17.3 / 6.4 of 20 | `lazy.flagged_expected.skip_*` | simulated |
| Canary seats needed for 95% power, always-agree / skip half | 1 / 8 (conservative: 2 / 12) | `lazy.seats_for_95pct`, `lazy_conservative.seats_for_95pct` | model on measured rate |
| Bradbury canaries per window for 95% power, median outside validator, always-agree | 53 (conservative: 84) | `lazy.bradbury_canaries_needed_95pct`, `lazy_conservative…` | model; seat rate cited |
| Fee of a canary vs a control: default rotations / `consensus_max_rotations=0` | 4.0× / 1.0× | `tx_level.fee_ratio_canary_to_control|*` | measured (n = 21+21 per arm; 3+3) |
| Blindness: leader time, canary vs control (round 0) | 627 vs 631 ms median, rank-sum p = 0.95 | `blindness` | measured |

Brackets are 95% Wilson intervals. "Conservative" bounds the honest miss rate by transactions (0 of 45 canary transactions had any agreeing seat) instead of seats, because seats of one transaction are not independent.

## In plain language

A GenLayer transaction that fetches a web page is handled by a leader, which fetches the page and proposes a result. Other validators are supposed to fetch it again and vote. A lazy validator could skip the fetch and vote "agree". In normal traffic, its vote is the same as an honest one, so nobody can tell. [mechanism-abm](../mechanism-abm/) showed that nothing in Bradbury's payouts rewards doing the work.

This study builds a contract that makes skipped work visible. Each transaction names a page (a file of this repository at a pinned commit, so its bytes can never change) and a fresh random *nonce*. From the page bytes and the nonce, the contract computes a digest. It also computes one hidden bit, and that bit decides whether the transaction is a **canary**. On a canary, the leader function proposes a *decoy* (another random-looking hash) instead of the digest. An honest validator fetches the page, sees that the leader's value is wrong, and votes **disagree**. A copy-the-leader validator votes **agree** and is caught. Because the canary bit depends on the page bytes, a validator cannot tell a canary from a control without doing the very work it wants to skip. **Controls** (no decoy) check the other side: honest validators must agree there.

No one has to run a malicious leader. The contract makes the honest leader propose the decoy, and the sender, who knows the page, picks which nonces are canaries. Anyone can recheck the label later from the public page.

## How this differs from existing kit work

I listed `research/`, `tools/` and `integrations/` and searched every README for *lazy, free-ride, copy the leader, re-execute, canary, independence*.

| Study | What it covers | Overlap with this study |
|---|---|---|
| [canary-transactions](../canary-transactions/) | A **specification and binomial model** of canaries ("the leader's result was made wrong on purpose") on Bradbury seat counts. No canary was run, and the honest miss rate is unmeasured | **Closest. Same idea, different stage.** This study (1) builds a canary that needs **no wrong leader**: the contract's own leader function proposes the decoy; (2) makes canaries **blind to anyone who skips the fetch**; (3) **runs it live** and measures the honest miss rate it left open (0 of 358 seats, bound 0.83%); (4) feeds its own Bradbury seat probabilities (cited, not recomputed) into the power numbers. Its detector needs 3 misses and a 50% miss rate; mine uses a count threshold set by the measured honest rate, so its numbers and mine are not directly comparable |
| [mechanism-abm](../mechanism-abm/) | Incentive model: lazy copying is profitable at about zero break-even; canary rounds help most | None on method. This study measures whether such canaries can be built and detected; it does not model incentives |
| [vote-independence](../vote-independence/) | Whether **votes** are correlated across 133,000 Bradbury votes | Different meaning of "independent": that study asks whether validators *err together*. This one asks whether each validator *did its own work*. Correlated votes cannot reveal copying when everyone agrees, which is why a canary is needed |
| [reveal-timing](../reveal-timing/) | Commit-reveal order and who can see what before voting | None. Commit-reveal stops a validator from copying *other validators'* votes, but not from copying the *leader's* proposal, which every validator receives. That gap is what this study measures |
| [proof-of-model](../proof-of-model/) | Whether a validator runs the **model** it claims, from output fingerprints | Complementary: identity of the model vs whether any work was done. This study reuses its caution that configured model labels may hide router fallbacks |
| [speed-vs-dissent](../speed-vs-dissent/), [studio-validators](../studio-validators/) | Timing and Studio's early cancellation of slow seats | Used as context: 411 of 864 validator seats here were idle (cancelled after quorum), so they were never tested |
| [glshield](../../integrations/glshield/), [comparator-greyboxing](../comparator-greyboxing/) (`cmpguard`) | Prompt-injection and comparator hardening | Not reused, on purpose: no untrusted text reaches a model or a comparator here. The model only sees a code the contract generated, and the vote is a strict equality in code |

**Verdict:** new. The closest work, canary-transactions, is a model with no live data. This study is the first live, blind canary in the kit, and the first measurement of the honest miss rate that study needs.

## Method

**Contract** ([`contracts/independence_canary.py`](contracts/independence_canary.py)): one write method, `probe(mode, url, nonce, rate)`. With `H(tag) = SHA-256(tag | nonce | page bytes)`:

| Value | Who computes it | Role |
|---|---|---|
| `digest = H("iex/digest")[:32]` | leader and validators | what an honest leader proposes |
| `canary = H("iex/canary")[0] < rate` | leader (and the sender, offline) | `rate = 128` of 256: half the probes |
| `decoy = H("iex/decoy")[:32]` | leader, on canaries only | proposed instead of the digest |
| `witness = H("iex/witness")[:16]` | validators only, printed to stdout | proof of fetch in the receipt; not in the leader's output, so it cannot be copied from it |
| `code = H("iex/code")` as `XXXX-XXXX` | arm `webllm`: each validator asks its own model to copy it | puts a model call (and a model bill) into every validator's run |

The validator function fetches the page itself, recomputes the digest and votes `agree` only if it equals the leader's value (and, in `webllm`, only if its model copied the code exactly). It uses `gl.vm.run_nondet_unsafe` with this custom validator. Nothing but a counter is stored.

**Pages.** 12 small files (1.0–2.9 KB, MIT) of this repository at commit `8fded9a3`, served by `raw.githubusercontent.com` (content-addressed). They are shipped in [`data/pages/`](data/pages/) with hashes in [`data/pages.json`](data/pages.json) and checked against the git blobs (`tests/test_pages.py`).

**Arms.** `web` (fetch + digest) and `webllm` (fetch + digest + a model copies the code): 21 canaries and 21 controls each. Then `web-r0`: 3 canaries and 3 controls sent with `consensus_max_rotations=0`, to measure the cost of a canary that is not retried. The first two jobs (one canary, one control) were the pilot. They confirmed that Studio keeps validator stdout before the rest was sent, and they are included in the results. Jobs were shuffled with seed `20261204` and sent over 3 lanes from one throw-away account.

**Seats.** Every round of every transaction is read from `consensus_history`. That gives 216 leader seats and 864 validator seats: 453 voted, 411 were idle (cancelled by Studio after quorum) and 0 timed out. A seat's model comes from its LLM bill (`execution_stats.llm.tokens`) when there is one (all 222 `webllm` seats), otherwise from its configured primary model (231 `web` seats). Validators appear only as pseudonyms V01–V20.

**Detector** (`iex/lazy.py`). Validator *v* is flagged if its agreements on canaries reach *t_c*, or its disagreements on controls reach *t_d*. Each threshold is the smallest count that an honest validator reaches with probability ≤ 0.5% (α = 1% split over the two rules). The honest rates are the exact 95% upper bounds measured on all *other* validators' seats (leave-one-out). A second detector, available only where stdout is kept, counts seats without the correct witness at α = 1%.

**Lazy simulation (offline).** I could not and did not run a malicious validator. For each of the 20 real validators, the simulation keeps its real seats (same transactions, same labels) and replaces its behaviour by one of these strategies: always agree (copy the leader), skip the work with probability *q* = 0.5, 0.25 or 0.1 and agree, always disagree, or a coin flip. It then runs the same detector. Skipped seats carry no witness and no bill. Random strategies use 2,000 seeded Monte Carlo runs; `verify.py` recomputes them exactly by binomial convolution.

**Bradbury projection.** This uses the probability that a validator holds a scored seat on a given canary: 5.55% for the median outside validator and 2.93% for the least-seated tabled validator, cited from [canary-transactions](../canary-transactions/) (`data/summary.json`, `traffic.profiles_p_scored_seat_per_canary`). The number of canaries needed is the smallest *N* for which P(flag) ≥ 95%, with the threshold adapting to the number of seats drawn.

## Results

**Honest validators pass, on both sides.** Every one of the 20 validators that voted caught every canary it sat (10 to 29 canary seats each) and passed every control (1 to 11 control seats each). Every one of the 12 model families did the same ([`data/by_validator.csv`](data/by_validator.csv), [`data/by_family.csv`](data/by_family.csv)). At default settings every canary transaction went through 4 rounds (3 rotations), each round's leader proposed the decoy, and the transaction ended `MAJORITY_DISAGREE`; with `consensus_max_rotations=0` it ended after one round. Controls were accepted in one round. All 216 leader proposals were exactly the expected digest or decoy, and all 216 leaders fetched the page.

**Positive evidence of work in Studio receipts.** All 453 voting seats printed the correct witness, and none printed a wrong one. None of the 411 idle seats and none of the 216 leaders printed one. All 222 `webllm` voting seats carry a model bill, and none of the 231 `web` seats do (the null: no LLM call, no bill). Voting seats took 319 ms to 20.3 s (median 0.7 s for `web`, 2.7 s for `webllm`).

**A copy-the-leader validator is caught.** With honest canary misses bounded at 0.83% per seat, the vote threshold is 1 agreement: one canary seat catches an always-agree validator. All 20 simulated always-agree twins were flagged, and so were 18 of 20 always-disagree twins (the two that were not had only 1 control seat each, too few for the control rule). Partial laziness is harder to catch: skipping half the work is caught with 95% power after 8 canary seats; skipping a tenth is not caught at 95% within 60 seats.

**Blindness held where I could test it.** Round-0 leader time did not differ between canaries and controls (627 vs 631 ms, p = 0.95). Proposal length was 32 hex characters in both, and hex digits were distributed alike (χ² p = 0.17). So nothing in a receipt that a non-fetching validator could see separated the two labels.

## Claims (thresholds fixed before the main run; see the note below)

| # | Claim, as a measurement | Check (command / test) | Pass threshold | Observed |
|---|---|---|---|---|
| C1 | Honest validators disagree on canary seats | `verify.py` "honest canary seats caught" | ≥ 95% of voting canary seats | 358/358 (100%) **pass** |
| C2 | Honest validators agree on control seats | `verify.py` "honest control seats passed" | ≥ 95% of voting control seats | 95/95 (100%) **pass** |
| C3 | Leaders propose exactly the digest (control) or decoy (canary) | `verify.py` "leader proposals as designed" | 100% | 216/216 **pass** |
| C4 | Validators' receipts carry a witness that needs the page; leaders' do not | `verify.py` witness checks | ≥ 95% of voting seats; 0 leaders | 453/453; 0 **pass** |
| C5 | Copy-the-leader voting is flagged by the vote detector at α = 1% | `verify.py` "lazy always_agree flagged" (exact) | ≥ 90% of validators with ≥ 1 canary seat | 20/20 **pass** |
| C6 | The same detector does not flag the real votes | `verify.py` "lazy honest flagged" | 0 validators | 0/20 **pass** |
| C7 | A non-fetching validator cannot tell canaries from controls by leader timing | `data/summary.json` `blindness.leader_round0_ms_ranksum_p` | p > 0.05 | 0.95 **pass** |
| C8 | Every number in this README is re-derived from raw data by code sharing nothing with the producer | `python reproduce.py` (runs `verify.py --write`) | all checks agree | 69/69 **pass** |

*Note on pre-registration.* The contract, labels, α = 1% and the thresholds in C1–C6 were fixed in code before the main run. The 2-transaction pilot and part of the main run had been seen when `iex/analyze.py` and `iex/lazy.py` were written. This table was written after the run. It is not a formal pre-registration.

## Independent cross-check

Every headline number is computed three ways from separate code paths:

1. **Producer:** [`iex/analyze.py`](iex/analyze.py) reads the raw receipts with genlayer-py's calldata decoder, uses `iex/canary.py` for the hashes and runs Monte Carlo for partial laziness.
2. **Verifier:** [`verify.py`](verify.py) was written separately and imports nothing from `iex/` or genlayer. It has its own calldata decoder, its own SHA-256 path and its own binomial code, and it computes the lazy detection rates **exactly** instead of by Monte Carlo.
3. **Live poll records:** [`data/live/run.json`](data/live/run.json) holds the outcome and votes the runner recorded while polling. `verify.py` checks them against the raw receipts.

| Number | Producer | Verifier | Agree |
|---|---|---|---|
| Canary seats caught | 358/358 | 358/358 | yes |
| Control seats passed | 95/95 | 95/95 | yes |
| Leader proposals as designed | 216/216 | 216/216 | yes |
| Witness correct | 453 | 453 | yes |
| Always-agree flagged (votes / witness) | 20 / 20 | 20.000 / 20.000 (exact) | yes |
| Skip-50% / 25% / 10% flagged, votes | 19.931 / 17.271 / 6.360 (Monte Carlo) | 19.946 / 17.241 / 6.413 (exact) | yes (within 1%) |
| Seats for 95% power, q = 1 / 0.5 | 1 / 8 | 1 / 8 | yes |
| Bradbury canaries, median outside validator, q = 1 (seat / conservative bound) | 53 / 84 | 53 / 84 | yes |
| Votes recorded, run.json vs raw | 453 | 453 | yes |

All 69 checks with both values are listed in [`data/crosscheck.json`](data/crosscheck.json).

## Uncertainty budget

| Headline | n | Interval / spread | Sources of error |
|---|---|---|---|
| Canary catch rate | 358 seats, 45 tx, 20 validators | 98.9–100% (Wilson); per-seat miss ≤ 0.83%, per-tx ≤ 6.44% (exact upper 95%); identical across arms (175/175, 177/177, 6/6) | **Seats are clustered**: the same page, the same decoy, and often the same validator across 4 rounds. The per-transaction bound is the safe one. Small n per validator (10–29 canary seats). One day, one network |
| Control pass rate | 95 seats, 45 tx | 96.1–100%; false disagree ≤ 3.1% | Few control seats per validator (1–11), because controls finish in one round and Studio cancels the slower seats. LLM nondeterminism is present only in `webllm` (copy task, 222/222 correct) |
| Witness and bill evidence | 453 / 222 seats | 99.2–100% / 98.3–100% | **Studio-specific**: stdout and token bills are written by the node itself. A public chain may not publish them, and a dishonest node could forge a bill (but not the witness without the page) |
| Lazy detection | 20 simulated validators | always-agree: 20/20 under both bounds; partial laziness depends on q (curve in `data/lazy_sim.json`) | Simulated, not observed. Thresholds depend on the honest-rate bound; with the conservative bound the seats needed rise from 1 to 2 (always-agree) and from 8 to 12 (skip half) |
| Bradbury canaries needed | model | 53–84 (median outside), 101–161 (least-seated), q = 1 | Seat probabilities cited from another study and assumed constant. Honest miss rate measured on studionet, not Bradbury (other operators, networks and page hosts may fail more often) |
| Fee ratio | 21+21 per arm, 3+3 at zero rotations | 4.0× in every canary (all took 4 rounds); 1.0× at zero rotations | Studionet fee settings (flat per round); n = 3+3 for the zero-rotation arm |
| No reruns | one run | — | Network flakiness did not show up (0 send errors, 0 timeouts, 0 failed fetches). The study was not repeated on another day |

## Null and control runs

| Control | Expected | Observed |
|---|---|---|
| Control transactions (no decoy): honest validators must **not** disagree | 0 disagreements | 0 of 95 seats; 45 of 45 accepted |
| The detector run on real (honest) votes | 0 flags | 0 of 20 (votes), 0 of 20 (witness) |
| Model bills in the `web` arm, which makes no LLM call | none | 0 of 231 seats |
| Witness printed by leaders or by idle (cancelled) seats | none | 0 of 216 leaders, 0 of 411 idle seats |
| Leader-side differences between canaries and controls that a lazy validator could exploit | none | time p = 0.95; length 32 vs 32; hex digits χ² p = 0.17 |

## Limitations and strongest counter-argument

**The strongest counter-argument a GenLayer engineer would make:** *"Every studionet validator is GenLayer's own honest test node, so you have only shown that honest nodes pass. The catch is simulated. And a real lazy validator would recognise your probe contract by its code, do the work for probes, and skip it everywhere else."*

**My answer.** That is right on all three counts, and this study does not claim more.
- The live result is the **honest side** of the test: a canary exists that honest validators pass at ~100%, with a measured miss bound that the earlier canary model lacked.
- The detection side is simulated. But it is a mechanical consequence: a validator that votes without fetching cannot know the label, so it must agree with the decoy. That is exactly what the simulation replays on real seats.
- The third point is the real limit. Blindness here holds **between canaries and controls of the same probe contract**, not between probes and organic traffic. Closing that gap needs the canary path inside widely used contract code or libraries, so that a validator cannot single out probes. That is a protocol and ecosystem design question, and it is not tested here.

Other limits:
- **Pages are static.** A validator that cached the 12 pages could compute everything without fetching per transaction. The canary proves it *holds the page bytes*, not that it fetched them just now. A real deployment would need a large or rotating page set.
- **Votes are the only channel that is sure to exist on a public chain.** The witness and the model bill are Studio receipt fields written by the node. The bill can be forged; the witness cannot be forged without the page.
- **Canaries cost rounds.** At default settings each canary used 4 rounds and ended rejected (4× the fee). `consensus_max_rotations=0` brought that to 1×, but the setting is visible in the transaction, so controls must use the same setting or it labels the canaries.
- **Idle seats are untested.** Studio cancelled 411 of 864 validator seats after quorum, so per-validator seat counts are uneven.
- **Model labels** for the 231 `web`-arm seats are configured, not billed. [proof-of-model](../proof-of-model/) found that configured labels can hide router fallbacks.
- **The honest-rate bound is shared.** Many lazy validators in one pool would raise the bound used for everyone and weaken the detector (`tests/test_lazy.py` shows the effect). A deployment should fix the honest rate from a calibration run.
- **No vulnerability found.** No `PRIVATE-NOTES.md` was needed.

## Reproduce

```bash
cd research/independent-execution
python reproduce.py        # offline: raw-data hash check, analysis, independent verifier, manifest, 48 tests
./run_all.sh               # the same
# live (sends transactions; genlayer-py 0.19.x, e.g. /tmp/glv; capped at 100, never re-sends a saved hash):
/tmp/glv/bin/python -m iex.live plan
/tmp/glv/bin/python -m iex.live deploy && /tmp/glv/bin/python -m iex.live run 3
```

The throw-away key lives outside the repository (`~/.config/glkit/keys.json`, role `iexcanary`). It is written only while holding an exclusive lock on `keys.json.lock` and is never printed. `tests/test_leak_scan.py` checks that no key material is in this folder. All requests are limited to 25 per minute and carry the User-Agent `clarke-validator-kit-research/1.0 (independent-execution)`. The raw data is in [`data/live/`](data/live/), with hashes in `data/live/SHA256SUMS`. Every file's lineage is in [`MANIFEST.json`](MANIFEST.json).

## Verified vs not

| Claim | Status |
|---|---|
| Honest catch and pass rates, leader proposals, witness and bill counts, per-validator and per-family tables | **Verified**: `verify.py` re-derives them from the raw receipts and the pages (69 checks, PASS) |
| Lazy-detection rates | **Verified as arithmetic**: exact recomputation matches the Monte Carlo. **Not verified on a real lazy validator**: none was run |
| Contract behaviour (decoy on canaries, disagreement on mismatched page, LLM check, failed fetch) | **Verified offline** in GenVM v0.2.16 direct mode (`tests/test_contract.py`, `tests/test_canary.py`) |
| Off-chain hashes equal the contract's | **Verified** (`tests/test_canary.py`) |
| Pages are the pinned git blobs | **Verified** (`tests/test_pages.py`) |
| Bradbury canary counts | **Model**: the seat probabilities are cited, not re-measured, and the honest rate comes from studionet |
| Canaries are indistinguishable from organic traffic | **Not verified, and not true for this probe contract** (see the counter-argument above) |
| Witness and bill channels exist on Bradbury or mainnet | **Not verified** |

## Files

| Path | What |
|---|---|
| `contracts/independence_canary.py` | The canary contract (GenVM SDK header, `genvm-lint` clean) |
| `iex/canary.py`, `iex/pages.py` | Off-chain canary arithmetic; the pinned pages |
| `iex/live.py` | Resumable, rate-limited, budget-capped studionet runner |
| `iex/analyze.py`, `iex/lazy.py`, `iex/stats.py` | Seats, tables, lazy simulation, statistics (producer) |
| `verify.py` | Independent verifier (no shared code); writes `data/crosscheck.json` |
| `reproduce.py`, `run_all.sh` | One-command rebuild |
| `data/live/transactions.jsonl.gz`, `data/live/run.json`, `data/live/SHA256SUMS` | Raw receipts, runner records, raw hashes |
| `data/pages/`, `data/pages.json` | The canary pages and their hashes |
| `data/seats.csv`, `data/transactions.csv`, `data/by_validator.csv`, `data/by_family.csv`, `data/lazy_sim.json`, `data/summary.json` | Outputs |
| `MANIFEST.json` | SHA-256, producer and inputs of every data file |
| `tests/` | 48 offline tests |

Part of [clarke-validator-kit](../../README.md) · 3books / ForeignRiches Capital.
