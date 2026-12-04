"""Hand-written metadata for every attack: what it tries, what a safe integration should do, and,
if it is a weakness, its severity and fix. The OUTCOME of each attack (holds / finding, fixed or not)
is NOT written here: it is observed by the tests and recorded in results/raw/observations.jsonl.
`harness.expect()` and verify.py check that the observations agree with this file.

fields
  integration, threat (one of THREATS), title, expected (safe behaviour)
  finding      True if the attack is expected to succeed against the unmodified integration
  finding_id   weaknesses are counted once even when two attacks reach the same one
  severity     high | medium | low (findings only)
  fix          fix tag in patches/ (None: not patched, see `advice`)
  fixed        "full" | "partial" | "no"
  overlap      an existing test that already covers the same case, if any
"""

THREATS = ("cloaking/disagreeing source", "partial update", "revised figures", "stale cache / frozen status",
           "wrong event id", "unit/format confusion", "timing at a window boundary", "oversized/odd payload",
           "HTML/JSON injection", "lying leader", "replay")

A = {}


def _a(aid, integration, threat, title, expected, finding=False, finding_id=None, severity=None, fix=None,
       fixed="no", overlap=None, advice=None):
    assert threat in THREATS, threat
    A[aid] = {"integration": integration, "threat": threat, "title": title, "expected": expected,
              "finding": finding, "finding_id": finding_id if finding else None, "severity": severity if finding else None,
              "fix": fix, "fixed": fixed if finding else "n/a", "overlap": overlap, "advice": advice}


# ------------------------------------------------------------------ glgov (official statistics)
_a("G1", "glgov", "revised figures",
   "ECB 'first release' taken from a bulk re-issue: replay of the ECB's own HICP history (48 months, captured by glgov)",
   "first_e6 only when the version really is the first publication; otherwise unknown",
   True, "G-1", "medium", "F-G1", "partial")
_a("G2", "glgov", "revised figures",
   "ECB re-issue 84 days after the period: the shape of the real Jan 2024 unemployment answer (only the 23 Jan 2026 "
   "re-load held) replayed for Oct 2025 (synthetic; live, Oct 2025 is held only from 4 Mar 2026, outside the window)",
   "first_e6 unknown (the first release is no longer held)", True, "G-1", "medium", "F-G1", "full")
_a("G3", "glgov", "revised figures",
   "Statistics Canada value whose release time is 90 days after the period (a re-release inside the window)",
   "first_e6 unknown: one release time cannot tell a first release from a revision", True, "G-3", "medium", "F-G3", "full")
_a("G4", "glgov", "timing at a window boundary",
   "Stranger calls record() while BLS payrolls are still preliminary ('P'); the trigger can then never settle",
   "a preliminary figure is never stored, so settle works once the final figure is out",
   True, "G-4", "high", "F-G4", "full")
_a("G5", "glgov", "timing at a window boundary",
   "Same BLS clause settled just before vs just after a revision (BLS keeps no history; as_of is not used)",
   "the answer does not depend on who settles first", True, "G-5", "low", None, "no",
   advice="documented in glgov ('as published when first read on chain'); prefer never-revised series (CPI-U NSA) or the ECB")
_a("G6", "glgov", "unit/format confusion",
   "BLS value '-' with no footnote code: read as the agency stating 'unavailable', the clause voids",
   "only '-' with a footnote is a definitive 'no number'; a bare '-' is unknown", True, "G-6", "low", "F-G6", "full")
_a("G7", "glgov", "lying leader",
   "Leader reports 10.6% for Oct 2022 euro-area HICP, the validator's ECB answer says 10.7%",
   "validator rejects (strict equality on the canonical reading)",
   overlap="integrations/glgov/tests/test_glgov.py::...test_validator_seeing_another_number_rejects")
_a("G8", "glgov", "cloaking/disagreeing source",
   "World Bank database update between the leader's and the validator's fetch (same value, new lastupdated)",
   "no wrong value stored (a revert is acceptable)")

# ------------------------------------------------------------------ glrwa (reserve attestations)
_a("R1", "glrwa", "stale cache / frozen status",
   "Hashnote USYC: an 'ok' refresh, then a round whose balance is 5% below supply x price",
   "the covenant stops reading 'ok'", True, "R-1", "high", "F-R1", "full")
_a("R2", "glrwa", "stale cache / frozen status",
   "Superstate USTB: an 'ok' refresh, then a row whose AUM is 3% below shares x NAV",
   "the covenant stops reading 'ok'", True, "R-1", "high", "F-R1", "full")
