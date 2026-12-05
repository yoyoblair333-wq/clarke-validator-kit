# GLSim conformance: does the fast local simulator answer like studionet?

**In plain English:** GenLayer's docs tell builders to point their frontends and integration tests at GLSim, a fast local simulator that "implements the GenLayer JSON-RPC protocol". I sent the same 55 requests and SDK calls (genlayer-py 0.20 and genlayer-js 2.2.0) to GLSim and to studionet and compared every answer field by field. **The biggest gap: with today's SDKs, GLSim does not run writes at all.** Every write is reported as `FINALIZED` and the SDK returns success, but the contract method never runs, because the SDKs send the method name in a form GLSim's write path does not read. An integration test that writes and then checks a return code passes. A test that writes and then reads the value back fails, and nothing in the receipt says why. Two more bugs break deploys: asking GLSim for a contract's schema, which a frontend does to draw its forms, makes later deploys fail. And with `--validators 5`, which the docs recommend, every `strict_eq` write ends `UNDETERMINED`, where studionet finalizes it. A 2-hunk patch fixes the first two bugs (included, tested). Even with the patch, 41 of 53 scenarios still differ from studionet, 31 of them in ways a frontend or test would branch on. Examples: failed writes keep their storage changes, message fees are not enforced, "not found" answers have different shapes and codes, and 7 methods the SDKs call do not exist in GLSim. Everything is in a drop-in pytest file (20 tests, all failing on GLSim `aa8f27f`; 3 pass with the patch) and a CI runner that compares any two endpoints.

Independently verified: the method list, scenarios, predictions, normalisation and divergence rules were committed before any paired run (`PREREG.md`, commit `3f0614f`). Amendments are dated in `PREREG_AMENDMENTS.md`. `python3 -I verify.py` re-derives every table from the raw request logs, offline, using only the standard library: 12/12 checks, including 3 negative controls, a studionet repeat check, 3 comparator controls, the pre-registration hashes and the manifest.

## Results

| | GLSim `aa8f27f` (arm G) | GLSim `aa8f27f` + fix patch (arm Gp) | GLSim 0.30.2 from PyPI, raw requests only (G2) |
|:--|:--|:--|:--|
| Scenarios scored | 46 (7 genlayer-js steps could not run: the deploy before them failed, see F2) | 53 | 23 |
| Match studionet after normalisation | 11 | 12 | 8 |
| Differ | 35 | 41 | 15 |
| …HIGH (a frontend or test would branch differently) | 27 | 31 | 11 |
| …MEDIUM (field missing, extra or of another type) | 5 | 6 | 3 |
| …LOW (value or message text only) | 3 | 4 | 1 |
| Pre-registered predictions correct (post-hoc T00 excluded) | 37 / 45 | 43 / 52 | 20 / 23 |

