# Appeal slots, specified: a model-checked design for lottery-assigned appeal slots with fallbacks, sized to the real appeal window

**In plain English:** Part 4 of GenLayer's research series proposes fixing duplicate and missed appeals with a lottery. Each would-be appellant gets a turn (a "slot"), and if the first one does nothing, the next one gets a turn. I wrote that idea down as a concrete protocol and checked it with a model checker (TLA+). The protocol covers who is eligible, where the randomness comes from, how slots time out, and how a pooled bond is held and refunded. As written, it meets all four safety and fairness requirements Part 4 left open:

- appeals do not go missing when holders are absent or bribed;
- an appeal is never filed twice;
- the last party to reveal randomness can at most double its chance of slot 1;
- pooled bonds are always refunded exactly.

**But in studionet's 30-second window, exclusive slots do not fit.** Measured filing delays run up to 12 seconds, and five such turns need about a minute. In 30 seconds the best exclusive design misses 17.9% of wrong verdicts at the 97W rung with 5 appellants, against 3.5% with unlimited time. A small rule change fixes it: a holder's turn opens on schedule but stays open until the window ends. That keeps the miss at 3.5–3.8% inside 30 seconds and wastes 66–72% fewer submissions than today's race. On Bradbury's 1,800-second window, plain exclusive slots fit as they are.

Independently verified: `python3 verify.py` (standard library only) re-derives every number below and prints N/N.

---

## What this is

`appeal-games-real-bonds` found that exclusive lottery slots with fallback remove every duplicate appeal without raising the missed rate. Part 4's Corollary D.4 calls this "a mechanism-design candidate, not a description of the current protocol". It also leaves "availability, bribery, fallback delay, and selection manipulation" as open design constraints (`part-4-multi-agent-appeal-games.txt:762–768`).

This study does three things:

1. **Writes the mechanism down** as a protocol: [`SPEC.md`](SPEC.md).
   - Eligibility comes from a registry snapshot taken at activation.
   - The seed comes from randomness committed before the decision, which today is the activation ECVRF output.
   - Slot order is a SHA-256 sort over the snapshot.
   - Slots are fixed-length, with fallbacks.
   - The contract admits one appeal per decision.
   - Pooled bonds sit in escrow, with a stated rule for the rounding remainder.
2. **Model-checks it in TLA+** against the four constraints: [`model/SlotAppeal.tla`](model/SlotAppeal.tla) and [`model/SlotSeed.tla`](model/SlotSeed.tla), 18 pre-registered runs.
3. **Sizes slot length `L`, fallback count `F` and window `W`** against submission latencies measured elsewhere in this repository. These are 26 Bradbury filing delays from [`appeal-window`](../appeal-window/) and 2 studionet latencies from [`gas-simulator-scenarios`](../gas-simulator-scenarios/). The slot-holder behaviour comes from [`appeal-games-real-bonds`](../appeal-games-real-bonds/).

Everything was pre-registered before the first TLC run: [`PREREGISTRATION.md`](PREREGISTRATION.md), commit `92d4b77`. Full results: [`RESULTS.md`](RESULTS.md).

## Findings

### 1. The design satisfies the four constraints, and every negative control fails as it should

TLC explored every lottery order, every set of willing and absent actors, every latency up to the bound, and every interleaving. **18 of 18 runs came out exactly as predicted.**

