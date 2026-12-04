# preflight: will validators agree on your contract?

**Before you deploy an Intelligent Contract, preflight tells you whether GenLayer validators will agree on its LLM and web logic. It reads the contract offline and flags the equivalence patterns that made validators disagree in 408 measured studionet transactions. Then, if you want proof, it deploys the contract to studionet, runs each sample input a few times and reports, input by input, how often validators agreed, how many rounds and idle seats it cost, which validator models voted which way, and what to change. In its live demo a free-text summary compared with `strict_eq` stalled on 6 of 6 runs (4 rounds each, 96 validator seats spent, nothing accepted); the same summary checked by a short validator in code agreed on 6 of 6 in round 1. The lint flagged the first one before anything was sent.**

![Same task, two equivalence choices: every live run](docs/before_after.svg)

A contract that cannot reach agreement does not fail cheaply. Every round re-runs the LLM call or the web fetch on every validator in the committee, then the network rotates the leader and does it again, up to four times, and the transaction still ends UNDETERMINED. That is wasted work, idle seats and stalled rounds for the people running validators, and a broken feature for the person who wrote the contract. preflight moves that discovery to before deployment.

---

## Key numbers

| | Result |
|---|---|
| Live demo on studionet | **49 transactions** (4 deployments, 45 calls), every hash in [docs/LIVE_EVIDENCE.md](docs/LIVE_EVIDENCE.md). 499 paced RPC requests, 0 rate-limit back-offs |
| Free-text summary, `strict_eq` | **0 of 6 accepted**, all 4 rounds, decided in a median 46–49 s, 4.0 rounds' worth of fee. 57 disagree votes, 0 agree |
| Same summary, validator written in code | **6 of 6 agreed in round 1**, median 6.2–6.6 s, 1.0 round's fee |
| Raw BTC price in cents, `strict_eq` | 3 of 6 agreed in round 1; the rest needed a new leader (1.5 rounds on average). With a 0.5% tolerance in code: 4 of 4 in round 1 |
| One-word mood, raw reply under `strict_eq` | 2 of 8 agreed in round 1 and 2 of 8 ended UNDETERMINED. Leaders answered `Positive`, `positive`, an 82-word essay, and once a service notice from an LLM provider. Mapping the reply onto a fixed list first: 8 of 8 accepted, 5 of 8 in round 1 |
| Offline lint against the benchmark contract | Its only **high** finding is on the one cell that stalled 24 of 24 times. It flags the raw price (18 of 24 in round 1) as medium. On the 11 cells that agreed 24 of 24 in round 1 it raises nothing high; it marks two as fragile (medium) and three as slower or prone to drift (low) |
| Verdict engine replayed on the benchmark | All 408 shipped transactions, 17 cells: 1 STALLS, 1 UNRELIABLE, 1 UNUSABLE, 4 ROTATES, 10 PASSES, the same conclusions the benchmark drew by hand ([report](docs/benchmark-replay/REPORT.md)) |
| Tests | **100**, including the example contract and a generated harness run under the real GenVM SDK (genlayer-test direct mode) |

All numbers on this page come from the studionet runs on 4 Dec 2026 listed in [docs/LIVE_EVIDENCE.md](docs/LIVE_EVIDENCE.md), or from [research/equivalence-benchmark](../../research/equivalence-benchmark/), which preflight uses as its rule base.

## Quick start (about 5 minutes)

Offline, nothing to install (Python 3.10+):

```bash
git clone https://github.com/yoyoblair333-wq/clarke-validator-kit.git
cd clarke-validator-kit/tools/preflight
python3 preflight.py lint examples/support_desk.py
python3 preflight.py lint /path/to/your_contract.py
```

Live, on studionet (needs one package; the throw-away key is created for you and never printed):

```bash
python3 -m venv .venv && . .venv/bin/activate
pip install -r requirements.txt
python3 preflight.py run examples/support_desk.spec.json --runs 1 --limit 1 --out /tmp/pf-try
```

That sends one deployment and one call, waits for finality (about a minute) and writes `/tmp/pf-try/REPORT.md`. This exact command was run from a fresh virtual environment for this README: [docs/live/quickstart](docs/live/quickstart/REPORT.md). Drop `--limit 1` and `--runs 1` to run the whole example (28 calls, about 12 minutes).

