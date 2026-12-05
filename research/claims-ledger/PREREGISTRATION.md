# Claims ledger for GenLayer's research series: pre-registration

Written 5 Dec 2026, before any extraction code was written or run. This file, `schema/ledger.schema.json` and `PREREGISTRATION.sha256` are committed on their own, before the ledger exists. Any later change to a rule below is listed in the README under "Deviations from the pre-registration", with the reason.

## 1. Sources (pinned)

All five papers come from `github.com/genlayerlabs/research` at commit `9ffae92cf4d102a8527a074eafbbd830af2ea721`, folder `papers/`.

| Key | File | PDF SHA-256 | Pages |
|---|---|---|---|
| WP | genlayer-whitepaper-v2.pdf | `ab2ec10a890d90daf3995cdbba83c7b33c92aa515c1bf4684fece0ae92d66974` | 15 |
| P1 | part-1-aggregate-disambiguation-systems.pdf | `411048271c9c1a31fca4d65fc12efda038d60b5933c7311203e092d3e22cb48d` | 43 |
| P2 | part-2-adaptive-economic-disambiguation.pdf | `05650b5890d6b0394f99331728b9e28d1dbc9f73c33fe70490c7a08a69198a6b` | 35 |
| P3 | part-3-layered-formal-verification.pdf | `231f9096a5daf074542ac6e9a5124789ed60fe485de2c22bc3b49ebd86014c3c` | 8 |
| P4 | part-4-multi-agent-appeal-games.pdf | `68f7f4dae2e666da50624006ad4f77c003bae4c18a95c1a5706f7a4ac554f78a` | 21 |

The text layer is `pdftotext -layout` (poppler 24.02.0) of each PDF. Its SHA-256 values are recorded in the ledger header and checked by `verify.py`:

| Key | .txt SHA-256 |
|---|---|
| WP | `bed9c70ac91e8cf564d80673bb9e8c06e469c2a873289f65f71f507f158358dc` |
| P1 | `90d8ed18c580e4cb441d731bcdcbf235479340138f5959ee7aaa6fe84e2067f5` |
| P2 | `1d4b99bec5ccd7846d50b64eec2390b4906f231d1f2f55a126a30e01ae07a17a` |
| P3 | `02c822b611df1c408b4703d746fd25472485c4194f7b0ceb76461d45a16eef03` |
| P4 | `95343f27d2c35c875ef7bca1a2c6d5a89e7352b1c05490b6eb5b38108a0e8def` |

The papers themselves are not copied into this folder. `get_papers.sh` regenerates the text layer from the pinned upstream commit.

**Page numbers** are PDF page indices (1-based): page = 1 + the number of form-feed characters before the anchor line in the `.txt`. **Line numbers** are 1-based lines of the `.txt`.

## 2. What goes into the ledger (extraction rules)

### E1. Labelled statements

A labelled statement is a line of the `.txt` whose stripped text starts with

`KIND LABEL` followed by either ` (` (a title) or `.` (untitled),

where KIND is one of `Theorem`, `Lemma`, `Proposition`, `Corollary`, `Definition`, `Remark`, `Example`, `Assumption`, `Claim`, `Conjecture`, `Finding`, `Mechanism Invariant`, and LABEL matches `([A-Z]{1,2}\d*|\d+)(\.\d+)+` (for example `2.1`, `C.6`, `S1.4`, `F.1`).

- A line holding only KIND, followed by a line starting with LABEL, counts as one statement anchored on the KIND line (PDF line-break of the label).
- A line starting `KIND LABEL` followed by any other word (for example `Theorem C.6 gives ...`) is a reference, not a statement, and is not extracted.
- If the same KIND LABEL is extracted twice in one paper, the first occurrence is the statement; later ones are reported as duplicates.

### E2. Part 3 property catalog

Each row of Part 3 Appendix A ("Property Catalog") whose first column is a property ID and whose second column is `Safety`, `Liveness` or `Pending` is one statement of kind `property` (ID as label, for example `S6`, `CR2`, `L1–L3`).

