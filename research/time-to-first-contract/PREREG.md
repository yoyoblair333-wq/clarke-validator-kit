# Pre-registration: time to first contract on GenLayer, four documented start routes

Written and committed on 5 December 2026, **before any route was run**. Everything below the line "Amendments" was added later and says when.

## 1. Question

A newcomer opens one of GenLayer's four documented starting points on an empty machine and types exactly what the page says. Do they get a contract deployed on Studionet, a write decided, and the written value read back? If not, at which step do they stop, why, and what is the smallest fix? How long does it take?

## 2. The four routes (frozen)

Each route is a JSON file in [`routes/`](routes/). Every typed command is copied verbatim from the page and line given in its `source` field. The cited lines are stored in [`sources/*.lines.txt`](sources/), and the SHA-256 of every full source file is in [`sources/SOURCES.json`](sources/SOURCES.json). `verify.py` checks that each command appears on its cited line.

| Key | Source at pinned version |
|:--|:--|
| `cli` | `README.md` of the npm package `genlayer@0.40.3` (the CLI's own README) |
| `tpl` | `templates/default/README.md` in `genlayer@0.40.3` (what `genlayer new` copies) |
| `bp` | `README.md` of `genlayerlabs/genlayer-project-boilerplate` at `e685f1f` |
| `ts` | `pages/developers/intelligent-contracts/tooling-setup.mdx`, genlayer-docs `264e880` |
| `fc` | `pages/developers/intelligent-contracts/first-contract.mdx`, genlayer-docs `264e880` |
| `dw` | `pages/developers/decentralized-applications/dapp-development-workflow.mdx`, genlayer-docs `264e880` |

- **R1, CLI scaffold** (`routes/R1.json`): `npm install -g genlayer` → `genlayer new myProject` → `genlayer network set studionet` → `genlayer account create --name studio-dev-account` → `genlayer deploy` (the scaffold's own deploy script, CLI README "Deploy Behavior") → `genlayer write <address> create_bet …` → `genlayer call <address> get_bets`.
- **R2, boilerplate Quick Start** (`routes/R2.json`): `npm install -g genlayer` (README requirement) → `git clone` (the clone line is from `ts:70`; the README has none) → `python3 -m venv .venv` → `source .venv/bin/activate` → `pip install -r requirements.txt` → `genvm-lint check contracts/football_bets.py` → `pytest tests/direct/ -v` → `genlayer network` → `genlayer deploy` → CLI write and read (`dw:153`) → `gltest tests/integration/ -v -s`.
- **R3, docs Development Setup + Your First Contract** (`routes/R3.json`): `git clone` → `pip install -r requirements.txt` (no venv on this page; a fresh, empty Python is put first on `PATH`) → save the page's `MyContract` as `contracts/my_contract.py` → `genvm-lint check contracts/my_contract.py` → save the page's direct test → `pytest tests/direct/ -v` → save the page's integration test → `gltest tests/integration/ -v -s --network studionet`.
- **R4, GLSim** (`routes/R4.json`): the boilerplate's Python setup → `pip install genlayer-test[sim]` → `glsim --port 4000 --validators 5` (background; ready when port 4000 accepts) → `gltest tests/integration/ -v -s` (against GLSim) → `gltest tests/integration/ -v -s --network studionet` ("validate against Studio", `ts:245`).

Reader-supplied values, fixed now: the project name `myProject` (the README's own example); the write `create_bet 2024-06-20 Spain Italy 1` and the read `get_bets`, both taken from the scaffold's and the boilerplate's own tests; file names `contracts/my_contract.py` (from `ts:127`), `tests/direct/test_my_contract.py` and `tests/integration/test_my_contract.py` (the page gives the code, not the file name). The code blocks are copied verbatim to `routes/blocks/` with their line ranges.

Interactive prompts are answered as a newcomer would: a password at a password prompt, `y` at a yes/no prompt. Nothing else is typed. Every answered prompt is logged (password masked).

The planted-typo control `routes/NC2.json` is R1 with `genlayer neww myProject` at S03.

## 3. Clean machine

Each run gets a new empty directory with its own `HOME`, npm global prefix, npm cache, `TMPDIR`, and no pip cache. `PATH` holds only the run's own directories, `node`/`npm`/`npx` (Node 22.23.5, npm 10.9.9) and `/usr/bin:/bin` (system Python 3.13.18, git). Tools already installed on this machine (an older `gltest`, `glsim` and `genvm-lint` in `/usr/local/bin`) are not visible. Package downloads go to the public npm registry, PyPI and GitHub. Docker is not available, so local Studio (`genlayer init` / `genlayer up`) is out of scope. The Studio web UI and the frontends are out of scope (not scriptable without a browser). Runs are as root with a user-owned npm prefix, as with nvm; a system-wide `npm install -g` as a normal user would add an EACCES step that is not measured.

## 4. Success, stages and blockers

- **Success** = on Studionet (chain id 61999): a deploy decided (`ACCEPTED` or `FINALIZED`) with `FINISHED_WITH_RETURN`, then a write decided with `FINISHED_WITH_RETURN`, then a read that returns the written value. Every transaction hash a tool prints is looked up independently with a standard-library JSON-RPC client (`harness/rpc.py`). For R3 the deploy, write and read happen inside the page's integration test; success there is that test passing (`test_my_contract.py::test_full_flow PASSED`). R4's terminal step is the Studionet validation; its GLSim stage is reported separately.
- **Funnel stages:** installed → scaffolded (R1) → linted → direct-tested → deployed → written → read → integration-tested (R2) / GLSim-tested (R4).
- **Blocker** = a documented step that (a) exits non-zero, (b) exits 0 but its expected output is missing or an error is printed (expectations in the route files, fixed now), (c) produces a transaction that is not decided with `FINISHED_WITH_RETURN`, or (d) runs past 15 minutes. A route also stops at its 30-minute time box (sum of step times).
- Each blocker is minimised: the smallest change to a command, file or version that makes that step pass, with the exact upstream file and line that causes it.

## 5. Procedure and timing

- **A run (one per route): as documented, fix and continue.** The route runs verbatim until the first blocker. The blocker is recorded. The smallest fix is added as a fix step (`routes/<R>.fixes.json`, written after the A run) and the run resumes from the failed step. This repeats until success or until a blocker cannot be fixed inside this sandbox.
- **B runs (three per route): documented + fixes.** Each starts from a new clean machine and runs the route with all fix steps applied.
- **Timing:** wall time per step (monotonic clock), from process start to exit. Reported: time to the first blocker (A); time from the first command to the end of the first decided write, and to the confirmed read (B, median of 3). Time spent diagnosing between A-run attempts is not counted and is not reported as user time. Independent on-chain confirmation runs after a step ends and is excluded from its time.
- **Command count:** typed commands (shell steps, `cd`, `source`, saved files), excluding harness checks such as `git rev-parse HEAD`.

## 6. Controls

- **NC1, known good** (`harness/known_good.py`): the kit's working recipe (genlayer-py 0.19.2, the pinned runner from `fc:14`, explicit fees from `client.estimate_transaction_fees()`) deploys the tutorial's `Hello` contract verbatim, writes `set_name`, reads `run()`. Must pass 3/3: once before the route runs, once in the middle, once after. A failure voids the route runs in the same time window.
- **NC2, planted typo:** R1 with `genlayer neww myProject` must be reported as blocked at exactly S03, with no later step run.
- **NC3, fixed template:** R1's B runs, with the scaffold's fixes applied, must succeed 3/3.

## 7. Predictions (from reading the pinned sources, not from runs)

- R1 fails at deploy. The scaffold's contract declares `py-genlayer:test` (`templates/default/contracts/football_bets.py:1`), which Studionet rejects (kit `research/replicate-genlayer-js`, S04). Before that, the scaffold's deploy script imports `genlayer-js/types`, which is not installed by `genlayer new`, and the CLI runs the transpiled script from a temporary directory (`src/commands/contracts/deploy.ts:50–81`), so the import may not resolve even after `npm install`. The template also pins `genlayer-js ^0.9.0` and `genlayer-test==0.1.1`.
- R2 fails at `genlayer network` (no subcommand; the CLI has `network set`), and then `genlayer deploy` runs the boilerplate script, which also imports `genlayer-js` from a temporary directory. `gltest tests/integration/ -v -s` defaults to `localnet` (`gltest.config.yaml`).
- R3 fails at the Studionet step. The page's `MyContract` has no `# { "Depends": … }` line, the test sends no fees (genlayer-py 0.18/0.19 default `fees=None` is reverted with `FeesDistributionMissing` on Studionet, kit `research/replicate-genlayer-py` F1), and the test reads `get_data(contract.address)` although the value was stored under the sender's address, so the final assert fails even when everything else works.
- R4: `pip install genlayer-test[sim]` after the boilerplate's `genlayer-test @ …@v0.29` may keep 0.29 and its `glsim`; GLSim has no LLM provider configured, so `resolve_bet` tests fail on GLSim; the Studionet validation fails as in R3 (no fees).
- At least one route fails before a contract is deployed and called, without any change the docs describe (backlog hypothesis).

## 7a. Studionet budget and politeness

At most 40 transactions in total: NC1 3 × 2; B runs of R1–R3 3 × 2 each; A runs the rest. Integration-test steps on Studionet (R2 S13, R4 S09) run once (A run only). If the A run shows that the boilerplate's football tests in `tests/integration/` send transactions when R3's command runs, R3's B runs target `tests/integration/test_my_contract.py` only; this is the only allowed change. Studionet is rate-limited (500 requests per hour, shared): live runs are spaced out, independent polling is every 25 s, and `-32029` / HTTP 429 back off for 60 s or more.

## 8. Analysis

A funnel table per route (furthest stage reached as documented, and with fixes), every blocker with its step, error excerpt, cause (file:line), fix and fix type (docs, template, SDK, network), median B times, and command counts. `verify.py` (standard library only) re-derives every table cell from `results/steps.jsonl`, `results/control.jsonl` and the step logs, and checks the log hashes in `MANIFEST.sha256`.

## 9. What would change the conclusion

- If NC1 fails in a window, route results from that window are void and are re-run.
- If a route's documented command works on a retry with nothing changed, it is reported as flaky, not as a blocker.

## Amendments

**Amendment 1 (5 Dec 2026, 13:35 UTC, after the first attempt at R1, before any other route run).** Harness defect, not a route finding. The harness's pseudo-terminal had no window size (0 rows × 0 columns). Under it, `genlayer new myProject` created the project and then its spinner redrew without end (about 4 MB of cursor-up/clear-line codes per second; reproduced once outside the harness with `script`, which also sets no size). A real terminal always has a size. Fix: the harness now sets 50 × 200 on every pseudo-terminal, and keeps at most the first and last 2 MB of a step's output. Run `R1-A` (two steps logged, S03 killed by hand after 10 minutes and not logged) is **void**; the R1 A run restarts from an empty machine as `R1-A2`. Nothing else changes.

**Amendment 2 (5 Dec 2026, 14:50 UTC, after the four A runs, before any B run).**

1. *Fix sets for the B runs* (files `routes/R*.fixes.B.json`, frozen now):
   - R1: instead of the user-level workarounds found in the A run (deploy with `--contract`, edit the runner line), the B runs apply the **proposed template** (`patches/template-default/`, the content of `patches/genlayer-cli-template.patch`) right after `genlayer new`, then run the documented `genlayer deploy` unchanged. The CLI's string-argument fix is applied to the installed CLI as a stand-in for a patched release (`patches/genlayer-cli.patch`), and the write passes `'"1"'`. This makes the three R1 B runs also the NC3 runs (fixed template must succeed 3/3) and saves 6 transactions.
   - R2: `genlayer network set studionet`, `genlayer deploy --contract contracts/football_bets.py`, the CLI stand-in, and `'"1"'`. The integration-test step is not run in B (A run only, as pre-registered).
   - R3: the six A-run fixes (header line, `Address(...)` in the direct test, run only the reader's test file, `genlayer-test>=0.30.2`, explicit fees, typed sender address in the read).
   - R4: B runs stop after the GLSim stage; the Studionet step is A run only, as pre-registered.
2. *Contingency 7a* was used in R3, for a different reason than foreseen: the boilerplate's integration file fails to *import* (it is not that it sends transactions), which stops the whole directory before the reader's test runs. Running only `tests/integration/test_my_contract.py` is the fix recorded as F3.
3. *Operator interruption in R2-A.* The operator's shell timeout killed R2-A during the first `pytest tests/direct/` (no log was written for that attempt). The half-unpacked GenVM library it left behind broke the next attempt; step X1 removes it and is marked as an operator repair, not a route fix. A real interruption (Ctrl-C) during a first test run would leave the same state; this is reported as an observation, not as a blocker.
4. *Shared machine.* Other workloads on this 2-CPU machine kept the load average between about 20 and 35 during the A runs (for example `genvm-lint` took 382 s, 256 s and 503 s on three calls). From the R3-A resumption on, every step log records the load average at its start and end. Times are reported with this caveat; they are upper bounds for a quiet machine, not typical values.
5. *Result files.* Per-run records moved from `results/steps.jsonl` to `results/runs/<run>.jsonl` after another process's git operation reset the tracked file during R2-A (R2-A's first eight records were lost; their logs were not). `verify.py` derives every result from the logs, not from these records.

**Amendment 3 (5 Dec 2026, 15:00 UTC, during the first R1 B run).** Harness defect, not a route finding. With the proposed template, `genlayer deploy` asks for the keystore password while the CLI's "Executing file" spinner is still redrawing, so the output never goes quiet and the harness (which answered prompts only after 0.6 s of silence) never typed the password; the step hung with nothing sent (sender nonce 0 on Studionet). A person sees the prompt and types. The harness now also answers a password prompt that has been on screen for 1.5 s while output continues (logged with `"under_spinner": true`). Run `R1-B1` is **void** (S01–S08 and T1 logged, S09 killed by hand after about 4 minutes); the three R1 B runs are `R1-B1r`, `R1-B2`, `R1-B3`. The overlap of a spinner and a password prompt is reported as a usability observation.

**Amendment 4 (5 Dec 2026, 15:45 UTC, after all runs, while writing `verify.py`).** (a) Citation typo: R2 step S01 (`npm install -g genlayer`) cited `bp:21`; the command is on `bp:22` of the boilerplate README (line 21 is the Python requirement). The command itself was always verbatim; only the line number in `routes/R2.json` and the stored excerpt changed. (b) The R4 B-run fix set (`routes/R4.fixes.B.json`) was completed after R4's A run ended and before any R4 B run: the test-import fix (G1) and the test call-style patch (G2). (c) Not pre-registered: a docs smoke test (`ci/docs_smoke.sh`, 2 Studionet transactions, total 39 of 40) was run on the patched docs page to check the docs patch itself. Its first attempt failed on a genlayer-test version conflict; the script now runs the direct test before upgrading genlayer-test.
