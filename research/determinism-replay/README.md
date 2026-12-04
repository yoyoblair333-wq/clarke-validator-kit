# Does GenLayer's deterministic code really reproduce? A replay audit of studionet

**GenLayer lets validators disagree inside non-deterministic blocks (web fetches, LLM calls) but requires everything else in a contract to give the same result on every machine. This study tests that requirement by replay. I took finalized studionet transactions, loaded each one's exact pre-execution storage, fed the leader's recorded non-deterministic outputs back in, re-executed the contract in the genlayer-test direct-mode SDK and compared the result bytes and Studio's state hash with what the chain stored. 1,451 of 1,465 replays reproduced byte for byte; none of the 14 differences comes from contract code. On chain, 94,274 agreeing validator receipts with a recorded state hash match their leader in every case. I then perturbed the string hash, the clock and the random seed to find code that is deterministic only because GenVM pins those inputs, and scanned 5,134 contract sources for the constructs behind it.**

Date: December 3, 2026. Network: GenLayer studionet (`https://studio.genlayer.com/api`, chain id 61999). Code: [`scripts/`](scripts/). Data: [`data/stats.json`](data/stats.json), [`data/replay_transactions.csv`](data/replay_transactions.csv), [`data/static_scan_by_source.csv`](data/static_scan_by_source.csv). Reproducers: [`contracts/`](contracts/). Tests: [`tests/`](tests/) (19, offline). No contract or wallet is named in the data: sources are labelled `S001`, `S002`, ... in the order of their hash, and no source code is republished.

## Key numbers

| | |
|---|---:|
| Finalized deploys and calls collected (May 2025 to Dec 2026) | 45,870 |
| ...of which leader-only (never re-executed by a validator) | 3,907 (8.5%) |
| Validator receipts: agree / disagree / timeout / idle (cancelled) | 122,742 / 8,175 / 212 / 34,393 |
| `deterministic_violation` votes | **0** |
| Agree receipts whose result bytes equal the leader's | 122,742 of 122,742 |
| Agree receipts whose state hash equals the leader's (where recorded) | 94,274 of 94,274 |
| Disagree receipts carrying GenVM's non-deterministic-disagreement flag | 6,936 of 8,175 (the other 1,239 are from May 2025 to March 2026, before the flag) |
| Transactions replayed locally (980 sources, 1,206 contracts) | 1,465 |
| **...reproduced exactly (result bytes and Studio state hash)** | **1,451 (99.0%)** |
| ...differences caused by contract code | **0** |
| Replays perturbed (string hash / clock +37 s / random seed) | 1,196 each |
| ...changed by a different string hash or random seed | 0 / 0 |
| ...changed by moving the clock 37 seconds | 67 (59 sources) |
| Unique contract sources scanned | 5,134 |
| ...with a construct whose value depends on the interpreter build (hash, set order, `id`, random, environment) | 111 (2.2%) |
| ...that put interpreter-owned text or float formatting into results (exception text, float text, Unicode database) | 987 (19.2%) |
| ...that read the clock in deterministic code | 917 (17.9%) |
| Existing `genvm-linter` 0.11.0 checks that fire on the seven reproducers | 1 of 7 (a `random` import warning) |

## Summary

1. **Nothing on record diverged in deterministic code.** Studio re-executes every validator and votes `deterministic_violation` when a validator's execution result, state hash or emitted messages differ from the leader's (genlayer-studio `backend/node/base.py`, `_set_vote`). Across 45,870 finalized transactions there is not one such vote, and every agreeing receipt carries the leader's exact result bytes. All disagreement on record is of the expected kind: inside non-deterministic blocks.
2. **An independent replay agrees.** Re-executing 1,465 transactions outside GenVM, on a different interpreter, with only the leader's recorded non-deterministic outputs as input, reproduced 1,451 exactly, including all 132 that consumed recorded web or LLM outputs. The 14 differences are all on the harness side (section 4).
3. **Determinism on studionet is partly borrowed from GenVM.** GenVM answers every clock with the transaction's timestamp, seeds `random` from a hash of the message, uses an unsalted 32-bit FNV string hash, and runs Python in WebAssembly with software floats, so `hash()`, set order, `id()` and `repr()` are fixed. Code that depends on those inputs is consistent across Studio's validators, which all run the same GenVM build, but gives different answers on any other interpreter. Standard CPython (what `genlayer-test` direct mode runs) never matches GenVM's `hash('hello')` and, in four of five seeds tested, not its set order either.
4. **Clock dependence is common and real; hash and random dependence is rare and was not exercised.** 67 replayed transactions in 59 sources change their stored state when the clock moves 37 seconds. No replayed transaction changed under a different string hash or random seed, although 48 replayed sources contain `hash()` or set-order constructs; their recorded transactions did not reach those lines. The minimal reproducers in [`contracts/`](contracts/) confirm each mechanism by an actual replay mismatch.
5. **The test tooling is more permissive than the network.** Seven deploys that the network rejected as `invalid_contract` ran fine in the direct-mode SDK, mostly because of a runner header the network did not accept (no `Depends`, a `Providers` key, or the header not on line 1).
6. **A lint rule would catch most of this before deployment.** The current `genvm-linter` passes six of the seven reproducers. Section 8 proposes rules, with the prevalence each would have had on studionet.

