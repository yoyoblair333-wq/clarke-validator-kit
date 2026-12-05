# Pre-registration: a model-checked design for lottery-assigned appeal slots with fallbacks

Written 5 Dec 2026, before any TLC run, before any run of the explicit-state cross-check and before any sizing computation. Both modules were parsed with SANY (syntax and level checking only). The protocol text is frozen in [`SPEC.md`](SPEC.md). Every run, its constants, its predicted verdicts, the sizing grid and the hypotheses are in [`prereg.json`](prereg.json). The TLC runner (`scripts/run_tlc.py`) and the input extraction (`scripts/extract_inputs.py`, `data/inputs/`) are committed in the same commit. `PREREGISTRATION.sha256` holds the SHA-256 of this file, `prereg.json`, `SPEC.md`, both modules and the runner.

## Question

`appeal-games-real-bonds` found that exclusive lottery slots with fallback remove every duplicate appeal (64–78% of submissions at 7W) without raising the missed rate. With full fallback the missed rate at 97W with 5 appellants is 3.5%; with no fallback it is 51.1% (`README.md`, findings 2 and 3; `results/summary.md` slot table). Part 4 leaves four design constraints open: availability, bribery, fallback delay and selection manipulation (`part-4-multi-agent-appeal-games.txt:762–768`).

This study asks two things:

1. Does a concrete protocol for those slots satisfy the four constraints?
2. Does it fit the 30-second appeal window that studionet runs, given the submission latencies measured elsewhere in this repository?

## Sources

| label | source | used for |
|---|---|---|
| [P4] | `glpapers/part-4-multi-agent-appeal-games.txt:762–768` | Corollary D.4 and the four open constraints |
| [AG] | `research/appeal-games-real-bonds/results/primary.json` (k = 5 cells) → `data/inputs/willingness_k5.json` | `a`, the share of drawn appellant types who appeal when they hold the slot (97W: 0.4892), and the full-fallback missed rate (3.477%) |
| [AW] | `research/appeal-window/data/stats.json` → `data/inputs/appeal_window_stats.json` (byte copy) | Bradbury filing delays, decision block to appeal block, in seconds: 30 validator appeals |
| [GS] | `research/gas-simulator-scenarios/data/raw/*.json` → `data/inputs/studionet_timing.json` | the studionet window (deadline − decision) and the two decision-to-appeal latencies in the raw records |
| [VRF] | `research/pq-committee-vrf/README.md` (C4) | the last-revealer method: a withholder picks the better of two beacons, union bound 2 |

`data/inputs/SOURCES.json` holds the SHA-256 of every source file. `verify.py` will re-check them.

## Assumptions

| id | assumption | why |
|---|---|---|
| A-1 | One decision, one window; time in whole ticks; in sizing, one tick = one second | the property is per decision; the measured latencies are whole seconds |
| A-2 | Holders who follow the protocol file at the first tick their slot is open, once, and only if no appeal has been admitted | Corollary D.4's "each available slot holder takes the planner's action"; in the model, `Tick` is disabled while any holder is ready |
| A-3 | Latency is any value 0..`MaxLat` ticks, chosen adversarially per submission | worst case for liveness and duplicates |
| A-4 | Bribery and being offline are the same as absence; at most `MaxAbsent` actors are absent | §4.3 of the spec |
| A-5 | The lottery outcome is any permutation (every order is explored) | the liveness and exclusivity properties must hold for every draw, not on average |
| A-6 | In `SlotSeed`, the hash is replaced by the sum of revealed values mod M and slot 1 = seed mod \|E\| + 1 | a fair, fully enumerable stand-in; the reference implementation uses SHA-256 |
| A-7 | `a` is independent across slot holders and of latency | as in `appeal-games-real-bonds` (types drawn independently) |
| A-8 | Each latency sample is a draw from the latency of a holder who files at once | most Bradbury appeals look automated (24 of 29 filed within 8 s, `appeal-window`) |

## Properties (frozen)

