# Amendments to PREREG.md

The frozen PREREG.md (sha256 `ad1c56ba1bef7922d0030fc9b7069af1de53ebf85ed6b95146de43ab37d39b09`, commit `8e096346`) is unchanged. Changes made after it was pushed are listed here, with the date and the reason.

## A1 (December 5, 2026, before the first transaction): stricter scrubbing of saved records

`scripts/lab_deep.py` gained a second scrubbing pass, `scrub_deep`. It drops any key naming a model, provider, plugin or per-model token usage, and it blanks any string that names a model provider. The provider tokens are stored as sha256 hashes in `prereg/scrub_token_hashes.json`, so no provider name appears in the folder. `verify.py` checks every saved record for leftovers. This changes only what is stored about the validators. Votes, modes, addresses, timeout codes and every `fee_accounting` field are kept. The earlier study's 46 records keep all their `fee_accounting` keys after both passes.

## A2 (December 5, 2026, during the run): stuck transactions and fresh contract copies

S07r's first try (`0xbc3f1801…e596`) was sent at 22:02:07Z and entered `PROPOSING`. The leader's GenVM execution started and never ended, and Studio released the worker (`worker_id` null). The transaction was still `PROPOSING` at 22:25Z, more than twice Studio's 600-second execution deadline. Because studionet runs one contract's transactions in order, that transaction blocked every later scenario on `lab_fast`. web-render-rules met the same kind of stall the same day (its amendments A1, A3, A4).

I stopped the runner and made three changes:

- The stuck try is kept as a stub, `data/scenarios/S07r_try1.json`, with its hash. It has no record because none exists. It counts as a try and against the transaction budget.
- The fast scenarios move to a byte-identical copy of the contract, `lab_fast_copy2`. Its deploy counts against the cap.
- The runner now treats any try whose awaited status has not arrived after 1,500 s (2.5 × the deadline) the same way: it writes a stub, retires the contract and continues on a fresh copy. Before this change a stall would have crashed the run after an hour.

No scenario, lever, fee setting, qualifying rule, hypothesis or comparison rule changed. The hard cap of 70 still applies.

Later note to A2: the stuck S07r try finalized on its own at 22:32:53Z as `Accepted`, with no appeal, because the runner had already moved on. Its full record was then fetched and scrubbed. It is in `data/raw/S07r_try1.json` and is compared like every other try. It does not qualify as S07r, which has no appeal.

## A3 (December 5, 2026, after the data): a secondary "in order" view of the rounds

On studionet a chained validator appeal sits one logical round later than to_sim.py places it. Studio leaves an `empty_round` with no fee between two validator appeals (its fee code says so, `fees.py:877–879`). The simulator's own exporter also knows this numbering ("raw pointer 0 → 1 → 3", `scripts/07_generate_consensus_vectors.py`). to_sim.py was written for single appeals and numbers the simulator's rounds one after another.

Under the frozen rule, rounds are compared by index, so D1, D2 and D5 show round differences that are only numbering. I keep the frozen rule and its verdicts. Next to them I report a view I added after seeing the data: drop Studio's zero-fee `empty_round` entries and compare the remaining amounts in order (`sequence_match` in `results/`). Nothing is judged on that view. It shows which differences are numbering and which are money.
