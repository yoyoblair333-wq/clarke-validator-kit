# Pre-registration: Direct Mode divergences in deployed studionet contracts

Frozen before any detector was run on the corpus. Nothing in this file, in `scripts/detectors.py`,
`scripts/lexical.py`, `scripts/test_detectors.py` or `fixtures/` may change after the freeze commit
without a dated entry under "Amendments" at the end. `PREREGISTRATION.sha256` holds the sha256 of this
file; `verify.py` checks it and the frozen-file hashes listed in section 9.

## 1. Question

`../direct-mode-fidelity` measured 17 undocumented mechanisms (R01-R10, R12-R14, R16, R18-R20) by
which genlayer-test's Direct Mode disagrees with GenVM, plus one incidental deployment rule (R21).
It asked whether each can happen, using purpose-built micro-contracts. This study asks how often the
code patterns that trigger them occur in contracts people actually deployed on studionet.

A finding means a contract is **exposed**: a Direct Mode test of that code can pass, or can see a
different value or type, while GenVM fails or behaves differently. A finding never means the contract
is broken. Only the read-only confirmations in section 6 speak to observed behaviour.

## 2. Corpus

* The determinism-replay crawl of studionet (chain 61999, collected 2026-12-04, `../determinism-replay`):
  3,652 contract addresses whose code `gen_getContractCode` returned, 2,736 distinct sources, of which
  **2,717 parse** with Python 3.13 `ast.parse` (the same counts as `../genvm-lint-ground-truth`, README line 125).
* The original crawl directory (`/tmp/determinism-raw`) has been cleared. The same sources survive in
  the web-dependencies working copy (`$WEBDEPS_RAW/corpus.json.gz`, 5,219 sources keyed by sha256 prefix;
  `contracts.json` maps each address to its key). `scripts/build_corpus.py` copies the 2,736 deployed
  sources, the address/deployer map and the crawled transactions to those addresses into `data/raw/`
  (git-ignored: it holds source code and addresses). 40 sources were served with CRLF line ends and are
  stored under the hash of their LF form; the mapping is `data/corpus_crlf_keys.txt`. The sha256 of every
  source file is committed in `data/corpus_sha256.txt` (2,736 lines) before the freeze.
