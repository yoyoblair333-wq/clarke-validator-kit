# The governance POC's vote, quorum and council arithmetic, property-tested against an independent model

**The governance proof-of-concept (`genlayerlabs/genlayer-consensus-governance` @ `7267ca9`) is the interface validators will use to vote on Clarke after the governance handoff. Its arithmetic holds up: 34 of 41 pre-registered property checks show conformance (33 over 10⁶ generated cases each, one exhaustively over all 36 inputs), including exact `uint256` quorum, For-floor and approval checks, council thresholds, action-payload round trips, the election clock under freezes, nomination cost to the wei, and both on-chain commitments. The 7 checks that fail trace to three small defects, all in what the UI says rather than in what it computes, each with a one-line failing test and a fix that keeps the whole upstream suite green:**

| # | what the UI shows | when it happens | size |
|---|---|---|---|
| F1 | Elections page: turnout equal to the "GEN required" figure is labelled as failing quorum | the snapshot GES × quorumBps is not a multiple of 10,000 wei | at most 1 wei |
| F2 | "For and Against tied … so a tie fails" next to "Passing so far" / "For wins" | a class threshold below one half and a For = Against tie | wrong sentence; verdict itself correct |
| F3 | "No votes were cast, so quorum could not be met" when quorum *was* met | a class with `quorumBps = 0` | wrong sentence; verdict itself correct |

Plain-English version: when the POC says a proposal passes quorum, clears the For floor or is approved, it agrees with the written rules on every one of millions of tested tallies, up to the largest numbers the contracts can hold. The three problems are labels: one rounding mismatch worth one wei on the Elections page, and two explanation sentences that can contradict the verdict printed above them under class settings that may or may not exist on Clarke (the class parameters were not readable from this environment, see Limitations).

Everything here was independently verified: a Python standard-library script (`verify.py`) that shares no code with the TypeScript tests re-derives every headline number from frozen POC outputs.

---

## How the study was run

1. **Pre-registration first** (commit `e48476e`, pushed before any test ran). `PREREGISTRATION.md` and `prereg.json` freeze 30 properties, their case counts, the 12 rules (R1–R12) they rest on and the 12 open interpretive choices (C1–C12). The reference model `model/reference.ts` (and its stdlib twin `model/reference.py`) was committed in the same commit, written from the POC README and the Clarke ABIs only, before the bodies of the functions under test were read.
2. **Where the rules come from.** There is no public prose specification of the governance arithmetic and the contract source is private. The rule sources are the POC README, the deployed Clarke ABIs (`genlayer-networks@f1f0c92`, release `genlayer-consensus@02d00d1`) and the arithmetic their types imply. Where those leave a choice open (for example, whether Abstain counts toward quorum), the model computes every admissible reading and the test reports which one the POC implements. Such answers are facts about the POC, never defects.
3. **Property tests** (`pr/src/lib/governance.property.test.ts`) run inside the repository's own vitest set-up with fast-check 4.11.0, seed 20261205, 10⁶ cases per property. Generators deliberately sit on quorum, floor and approval boundaries, at `uint256` scale, zero GES, ties and abstain-only tallies. A failing property is shrunk by fast-check to a minimal counterexample.
4. **Findings** were re-stated with realistic magnitudes as `pr/src/lib/governance.findings.test.ts` and confirmed to fail on a fresh, unmodified checkout (4 failing, 59 upstream passing: `data/findings_on_unmodified_repo.txt`).
5. **Fix check.** `pr/suggested-fix.patch` (6 lines) makes the whole suite pass: 59 upstream tests (one assertion updated, see F1), 42 property tests and the 4 finding tests; re-run at 10⁵ cases per property on the patched copy (`data/patched_run_100k.txt`).
6. **Independent re-derivation.** `verify.py` (stdlib only) re-checks the pre-registration hashes, recomputes 10,000 `descriptionHash`/`payloadHash` outputs with its own Keccak-256 and ABI encoder, re-identifies the readings from 20,000 near-boundary tallies, recounts F1–F3 from 20,000 exported POC outputs each, recounts the results matrix and re-runs the ABI drift check.

