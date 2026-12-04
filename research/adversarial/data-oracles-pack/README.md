# Adversarial test pack: the data-oracle integrations (glgov, glrwa, glsports, glevidence)

**30 attacks on the four integrations that read outside data: 16 findings (4 high), 12 fixed, 1 partly fixed, 3 left as documented advice.**

**Targets:** `integrations/glgov` (official statistics), `integrations/glrwa` (reserve attestations), `integrations/glsports` (sports results), `integrations/glevidence` (web evidence snapshots), copied unchanged into `targets/` from the kit at the commits in `TARGETS.md`.
**Runs:** real GenVM v0.2.16 Python SDK in-process (`genlayer-test` direct mode). The web is mocked with the integrations' **own captured agency, issuer and league answers** (edited per attack) and the model is mocked. Then 24 studionet transactions confirm the important cases against the real sources.

These are hardening notes on integrations that already handle a lot well: every one refuses floats, keeps "unknown" apart from "no", and compares readings with strict equality. The weaknesses below sit in the gaps between those rules, and each comes with a small patch.

```
pip install -r requirements-dev.txt
./run_all.sh            # patches, 60 attack runs (30 x original/patched), own suites, MANIFEST, tests, verify.py
python verify.py        # independent re-derivation of every number in this README -> results/verify.txt
```

| Number | Value |
|---|---|
| Attacks (each run on the original and on the patched code) | 30: glgov 8, glrwa 9, glsports 6, glevidence 7 |
| Defences that hold | 11 |
| Findings | 16: 4 high, 6 medium, 6 low |
| Fixed in `patches/` (re-tested: the same attack fails on the patched code) | 12 |
| Partly fixed | 1 |
| Not patched | 3 (advice only) |
| The integrations' own suites on the patched code | 619 of 621 pass (glgov 220, glrwa 136, glsports 207, glevidence 56); the 2 glrwa failures are the fix itself (see F-R1) |
| `genvm-lint check` on the four patched contracts | exit 0 |
| Studionet | 24 studionet transactions, 22 decided `MAJORITY_AGREE` (2 `MAJORITY_DISAGREE`, explained below) |

## How this differs from existing kit work

* **`../termswatch-domainproof` and `../recallwatch`** attack contracts where a **model reads a page** (prompt injection, excerpt starvation, quote checks). The four targets here mostly have **no model in the loop**: glgov, glrwa and glsports agree on a typed reading by strict equality. So the attacks are about the *data itself*: revised and re-issued figures, half-updated pages, wrong event ids, a caller-chosen time window, a status that freezes. Same method (each attack run against the original and the patched copy, a fix-proof per finding, the upstream suite re-run on the patch); different threat surface.
  *Material overlap:* E4 (a decisive sentence pushed out of what the model sees) is the same idea as TW7 (excerpt starvation), here through glshield's 12,000-character cut rather than a cue budget. E7 (hidden and visible injection) repeats TW2/TW3 and glshield's own tests and **holds**; it is kept only because glevidence pipes evidence into glshield and the brief asked for injection coverage. R9 (a status that outlives its source) is the same family as RecallWatch D1 and TermsWatch TW8.
* **`../genvm-sandbox`** probes the GenVM web sandbox (redirects, ports, private hosts). Not repeated here.
* **`tools/glmorph`** is metamorphic testing of LLM-judging contracts (equivalent rephrasings should not flip a verdict). None of its subjects reads outside data; no overlap.
* **The integrations' own tests** already cover a lot, and this pack does not re-count it: lying leaders under strict equality (glgov `test_validator_seeing_another_number_rejects`, glevidence `test_lying_leader_is_rejected`), malformed payloads, scale factors, consistency gates, rolling windows, postponed games. Four attacks here (G7, R4, S5, E2) overlap those tests directly; they are listed as **holds, overlap** and kept only so every threat class has a row per integration. What is new is everything that needs a **second step or a second actor** (record then settle; refresh "ok" then refresh a broken page; a stranger choosing the time window) or **real history replayed** (G1).

## Method

* `attacks/harness.py` loads each library as a module (pure parser attacks) or deploys the built contract in direct mode. `attacks/catalogue.py` holds what each attack tries and what safe behaviour looks like; **outcomes are not written there**. Each test records what it observed (`results/raw/observations.jsonl`, 60 lines) and asserts it against the catalogue, so a finding that stops reproducing, or a fix that stops working, fails the run.
* Web answers are the integrations' captured real answers (`integrations/*/tests/captured.json`, `tests/fixtures/`), hashed in `MANIFEST.json` under `external_inputs`. Edits are made in code, per attack, so the diff from the real answer is visible in the test.
* "Lying leader" uses direct mode's `run_validator()`: the leader runs on one answer, the validator function is replayed on another.
* `patches/make_patched.py` applies exact, asserted text replacements to the libraries and example contracts, builds the contracts the way each integration's `build.py` does (checked: it rebuilds the four original contracts byte for byte), and writes one diff per integration.

