# Amendments to the pre-registration

`PREREGISTRATION.md` is unchanged since the freeze commit `e4d27bc0` (its sha256 is in
`PREREGISTRATION.sha256`). Changes made after the freeze are recorded here, in order, with when they
were made relative to the measurements.

## A1. Three implementation fixes to the detectors (after the corpus run, before any labelling or live read)

**When.** After the frozen detectors had run on the corpus (`data/findings.csv`), while reading two random
findings of each rule to prepare the labelling sheet. No label had been assigned and no live read made.

**What was wrong.** In three places the frozen code does not do what its own pre-registered definition says:

* **B1.** `own_nodes()` is documented as "walk a function body without entering nested functions, lambdas or
  classes". It skipped them only below the first level, so a nested `def` written directly in a method body
  (the usual way to write a leader function) was read as the method's own code. Rules affected: R01, R03, R04,
  R09, R14, RX (and R05's walk). R14 is hit hardest: a nondet call inside `def leader(): ...` counted as a call
  "directly in a public method body".
* **B2.** R20 is defined as access to "the platform module". The code matched any call starting `platform.`,
  including methods of a string parameter named `platform`.
* **B3.** R21 is "a comment line directly under the header". The code treated the closing `# }` of a
  three-line JSON header (`# {` / `#   "Depends": ...` / `# }`) as a second comment line.

**What changed.** `scripts/detectors_a1.py` is `scripts/detectors.py` with exactly these three fixes (the diff is
the three hunks named in its docstring). `scripts/test_detectors_a1.py` runs the frozen U1-U3 against it (all pass)
plus one regression test per bug on `fixtures/regression/`; one of those tests also shows the frozen detector
firing R14 on the B1 fixture. `scripts/lexical.py` (the second method) is not changed; it shares B2 by design of
its own definition, which the cross-check reports.

**How results are reported.** Both versions are reported side by side, everywhere. The frozen version decides the
pre-registered verdicts (H1, H2). The amended version is reported as a post-hoc correction and is labelled as such.
The hand labels cover the findings of both versions in the sample, so each version gets its own precision.

## A2. Request log uses address labels (before any live read)

`scripts/net.py` gained an optional `tag` argument so that `data/requests.log` records an address label (A0001…)
instead of a third-party contract address. Budget (150) and spacing (20 s) are unchanged. The one pilot entry
(the kit's own contract) is unchanged.

## A3. Ten more labels for the amended R14 (after A1, before any precision was computed)

The amended R14 kept only one finding inside the 150-source label sample, too few for a precision estimate. Ten
more amended R14 findings were drawn from the rest of the corpus with `random.Random(4401)` (draw `a1-topup` in
`data/label_items.csv`) and labelled. They count only towards the amended version's precision; the frozen
version is scored on the pre-registered draws alone.

## A4. Schema error classes in data/live.csv (after the live reads, no new request)

`scripts/live.py` was re-run on its cached replies to record why a schema read failed (tag runner refused, or an
unsupported type) instead of a truncated message. No request was sent; the request count stayed at 77.