| Part 4 constraint | property | result on the design runs | negative control |
|---|---|---|---|
| availability (and bribery, modelled as absence) | P1a: if any present actor wants to appeal, one is admitted in the window. P1b: with everyone willing, up to `F` absent | holds when `F ≥ K−1`, latency < `L` and `K·L ≤ W` | **F = 0 with one absent holder → violated** (the model's version of the 51.1% miss) |
| no double filing | P2: at most one admitted appeal. P2s: no wasted duplicate | holds | today's open race → duplicates; no admit-once guard → two admitted |
| selection manipulation, last revealer | P3: at most `2^c` slot-1 holders reachable by `c` withholders. P3r: the realised holder is inside that set | holds (1 and 2 withholders) | **last revealer not committed → violated**; registration open during reveals → violated; guard removed → violated |
| pooled bonds | P4a: conservation. P4b: nothing stranded. P4c: exact refunds | holds | no rounding-remainder rule → 1 unit stranded |

The counterexamples are written out as plain-language timelines in [`data/timelines.md`](data/timelines.md). For example, the F = 0 control: "the pool holds slot 1 and is absent; everyone else wants to appeal; the window closes with no appeal."

### 2. The binding constraint is latency, not the lottery

The model draws the line exactly. With the exclusive rule, availability needs every holder's transaction to be included before its own slot closes. When latency can reach the slot length, a holder's appeal arrives just after its turn ends and is rejected. If every holder is that slow, nobody is admitted. A late appeal can also arrive after the next holder's was admitted, which brings a duplicate back.

### 3. Sizing: exclusive slots do not fit 30 seconds (H1 held)

Setting: 97W rung, 5 would-be appellants. Each appeals with probability 0.4892 when it holds the slot. The full-fallback missed rate with instant filing is 3.48%, and the pre-registered target is 3.98% or less.

| design | window | missed | wasted submissions per decision |
|---|---:|---:|---:|
| today's race (`appeal-games-real-bonds`) | — | 3.69% | 1.45 |
| exclusive slots, best (L = 9–10 s) | 30 s | **17.9%** | 0.10–0.19 |
| exclusive slots, smallest window that meets the target (L = 13 s, F = 4) | **61 s** | 3.83% | 0.004 |
| cumulative rights (L = 5 s, F = 4) | 30 s | 3.83% | 0.40 |
| cumulative rights (L = 4 s, F = 4) | 30 s | 3.48% | 0.50 |

- **Why exclusive slots fail at 30 s.** Five exclusive slots in 30 s are 6 s each, shorter than the slowest measured latencies, so willing holders miss their own turn. Slots that are long enough leave room for only three.
- **The smallest exclusive window** is set by the slowest latency:

  | latency sample | smallest window |
  |---|---:|
  | Bradbury only | 57 s |
  | pooled | 61 s |
  | studionet only | 65 s |
  | constant 17 s (slow public RPC) | 90 s |

- **The cumulative rule meets the target** at 30 s on every latency sample, and on every bond rung from 7W to 1537W.

### 4. The last revealer's bias is bounded and small

With the seed fixed before the decision, one withholder raises any actor's chance of slot 1 by at most 1.67–1.83× (exact, 3–5 eligible actors). That is within the union bound of 2×, the same bound [`pq-committee-vrf`](../pq-committee-vrf/) measured (1.94×). Registering identities after the seed is known, or revealing a value that was not committed, breaks the bound.

## Recommendations GenLayer could adopt

1. **If appeal slots are adopted, take the eligible set from a snapshot at activation and the seed from randomness committed before the decision.** The activation ECVRF output qualifies. Both negative controls show what goes wrong otherwise.
2. **Give every eligible actor a slot (`F = K−1`), and admit exactly one appeal per decision.** Fewer fallbacks leave willing appellants without a turn.
3. **On a 30-second window, use cumulative rights.** A holder's right opens at `(j−1)·L` and lasts until the window closes, with `L` of about 4–5 s. Exclusive slots need about 60 s.
4. **On a long window (Bradbury's 1,800 s), use exclusive slots with `L` above the slowest expected latency.** For example, `L` = 13–18 s, with `F` = `K−1`.
5. **Pool escrows need a written rule for the rounding remainder.** Without one, a unit is stranded on every uneven payout.

## Verification

| check | result |
|---|---|
| TLC, 18 pre-registered runs | as predicted: 18 / 18 |
| negative controls | 7 / 7 caught their target |
| independent Python state-space checker | 18 / 18 state counts equal; 114 / 114 invariant verdicts equal |
| reference implementation (SHA-256 lottery, integer ledger), exhaustive on the same constants | 95 / 96 verdicts with the pre-registered schedules; 96 / 96 with one added schedule (see [`RESULTS.md`](RESULTS.md) §3.2) |
| property tests (Hypothesis, 100,000 random configurations) | no counterexample |
| `verify.py` | see below |

## Files

| path | what |
|---|---|
| [`SPEC.md`](SPEC.md) | the protocol, frozen before checking |
| [`PREREGISTRATION.md`](PREREGISTRATION.md), [`prereg.json`](prereg.json), `PREREGISTRATION.sha256` | properties, runs, predictions, sizing grid, hypotheses |
| `model/` | the two TLA+ modules, and `cfg/` with one configuration per TLC invocation |
| `scripts/run_tlc.py` | runs TLC: one count-only run and verdict runs per configuration |
| `scripts/xcheck_bfs.py` | independent explicit-state checker |
| `scripts/slots_ref.py`, `scripts/test_slots_ref.py` | reference implementation and Hypothesis property tests |
| `scripts/sizing.py` | sizing and the exact seed-bias ratio |
| `scripts/timelines.py` | counterexamples as timelines |
| `scripts/extract_inputs.py`, `data/inputs/` | measured inputs, with source hashes |
| `data/tlc/` | TLC logs, `runs.json`, JSON traces |
| `data/xcheck.json`, `data/reference.json`, `data/property_tests.json`, `data/sizing.json`, `data/sizing.md`, `data/timelines.md` | results |
| [`RESULTS.md`](RESULTS.md) | full results, deviations, limitations |
| `verify.py`, `MANIFEST.sha256` | verification and file hashes |

## Reproduce

```
python3 scripts/extract_inputs.py
python3 scripts/run_tlc.py /path/to/tla2tools.jar /tmp/states    # about 4 minutes
python3 scripts/xcheck_bfs.py
python3 scripts/slots_ref.py                                     # about 1 minute
python3 scripts/test_slots_ref.py                                # needs hypothesis; about 7 minutes
python3 scripts/sizing.py
python3 scripts/timelines.py
python3 verify.py
```

**Limits.** This is a checked candidate, not GenLayer's design. The consensus contracts are private, so gas and storage are not measured. The model uses small constants. The latency sample is 28 values. See [`RESULTS.md`](RESULTS.md) §7.
