# A claims ledger for GenLayer's research series: every theorem, assumption and printed result in one machine-readable file, with where each has been checked

**Headline: the five papers of GenLayer's research series (Whitepaper v2 and Parts 1–4, `genlayerlabs/research` @ `9ffae92`) contain 190 labelled statements: 84 theorem-like results, 47 definitions, 43 remarks and examples, 4 Part 3 findings and 12 Part 3 catalog properties. They also contain 64 sentences that state or waive an assumption and 217 printed numbers in their results sections. All 557 entries, including 86 values read off figures, are now in one ledger (`ledger.json` / `ledger.csv`). Each entry has a stable ID, the PDF page and line, a short verbatim quote, the statements it cites and where it has been checked. 190 entries link to independent work committed in this repository at a pinned commit: 27 labelled statements, 77 printed numbers and 86 figure values. 179 of them are reproduced or consistent. 1 is not reproduced under its registered rule: Part 2 Example K.17, "about 30%" = 29.46%. 2 could not be run because the pilot data are not public. 8 Part 3 findings and properties are registered for a re-check that has not reported yet. The other 367 entries have no outside check yet, and the ledger shows exactly which ones they are. A second, independent pass over the PDFs with a different text engine found no labelled statement the ledger misses (176 of 176 found, recall 100%). A separately written number scanner agrees with the ledger on all 217 numbers. `verify.py` (standard library only) re-checks every quote, page, dependency and link, and 7 deliberate corruptions of the ledger are all caught.**

Date: 5 December 2026. Author: 3books / ForeignRiches Capital, Clarke validator operator. Independently verified; not affiliated with GenLayer Labs.

---

## What this is, in plain words

A research paper makes three kinds of promise: things it **proves** (theorems), things it **assumes** (for example, that votes are independent), and **numbers** it prints as results. Readers, auditors and translators usually have to hold all three in their heads across five PDFs and about 120 pages.

This ledger puts them in one file. For each item you can ask:

- **Where exactly is it?** Paper, PDF page, text line, section, and a short quote you can search for.
- **What does it rest on?** The other statements and assumption sentences it cites.
- **Has anyone outside GenLayer Labs checked it?** If so, which file, at which commit, with what verdict. If not, it says `unchecked`.

Open `index.html` in any browser (it works offline) to search and filter. For example, filter by tag `independence`, or search `0.0671`.

## The numbers

| Paper | Entries | Labelled statements | Assumption sentences | Printed numbers (results sections) | Figure values | Entries with a check link |
|---|---|---|---|---|---|---|
| Whitepaper v2 (15 pp.) | 69 | 0 | 12 | 57 | 0 | 25 |
| Part 1, Aggregate Disambiguation Systems (43 pp.) | 117 | 51 | 14 | 52 | 0 | 15 |
| Part 2, Adaptive Economic Disambiguation (35 pp.) | 253 | 95 | 21 | 80 | 57 | 97 |
| Part 3, Layered Formal Verification (8 pp.) | 31 | 16 | 4 | 11 | 0 | 8 |
| Part 4, Multi-Agent Appeal Games (21 pp.) | 87 | 28 | 13 | 17 | 29 | 45 |
| **Total** | **557** | **190** | **64** | **217** | **86** | **190** (216 links; some entries carry several) |

