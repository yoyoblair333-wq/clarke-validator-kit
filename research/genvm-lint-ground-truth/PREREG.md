# Pre-registration: does genvm-lint flag what GenVM actually refuses?

Written 5 Dec 2026 and committed before the corpus is linted as a whole and before any Studionet run.
Nothing below is changed after the runs; any deviation is recorded in README.md under "Deviations".

## 1. Question and pinned sources

For every rule code that genvm-linter can emit: when it fires, does GenVM (as run by GenLayer Studionet)
really refuse, fail, lose or split on that code? And when GenVM refuses, fails, loses or splits, does some
rule fire?

| What | Pin |
|---|---|
| genvm-linter | `82ce635` (3 Dec 2026), package 0.11.1-rc.2, installed from that clone into a fresh venv |
| SDK bundle the linter validates against | `GENVM_VERSION=v0.6.0-rc3` (genvm-manager release, cached); runner `py-genlayer:1jb45aa8…` (executor v0.2.17) |
| genvm (source, for citations only) | `abb71bf` (25 Jun 2026) |
| genlayer-project-boilerplate (control) | `e685f1f` |
| Runtime | Studionet, `https://studio.genlayer.com/api`, chain id 61999, genlayer-py 0.19.2 |
| Runner header used by every case | `# { "Depends": "py-genlayer:1jb45aa8ynh2a9c9xn3b7qqh8sm5q93hwfp7jqmwsfhh8jpz09h6" }` (the boilerplate's) |

Exploratory runs before this file was written (disclosed): the linter was run on the boilerplate control
(to check the install; result 3 × W004, no errors) and on three `__receive__` decorator variants (results:
`@gl.public.write` → E013 + E106; `@gl.public.write.payable` → E019 + E106; none → E019). No Studionet
transaction was sent for this study before this commit.

## 2. The 35 rule codes (from `src/genvm_linter/**` at `82ce635`)

| Layer | Codes | Where |
|---|---|---|
| AST lint, safety | W001 forbidden import, W002 forbidden call, W004 bare built-in exception, E010 nondet outside an eq block, E023 emit / E024 contract call / E025 nested nondet / E026 storage write inside a nondet block, GL-S03 strict_eq over raw LLM/web output | `lint/safety.py` |
| AST lint, structure | W010 no `Depends` header, W011 no `py-genlayer` dependency, E011 >1 contract, E012 public `__init__`, E013 public `__name`, E014 storage class without `@allow_storage`, E015 `int` storage, E016 `list`/`dict` storage, E017 Array size ≤ 0, E018 TreeMap key type, E019 `__receive__`/`__on_bridge__` decorator, W020 view without return type, E021 `*args`/`**kwargs`, E022 first parameter not `self` | `lint/structure.py` |
| AST lint, syntax | E001 | `lint/linter.py` |
| SDK validate | E100 file missing, E101 SDK load failed, E102 syntax error, E103 ImportError, E104 other load error, E105 no contract class, E106 schema TypeError, E107 other schema error, W106 softened float TypeError | `validate/validator.py` |
| Output fallbacks | E000, W000 | `output.py` (used only when a finding has no code) |

Four codes are not properties of a contract and are reported as NOT_TESTABLE, with the reason: E000 and
W000 (fallbacks that no producer reaches, since every producer sets a code), E100 (path does not exist),
E101 (the linter's SDK bundle failed to load). The other 31 are tested.

Note on the brief: it names E000 as the syntax-error code. At `82ce635` a syntax error gives **E001** (AST
layer) and **E102** (validate layer); E000 is the output fallback. The control uses E001/E102.

## 3. Corpus (frozen in `corpus/`, built by `corpus/build_corpus.py`)

115 cases, 113 contract files. Every case except the boilerplate control is the clean template
`CTL-clean` with one small change, so each case is already a minimal reproducer of the construct it tests.

- **Controls.** `CTL-boilerplate` (football_bets.py, verbatim; must give no error-severity finding and run),
  `CTL-clean` (template; must give no finding and run), `CTL-syntax` (syntax error; must give E001/E102 and
  must not deploy).
- **Per rule:** at least one *positive* (the rule's own documentation says it fires) and, where a clean twin
  exists, a *negative*. *Probes* test a rule's edges: aliases that evade a pattern (`nd = gl.nondet`,
  `from time import time`, `importlib`, `__import__`), SDK-documented idioms the rule may reject
  (`@gl.public.write.payable __receive__`, `__handle_undefined_method__`, private `@staticmethod`
  helpers), and a leader lambda bound to a variable.
- **GAP family:** runtime hazards no rule claims (`secrets`, `ctypes`, `ssl`, `select`, `signal`, `mmap`,
  `concurrent.futures`, `time.monotonic`, `time.perf_counter`, `id()`, `hash()`, set order, `set`/`tuple`
  storage fields).
- W001 is tested on all 19 modules in `FORBIDDEN_MODULES`, each imported and used trivially.
- `E103-import-missing` is the same file as `W001-requests` (one deployment serves both).
- Every case records a `prediction` (my guess of the outcome class). Predictions are never used in scoring.

## 4. Ground truth on Studionet

For each case: deploy with no constructor arguments; send the listed write calls in order (normally
`run()` twice; the repeat is the determinism re-check); then read the listed view. Each transaction is
polled until ACCEPTED, FINALIZED, UNDETERMINED, CANCELED, LEADER_TIMEOUT or VALIDATORS_TIMEOUT (limit
15 min). Studionet re-executes every transaction on its validators (5 per round), so a vote of `disagree`
or `deterministic_violation` is direct evidence that validators did not reproduce the leader.

Outcome classes, assigned by `scripts/analyze.py` in this order:

1. **INCONCLUSIVE**: a transaction timed out or never reached a final status (excluded from all metrics, listed).
2. **DEPLOY_REFUSED**: the deploy was refused at the RPC, or the deploy transaction is not ACCEPTED/FINALIZED
   with `FINISHED_WITH_RETURN` and leader `execution_result = SUCCESS`.
3. **DIVERGED**: any transaction of the case is UNDETERMINED or has a `disagree` / `deterministic_violation` vote.
4. **CALL_FAILED** (case expects success): a write call is not ACCEPTED/FINALIZED with a successful leader.
5. **WRONG_ERROR** (case expects a user error): the call succeeded, or failed without the case's marker text
   anywhere in the receipts (result bytes, stderr, error fields). This is how W004's claim is tested: the
   linter says a bare built-in exception "crashes the GenVM WASM runtime, loses the error message, breaks
   consensus"; the UserError twin is the comparison.
6. **EFFECT_MISSING**: the view does not return the pre-registered value (`@changed` = not "init",
   `@any` = read succeeds, `@nonempty`, or an exact string).
7. Otherwise **RUNS_OK** (or **USER_ERROR_OK** for cases that expect an error).

**Runtime-bad** = DEPLOY_REFUSED, DIVERGED, CALL_FAILED, WRONG_ERROR or EFFECT_MISSING.

What is recorded per transaction: hash, status, result name, votes, leader and validator execution results,
GenVM stderr / error code / description, validator models. The runner header hash is the same for every
case (section 1), so version skew between cases is excluded; skew between the linter's bundle and
Studionet's GenVM is a stated limitation.

## 5. Linter verdict

`genvm-lint check --json` (both layers) on each file, `GENVM_VERSION=v0.6.0-rc3`. A rule *fires* on a case if
its code appears in lint warnings, validate errors or validate warnings (I200 is information, not a rule).
**Blocking** = any E-code or GL-S03 (the linter's own `ok=false`).

## 6. Metrics and thresholds

Over the non-INCONCLUSIVE cases, for each rule R:

- **Precision(R)** = flagged-and-runtime-bad / flagged, over every case where R fires.
- **Recall(R)** = flagged / runtime-bad, over the cases of R's family (E102 shares E001's family).
- 95 % Wilson score intervals for both.
- **Verdict:** CONFORMS (no FP, no FN, at least one hit), STRICTER_THAN_RUNTIME (FP > 0, FN = 0), MISSES
  (FN > 0, FP = 0), STRICTER_AND_MISSES, NOT_EXERCISED (nothing flagged and nothing bad in the family),
  NOT_TESTABLE (section 2).
- **Overall:** precision and recall of the blocking verdict, and of "any finding", against runtime-bad over
  all scored cases (GAP included), with Wilson intervals.
- **Fit-for-a-gate threshold** (stated now, judged after): a linter used as a blocking gate should reach
  precision ≥ 0.90 and recall ≥ 0.90 for its blocking verdict.

Hypotheses from the brief, to be confirmed or refuted:

- **H1.** At least one rule fires on code GenVM runs deterministically (FP > 0). Candidate: W001 `random`.
- **H2.** At least one runtime failure is flagged by no rule (overall FN > 0). Candidates: GAP imports.
- **H3.** E010 misses the nondet API when it is reached through an alias.

## 7. Part B: the determinism-replay sources

`scripts/replay_scan.py` runs the linter's AST layer (not the validate layer, which would import untrusted
code) and the determinism-replay study's own `scan.py` over the studionet sources still on disk from that
study (`/tmp/determinism-raw/sources`), and reports how many of the sources that study classes as
build-dependent (any of BUILTIN_HASH, CONCURRENCY, DEFAULT_REPR, ENV_PROBE, OBJECT_ID, RANDOM, SET_ORDER —
the union that gives that study's 111 of 5,134) the linter flags with W001/W002, and how many clock-reading
sources W002 flags. If fewer than the 5,134 sources are on disk, the counts are reported for the subset on
disk and the subset size is stated. Only aggregate counts are written.

## 8. Minimal reproducers, evidence and the patch

- Each false positive and false negative is reported with its contract (already a one-construct change to
  the template; `verify.py` checks the diff size against `CTL-clean`) and the Studionet transaction hashes.
- A patch for genvm-linter fixes the rules whose verdict is not CONFORMS where the fix is a code change, with
  tests that use the corpus files as fixtures; it must keep the upstream test suite green.
- `verify.py` (standard library only) recomputes every number in the README from `data/` and checks
  `MANIFEST.sha256`.
