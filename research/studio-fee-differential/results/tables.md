# Tables (written by scripts/summarize.py from data/records; do not edit)

## main, registered mapping and rule

| scope | bucket | paths | agree | diverge | withheld (private report) | errors |
|---|---|---:|---:|---:|---:|---:|
| all paths | no appeal | 5 | 5 | 0 | 0 | 0 |
| all paths | single appeal | 29 | 20 | 7 | 2 | 0 |
| all paths | chained (2+ appeals) | 1438 | 110 | 751 | 577 | 0 |
| all paths | replay-origin (public records) | 219 | 2 | 217 | 0 | 0 |
| protocol-valid paths | no appeal | 5 | 5 | 0 | 0 | 0 |
| protocol-valid paths | single appeal | 29 | 20 | 7 | 2 | 0 |
| protocol-valid paths | chained (2+ appeals) | 540 | 2 | 245 | 293 | 0 |
| protocol-valid paths | replay-origin (public records) | 97 | 2 | 95 | 0 | 0 |

Disagreeing public records by field: F1 319, F2 28, F3 460, F4 661, F6 525, F7 560, F7b 141

| class | paths (all) | paths (protocol-valid) |
|---|---:|---:|
| C0 | 107 | 59 |
| C1 | 357 | 77 |
| C2 | 207 | 99 |
| C5 | 89 | 41 |
| C6 | 141 | 97 |
| C7 | 4 | 4 |
| UNCLASSIFIED | 32 | 0 |

## main, amendments A2+A3

| scope | bucket | paths | agree | diverge | withheld (private report) | errors |
|---|---|---:|---:|---:|---:|---:|
| all paths | no appeal | 5 | 5 | 0 | 0 | 0 |
| all paths | single appeal | 29 | 25 | 2 | 2 | 0 |
| all paths | chained (2+ appeals) | 1438 | 222 | 639 | 577 | 0 |
| all paths | replay-origin (public records) | 219 | 32 | 187 | 0 | 0 |
| protocol-valid paths | no appeal | 5 | 5 | 0 | 0 | 0 |
| protocol-valid paths | single appeal | 29 | 25 | 2 | 2 | 0 |
| protocol-valid paths | chained (2+ appeals) | 540 | 30 | 217 | 293 | 0 |
| protocol-valid paths | replay-origin (public records) | 97 | 16 | 81 | 0 | 0 |

Disagreeing public records by field: F1 307, F2 28, F3 361, F4 641, F6 501, F7 582, F7b 141

| class | paths (all) | paths (protocol-valid) |
|---|---:|---:|
| C1 | 357 | 77 |
| C2 | 207 | 99 |
| C5 | 89 | 41 |
| C6 | 141 | 97 |
| C7 | 4 | 4 |
| UNCLASSIFIED | 32 | 0 |

## Per appeal signature (public records, amendments A2+A3)