To try your own contract, copy [`examples/support_desk.spec.json`](examples/support_desk.spec.json), point `contract` at your file and write a few inputs. To try a single nondeterministic function that is not in a contract yet, use `"function": "my_file.py:my_function"` instead (see [Testing one function](#testing-one-function)).

## What the output looks like

The lint, on the example contract:

```
examples/support_desk.py: 2 finding(s)

  PF101  HIGH   line 117, summary_exact() via strict_eq
      strict_eq on free LLM text: validators will not agree
      Why: strict_eq on free LLM text was accepted 0 of 24 times: every transaction used all 4
      rounds, ended UNDETERMINED, cost 4x the fee of an accepted summary and took a median 92 s
      to decide.
      Evidence: research/equivalence-benchmark/README.md, section 3, row summarize/strict
      Fix: Return a canonical value instead (a label from a fixed list, a number, a hash of
      normalised text), or keep the text and judge it with gl.vm.run_nondet and a validator
      written in code (length, allowed words, facts present in the source).

  PF102  MEDIUM line 137, btc_exact() via strict_eq
      strict_eq on a raw web value: about 1 in 4 round-1 disagreements
      ...
```

The live run ends with one line per input and a full report ([example](docs/live/support-desk/REPORT.md)):

```
2 of 8 inputs will likely stall or fail to agree (2 STALLS, 2 ROTATES, 4 PASSES).
  ✓ triage: double charge        Agrees in round 1: 3 of 3 runs agreed in round 1.
  ↻ triage: login loop           Agrees, but sometimes needs a new leader: 2 of 3 runs agreed in round 1, ...
  ✕ summary_exact: late parcel   Likely to stall: 0 of 3 runs agreed in round 1, 3 ended UNDETERMINED after
                                 4 rounds. Likely cause: strict_eq on free text. Switch to a canonicalised
                                 value or a code validator.
  ...
```

For every input the report gives: round-1 agreement with a 95% Wilson interval, how each run ended, rounds used, validator seats (agree / disagree / idle / timeout), every distinct leader output, a vote table per validator model, the time from PENDING to decision and to finality, the fee as "rounds' worth", the lint findings for that method, numbered fixes with the benchmark section behind each, and a link to every transaction on the studionet explorer. It also writes `report.json` (every number) and `chart.svg`.

## What it checks

### Offline rules (`preflight lint`)

The lint parses the contract with Python's `ast` module. It imports nothing, executes nothing and makes no network call. It follows calls into functions defined in the same file, at any depth, with Python's scoping (two methods that each define a local `run` are not confused).

| Rule | Severity | Pattern | Measured? |
|---|---|---|---|
| PF101 | high | `strict_eq` on a function that returns free LLM text | yes: 0 of 24 accepted |
| PF103 | high | `strict_eq` on a whole web response (body or page text, not parsed) | no: follows from how strict equality works |
| PF102 | medium | `strict_eq` on a raw web value that is not coarsened | yes: 18 of 24 in round 1 |
| PF105 | medium | a judge principle's output returned or stored with no check in code | yes: an output with leaked model reasoning was accepted 3–0 |
| PF107 | medium | `strict_eq` on a structured LLM answer that carries free text (a quote, a reason) | yes: passed only because every model copied the same short sentence |
| PF110 | medium | `strict_eq` on a short LLM answer ("one word") that is not normalised | live demo above, not in the benchmark |
| PF104 | low | an LLM judge on a number the code could compare | yes: same agreement, 1.6 to 2.3 times slower |
| PF106 | low | non-comparative criteria such as "any reasonable category" | yes: label drift on ambiguous input |
| PF108 | low | comparative LLM judge on free text | yes: slowest option (median 27.5 s), 1 of 24 stalled |
| PF109 | low | a `run_nondet` validator that never checks the leader's result type | no |

Every measured rule quotes its number and the benchmark section it comes from in the finding itself, so a reader can check it. `--fail-on high|medium|low|never` sets the exit code for CI (default: fail on high).

preflight complements `genvm-lint`, which checks structure, storage types and nondeterministic calls outside a principle block. preflight only asks: will validators agree on this, and is what they agree on usable?

### Live verdicts (`preflight run`)

| Verdict | Meaning |
|---|---|
| ✕ STALLS | fewer than half the runs were accepted |
| ✕ UNRELIABLE | some runs were not accepted |
| ! UNUSABLE | accepted, but an accepted output was empty or held leaked model reasoning |
| ↻ ROTATES | every run was accepted, but some needed a new leader (extra rounds, extra fee) |
| ↓ ROLLS BACK | validators agreed that the call fails (the contract raised); check that this is intended |
| ✓ PASSES | every run agreed in round 1 |

The verdict comes with the most likely cause, worked out from the lint findings for that method, the principles it uses and the outputs that honest nodes produced for the same transaction (the leaders of consecutive rounds each run the function themselves). The causes it can name: `strict_eq` on free text, on a whole web response, on a raw number that moves between reads, or on an object with free text; outputs that differ only in case, spacing or punctuation; an input that more than one label fits; a code validator rejecting the leader; an LLM judge disagreeing with itself across models.

Fixes are concrete. For a moving number it reports the largest gap seen between honest reads and the tolerance in basis points that would have absorbed it. For text that differs only in formatting it reports how many of the differing outputs normalise to the same value.

## Testing one function

A nondeterministic function does not need to be in a contract yet. Write it as ordinary GenLayer Python that calls an equivalence principle and returns the agreed value:

```python
def mood(headline: str) -> str:
    def run() -> str:
        return ask(headline)
    return gl.eq_principle.strict_eq(run)
```

and point a spec at it with `"function": "headline_mood.py:mood"`. preflight appends a throw-away contract with one write method, `probe(args_json)`, that calls your function with each case's `args` and returns the agreed value as JSON. Everything that decides agreement still happens inside your function. `preflight.py harness file.py:function` prints the generated contract so you can read it or run `genvm-lint` on it first.

## Spec file

```json
{
  "name": "support-desk",
  "contract": "support_desk.py",
  "constructor_args": [],
  "runs": 3,
  "cases": [
    {"id": "triage: double charge", "method": "triage", "args": ["Hello, my card was charged twice ..."]},
    {"id": "btc_exact", "method": "btc_exact", "args": [], "runs": 6}
  ]
}
```

| Key | |
|---|---|
| `contract` or `function` | exactly one: a contract file, or `file.py:function_name`. Paths are relative to the spec |
| `constructor_args` | arguments for the deployment (default none) |
| `method` | default method for cases that do not name one (contract mode) |
| `runs` | runs per input, 1–50 (default 3; `--runs` overrides it; a case's own `runs` wins) |
| `cases` | `id`, `args` (a list), optional `method` and `runs` |

Unknown keys are rejected, so a typo does not silently change the run.

## Command reference

```
preflight.py lint CONTRACT.py [--function NAME] [--json] [--fail-on high|medium|low|never]
preflight.py run SPEC.json [--out DIR] [--runs N] [--lanes K] [--rpm R] [--limit T] [--dry-run]
preflight.py report SPEC.json --out DIR [--runs N] [--collect]
preflight.py harness FILE.py:FUNCTION
preflight.py replay-benchmark [--out DIR]
```

`run --dry-run` prints the plan and the lint and sends nothing. `run` is resumable: run it again with the same `--out` and it skips what was already sent. `report --collect` fetches transactions that were not final yet and re-renders.

## Method

- **Same measurements as the benchmark.** The receipt code is adapted from the benchmark's collector ([`scripts/collect.py`](../../research/equivalence-benchmark/scripts/collect.py)): *round-1 agreement* is round 0's `consensus_round` being `Accepted`; *final status* is `lifecycle.outcome`; *rounds* are entries in `consensus_history.consensus_results`; *decided* runs from round 0's `PENDING` timestamp to the last round's `ACCEPTED`/`UNDETERMINED` timestamp, and *finalized* to `FINALIZED`, both the node's own timestamps; *fee* is `fees.consumed.executionConsumed`, shown as a multiple of the mean one-round fee in the same run. Intervals are 95% Wilson score intervals, the benchmark's formula.
- **Seats** are every validator receipt in every round (the leader's own receipt is not counted). *Idle* is the vote label studionet reports; we read it as "had not voted when the round was decided".
- **Models** are read from each receipt's node configuration. Prefixes such as `policy:prd-` and `google/` are stripped so one model is counted once.
- **Order.** Jobs are interleaved (run 1 of every input, then run 2, …) so a slow minute on the network does not land on one input only. Each sender account ("lane") sends one transaction at a time, so there are no nonce races; lanes run in parallel.
- **Pacing.** Every request, including polling, goes through one pacer: 60 requests a minute by default (`--rpm`), with exponential back-off from 5 s to 60 s on `-32029` or HTTP 429. The SDK's own wait loop is not used because it is not paced. The demo sent 499 requests and never hit the limit.
- **Keys.** Throw-away studionet accounts under the role names `preflight-0`, `preflight-1`, … in `~/.config/glkit/keys.json` (or `GLKIT_KEYS`), file mode 600, created on first use, never printed or written anywhere else.

## How it was verified

1. **Lint against measured outcomes.** [`tests/test_lint.py`](tests/test_lint.py) runs the lint over the benchmark's own contract, which exercises every principle on four tasks, and checks the findings against the 17 measured cells: high only on the cell that stalled every time; medium on the raw price; nothing high or medium on `classify/strict`, the canonical cells or any `run_nondet` validator.
2. **Verdicts against measured outcomes.** `replay-benchmark` feeds the 408 shipped transactions through the verdict engine; [`tests/test_tooling.py`](tests/test_tooling.py) checks that it reproduces the benchmark's conclusions (strict summary STALLS, raw price ROTATES, canonical price PASSES, the leaked-reasoning cell UNUSABLE).
3. **The contracts behave as the findings predict.** [`tests/test_contracts_direct.py`](tests/test_contracts_direct.py) runs the example contract and a generated harness under the real GenVM v0.2.16 SDK with web and LLM mocked: free-text `strict_eq` fails on any rewording, the code validator accepts a rewording and rejects leaked reasoning, an empty or overlong summary and an invented order number, a one-cent price move breaks raw `strict_eq` and not the tolerance, `Positive` vs `positive.` breaks the raw mood and not the canonical one. Both pass `genvm-lint check`.
4. **Live.** Three specs on studionet (49 transactions). Each verdict matched the lint's prediction: the PF101 method stalled, the PF102 method rotated, the PF110 function failed on formatting (its report found 9 of 33 differing outputs identical after lowercasing), and each fixed version agreed.
5. **Unit tests** for the pacer and back-off (with a fake clock), key handling, spec validation, the run plan, the harness builder, Markdown and SVG rendering and the command line.

## Limits and what is not verified

- **A few runs prove little.** Three runs that all agree give a 95% interval of 44–100%. A clean result means "no problem seen", not "no problem". Use more runs for anything that matters; inputs that more than one answer fits are where problems show.
- **Studionet only.** Committee size, models, idle rate and fees are studionet's on one day. Nothing was run on Bradbury, Asimov or Clarke; the chain-4221 RPC was not reachable from where this was built.
- **The lint is a heuristic over source text.** It sees functions in the same file only, it cannot know how long an LLM answer will be (it reads prompt wording such as "one word" to tell PF110 from PF101), and a helper whose name looks like rounding (`round`, `normalise`, `bucket`…) counts as coarsening. It can miss things: in the benchmark the leaked-reasoning output passed through a non-comparative call whose result *was* parsed, so PF105 did not fire there; the live verdict UNUSABLE is what catches that case.
- **Validator outputs in receipts.** A disagreeing validator's receipt often repeats the leader's value (for judge principles it is not the validator's own computation), so causes are worked out mainly from the outputs of successive leaders. Votes cannot be traced to a particular judgement.
- **Fees** are studionet's accounting in base units, shown relative to one round. No conversion to money is made or implied.
- **Not covered:** appeals, multi-contract calls, storage effects, adversarial inputs (see [`research/adversarial`](../../research/adversarial/)), and anything a contract does outside its equivalence blocks.

## Reproduce

```bash
pip install -r requirements-dev.txt
./run_all.sh            # 100 tests, genvm-lint on the example and a generated harness, the lint demo,
                        # the benchmark replay, every report and docs/LIVE_EVIDENCE.md from shipped data
LIVE=1 ./run_all.sh     # also re-runs the three example specs on studionet (about 50 transactions)
```

## Files

| Path | What |
|---|---|
| `preflight.py` | Command line |
| `preflight_core/lint.py` | Offline rules PF101–PF110 |
| `preflight_core/evidence.py` | The benchmark facts each rule quotes, with their sections |
| `preflight_core/receipts.py` | Transaction → per-run metrics (adapted from the benchmark's collector) |
| `preflight_core/analyze.py` | Per-input statistics, verdict, cause and fixes |
| `preflight_core/harness.py` | Wraps one function in a throw-away contract |
| `preflight_core/live.py` | Paced, retrying studionet client; key handling |
| `preflight_core/runner.py` | Spec loading, the run, collection, report building |
| `preflight_core/report.py` | Markdown report and SVG chart |
| `examples/` | `support_desk.py` (risky methods next to their fixes), `headline_mood.py`, three specs |
| `docs/LIVE_EVIDENCE.md` | Every live transaction hash, with outcome and explorer link |
| `docs/live/<run>/` | Each live run: `REPORT.md`, `report.json`, `chart.svg`, `run.json`, trimmed `tx/` |
| `docs/benchmark-replay/` | The verdict engine over the benchmark's 408 transactions |
| `scripts/live_evidence.py` | Builds `LIVE_EVIDENCE.md` and `before_after.svg` from the live runs |
| `tests/` | 100 tests; `fixtures/` holds four benchmark transactions |
