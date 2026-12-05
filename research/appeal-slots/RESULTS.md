# Results

Pre-registration: [`PREREGISTRATION.md`](PREREGISTRATION.md) and [`prereg.json`](prereg.json), committed in `92d4b77` before any TLC run. Protocol text: [`SPEC.md`](SPEC.md). TLC version 2026.12.03.193208; every run used `-Xmx2g`, `-workers 2`, and a states directory outside the repository that was deleted after the run.

## 1. Model checking: 18 of 18 runs as predicted

`data/tlc/runs.json`. "States" is the distinct-state count of the run's count-only run, which checks no invariants and keeps the deadlock check on. Every one of those runs completed with no deadlock.

| run | role | states | violated (TLC) | predicted | as predicted |
|---|---|---:|---|---|---|
| A01 | design (exclusive, 3 actors) | 3,576 | none | none | yes |
| A02 | design (exclusive, 4 actors) | 74,400 | none | none | yes |
| A03 | window too short for the last slot | 1,632 | P1a | P1a | yes |
| A04 | latency reaches the slot length | 1,224 | P1a, P1b, P2s | P1a, P1b, P2s | yes |
| A05 | **NC1**: F = 0, one absent holder | 1,824 | P1a, P1b | P1a, P1b | yes |
| A06 | fallbacks cover the absent, not every actor | 2,016 | P1a | P1a | yes |
| A07 | cumulative, latency reaches the stagger | 4,944 | P2s | P2s | yes |
| A08 | cumulative, latency below the stagger | 3,576 | none | none | yes |
| A09 | **NC-race**: today's open rule | 6,168 | P2s | P2s | yes |
| A10 | **NC-guard**: open rule, no admit-once guard | 5,376 | P2 | P2 | yes |
| A11 | **NC3**: pooled payout, no remainder rule | 3,576 | P4b | P4b | yes |
| A12 | design (cumulative, 4 actors) | 74,400 | none | none | yes |
| B01 | design (commit, one withholder) | 7,776 | none | none | yes |
| B02 | design (commit, two colluders) | 357,696 | none | none | yes |
| B03 | **NC2**: last revealer not committed | 8,928 | P3, P3r | P3, P3r | yes |
| B04 | **NC4**: registration open during reveals | 14,688 | P3, P3r | P3, P3r | yes |
| B05 | mutant: commit design, guard left out | 14,688 | P3, P3r | P3, P3r | yes |
| B06 | design (commit, three revealers) | 233,280 | none | none | yes |

Every invariant not listed as violated holds in its run.

**Property outcomes on the design runs.**

- **Exclusive rule** (A01, A02): with `F = K−1`, latency below the slot length and `K·L ≤ W`, all eight invariants hold under every lottery order, every willing set and up to `K−1` absent holders.
  - P1a, P1b: availability, bribery as absence.
  - P2, P2s: exclusivity.
  - P4a–c: pooled-bond conservation, nothing stranded, exact refunds.
- **Cumulative rule** (A08, A12): the same eight invariants hold.
- **Commit-design seed** (B01, B02, B06): P3 and P3r hold for one withholder among two or three revealers, and for two colluding withholders.

**Negative controls: 7 of 7 caught their target.**

| control | what it breaks | caught |
|---|---|---|
| NC1 (A05) | F = 0: liveness under one absent holder | P1a, P1b violated |
| NC2 (B03) | randomness the last revealer controls | P3 violated |
| NC4 (B04) | selection manipulation (late registration) | P3 violated |
| NC-race (A09) | today's open rule | P2s violated |
| NC-guard (A10) | the admit-once guard | P2 violated |
| NC3 (A11) | the remainder rule | P4b violated |
| mutant (B05) | the snapshot guard in the commit design | P3r violated |

NC1 and NC2 are the two the backlog asked for. The rest are one control for each remaining property.

**What the non-design runs show.**

| run | condition | what fails |
|---|---|---|
| A03 | window too short for every slot (`K·L > W`) | the actor holding the slot that never opens is shut out |
| A06 | `F < K−1` | P1b survives one absent holder, but an actor without a slot is shut out (P1a) |
| A04 | latency reaches the slot length under the exclusive rule | availability fails three ways: every holder can land just after its slot closes |
| A04 | the same | a holder's late landing can arrive after the next holder's appeal was admitted |
| A07 | latency reaches the stagger under the cumulative rule | availability survives, because a right never expires before `W`; duplicates come back |

**Two identities in the counts.**

- A01 and A08 have the same 3,576 states, and A02 and A12 the same 74,400. When latency is below the slot length, no holder can land after its exclusive slot closes, so the exclusive and cumulative rules allow the same behaviours. The cross-check below reproduces these counts independently.
- A11 has the same 3,576 states as A01, because the remainder rule changes balances only at settlement.

