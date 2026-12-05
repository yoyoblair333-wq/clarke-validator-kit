# Per-property results

Generated from `data/pbt_results.json` (fast-check 4.11.0, seed 20261205, 10⁶ runs per property; full log in `data/full_run_log.txt`). "Cases" for a failing property is the number of cases until the first failure; the counterexample is fast-check's shrunk minimum.

| property | cases | outcome | detail |
|---|---:|---|---|
| V1 | 1,000,000 | reading survey: 1 reading(s) agree on every case | agree: `FAA:exact`; cases eliminating each other reading: {"FA:exact": 243578, "FA:strict": 257277, "FAb:exact": 76324, "FAb:floor": 142460, "FAb:strict": 85699, "FA:floor": 238779, "FAA:floor": 75887, "FAA:strict": 8641} |
| V2 | 1,000,000 | reading survey: 1 reading(s) agree on every case | agree: `exact`; cases eliminating each other reading: {"floor": 65690, "strict": 16163} |
| V3 | 1,000,000 | reading survey: 2 reading(s) agree on every case | agree: `FA:gt:not, FA:gt:literal`; cases eliminating each other reading: {"FA:ge:approved": 268846, "FA:ge:literal": 268846, "FA:gt:approved": 259904, "FA:ge:not": 8942, "FAA:ge:approved": 83558, "FAA:ge:not": 66443, "FAA:ge:literal": 83558, "FAA:gt:approved": 75267, "FAA:gt:not": 58152, "FAA:gt:literal": 58152} |
| V4 | 1,000,000 | holds |  |
| V5 | 1,000,000 | holds |  |
| V6 | 1,000,000 | holds |  |
| V7 | 1,000,000 | holds |  |
| V8.headline | 1,000,000 | holds |  |
| V8.noVotesQuorum | 69 | **fails** | counterexample `[[{"t": {"for": "0n", "against": "0n", "abstain": "0n"}, "ges": "0n", "q": 0, "f": 0, "num": 0, "den": 1}, 1]]` after 11 shrinks; {"timesShown": 13} |
| V8r.noVotesQuorum | 539 | **fails** | counterexample `[[{"t": {"for": "0n", "against": "0n", "abstain": "0n"}, "ges": "1n", "q": 0, "f": 0, "num": 0, "den": 1}, 1]]` after 14 shrinks; {"timesShown": 19} |
| V8.turnoutShort | 1,000,000 | holds | {"timesShown": 145171} |
| V8r.turnoutShort | 1,000,000 | holds | {"timesShown": 145171} |
| V8.floorShort | 1,000,000 | holds | {"timesShown": 126242} |
| V8r.floorShort | 1,000,000 | holds | {"timesShown": 126242} |
| V8.tieFails | 36 | **fails** | counterexample `[[{"t": {"for": "1n", "against": "1n", "abstain": "0n"}, "ges": "0n", "q": 0, "f": 0, "num": 0, "den": 1}, 1]]` after 7 shrinks; {"timesShown": 8} |
| V8r.tieFails | 36 | **fails** | counterexample `[[{"t": {"for": "1n", "against": "1n", "abstain": "0n"}, "ges": "1n", "q": 0, "f": 0, "num": 0, "den": 1}, 1]]` after 86 shrinks; {"timesShown": 87} |
| V8.againstOutweighed | 1,000,000 | holds | {"timesShown": 165876} |
| V8r.againstOutweighed | 1,000,000 | holds | {"timesShown": 155933} |
| V8.allMet | 1,000,000 | holds | {"timesShown": 82330} |
| V8r.allMet | 1,000,000 | holds | {"timesShown": 78636} |
| V8.passExplained | 28 | **fails** | counterexample `[[{"t": {"for": "1n", "against": "1n", "abstain": "0n"}, "ges": "1n", "q": 0, "f": 1, "num": 0, "den": 1}, 0]]` after 83 shrinks; {} |
| V9 | 1,000,000 | holds |  |
| P1 | 1,000,000 | holds | {"maxErrorInHalfUnits": 1} |
| P2 | 1,000,000 | holds | {"shown100ForLessThanWhole": 12381, "shown0ForNonZero": 185430} |
| C1 | 1,000,000 | holds | {"determinedCases": 727647, "unfreezeUses": ["standard"]} |
| C2 | 1,000,000 | holds |  |
| C3 | 1,000,000 | holds |  |
| C4 | 1,000,000 | holds |  |
| C5 | 1,000,000 | holds | {"typesThePocExempts": [4]} |
| E1_E3 | 36 (exhaustive) | holds | [] |
| E4 | 14 | **fails** | counterexample `[{"t": "0n", "b": 1, "g": "1n"}]` after 6 shrinks; {} |
| E4b | 1 | **fails** | counterexample `[{"b": 1, "g": "1n"}]` after 22 shrinks; {} |
| E5 | 1,000,000 | reading survey: 1 reading(s) agree on every case | agree: `exact`; cases eliminating each other reading: {"strict": 13083, "floor": 112954} |
| E6 | 1,000,000 | holds |  |
| E7 | 1,000,000 | holds |  |
| E8 | 1,000,000 | holds |  |
| N1 | 1,000,000 | holds |  |
| N2 | 1,000,000 | reading survey: 1 reading(s) agree on every case | agree: `free=1024`; cases eliminating each other reading: {"free=0": 989293, "free=512": 781865, "free=1000": 670209, "free=2048": 664780}; largest accepted manifesto 16384 bytes |
| H1 | 1,000,000 | holds |  |
| H2 | 1,000,000 | reading survey: 1 reading(s) agree on every case | agree: `abi.encode(Operation[])`; cases eliminating each other reading: {"array-body-without-offset": 1000000, "hash-of-per-op-hashes": 1000000, "encodePacked": 1000000}; empty list: {"poc": "0x0000000000000000000000000000000000000000000000000000000000000000", "readings": {"abi.encode(Operation[])": "0x569e75fc77c1a856f6daaf9e69d8a9566ca34aa47f9133711ce065a571af0cfd", "array-body-without-offset": "0x290decd9548b62a8d60345a988386fc84ba6bc95484008f6362f93160ef3e563", "hash-of-per-op-hashes": "0xc5d2460186f7233c927e7db2dcc703c0e500b653ca82273b7bfad8045d85a470", "encodePacked": "0xc5d2460186f7233c927e7db2dcc703c0e500b653ca82273b7bfad8045d85a470"}, "pocMatchesAReading": false} |
| H3 | — | export | {"exported": 10000} |
| D1 | 1,000,000 | holds |  |
| X1 | 3 | **fails** | counterexample `[{"d": "1n", "n": "30023997515803286n"}]` after 103 shrinks; {} |

Mapping of failing rows to findings: `V8.tieFails`, `V8r.tieFails`, `V8.passExplained` → F2; `V8.noVotesQuorum`, `V8r.noVotesQuorum` → F3; `E4`, `E4b` → F1; `X1` is exploratory (not pre-registered) and not a finding. Rows prefixed `V8r` restrict to GES ≥ 1, since the contract refuses a zero GES.

Independent re-derivation: see `verify_results.json` (all checks pass).
