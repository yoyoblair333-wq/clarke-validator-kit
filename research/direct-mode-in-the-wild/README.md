# Do Direct Mode tests lie about real contracts? The measured divergences, searched for in 2,717 studionet contracts

**In plain English: more than half of the contracts people have deployed on GenLayer's studionet contain at least
one pattern for which genlayer-test's Direct Mode was measured to give a different answer from the real GenVM.
For those patterns a Direct Mode test can pass while the deployed contract fails or returns something else. The
most common are two mock patterns: asking an LLM for JSON without `response_format="json"` (30.5% of contracts) and
rendering web pages in text mode (22.0%). Next come methods that write storage and then raise (9.1%), whose writes
Direct Mode keeps and GenVM discards. One pattern fails on chain as predicted: methods that call the LLM or the web
outside a nondeterministic block failed 88% of their recorded studionet calls, against 19% for the other methods of
the same contracts.**

Studionet data: the determinism-replay crawl of studionet (chain 61999, collected 2026-12-04), 2,736 deployed
sources of which 2,717 parse. Studionet was used read-only: 77 requests (60 `gen_getContractCode`, 17
`gen_getContractSchema`), zero transactions. `python3 verify.py` (standard library only) re-derives every number
below from the committed data: **38/38 checks agree** (plus 3 more with `--full`, which re-runs the detectors on the private corpus copy).

## Headline numbers

| | Frozen detectors (pre-registered) | Amended detectors (post-hoc fix, A1) |
|---|---|---|
| Sources with at least one of the 18 patterns | **72.0%** (1,956 / 2,717; 95% CI 70.3-73.6) | **54.6%** (1,483; 52.7-56.4) |
| ... without the two mock patterns and R21 | 59.6% | 20.5% (556; 19.0-22.0) |
| Deployers with at least one exposed contract | 80.8% of 553 | 66.0% |
| H1: at least 10% exposed | **supported** | supported |
| H2: R01 and R03 are the two most common | **not supported** (R14, R16, R13 lead; R03 is 14th) | not supported (R16, R13, R01 lead) |

The pre-registered detectors had three implementation bugs, found after the run while preparing the hand labels.
The worst read a leader function nested inside a method as the method's own code, so the frozen "nondet call
outside a nondet block" rule (R14) flagged 47.8% of contracts with a precision of 1 in 30. The amended rule flags
1.8%, with precision 11/11, and the on-chain record supports it: amended-flagged methods failed 59 of 67 recorded
calls, frozen-flagged methods 15%, the same as everything else. Both versions are reported throughout; the frozen
one decides the pre-registered verdicts. See [AMENDMENTS.md](AMENDMENTS.md).

### Per pattern (amended detectors; precision from 313 hand-labelled findings, one rater)

| | Pattern | Contracts | Precision |
|---|---|---:|---|
| R16 | `exec_prompt` without `response_format="json"`: a JSON-looking mock reply becomes a dict in Direct Mode | 30.5% | 30/30 |
| R13 | `web.render` in text mode: Direct returns the mock verbatim, GenVM browser-rendered text | 22.0% | 30/30 |
| RX | non-`UserError` exception or assert message: Direct's `expect_revert("msg")` matches, GenVM keeps only `exit_code 1` | 21.5% | 26/30 |
| R01 | storage write before a later `raise`: Direct keeps the write | 9.1% | 23/30 |
| R04 | returns a tuple, `TreeMap`, `DynArray` or storage dataclass: Direct gives the object, GenVM a list/dict | 4.8% | 19/20 |
| R08 | undecorated public-looking method: callable in Direct, not on GenVM | 1.8% | 30/30 |
| R14 | `gl.nondet.*` call directly in a public method: works in Direct, fails on GenVM | 1.8% | 11/11 |
| R05, R06, R07, R09, R12 | recursion, `hash()`/random/set order, clocks `warp()` ignores, value to non-payable, headers | 0.6-1.5% each | 10/10 to 24/24 |
| R03 | returns a float / set: Direct passes, GenVM cannot encode it | 0.3% (7) | 7/7 |
| R10 | view that writes storage | 1 contract | 1/1 |
| R02, R18, R19 | `sys.exit`, unencodable leader result, leader writes storage | 0 | – |
| R21 | comment line under the runner header | 0 real cases | 0/8 |