### E3. Assumptions

Every line in any of the five `.txt` files that contains a word starting `assum` (assume, assumes, assumed, assuming, assumption, assumptions; case-insensitive) is one claim of type `assumption`, anchored on that line. Tags are set from the line plus the line before and after: `iid` (i.i.d.), `independence` (independen*), `calibration` (calibrat*), `risk-neutral`, `honest`, `negated` (the trigger is negated, for example "no ... assumption", "without assuming", "not assumed"). Tags are heuristic and labelled as such.

### E4. Printed numbers in results sections

Results sections are fixed here, by heading line in the `.txt` (the last occurrence of the heading text, so tables of contents are skipped), from that heading to the line before the end heading:

| Paper | From | To (exclusive) |
|---|---|---|
| WP | `4 Optimistic Democracy: the implemented protocol` | `7 Security: characterized failure modes and countermeasures` |
| WP | `A Protocol parameters (pinned revision)` | `References` |
| P1 | `3 Synthetic Results` | `5 Discussion` |
| P2 | `3 Results` | `5 Discussion` |
| P2 | `E.3 Numerical Examples: Exact, Not Bounds` | `F Convergence Under Appeals` |
| P2 | `S1 Numerical Validation Details` | `S3 Reproducibility` |
| P3 | `5 Case Study: Re-verification Against a Moving Protocol` | `7 Related Work` |
| P3 | `A Property Catalog` | end of file |
| P4 | `3 Results` | `5 Discussion` |
| P4 | `S1 Deterministic Numerical Illustrations` | `S2 Reproducibility` |

A printed number is a token matched on one line by, in order of preference: a scientific form `10−N` / `10^-N` / `NeM`; a thousands-separated integer `1,543`; a decimal `0.0671`; an integer. Optional trailing `%` or `×` is kept in the token. A token is **kept** if it has a decimal point, `%`, `×` or a power of ten, or is an integer ≥ 10. It is **dropped** if:

- it touches an ASCII letter, `_` or a `.`-joined label on either side (identifiers, hex revisions, labels like `S1.2`, `E.3`);
- it directly follows `Section`, `Sections`, `§`, `Figure`, `Fig.`, `Table`, `Appendix`, `Part`, `Theorem`, `Lemma`, `Proposition`, `Corollary`, `Definition`, `Remark`, `Example`, `issue #`, `#`, `[` , or is an integer wrapped as `(N)` (equation reference);
- it is an integer between 1900 and 2099 (a year);
- it is the only token on a line that is otherwise blank (page number).

Each kept token is one claim of type `number` (one per occurrence). Numbers inside a labelled statement's block are also listed in that statement's `numbers` field.

### E5. Figure values

Values read off a figure (not printed as text) enter the ledger only when a kit replication has read them. Each such reading is one claim of type `figure_value`, anchored on the figure's caption line (`Figure N:`).

### E6. Blocks

A labelled statement's block runs from its anchor line to the line before the next labelled statement (E1) or the next section heading. The part before a line starting `Proof.` is the statement; the rest is the proof. `paper_support` is `proof_in_paper` if the block contains `Proof.` and the kind is theorem-like (Theorem, Lemma, Proposition, Corollary, Mechanism Invariant), `stated_without_proof` if theorem-like without one, `not_applicable` otherwise.

## 3. Identity, anchors and quotes

- IDs are stable and derived from pinned text only: `P2:Theorem:C.6`, `P3:property:S6`, `P1:assumption:L0138`, `P2:number:p03:L0145:2` (page, line, n-th kept number on that line), `P2:figure_value:<replication target id>`.
- `anchor` = {paper, page, line, section}. Section = nearest preceding heading line matching `^(\d+|[A-Z]|S\d)(\.\d+)*\s+[A-Z]` without dot leaders.
- `quote` is an exact substring of the anchor line, trimmed, at most 200 characters. For labelled statements it starts at the label. For numbers it is the number token plus up to 60 characters of context on each side within the line.