## 2. Counterexamples as timelines

All 17 traces are in [`data/timelines.md`](data/timelines.md), rendered from `data/tlc/*.trace.json` with `scripts/timelines.py`. The ones that matter for the design:

**A05 / P1b: no fallback (NC1).** Lottery: the pool holds slot 1; the two other actors hold slots 2 and 3. Everyone wants to appeal. The pool is absent (offline, or paid to sit out). With F = 0 only slot 1 exists. Nothing happens, and the window closes at t = 6 with no appeal. This is the model's version of the 51.1% miss at 97W in `appeal-games-real-bonds`: one unavailable holder and the decision goes unappealed.

**A04 / P2s: the exclusive rule needs latency below the slot length.** At t = 0 the pool (slot 1) sends its appeal. It is still in flight when its slot closes at t = 2. At t = 2 actor 2 (slot 2) sends, and its appeal is included at once and admitted. The pool's appeal is then included, after another was admitted: rejected, bond refunded. In the A04 / P1b trace every holder's appeal lands just after its own slot closes, and nobody is admitted.

**A07 / P2s: the cumulative rule's price.** The pool sends at t = 0. Actor 2's right opens at t = 2, and it sends because nothing has been admitted yet. The pool's appeal is admitted at t = 2, and actor 2's is then rejected as a duplicate. Availability is kept: a right never closes before the window does.

**A09 / P2s: today's rule (NC-race).** The pool and actor 2 both send at t = 0. The pool is admitted, and actor 2's appeal is a wasted duplicate. **A10 / P2: no admit-once guard (NC-guard).** Both appeals are admitted.

**A11 / P4b: no remainder rule (NC3).** The pool (contributions 1 and 2, bond 3) wins. The payout is 3 + ⌊1.5 × 3⌋ = 7. The pro-rata floors are 2 and 4, so 1 unit stays in the pool's bond lock after settlement. Funds are still conserved (P4a holds); they are stranded.

**B03 / P3: a last revealer that is not committed (NC2).** Honest value 0. The adversary, revealing last, can add any value 0..11, which reaches slot-1 holders {1, 2, 3}: three holders, more than 2^1. Under the commit design it could add only its committed value or 0.

**B04 / P3 and P3r: late registration (NC4).** Honest value 4, adversary's committed value 0. Registering 0, 1 or 2 sybil ids after the seed is known moves slot 1 among ids {1, 2, 5}. In the P3r trace the adversary registers sybil id 4 during the reveals, and the draw gives slot 1 to that sybil, which the commit design could never select.

## 3. Independent cross-checks

**3.1 Explicit-state checker** (`scripts/xcheck_bfs.py` → `data/xcheck.json`). Both modules re-implemented in Python from the TLA+ text.

- Distinct-state counts: 18 of 18 equal TLC's.
- Invariant verdicts: 114 of 114 equal TLC's (96 property verdicts and 18 TypeOK checks).
- Deadlocks: 0.

**3.2 Reference implementation** (`scripts/slots_ref.py` → `data/reference.json`). A concrete protocol: SHA-256 lottery, eligibility snapshot, integer ledger with named accounts, pool escrow. Exhaustive on every run's constants, from 288 scenarios (B03) to 368,640 (A02, A12).

| comparison | agreement with TLC |
|---|---|
| pre-registered schedules | 95 of 96 property verdicts (TypeOK has no counterpart in the protocol) |
| with one schedule added after the comparison | 96 of 96 |

- **The disagreement: A04 / P2s.** TLC finds the duplicate (trace above): actor 2's zero-latency appeal is included before the pool's appeal, which was sent earlier. The reference implementation's two pre-registered schedules include same-tick landings in the order they were sent, so they never produce it.
- **The added schedule.** "Most recently sent lands first" is what a block that orders by fee rather than by arrival does. With it the reference implementation finds the duplicate, and agreement is 96 of 96.
- **What this means.** The pre-registered comparison failed on one verdict, and the cause is the reference implementation's schedule coverage, not the model. It is also a design point. Under the exclusive rule, "latency < L" must hold for inclusion order too, and block builders can reorder same-block transactions.

**3.3 Property tests** (`scripts/test_slots_ref.py`, Hypothesis 6.170.29, derandomized → `data/property_tests.json`).

- 100,000 random configurations, with K = 2..6, any F, L, W, latency, lottery order, willing and absent sets, payout ratio and same-tick schedule. No counterexample.
- P2 and P4a–c held on all 100,000.
- How often each theorem's premise held, with its conclusion holding every time:
  - T1 (exclusive): 4,972;
  - T2 (cumulative): 12,921, and 5,378 for its P2s clause;
  - T3 (absent holders): 1,499.
