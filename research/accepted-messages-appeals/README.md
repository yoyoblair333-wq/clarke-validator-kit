# `on='accepted'` messages under real appeals: no duplicates, but orphans every time

**In plain English.** A GenLayer contract can send a message to another contract "on accepted", the moment its transaction is accepted and before the appeal window closes. The docs warn that an appeal can make that message arrive again, "up to ~6 times", and that a message an appeal makes invalid "cannot be taken back". I measured both on GenLayer studionet with 34 scored transactions and 28 + 8 real appeals. **The duplicate warning did not happen: in 28 appeals that kept the outcome, the network re-sent 0 messages (95% CI 0–12%). The orphan warning happened every time: in 8 of 8 appeals that overturned the outcome, the first execution's messages stayed delivered and the re-execution's messages were delivered on top (16 orphaned messages, 8 overturned approvals a plain receiver kept credited).** A receiver that deduplicates by "sender + message index", the usual advice, kept the wrong payload in 8 of 8 overturned cases. The small receiver library built here, `glonce`, ended with exactly the right state on the live run: 27 approvals credited for 27 parents whose final outcome approved, against 35 for a plain counter.

Date: 5 December 2026. Network: studionet (chain 61999, 20 validators), genlayer-py 0.19.2. Pre-registered in [`PREREG.md`](PREREG.md) (commit `0c43086`, before the first transaction) with one amendment (`bfaaeb5`). All 78 sent transactions and the 113 child transactions the network created are listed by hash in [`data/txlog.jsonl`](data/txlog.jsonl) and [`results/summary.md`](results/summary.md). Every number below is recomputed from the raw records by `python3 verify.py` (standard library only); independently verified.

## Key numbers

| | |
|---|---|
| Scored parent transactions | 34 (8 per arm A0–A3, 2 in A4), 34/34 qualified on the first try |
| Appeals that kept the outcome (A1, A2, A4) | 28 admitted, **0 messages re-sent** (Wilson 95% CI 0–0.121) |
| Accepted deliveries per message slot when the outcome was kept | **1** in 18/18 parents (1 or 2 appeals each) |
| Appeals that overturned the outcome (A3) | 8 admitted; re-execution delivered its own messages in **8/8** |
| Parents left with at least one orphaned delivery (A3) | **8/8** (95% CI 0.68–1.00); 2 orphans each (`ping:odd`, `approve`) |
| Most appeals one transaction accepted (A4) | **2**; the 3rd was refused with `CanNotAppeal` in 2/2 |
| Finalized-message control: exactly one `commit` with the final payload | **34/34** |
| Child created after the parent's acceptance | median 0.03 s (0.02–0.10 s, n = 76) |
| Child accepted after the parent's acceptance | median 3.8 s (1.4–10.8 s, n = 76) |
| Sink executed children in creation order; commit after every accepted child | 34/34 and 34/34 |
| Live receivers over all 35 parents the Sink saw | naive **35** credits · first-wins keyed: wrong payload kept in **8/8** overturned · glonce **27** = truth **27** |
| Message budget paid by an overturned parent | 0.48 GEN (4 messages) instead of 0.36 GEN (3): orphans are paid for |

## What was run

- [`contracts/emitter.py`](contracts/emitter.py) (the sender). `act(sink, switch)` reads whether `switch`'s balance is odd or even through Studio's JSON-RPC inside a non-deterministic block; validators agree only if they read the same parity. Then it bumps a counter `seq` and sends three messages to the Sink: slot 0 `deliver(seq, 0, "ping:<parity>")` on accepted (always), slot 1 `deliver(seq, 1, "approve")` on accepted (only if odd), and `commit(seq, <final list>)` on finalized (always).
- [`contracts/sink.py`](contracts/sink.py) (the receiver). Logs every delivery in execution order and feeds it to three receivers side by side: **naive** (`+1` per approve), **keyed** (first write wins on sender + seq + index) and **glonce** (below).
- **Keeping or overturning the outcome on purpose.** Each parent gets a fresh switch address with 1 wei (odd). Left alone, the appeal jury reads the same parity and the appeal fails (outcome kept). Funded 1 more wei after acceptance and before the appeal (even), the jury disagrees, the appeal succeeds and the transaction is re-executed with the other parity (outcome overturned). This is the technique of [`../gas-simulator-scenarios/`](../gas-simulator-scenarios/).
- [`scripts/run.py`](scripts/run.py) sends the arms round-robin (A0 no appeal, A1 one kept appeal, A3 one overturning appeal, A2 two kept appeals) until each had 8 qualifying parents, then A4 (appeal until refused). Parents go one at a time, each after the previous one finalized. [`scripts/analyze.py`](scripts/analyze.py) computes everything from `data/`.