| id | Part 4 constraint | statement | TLA+ |
|---|---|---|---|
| **P1a** | availability | whenever some present eligible actor wants to appeal, an appeal is admitted within the window | `SlotAppeal!P1a` |
| **P1b** | availability, bribery | the same when every actor wants to appeal and at most `MaxAbsent` are absent | `SlotAppeal!P1b` |
| **P2** | exclusivity | at most one appeal is admitted per decision (no double filing) | `SlotAppeal!P2` |
| **P2s** | exclusivity | no protocol-following submission is rejected as a duplicate | `SlotAppeal!P2s` |
| **P3** | selection manipulation, last revealer | the adversary's influence set over slot 1 has at most `2^c` members | `SlotSeed!P3` |
| **P3r** | selection manipulation | the realised holder lies in the commit design's declared influence set | `SlotSeed!P3r` |
| **P4a/b/c** | pooled bonds | funds are conserved at every step; nothing is stranded at settlement; refunds are exact and payouts at least pro rata | `SlotAppeal!P4a`, `P4b`, `P4c` |

What P3 is and is not: for the commit design, `|influence set| ≤ 2^c` is a counting fact (c binary choices). The model checks that the protocol's dynamics cannot do better than the declared choices, over every commitment, adversary placement, reveal order and registration interleaving (P3r). It also checks that the two negative-control designs break the bound. The probability form of the bound, `P(adversary can make e slot 1) ≤ 2^c · P(e is slot 1)`, is computed exactly in Python on the B01 universe (H4).

## Runs and predictions

18 runs (12 of `SlotAppeal`, 6 of `SlotSeed`), with the constants in `prereg.json`. Base for `SlotAppeal`: `Guard = TRUE`, `PayoutRule = "dust"`, `C1 = 1`, `C2 = 2`, `ZN/ZD = 3/2` (bond 3, profit 4, pooled payout 7, shares 2 and 4, remainder 1).

| run | role | K | F | L | W | MaxLat | MaxAbsent | rule | predicted violated |
|---|---|---|---|---|---|---|---|---|---|
| A01 | design | 3 | 2 | 2 | 6 | 1 | 2 | excl | none |
| A02 | design, 4 actors | 4 | 3 | 2 | 8 | 1 | 3 | excl | none |
| A03 | window too short | 3 | 2 | 2 | 4 | 1 | 1 | excl | P1a |
| A04 | latency = slot length | 3 | 2 | 2 | 6 | 2 | 0 | excl | P1a, P1b, P2s |
| A05 | **NC1**: no fallback | 3 | 0 | 2 | 6 | 1 | 1 | excl | P1a, P1b |
| A06 | fallbacks < actors | 3 | 1 | 2 | 6 | 1 | 1 | excl | P1a |
| A07 | cumulative, latency = stagger | 3 | 2 | 2 | 7 | 2 | 2 | cum | P2s |
| A08 | cumulative | 3 | 2 | 2 | 6 | 1 | 2 | cum | none |
| A09 | **NC-race**: today's rule | 3 | 2 | 2 | 6 | 1 | 2 | open | P2s |
| A10 | **NC-guard**: open, no admit-once guard | 3 | 2 | 2 | 6 | 1 | 2 | open | P2 |
| A11 | **NC3**: pooled payout, no remainder rule | 3 | 2 | 2 | 6 | 1 | 2 | excl | P4b |
| A12 | cumulative, 4 actors | 4 | 3 | 2 | 8 | 1 | 3 | cum | none |

| run | role | N | M | K | S | c | design | predicted violated |
|---|---|---|---|---|---|---|---|---|
| B01 | design | 2 | 12 | 3 | 2 | 1 | commit | none |
| B02 | design, two colluders | 3 | 12 | 3 | 2 | 2 | commit | none |
| B03 | **NC2**: last revealer not committed | 2 | 12 | 3 | 0 | 1 | free | P3, P3r |
| B04 | **NC4**: registration open during reveals | 2 | 12 | 3 | 2 | 1 | late | P3, P3r |
| B05 | mutant: commit design, guard left out | 2 | 12 | 3 | 2 | 1 | commit + bug | P3, P3r |
| B06 | design, three revealers | 3 | 12 | 3 | 2 | 1 | commit | none |

The backlog's two negative controls are A05 (with F = 0, a liveness violation under one absent holder, the model's version of the 51.1% miss) and B03 (a randomness source the last revealer controls must violate P3). A09, A10, A11, B04 and B05 add one control for each remaining property.

Every invariant not listed as violated is predicted to hold. Any verdict that differs from its prediction is reported as a failed prediction, with its trace, and not explained away.

