# Results

Every number here is in `data/results.json` and is re-derived by `verify.py` from the committed data files.
"Frozen" is the pre-registered detector set (`scripts/detectors.py`, commit `e4d27bc0`). "Amended" is the same
code with the three implementation fixes of amendment A1 (`scripts/detectors_a1.py`). The frozen version decides
the pre-registered verdicts; the amended version is a post-hoc correction and is labelled as such.

## 1. Corpus

| | |
|---|---:|
| Contract addresses whose code the crawl fetched (studionet, 2026-12-04) | 3,652 |
| Distinct sources / parse with `ast.parse` | 2,736 / **2,717** |
| Parseable addresses / deployers among them | 3,632 / 553 |
| Runner `py-genlayer:1jb45aa8…` (the runner item 25 tested) | 2,277 |
| Runner tag `py-genlayer:test` / `py-genlayer:latest` | 241 / 167 |
| Other pinned runner hashes / no header | 30 / 2 |

The 10 largest deployers hold 17.9% of the parseable addresses (100, 100, 76, 66, 59, 51, 51, 50, 50, 48).

## 2. Prevalence: share of the 2,717 parseable sources with each pattern

Wilson 95% intervals in brackets. Sites = findings of the amended detectors. Precision = hand-label true
positives / labelled findings (single rater, deviation D2); for the frozen version only findings drawn under the
pre-registration count, for the amended version the A3 top-up counts too. "Proposed" = amended precision >= 0.80.

| Rule | Frozen: sources (share, CI %) | Amended: sources (share, CI %) | Sites | Precision frozen | Precision amended [CI] | Proposed |
|---|---|---|---:|---|---|---|
| R01 write before raise | 261 (9.6%, 8.6-10.8) | 246 (9.1%, 8.0-10.2) | 373 | 23/30 | 23/30 [0.59, 0.88] | no |
| R02 sys.exit | 0 | 0 | 0 | – | – | no |
| R03 unencodable return | 8 (0.3%, 0.1-0.6) | 7 (0.3%, 0.1-0.5) | 7 | 7/8 | 7/7 [0.65, 1.00] | yes |
| R04 tuple / storage-object return | 151 (5.6%, 4.8-6.5) | 131 (4.8%, 4.1-5.7) | 264 | 19/24 | 19/20 [0.76, 0.99] | yes |
| R05 self-recursion | 41 (1.5%, 1.1-2.0) | 41 (1.5%, 1.1-2.0) | 45 | 10/10 | 10/10 [0.72, 1.00] | yes |
| R06 hash() / random / set order | 35 (1.3%, 0.9-1.8) | 35 (1.3%, 0.9-1.8) | 141 | 16/16 | 16/16 [0.81, 1.00] | yes |
| R07 clock that warp() ignores | 30 (1.1%, 0.8-1.6) | 30 (1.1%, 0.8-1.6) | 75 | 10/10 | 10/10 [0.72, 1.00] | yes |
| R08 undecorated public-looking method | 49 (1.8%, 1.4-2.4) | 49 (1.8%, 1.4-2.4) | 418 | 30/30 | 30/30 [0.89, 1.00] | yes |
| R09 non-payable reads message.value | 30 (1.1%, 0.8-1.6) | 30 (1.1%, 0.8-1.6) | 70 | 24/24 | 24/24 [0.86, 1.00] | yes |
| R10 view writes storage | 1 (0.04%) | 1 (0.04%) | 1 | 1/1 | 1/1 [0.21, 1.00] | yes (n=1) |
| R12 response headers | 15 (0.6%, 0.3-0.9) | 15 (0.6%, 0.3-0.9) | 16 | 10/10 | 10/10 [0.72, 1.00] | yes |
| R13 render in text mode | 599 (22.0%, 20.5-23.6) | 599 (22.0%, 20.5-23.6) | 851 | 30/30 | 30/30 [0.89, 1.00] | yes |
| R14 nondet call outside a nondet block | **1,299 (47.8%)** | **48 (1.8%, 1.3-2.3)** | 53 | **1/30** | 11/11 [0.74, 1.00] | yes |
| R16 exec_prompt without json format | 829 (30.5%, 28.8-32.3) | 829 (30.5%, 28.8-32.3) | 1,159 | 30/30 | 30/30 [0.89, 1.00] | yes |
| R18 unencodable leader result | 0 | 0 | 0 | – | – | no |
| R19 leader writes storage | 0 | 0 | 0 | – | – | no |
| R20 host access | 37 (1.4%, 1.0-1.9) | 13 (0.5%, 0.3-0.8) | 25 | 3/10 | 3/3 [0.44, 1.00] | yes |
| R21 comment under header | 16 (0.6%, 0.4-1.0) | 11 (0.4%, 0.2-0.7) | 11 | 0/10 | 0/8 [0.00, 0.32] | no |
| **Any of the 18** | **1,956 (72.0%, 70.3-73.6)** | **1,483 (54.6%, 52.7-56.4)** | | | | |
| Any, without R13, R16, R21 | 1,618 (59.6%) | 556 (20.5%, 19.0-22.0) | | | | |
| RX (supplementary) non-UserError raise / assert message | 606 (22.3%) | 583 (21.5%, 20.0-23.0) | 3,064 | 26/30 | 26/30 [0.70, 0.95] | yes |