## 1. Network and data

**Which network.** The repository's [studio-ecosystem](../studio-ecosystem/) census (3,754 sources) is of *Studio Next* (`explorer-studio-next.genlayer.com`). Its sources are not stored in this repository, and that explorer is not reachable from the environment used here (the egress proxy refuses the host). Studionet, at `studio.genlayer.com/api`, is a different deployment: the Wizard of Coin contract from that census does not exist there (`gen_getContractCode` answers "not found"). Everything below is studionet, and the source corpus is collected afresh.

**RPC methods used** (checked against genlayer-studio at commit `c940729`, `backend/protocol_rpc/rpc_methods.py`, and by calling each one):

| Method | What it returns | Used for |
|---|---|---|
| `sim_getTransactionsForAddress(addr)` | every transaction from or to an address, full records, **including the pre-execution contract snapshot** | crawl, replay inputs |
| `gen_getContractCode(addr)` | deployed source (base64); case-sensitive address | corpus |
| `gen_getContractNonce(addr)` | number of transactions to a contract | size check before a crawl step |
| `eth_getBlockByNumber(n)` | transactions whose accepted timestamp is second *n* (Studio's "blocks" are seconds) | unbiased sample |
| `eth_getTransactionByHash(h)` | full record without the snapshot | sample |
| `gen_getStudioTransactionByHash(h, true)` | record with the snapshot, without `created_at` | sample |

There is no `gen_getContractState`; the state is reached through the snapshot. Each record stores the leader's `result` (one result-code byte, then calldata or text), `eq_outputs` (the leader's output of each non-deterministic block, in order), and a `contract_state_hash` per receipt. I confirmed that this hash is `sha256(json.dumps(state, sort_keys=True, separators=(",", ":")))` over the post-execution storage `{base64(slot): base64(bytes)}`, as in genlayer-studio `backend/node/types.py`: for consecutive transactions to the same contract, the hash of the next transaction's pre-state equals the previous transaction's stored hash.

**Collection** ([`scripts/collect.py`](scripts/collect.py), [`scripts/sample_blocks.py`](scripts/sample_blocks.py)):

- *Crawl.* A snowball over the address graph from the 26 studionet addresses already named in this repository plus the 23 addresses found by a first block sample. 7,675 addresses visited (3,652 contracts, 4,023 wallets), 735 left in the queue when the time budget ran out. Contracts with more than 150 transactions and wallets with more than 200 were not expanded, and responses over 60 MB were dropped (memory guard). It reached 45,745 finalized deploys and calls from May 2025 to December 2026.
- *Block sample.* 1,500 seconds drawn uniformly from the 45 days ending December 4, 2026 04:00 UTC (5 probes failed). 117 seconds held a transaction, 126 transactions in all. Each accepted transaction is equally likely to be drawn. The same counts estimate **about 330,000 accepted transactions in those 45 days** (95% interval 270,000 to 385,000), so the crawl, which holds about 6,500 from that period, saw roughly 2% of recent traffic. 123 of the 125 sampled deploys and calls were not in the crawl. The sample is what keeps the replay from being only a picture of the crawl's corner of the network.
- *Snapshot retention.* Studionet keeps pre-execution snapshots only for recent calls: the oldest call with one is from **October 20, 2026**. Older calls (33,178 records) cannot be replayed; the on-chain audit still covers them.

## 2. What the chain already checks