## Predictions and outcomes

| Pre-registered prediction | Outcome |
|---|---|
| NC1: no appeal → 1 delivery per slot, no duplicates or orphans | **Held** 8/8 |
| H1: kept appeals re-send (point prediction from the pinned Studio source: 1 + appeals deliveries) | **Did not hold.** 1 delivery per slot in 8/8 (A1) and 8/8 (A2); 0 re-sends in 28 kept appeals |
| H2: an overturning appeal leaves ≥ 1 orphan (point: 2 orphans, `ping:even` delivered once) | **Held** 8/8, exactly as predicted |
| H3: exactly one finalized `commit` per parent, with the final payload | **Held** 34/34 |
| H4: at most 3 admitted kept appeals on studionet, below "~6" | **Held**: 2, then `CanNotAppeal` (2/2) |
| H5: the naive counter over-credits 1 per kept appeal and 1 per overturned parent; first-wins keeps the overturned payload | **Half held.** No over-credit from kept appeals (none were re-sent); +1 per overturned parent (8); first-wins wrong in 8/8 |
| H6: glonce applies 0 duplicates, leaves 0 overturned approvals credited, loses nothing, credits = parents finally approved; Python mirror = on-chain counters | **Held**: 27 = 27, 0 duplicates applied, 16 orphaned deliveries quarantined (8 approvals compensated), 8 final payloads applied at commit, mirror identical |

## Findings

1. **An appeal that keeps the outcome does not re-send accepted messages on today's studionet.** The validators of a failed appeal only re-check the leader's receipt; the transaction is not re-executed, and the 28 failed appeals created no new child transaction. The pinned Studio source (`c940729`, July 2026) says the opposite ("child emission happens on every acceptance round (including appeal re-acceptance)"), so the live network has changed since. The parent records now carry `fee_accounting.active_message_generation` with `acceptanceDispatched: true`, per-message `occurrences` ids and a `novelty` flag (`[false, false, true]` after a kept appeal: the two accepted messages were not new, only the finalized one was). That looks like a once-per-message dispatch guard. The mechanism is inferred from these fields, not from source.
2. **An appeal that overturns the outcome always leaves orphans, and they are paid for.** The first execution's messages had already run on the receiver (all 113 children finalized; none was cancelled), and the re-execution's messages ran as well. The sender's message budget was charged for all four messages (0.48 GEN instead of 0.36 GEN).
3. **"Deduplicate by parent and message index" is the wrong key.** After an overturned appeal, slot 0 arrived twice with different payloads (`ping:odd`, then `ping:even`). First-write-wins kept the overturned `ping:odd` for 8 of 8 parents. A receiver has to keep every payload variant per slot and let a finalized confirmation pick the winner.
4. **The "~6 times" figure has no basis on studionet.** At most 2 appeals fitted one transaction (20 validators), and they re-sent nothing. Whether a deployed network with a larger validator set behaves differently is not tested here.
5. **Timing and order were benign.** Children were created 0.02–0.10 s after the parent's acceptance and accepted 1.4–10.8 s after it; the Sink always ran them in creation order and always ran the finalized `commit` after every accepted delivery of that parent.
6. **Side observation (n = 1): a message without a budget can stall a contract's queue.** When the targeted fee estimate failed once (`execution failed`) the runner fell back to the static estimate, which carries no message budget. That parent stopped in REVEALING for over 10 minutes and was later `CANCELED` (record kept in `data/raw/unfinished_*.json.gz`). See Amendment 1.

## glonce: an exactly-once receiver for accepted messages

[`glonce/glonce.py`](glonce/glonce.py) is about 100 lines of plain Python (`json` only) over any string-to-string map, so the same code runs in tests and inside a contract over `TreeMap[str, str]`. [`contracts/sink.py`](contracts/sink.py) embeds it verbatim (checked by the tests and `verify.py`).

- **Sender:** keep a counter, bump it in the emitting method, and put `(seq, idx)` in every accepted message. An appeal re-execution starts from the same pre-state, so it re-creates the same `seq`. Also emit one `on='finalized'` message carrying the final `[[idx, payload], ...]`.
- **Receiver, on an accepted message:** `Glonce(store).accepted(sender, seq, idx, payload)` returns `new` (apply the fast-path effect), `duplicate` (ignore), `conflict` (same slot, different payload: do not apply) or `stale` (already committed: ignore).
- **Receiver, on the finalized commit:** `finalized(sender, seq, items)` returns `confirmed` (nothing to do), `orphaned` (applied but not final: compensate), `missing` (final but never applied: apply now) and a `quarantined` count.