Other units (amended; frozen in `data/results.json`):

* Address-weighted: 1,939 of 3,632 parseable addresses (53.4%; deployer-cluster bootstrap 95% CI 48.0-58.8%).
* Deployers: 365 of 553 (66.0%, 62.0-69.8%) deployed at least one exposed source.
* Without the 10 largest deployers: 1,206 of 2,263 sources (53.3%, 51.2-55.3%). Heavy deployers do not drive
  the result.
* By runner: `1jb45aa8…` 53.6% (1,221/2,277), `test` 47.7%, `latest` 69.5%, other pinned 96.7% (29/30).
* Concentration: R08's 30 labelled findings all come from one source and R09's 24 from two; across the corpus
  R08 spans 32 deployers and R09 nine (largest single deployer 24% and 30% of their addresses).

## 3. Pre-registered hypotheses

| | Frozen (decides) | Amended |
|---|---|---|
| **H1** >= 10% of sources exposed | **Supported and robust**: 72.0% [70.3, 73.6] | 54.6% [52.7, 56.4] |
| **H2** R01 and R03 are the two most prevalent | **Not supported**: top three R14, R16, R13; R01 4th, R03 14th | Not supported: R16, R13, R01; R03 14th |
| **P3a** R14+R19 flagged calls fail >= 90% | **Not supported**: 945/6,294 = 15.0% | 59/67 = **88.1%** [78.2, 93.8], just under the bar |
| **P3b** R03-flagged methods fail more often than the rest | Not testable: 5 recorded calls, 0 failed (unflagged: 1/5) | Not testable: the 7 flagged methods were never called |
| **P4** live reads: same hash, rule still fires | **57/57** re-fetched with the cached hash; 57/57 still fire | 49/57 still fire (the 8 others are the A1 false positives) |
| P4: R08 methods absent from the schema | **33/33 absent** (4 contracts) | same |
| P4: R09 methods listed as not payable | **10/10** `payable: false` (4 contracts) | same |
| P4: R10 method listed as read-only | **Not confirmed**: the schema read failed (`:latest` runner refused, below) | same |

H1 holds by a wide margin in both versions, but not for the reason the specification expected. Two mock-related
patterns (R16, R13) make up most of the exposure; R03 is rare (7 sources), and R01 is common (9%) but ranks behind them.

## 4. What the on-chain record shows (no new transactions)

The crawl recorded 38,604 transactions to the 3,652 addresses. Method names were decoded from calldata (794 records
undecodable, 2,672 deployments).

* **R14 (nondet call directly in a public method).** Amended: 34 of the 53 flagged methods were called; their calls
  failed **59 of 67 times (88.1%)**, against **11 of 59 (18.6%)** for the other methods of the same contracts. A
  Direct Mode test of these methods passes; GenVM fails them. Frozen: 15.0% vs 16.0%, no difference, because most frozen
  findings are calls inside nested leader functions (the B1 bug; 29 of 30 labelled), which run fine. The on-chain
  outcomes and the hand labels agree on which version is right.
* **R03.** None of the 7 amended-flagged methods has a recorded call, so the record cannot confirm or refute it.
* **R21.** The 16 sources the frozen R21 flags were deployed 37 times, all successfully, and their calls succeeded
  475 of 498 times. This matches the labels: all are multi-line JSON headers, not the stray comment line that item
  25 saw rejected. No deployed source has a real R21 pattern; its precision is 0/10 (frozen) and 0/8 (amended).

## 5. Live reads (studionet, read-only)