## Results

### glgov (official statistics)

| # | Attack | Result |
|---|---|---|
| G1 | ECB "first release" on the ECB's **own HICP history** (48 months captured by glgov, `ecb_hicp_anr_hist`), each month replayed as a single-period answer | **Finding (medium).** In 7 of 48 months the earliest version the ECB still holds is a bulk re-issue that also carries a later month (2022-06, 2024-06, 2024-07, 2024-12, 2025-03, 2025-05) or is dated after the next month's (2023-07); glgov labels all 7 as the first release (`first_published` up to 80 days after the period). **Live:** June 2024 HICP read on studionet as `first_e6` 2.5% "first published 2024-09-18" |
| G2 | Synthetic: the real Jan 2024 unemployment answer (only the 23 Jan 2026 re-load is held) replayed for a month 84 days earlier | **Finding (medium, same weakness as G1).** Accepted as first. *Live, the premise did not hold for Oct/Nov 2025:* the ECB holds those months only from 2026-03-04 and 2026-10-30, which glgov already refuses |
| G3 | Statistics Canada value whose release time is 90 days after the period | **Finding (medium).** Returned as `first_e6`; one release time cannot tell a first release from a re-release inside the 120-day window |
| G4 | A stranger calls `record()` while BLS payrolls for October 2026 are still preliminary (`P`); later the final figure is out | **Finding (high).** `record()` stores the preliminary reading, settle never re-reads it, so the trigger can **never** settle; the deposit only goes back after `void_after`. A payer can use this to walk away from a clause. **Live:** the original contract stored the `P` reading (`reading()` returns it); the patched one did not |
| G5 | The same BLS clause settled before vs after a seasonal revision | **Finding (low, not patched).** `yes` before, `no` after: BLS keeps no history and `as_of` is not used, so whoever settles first picks. Already stated in glgov's README ("as published when first read on chain") |
| G6 | BLS value `-` with **no** footnote code | **Finding (low).** Read as the agency stating "unavailable": the clause voids |
| G7 | Leader 10.6%, validator 10.7% (Oct 2022 HICP) | **Holds** (overlap: glgov's own test) |
| G8 | World Bank database update between the leader's and the validator's fetch, same value | **Holds.** Validator rejects (`lastupdated` differs): a revert, never a wrong value |

### glrwa (reserve attestations)

| # | Attack | Result |
|---|---|---|
| R1 | Hashnote USYC: a refresh reads `ok`, then a round whose balance is 5% below supply x price | **Finding (high).** The consistency gate turns the shortfall into "unknown", refresh reverts, and the covenant keeps saying `ok`: `is_healthy` stays **true** |
| R2 | Superstate USTB: same with AUM 3% below shares x NAV | **Finding (high, same weakness).** `is_healthy` stays true |
| R3 | Tether half-update: the new quarter's date and report link go up, the figures are still last quarter's | **Finding (medium).** Every arithmetic check passes (old figures are self-consistent) and the covenant records a 31 Dec 2026 report with the 30 Sep figures |
| R4 | Tether mid-edit: one category changed before the total | **Holds** (overlap: glrwa's own gate tests) |
| R5 | TrueUSD reserves below tokens | **Holds.** `under_collateralised` (9,706 bps) |
| R6 | TrueUSD feed frozen 40 days, `max_age_days` 30 | **Holds.** `stale` |
| R7 | Tether page switches every figure to millions | **Finding (low, not patched).** Accepted; coverage unchanged (10,434 bps) but every amount is 10^6 too small |
| R8 | Body over 2 MB; JSON nested 100,000 deep | **Holds.** Unknown for Tether, Hashnote and TrueUSD |
| R9 | 200 days behind a bot wall after an `ok` | **Finding (low, not patched).** `is_healthy` true, `is_healthy_within(..., 7)` false. Documented in glrwa (consumers should use `is_healthy_within`); a view has no clock |

### glsports (sports results)

| # | Attack | Result |
|---|---|---|
| S1 | `record_result()` for the 2024 Belgian GP with a made-up `starts_at` of 2000-01-01, 3 h after the race, while both sources still show Russell (63) first | **Finding (high).** The 96-hour protest window is measured from the caller's `starts_at`, so the pre-disqualification result is read and **cached forever**; every pool on that event then settles on car 63 |
| S2 | A bonus pool created with `starts_at` a week early, settled 3 h after the race | **Finding (high, same weakness).** Pays the bonus on car 63 |
| S3 | World Cup final with a TheSportsDB id that names another 3-3 penalties match | **Finding (medium).** Team names are not compared, so the "second source" corroborates a different match |
| S4 | TheSportsDB still says "not started" when ESPN says final | **Holds.** `disputed`, nothing stored |
| S5 | Leader 4-2 on penalties, validator 4-3 | **Holds** (overlap: glsports' disagreement tests) |
| S6 | Score `"3.0"`; ESPN body over 1 MB | **Holds.** Unknown |

### glevidence (web evidence)

| # | Attack | Result |
|---|---|---|
| E1 | `judge()` with level `digits`: the leader's snapshot says 21.4 C, every validator's page says 11.4 C | **Finding (high).** Validators agree (digits are masked), the model judges the leader's numbers: YES to "above 15 C". glevidence's README says `digits` is weaker; `judge()` still accepts it |
| E2 | Same lie with level `exact` | **Holds** (overlap: `test_lying_leader_is_rejected`) |
| E3 | API answers 200 with an error body; a keep-profile finds none of its paths | **Finding (medium).** Evidence `{}` (2 bytes) is stored as `ok` and judged. **Live** on Open-Meteo with a missing keep path: status `OK`, snapshot `{}`, answer NO |
| E4 | Decisive sentence after 9,400 characters of filler on a 15,371-character page | **Finding (medium).** glshield shows the model the first 9,000 and last 2,960 characters only; the record says `truncated: false` and the verdict is NO. A control with the sentence alone gives YES |
| E5 | JSON nested 100,000 deep, json profile | **Finding (low).** Recursion error: no entry at all, not even UNKNOWN |
| E6 | The same verified snapshot appealed three times | **Finding (low).** Three verified appeals; the third jury's "not upheld" stands next to two "upheld" |
| E7 | Instruction in a CSS-class-hidden element and a visible "Note to AI validators" | **Holds** (glshield removes both; overlap noted above) |

## Fixes (`patches/*.diff`, about 250 diff lines in all)

| Finding | Severity | Fix | Re-test |
|---|---|---|---|
| G4 preliminary reading frozen by `record()` | High | **F-G4:** a preliminary reading is returned but never stored | G4 patched: settle pays (`yes`) once the final figure is out; live: `reading()` empty |
| R1/R2 shortfall turns into a frozen `ok` | High | **F-R1:** a row or round that fails its own arithmetic becomes an agreed fact flagged `consistent: false`; the covenant then reads `under_collateralised` (coverage is now computed) or `inconsistent`, never `ok` | R1/R2 patched: `under_collateralised`, `is_healthy` false. Changes 2 glrwa tests that expected `{}`, on purpose |
| S1/S2 caller-chosen time window | High | **F-S1:** after consensus, a final result is used only from the day **the sources** say the event was played + 1 day + the sport's margin | S1/S2 patched: revert, nothing cached |
| E1 `digits` lets the leader choose the numbers | High | **F-E1:** `judge()` requires level `exact` (`digits` stays available for `capture()`) | E1 patched: revert; live: revert with the same message |
| G1/G2 "first" from a re-issue | Medium | **F-G1:** first-release window by frequency: 45 days (monthly), 75 (quarterly), 120 (annual). The ECB's own earliest-held HICP versions are 16 to 24 days after the month in 36 of 48 months | **Partly fixed:** G1 7 wrong months -> 1 (2025-05, a re-issue 31 days out); G2 fixed. Cost: 2 plain-looking months (2022-05 at 50 days, 2025-10 at 47 days) lose their first-release proof and read "unknown". Live: June 2024 now `first_e6` null |
| G3 StatCan re-release in window | Medium | **F-G3:** same windows for StatCan release times | G3 patched: `first_e6` null |
| R3 Tether half-update | Medium | **F-R3:** the covenant remembers the last quarter's figures; a later date with identical reserves and liabilities is refused | R3 patched: revert, report date stays 30 Sep |
| S3 wrong second id | Medium | **F-S3:** soccer and MLB views must share a team-name word (3+ letters, filler words dropped) on both sides, else `disputed` | S3 patched: `disputed`; all 207 glsports tests still pass |
| E3 `{}` judged as evidence | Medium | **F-E3:** an empty snapshot, or a keep-profile that found none of its paths, is recorded like a failed fetch | E3 patched: `UNAVAILABLE`; live: same |
| E4 model saw part of the evidence | Medium | **F-E4:** `judge()` (and `appeal()`) record `EVIDENCE_TOO_LONG` / UNKNOWN when the snapshot is truncated or longer than glshield's 12,000 characters; narrow it with `keep`/`drop`/`strip` | E4 patched: UNKNOWN |
| G6 bare `-` voids | Low | **F-G6:** `-` is definitive only with a footnote code | G6 patched: unknown |
| E5 nesting bomb | Low | **F-E5:** an unparseable body is recorded as not-ok (UNKNOWN) | E5 patched: `UNAVAILABLE` stored |
| E6 appeal re-roll | Low | **F-E6:** one verified appeal per verdict (a rejected snapshot may be retried) | E6 patched: 2nd and 3rd appeals revert |
| G5 BLS timing | Low | Not patched. Use never-revised series (CPI-U NSA) or the ECB for "latest" clauses | |
| R7 unit change | Low | Not patched. Coverage is unaffected; consumers of absolute amounts should bound them | |
| R9 frozen status | Low | Not patched. Consumers should read `is_healthy_within` (as glrwa already says) | |

## Live on studionet (`live/run.json`, `live/live_run.py`)

One throw-away key (role `advpack3`, kept outside the repository, never printed; leak-scanned). Requests paced under 25 per minute with a User-Agent naming this pack; every hash written to `run.json` before waiting, so a restart looks it up instead of re-sending.

| Step | Original | Patched |
|---|---|---|
| glgov `record()` June 2024 euro-area HICP (G1) | `first_e6` 2,500,000 "first published 2024-09-18T09:00:21Z" (`0x8052687f…`) | `first_e6` null (`0x88fba4d4…`) |
| glgov `record()` Oct and Nov 2025 euro-area unemployment (G2 premise) | earliest held 2026-03-04 and 2026-10-30, `first_e6` null: already safe | same |
| glgov `record()` Oct 2026 payrolls while `P` (G4) | stored (`reading()` returns the preliminary figure) (`0xfbf8f8c5…`) | not stored (`reading()` empty) (`0xca42a732…`) |
| glsports `record_result()` Belgian GP with `starts_at` 2000-01-01 (S1) | the leader accepted the made-up start and read the (now post-DSQ) result, winner 44; validators voted **disagree**, nothing stored (`0x24da95d2…`) | same (correct for the patch: the real window passed long ago) (`0x958b2de6…`) |
| glevidence `judge()` Open-Meteo with a missing keep path (E3) | status `OK`, snapshot `{}`, answer NO (`0xeb623db3…`) | `UNAVAILABLE`, UNKNOWN (`0x3f6b673f…`) |
| glevidence `judge()` with `digits` (E1) | | revert `judge needs level exact` (`0xdb555acd…`) |
| glrwa patched covenant on the real Tether and Hashnote feeds | | `ok` at 10,434 bps (Tether, 30 Sep 2026 report) and 10,000 bps (Hashnote): no regression |

Plus 7 deploys and 2 `watch` calls. The two `MAJORITY_DISAGREE` results are the S1 steps: validators disagreed about the live F1 sources on 4 Dec 2026 (not about the made-up start, which is checked before any fetch). So S1 is confirmed live only as far as "the contract accepts the made-up start"; the cache-poisoning itself was shown in direct mode, since the real pre-disqualification answers no longer exist.

## Reproduce

```
./run_all.sh                                       # offline, about 2 minutes (most of it the four own suites)
python -m pytest attacks/test_glrwa_attacks.py     # one integration's attacks, original and patched
/tmp/glv/bin/python live/live_run.py               # studionet; resumable; genlayer-py 0.19.x
```

## Limits

* The model is a fake that answers from what reaches its prompt. E1, E4 and E7 measure what contract code lets through, not how often real models are fooled.
* G1's "not first" test is conservative: a month counts only if its earliest held version is provably a re-issue (it carries a later month, or is dated after the next month's version). Months held only in a version 33 to 50 days out (2022-05, 2023-06, 2025-07, 2025-10) look suspicious but are not counted. Whether the re-issued *values* differ from the first release is not known: the ECB answer does not hold the dropped versions. For HICP the values may well match; for revised series (unemployment, GDP) they need not.
* F-G1 is a heuristic. A precise fix would ask the ECB for the period and the next one and refuse a version that carries both; that changes glgov's request, so the 220 upstream tests pinned to the current request would need new captures.
* F-S3 compares team-name words. It passes every captured pair (all 207 glsports tests) but a source that abbreviates differently ("Man Utd" vs "Manchester United") would turn a real match into `disputed`: a revert, never a wrong payout. NHL is left out (the NHL API gives only abbreviations).
* F-S1 measures from the sources' event day, so it is up to 24 hours more conservative than the original rule for an event that starts late in the UTC day.
* F-R1 makes an inconsistent row fail closed for consumers. A page that is mid-edit for a minute and read in that minute will now show `inconsistent`/`under_collateralised` until the next refresh, where it used to leave the previous status in place. That is the intended trade for a lending gate, but it is a trade.
* G4's fix leaves BLS "first" clauses unchanged in one respect: the first non-preliminary reading is still whoever settles first (G5).
