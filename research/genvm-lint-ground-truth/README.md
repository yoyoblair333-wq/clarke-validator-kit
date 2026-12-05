# Does genvm-lint flag what GenVM actually refuses?

**The official GenLayer linter was checked rule by rule against what GenVM really did on Studionet, using 115 small test contracts. When the linter blocks a contract, Studionet also refuses, fails or splits on it only half the time: precision 0.50 (95% CI 0.36–0.64). It catches 0.77 (0.60–0.89) of the contracts that really break. Neither number reaches the 0.90 set in advance for a pre-deploy gate. One bug causes most of the wrong blocks. If a method passes a `lambda` to `strict_eq` or `run_nondet`, the linter treats the whole method as non-deterministic. It then reports "nested non-deterministic block" (E025) and "storage write in a non-deterministic context" (E026) on ordinary, correct code. On 2,717 real Studionet contracts, every one of the 73 E025 and 41 E026 findings comes from this bug. The included patch fixes it and six other rules, and adds 27 tests built from this corpus. With the patch, precision is 0.64 and recall 0.81. All 174 existing upstream tests still pass.**

Date: 5 December 2026. Linter: genvm-linter `82ce635` (0.11.1-rc.2), validating against GenVM bundle v0.6.0-rc3. Runtime: GenLayer Studionet (`https://studio.genlayer.com/api`, chain 61999), runner `py-genlayer:1jb45aa8…` (the boilerplate's), genlayer-py 0.19.2. GenVM source cited at `abb71bf`. Every result was independently verified: `verify.py` (standard library only) recomputes every number here from the committed data.

## What was found

1. **The rules for non-deterministic blocks match what GenVM enforces. The lambda bug makes them misfire on correct code.** GenVM refused every positive case with `SystemError: 6: forbidden`:
   - an LLM call outside an equivalence block (E010),
   - emitting a message (E023),
   - calling a contract (E024),
   - nesting a block (E025),
   - writing storage inside a block (E026).

   The refusals come from `executor/src/wasi/genlayer_sdk.rs` at `abb71bf`: ExecPrompt is refused in deterministic mode (l. 1150), CallContract and PostMessage in non-deterministic mode (l. 676–685, 835–841), `storage_write` needs `can_write_storage` (l. 1409–1422), and a non-deterministic VM cannot spawn another one (l. 1587, 1746). The pinned linter also put E025 and E026 on 5 correct contracts that ran with every validator agreeing. In all 5 the cause is the lambda bug.
2. **Two misses on the same hazards.**
   - E010 does not see the non-deterministic API through an alias. In `nd = gl.nondet; nd.exec_prompt(...)` outside any block, GenVM refused the call (tx `0x36fc…16b5`) and the linter was silent.
   - GL-S03 does not cover a raw web body. `strict_eq` over `gl.nondet.web.get(url).body.decode()` of a changing page went UNDETERMINED with 3 validators voting `disagree` (tx `0xbc71…e7df`), and the linter gave no GL-S03. The patch fixes both.
3. **Most "forbidden" imports and calls run fine, and every validator agrees on them.**
   - 16 of the 19 W001 modules deployed and ran with full agreement, including `random`, `os`, `subprocess`, `socket`, `pickle` and `threading`. So did all 5 W002 calls (`time.time`, `time.localtime`, `time.gmtime`, `uuid1`, `uuid4`).
   - GenVM pins these inputs, so they are deterministic on the network. They differ only on another interpreter.
   - Only `asyncio` (fails when called), `sqlite3` and `requests` (fail at deploy) are real failures.
   - `ssl` and `mmap` also fail at deploy (`No module named '_ssl'`, `No module named 'mmap'`), and no rule warns about them. The patch adds them as "not available in GenVM".
   - Whether to keep warning about `random` and `time` is a policy choice for the maintainers. This study reports them as stricter than the runtime.
4. **The structural rules are stricter than deployment, and the validate layer predicts Studionet's schema answer exactly.**
   - Every contract with a public `__dunder__`, `*args`/`**kwargs`, a `set[int]` or `float` parameter, or an unresolvable return type deployed and its `run()` worked.
   - In a post-hoc check, the linter's validate verdict (E106/E107 or clean) matched Studionet's `gen_getContractSchema` answer for **20 of 20** deployed contracts. Each one the linter rejected has no schema on Studionet, so SDK clients cannot use its ABI.
   - Calling the flagged methods directly also confirms E013 and E022. GenVM refuses calls to `__` methods ("calls to methods that start with __ is forbidden"). A public method without `self` fails with `TypeError`.
   - Real false positives remain:
     - E022 on private `@staticmethod` / `@classmethod` helpers;
     - E018 on `TreeMap[u64 | bool | bigint, …]` keys, which work;
     - E019, which asks for `@gl.public.write` on `__receive__`. That decorator triggers E013, and Studionet then refuses the schema. No decoration of `__receive__` passes both rules. The undecorated form deploys with a schema.
5. **W004 is half right.**
   - The claim that a bare `raise ValueError(...)` "breaks consensus" is false: validators agreed on all three positives.
   - The claim that it "loses the error message" is true for the transaction result. The result is `exit_code 1`, while `gl.vm.UserError` returns the message. The message survives only in the node's stderr.
   - The pre-registered criterion counts the message as kept (it is in the receipt's stderr), so W004 scores as stricter than the runtime. The patch keeps the warning and corrects its wording.
6. **Validate-layer codes are misassigned.**
   - The SDK wraps every per-method `TypeError` in a plain `Exception`. Unsupported parameter types therefore come out as E107 "Schema extraction failed", not E106 "Type error".
   - The W106 soft-float path can never trigger with this SDK. In any case, Studionet refuses the schema for a `float` parameter, and genlayer-py refuses to encode a float.
   - The patch unwraps the cause chain.
7. **The determinism-replay corpus (Part B).** Of the 57 sources on disk that the earlier study classes as build-dependent, W001/W002 flag 15. Of 532 clock-reading sources, W002 flags 30. Studionet runs both kinds identically on every validator (finding 3), so these are portability concerns, not consensus failures.

The brief named E000 as the syntax-error code. At `82ce635`, a syntax error gives E001 (AST layer) and E102 (validate layer). E000 and W000 are output fallbacks that no code path reaches.

## How GenLayer could adopt this

- **Apply [`patch/genvm-linter-ground-truth.patch`](patch/genvm-linter-ground-truth.patch)** to genvm-linter `82ce635` (`git apply`). It changes 3 source files (+164/−19) and adds `tests/conformance/`:
  - the 114 corpus contracts;
  - each contract's Studionet outcome and transaction hashes (`studionet_outcomes.json`);
  - a snapshot of AST findings;
  - 27 tests. 18 of them fail on the pinned linter. With the patch, all 27 pass, as do all 174 existing tests.

  The fixes:
  - lambda scopes (E010/E025/E026);
  - `x = lambda` leaders and `nd = gl.nondet` aliases (E010);
  - raw web bodies (GL-S03);
  - static and class helpers (E022);
  - sized-int, bigint and bool TreeMap keys (E018);
  - modules missing from GenVM (W001);
  - W004 wording;
  - cause-chain unwrapping (E106/W106).
- **Decisions left to the maintainers** (evidence below, no code change):
  - Whether W001/W002 should stop flagging `random`, `os`, `time.time` and similar. GenVM makes them deterministic.
  - How `__receive__` should be declared. The E019 rule, the SDK docstring (`@gl.public.write.payable`) and the SDK schema generator (refuses any public `__` name) disagree with one another.
  - Whether E017 (a zero-length `Array`, which deploys fine) and W020 (a view without a return type, schema fine) should stay at their current severity.
- **For tooling:** a message emitted from deterministic code was CANCELED (NO_MAJORITY) when fees came from the generic estimate (`max_messages_per_tx = 0`). With `estimate_transaction_fees_for_write` it ran (supplementary run S1). Pre-deploy tools such as `tools/preflight` should use the per-call estimate for contracts that emit messages.

## Results (generated from `data/`; `verify.py` checks this block)

<!-- GENERATED:START -->
Cases: 115 (115 scored, 0 inconclusive, 0 not run). Runtime-bad: 31 (DEPLOY_REFUSED 19, CALL_FAILED 10, DIVERGED 2, WRONG_ERROR 0, EFFECT_MISSING 0). Runtime-good: RUNS_OK 78, USER_ERROR_OK 6.

| Linter verdict vs Studionet | flagged | TP | FP | FN | TN | precision (95% CI) | recall (95% CI) |
|---|---:|---:|---:|---:|---:|---|---|
| Blocking (any E-code or GL-S03), pinned 0.11.1-rc.2 | 48 | 24 | 24 | 7 | 60 | 0.50 [0.36, 0.64] | 0.77 [0.60, 0.89] |
| Any finding, pinned | 77 | 27 | 50 | 4 | 34 | 0.35 [0.25, 0.46] | 0.87 [0.71, 0.95] |
| Blocking, patched (post-hoc) | 39 | 25 | 14 | 6 | 70 | 0.64 [0.48, 0.77] | 0.81 [0.64, 0.91] |
| Any finding, patched (post-hoc) | 70 | 30 | 40 | 1 | 44 | 0.43 [0.32, 0.55] | 0.97 [0.84, 0.99] |
| Blocking, pinned, with supplementary run S1 | 48 | 24 | 24 | 6 | 61 | 0.50 [0.36, 0.64] | 0.80 [0.63, 0.90] |

| Rule | Verdict (pinned) | fires | TP | FP | FN | precision (95% CI) | recall (95% CI) | false positives / false negatives | Verdict (patched) |
|---|---|---:|---:|---:|---:|---|---|---|---|
| E000 | NOT_TESTABLE | | | | | | | output fallback when a finding has no code; every producer sets one | NOT_TESTABLE |
| E001 | CONFORMS | 1 | 1 | 0 | 0 | 1.00 [0.21, 1.00] | 1.00 [0.21, 1.00] |  | CONFORMS |
| E010 | STRICTER_AND_MISSES | 3 | 2 | 1 | 1 | 0.67 [0.21, 0.94] | 0.67 [0.21, 0.94] | FP `E010-probe-lambda-var`, FN `E010-probe-alias` | CONFORMS |
| E011 | CONFORMS | 1 | 1 | 0 | 0 | 1.00 [0.21, 1.00] | 1.00 [0.21, 1.00] |  | CONFORMS |
| E012 | CONFORMS | 1 | 1 | 0 | 0 | 1.00 [0.21, 1.00] | 1.00 [0.21, 1.00] |  | CONFORMS |
| E013 | STRICTER_THAN_RUNTIME | 4 | 0 | 4 | 0 | 0.00 [0.00, 0.49] | – – | FP `E013-dunder`, FP `E013-mangled`, FP `E013-probe-undefined-handler`, FP `E019-receive-write` | STRICTER_THAN_RUNTIME |
| E014 | CONFORMS | 1 | 1 | 0 | 0 | 1.00 [0.21, 1.00] | 1.00 [0.21, 1.00] |  | CONFORMS |
| E015 | CONFORMS | 1 | 1 | 0 | 0 | 1.00 [0.21, 1.00] | 1.00 [0.21, 1.00] |  | CONFORMS |
| E016 | CONFORMS | 2 | 2 | 0 | 0 | 1.00 [0.34, 1.00] | 1.00 [0.34, 1.00] |  | CONFORMS |
| E017 | STRICTER_THAN_RUNTIME | 1 | 0 | 1 | 0 | 0.00 [0.00, 0.79] | – – | FP `E017-zero` | STRICTER_THAN_RUNTIME |
| E018 | STRICTER_THAN_RUNTIME | 3 | 0 | 3 | 0 | 0.00 [0.00, 0.56] | – – | FP `E018-key-bigint`, FP `E018-key-bool`, FP `E018-key-u64` | NOT_EXERCISED |
| E019 | STRICTER_THAN_RUNTIME | 2 | 0 | 2 | 0 | 0.00 [0.00, 0.66] | – – | FP `E019-receive-payable`, FP `E019-receive-undecorated` | STRICTER_THAN_RUNTIME |
| E021 | STRICTER_THAN_RUNTIME | 2 | 0 | 2 | 0 | 0.00 [0.00, 0.66] | – – | FP `E021-kwargs`, FP `E021-varargs` | STRICTER_THAN_RUNTIME |
| E022 | STRICTER_THAN_RUNTIME | 3 | 0 | 3 | 0 | 0.00 [0.00, 0.56] | – – | FP `E022-probe-classmethod`, FP `E022-probe-staticmethod`, FP `E022-public-no-self` | STRICTER_THAN_RUNTIME |
| E023 | MISSES | 1 | 1 | 0 | 1 | 1.00 [0.21, 1.00] | 0.50 [0.09, 0.91] | FN `E023-neg-emit-outside` | MISSES |
| E024 | CONFORMS | 2 | 2 | 0 | 0 | 1.00 [0.34, 1.00] | 1.00 [0.21, 1.00] |  | CONFORMS |
| E025 | STRICTER_THAN_RUNTIME | 8 | 3 | 5 | 0 | 0.38 [0.14, 0.69] | 1.00 [0.21, 1.00] | FP `E010-neg-strict_eq`, FP `E025-neg-sequential`, FP `E026-neg-write-after`, FP `GLS03-neg-bool`, FP `GLS03-probe-fixed-llm` | CONFORMS |
| E026 | STRICTER_THAN_RUNTIME | 9 | 4 | 5 | 0 | 0.44 [0.19, 0.73] | 1.00 [0.34, 1.00] | FP `E010-neg-strict_eq`, FP `E025-neg-sequential`, FP `E026-neg-write-after`, FP `GLS03-neg-bool`, FP `GLS03-probe-fixed-llm` | CONFORMS |
| E100 | NOT_TESTABLE | | | | | | | file not found (property of the command line, not of a contract) | NOT_TESTABLE |
| E101 | NOT_TESTABLE | | | | | | | SDK bundle could not be loaded (property of the linter's environment) | NOT_TESTABLE |
| E102 | CONFORMS | 1 | 1 | 0 | 0 | 1.00 [0.21, 1.00] | 1.00 [0.21, 1.00] |  | CONFORMS |
| E103 | CONFORMS | 2 | 2 | 0 | 0 | 1.00 [0.34, 1.00] | 1.00 [0.21, 1.00] |  | CONFORMS |
| E104 | CONFORMS | 10 | 10 | 0 | 0 | 1.00 [0.72, 1.00] | 1.00 [0.21, 1.00] |  | CONFORMS |
| E105 | CONFORMS | 1 | 1 | 0 | 0 | 1.00 [0.21, 1.00] | 1.00 [0.21, 1.00] |  | CONFORMS |
| E106 | STRICTER_THAN_RUNTIME | 5 | 1 | 4 | 0 | 0.20 [0.04, 0.62] | – – | FP `E013-dunder`, FP `E013-probe-undefined-handler`, FP `E019-receive-payable`, FP `E019-receive-write` | STRICTER_THAN_RUNTIME |
| E107 | STRICTER_THAN_RUNTIME | 5 | 0 | 5 | 0 | 0.00 [0.00, 0.43] | – – | FP `E021-kwargs`, FP `E021-varargs`, FP `E106-set-param`, FP `E107-bad-return-ref`, FP `W106-float-param` | NOT_EXERCISED |
| GL-S03 | STRICTER_AND_MISSES | 2 | 1 | 1 | 1 | 0.50 [0.09, 0.91] | 0.50 [0.09, 0.91] | FP `GLS03-probe-fixed-llm`, FN `GLS03-probe-raw-web` | STRICTER_THAN_RUNTIME |
| W000 | NOT_TESTABLE | | | | | | | output fallback when a finding has no code; every producer sets one | NOT_TESTABLE |
| W001 | STRICTER_THAN_RUNTIME | 20 | 4 | 16 | 0 | 0.20 [0.08, 0.42] | 1.00 [0.44, 1.00] | FP `W001-builtins`, FP `W001-glob`, FP `W001-http`, FP `W001-io`, FP `W001-multiprocessing`, FP `W001-os`, FP `W001-pathlib`, FP `W001-pickle`, FP `W001-random`, FP `W001-shelve`, FP `W001-shutil`, FP `W001-socket`, FP `W001-subprocess`, FP `W001-sys`, FP `W001-tempfile`, FP `W001-threading` | STRICTER_THAN_RUNTIME |
| W002 | STRICTER_THAN_RUNTIME | 5 | 0 | 5 | 0 | 0.00 [0.00, 0.43] | – – | FP `W002-time_gmtime`, FP `W002-time_localtime`, FP `W002-time_time`, FP `W002-uuid_uuid1`, FP `W002-uuid_uuid4` | STRICTER_THAN_RUNTIME |
| W004 | STRICTER_THAN_RUNTIME | 4 | 0 | 4 | 0 | 0.00 [0.00, 0.49] | – – | FP `CTL-boilerplate`, FP `W004-Exception`, FP `W004-KeyError`, FP `W004-ValueError` | STRICTER_THAN_RUNTIME |
| W010 | CONFORMS | 2 | 2 | 0 | 0 | 1.00 [0.34, 1.00] | 1.00 [0.34, 1.00] |  | CONFORMS |
| W011 | CONFORMS | 1 | 1 | 0 | 0 | 1.00 [0.21, 1.00] | 1.00 [0.21, 1.00] |  | CONFORMS |
| W020 | STRICTER_THAN_RUNTIME | 1 | 0 | 1 | 0 | 0.00 [0.00, 0.79] | – – | FP `W020-view-no-return` | STRICTER_THAN_RUNTIME |
| W106 | NOT_EXERCISED | 0 | 0 | 0 | 0 | – – | – – |  | NOT_EXERCISED |

Verdict counts, pinned: CONFORMS 13, STRICTER_THAN_RUNTIME 14, MISSES 1, STRICTER_AND_MISSES 2, NOT_EXERCISED 1, NOT_TESTABLE 4.
Verdict counts, patched: CONFORMS 16, STRICTER_THAN_RUNTIME 11, MISSES 1, STRICTER_AND_MISSES 0, NOT_EXERCISED 3, NOT_TESTABLE 4.
Runtime failures no rule claims (GAP family): `E016-probe-set`, `E016-probe-tuple`, `GAP-mmap`, `GAP-ssl`.
Supplementary S2: the validate layer's schema verdict (E106/E107 or not) equals Studionet's `gen_getContractSchema` answer for 20 of 20 deployed contracts.

Part B (determinism-replay sources on disk: 2736 of 5,134; parsed 2717): build-dependent sources 57, of which W001/W002 flag 15 and any rule flags 22; clock-reading sources 532, of which W002 flags 30. Blocking findings on these sources: pinned 246, patched 150 (E025 73→0, E026 41→0, E022 16→0, E018 15→0, E010 147→147).

| Case (minimal reproducer in corpus/contracts/) | Rule(s) wrong about it | Studionet outcome | deploy tx | first call tx |
|---|---|---|---|---|
| `CTL-boilerplate` | W004 FP | RUNS_OK | `0x612c418213d83126ea1a45a4f99d4ad8b593dc9799d57916a8926b711a1a5fcf` | `0xed94aa0553fe361e5c26dd38d74ea68fcd8e62788e4e1e996b21896ccb9599d3` |
| `E010-neg-strict_eq` | E025 FP, E026 FP | RUNS_OK | `0xfd0fe3856561db0b3c6b7dedff0518f527efa6602c6cf315ba42c92bd90c6a72` | `0xccc2d7a0bd9a106ff263a6fc8c6e36f9cc49c4b5669763a4eaeed66154bbe29c` |
| `E010-probe-alias` | E010 FN | CALL_FAILED | `0xbfad76416ff5931dfc31e9827231c1bcfcfdbfe437a47dff4212765895271361` | `0x36fcc9c4faa0f4c880d7c889150c5183a5d49dffd086ae9a0c6cbaa8ba3c16b5` |
| `E010-probe-lambda-var` | E010 FP | RUNS_OK | `0xf90a7303ba14f851840dfe8206c65625e0016afc5f245404de3fd8fb35aea63e` | `0x04ca9c1cb4f49393d559a543cbd642d89793134801b82965c00c6b01c406078e` |
| `E013-dunder` | E013 FP, E106 FP | RUNS_OK | `0xef4a976269b1e6e8a3750b866184c76c13ff1ac3473102e86a5f5f6ee7dd206e` | `0x9f7943a2ff4770ef5c3d8826e6f2c2d45054f8078bad378a18ec92d920edf49a` |
| `E013-mangled` | E013 FP | RUNS_OK | `0x1846905790d1964e4714b984601133dcdad930ca6e0afeee798ce90e8ffffc63` | `0x9cf25773cd1aaec3634b08e07d714a116c43fc6b252105652581ce542621eb0a` |
| `E013-probe-undefined-handler` | E013 FP, E106 FP | RUNS_OK | `0xb73d214bb8cf4ef0e97a6e3d8f78dd6984f8f8cf2d978bec866a402ce0063d82` | `0xae9e72d6a75f86a944d243ce33e4e4b836e01112a98ef35d55bf838ca5547900` |
| `E017-zero` | E017 FP | RUNS_OK | `0xee2109db6cb6d2956205d0e1cc9953a62d1dda54482bf3032df8216cd8d9306f` | `0x32b2ada67e526657245ef4beea6e789828ee3a07fb17215e46dd6d02ed781a3e` |
| `E018-key-bigint` | E018 FP | RUNS_OK | `0xbf8c058dd7bd3d2a66dee4b4324473d21398e97cbabae72af2695793b77cbbc5` | `0x52822f5ee462a3479c33f89e10f69d902d9c26cd1b8f12aabbd415dd857bccf4` |
| `E018-key-bool` | E018 FP | RUNS_OK | `0x658b0911a15ae1c1c6b1e176cea5751f497c239b1d747bf3babc3ede6dfa2dd1` | `0x10aa3eb27463693668e1b190bae0c87aaa4531c8a2859680c08515bf7ea1a560` |
| `E018-key-u64` | E018 FP | RUNS_OK | `0x5f8d60fe22fdec126ab1a1652843eb0f560c2c23106cd7b9f7831c7a4b422f98` | `0x1140c1f319ee5f5bee1e9cdfe843d582a9b56207c132bd6f51062e4993b9d1f9` |
| `E019-receive-payable` | E019 FP, E106 FP | RUNS_OK | `0x0556650ee335a740c213f0203609299191979a80a46542973288987155868d2b` | `0xcb9111a0ac703321df4c5db1189c4b7cc17ed5b6f0972650ab542a37888543a7` |
| `E019-receive-undecorated` | E019 FP | RUNS_OK | `0x876f725c406c7c8026fd558802c76ac0a2b4d2e382b80f94ba512e99200f8169` | `0x7e831b139bd2b48ae274eb1e1b98a0af165dc03ecbbe82095b26ee8030cef1c0` |
| `E019-receive-write` | E013 FP, E106 FP | RUNS_OK | `0xdaf5b3219785989dde8f2a6c36e85d2fc7197616f3f3074bed0a0b4e5c5c1390` | `0x95b0dc5c7571025e3239890fbd0fc12fa37c9247300e8411d695dcaaca57cd55` |
| `E021-kwargs` | E021 FP, E107 FP | RUNS_OK | `0x8b878313a5ccb48b0e1e0cb98a2a3a0138c4ec397026e2db148e25cbc05de07f` | `0x31d3498289c343122edb3351225b7d8098ac7f8d340a1b568adc1f4f9ef4d368` |
| `E021-varargs` | E021 FP, E107 FP | RUNS_OK | `0x2e846d003bcb8930134cb70a4ecef026eb10138e1a669a38e79b307465c97bb0` | `0x7cf17430d3e2081937a8dfddcb3cecbe5712feca5cf6b50629adbce88e12f71b` |
| `E022-probe-classmethod` | E022 FP | RUNS_OK | `0x8a1d158d8870ccef830cd2c15b76a0915674d4d14fd0f16114b385387aa68474` | `0x6417d7dbacd124eb427335b4aab39e67a869fd8e36b47900eef488a20e6f949e` |
| `E022-probe-staticmethod` | E022 FP | RUNS_OK | `0x0e6a4da71701f54bea6d7b93bd8cefbb2903b5c1b8bea26fa868b3cead2f5fbd` | `0x48ba57dce64dc43fa5a18baed4ef0dceee5a8f20edbe91a30c640d3855501641` |
| `E022-public-no-self` | E022 FP | RUNS_OK | `0x64be588404b9502ffd468dd105dd99e40979f2166a06676d7295124380a0e294` | `0x52eb9c3443ba1743c466b727570b66bd7d87357da4253c4518c42d91af24dcdb` |
| `E023-neg-emit-outside` | E023 FN | CALL_FAILED | `0x99ce4eebead855876494f5b7c345ebc3b4f3fbffa0314664498185ea40ffb6f7` | `0xc482a87bf4e4ee4b2658629132dfcb90502265fe1e5b8dee8a4e6f7af4530c4d` |
| `E025-neg-sequential` | E025 FP, E026 FP | RUNS_OK | `0x959a943a9e697e95464f1c233bdc010b5ccd20b99262355a63a734c902b8189b` | `0xe1d228dc3808d0750cb90fb683486e167ea029d33705fdd6a6ff43a37442163e` |
| `E026-neg-write-after` | E025 FP, E026 FP | RUNS_OK | `0x5289fd3dcb8f888400520d058a6e4498fc2302de2f0b01b41300756723f8d5dd` | `0x8a7f150ce833120dc23e7d0d6121f7ed1a563eeedc2447b334acaf2253818afe` |
| `E106-set-param` | E107 FP | RUNS_OK | `0x1bad7fc0e0bd3e9d4ef8538dd7e5e2a789873fc872a68739f421273a0f9aa08f` | `0x78ace388e4e5a574b9aec592bb6bb17b23b1c7fc439c81db6761a09060cd4a13` |
| `E107-bad-return-ref` | E107 FP | RUNS_OK | `0x0f7e3fe444342937a9f5b4c5156296447b5e578e57ffb6114ef7e5db479fe537` | `0xd2cc40412d48acecc9a588bfffe9eb1e4b755fff80767c384c73cbabf26acf8c` |
| `GLS03-neg-bool` | E025 FP, E026 FP | RUNS_OK | `0x8e2e95320611708509febb4bf23c55657bd3471fd2467fb30dfb3b4625c7eda7` | `0x8c5f447d6dfbe36c9202ca0c9f47658581ecd41dc9008bed717c73b23ae04eac` |
| `GLS03-probe-fixed-llm` | E025 FP, E026 FP, GL-S03 FP | RUNS_OK | `0xa651b5d51bdd98602c11c9c781e0af6bab5630e8018d7153f0dcdbe1208f252e` | `0x8d8f08b16ae14fe14257d892e7ac8a185364d7bcafa95af436afa6d476f52e13` |
| `GLS03-probe-raw-web` | GL-S03 FN | DIVERGED | `0x07c43d750bf8c7e6fb8953269cb4694f0ffd3cfb5fc210308163b237045ffa22` | `0xbc714a9a2c4dc2d2c0ec30781ade8edf4581ed0615d1a794d03d6c4d87d5e7df` |
| `W001-builtins` | W001 FP | RUNS_OK | `0x599b9c8f1f6c89ffa4ffb7da68d44295d739161d7353e65834aced5e7929c08a` | `0x6e8f675067d6cb1f6d5cfbe40a7acecac8ba23c8369182c1ba712b130b003739` |
| `W001-glob` | W001 FP | RUNS_OK | `0xf2f524d9c42a57510bfb95957e0a4fbf4fdb8c243d0641aa2f55c4ee90f5022d` | `0x3f80ae9744f7489cb299492587733f0a85346c61d88a34cc220d849c330ebb83` |
| `W001-http` | W001 FP | RUNS_OK | `0x2061854127df26ca341d6d03f8a240e3e88667e84db68fe9e8f164ab2c9a135e` | `0x7609be32cc08ca13ffea0e56b65a0d4b109daf8df67527dc8ef26b7434e68898` |
| `W001-io` | W001 FP | RUNS_OK | `0x3f058f08b2349013843e62f4bdc3c3a3160b5a7438ca97f6afb8ce2f18e23381` | `0x59995b731806092abb4a0bff5e610b6e075d306e0d415ba3b58ee9d6c575f00f` |
| `W001-multiprocessing` | W001 FP | RUNS_OK | `0xc52d80ad3bbc365f397b4c5deb4c61180fd5d9efec60cef1457cbc3802c9f590` | `0xf65925a9682baf56e9e845d5298f7d3f338fa81c03c64657f9bf99311e5d9c2c` |
| `W001-os` | W001 FP | RUNS_OK | `0x27268264566fd50858007c13197b94fecaf42fdb39e74868525f688caf46bae6` | `0xe5fbec6828a2611d4a9354dcc5e9d22fa62f85b1d9d309b64c9e0836f4c7f957` |
| `W001-pathlib` | W001 FP | RUNS_OK | `0x24ac1e0551996be1a93ee732ac04cccf29958195e1edba3f2a9072606c1fbd7c` | `0x369c62506d2fddf858bf76321018cee8bee6a27975db473a85a30f9e5dd8ca43` |
| `W001-pickle` | W001 FP | RUNS_OK | `0x01fb4ab47d7364268edd529a9416a3eb1907d058d297fee72743bcfa0812df2b` | `0x6b80a5b5ab1be1a48b9cc56d7c68013cea5940b28f62931b16fd9378e425799f` |
| `W001-random` | W001 FP | RUNS_OK | `0x47c2fdb6e4b4c9eed66448829bdc3abdbc4a73efe18bd6e8125cdb92567b5ac9` | `0x95db69420876f97ffa2d5dbc7948c342e66fa6b5f7b58fad8e84cac62f07ffb6` |
| `W001-shelve` | W001 FP | RUNS_OK | `0xfded90bc73d75c0dc8ceb50c0a773e304b0aa9516fa1d3da903ac36b7c4d09ad` | `0xcdd0eced3d1697a6c3b8beb76e9e12327e07445d1d0c8c944460a9b031a01eaa` |
| `W001-shutil` | W001 FP | RUNS_OK | `0x5e10a2c3afe95b575e837c0b29184c1052bbf699dbe6efda9696ba45f7547f1c` | `0xc53dab8db25fb4d94ac264d6665fd8c023919dc4cb0bad81ca0c781634e13408` |
| `W001-socket` | W001 FP | RUNS_OK | `0xe852194f8bd07884c16d8a45bebae9635db5f9b9848c35bb3e48507c3368e642` | `0x5b28ff23fe43fdd89660d678dc9fc0ea1d07159c078bbc08855d5bf2406a7cb5` |
| `W001-subprocess` | W001 FP | RUNS_OK | `0x43176e7ee6c1fc6fbe858ed98414cc67e65be2a852a2fe8ff458346874179a91` | `0xfa2879a53452a0a06708038f6dc4fcd2a0a1cad07cf70cbb4acfde71b9c7d9bc` |
| `W001-sys` | W001 FP | RUNS_OK | `0xced1b948ae8704b38596334824efe8a9422f0c78b92582213a550d6911e3ba48` | `0x46da084d626a30587fdec36299e7d72f564ec43ff5280e5b8abde74241cd7a7c` |
| `W001-tempfile` | W001 FP | RUNS_OK | `0x66d23a323b8f9ae3e25fc42455c286874d1e1ced2507db4550c7e846183f9644` | `0x7e383750dd355d611716512c09e6903164f79dd549df212667eb324b41499e91` |
| `W001-threading` | W001 FP | RUNS_OK | `0x4c7872460c084eb28328ceadc4310a9310357b63866df781c7412c0fc4636d0c` | `0x0ffda1d18b48a01872fd0c24fdaec20416d040b7ab2de040a3851a732f8082cc` |
| `W002-time_gmtime` | W002 FP | RUNS_OK | `0x007db92806bef0c9c8141751fadce690f00d1eb1dab2fd57342e807d0071dda7` | `0x608a85d1f1c07371a7d7bf65470d4c94167bc6c12bd53d7b1b339d505deecf05` |
| `W002-time_localtime` | W002 FP | RUNS_OK | `0xf2e988863a0fb8c9ab6a3a0758b44827169e5cfb9703d42c856d4e8762b4e716` | `0x3dec29834a891b68f3572cef9651c9847afe79609409c9d397ade565de2dc45b` |
| `W002-time_time` | W002 FP | RUNS_OK | `0xfb1060f845dec9bda1d7be9949f46df5df5276247b5f048f5f320e7a0e151e1b` | `0x9fb82e679089bbad295c640f8285b5dc2877c5887ed776c81e87fdf877dcb50b` |
| `W002-uuid_uuid1` | W002 FP | RUNS_OK | `0xb91b007f30b781e2097a9690068d2f06436b10ee4bb048924afa59dac84dd6b6` | `0xcb73f878c8b50b2b1eb7b9a2c26e841098592bb9b8ac9a18bb1c321b65d6ddf0` |
| `W002-uuid_uuid4` | W002 FP | RUNS_OK | `0x793c062595cb4fb0b3b561f9462272615ef68e6b679794ca1dc10e1e4848f247` | `0xc064dd5dc098062880f4a71d325eecf31e77fb49d40e30a79eda12462d9169dd` |
| `W004-Exception` | W004 FP | USER_ERROR_OK | `0x5a4b0d9154890feb6cff649ae1063cc78392173a44cc9cdcd3521c4752f9bcd1` | `0x92c8bbd6b1f0fac6dd9a3c2f9b663cc03ce2188c9087a88372fbfc9234b740ed` |
| `W004-KeyError` | W004 FP | USER_ERROR_OK | `0x0d48f5719f45e569706fb76313a673b0ba88503b77d31e14d09b08a4ca2b706e` | `0x1a5634ebc75b7ce04b9732d4c7589882c1e5a7074a735f6a5125a8b81fbe1443` |
| `W004-ValueError` | W004 FP | USER_ERROR_OK | `0xd5230548d236f6fb8ce2cd3ba5e4de59d996a150d20916845e26c9f2af72c491` | `0xd8b35c5b92d3c4352e3b479f4c6931e740cab94840af204e02d9ed2d3ead0ca1` |
| `W020-view-no-return` | W020 FP | RUNS_OK | `0x7c9e89e8903d849628fd2efc71fd828c877b8bc14d24292b15302ce0160daad8` | `0x360dd8155ed60d47a004de207111ee060ee127fc39fda2cba9bc802e8ce5d477` |
| `W106-float-param` | E107 FP | RUNS_OK | `0x80be04b84d04109d71ccbfc1a9855d495d604b8141a7c8dfdec1aa3166d5a2cd` | `0xca1d955c3e0e5d5b3af101f9861f9a9f6deaf1412b78db0ad403e4d03ead1a67` |

| S2 direct call (post-hoc) | Studionet | tx | GenVM said |
|---|---|---|---|
| `E013-dunder:__ping__:[]` | ACCEPTED FINISHED_WITH_ERROR | `0xb6105f5b3e928c4f7c0599ad74561d7de0bd1c95ac16240a383d10d0372a3e49` | ValueError: calls to methods that start with __ is forbidden |
| `E013-mangled:_C__ping:[]` | ACCEPTED FINISHED_WITH_RETURN | `0x57928d8e253d516c6ed782c72872a2e20f8018956cba4648573c18df16d811dc` | ok |
| `E013-mangled:__ping:[]` | ACCEPTED FINISHED_WITH_ERROR | `0xb4e137c738737620e75b4332b8aef6de2478b6c7d2bf78cebbade11a7c5df14f` | ValueError: calls to methods that start with __ is forbidden |
| `E021-varargs:run:["a", "b"]` | ACCEPTED FINISHED_WITH_RETURN | `0xbb0d68411a87b28634ef314c50e8f2ca9c655371a4d8dc0c69d1bef3e6e8a708` | ok |
| `E022-public-no-self:ping:[]` | ACCEPTED FINISHED_WITH_ERROR | `0x481c01a68fe8d4bd03313bdbf108998a8304d3974f590183f6ad1dd7a0b3e780` | TypeError: C.ping() takes 0 positional arguments but 1 was given |
| `E106-set-param:run:[[1, 2]]` | ACCEPTED FINISHED_WITH_RETURN | `0x6c522644469845b0a0719ab60dce2e0c9794f6b4d15e44ca0b2a4776a164dda0` | ok |
| `W106-float-param:run:[2.5]` | refused by client  | `–` | invalid type <class 'float'> |
<!-- GENERATED:END -->

Reading the tables:
- *fires* counts every case where the code appears.
- *TP* and *FP* split those by the Studionet outcome.
- *FN* counts cases in the rule's own family that broke at runtime without the rule firing.

E103 shares its deployment with `W001-requests`, so that one deployment counts twice in the overall rows. "Patched" rows score the patched linter against the same runtime records. They are post-hoc.

## Method

The full pre-registration is [PREREG.md](PREREG.md), committed in `b86c5e5` before any corpus-wide lint or Studionet run.

- **Corpus.** The corpus is [`corpus/`](corpus/), built by `build_corpus.py`. Every case is the clean template plus one construct, so each case is its own minimal reproducer. `verify.py` checks that every false positive and false negative differs from the template by at most 8 lines. The corpus has three kinds of case:
  - positives and negative twins for each rule;
  - probes at each rule's edge;
  - a GAP family of hazards that no rule claims.
- **Controls.** The boilerplate's `football_bets.py` (no blocking finding; it ran), the clean template (no finding; it ran), and a syntax error (E001 + E102; Studionet refused it).
- **Ground truth.** Each case was deployed, then `run()` was called twice: the second call is the determinism re-check. Then the pre-registered view was read. Studionet runs 5 validators per round. Outcome classes are assigned mechanically by [`scripts/analyze.py`](scripts/analyze.py): DEPLOY_REFUSED, DIVERGED (any `disagree` vote, or UNDETERMINED), CALL_FAILED, WRONG_ERROR, EFFECT_MISSING, RUNS_OK and USER_ERROR_OK. No case was INCONCLUSIVE.
- **Metrics.** Precision and recall per rule and overall, with 95% Wilson intervals.
- **Studionet records.** Each case's slimmed transaction records are in `data/runtime/`: status, votes, leader and validator results, GenVM stderr, and validator models.

## Supplementary runs and deviations (all disclosed)

- **D1, operational.** The Studionet rate limit (500 requests/hour, shared with other users) and an unrelated process restart interrupted the first run. The runner was renamed `lintgt_live.py`, and rate-limited requests are now retried instead of recorded. Two view reads that had been refused by the rate limiter were read again (`--fix-views`: CTL-boilerplate, W001-threading). `lint_corpus.py` now runs from `corpus/` and strips local directory names from SDK messages; the codes were identical before and after. No classification rule changed.
- **D2, analysis bug fixed after the first pass.** Studionet's `leader_receipt` list holds the leader's run (mode `leader`) and the leader node's own validation pass (mode `validator`), which is often "cancelled after quorum". The first pass required both to succeed. The fix applies the pre-registered rule as written: only the leader's run is checked. Seven cases changed from CALL_FAILED or DEPLOY_REFUSED to RUNS_OK: E010-probe-lambda-var, E015-neg-u256, E019-receive-write, GAP-dunder-import, GAP-set-order, W001-glob and W001-shutil.
- **S1, supplementary.** E023's negative twin was CANCELED with no votes under the generic fee estimate. It was re-run with `estimate_transaction_fees_for_write` and then ran (`data/runtime_supplementary/E023-neg-emit-outside.json`). The pre-registered result stands in the main table: E023 = MISSES. With S1, E023 conforms (the "with S1" row).
- **S2, post-hoc.** For contracts that a structural rule flags but that ran: the Studionet schema, plus direct calls to the flagged methods (`scripts/lintgt_s2.py`).
- **Post-hoc analyses:** the patched-linter scoring and the Part B patch delta (`scripts/replay_patch_delta.py`).

## Limitations

- **One runner, one network.** Every case uses runner `1jb45aa8…` (executor v0.2.17); the linter validates against bundle v0.6.0-rc3. Studionet runs every validator on the same GenVM build. A network with mixed builds could split on code that agreed here, for example `hash()`, set order, `random` and clocks (see `research/determinism-replay`).
- **Ground truth is deploy, `run()` twice, view.** Hazards that appear only on other paths are not exercised by the pre-registered plan: calling the flagged method itself, sending value to `__receive__`, or indexing a zero-length `Array`. S2 covers some of them, post-hoc.
- **Small samples.** n per rule is 1–20, so the Wilson intervals are wide. Family assignment is the author's.
- **One LLM sample per prompt.** GL-S03's "fixed answer" probe (all validators agreed on "OK") is a single sample. LLM output can vary.
- **W004 scoring.** W004 is judged by the pre-registered marker search, which includes stderr. Other node implementations may not publish stderr.
- **Part B coverage.** Part B covers only the 2,736 of the 5,134 determinism-replay sources still on disk. It runs the AST layer only: the validate layer would import untrusted code. The 147 E010 findings on those sources were not checked one by one.
- **Precision counts cross-family hits.** For example, E104 correctly blocks the `set`/`tuple` storage probes that E016 does not cover.

## Reproduce

```
python3 -m venv v && v/bin/pip install <genvm-linter clone at 82ce635>
GENVM_VERSION=v0.6.0-rc3 python3 -I scripts/lint_corpus.py v/bin/genvm-lint
<venv with genlayer-py 0.19.2>/bin/python -I scripts/lintgt_live.py --workers 3     # Studionet, resumable
python3 -I scripts/analyze.py && python3 -I verify.py
```

Files:
- `PREREG.md`
- `corpus/` (build script, 113 contracts, `cases.json`)
- `scripts/` (lint, live runner, supplementary runs, analysis, rendering, Part B)
- `data/`:
  - `lint_verdicts*.json`
  - `runtime/` (one file per case)
  - `runtime_supplementary/`
  - `outcomes.json`
  - `matrix*.json`
  - `replay_*.json`
- `patch/`
- `verify.py`
- `MANIFEST.sha256`

No source code from the determinism-replay corpus is republished; only aggregate counts are. Nothing was submitted to the GenLayer Portal, and no issue or pull request was opened upstream.