77 requests in total (budget 150): 60 `gen_getContractCode`, 17 `gen_getContractSchema`, all HTTP 200, between
18:25 and 19:07 UTC on 2026-12-05, spaced at least 20 s apart. Zero transactions. The first request was the pilot;
two were sent with lower-case addresses and returned "not found" before the EIP-55 fix (logged, counted, re-sent).

* 57 sampled sources (up to 4 per rule, 15 rules) were re-fetched: all 57 still carry the cached code hash.
* Schema reads, 17 contracts: 13 returned a schema; 4 failed. Three failed with
  **"`:latest` (or `:test`) runner used in non-debug mode, this is not allowed"**, reported by GenVM
  `v0.2.17-x86_64-linux-release`. Studionet therefore no longer runs contracts whose header names a tag runner; that
  is 408 of the 2,717 sources (15.0%). The fourth failed with "type is not supported: float" while building the
  schema of a method with a `float` parameter (an R03 source): GenVM rejects the float before any call.

## 6. Controls and cross-checks

* **NC1** (U3): item 25's 10 control contracts give 0 findings, both versions. All unit tests pass: 4 frozen
  (U1-U3), 8 amended (U1-U3 plus 4 regression tests).
* **NC3** (round trip through `ast.unparse`, bodies in place): the flagged-source set is identical for all 18
  rules other than R21, both versions.
* **NC2** (44,733 method bodies shuffled across sources): of the 12 eligible rules (>= 10 flagged sources, not R21),
  11 change their flagged-source set. **R08 does not change, as it cannot**: it reads only method names and
  decorators, which the shuffle keeps. The pre-registered pass rule did not exempt it; this is a design error in
  the control, recorded as a failed criterion for R08 only.
* **Second method** (token stream, no `ast`), 8 rules, source-level agreement with the frozen detectors: 1.000 for
  R02, R06, R07, R13, R16, R20, R21 and 0.9993 for R12 (kappa 0.94: two sources where the token method counts an
  assignment `self.headers = ...`; the AST method counts only reads and misses a `getattr(response, "headers")`).
  Against the amended detectors R20 (24 sources) and R21 (5) disagree: the token method shares the frozen
  definitions of bugs B2 and B3, so it confirms the frozen code's behaviour, not the fix.
* **External** (determinism-replay's scanner, written for another study): `BUILTIN_HASH` agrees with R06's
  `hash()` part on all 2,717 sources (kappa 1.0). `RANDOM` agrees on 2,715 (kappa 0.93); the two differences use the
  `secrets` module, which that scanner counts as RANDOM and R06 does not. The label mapping was checked by line
  count on all 2,717 shared sources.

## 7. Errors found and how they were handled

* **A1: three implementation bugs in the frozen detectors**, found after the corpus run while preparing the
  labelling sheet. B1 (nested functions read as method code) inflated R14 from 48 to 1,299 sources and touched
  R01, R03, R04 and RX. B2 (a parameter named `platform`) and B3 (multi-line JSON headers) inflated R20 and R21.
  The fixes are in `scripts/detectors_a1.py`; both versions are reported. The frozen R14 has a precision of 1/30.
* **A3: R14 top-up.** The amended R14 had one finding in the label sample, so 10 more amended findings were drawn
  (seed 4401) and labelled. They count only towards the amended precision.
* **R01 misses the bar.** 7 of 30 R01 findings have the write and the raise on mutually exclusive branches. A
  path-sensitive version would be needed; R01 is not proposed for the linter.
* **R21's definition does not match deployed headers.** Neither version found a real case.

## 8. Linter patch and checklist

`lint_patch/genvm-linter-direct-mode.patch` applies cleanly to genvm-linter `82ce635` (`git apply --check`) and adds
11 warning codes (W203-W216, numbered after the mechanisms) in a new `lint/direct_mode.py`, wired into the linter as
warnings only, with 24 tests. The whole suite passes (198 tests). Rules already covered by existing codes are left
out: R14 (E010), R19 (E025/E026), the `random`/threading imports (W001) and bare exceptions (RX, W004). R01, R20 and
R21 are left out on precision or scope. Run over the corpus (`lint_patch/corpus_counts.json`), the patched rules flag
the same sources as the amended detectors, except W206 (13 fewer: the `random` part is W001's) and W204 (one source
whose contract class has a conditional base, `(gl.contract.Contract if _V3_SDK else gl.Contract)`, which the
linter's existing contract detection does not recognise).

`docs_patch/before-you-trust-a-direct-mode-test.md` is the checklist for the testing docs, with each item's share
and precision from this study.