Two side findings from the read-only checks:

* **Studionet's GenVM now refuses tag runners.** Schema reads of contracts whose header says `py-genlayer:latest`
  or `py-genlayer:test` fail with "runner used in non-debug mode, this is not allowed" (GenVM
  `v0.2.17-x86_64-linux-release`). That is 15.0% of the deployed sources.
* GenVM's schema step rejects a `float` method parameter ("type is not supported") before any call.

## What is in this folder

| Path | What |
|---|---|
| [PREREGISTRATION.md](PREREGISTRATION.md), `PREREGISTRATION.sha256` | Hypotheses, detectors, controls and budget, frozen in commit `e4d27bc0` before any corpus run |
| [AMENDMENTS.md](AMENDMENTS.md) | A1 detector fixes, A2 request-log labels, A3 R14 label top-up, A4 schema error classes |
| [RESULTS.md](RESULTS.md) | Every result, with intervals, controls, cross-checks and the errors found |
| `scripts/detectors.py`, `scripts/detectors_a1.py` | Frozen and amended AST detectors (18 rules + RX) |
| `scripts/test_detectors.py`, `scripts/test_detectors_a1.py`, `fixtures/` | Unit tests: each rule on item 25's reproducer, its fixed twin, the 10 controls; regression tests |
| `scripts/lexical.py` | Second method: token-level re-implementation of 8 rules |
| `scripts/build_corpus.py`, `scan_corpus.py`, `build_calls.py`, `live.py`, `shuffle.py`, `label_sample.py`, `analyze.py` | Pipeline, in that order; `net.py` is the paced, logged, read-only client |
| `data/` | Per-source flags, findings, address/deployer labels, per-method call outcomes, labels, live reads, request log, `results.json`. No contract source and no third-party address (the corpus stays in the git-ignored `data/raw/`) |
| `lint_patch/` | Drafted genvm-linter patch (11 W2xx warnings, 24 tests) and its corpus counts. Not submitted upstream |
| `docs_patch/before-you-trust-a-direct-mode-test.md` | 16-item checklist for genlayer-testing-suite's Direct Mode docs |
| `verify.py`, `MANIFEST.sha256` | Independent check and file hashes |

## Reproduce

```bash
# corpus copy (needs the web-dependencies working copy of the determinism-replay crawl)
WEBDEPS_RAW=/path/to/webdeps-raw python3 scripts/build_corpus.py
python3 -m unittest scripts/test_detectors.py scripts/test_detectors_a1.py
python3 scripts/scan_corpus.py && python3 scripts/scan_corpus.py a1
python3 scripts/build_calls.py
python3 scripts/live.py              # read-only studionet calls, paced 20 s; needs eth_utils for EIP-55 addresses
python3 scripts/shuffle.py
python3 scripts/label_sample.py      # then labels go in data/labels.csv
python3 scripts/analyze.py
python3 verify.py                    # add --full to re-run both detector versions on data/raw/sources
```

## Limitations

* **Exposed is not broken.** A finding says a Direct Mode test of that code can disagree with GenVM. Only R14
  (on-chain failures) and the schema reads (R08, R09) were confirmed against GenVM's own behaviour here.
* **One rater.** Precision is single-rater; Cohen's kappa needs a second rater (`rater2` column in `data/labels.csv`;
  `verify.py` computes it when filled).
* **No deployments.** The specification's 20 confirmation transactions were replaced by read-only checks.
* **Small label counts** for rare rules (R03 7, R10 1, R20 3), with wide intervals.
* **Direct Mode version.** The mechanisms were measured on runner `1jb45aa8…` (84% of these sources). For the 408
  tag-runner sources, studionet no longer runs the contract at all.
* **Static detection.** R01 is not path-sensitive (7 of 30 false positives); helper methods reached from public
  methods are not followed (R14 misses calls made through helpers).