## Design theorems the runs instantiate

- **T1 (exclusive).** If `F ≥ K−1`, `MaxLat ≤ L−1` and `K·L ≤ W`, then P1a, P1b, P2, P2s and P4 all hold.
- **T2 (cumulative).** If `F ≥ K−1` and `(K−1)·L + MaxLat ≤ W−1`, then P1a, P1b, P2 and P4 hold. P2s needs `MaxLat ≤ L−1` as well.
- **T3 (absent holders).** Suppose every actor is willing and at most `A` are absent. If `F ≥ A`, `MaxLat ≤ L−1` and `(A+1)·L ≤ W`, then P1b holds.
- **T4 (seed).** Under the commit design with `c` withholders, at most `2^c` slot-1 holders are reachable, and the probability ratio is at most `2^c`.

TLC checks these at the run constants. The Hypothesis tests check T1–T3 on the reference implementation over 100,000 random configurations.

## Independent cross-checks (pass rules)

1. **Explicit-state checker.** `scripts/xcheck_bfs.py` re-implements both modules' `Init` and `Next` in plain Python, written from the TLA+ text and not from TLC output. Pass: for every run, its distinct-state count equals TLC's count-only run, and every invariant verdict equals TLC's.
2. **Reference implementation.** `scripts/slots_ref.py` is a concrete protocol: a SHA-256 lottery over an eligibility snapshot, an integer ledger and pool escrow. For every A-run it enumerates lottery orders, willing and absent sets, per-actor latencies 0..MaxLat, two same-tick schedules (landings first, submissions first) and both outcomes. For every B-run it enumerates the same universe. Pass: the same verdict as TLC for every property. If a verdict differs, that is reported, together with the schedule that explains it.
3. **Property tests.** `scripts/test_slots_ref.py` runs Hypothesis (derandomized) on 100,000 random configurations for T1–T3 and the ledger properties, plus seed tests. Pass: no counterexample.

The cross-check code is written after this commit and before it is compared with TLC.

## Sizing (frozen grid and rule)

- **Setting.** k = 5 at the 97W rung: `a` = 0.4892, full-fallback missed rate 3.477%.
- **Target.** Missed rate ≤ 3.977% (full fallback + 0.5 percentage points).
- **Primary latency sample.** 28 values: the 26 Bradbury validator-appeal filing delays of at most 30 s, plus the 2 studionet latencies (11 s and 12 s).
- **Sensitivity samples.**
  - Bradbury only.
  - Studionet only.
  - A constant 17 s, the slowest public-RPC transaction fetch seen in `gas-simulator-scenarios`.
- **Admission rule.** A submission sent at time `s` is admitted if it lands at `s + d` with `d < L` (exclusive rule) and `s + d < W`.
- **Grid.** `L` = 1..30 s, `F` = 0..4, `W` = 30 s, plus a search over `W` = 30..300 s.
- **Formulas.** In `prereg.json` (`sizing.formulas`).
- **Other rungs.** The same table is reported for every rung at k = 5, as context.

## Hypotheses

- **H1 (backlog).** With exclusive slots, no `(L, F)` meets the target inside 30 s at k = 5.
  - Prediction: H1 holds, and the best exclusive missed rate is between 10% and 25%.
- **H2.** With exclusive slots, the smallest window that meets the target is set by the slowest measured latency.
  - Prediction: W* is between 50 and 65 s.
- **H3.** A cumulative-right rule meets the target inside 30 s.
  - Prediction: it does, for L in 1..4 s with F = 4, at a missed rate of 3.477%, with some wasted submissions.
- **H4.** Under the commit design, one withholder at most doubles any actor's chance of slot 1 on the B01 universe.

**Decision rule.** If H1 holds, the report says which change meets the target at lower cost:

- the window (H2), costed as the extra seconds of window;
- the slot rule (H3), costed as the expected wasted submissions per decision.

Both are compared with today's race, which wastes 1.45 duplicates per appeal at 97W, k = 5.

## What would change the conclusions

- A TLC verdict that differs from its prediction on a design run (A01, A02, A08, A12, B01, B02, B06): the design as written fails, and the trace shows why.
- A failed cross-check: the counts or verdicts are not trusted until the difference is explained.
- A latency sample that is not representative of a holder filing at once (A-8). The sensitivity samples bound this.