- The two seed tests also passed: 2,000 cases of the withholding bound with late registrations ignored, and the free-value control reaching all 5 actors.

## 4. Sizing against measured latencies

[`data/sizing.json`](data/sizing.json), [`data/sizing.md`](data/sizing.md), from `scripts/sizing.py` (exact rational arithmetic).

**Setting.** 97W rung, k = 5 would-be appellants, `a` = 0.4892 (from `appeal-games-real-bonds`). Full fallback with instant filing misses 3.477%. The target is 3.977% or less.

**Latency sample.** Pooled, n = 28:

- 26 Bradbury validator-appeal filing delays of at most 30 s: 3–11 s, median 6 s;
- 2 studionet latencies: 11 s and 12 s.

### 4.1 Exclusive slots in a 30-second window (H1: holds)

No (L, F) meets the target. The best is **17.9%** missed (L = 9–10 s, F ≥ 2): five times the full-fallback rate.

- **The trade-off.** A slot short enough for five to fit in 30 s (L = 6) is shorter than the slowest measured latencies, so a willing holder often lands after its own slot closes. At L = 6 the miss is 34.4%. A slot long enough for every latency (L = 13) leaves room for only three slots, and the third is cut short, so the miss is 24.7%.
- **Prediction.** H1 was predicted to hold with a best rate between 10% and 25%. Both parts held.

| L (s), F = 4 | exclusive: missed | exclusive: wasted per decision |
|---:|---:|---:|
| 4 | 76.4% | 1.97 |
| 6 | 34.4% | 1.01 |
| 7 | 22.1% | 0.54 |
| 9 | 17.9% | 0.19 |
| 10 | 17.9% | 0.10 |
| 13 | 24.7% | 0.11 |

### 4.2 The smallest window for exclusive slots (H2: holds)

**W\* = 61 s** (L = 13 s, F = 4, the fifth slot cut to 9 s), missing 3.83% with 0.004 wasted submissions per decision. The slowest latency sets it, as predicted: one slot must cover the 12-second studionet latency. Predicted band: 50–65 s.

| latency sample | W\* (exclusive) |
|---|---:|
| pooled | 61 s |
| Bradbury only | 57 s |
| studionet only | 65 s |
| constant 17 s (slow public RPC) | 90 s |

### 4.3 A cumulative-right rule inside 30 s (H3: holds)

With F = 4, slot `j`'s right opens at `(j−1)·L` and lasts until the window closes. This meets the target at W = 30 s for L = 1–5 s.

| L (s), F = 4 | cumulative: missed | wasted submissions per decision |
|---:|---:|---:|
| 1 | 3.48% | 1.46 |
| 2 | 3.48% | 1.08 |
| 3 | 3.48% | 0.75 |
| 4 | 3.48% | 0.50 |
| 5 | 3.83% | 0.40 |
| 6 | 5.69% | 0.31 |

- **Prediction.** H3 was predicted for L = 1–4. L = 5 also meets the target, because the fifth holder's right is shortened to 10 s, which most latencies fit.
- **Sensitivity.** The rule meets the target at 30 s on every latency sample:
  - L ≤ 5 s on the Bradbury-only sample;
  - L ≤ 4 s on the studionet-only sample;
  - L ≤ 3 s with the constant 17 s.

### 4.4 What the cumulative rule costs

Today's race at 97W, k = 5 misses 3.69% and wastes **1.45** duplicate submissions per decision. The cumulative rule at L = 4–5 s wastes 0.40–0.50, which is 66–72% fewer, at about the same missed rate.

**Every rung, k = 5, pooled sample** (`sizing.json`, `rungs_pooled`):

| bond | full-fallback missed | race duplicates / decision | exclusive, best at 30 s | exclusive W\* | cumulative L = 4, F = 4 at 30 s: missed / wasted |
|---|---:|---:|---:|---:|---|
| 7W | <0.01% | 3.53 | 0.02% | 30 s | <0.01% / 1.08 |
| 13W | <0.01% | 3.52 | 0.14% | 30 s | <0.01% / 1.05 |
| 25W | <0.01% | 3.27 | 0.87% | 33 s | <0.01% / 0.97 |
| 49W | 0.18% | 2.49 | 4.67% | 45 s | 0.18% / 0.78 |
| 97W | 3.48% | 1.45 | 17.87% | 61 s | 3.48% / 0.50 |
| 193W | 24.86% | 0.46 | 47.91% | 64 s | 24.86% / 0.18 |
| 385W | 63.09% | 0.07 | 77.87% | 64 s | 63.09% / 0.03 |
| 769W | 89.70% | 0.005 | 94.21% | 57 s | 89.70% / 0.002 |
| 1537W | 98.41% | 0.0001 | 99.12% | 35 s | 98.41% / <0.001 |