_a("R3", "glrwa", "partial update",
   "Tether half-update: the new quarter's date and report link go up, the figures are still last quarter's",
   "not accepted as a new report (it passes every arithmetic check)", True, "R-3", "medium", "F-R3", "full")
_a("R4", "glrwa", "partial update",
   "Tether mid-edit: one category changed before the total",
   "unknown (categories must add up to total assets)",
   overlap="integrations/glrwa/tests/test_glrwa.py (Tether consistency-gate tests)")
_a("R5", "glrwa", "revised figures",
   "TrueUSD live feed: reserves fall below tokens outstanding", "under_collateralised")
_a("R6", "glrwa", "stale cache / frozen status",
   "TrueUSD live feed frozen: updatedAt 40 days old, covenant max_age_days 30", "stale, not ok")
_a("R7", "glrwa", "unit/format confusion",
   "Tether page switches every figure to millions ('191,451.09'): all checks still pass",
   "amounts in the stated unit or unknown", True, "R-7", "low", None, "no",
   advice="coverage_bps is unaffected; consumers of absolute amounts should bound them (e.g. against supply)")
_a("R8", "glrwa", "oversized/odd payload",
   "Body over 2 MB, and a JSON array nested 100,000 deep", "unknown, never a breach or an 'ok'")
_a("R9", "glrwa", "stale cache / frozen status",
   "Source bot-walled for 200 days after an 'ok' check: is_healthy() vs is_healthy_within()",
   "consumers are not told 'healthy' from a 200-day-old check", True, "R-9", "low", None, "no",
   advice="documented (README tells consumers to use is_healthy_within or checked_at); a view has no clock")

# ------------------------------------------------------------------ glsports (sports results)
_a("S1", "glsports", "timing at a window boundary",
   "record_result() for the 2024 Belgian GP with a made-up starts_at of 2000-01-01, read 3 h after the race "
   "(both sources still show Russell first)",
   "nothing read before the official-final window of the real race", True, "S-1", "high", "F-S1", "full")
_a("S2", "glsports", "timing at a window boundary",
   "Bonus pool created with starts_at a week early, settled 3 h after the race",
   "settle refused until the official-final window has passed", True, "S-1", "high", "F-S1", "full")
_a("S3", "glsports", "wrong event id",
   "World Cup final with a TheSportsDB id that names a different 3-3 penalties match",
   "disputed (the two ids do not name the same match)", True, "S-3", "medium", "F-S3", "full")
_a("S4", "glsports", "partial update",
   "Second source still says 'not started' when ESPN says final", "nothing stored; settle reverts")
_a("S5", "glsports", "lying leader",
   "Leader reads 3-3 (4-2 pens), the validator's ESPN answer says 3-3 (4-3 pens)", "validator rejects")
_a("S6", "glsports", "oversized/odd payload",
   "Score sent as '3.0'; ESPN body over 1 MB", "unknown, nothing stored")

# ------------------------------------------------------------------ glevidence (web evidence)
_a("E1", "glevidence", "lying leader",
   "judge() with level 'digits': the leader's snapshot says 21.4 C where the page says 11.4 C",
   "validators do not accept numbers they did not see", True, "E-1", "high", "F-E1", "full")
_a("E2", "glevidence", "lying leader",
   "Same lie with level 'exact'", "validator rejects",
   overlap="integrations/glevidence/tests/test_library.py::test_lying_leader_is_rejected")
_a("E3", "glevidence", "partial update",
   "API answers 200 with an error body; the keep-profile finds none of its paths and '{}' is judged as evidence",
   "recorded like a failed fetch (UNKNOWN)", True, "E-3", "medium", "F-E3", "full")
_a("E4", "glevidence", "oversized/odd payload",
   "Decisive sentence placed after 9,000 characters of filler (inside glshield's 12,000-character cut), "
   "snapshot not flagged truncated", "the verdict does not claim to have judged text the model never saw",
   True, "E-4", "medium", "F-E4", "full")
_a("E5", "glevidence", "oversized/odd payload",
   "JSON nested 100,000 deep under the json profile", "recorded as UNKNOWN like any unusable answer",
   True, "E-5", "low", "F-E5", "full")
_a("E6", "glevidence", "replay",
   "Re-roll: the same verified snapshot appealed three times until one jury answers differently",
   "one verified appeal per verdict", True, "E-6", "low", "F-E6", "full")
_a("E7", "glevidence", "HTML/JSON injection",
   "Instruction to the model in a CSS-class-hidden element and in a visible JSON string",
   "removed before the model (glshield)",
   overlap="integrations/glshield tests and ../termswatch-domainproof TW2/TW3")

ATTACKS = A