Tests: [`tests/test_glonce.py`](tests/test_glonce.py) (16 stdlib tests: duplicates, conflicts, flips, commit before delivery, late delivery, duplicate commit, a 20-parent replay) and [`tests/test_contracts_direct.py`](tests/test_contracts_direct.py) (both contracts in genlayer-test 0.29.2 direct mode). On the live run glonce saw 70 new deliveries, 8 conflicts and 35 commits, compensated 8 overturned approvals, applied 8 final payloads at commit, and ended at the true count. Because studionet produced no exact duplicates, the duplicate path was exercised by the tests, not by the live run.

## How GenLayer could adopt this

1. **Docs:** [`docs-patch/0001-accepted-messages-measured.patch`](docs-patch/0001-accepted-messages-measured.patch) against `genlayer-docs@264e880` (applies cleanly with `git apply`). It replaces "up to ~6 times" with what was measured and the condition it depends on (kept vs overturned appeal), says orphans are certain on an overturning appeal, warns that sender + index is not a sufficient dedup key, and describes the provisional + finalized-commit pattern.
2. **Library:** ship `glonce` (or the same pattern) as a helper in the Python SDK or as a documented recipe next to `emit(on='accepted')`; the embedded copy in `contracts/sink.py` shows it runs in GenVM unchanged.
3. **Studio:** expose the message-dispatch guard (`active_message_generation`) in the docs so builders know which repeats the network suppresses, and refuse (or warn on) a transaction whose messages have no budget instead of leaving it in REVEALING.

## Limitations

- **Studionet only.** It runs Studio's consensus with 20 validators, a short appeal window and simulated validators. Clarke/Bradbury may re-send on kept appeals or allow more appeals; that is not tested.
- **One message shape.** Payloads were short strings and each execution sent at most two accepted messages to one receiver. An overturning re-execution that produces a byte-identical message was not tested, so whether the dispatch guard would suppress it is unknown. Two identical messages inside one execution were not tested either.
- **Validator appeals only.** Leader appeals (from UNDETERMINED) and timeout appeals were not run.
- **Small N.** 8 per arm; the 0/28 re-send rate has an upper 95% bound of 12%.
- **The cap mechanism is not established.** The third appeal was refused with `CanNotAppeal` both times; by my reading of the pinned source's capacity rule (19 of 20 validators used) it would have been allowed, so the live rule probably differs.
- **Source is older than the network.** `genlayer-studio@c940729` was the newest commit available; the live behaviour contradicted it on the main point (finding 1).

## Deviations

- **Amendment 1** (committed before any further scored run): the first A1 parent ran without a message budget after the targeted estimate failed; it stalled and blocked the first Emitter. Every later parent reused the pilot's targeted fee object, and a second Emitter (same source) was deployed. The stalled parent is reported, not scored; the one A0 parent already scored on the first Emitter stays scored.
- The pilot parent (`P_pilot`, one kept appeal) is reported and not scored; it already showed no re-send.

## Reproduce

```bash
python3 verify.py                                       # stdlib only: tests, recomputation, manifest
python3 -m unittest discover -s tests -p "test_glonce.py"
python3 scripts/analyze.py                              # rewrites results/ from data/
# optional, needs genlayer-test 0.29.2:
pytest -q tests/test_contracts_direct.py
# a new live run (genlayer-py 0.19.2; throw-away key role "accmsg-runner" in ~/.config/glkit/keys.json):
python scripts/run.py deploy && python scripts/run.py one P_pilot
python scripts/run.py plan && python scripts/run.py cap && python scripts/run.py collect
```

## Files

- `PREREG.md`: pre-registration and Amendment 1. `contracts/`: Emitter and Sink. `glonce/`: the library. `tests/`: unit and direct-mode tests.
- `scripts/run.py`, `scripts/lab.py`: send, appeal, collect (rate-limit aware). `scripts/analyze.py`, `scripts/receivers.py`: analysis and the Python mirror of the Sink.
- `data/runs.json`: every parent (arm, switch, appeal timeline, rounds). `data/txlog.jsonl`: every sent transaction hash. `data/raw/`: parents, children and both contracts' final state, as studionet returned them (gzip).
- `results/summary.json`, `results/summary.md`: all numbers and per-parent rows with hashes. `results/headline.json`: the README numbers `verify.py` checks.
- `docs-patch/`: the proposed docs change. `MANIFEST.sha256`: checksums of every file above.

---
Part of [clarke-validator-kit](../../README.md) · by Blair White / ForeignRiches Capital (Clarke validators "ForeignRiches Capital | I" and "| II").
