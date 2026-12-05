# Amendments to PREREG.md

## A1 (5 Dec 2026, after the first arm-G run, before any studionet request)

**What happened.** The first arm-G run sent the raw pass (which includes R19, `gen_getContractSchemaForCode` of the Box code) before T01 deployed that same code. On GLSim the deploy then failed: `FINALIZED`, `to_address` zero, `execution_result: ERROR`, stderr `'Box' object has no attribute '__type_desc__'`, and every later deploy of that code failed the same way for the life of the server. A fresh GLSim with the deploy first, or with the schema call after a deploy, works. That run is kept as `data/logs/G_run1_schema_first.jsonl` and `data/results/G_run1_schema_first_py.json`. It is not scored for the T series.

**Changes.**

1. Both arms now run T01 (the first deploy) before raw pass 1. Nothing else in the order changes. The comparison rules are unchanged.
2. New scenario X02 (post-hoc, marked as such in the tables): "`gen_getContractSchemaForCode` of a contract's code, then deploy that code". Arm G on a fresh GLSim; arm S on studionet with a copy of the Box code that differs only in its docstring, so the code is new to both. Predicted: differs (HIGH). One extra studionet transaction.
3. New scenario T00 (post-hoc): the setup call `fund_account` (genlayer-py `sim_fundAccount`). On GLSim, genlayer-py 0.20.0rc1 raised `Cannot convert {'balance': …} of type <class 'dict'> to bytes`. It is scored like the other SDK calls.
4. X01 runs on its own fresh GLSim instance, because its first step poisons the server.
5. The harness's "deploy succeeded" check now treats a zero `to_address` as a failed deploy (the first run read it as success and sent T02-T16 to the zero address).

## A2 (5 Dec 2026, after the arm-G runs, before any studionet request)

**What happened.** In the arm-G run (with A1's order) every SDK write was reported `FINALIZED` by GLSim and as success by genlayer-py, but did nothing: the leader receipt says `execution_result: ERROR`, stderr `No method in calldata`. genlayer-py 0.19+ and genlayer-js 2.x put the method name under the empty calldata key (`""`); GLSim's write path reads only `"method"` (`glsim/engine.py:486`), while its read path accepts both (`glsim/server.py:849`). The arm-G genlayer-js run then failed its first deploy with the A1 error, because raw pass 1 had already sent `gen_getContractSchemaForCode` for other code (R20). Diagnosis: `get_sdk_schema_for_code` (`glsim/engine.py:521-553`) loads the class inside a throwaway `VMContext`; leaving that context removes the GenLayer SDK from `sys.path`, so every later deploy of an already-cached class falls back to a constructor call without storage setup.

**Changes.**

1. Arm G results stand as measured: they are what an SDK user gets from GLSim `aa8f27f` today.
2. New arm **Gp**: GLSim `aa8f27f` plus a 2-hunk patch (`patches/glsim-engine.patch`: read the method from `""` with `"method"` as fallback; load schema classes with the engine's own VM and do not put them in the deploy cache). Arm Gp runs the same T and J scenarios and the carry-over, so the remaining protocol fields (status after a raising write, votes, messages, fees) can be compared with studionet. Gp results are reported separately and never mixed into the arm-G counts.
3. X02 is widened and a post-hoc X03 is added: "deploy Box, `gen_getContractSchemaForCode` of a different contract, deploy Box again" (GLSim only; on studionet the schema call has no effect on deploys, checked by X02's studionet arm).
4. The carry-over (C_*) runs on Gp, because on arm G every write fails before reaching the contract.

## A3 (5 Dec 2026, after all runs, found by control PC1)

**What happened.** The comparator control PC1 ("a changed `error.code` must be HIGH") failed on the first scoring pass. Rule N6 masked every key named `code` (meant for contract source), which also masked JSON-RPC `error.code` and contradicted N8 ("error codes are compared as returned").

**Change.** N6 now masks `code` only when its value is not an integer. Contract source is always a string, so N6's intent is unchanged; `error.code` is compared, as N8 requires. No data was re-collected. PC1 passes after the change.

## Reported, not changed

- NC4: studionet's repeated answers differed for R20 (the GenVM traceback text varies) and R28; both are excluded from the divergence counts, as the pre-registration says.
- X01 (pre-registered from pilot P0) did not reproduce: after a deploy whose runner is missing, the next valid deploy worked. P0's "unexpected end of memory" failures are not explained by this study.
- Arm G's genlayer-js run stopped after J01 (its deploy hit the A2 schema bug), so J02-J08 are `not_run` for arm G and measured on arm Gp only.