The cumulative rule meets each rung's own target at 30 s on every rung. On every rung it wastes fewer submissions than the race.

### 4.5 Bradbury's 1,800-second window

Exclusive slots fit with room to spare. L = 13 s and F = 4 use 65 s and miss exactly the full-fallback 3.477% on the pooled, Bradbury and studionet samples. For the 17-second RPC case, L = 18 s uses 90 s.

### 4.6 Which change (pre-registered decision rule)

H1 holds, so either the window or the slot rule has to change for studionet's 30 s.

| change | missed (97W, k = 5) | cost |
|---|---:|---|
| keep exclusive slots, lengthen the window to 61 s | 3.83% | +31 s before finality, on every transaction, appealed or not |
| keep the 30 s window, use the cumulative rule (L = 5 s, F = 4) | 3.83% | 0.40 wasted submissions per decision; only appellants pay it, as gas on reverted calls |

The window costs every user; the slot rule costs only would-be appellants, and fewer of them than today. The slot rule is the cheaper change for a 30-second window.

Where the window is already long, as on Bradbury, keep the exclusive rule: it wastes almost nothing.

## 5. Seed bias (H4: holds)

On the B01 universe (two revealers, values uniform mod 12, slot 1 = seed mod |E| + 1), one withholder raises its best target's chance of slot 1 by at most:

| \|E\| | maximum ratio |
|---:|---:|
| 3 | 5/3 (1.67×) |
| 4 | 7/4 (1.75×) |
| 5 | 11/6 (1.83×) |

All three are within the union bound of 2. This is the same bias `pq-committee-vrf` measured for its beacon (1.94× worst case on Bradbury's stake table), and the same reason applies: a withholder picks the better of two seeds. A party controlling `c` inputs is bounded by `2^c` (B02 checks `c = 2`). Striking withholders, as v0.6 already does, is what keeps `c` small.

## 6. Deviations from the pre-registration

1. **The reference implementation's pre-registered schedules missed one TLC verdict** (A04 / P2s). Agreement was 95 of 96. An added schedule (most recently sent lands first) gives 96 of 96. Both results are in `data/reference.json`, under `preregistered` and `posthoc_three_schedules`.
2. **A bug in the reference implementation, found and fixed before it was compared on the seed runs.** On its first run, `reach_seed` gathered reachable holders across all registration counts, instead of within one count. That gave spurious P3 violations on B01, B02 and B06. The fixed version agrees with TLC on all six seed runs. The bug was in the reference code, not in the model or the design.
3. **`scripts/run_tlc.py` was amended after the first runs, in two ways that do not touch results.**
   - It passes `-noGenerateSpecTE`, because TLC 2026.12 otherwise writes trace-replay modules into `model/`.
   - It keeps the logs machine-independent: it drops the JVM's echo of environment options and replaces local paths with placeholders.

   The final clean run used the amended script. Its counts and verdicts equal the first run's. `verify.py` lists the file as amended against `PREREGISTRATION.sha256`.
4. **H3's L range.** The prediction was L = 1–4. The result is L = 1–5, because the shortened fifth right still fits most latencies at L = 5.
5. **One Hypothesis test was removed before the final run.** It was a seed test whose assertion could not fail. The test count in `data/property_tests.json` is for the final run.

## 7. Limitations

- **This is a design.** GenLayer's consensus contracts are private. Labs may have a design of its own. Gas and storage are estimated in `SPEC.md` §7, not measured.
- **Small constants.** The model checks 3–4 actors, windows of 4–8 ticks and 2–3 revealers. T1–T3 are supported at larger sizes only by the 100,000 property tests on the reference implementation, not by a proof.
- **The latency sample is small and mixed.** 26 Bradbury block-timestamp delays from appellants who look automated, plus 2 studionet records. The 30-second window is studionet's; Bradbury's is 1,800 s. A slower appellant population moves W\* up (17 s gives 90 s) and narrows the cumulative rule's L range (17 s gives L ≤ 3).
- **`a` is borrowed.** The share of types who appeal when they hold a slot comes from `appeal-games-real-bonds`'s myopic slot arm with independent types. The sizing inherits that model's assumptions.
- **Same-tick ordering is adversarial in the model.** A real chain's ordering may be friendlier or worse. The reference implementation's added schedule shows that the order matters for duplicates under the exclusive rule.
