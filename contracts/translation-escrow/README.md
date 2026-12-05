# TranslationEscrow

Pay for a documentation translation only when its structure is intact and sampled passages keep
their meaning.

A funder locks GEN against an English Markdown/MDX page pinned by URL and sha256. A translator
submits the translated file. The contract checks it in two stages and settles the escrow:

* **Stage one, structure (ordinary code, no model).** Ten rules: front matter, code blocks, code
  content, headings, tables, block outline, inline code, URLs, numbers, HTML/MDX tags. Any failure
  ends the job in `REJECTED` with the exact rule and a refund.
* **Stage two, meaning (sampled, non-comparative).** A seed that neither party controls picks `k`
  prose passages. For each one, the leader's model judges it under a fixed rubric; every validator
  reads the same two passages and decides whether that verdict is right.
* **Payout.** `PASS` pays the translator everything, `PARTIAL` pays pro rata above the funder's
  threshold, `FAIL`, `REJECTED` and `EXPIRED` refund the funder. Payments are messages executed on
  finalization, so an appeal that changes the outcome changes the payment.

One deployed contract holds any number of jobs. It is a reusable primitive for "pay when the work
meets an agreed standard" ([genlayer-docs `ideas.mdx:14`](https://github.com/genlayerlabs/genlayer-docs/blob/a171ba9/pages/developers/intelligent-contracts/ideas.mdx),
Performance-based Contracting), built for the kind of work GenLayer's own docs need.