## 4. Dependencies

- `depends_on` of a labelled statement: every reference in its block (statement and proof) of the form `KIND LABEL` (or plural `KINDs LABEL and LABEL`) that resolves to another labelled statement of the same paper, plus cross-paper references of the form `Part N` followed within 20 characters by `KIND LABEL`, plus every assumption claim (E3) anchored inside the block. Self-references are dropped.
- For Remarks and Examples the same references are recorded as `refers_to`, not `depends_on`, because commentary may point forward and backward.
- The `depends_on` graph must be acyclic. Any cycle is reported as a finding with the edges involved; it is not silently removed.

## 5. Checks (links to verification work)

A check is attached to a claim only when a kit folder's committed results file shows a result for that specific claim or number. Sources consulted: `research/ads-certificate-replication`, `research/od-by-the-numbers`, `research/parts-2-4-companion`, `research/premainnet-seat-allocation`, and `research/part3-replication` / `research/image-injection` if they have committed results by build time. Each check records repository, full commit SHA, file path, the target ID string as it appears in that file, the verdict, and a one-line note. Verdict vocabulary:

`reproduced_exact`, `reproduced_within_tolerance`, `consistent` (Monte Carlo or property test consistent with the claim), `not_reproduced`, `not_run`, `pending` (registered, no result yet).

Claim-level `check_status`: `checked` if at least one check is reproduced/consistent and none is `not_reproduced`; `not_reproduced` if any check is `not_reproduced`; `not_run` / `pending` if those are the only checks; otherwise `unchecked`. Every status other than `unchecked` must carry at least one link.

## 6. Completeness and precision checks (success tests)

- **S1 (recall, labelled).** A second, independent pass extracts text from each PDF with a different engine (pypdf), page by page, and finds every occurrence anywhere in a line (not only at line start) of `KIND LABEL (` or `KIND LABEL.` followed by a capital letter. Pass: 100% of distinct (paper, kind, label) found by the second pass that are statements (not references) are in the ledger. Coverage figure reported.
- **S2 (recall, numbers).** A second number scanner written separately (a character-level scanner, no shared code with the extractor) applies rule E4 to the same sections. Pass: the two sets of (paper, line, token) agree 100%; disagreements are listed.
- **S3 (precision).** For every labelled statement and number, the quote must be found on the stated page of the pypdf text (after removing whitespace and NFKC-normalising both sides; first 25 characters of the quote for labelled statements, the token plus its nearest word for numbers). Pass: 100% of labelled statements, ≥ 98% of numbers (math typesetting can split tokens differently in the two engines). A seeded random sample of 40 entries (seed 20261205) is also listed for review against the PDF page.
- **S4 (integrity).** `verify.py` (standard library only) passes: schema, unique IDs, every quote is a substring of the pinned `.txt` at the stated line and page, the `depends_on` graph is acyclic, every link resolves (`git cat-file`) to a file at the cited commit that contains the cited target ID string, and every non-`unchecked` status carries a link.
- **S5 (offline page).** `index.html` is generated from the ledger, has no external URL loads (no `http` in `src=`/`href=` of scripts, styles or images), and opens offline.

**Expected size.** The 5 Dec line-start count in the backlog found about 190 labelled statements (33 theorems, 34 propositions, 18 corollaries, 5 lemmas, 50 definitions, 40 remarks, 3 mechanism invariants, 4 findings), before Examples and the Part 3 catalog. A deviation from that count is reported and explained, not treated as a failure; S1 is the recall test.

## 7. What this ledger does not do

- It does not judge whether a proof is correct. `proof_in_paper` means the paper prints a proof, nothing more.
- It does not re-derive any number. Status comes only from linked kit results.
- Assumption tags and section anchors are heuristic and are labelled as such.
- Single-digit integers in results sections are not extracted (too many are indices and small constants); this is a stated scope limit.