- **Controls:** `eth_chainId`, `eth_getBalance` of a fresh address, and deploy-and-read all match (NC1-NC3, on both GLSim arms). In the studionet repeat (NC4), 23 of 25 read scenarios gave identical normalised answers. R20 (traceback text) and R28 varied, so they are excluded from the counts. The comparator controls catch a removed key (MEDIUM) and a changed error code (HIGH), and ignore a changed hash (PC1, 3/3).
- **Studionet use:** 14 transactions (13 planned plus 1 for X02; budget 60), all accepted. 213 logged requests through the recording proxy, plus 24 reads for one `glconform.py` run. No rate-limit responses.
- **GLSim 0.30.2 (PyPI)** answered the raw requests the same as `aa8f27f` in 24 of 25 (R08's block object differs). Its write path has the same `"method"`-only lookup, so F1 applies to it too.
- Full per-scenario and per-method tables, with the first differing field paths: [`results/TABLES.md`](results/TABLES.md). Machine-readable: [`results/conformance.json`](results/conformance.json).

## What was found

| # | Finding | Evidence |
|:--|:--|:--|
| F1 | **SDK writes never execute on GLSim.** genlayer-py ≥ 0.19 and genlayer-js 2.x put the method name under the empty calldata key `""` (genlayer-py `abi/calldata/calldata_object.py:17`, genlayer-js `src/abi/calldata/encoder.ts:155`). GLSim's write path reads only `"method"` (`glsim/engine.py:486`); its read path accepts both (`glsim/server.py:849`). Each write is `FINALIZED`, receipt status `0x1`, `execution_result: ERROR`, stderr `No method in calldata`, and the SDK returns success. genlayer-test 0.30 itself requires genlayer-py ≥ 0.19.2, so `pip install genlayer-test[sim]` installs a broken pair. GLSim's own tests hand-build calldata with `"method"` (`tests/glsim/test_rpc_compat.py:340`), so its CI cannot see this. | T03-T16 on arm G; studionet T03 `0xcaf33da7…aa62` writes `x`; reproducer `write_noop` |
| F2 | **Asking for a schema breaks deploys.** `gen_getContractSchemaForCode` loads the class inside a throwaway `VMContext` (`glsim/engine.py:521-553`). When that context ends, the GenLayer SDK leaves `sys.path`, and every later deploy of a cached class skips storage setup. The deploy is `FINALIZED` with `to_address` zero and the error `'Box' object has no attribute '__type_desc__'`. Two triggers: the schema of code before its first deploy (X02), or the schema of any new code after a deploy (X03). On studionet the same sequence deploys normally (X02 `0xc27cc839…771f`). | X02, X03, A1/A2; reproducers `schema_first`, `schema_other` |
| F3 | **`--validators 5` makes every `strict_eq` write `UNDETERMINED`.** Each simulated validator raises `unknown result code 14`: `glsim/consensus.py:118` wraps the stored leader result in `gl.vm.Return(calldata=…)` in a form the bundled runner rejects. All 5 vote `disagree`; genlayer-py raises "Transaction reverted"; the value is written anyway. Studionet: `FINALIZED`, `MAJORITY_AGREE` (T07 `0xc745bb33…b6be`). | T07 arm Gp; reproducer `strict_eq` |
| F4 | **Failed writes keep their storage changes**, also through JSON-RPC: `fail_user` writes `"dirty"` and then raises; GLSim keeps `"dirty"`, studionet rolls back (T04 `0x8cfe8563…e92f`). This is Direct Mode's rollback gap (`research/direct-mode-fidelity` R01), and it reaches GLSim's RPC. | T04/T05 arm Gp; reproducer `rollback` |
| F5 | **Message fees are not enforced; children are not listed.** A message-emitting write with a plain fee estimate is `CANCELED` / `NO_MAJORITY` on studionet (T08 `0x60f1353c…20bd`, as `docs/docs-contracts-deployed` F5 found). On GLSim it is `FINALIZED` and the message is delivered. With a simulation-based estimate, studionet lists the child in `triggered_transactions` (T09 `0xe8f84029…5210` → `0x8e162eca…6b09`). GLSim lists only deploy children (`glsim/server.py:1213-1218`), so it lists none. | T08, T09; reproducers `plain_fee_message`, `triggered` |
| F6 | **7 methods the SDKs call are missing:** `eth_call`, `gen_estimateLatestAppealCharge`, `gen_getContractCode`, `gen_getTransactionLifecycle`, `sim_cancelTransaction`, `sim_getConsensusContract`, `sim_getTransactionsForAddress` (call sites with file and line in `PREREG.md`). Observed effects: genlayer-js `getContractCode` throws `MethodNotFoundRpcError` (J07). `advanced.getTransactionLifecycle` silently falls back (J06). genlayer-py sends `sim_getConsensusContract` before every write and falls back to its built-in ABI. | R22-R28, J06, J07 |
| F7 | **"Not found" answers have a different shape.** Unknown transaction: GLSim gives `result: null`, studionet gives error `-32001` with `data` (R15). Unknown contract, transaction status or schema: GLSim gives `-32000`, studionet `-32001` (R17, R18, R21). Unknown receipt: studionet omits the `result` member entirely, against JSON-RPC 2.0 §5; GLSim sends `result: null` (R16). | R15-R18, R21 |
| F8 | **HTTP and envelope edge cases:** an empty batch gets HTTP 200 `[]` from GLSim and HTTP 400 `-32600` from studionet (R14). A parse error is HTTP 200 on GLSim and 400 on studionet (R11). A request without `"jsonrpc"` is rejected by GLSim (`-32600`) and served by studionet (R12). | R11, R12, R14 |
| F9 | **Transaction records differ in fields that SDKs and explorers read.** GLSim never reports `ACCEPTED` (always `FINALIZED` at once). It lacks `result_name`, `txExecutionResultName`, the appeal fields and validator `idle` votes. It shows 5 synthetic validators at `0x0…0`-`0x0…4`. It rebuilds `created_at` at every read (`glsim/server.py:780-782`), so two reads disagree (R30). Receipts carry the `NewTransaction` event; studionet's carry `CreatedTransaction`. `sim_fundAccount` returns `{balance}`, where studionet returns a transaction hash, so genlayer-py's `fund_account` raises on GLSim (T00). A replayed signed transaction is executed again on GLSim; studionet returns the original hash (T13; the normaliser counts this as a match because both return a hash). | T01, T06, T13, T14, J01-J05, R30, T00 |
| F10 | **Carry-over of Direct Mode gaps through RPC (5 cases):** 3 persist on GLSim exactly as in Direct Mode: storage kept after `UserError` (ROLL01), a method with no `@gl.public` is callable (DISP01), value accepted by a non-payable method (DISP02). 2 are fixed by GLSim's calldata round-trip: a `float` return now fails like GenVM (FLT01), and a tuple arrives as a list (RET01). The studionet side is the recorded outcome in `research/direct-mode-fidelity/results/matrix.json`, not re-sent. | `data/carryover_studionet.json`, `data/results/Gp_carry.json` |

Pre-registered predictions that did not hold (arm Gp): R29 (status read right after deploy) and T13 (replay) matched where a difference was predicted; R11, R16, R19 (schema: `ctor.params` shape and the `payable` flag), T03, T15 (error text), J01 and J03 differed where a match was predicted. X01, from the pilot, did not reproduce (see Limitations).

## What GLSim does not emulate (text for the GLSim README)

> GLSim is a fast approximation. As of genlayer-testing-suite `aa8f27f` / 0.30.2 it does **not**: execute writes sent by genlayer-py ≥ 0.19 or genlayer-js 2.x (fixed by `patches/glsim-engine.patch`); keep deploys working after `gen_getContractSchemaForCode` (same patch); agree on `strict_eq` writes with `--validators` > 1; roll back storage when a write raises; enforce message fee budgets or list message children in `triggered_transactions`; report `ACCEPTED`, `result_name`, `txExecutionResultName`, appeals or idle validators; answer `eth_call`, `gen_getContractCode`, `gen_getTransactionLifecycle`, `gen_estimateLatestAppealCharge`, `sim_cancelTransaction`, `sim_getConsensusContract` or `sim_getTransactionsForAddress`; or use Studio's error codes (`-32001` for "not found"). A test that passes on GLSim must still be run against Studio before deployment.

## How GenLayer could adopt this

1. **Apply [`patches/glsim-engine.patch`](patches/glsim-engine.patch)** to genlayer-testing-suite (2 hunks in `glsim/engine.py`; `git apply --check` passes on `aa8f27f`). With it, SDK writes execute and schema calls no longer break deploys. Measured: 3 more tests of the drop-in file pass, and all 14 reproducers behave as described (3 now match studionet).
2. **Add [`conformance_suite/test_glsim_studio_conformance.py`](conformance_suite/test_glsim_studio_conformance.py) to `tests/glsim/`.** Unlike `test_rpc_compat.py`, it drives GLSim through the real SDK, so encoding changes like F1 are caught. Each test's docstring has the studionet observation it encodes. Results here: 0/20 pass on `aa8f27f`, 3/20 with the patch ([`data/suite_runs/`](data/suite_runs/)). Mark the gaps you accept as `xfail` with a link to the README section above.
3. **Run [`conformance_suite/glconform.py`](conformance_suite/glconform.py) in CI** against a Studio localnet (`genlayer up`) and GLSim. It sends only reads and error-path probes, uses this folder's frozen normaliser, and exits 1 on any HIGH divergence not listed in `--known`. Against studionet, `aa8f27f` gives 11/24 within tolerance ([`data/suite_runs/glconform_studionet_vs_glsim_aa8f27f.txt`](data/suite_runs/glconform_studionet_vs_glsim_aa8f27f.txt)).
4. **Docs (`tooling-setup.mdx:240-250`):** until F1-F3 are fixed, replace "implements the GenLayer JSON-RPC protocol" with a link to the list above, and drop `--validators 5` from the example (or explain F3).
5. **Studio:** return `{"result": null}` (not a bare envelope) for an unknown receipt (R16); JSON-RPC 2.0 requires the member.

## Method (short)

- **Arms:** G = GLSim from source at `aa8f27fa87e76702a8b62aa6445b4b49320ca93c` (`glsim --validators 5 --seed g36 --no-browser`, GenVM runner bundle `v0.6.0-rc16`). Gp = the same plus the patch (amendment A2). G2 = PyPI `genlayer-test==0.30.2`. S = studionet. SDKs: genlayer-py `0.20.0rc1`, genlayer-js `2.2.0`. Reference code: genlayer-studio `v0.123.6` `41c7366`, genlayer-docs `264e880`.
- **Same calls on both sides.** Every request went through a local recording proxy ([`harness/rpcproxy.py`](harness/rpcproxy.py)), so both arms' wire traffic is logged in one format ([`data/logs/`](data/logs/)). GLSim got each SDK's `localnet` chain and studionet its `studionet` chain, as the docs instruct. The contract is the same Box in two flavours, because studionet accepts only the v0.2 runner and GLSim `aa8f27f` cannot load it; the bodies differ in 2 lines ([`contracts/`](contracts/)).
- **Normalisation and severity** (N1-N8, HIGH/MEDIUM/LOW) are in `PREREG.md` and implemented once, in `verify.py`. `glconform.py` imports them from there.
- **Studionet etiquette:** one test key (role `glsim-conformance`); one plain fee estimate, reused; at least 2 s between requests; transactions polled every 30 s; backoff on 429/`-32029` with `Retry-After`; user agent `glsim-conformance/1`; checksummed addresses.

## Deviations from the pre-registration

- **A1:** both arms run the first deploy before the raw pass. The original order had exposed F2 on arm G; that run is kept in `data/logs/G_run1_schema_first.jsonl`. Added X02 and T00 (post-hoc).
- **A2:** arm Gp (patched GLSim) added, so fields behind F1 could be measured; X03 added; carry-over run on Gp.
- **A3:** rule N6 also masked JSON-RPC `error.code`, against N8. The comparator control caught it; N6 now masks only non-integer `code` values. No data was re-collected.

## Limitations

- **One studionet moment.** Studio's version is not exposed: no version header, and the only headers were Cloudflare's and the rate limit. Studionet's validator sets are random, so vote-by-index comparisons (`agree` vs `idle`) are real shape differences, but their exact positions vary between runs.
- **Execution is not re-measured.** Execution differences are `research/direct-mode-fidelity`'s subject; here only 5 cases were carried over, and their studionet side is that study's recorded run.
- **Arm G's genlayer-js flow stopped at its first deploy** (F2), so J02-J08 were measured only on the patched arm.
- **The normaliser masks hashes**, so a replayed transaction counts as a match (T13), although GLSim executes it again. Status-like keys are HIGH by rule, which makes long transaction records dominate the HIGH count; the findings table above is the reading guide.
- **X01 was not reproduced.** The pilot's "unexpected end of memory" after a failed load did not recur in a scored run.
- **F3's mechanism is read from the code and one exception message.** The fix is not part of the patch, because it depends on how the runner expects results to be wrapped.
- **Clarke is untested.** GLSim imitates Studio, so studionet is the right oracle for this question.
- The scenarios and the comparator were written by the same team. The comparator controls (PC1) and the studionet repeat (NC4) check the comparator, not the choice of scenarios.

## Reproduce

```bash
python3 -I verify.py                       # all tables from data/, offline, stdlib only (12 checks)
python3 -I verify.py --write               # regenerate results/
# live (needs the pins above; GLSim needs HOME with its GenVM cache, about 1 GB):
python3 -I harness/rpcproxy.py --arm G --upstream http://127.0.0.1:4000/api --port 4200 --log data/logs/G.jsonl --min-gap 0 &
venv/bin/python -I harness/run_py.py --arm G --proxy http://127.0.0.1:4200 --out data/results/G_py.json
node harness/run_js.mjs --arm G --proxy http://127.0.0.1:4200 --out data/results/G_js.json   # genlayer-js 2.2.0 on NODE_PATH
venv/bin/python -I harness/run_x.py --arm G --proxy ... --which X02     # X01/X03: GLSim only, fresh server each
venv/bin/python -I harness/run_carry.py --arm Gp --proxy ... --out data/results/Gp_carry.json
bash reproducers/run_all.sh                 # one fresh GLSim per reproducer (GLSIM=..., PY=...)
python3 -I harness/extract_methods.py SRC data/method_inventory.json   # static method inventory
```

## Files

| Path | What |
|:--|:--|
| `PREREG.md`, `prereg/scenarios.json`, `prereg/prereg.sha256` | the frozen plan, 60 scenarios with predictions, hashes of the pre-registered files |
| `PREREG_AMENDMENTS.md` | A1-A3 and what was reported but not changed |
| `data/method_inventory.json` | every RPC method name in the SDKs, with file and line, against GLSim's 33 and Studio's registrations |
| `data/logs/*.jsonl` | every request and response, per arm (`S` = studionet) |
| `data/results/*.json` | SDK call outcomes per arm; `data/carryover_studionet.json` (from direct-mode-fidelity) |
| `results/TABLES.md`, `results/conformance.json` | per-scenario, per-method, controls, GLSim-only and carry-over tables (generated) |
| `conformance_suite/` | drop-in pytest file for `tests/glsim/`; `glconform.py` two-endpoint CI runner |
| `reproducers/` | `repro.py` (14 minimal reproducers), `run_all.sh`, outputs on `aa8f27f` and patched |
| `patches/glsim-engine.patch` | the F1 + F2 fix |
| `harness/` | proxy, runners, method extractor, key scan |
| `verify.py`, `MANIFEST.sha256` | re-derivation and integrity checks |
