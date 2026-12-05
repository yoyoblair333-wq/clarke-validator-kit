# Pre-registration: "TranslationEscrow"

Written and committed before the contract, its tests, the test documents, the tutorial, the
studionet script or `verify.py` existed. Anything changed after this commit is listed in
`PREREG_AMENDMENTS.md` with the reason. The sha256 of this file is recorded in the commit that
adds the contract.

Pinned versions: genlayer-test 0.29.2 (Direct Mode), runner
`py-genlayer:1jb45aa8ynh2a9c9xn3b7qqh8sm5q93hwfp7jqmwsfhh8jpz09h6` (GenVM release `v0.2.16`),
genlayer-py 0.19.2 for the studionet arm, genlayer-docs `a171ba9`, Python 3.13.

## 1. What is built

A reusable escrow contract for one kind of work: translating a Markdown (or MDX) documentation
page. It is a contract primitive, not an app: one deployed contract holds any number of jobs.

* A **funder** calls `create_job` with GEN attached. The job pins the English source file by URL
  and sha256, names the target language, a deadline, the sample size `k`, the partial-payment
  threshold, a reveal window, and the sha256 of a secret salt (`salt_hash`, may be empty).
* A **translator** calls `submit` with the URL and sha256 of the translated file before the
  deadline. Stage one runs in that transaction.
* The funder reveals the salt with `evaluate`; stage two runs in that transaction and the escrow
  is settled. If the funder does not reveal within the reveal window, anyone may call
  `evaluate` without the salt (fallback, section 5).
* `refund_expired` refunds the funder when nobody submitted before the deadline.

Every payment is a message sent on finalization, so an appeal during the finality window that
changes an outcome also changes the payment.

Why this needs GenLayer: stage one is ordinary code, but "does this Spanish paragraph say what the
English one says?" is a judgment no deterministic check can make, and the escrow must not let one
party's model decide it. Validators re-check each judgment independently.

## 2. Stage one: structure (deterministic)

The fetch of the translated file runs in `gl.eq_principle.strict_eq`, so every validator must
return byte-identical content; the bytes must hash to the submitted sha256, else the submission is
refused (the job stays open). The source text is fetched and hash-checked the same way at
`create_job` and stored. Everything below is plain code over the two stored texts; **no model is
called in stage one**. The first failing rule, in the order S1 to S10, is the reason. A failure
ends the job in `REJECTED` with that reason and refunds the funder.

Parsing (both texts): CRLF and CR become LF, a leading BOM is dropped. Front matter is a first line
`---` up to the next line `---`. A fenced code block opens with a line of at most three spaces then
three or more backticks or tildes (the rest of the line, stripped, is the info string) and closes
with a line of at most three spaces then the same character at least as many times and nothing else
but whitespace; an unclosed fence runs to the end. Outside fences, a line starting with 1 to 6 `#`
and a space is a heading block on its own; other lines group into blocks separated by blank lines.
A block whose first line contains `|` and whose second line is a table delimiter row
(cells of `-` with optional `:`) is a table; its shape is (rows without the delimiter, cells in the
header row). Every other block is a prose block (paragraphs, lists, quotes, MDX components).

| Rule | Name | Fails when |
|---|---|---|
| S1 | `FRONT_MATTER_KEYS` | the list of front-matter keys (`key:` at column 0, in order) differs |
| S2 | `CODE_BLOCKS` | the number of fenced code blocks, or the info string of any of them, differs |
| S3 | `CODE_CONTENT` | a code block's content differs after splitting on whitespace (whitespace-only changes are allowed, every other character must be identical) |
| S4 | `HEADINGS` | the number of headings or the sequence of heading levels differs |
| S5 | `TABLES` | the number of tables or the shape of any table differs |
| S6 | `OUTLINE` | the sequence of block kinds (heading, prose, table, code) differs |
| S7 | `INLINE_CODE` | in any block (paired by position), the multiset of inline code spans differs |
| S8 | `URLS` | in any block, the multiset of link targets, image targets, autolinks and bare `http(s)` URLs differs |
| S9 | `NUMBERS` | in any block, the multiset of digit runs (outside inline code and URLs; full-width digits read as ASCII) differs |
| S10 | `TAGS` | in any block, the multiset of HTML/MDX tags (outside inline code) differs |

Rules S7 to S10 compare multisets per block, not sequences, because a correct translation may
reorder words inside a sentence (Japanese often does). A swap of two numbers inside one block
therefore passes stage one; catching it is stage two's job, and H2 tests that.

Limits frozen with the rules: a file is at most 48 000 bytes of UTF-8; the source has 1 to 200
prose blocks and none longer than 4 000 characters; `k` is 1 to 12.

## 3. Stage two: meaning (sampled, non-comparative)

Passages are the prose blocks. Because S6 passed, the i-th prose block of the source is paired
with the i-th of the translation. Headings, tables and code are covered by stage one only.

**Seed rule.** `seed = sha256_hex("translation-escrow/v1|" + job_id + "|" + salt + "|" + translation_sha256)`.
Each passage index `i` gets the key `sha256_hex(seed + "|" + i)`; the sample is the `k_eff` indices
with the smallest keys (ties by index), judged in ascending index order. `k_eff = min(k, N)`.
The salt was fixed (as its hash) by the funder before any translation existed, and the
translator's file enters the seed, so neither party alone can steer which passages are drawn.

**Judging.** Each sampled passage is one `gl.vm.run_nondet` block.

* Leader: the model reads the source passage, the translated passage and the rubric below and
  answers JSON `{"kept": bool, "rule": "NONE"|"R1".."R6", "evidence": "..."}`.