Labelled statements by kind: 28 theorems, 32 propositions, 17 corollaries, 4 lemmas, 3 mechanism invariants, 47 definitions, 40 remarks, 3 examples, 4 findings, 12 catalog properties. 60 of the 84 theorem-like results have a proof printed in their block. The other 24 are cited results (for example Serfling's inequality, P2 Theorem C.2), restatements whose proof lives elsewhere (P1 Theorem 2.1 is proved as Theorem E.7), or corollaries argued in running text.

Check verdicts across the 216 links:

| Verdict | Links | Where from |
|---|---|---|
| reproduced exactly | 107 | `od-by-the-numbers` (2d52002), `parts-2-4-companion` (864214a), `ads-certificate-replication` (6d725e0) |
| reproduced within the registered tolerance | 87 | figure readings and Monte Carlo intervals, same three folders |
| consistent (Monte Carlo or property tests) | 11 | Part 1 Theorems 2.1 and E.7; Part 4 Lemma A.2, Theorem C.2, Corollary C.3, Theorem D.2, Propositions B.3, D.3, D.5; Part 2 Figures 3 and S1 Monte Carlo |
| not reproduced | 1 | Part 2 Example K.17: "about 30%" computes to 29.46%, outside the registered rounding band (a wording-level difference) |
| not run | 2 | Part 1 §4.2 pilot result K = 47: the pilot ledger is not public |
| pending | 8 | Part 3 Findings 5.1–5.4 and properties CR2, S3, S5, S6, registered in `part3-replication` (be08443) with no result committed yet |

What is **not** covered by any outside check yet: 163 of the 190 labelled statements (every Part 1 result except Theorems 2.1, E.7 and Corollary E.8; most of Part 2's appendices; Part 4 Sections E–G), all 64 assumption sentences, and 140 of the 217 printed numbers. Of the 27 labelled statements with a link, 18 are checked, 8 are pending (Part 3) and 1 is not reproduced. Most of the whitepaper's protocol parameters are checked against the papers, but not against a deployment. The slashing percentages, the 42,000 GEN minimum and the 7-epoch unbonding period in Appendix A are still `unchecked` here.

### What the dependency graph shows

The ledger has 64 `depends_on` edges and 25 `refers_to` edges (from remarks and examples). The graph is acyclic after one documented exception. Part 1's proof of Theorem S1.2 says its covariance "can also be read from Proposition S1.3 below", while Proposition S1.3 uses Theorem S1.2's normalization. That is an alternative route, not a premise, so it is recorded as a cross-reference (`overrides.json`). It is the only textual cycle in the series.

34 of the 84 theorem-like results mention i.i.d. sampling or independence in their own statement or proof: 12 in Part 1, 16 in Part 2, 6 in Part 4. These are the results whose guarantees carry over to a deployed network only if validator votes really behave that way. Filter `tag = independence` or `tag = iid` in the page to list them. 9 of the 64 assumption sentences are tagged `negated` because they say what is *not* assumed (for example P2 p.2: "No cross-round independence and no fixed-resolution assumption are needed"). Those are worth keeping next to the positive ones.

## How it was built

1. **Pre-registration first.** `PREREGISTRATION.md` and `schema/ledger.schema.json` were committed on their own (commit `cf81768`, SHA-256 in `PREREGISTRATION.sha256`) before any extraction code existed. They fix the source hashes, the extraction rules E1–E6, the ID scheme, the status vocabulary and the success tests S1–S5.
2. **Extraction** (`extract.py`, standard library only) reads the `pdftotext -layout` text of each pinned PDF. `get_papers.sh` regenerates it byte-identically from `genlayerlabs/research` @ `9ffae92`. It finds labelled statements at line start, the Part 3 catalog rows, every line containing an `assum…` word, and the printed numbers in pre-declared results sections. It then builds blocks and dependency edges.
3. **Check links** (`checks_map_build.py` → `checks_map.json`) were written by reading each kit folder's committed results file. A link is attached only where that file reports a result for that exact claim or number. The parts-2-4 mapping is generated from that folder's results matrix, read from git at its commit, so it cannot drift.
4. **Completeness** (`completeness.py`, needs `pypdf`) re-extracts the PDFs with a different engine and re-scans numbers with a separately written character-level scanner. It also checks every entry against the PDF page text (details below).
5. **Verification** (`verify.py`, standard library only) and **negative controls** (`negative_controls.py`).

### Completeness and precision (pre-registered tests S1–S5)

| Test | Result | Pass? |
|---|---|---|
| S1 recall, labelled statements: second pass with pypdf, anywhere in a line | 176 of 176 statements found by the second pass are in the ledger (100%). The frozen line-start rule alone found 175 of 176 (99.4%); see deviation D1. The 2 ledger statements the second pass did not see (P1 Definition E.3, P2 Proposition G.1) were confirmed on their stated pages in check S3. Part 3 catalog: 12 of 12 rows. | PASS |
| S2 recall, numbers: independent character-level scanner | 217 of 217 tokens agree, 0 lines differ. The first run found 2 disagreements, which exposed a bug in `extract.py` ("(1%)" was dropped as if it were an equation number). The bug was fixed to match the written rule. | PASS |
| S3 precision: each entry's quote found on its stated page in the pypdf text | 190 of 190 labelled statements, 217 of 217 numbers (135 also matched with the preceding word). Seeded sample of 40 (seed 20261205): 40 of 40 on the stated page. 11 of those were also compared by eye with the rendered PDF page (`completeness/visual_review.json`), and all 11 match. | PASS |
| S4 integrity (`verify.py`) | schema, 557 unique IDs, 557 of 557 quotes verbatim at the stated line and page, graph acyclic, 216 of 216 links resolve to an existing file at the cited commit that contains the target ID, 557 of 557 statuses consistent | PASS |
| S5 offline page | `index.html` embeds the ledger and loads nothing from the network | PASS |
| Negative controls | 7 of 7 corruptions caught by the intended check: altered quote, page off by one, added cycle, renamed link target, unknown commit, status without link, type outside the schema | PASS |

**Expected count.** The backlog's line-start count on 5 Dec estimated about 187 labelled statements: 33 theorems, 34 propositions, 18 corollaries, 5 lemmas, 50 definitions, 40 remarks, 3 invariants and 4 findings. The ledger has 178 of those kinds plus 12 catalog properties. The rough count included line-start *references* ("Theorem C.6 gives …", "Proposition D.3 is therefore …"), which rule E1 excludes on purpose. The independent second pass confirms no statement is missing.

### Deviations from the pre-registration

All are reported, and the frozen-rule output is kept as `ledger_frozen.json` for comparison.

- **D1. Split label.** In Part 2 the PDF puts "Theorem" on its own line and the label "A.13 (Ladder competitiveness …" mid-line two lines away. Rule E1 missed it, and the second pass caught the miss. The fix: a line holding only a kind word is joined to a `LABEL (Title` within two lines. The entry is anchored on the label line.
- **D2. Section and label numbers.** Leading section numbers of headings ("6.1 Who pays …"), "Finding 5.2" labels and ISO date parts were picked up as "printed numbers" in the frozen output (Finding was missing from the drop list). They are dropped. The frozen rules give 258 number entries; after D2 and the bug fixes below, 217 remain.
- **D3. Cross-paper references.** The frozen rule ("Part N within 20 characters of a label") turned "(… and Part 4). Theorem A.5 is …" into a false reference to Part 4. Cross-paper references now need adjacency ("Part 1's Theorem 2.1"). The series contains none under that form, so no cross-paper edges exist.
- **Bug fixes that move the implementation onto the written rule:** heading regex (single-letter words such as "4.3 A deployment-oriented …"), "(1%)" handling, and references that repeat an earlier label ("… as in Lemma A.2.") no longer cut a block short.

## How GenLayer could adopt it

1. **Drop-in file for the research repo.** Copy `ledger.json` next to `papers/` as `papers/claims.json`. The IDs (`P2:Theorem:C.6`, `WP:number:p15:L0692:1`) depend only on the pinned PDF text, so a new paper revision regenerates them with `extract.py`. A diff of two ledgers shows exactly which statements, assumptions and numbers changed between versions. That doubles as an errata log.
2. **A badge per claim.** The guide pages (`genlayerlabs.github.io/research`, five languages) could show a small status chip next to each theorem or number, read from the ledger: *proof in paper*, *independently reproduced* (with link), *pending*, *not reproduced*. `index.html` already renders exactly these chips from the same JSON.
3. **CI gate.** Run `verify.py` in the research repo's CI. It fails if a quote no longer appears on its page, a dependency points to a removed statement, or a cited check link goes stale.
4. **An open call for checks.** The 367 `unchecked` entries are a ready-made list of what outside reviewers could replicate next. Each replication adds one line to `checks_map_build.py`.
5. **Translators.** The five-language guide can key each translated theorem to the same ID, so a reader in any language finds the English source text and its check status.

## Limitations

- **No judgment of proofs.** `proof_in_paper` means a line starting "Proof." sits in the statement's block. It does not mean the proof was checked.
- **Status comes only from linked kit results.** Nothing is re-derived here. A check is only as good as the folder it links to, and each of those folders has its own limitations section.
- **Assumptions are sentences, not formal hypotheses.** Rule E3 catches lines containing "assum…". Hypotheses written as "Suppose …", "If …" or "Under …" inside a theorem are part of that theorem's quote and block, not separate entries. Tags (`iid`, `independence`, `calibration`, `negated`, and so on) come from keyword matching and can be wrong.
- **Dependencies are explicit citations only.** References by equation number, "the previous result" or "above" are not captured. 64 edges is a lower bound on the logical structure.
- **Numbers are limited to declared results sections** and exclude single-digit integers and 1900–2099 integers. That rule also drops the "2000" in "0/2000" in Part 1's Table 2, so those violation counts are linked through Theorem 2.1 and the "8,000" total instead. Numbers in proofs and appendices outside those sections are listed only in each statement's `numbers` field.
- **Figure values exist only where a replication read them.** The other figures have no value entries.
- **Section anchors are heuristic** (the nearest heading-like line). Page and line anchors are exact and verified.
- **The papers are not copied here.** `get_papers.sh` fetches them, and `verify.py` checks the text hashes.

## Strongest counter-argument

"An index is not a result. The research repo could keep such a list by hand, and most entries are `unchecked` anyway." Both points are true. The value is in three things a hand list does not give. Every anchor is mechanically re-verified against the pinned text. Every "checked" status is a resolvable link to a commit, not a claim. And the 367 `unchecked` entries are now an explicit, citable gap list instead of an unknown. The weakest part of the ledger is the assumption layer. It indexes where assumptions are *written*, not every place a result *uses* one.

## Reproduce

```
./get_papers.sh                    # clones genlayerlabs/research @ 9ffae92, writes papers/*.pdf and *.txt (poppler pdftotext)
python3 checks_map_build.py        # writes checks_map.json (reads the parts-2-4 results from git)
python3 extract.py --frozen-only   # ledger_frozen.json, rules exactly as registered
python3 extract.py                 # ledger.json, ledger.csv, edges.csv
python3 build_page.py              # index.html
pip install pypdf && python3 completeness.py   # completeness/report.json and CSVs (pypdf 6.17.0 used)
python3 verify.py                  # standard library only; exit 0 only if all 9 checks pass
python3 negative_controls.py       # 7 corruptions, all must be caught
```

Run inside a clone of this repository, because the link checks resolve commits with `git`. Tested with Python 3.13 and poppler 24.02.0.

## Files

| File | What it is |
|---|---|
| `PREREGISTRATION.md`, `PREREGISTRATION.sha256` | Rules and success tests, committed before extraction (`cf81768`) |
| `schema/ledger.schema.json` | Schema of `ledger.json` |
| `ledger.json`, `ledger.csv` | The ledger (557 entries); CSV has one row per entry with links |
| `edges.csv` | Dependency and cross-reference edges |
| `index.html` | Offline, searchable page built from the ledger |
| `ledger_frozen.json` | Output of the rules exactly as registered (before deviations D1–D3 and check links) |
| `extract.py`, `build_page.py`, `checks_map_build.py`, `checks_map.json`, `overrides.json` | Builders and the check-link map |
| `completeness.py`, `completeness/` | Independent second pass, precision check, seeded sample, visual review, negative-control results |
| `verify.py`, `verify_results.json`, `negative_controls.py` | Integrity check (standard library) and its negative controls |
| `get_papers.sh` | Fetches the pinned papers and regenerates the text layer |
| `MANIFEST.sha256` | SHA-256 of every file in this folder except itself and `verify_results.json` |