Studio re-executes each seated validator and assigns its vote in `_set_vote`: `disagree` when GenVM reports a non-deterministic disagreement (`nondet_disagree`), `deterministic_violation` when the execution result code, the state hash or the pending messages differ from the leader's, otherwise `agree`. The return bytes are not part of that comparison. In Studio all validators run in the same backend with the same GenVM build; they differ only in their LLM configuration, which is all their `node_config` records.

| Validator receipts, 45,870 finalized transactions | Count |
|---|---:|
| agree | 122,742 |
| disagree, with the non-deterministic flag | 6,936 |
| disagree, without it (May 2025 to March 2026) | 1,239 |
| timeout | 212 |
| idle (cancelled once the outcome was fixed; see [studio-validators](../studio-validators/)) | 34,393 |
| deterministic_violation | 0 |

- **Agree receipts.** All 122,742 carry the leader's exact result bytes, so a divergence in the return value alone, which `_set_vote` would not catch, did not happen either. 94,274 record a state hash (older records do not), and all equal the leader's.
- **Disagree receipts without the flag** come only from the earlier periods. 1,036 have the leader's exact result and state (both errored), 144 are a validator error against a leader success, and 59 are two errors with different text; all 1,239 have the leader's state hash. They reflect older vote logic and say nothing about a deterministic divergence.
- **Leader-only transactions** (3,907, 8.5%) were never re-executed by anyone. 37 of them are in the replay below, and all 37 reproduced.

Classified as the study asks: **reproduces exactly** is every agreeing receipt; **differs only inside non-deterministic blocks** is the 6,936 flagged disagree receipts, which is the expected case; **differs in deterministic code** is zero.

## 3. Replay method

[`scripts/replay_worker.py`](scripts/replay_worker.py) replays one transaction like this:

1. **Code at execution time.** The contract's code is read from the code slot of the pre-state (`sha3_256(0^32 ‖ u32le(1))`), so upgrades are handled; deploys use the deployed payload.
2. **State.** The exact pre-state is loaded slot by slot into a store with Studio's semantics. Reads never create slots. Writes are zero-extended to whole 32-byte pages, and empty writes create nothing. I found both rules by diffing replayed against stored states; without them almost every state hash differs.
3. **Message.** Sender, contract address, value, chain id 61999, `is_init`, and the transaction's `created_at` as the datetime, which is what Studio passes to GenVM (`backend/node/base.py`). `datetime.now()` and `time.time()` return that datetime, as GenVM's `clock_time_get` does.
4. **Non-deterministic blocks.** `gl.vm.run_nondet`, `run_nondet_unsafe`, their `.lazy` forms and the raw `RunNondet` host call are replaced by the leader's recorded `eq_outputs`, decoded by the SDK's own `_decode_sub_vm_result`. Web and LLM calls are never made. A replay that asks for more blocks than were recorded is reported as such; none did.
5. **Dispatch** as GenVM's Python runner does: `Root.get()`, `lock_default()` on deploy, `get_contract_instance`, then the method named in the calldata (newer clients put it under the `""` key).
6. **Outcome.** `0x00` + calldata of the return value, `0x01` + `UserError` text, or `0x02 exit_code 1` for an uncaught exception, the string GenVM stores. On error the state rolls back. The exception is a failed deploy: one that raises `UserError` keeps the code slot and the locked-slot list written before `__init__`, and one that crashes keeps everything written before the crash. Both rules reproduce every failed deploy in the sample whose failure stage matches GenVM's.
7. **Compare** the result bytes and `sha256` of the post-state with the leader's.

The SDK is the Python standard library of the GenVM v0.2.16 release, run by `genlayer-test` 0.29.2 direct mode on host CPython 3.13, not the WebAssembly GenVM. That is deliberate: it is the environment contract authors test in, and a second interpreter is what exposes code that is deterministic only because GenVM pins its inputs. The exact-reproduction rate measures how far this tooling can be trusted as a replay.

**Selection** ([`scripts/replay.py`](scripts/replay.py)). 10,145 finalized transactions in 4,130 sources were replayable (code known, snapshot retained, not triggered by another transaction). I replayed every source with a block-sampled transaction (32), every source the static scan flags for a replay-testable hazard (831), and 400 others drawn at random (seed 11), up to four transactions per source evenly spaced in time, plus every block-sampled transaction: 1,842 transactions. 1,129 of the 1,465 that ran are deploys and 336 are calls, because calls need a retained snapshot.

## 4. Replay results