## Results matrix

| group | property | cases | result |
|---|---|---:|---|
| Vote | V1 quorum = one admissible reading | 10⁶ | conformance; reading **For+Against+Abstain, exact `votes·10⁴ ≥ GES·bps`** |
| | V2 For floor = one admissible reading | 10⁶ | conformance; reading **exact** |
| | V3 approval = one admissible reading | 10⁶ | conformance; reading **`For·den > num·(For+Against)`, strict; zero denominator not approved** |
| | V4–V6 monotone in For, Against, GES | 3 × 10⁶ | conformance |
| | V7 total at `uint256` bounds, zero GES, abstain-only | 10⁶ | conformance |
| | V8 headline agrees with the checks | 10⁶ | conformance |
| | V8 each reason sentence is true when shown (6 sentences × 2 domains) | 10⁶ each | 4 sentences conform; **"a tie fails" (F2)** and **"quorum could not be met" (F3)** fail, also with GES ≥ 1 |
| | V8 a passing tally is explained as passing | to failure | **fails (F2)** |
| | V9 scale invariance | 10⁶ | conformance |
| Display | P1 `formatPercent` within one unit of the last digit, `n ≤ d < 2²⁵⁶` | 10⁶ | conformance; worst error exactly ½ unit (correct rounding) |
| | P2 100% / 0% shown only when rounding gives it | 10⁶ | conformance (12,381 cases legitimately round to 100%) |
| Council | C1 `actionThreshold` follows R5 | 10⁶ | conformance; Unfreeze uses **standard** (open choice C7) |
| | C2 always one of the four thresholds | 10⁶ | conformance |
| | C3 freeze kind round-trip | 10⁶ | conformance |
| | C4 proposal id round-trip to `2²⁵⁶−1` | 10⁶ | conformance |
| | C5 stale roster follows R6 | 10⁶ | conformance; EmergencyApprove exempt (open choice C8) |
| Elections | E1–E3 one crank per phase, none in Scheduled/Failed/Settled | 36 (exhaustive) | conformance |
| | E4 displayed requirement and met flag agree | to failure | **fails (F1)** |
| | E5 quorum met = one reading | 10⁶ | conformance; reading **exact** |
| | E6 freezes shift every boundary by the time frozen | 10⁶ | conformance |
| | E7 phase non-decreasing in elapsed time | 10⁶ | conformance |
| | E8 verdict agrees with met flag | 10⁶ | conformance |
| Nomination | N1 bond + fees = total, exact | 10⁶ | conformance |
| | N2 storage term / size cap | 10⁶ | free allowance **1,024 bytes**; cap **16,384 bytes inclusive** (open choice C11) |
| Commitments | H1 `descriptionHash = keccak256(utf8(s))`, incl. lone surrogates | 10⁶ | conformance |
| | H2 `payloadHash` = one reading | 10⁶ | conformance; reading **`keccak256(abi.encode(Operation[]))`**; empty list returns `0x00…00` (question Q1) |
| | H3 stdlib re-derivation | 10,000 | 10,000 / 10,000 |
| Decoding | D1 normalizers lossless at ABI bounds | 10⁶ | conformance |
| Exploratory, not pre-registered | X1 `formatPercent` with `n > d` | to failure | loses digits only above ≈ 9 × 10¹² %, not reachable by a real tally |

The vendored ABIs of the ten governance contracts contain no item that is missing from Clarke's ABIs (re-run in `verify.py`, detail in `data/abi_drift.json`). Clarke has added items the POC does not vendor (for example `isSeatDisputed`, `clearEmergencyAction`); those are new features, not drift in what the POC calls.

## The findings, with minimal reproducers

Shrunk counterexamples are in `data/pbt_results.json`; the realistic restatements are the tests in `pr/src/lib/governance.findings.test.ts`.