* Contract: [`contract/translation_escrow.py`](contract/translation_escrow.py) (runner `py-genlayer:1jb45aa8...`, GenVM `v0.2.16`)
* Pre-registration: [`PREREG.md`](PREREG.md), committed in `5ee05d5f` before any code (sha256 `d01518dd...9d2f`)
* Tests: [`tests/`](tests/), 94 Direct Mode tests (genlayer-test 0.29.2)
* Studionet: **prepared, not run yet** (see [Results](#results)); the Explorer link goes here after the run

## How it works

```
OPEN ──submit──▶ REJECTED                 stage one failed: refund, reason S1..S10, no model call
  │                │
  │                └──▶ SUBMITTED ──evaluate──▶ PASS | PARTIAL | FAIL     stage two, settled
  └──refund_expired (deadline passed, nothing submitted)──▶ EXPIRED       refund
```

| Method | Who | What it does |
|---|---|---|
| `create_job(source_url, source_sha256, target_lang, deadline, k, partial_bps, salt_hash, reveal_hours)` payable | funder | reads the source once (`strict_eq`), checks its sha256, stores it, returns the job id |
| `submit(job_id, translation_url, translation_sha256)` | translator | reads the translation (`strict_eq`), checks its sha256, runs stage one; `REJECTED` refunds |
| `evaluate(job_id, salt)` | funder (or anyone after the reveal window) | draws the sample, runs stage two, pays |
| `refund_expired(job_id)` | anyone | after the deadline, refunds a job nobody submitted to |
| `get_job`, `get_job_count`, `check_structure(source, translation)`, `preview_sample(job_id, salt, sha)` | views | read state; test a draft against stage one; audit a sample |

### Consensus design

| Step | Non-deterministic part | How validators agree |
|---|---|---|
| read a file | `gl.nondet.web.get` | `gl.eq_principle.strict_eq`: every validator must return byte-identical `{status, text, sha256}`; the sha256 must then equal the one pinned on chain, so a moving URL fails instead of splitting the vote |
| stage one | none | plain code over stored text: every validator computes the same rule and reason |
| draw the sample | none | `seed = sha256("translation-escrow/v1|job|salt|translation_sha256")`, passages ranked by `sha256(seed|i)` |
| judge a passage | the model | `gl.vm.run_nondet`, one block per sampled passage. Leader: `{"kept", "rule", "evidence"}`. Validator: a code check of the verdict's shape (no model call if it is malformed or an error), then its own model reads the same passages and rubric and answers `{"verdict_correct"}`. It never writes a second verdict to compare |
| pay | none | EVM transfer messages (`gl.evm.contract_interface`), sent on finalization |

Why the salt: if the seed used only the translator's file, the translator could re-save it with a
trailing space until the sample avoided the weak passages. The funder commits `sha256(salt)` before
any translation exists and reveals it in `evaluate`, and the translator's file hash enters the
seed, so neither side can choose the sample. If the funder never reveals, after `reveal_hours`
anyone may evaluate without the salt, and then every passage (up to 12) is judged: holding back
the salt buys the funder a larger sample, not a fresh small one.

### Stage one rules

Paired by position after parsing both files the same way (front matter, fenced code, ATX headings,
pipe tables, everything else is prose). The first failing rule is the reason.

| Rule | Fails when |
|---|---|
| S1 `FRONT_MATTER_KEYS` | front-matter keys differ (names or order) |
| S2 `CODE_BLOCKS` | the number of fenced code blocks or an info string (`bash`, `python`) differs |
| S3 `CODE_CONTENT` | a code block differs beyond whitespace |
| S4 `HEADINGS` | the number of headings or their levels differ |
| S5 `TABLES` | the number of tables or a table's rows x columns differ |
| S6 `OUTLINE` | the sequence of block kinds differs (a paragraph merged, split, dropped) |
| S7 `INLINE_CODE` | inline code spans in a block differ |
| S8 `URLS` | link, image, autolink or bare URLs in a block differ |
| S9 `NUMBERS` | digit runs in a block differ (full-width digits count as ASCII) |
| S10 `TAGS` | HTML/MDX tags in a block differ (`<Callout type="warning">`) |

S7 to S10 compare multisets per block, because a correct translation may reorder a sentence
(Japanese usually does). So two numbers swapped inside one paragraph pass stage one; that is a
meaning error and stage two's job.

### Stage two rubric (frozen in `PREREG.md`)

The translation keeps the meaning only if: R1 it is in the target language (names, product terms,
code, commands and URLs may stay); R2 no polarity is reversed; R3 every number, unit, limit and value
refers to the same thing; R4 steps and conditions keep their order; R5 nothing is left out (warnings
included); R6 nothing is added. Wording, sentence order, grammar and typography may differ freely.

### Payout

`share = kept / sampled`. All kept: `PASS`, the translator gets the whole escrow. Otherwise, if
`share * 10000 >= partial_bps`: `PARTIAL`, the translator gets `amount * kept // sampled` and the funder
the rest. Otherwise `FAIL`, full refund. `partial_bps = 10000` turns partial payment off.

## Pay a translator safely in 15 minutes

You need Python 3.11+, `pip install genlayer-py==0.19.2`, a studionet account with some GEN, and a
public GitHub repository for the files. The commands below run in one Python session; `c` is your
client and `ESCROW` the contract address (deploy your own with step 1, or use the one in
[Results](#results) once it is published).

```python
from genlayer_py import create_account, create_client
from genlayer_py.chains import studionet
c = create_client(chain=studionet, account=create_account(MY_KEY))
```

**Funder (about 8 minutes)**

1. Deploy the contract once (skip if you use an existing one):
   `ESCROW = c.wait_for_transaction_receipt(transaction_hash=c.deploy_contract(code=open("contract/translation_escrow.py").read(), args=[]), wait_until="decided")["data"]["contract_address"]`
2. Push the English page and copy its raw URL **at a commit**, for example
   `https://raw.githubusercontent.com/<owner>/<repo>/<40-character commit>/docs/page.md`.
   A branch URL can change under you; a commit URL cannot.
3. Hash it: `sha256sum page.md`.
4. Make a salt and keep it private until step 9: `python3 -c "import secrets; print(secrets.token_hex(16))"`.
5. Hash the salt: `python3 -c "import hashlib,sys; print(hashlib.sha256(sys.argv[1].encode()).hexdigest())" <salt>`.
6. Open the job (here 1 GEN, Spanish, 4 passages sampled, partial payment from 75%, 48 hours to reveal):

   ```python
   tx = c.write_contract(address=ESCROW, function_name="create_job", value=10**18,
                         args=[SOURCE_URL, SOURCE_SHA256, "es", "2027-01-31T00:00:00Z", 4, 7500, SALT_HASH, 48])
   c.wait_for_transaction_receipt(transaction_hash=tx, wait_until="decided")
   job_id = c.read_contract(address=ESCROW, function_name="get_job_count", args=[])
   ```

   The receipt shows `status: OPEN` in `get_job(job_id)`, with the number of prose passages found.
   Send the job id, the source URL and the rules above to your translator.

**Translator (about 5 minutes)**

7. Before you submit, test your draft against stage one for free (a view call, no transaction):
   `c.read_contract(address=ESCROW, function_name="check_structure", args=[english_text, my_text])`.
   It returns `{"ok": true}` or the rule and the block that failed. Fix until it is `ok`:
   leave code blocks, inline code, URLs, numbers and tags exactly as they are, and keep one
   paragraph per paragraph.
8. Push your file, hash it (`sha256sum page.es.md`) and submit its raw URL at a commit:
   `c.write_contract(address=ESCROW, function_name="submit", args=[job_id, MY_URL, MY_SHA256])`.
   `get_job(job_id)["status"]` is now `SUBMITTED` (or `REJECTED` with the reason).

**Funder again (about 2 minutes)**

9. Reveal the salt; this draws the sample, judges it and pays:
   `c.write_contract(address=ESCROW, function_name="evaluate", args=[job_id, SALT])`.
10. Read the result: `get_job(job_id)` lists the sampled passages, each verdict with its rule and
    evidence, the status, and what was paid and refunded. Anyone can recompute the sample with
    `preview_sample(job_id, SALT, translation_sha256)`.

If nobody submits before the deadline, anyone can call `refund_expired(job_id)`. If the funder
does not reveal within `reveal_hours`, anyone can call `evaluate(job_id, "")`. If either side
thinks a verdict is wrong, appeal the `evaluate` transaction during the finality window: the
payment messages wait for finalization.

## Results

### H1, stage one in Direct Mode: supported, 10 of 10

Each fault is one edit of the faithful Spanish translation ([`scripts/make_cases.py`](scripts/make_cases.py),
files in [`data/faults/`](data/faults/)). Every one is `REJECTED` at `submit` with the
pre-registered rule, and the model was called 0 times (Direct Mode's model lookup is wrapped and
counted; no model mock is registered). Record: [`results/local/stage_one.json`](results/local/stage_one.json).

| Fault | Edit | Reason recorded |
|---|---|---|
| F01 | front-matter key `title` → `titulo` | S1 `FRONT_MATTER_KEYS` |
| F02 | Python code block removed | S2 `CODE_BLOCKS`: 2 code blocks in the source, 1 in the translation |
| F03 | `genlayer-test==0.29.2` → `0.29.1` in a code block | S3 `CODE_CONTENT`: code block 1 |
| F04 | heading `## Instalación` removed | S4 `HEADINGS`: 5 vs 4 |
| F05 | table column removed | S5 `TABLES`: 4x3 vs 4x2 |
| F06 | two paragraphs merged | S6 `OUTLINE`: 15 vs 14 blocks |
| F07 | `` `direct_vm` `` → `` `vm_directo` `` | S7 `INLINE_CODE`: block 7 |
| F08 | docs link → `/es/` path | S8 `URLS`: block 15 |
| F09 | `5 validadores` → `4 validadores` | S9 `NUMBERS`: block 15 |
| F10 | `<Callout type="warning">` → `type="advertencia"` | S10 `TAGS`: block 11 |

Controls, Direct Mode: the faithful Spanish and Japanese translations pass all ten rules (NC3);
the Spanish translation with only whitespace changes inside code blocks passes (NC2); the English
page submitted as the Spanish translation passes stage one (NC1, first half); every fault and
meaning file differs from its base in one place only (NC4).

### H2, stage two on studionet: not judged yet

The studionet arm is prepared and has not run: the network slot was not free during the build.
[`scripts/run_studionet.py`](scripts/run_studionet.py) sends 28 planned transactions (hard cap 30,
retries included): faucet, deploy, then `create_job`, `submit`, `evaluate` for the faithful Spanish
(C1) and Japanese (C2) translations, five planted meaning changes (Spanish: M1 negation, M2 two
numbers swapped, M3 two steps swapped; Japanese: M4 a warning omitted, M5 a claim added) and the
English copy (NC1), and one stage-one case on chain (F10). `--dry-run` checks that every file the
validators will read is public at the pinned commit and identical to `data/` (it passes at
`f07bc471`). [`scripts/judge_h2.py`](scripts/judge_h2.py) judges H2 from the saved run, per
language, and writes `results/studionet/h2.json`.

What Direct Mode does show for stage two (model mocked, so plumbing only): the sample follows the
seed rule; each sampled passage is one validator block; one passage not kept at `k = 7` is
`PARTIAL` 6/7 with payment plus refund equal to the escrow; two not kept is `FAIL`; a validator
whose model rejects the verdict disagrees; a malformed or failed leader verdict is refused without
a model call; an unusable model answer reverts the transaction and leaves the job `SUBMITTED`.

## Limits, stated plainly

* **The weakest point is the model.** Stage two is only as good as the validators' models in the
  target language. Nothing here is claimed beyond Spanish and Japanese, and nothing for those
  until the studionet arm runs and is reported per language.
* **Sampling can miss.** With `k` of `N` passages judged, one bad passage is caught with
  probability `k/N` (tested: each passage is drawn `k/N` of the time within 3 points over 12 000
  seeds). Funders who need every passage checked set `k >= N` (up to 12).
* **Stage one is strict by design.** Translated code comments, localized anchors (`#heading-slug`)
  and localized doc URLs fail it. Indentation-only changes in code pass (S3 compares
  whitespace-separated tokens), which is wrong for languages where indentation matters, such as YAML.
  Headings, tables and code are checked only by stage one, never by the model.
* **No salt means a weaker sample.** A job created with an empty `salt_hash` uses an empty salt,
  which the translator can predict.
* **Files are read once.** Each file is fetched once and stored on chain (48 000 bytes at most),
  so a later fetch failure or GitHub rate limit cannot change a verdict.
* Studionet is a test network run by GenLayer. Nothing here was deployed on a mainnet.

## Reproduce

```bash
bash setup_env.sh                  # once: venv with genlayer-test 0.29.2 + GenVM v0.2.16 (about 217 MB)
python3 -I verify.py               # every check below; exits 1 on any failure
```

`verify.py` checks the pre-registration hash and that it was committed once, before the contract;
the manifest; that `data/` is exactly what `scripts/make_cases.py` writes; the full test suite and
H1 10/10 with 0 model calls; `genvm-lint check` (when installed); the studionet record (when it
exists) and its 30-transaction cap; and the folder's hygiene (wording, no validator `node_config`
blocks, no private key from the local key file). Without the toolchain, the test checks print
SKIP with the reason; outside a git checkout, the history checks print SKIP. `TE_NETWORK=1` adds
the check of the pinned files on GitHub.

`genvm-lint 0.11.0`: `check` passes (lint + SDK validation, 8 methods) and `typecheck` reports no
type errors.

## Files

| Path | What |
|---|---|
| `PREREG.md` | rules, seed, rubric, payout, H1-H2, controls, studionet plan, frozen before the code |
| `contract/translation_escrow.py` | the contract |
| `tests/` | Direct Mode tests: `test_structure.py` (H1, controls, each rule), `test_meaning.py`, `test_escrow.py`, `test_sampling.py` |
| `data/source/` | the English page (a short Direct Mode guide written for this test) |
| `data/faithful/` | the Spanish and Japanese translations |
| `data/faults/`, `data/meaning/`, `data/controls/` | the planted cases, written by `scripts/make_cases.py` |
| `scripts/run_studionet.py`, `scripts/judge_h2.py` | the studionet arm and its judgment |
| `results/local/stage_one.json` | H1 and stage-one control record |
| `setup_env.sh`, `verify.py`, `MANIFEST.sha256` | toolchain, checks, file hashes |