* Unit of analysis (primary): the 2,717 parseable distinct sources. Secondary units: contract addresses
  whose code parses (address-weighted), and deployers (from `contracts_full.json`, the crawl's creator field).

## 3. Detectors (frozen)

`scripts/detectors.py`: one AST detector per statically detectable mechanism, 18 rules (R01-R10, R12-R14,
R16, R18-R21; R11, R15 and R17 are documented divergences and get none). The rule definitions are the
module docstring of that file. A supplementary rule RX covers the error-text row of the item-25 table
(non-UserError raise or assert with a message in a public method); it is reported separately and is not
part of H1 or H2.

Unit tests (`scripts/test_detectors.py`, all pass at freeze):
* U1: each rule fires on the item-25 reproducer of its mechanism (`../direct-mode-fidelity/reproducers/contracts/v02/Rxx.py`).
  Exception, fixed in advance: R09's reproducer diverges through the test call's `value=1`, not through
  any code pattern, so R09 must stay **silent** on it and fire on `fixtures/positive/R09.py` (a non-payable
  method that reads `gl.message.value`).
* U2: each rule is silent on its fixed twin `fixtures/twins/Rxx.py` (the same contract with the minimal
  change that removes the divergence; each twin's docstring says what changed).
* U3 (= negative control NC1): item 25's 10 control contracts CTL01-CTL10 give 0 findings of any of the 18 rules.

## 4. Hypotheses and predictions

* **H1.** At least 10% of the 2,717 parseable sources contain at least one of the 18 patterns.
  Supported if the point estimate is >= 10%; reported with a Wilson 95% interval, and called "robust" only
  if the interval's lower bound is also >= 10%.
* **H2.** R01 and R03 are the two most prevalent rules (most flagged sources). Supported only if both
  rank 1 and 2 (either order).
* **P3 (on-chain record).** In the crawled transaction record (no new transactions), calls to methods flagged
  R14 or R19 fail (leader execution `ERROR`) in at least 90% of cases, pooled. Calls to methods flagged R03
  fail more often than calls to unflagged methods of the same sources.
* **P4 (live reads).** Every re-fetched sampled source still has the recorded code hash and still fires its
  rule. Schema reads: methods flagged R08 are absent from `gen_getContractSchema`'s method list; methods
  flagged R10 are listed as read-only; methods flagged R09 are listed as not payable.

## 5. Analysis plan

* Per rule and for "any of the 18": number of flagged sources, share of 2,717 with Wilson 95% interval;
  number of findings (sites).
* Address-weighted share (each parseable address counts once, carrying its source's flags) with a 95%
  interval from a cluster bootstrap over deployers (2,000 resamples, `random.Random(44)`).
* Per deployer: share of deployers with at least one exposed deployed source (Wilson); the 10 largest
  deployers' share of addresses; prevalence recomputed without the 10 largest deployers.
* By runner: the `Depends` runner string of each source, grouped as `1jb45aa8…` (the runner item 25 ran in
  Direct Mode, arm A), other pinned hashes, and tags (`latest`, `test`, none). Prevalence per group.
* Precision-adjusted prevalence per rule = share x hand-label precision (descriptive only).

## 6. Confirmation (replaces the spec's studionet deployments; see deviation D1)

1. **On-chain record (offline).** `data/raw/calls.jsonl.gz` is the crawl's record of 38,604 transactions to
   the 3,652 addresses. The called method is decoded from the calldata. For every flagged (source, public
   method) pair of R03, R14, R18 and R19 (R18/R19 attributed to the public method that encloses the leader
   function), count calls and leader `ERROR`s; compare with the unflagged public methods of the same sources.
2. **Live reads (studionet, read-only).** For each rule with at least one flagged source, draw up to 4 flagged
   sources (`random.Random(4403)`, from the sorted keys) and take the alphabetically first address carrying each.
   `gen_getContractCode` on each: the code hash must equal the cached one and the rule must still fire.
   For R03, R04, R08, R09 and R10, also `gen_getContractSchema` on the same addresses (P4; R03/R04 return types
   are recorded descriptively).
3. **Request budget.** At most **150** studionet requests in total for the whole study, including 1 pilot
   request already made (a `gen_getContractCode` on the kit's own difficulty-finality contract, logged in
   `data/requests.log`). Requests are spaced at least 20 s apart (at most 180 per hour, well under the shared
   500 per hour). Reads only: `gen_getContractCode`, `gen_getContractSchema`. **Zero transactions.**
   Every request is logged in `data/requests.log`; `verify.py` counts them.

## 7. Hand labels and precision

* Sample: 150 sources drawn from the 2,717 with `random.Random(4401)`. Every finding in them is labelled; if a
  rule has more than 30 findings in the sample, 30 are drawn (`random.Random(4401)` again, sorted finding ids).
  Rules with fewer than 10 sampled findings are topped up to 10 (or all available) with findings drawn from the
  rest of the corpus, marked `topup`.
* Labels: `TP` if the code at the finding really has the pattern the rule describes, read by hand from the
  source; `FP` otherwise. Rubric per rule: R01 a storage write can execute before the raise/assert on some path;
  R02 the call/raise terminates the interpreter; R03/R18 the returned value can be a float, set, complex or a
  dict with non-str keys when the method/leader returns normally; R04 the returned value is a tuple, TreeMap,
  DynArray or storage dataclass; R05 a function can call itself (or the limit is changed); R06 the value or an
  ordering depends on `hash()`, `random` or set iteration; R07 the code reads a clock `warp()` does not move;
  R08 the method is callable in Direct Mode but not dispatchable on GenVM; R09 a non-payable public method reads
  the sent value; R10 a view writes contract storage; R12 web response headers are read; R13 a page is rendered
  in text mode; R14 a nondet call runs in a public method outside any nondet block; R16 an LLM reply is requested
  without `response_format="json"`; R19 a leader function writes contract storage; R20 host-environment access;
  R21 a comment line directly under the runner header.
* Precision per rule = TP / labelled, with Wilson 95% interval. A rule is proposed for genvm-linter if precision
  >= 0.80.
* Raters: see deviation D2.

## 8. Controls and cross-checks

* **NC1** = U3 above (must be 0 findings).
* **NC2 (shuffle).** Every method body in every parseable source is replaced by a body drawn from the pooled
  method bodies of all sources (one random permutation, `random.Random(4402)`); names, decorators and
  signatures stay. Pass if, for every rule except R21 (comments are lost in unparse) with at least 10 flagged
  sources, the set of flagged sources changes.
* **NC3 (round trip).** The same rewrite with every body put back in place (identity permutation) must give
  exactly the original flagged-source set for every rule except R21. This shows NC2's change comes from the
  bodies, not from `ast.unparse`.
* **Second method.** `scripts/lexical.py` re-implements eight rules (R02, R06 restricted to `hash()`/`random`,
  R07, R12, R13, R16, R20, R21) from the token stream, with no `ast`. Per rule: source-level agreement with
  the AST detectors and Cohen's kappa. Expected agreement >= 0.98 per rule; every disagreement is listed with
  its cause in RESULTS.md, whatever the agreement.
* **External cross-check.** `../determinism-replay/data/static_scan_by_source.csv` was produced by a different
  scanner (labels S001… = sorted 16-hex keys of the 5,219-source corpus). Its `BUILTIN_HASH` and `RANDOM`
  columns are compared with this study's R06 `hash()` and `random` sub-findings on the 2,717 sources.

## 9. Frozen files

sha256 at freeze (checked by `verify.py`):

    0e3fa8a1ad1ef28b5c651c4ad6318a8141ff24b23cec4f7e55ef89f880e017b6  scripts/detectors.py
    688744296b0f15cf3a48804c08794825b104e1510d864c874739fcd7e331abf1  scripts/lexical.py
    36c056c508c27d68e1d0f8a815e6bff3dbdc77981244101c358a9b4e9f10ce9d  scripts/test_detectors.py
    cf04762f8751e72330ce3d8e8f702aa2ad90f036950e7e76c3447da35af9bac3  scripts/net.py
    098e2c66344b594232f18d0cfce37dc0bd995d9242ddc23af77a7beb49fe41db  scripts/build_corpus.py
    b71472a9eba8e0057b5bd96e135a8b6b526ab4d56a41be6edff1ec1413e0e1ab  data/corpus_sha256.txt
    e72afef0388d4ea3b01666fd61c385e68fc5fa9fb54386c43bfd1268f47a30a6  data/corpus_crlf_keys.txt
    5cdd2181b4099a56babd9e10881f121044fd8fe5309aa0ed7979de3fdcccd03b  fixtures/positive/R09.py
    c293d224cda709cee5bd5e166709d3de54241715294b7cd7bd8b99e16a8e7dcb  fixtures/twins/R01.py
    a4218a16f418880480acae979489c6cb77c51cc9bcc9c70c903a01ec47047132  fixtures/twins/R02.py
    90f2ab5bb12e264ab6ad0da77e7f5aba9408d9e038ba2a86db8b193b858df6f3  fixtures/twins/R03.py
    a03e201d467e13b633727420da62e9627c3737b09dc0acdac22b936827e967bf  fixtures/twins/R04.py
    3f7e2b0d133a40ee993a890e78d22a4a105f4bc9cc8a4ff2270ecbf479ca68dd  fixtures/twins/R05.py
    bafb81585b7ee2fa3bd88ae4c7346b3838dccbbf69218a0b9a83d8f72fb23b5f  fixtures/twins/R06.py
    090db4365679b46e8066140730db3250df3bddacbcf0fefec6f268f414063977  fixtures/twins/R07.py
    ff4db7b784e0805b30b23bc531dbbe62958294eab7899f26b8556156b810bb59  fixtures/twins/R08.py
    e611ea6fa4d8714e0d5c96363ce1cca04adf1f4b400f7332b99148445caf51aa  fixtures/twins/R09.py
    83da9730cc0eafadff549e5a1dc86b61dad7e56191592750ef1561c2fe06a603  fixtures/twins/R10.py
    d0e0271bd517fabee3842ec328977e1804c31e630a137314c13bc32795edf69d  fixtures/twins/R12.py
    e0c8457d5fc862e8cd245fef8608981e718f17c5ec97b7877c610325e477814d  fixtures/twins/R13.py
    b84cfe0179974d6728334068290d890ef585970eb724982f9ee87db85addbd6d  fixtures/twins/R14.py
    3548ab8d0b85620ab32e6eb6f2face4d7c5278f0d7d260e5dd333a15f1dd86db  fixtures/twins/R16.py
    d362b4fed732fee6fc57925ac211ddf718b39d43be21fc5288aeb2cb06f03304  fixtures/twins/R18.py
    dfeaa07c28b8b21004017a0e8cd7c4398a6dafc1c94100fbdbb8a1e26622fb87  fixtures/twins/R19.py
    6c8c1fa13454462bdc014a16f0cd7d3c32c4dd78f7b7da11e87b5d78238c660e  fixtures/twins/R20.py
    7881ffb19e68e41b0ed20d746ac0b46df288116311a2d71f26efa331817e3f76  fixtures/twins/R21.py

## 10. Deviations from the backlog specification (declared before measurement)

* **D1. No deployments.** The specification asks for about 20 studionet transactions (reduced copies of the
  top patterns and their twins). This study runs under a zero-transaction rule, so confirmation uses the
  existing on-chain record and read-only calls (section 6). "Confirmed" in the results means confirmed by
  those reads, never by a new deployment.
* **D2. One rater.** The specification asks for two raters and Cohen's kappa >= 0.7. Only one rater is
  available. Precision is reported as single-rater precision. `data/labels.csv` has an empty `rater2`
  column; `verify.py` computes kappa if a second rater fills it. Until then, no rule is "accepted by kappa";
  rules meeting the precision bar are "proposed".
* **D3. Corpus copy.** The specification's `/tmp/determinism-raw/sources` is gone; the identical 2,736 sources
  are taken from the web-dependencies working copy (section 2). The counts (2,736 files, 2,717 parse) match.
* **D4. No upstream pull request.** The lint rules are delivered as drafted patches in `lint_patch/`; no pull
  request or issue is opened.

## Amendments

None.