**F1. The Elections page's "GEN required" and its met flag use different rounding.** `electionQuorumRequired` floors `quorumBps × GES / 10⁴`; `electionQuorumMet` and `electionVerdict` compare exactly (`turnout·10⁴ ≥ quorumBps·GES`). Minimal case: GES = 1 wei, quorumBps = 1, turnout = 0: required shows 0, met is false. Realistic case: GES = 1,764,000 GEN + 7 wei, quorum 10%: the page shows 176,400 GEN required, and a turnout of exactly 176,400 GEN reads "failing". The gap is at most 1 wei (2,201 of 20,000 sampled cases have the two disagree at the boundary; `verify.py` D). The proposal pages already round this figure up (`voteChecks`), so the two pages use different conventions for the same notion. The upstream test "floors the quorum and compares turnout exactly, as settle does" shows the floor is deliberate and mirrors a figure the contract records; this cannot be checked against the private contract source. Suggested change: show the smallest whole turnout that passes (round up), as the proposal pages do. That changes one upstream assertion (`80n` → `81n`); a label-only alternative is to keep the floored figure and caption it as the contract's recorded quorum.

**F2. "A tie fails" is shown for a tie that passes.** `voteVerdict` explains a For = Against tally with "Approval needs strictly more than the threshold, so a tie fails" before it checks `thresholdMet`. With `thresholdNum/thresholdDen` below one half, a tie clears the threshold (`For·den > num·2·For`). Minimal case: For = Against = 1, GES = 1, quorum 0, floor 0, threshold 0/1. Realistic case: threshold 1/3, For = Against = 100 GEN, GES 1,000 GEN, quorum 10%, floor 5%: headline "Passing so far", reason "… so a tie fails". In the 20,000-tally sample every such contradiction had a threshold below one half (`verify.py` E). Whether any Clarke class has such a threshold is not known here. Suggested change: show the tie sentence only when `!checks.thresholdMet`.

**F3. "Quorum could not be met" is shown when quorum is met.** With `quorumBps = 0`, a tally of no votes meets quorum (requirement 0), but the reason reads "No votes were cast, so quorum could not be met." Minimal case: all-zero tally, GES = 1, quorum 0. The verdict itself is correct (approval fails). Suggested change: pick the sentence by `checks.quorumMet`.

**Question Q1 (not a defect).** For an empty operation list (an RFC), `payloadHash` returns `0x00…00` rather than `keccak256(abi.encode([]))` = `0x569e75fc…0cfd`. Whether the contract stores zero for RFCs is not stated in the README or ABI. If it does not, the "local commitment verification" of an RFC would show a mismatch.

**Answers to open choices (facts about the POC, not defects).** Abstain counts toward quorum but not approval; approval is strict (`>`), which the proposal page states itself (">num/den of For + Against"); Unfreeze uses the standard threshold; EmergencyApprove is exempt from the stale-roster flag; a 16,384-byte manifesto is accepted and the first 1,024 bytes are free.

## How GenLayer could adopt it

- **Drop-in test files.** Copy `pr/src/lib/governance.property.test.ts`, `pr/src/lib/governanceReference.ts` and `pr/src/lib/governance.findings.test.ts` into `src/lib/`, add `fast-check` as a devDependency (`npm i -D fast-check@4`). By default each property runs 1,000 cases (the whole file takes a few seconds); `GOV_PBT_RUNS=1000000` reproduces this study. On `7267ca9` the property file fails on exactly the three findings; with `pr/suggested-fix.patch` applied, `npm test` is green (105 passed, 1 exploratory skipped).
- **Keep the model in step with the contracts.** `governanceReference.ts` has no dependencies and names every rule it encodes. When the contract source is published, each open choice C1–C12 can be pinned to a line of Solidity, and a reading the contract does not use can be deleted, turning the reading surveys into exact equality tests.
- **Check reachability of F2 and F3 on Clarke.** With RPC access: resolve `GovernanceClassRegistry` from the AddressManager `0xA79dA7c238905fD0F10298cD579B0733ad1B1d0E` (`getAddress`), then read `classParams(0..6)`; any class with `2·thresholdNum < thresholdDen` makes F2 reachable, any with `quorumBps = 0` makes F3 reachable.