* Validator (non-comparative): a deterministic check first (the leader's result is a value, not an
  error; `kept` is a bool; `rule` is one of the seven; `kept` is true exactly when `rule` is
  `NONE`; evidence at most 200 characters), then the model reads the same two passages, the same
  rubric and the leader's verdict, and answers `{"verdict_correct": bool}`. The validator agrees
  when the verdict is correct. A `kept = false` verdict is correct when the passage breaks at
  least one rule; the cited rule number does not have to match. The validator never writes its own
  verdict for comparison.

**Rubric (frozen text).** The translation keeps the meaning only if all of these hold:

* R1 it is written in the target language (names, product terms, code, commands and URLs may stay as they are);
* R2 no statement has its polarity reversed (can/cannot, must/must not, always/never, enable/disable);
* R3 every number, unit, limit and value refers to the same thing as in the source;
* R4 steps, conditions and sequences keep their order and their dependencies;
* R5 nothing is left out: every instruction, condition, warning and caveat of the source is present;
* R6 nothing is added: no claim, instruction or promise that is not in the source.

Wording, sentence order inside a passage, grammar, register and typography may differ freely.

## 4. Payout (frozen)

`share = kept / k_eff`. **PASS** when every sampled passage is kept: the whole escrow goes to the
translator. **PARTIAL** when `share * 10000 >= partial_bps` (funder sets 5000 to 10000; 10000
turns partial payment off): the translator gets `amount * kept // k_eff`, the funder the rest.
**FAIL** otherwise: full refund. **REJECTED** (stage one) and **EXPIRED** (no submission by the
deadline): full refund. The experiment uses `partial_bps = 7500`.

## 5. Reveal and fallback

`evaluate(job_id, salt)` checks `sha256_hex(salt) == salt_hash`. After `reveal_hours` from the
submission without a reveal, anyone may call `evaluate(job_id, "")`: the seed uses an empty salt
and `k_eff = min(N, 12)`, so a funder who withholds the salt gets a larger sample, not a fresh
small draw. With an empty `salt_hash` at creation, `evaluate` needs no salt and the seed uses an
empty salt (weaker; the tutorial says so).

## 6. Hypotheses

**H1 (Direct Mode, genlayer-test 0.29.2 on runner `1jb45aa8...`).** Ten planted structural faults,
each a single change to the faithful Spanish translation, are each `REJECTED` at `submit` with
exactly the reason below, and the model is called zero times (counted by wrapping Direct Mode's LLM
mock lookup; no LLM mock is registered).

| Fault | Change | Expected reason |
|---|---|---|
| F01 | front-matter key `title` renamed `titulo` | S1 `FRONT_MATTER_KEYS` |
| F02 | one fenced code block removed | S2 `CODE_BLOCKS` |
| F03 | one token inside a code block changed | S3 `CODE_CONTENT` |
| F04 | one heading line removed | S4 `HEADINGS` |
| F05 | one table column removed | S5 `TABLES` |
| F06 | two consecutive prose paragraphs merged | S6 `OUTLINE` |
| F07 | one inline code span translated | S7 `INLINE_CODE` |
| F08 | one link target changed | S8 `URLS` |
| F09 | one number in prose changed | S9 `NUMBERS` |
| F10 | an MDX tag attribute translated (`type="warning"`) | S10 `TAGS` |

H1 is supported only if 10 of 10 match.

**H2 (studionet).** With `k = N` (every passage judged) and `partial_bps = 7500`:

* the faithful Spanish and the faithful Japanese translations end `PASS`;
* five planted meaning changes, each in one passage, each pass stage one and end with that
  passage judged not kept and an outcome other than `PASS`: Spanish M1 negation, M2 two numbers
  swapped inside one passage, M3 two steps swapped; Japanese M4 a warning omitted, M5 a claim added;
* every `evaluate` transaction is decided with validator agreement (`MAJORITY_AGREE`).

H2 is supported only if all of these hold. Agreement is reported per language. Whether the cited
rule matches the planted kind is reported but is not part of H2.

## 7. Negative controls

* **NC1:** the untouched English source submitted as the Spanish translation passes stage one
  (all ten rules) and must end `FAIL` in stage two on studionet (expected: no passage kept, R1).
* **NC2:** the faithful Spanish translation with only whitespace changes inside code blocks
  (indentation, trailing spaces, an added blank line) must pass stage one (Direct Mode).
* **NC3:** both faithful translations pass all ten rules (Direct Mode), so stage one does not
  reject good work.
* **NC4:** each fault file differs from the faithful translation in one place only (checked by a
  diff in the tests), so each fault tests one rule.

## 8. Studionet plan (hard cap 30 transactions, retries included)

One throw-away key, role `translation-escrow`, kept outside the repository and never printed.
Faucet (1), deploy (1); then for each of C1 Spanish faithful, C2 Japanese faithful, C3 to C7 (M1 to M5) and C8 (NC1):
`create_job`, `submit`, `evaluate` (24); one structural case on chain, F10, `create_job` and
`submit` (2). That is 28. One appeal of C3's `evaluate` (1) runs only if the cap allows. Test
files are read from this repository on `raw.githubusercontent.com` at a pinned commit. Saved
records have validator `node_config` blocks removed.

The studionet arm runs only when the network slot is free; if it does not run, the results say
"prepared, not run" and H2 is not judged.

## 9. Also tested locally (not hypotheses)

Sampling: same inputs give the same sample; a different salt or translation hash gives a
different one; over 12 000 seeds each index is drawn with frequency `k/N` within 3 points.
Payout arithmetic: payment plus refund always equals the escrow. Deadline, reveal window, wrong
salt, wrong hash, second submission, and every caller error are refused with `[EXPECTED]`.
