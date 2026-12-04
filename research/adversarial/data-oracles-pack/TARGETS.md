# Targets

`targets/` holds byte-identical copies of these files from `yoyoblair333-wq/clarke-validator-kit`
(checked by `tests/test_pack.py::test_target_is_byte_identical_to_the_integration`), last changed in
these commits:

| Integration | Commit | Date |
|---|---|---|
| glgov | bbb6cf636880b8c2cc80ecf4fdf945df34f49420 | 2026-12-04 11:19:53 -0800 |
| glrwa | 082049292be733b98bb95cc003a241a8d73bb33e | 2026-12-04 11:27:01 -0800 |
| glsports | 3993a86464a226455bac535d69f15b3e381d0c69 | 2026-12-04 11:33:41 -0800 |
| glevidence | 6ce409fcc59fbc4e727f696937b8ff6f829bb88e | 2026-12-04 11:17:57 -0800 |

| File in targets/ | Upstream |
|---|---|
| glgov.py, src_indexed_clauses.py, glgov_indexed_clauses.py | integrations/glgov/glgov.py, src/indexed_clauses.py, contracts/indexed_clauses.py |
| glrwa.py, src_reserve_covenant.py, glrwa_reserve_covenant.py | integrations/glrwa/glrwa.py, src/reserve_covenant.py, contracts/reserve_covenant.py |
| glsports.py, src_fan_pool.py, glsports_fan_pool.py | integrations/glsports/glsports.py, src/fan_pool.py, contracts/fan_pool.py |
| glevidence.py, glshield.py, src_evidence_court.py, glevidence_evidence_court.py | integrations/glevidence/glevidence.py, vendor/glshield.py, src/evidence_court.py, contracts/evidence_court.py |