## Reproduce

```bash
# 1. the system under test
git clone https://github.com/genlayerlabs/genlayer-consensus-governance && cd genlayer-consensus-governance
git checkout 7267ca99752529753a4ddf503d0118563acee68d && npm ci && npm i --no-save fast-check@4.11.0
cp <this folder>/pr/src/lib/*.ts src/lib/
GOV_PBT_RUNS=1000000 GOV_PBT_OUT=/tmp/out npx vitest run src/lib/governance.property.test.ts   # about 18 minutes
# 2. the independent re-derivation (Python 3, standard library only)
python3 <this folder>/verify.py                       # uses the frozen outputs in data/
python3 <this folder>/verify.py <poc checkout> <genlayer-networks checkout>   # also re-runs the ABI drift check
```

## Files

| path | what |
|---|---|
| `PREREGISTRATION.md`, `prereg.json`, `PREREGISTRATION.sha256` | frozen before the first test run (commit `e48476e`) |
| `model/reference.ts`, `model/reference.py` | the independent reference model (TypeScript; stdlib Python twin) |
| `pr/src/lib/governance.property.test.ts` | the property suite, ready to add to the repository |
| `pr/src/lib/governanceReference.ts` | byte-identical copy of `model/reference.ts` for the PR |
| `pr/src/lib/governance.findings.test.ts` | one failing test per finding |
| `pr/suggested-fix.patch` | the 6-line fix and the one updated upstream assertion |
| `tests/governance.property.test.as-run.ts` | the suite exactly as run for the results (differs from `pr/` only in gating X1 behind an opt-in) |
| `tests/export.vectors.test.ts` | exports POC outputs for `verify.py` |
| `scripts/abi_drift.py` | vendored-ABI versus Clarke-ABI comparison (stdlib) |
| `data/pbt_results.json` | every property: cases, surviving readings, shrunk counterexamples |
| `data/*_vectors.json.gz` | frozen POC outputs used by `verify.py` |
| `data/full_run_log.txt`, `data/findings_on_unmodified_repo.txt`, `data/patched_run_100k.txt` | run logs |
| `verify.py`, `verify_results.json` | stdlib re-derivation and its output |
| `RESULTS.md` | per-property detail |
| `MANIFEST.sha256` | SHA-256 of every file in this folder |

## Limitations

- **No contract oracle.** The contract source (`genlayerlabs/genlayer-consensus`) is private and the chain RPC was not reachable from the test environment, so the POC was checked against the written rules, not against the deployed contract's own `quorum()` and `state()` results. A replay of the vote checks against `quorum(id)` and `state(id)` on a fork of chain 4221 would close this gap.
- **Thin written rules.** The README and ABIs leave 12 interpretive choices open. The study reports which reading the POC uses for each; it cannot say whether that reading matches the contract. In particular, the deliberate floor in F1 may mirror what the contract records.
- **Reachability of F2 and F3 is unknown** without Clarke's class parameters (see "How GenLayer could adopt it" for the two reads that settle it).
- **Scope.** Only the pure functions listed in the pre-registration were tested. React components, hooks, RPC handling, log scanning and wallet flows were not. `resolveEffectiveInstant` (async, needs a clock history) and `electionGuide` were not in the pre-registered set.
- **Generators.** 10⁶ random cases are not a proof. They are concentrated on the boundaries where readings differ, and every reading survey reports how many cases eliminated each rejected reading (`data/pbt_results.json`), so its discriminating power is visible.
- **Counts in failing properties** are the number of cases until the first failure; "times shown" counters include fast-check's shrinking runs.
- **Pre-registration deviations.** V8 was split into one property per reason sentence after the first smoke run, so that each defect gets its own minimal counterexample; the statement of V8 did not change. X1 was added as exploratory and is labelled so. The vector exporter (`tests/export.vectors.test.ts`) was written after the pre-registration; it only records outputs.