| Outcome | Transactions |
|---|---:|
| Ran | 1,465 |
| ...exact: result bytes and state hash | **1,451** |
| ...result exact, but the chain recorded no state hash | 6 |
| ...chain rejected the contract at load (`invalid_contract`), the SDK ran it | 7 |
| ...result exact, state differs; the call emitted a message, which the harness does not model | 1 |
| Not run: runner alias `py-genlayer:test` / `latest` (no fixed SDK to load) | 304 |
| Not run: runner hash not in the v0.2.16 release | 24 |
| Not run: cross-contract read (the other contract's state is not loaded) | 17 |
| Not run: other | 1 |
| Harness error: the v0.2.16 SDK cannot load the contract | 31 (the chain also failed 22 of them) |

By how they were selected, 99 of 100 block-sampled transactions, 345 of 352 from randomly drawn sources and 1,007 of 1,013 from flagged sources reproduced exactly. All 132 replays that consumed recorded web or LLM outputs, and 20 of the 21 that emitted messages, reproduced.

**The 14 differences are all on the harness side.**

- **Invalid at load (7 transactions, 5 sources).** The network stored `0x02 invalid_contract` and only the code slot. The direct-mode SDK accepted all five. Four have a header the network apparently does not take: no `Depends` line at all, a `"Providers"` key inside the header, or the header on line 2 under a version comment. The fifth has a standard header, and I could not find the cause.
- **No recorded state hash (6).** Older records; the result bytes match.
- **Message emitted (1).** The call's state hash differs after it emitted one message. The harness acknowledges messages without modelling what the host writes for them; 20 other message-emitting calls reproduced.

## 5. Perturbation: what the deterministic paths depend on

For 1,196 exactly reproduced transactions (up to two per source, 974 sources) I replayed again with one input changed: `PYTHONHASHSEED=1` instead of 0 (a different string hash, as a different interpreter build has), the clock moved +37 seconds, and `random` reseeded. A change in the result or the state hash means the deterministic path depends on that input, which is a confirmed replay mismatch and not a pattern match.

| Input changed | Result or state changed | Sources | Statically flagged |
|---|---:|---:|---|
| String hash | 0 | 0 | 48 replayed sources are flagged `SET_ORDER` or `BUILTIN_HASH`; none of their recorded transactions reached those lines |
| Clock +37 s | 67 (63 state only, 4 result and state; 16 deploys, 51 calls) | 59 | 52 flagged `WALL_CLOCK`; the other 7 read `gl.message_raw["datetime"]` directly |
| Random seed | 0 | 0 | 3 replayed sources flagged; not exercised |

Clock dependence is the expected kind: deadlines, "created at" fields, expiry checks. The point is what that clock is. GenVM returns the transaction's timestamp for every clock in both modes (GenVM spec, `02-wasip1.rst`, `clock_time_get`). In Studio that is `created_at`, set when the transaction is submitted, not when it executes. A "deadline passed" check is therefore judged against submission time, and a transaction queued behind others runs with a time that may be minutes old. No validator disagrees about it, but authors should know which time they are reading.

**Hash and set order on GenVM.** GenVM's own golden tests (genlayerlabs/genvm `abb71bf`, `tests/cases/stable/agentic/wasi/hash_random` and `set_order`) record `hash_algorithm=fnv`, `hash_bits=32` and `PYTHONHASHSEED` unset inside GenVM. They also fix the set `{'apple', …, 'grape'}` to the order `['grape', 'fig', 'cherry', 'date', 'apple', 'elderberry', 'banana']` and `hash('hello')` to `1674927396`. Host CPython uses `siphash13`: in five seeds it never matched GenVM's `hash('hello')` and matched the set order in at most one ([`tests/test_determinism.py`](tests/test_determinism.py), `test_host_cpython_disagrees_with_genvm_on_set_order_and_hash`). A contract whose output depends on set order passes its direct-mode tests with one answer and stores another on chain. It also gives a third answer on any future GenVM build that changes the string hash, and in a network whose validators upgrade one at a time, that would be a real `deterministic_violation`.

**Random.** In deterministic mode GenVM's `random_get` is MT19937 seeded with `sha3-256` of the VM's stdin, the encoded message (spec, `random_get`; `executor/src/wasi/preview1.rs`). Every validator therefore draws the same number for the same transaction, which is why such contracts do not fork. But the draw is a function of the message: sender, calldata, value and the submission timestamp. It is not hidden from whoever can shape those, and no replay outside GenVM can reproduce it. 46 sources use `random`, `secrets`, `uuid4` or `uuid1` in deterministic code. The most common lines are `uuid.uuid4()` identifiers (14 sites), `random.shuffle` (16) and dice rolls with `random.randint(1, 6)` (8).

## 6. Static scan: prevalence

[`scripts/scan.py`](scripts/scan.py) parses each source (Python `ast`, no execution) and reports constructs in deterministic code. Functions and lambdas passed to `gl.eq_principle.*`, `gl.vm.run_nondet*` and `gl.nondet.*` are treated as non-deterministic and counted separately; helpers called from them are not traced (a limit). Corpus: 5,219 distinct sources (2,736 from `gen_getContractCode` plus earlier versions recovered from snapshots), 5,134 parsed; 4,369 of them (85%) use non-deterministic blocks.

| Rule | What it flags | Sources | Share | Sites |
|---|---|---:|---:|---:|
| `WALL_CLOCK` | `datetime.now/utcnow/today`, `time.time` and the like in deterministic code | 917 | 17.9% | 1,642 |
| `EXC_TEXT` | text of a caught exception put into a result or state (`str(e)`, `f"{e}"`, `e.args`) | 853 | 16.6% | 1,454 |
| `FLOAT_TEXT` | float arithmetic formatted into text or rounded to digits | 161 | 3.1% | 356 |
| `SET_ORDER` | iteration over or serialization of a set (for, list(), join, comprehension, `str()`) | 46 | 0.9% | 55 |
| `RANDOM` | `random`, `secrets`, `uuid4/uuid1`, `os.urandom` in deterministic code (explicitly seeded `random.Random(x)` excluded) | 46 | 0.9% | 115 |
| `UNICODE_DB` | `unicodedata.normalize/category/...` | 35 | 0.7% | 64 |
| `BUILTIN_HASH` | builtin `hash()` | 20 | 0.4% | 21 |
| `DEFAULT_REPR` / `OBJECT_ID` | `repr`/`str`/f-string of an object instance, `id()` | 3 / 1 | 0.1% | 4 |
| `ENV_PROBE` / `CONCURRENCY` | `os.environ`, `platform`, `threading`, ... | 2 / 1 | | 6 |
| Any interpreter-build hazard (hash, set order, id, repr, random, environment, threads) | | **111** | **2.2%** | |
| Any interpreter-owned text (exception text, float text, Unicode database) | | **987** | **19.2%** | |

`EXC_TEXT` additionally appears only inside non-deterministic code in 235 sources, which the table does not count. Precision was checked by reading the matching line of random samples of each rule, after three rounds of tightening: `print()` is excluded, `round(x)` without digits is excluded, order-free reducers (`sorted`, `len`, `sum`, `min`, `max`, `any`, `all`) are excluded, and module rules need the module to be imported. The remaining `SET_ORDER` hits include validator functions that only compare keys, where order is harmless; the rule finds candidates and the author decides. Some sources are clearly deliberate probes of GenVM's determinism (they print `hash("genlayer")` and `id(object()) % 1000`).

## 7. Hazard catalogue with minimal reproducers

Each reproducer is a complete contract for the v0.2.16 SDK. The tests deploy it through the replay worker and call it twice with one input changed ([`tests/test_determinism.py`](tests/test_determinism.py)).

| Hazard | Reproducer | Confirmed by replay mismatch | Deterministic on GenVM? | When it breaks |
|---|---|---|---|---|
| Set order | [`set_order.py`](contracts/set_order.py) `add` stores `",".join(set(words))` | yes: two hash seeds give different results and states; `add_safe` (`sorted(...)`) gives the same | yes (FNV-32, fixed) | any other interpreter, including direct-mode tests; a GenVM build that changes the hash |
| `hash()` | [`builtin_hash.py`](contracts/builtin_hash.py) `bucket` stores `hash(name) % 16` | yes: at least 4 of 6 names move bucket; `bucket_safe` (sha256) does not | yes | same as above |
| Clock | [`wall_clock.py`](contracts/wall_clock.py) stores `datetime.now()` | yes: +37 s changes the result; the value is the transaction datetime, to the microsecond | yes (transaction timestamp) | never between validators; the semantics are submission time |
| Random | [`random_draw.py`](contracts/random_draw.py) stores `random.randrange(n)` | yes: two seeds give two winners | yes (seeded from the message) | any replay outside GenVM; predictable from the message |
| Object identity | [`object_identity.py`](contracts/object_identity.py) returns `repr(object())`, stores `id()` | the result contains `object at 0x...` | yes (WASM memory is deterministic, per GenVM's own exploration notes) | any change to allocation: interpreter, SDK or contract edits upstream of the call |
| Float text | [`float_text.py`](contracts/float_text.py) stores `f"{a/b:.6f}"` | no: stable on one interpreter | yes (GenVM allows no hardware float ops in deterministic mode, `01-wasm.rst`) | a change in float formatting or libm between builds; `ratio_safe` uses integer fixed-point |
| Exception text | [`exception_text.py`](contracts/exception_text.py) stores `str(ValueError)` | no: stable on one interpreter | yes | a CPython upgrade that rewords the message |

The last two cannot be confirmed by perturbing one interpreter. They are listed because they are the most common (sections 5 and 6), and an upgrade that changes them would change stored results, not just test outputs.

## 8. Recommendations

**For contract authors**

1. Never let set order escape: `sorted(s)` before iterating, joining, serializing or indexing. For dict keys combined with `|`, `&` or `-`, sort the result.
2. Do not use `hash()`, `id()` or the default `repr()` of objects for anything stored or returned. For a digest, use `hashlib.sha256`.
3. Read time once, explicitly, from `gl.message_raw["datetime"]`, and call it submission time in names and docs. Compare deadlines against it knowing that a queued transaction carries its submission time.
4. Keep `random` out of deterministic code unless a value derivable from the message is acceptable. For draws that must not be predictable from the message, use a non-deterministic block with an agreement rule, or commit and reveal.
5. Return and store your own error codes (`"[EXPECTED] invalid amount"`), not `str(e)`. The bare-exception rule in `genvm-linter` (W004) already pushes in this direction.
6. Store numbers as integers (fixed-point), and format floats only for display in view methods.
7. Put the runner header on line 1 with only `Depends`. The network rejected headers that the test SDK accepted.
8. Test the way this study replays: record a real transaction's snapshot and `eq_outputs`, replay it, and compare state hashes. [`scripts/replay_worker.py`](scripts/replay_worker.py) replays a transaction in tens of milliseconds.

**For a GenVM lint rule** (proposed for `genvm-linter`, which today warns only on the `random` import among the seven reproducers). The scanner in [`scripts/scan.py`](scripts/scan.py) is a working prototype; prevalence is from section 6.

| Proposed code | Severity | Rule | Studionet sources it would flag |
|---|---|---|---:|
| `DET001` | error | iteration or serialization of a set-typed expression in deterministic code, unless it is the argument of `sorted/len/min/max/sum/any/all/set/frozenset` | 46 |
| `DET002` | error | builtin `hash()`, `id()`; `repr()`/`str()`/f-string of `self`, `object()` or a user-class instance | up to 24 |
| `DET003` | warning | `random`/`secrets`/`uuid4`/`uuid1`/`os.urandom` in deterministic code (seeded `random.Random(x)` allowed); message: "derived from the transaction message; predictable" | 46 |
| `DET004` | info | `datetime.now`/`time.time` in deterministic code; message: "this is the transaction's submission time" | 917 |
| `DET005` | warning | exception text (`str(e)`, `f"{e}"`, `e.args`) flowing into a return, `UserError` or storage | 853 |
| `DET006` | warning | float formatted to text or rounded to digits in deterministic code | 161 |
| `DET007` | info | `unicodedata` in deterministic code: tied to the interpreter's Unicode version | 35 |
| `HDR001` | error | runner header not on line 1, missing `Depends`, or unknown keys | 4 of the 5 `invalid_contract` sources |

The rule must skip code passed to `gl.eq_principle.*`, `gl.vm.run_nondet*` and `gl.nondet.*`, since non-determinism is allowed there, and ideally follow helpers called from those blocks, which the prototype does not.

**For GenLayer**

- Publish which clock value contracts see, and whether `created_at` or the execution time is meant. In Studio they differ by the queueing delay.
- If the string hash or memory allocator of the GenVM Python runtime ever changes, treat it as a consensus-breaking upgrade for the 111 sources above, and plan it like one.
- Studio's `_set_vote` does not compare return bytes. Nothing diverged here, but a return-only divergence would pass unnoticed. Comparing a hash of the result would close that gap at little cost.
- Keep pre-execution snapshots longer, or offer them on request. Calls before October 20, 2026 cannot be replayed.

## Reproduce

```bash
cd research/determinism-replay/scripts
pip install genlayer-test==0.29.2 genlayer-py requests eth-utils   # direct mode downloads the GenVM v0.2.16 SDK on first use
python collect.py --minutes 40 --workers 4          # crawl -> /tmp/determinism-raw (raw data stays outside the repo)
python sample_blocks.py --days 45 --calls 1500 --workers 5 --seed 7
python replay.py --workers 2                        # ~25 min on 2 cores
python analyze.py                                   # -> ../data
cd .. && python -m pytest                           # 19 tests, offline, ~2 min
```

Network numbers will move as studionet grows and as snapshots age out. The tests do not need the network: one uses three recorded transactions of this repository's own FxOracle contract ([`tests/fixtures/`](tests/fixtures/)) and requires byte-exact result and state-hash reproduction.

## Limits

- **Coverage.** The crawl is a snowball, not a census; it reached roughly 2% of recent traffic. The block sample (125 transactions) is the unbiased part, and 99 of its 100 replayable transactions reproduced.
- **Replay is on CPython 3.13 with the v0.2.16 Python SDK, not the WebAssembly GenVM** the network runs (genlayer-studio's main branch pins GenVM v0.6.0-rc0; which build studionet runs is not exposed). 346 selected transactions could not be run because their runner is an alias (`test`, `latest`) or not in that release, or because they read another contract, and 31 more failed to load in that SDK. The 99.0% figure applies to the 1,465 that ran.
- **The replay is mostly deploys** (1,129 of 1,465). Only 336 calls were replayable, and only 132 transactions consumed recorded non-deterministic outputs.
- **Perturbation shows dependence, not divergence.** Every dependence found here is consistent across Studio's validators, which share one GenVM build. It becomes a divergence only between different builds, or between the network and a replay.
- **Studio is one backend.** All validators run in the same process family with the same GenVM, so the zero `deterministic_violation` count says nothing about validators on different machines and builds (testnets). The same replay could be run against Bradbury receipts if they expose snapshots and `eq_outputs`; I did not check whether they do.
- **Failed-deploy state rules** (section 3, step 6) were inferred from the data: they reproduce every failed deploy whose failure stage matches. They are not taken from documentation.
- **The static scan** is intra-procedural, does not follow helpers called from non-deterministic blocks, and does not know types. Counts are candidate sites, and precision was checked by reading samples, not by full manual review.
- **Earlier states hashed as `None`** (older records) cannot be compared; the 6 such replays count only on result bytes.

## Sources

- genlayer-studio, commit `c94072951e483510329670aa427fba3fa6944f45` (July 23, 2026): `backend/protocol_rpc/rpc_methods.py` (method list), `backend/protocol_rpc/endpoints.py` (`get_contract_code`, `get_block_by_number`), `backend/database_handler/transactions_processor.py` (`get_transactions_for_block`), `backend/node/base.py` (`_set_vote`, `storage_write`, transaction datetime), `backend/node/types.py` (`_compute_contract_state_hash`, `Vote`), `third_party/genvm/version` (v0.6.0-rc0).
- genlayerlabs/genvm, commit `abb71bf891695b737e6a4f5211f4740a3b25543d` (June 25, 2026): `doc/website/src/spec/02-execution-environment/02-wasip1.rst` (`random_get`, `clock_time_get`), `01-wasm.rst` (floating-point limits), `executor/src/wasi/preview1.rs`, `tests/cases/stable/agentic/wasi/{hash_random,set_order}/*.stdout` (golden outputs), `tests/cases/claude/intelligence/EXPLORED_PATHS.md` (id/repr, FNV hash notes).
- genlayer-test 0.29.2 (`gltest/direct`) and the GenVM v0.2.16 release's `py-lib-genlayer-std` (`_genlayer_runner.py`, `genlayer/gl/vm.py`, `genlayer/py/storage/root.py`); genvm-linter 0.11.0 (`lint/safety.py`).
- Studionet JSON-RPC, read December 3-4, 2026 UTC.

Earlier reports in this repository: [studio-ecosystem](../studio-ecosystem/) (Studio Next census and risk patterns), [studio-validators](../studio-validators/) (idle = cancelled), [vote-independence](../vote-independence/) and [validator-accuracy](../validator-accuracy/) (how validators disagree). This study is about the part of a contract where they must not.

Part of [clarke-validator-kit](../../README.md) · Blair White / ForeignRiches Capital.