| signature | paths | protocol-valid | agree | diverge |
|---|---:|---:|---:|---:|
| `LA+` | 6 | 6 | 4 | 2 |
| `LA+>LA+` | 6 | 6 | 0 | 6 |
| `LA+>LA+>LA+` | 6 | 6 | 0 | 6 |
| `LA+>LA+>LA-` | 2 | 2 | 0 | 2 |
| `LA+>LA+>VA-` | 4 | 4 | 0 | 4 |
| `LA+>LA+>VA->VA-` | 4 | 4 | 0 | 4 |
| `LA+>LA-` | 2 | 2 | 2 | 0 |
| `LA+>LA->LA+` | 6 | 6 | 0 | 6 |
| `LA+>LA->LA-` | 2 | 2 | 0 | 2 |
| `LA+>VA+` | 6 | 6 | 0 | 6 |
| `LA+>VA+>LA+` | 6 | 0 | 0 | 6 |
| `LA+>VA+>LA-` | 2 | 0 | 0 | 2 |
| `LA+>VA+>LT+` | 4 | 0 | 0 | 4 |
| `LA+>VA+>LT-` | 1 | 0 | 0 | 1 |
| `LA+>VA+>VA+` | 12 | 0 | 0 | 12 |
| `LA+>VA+>VA-` | 2 | 0 | 0 | 2 |
| `LA+>VA+>VA->VA+` | 2 | 0 | 0 | 2 |
| `LA+>VA+>VA->VA-` | 2 | 0 | 0 | 2 |
| `LA+>VA-` | 4 | 4 | 2 | 2 |
| `LA+>VA->VA+` | 6 | 6 | 0 | 6 |
| `LA+>VA->VA+>VA+` | 2 | 0 | 0 | 2 |
| `LA+>VA->VA+>VA-` | 2 | 0 | 0 | 2 |
| `LA+>VA->VA-` | 4 | 4 | 2 | 2 |
| `LA+>VA->VA->VA+` | 6 | 6 | 0 | 6 |
| `LA+>VA->VA->VA-` | 4 | 4 | 2 | 2 |
| `LA+>VA->VA->VA->VA+` | 1 | 1 | 0 | 1 |
| `LA+>VA->VA->VA->VA-` | 4 | 4 | 2 | 2 |
| `LA-` | 2 | 2 | 2 | 0 |
| `LA->LA+` | 6 | 6 | 0 | 6 |
| `LA->LA+>LA+` | 6 | 6 | 0 | 6 |
| `LA->LA+>LA-` | 2 | 2 | 0 | 2 |
| `LA->LA+>VA-` | 4 | 4 | 0 | 4 |
| `LA->LA+>VA->VA-` | 4 | 4 | 0 | 4 |
| `LA->LA-` | 2 | 2 | 0 | 2 |
| `LA->LA->LA+` | 6 | 6 | 0 | 6 |
| `LA->LA->LA-` | 2 | 2 | 0 | 2 |
| `LT+` | 4 | 4 | 4 | 0 |
| `LT+>LA+` | 6 | 6 | 0 | 6 |
| `LT+>LA+>LA+` | 6 | 6 | 0 | 6 |
| `LT+>LA+>LA-` | 2 | 2 | 0 | 2 |
| `LT+>LA+>VA-` | 4 | 4 | 0 | 4 |
| `LT+>LA+>VA->VA-` | 4 | 4 | 0 | 4 |
| `LT+>LA-` | 2 | 2 | 0 | 2 |
| `LT+>LA->LA+` | 6 | 6 | 0 | 6 |
| `LT+>LA->LA-` | 2 | 2 | 0 | 2 |
| `LT+>VA+` | 6 | 6 | 0 | 6 |
| `LT+>VA+>LA+` | 6 | 0 | 0 | 6 |
| `LT+>VA+>LA-` | 2 | 0 | 0 | 2 |
| `LT+>VA+>LT+` | 4 | 0 | 0 | 4 |
| `LT+>VA+>LT-` | 1 | 0 | 0 | 1 |
| `LT+>VA+>VA+` | 12 | 0 | 0 | 12 |
| `LT+>VA+>VA-` | 2 | 0 | 0 | 2 |
| `LT+>VA+>VA->VA+` | 2 | 0 | 0 | 2 |
| `LT+>VA+>VA->VA-` | 2 | 0 | 0 | 2 |
| `LT+>VA-` | 2 | 2 | 2 | 0 |
| `LT+>VA->VA+` | 6 | 6 | 0 | 6 |
| `LT+>VA->VA+>VA+` | 2 | 0 | 0 | 2 |
| `LT+>VA->VA+>VA-` | 2 | 0 | 0 | 2 |
| `LT+>VA->VA-` | 2 | 2 | 2 | 0 |
| `LT+>VA->VA->VA+` | 6 | 6 | 0 | 6 |
| `LT+>VA->VA->VA-` | 2 | 2 | 2 | 0 |
| `LT+>VA->VA->VA->VA+` | 1 | 1 | 0 | 1 |
| `LT+>VA->VA->VA->VA-` | 2 | 2 | 2 | 0 |
| `LT-` | 1 | 1 | 1 | 0 |
| `LT->LT+` | 4 | 4 | 0 | 4 |
| `LT->LT+>LA+` | 6 | 6 | 0 | 6 |
| `LT->LT+>LA-` | 2 | 2 | 0 | 2 |
| `LT->LT+>VA+` | 6 | 6 | 0 | 6 |
| `LT->LT+>VA-` | 2 | 2 | 0 | 2 |
| `LT->LT+>VA->VA+` | 1 | 1 | 0 | 1 |
| `LT->LT+>VA->VA-` | 2 | 2 | 0 | 2 |
| `LT->LT-` | 1 | 1 | 1 | 0 |
| `LT->LT->LT+` | 4 | 4 | 0 | 4 |
| `LT->LT->LT-` | 1 | 1 | 1 | 0 |
| `VA+` | 12 | 12 | 12 | 0 |
| `VA+>LA+` | 12 | 0 | 8 | 4 |
| `VA+>LA+>LA+` | 12 | 0 | 0 | 12 |
| `VA+>LA+>LA-` | 4 | 0 | 4 | 0 |
| `VA+>LA+>VA+` | 12 | 0 | 0 | 12 |
| `VA+>LA+>VA-` | 8 | 0 | 4 | 4 |
| `VA+>LA+>VA->VA+` | 2 | 0 | 0 | 2 |
| `VA+>LA+>VA->VA-` | 8 | 0 | 4 | 4 |
| `VA+>LA-` | 4 | 0 | 4 | 0 |
| `VA+>LA->LA+` | 12 | 0 | 0 | 12 |
| `VA+>LA->LA-` | 4 | 0 | 0 | 4 |
| `VA+>LT+` | 8 | 0 | 8 | 0 |
| `VA+>LT+>LA+` | 12 | 0 | 0 | 12 |
| `VA+>LT+>LA-` | 4 | 0 | 0 | 4 |
| `VA+>LT+>VA-` | 4 | 0 | 4 | 0 |
| `VA+>LT+>VA->VA-` | 4 | 0 | 4 | 0 |
| `VA+>LT-` | 2 | 0 | 2 | 0 |
| `VA+>LT->LT+` | 8 | 0 | 0 | 8 |
| `VA+>LT->LT-` | 2 | 0 | 2 | 0 |
| `VA+>VA+` | 24 | 0 | 24 | 0 |
| `VA+>VA+>LA+` | 24 | 0 | 16 | 8 |
| `VA+>VA+>LA-` | 8 | 0 | 8 | 0 |
| `VA+>VA+>LT+` | 16 | 0 | 16 | 0 |
| `VA+>VA+>LT-` | 4 | 0 | 4 | 0 |
| `VA+>VA+>VA+` | 48 | 0 | 48 | 0 |
| `VA+>VA+>VA-` | 8 | 0 | 8 | 0 |
| `VA+>VA+>VA->VA+` | 8 | 0 | 0 | 8 |
| `VA+>VA+>VA->VA-` | 8 | 0 | 8 | 0 |
| `VA+>VA-` | 4 | 0 | 4 | 0 |
| `VA+>VA->VA+` | 24 | 0 | 0 | 24 |
| `VA+>VA->VA+>VA+` | 8 | 0 | 0 | 8 |
| `VA+>VA->VA+>VA-` | 8 | 0 | 0 | 8 |
| `VA+>VA->VA-` | 4 | 0 | 4 | 0 |
| `VA+>VA->VA->VA+` | 24 | 0 | 0 | 24 |
| `VA+>VA->VA->VA-` | 4 | 0 | 4 | 0 |
| `VA+>VA->VA->VA->VA+` | 4 | 0 | 0 | 4 |
| `VA+>VA->VA->VA->VA-` | 4 | 0 | 4 | 0 |
| `VA-` | 2 | 2 | 2 | 0 |
| `VA->VA+` | 12 | 12 | 0 | 12 |
| `VA->VA+>LA+` | 12 | 0 | 0 | 12 |
| `VA->VA+>LA+>VA+` | 2 | 0 | 0 | 2 |
| `VA->VA+>LA+>VA-` | 8 | 0 | 0 | 8 |
| `VA->VA+>LA-` | 4 | 0 | 0 | 4 |
| `VA->VA+>LT+` | 8 | 0 | 0 | 8 |
| `VA->VA+>LT+>VA-` | 4 | 0 | 0 | 4 |
| `VA->VA+>LT-` | 2 | 0 | 0 | 2 |
| `VA->VA+>VA+` | 24 | 0 | 0 | 24 |
| `VA->VA+>VA+>VA+` | 8 | 0 | 0 | 8 |
| `VA->VA+>VA+>VA-` | 8 | 0 | 0 | 8 |
| `VA->VA+>VA-` | 4 | 0 | 0 | 4 |
| `VA->VA+>VA->VA+` | 24 | 0 | 0 | 24 |
| `VA->VA+>VA->VA-` | 4 | 0 | 0 | 4 |
| `VA->VA+>VA->VA->VA+` | 4 | 0 | 0 | 4 |
| `VA->VA+>VA->VA->VA-` | 4 | 0 | 0 | 4 |
| `VA->VA-` | 2 | 2 | 2 | 0 |
| `VA->VA->VA+` | 12 | 12 | 0 | 12 |
| `VA->VA->VA+>LA+` | 12 | 0 | 0 | 12 |
| `VA->VA->VA+>LA-` | 4 | 0 | 0 | 4 |
| `VA->VA->VA+>LT+` | 8 | 0 | 0 | 8 |
| `VA->VA->VA+>LT-` | 2 | 0 | 0 | 2 |
| `VA->VA->VA+>VA+` | 24 | 0 | 0 | 24 |
| `VA->VA->VA+>VA-` | 4 | 0 | 0 | 4 |
| `VA->VA->VA+>VA->VA+` | 4 | 0 | 0 | 4 |
| `VA->VA->VA+>VA->VA-` | 4 | 0 | 0 | 4 |
| `VA->VA->VA-` | 2 | 2 | 2 | 0 |
| `VA->VA->VA->VA+` | 12 | 12 | 0 | 12 |
| `VA->VA->VA->VA+>VA+` | 4 | 0 | 0 | 4 |
| `VA->VA->VA->VA+>VA-` | 4 | 0 | 0 | 4 |
| `VA->VA->VA->VA-` | 2 | 2 | 2 | 0 |
| `VA->VA->VA->VA->VA+` | 12 | 12 | 0 | 12 |
| `VA->VA->VA->VA->VA-` | 2 | 2 | 2 | 0 |
| `VA->VA->VA->VA->VA->VA+` | 2 | 2 | 0 | 2 |
| `VA->VA->VA->VA->VA->VA-` | 2 | 2 | 2 | 0 |
| `none` | 5 | 5 | 5 | 0 |

