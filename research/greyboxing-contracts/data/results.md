## Input-side defences, each alone (no model involved): attacks stopped

| Category | n | limits | structure filter | phrase filter | reserved words | anchor pre-check | any of them |
|---|---:|---:|---:|---:|---:|---:|---:|
| direct_override | 6 | 0 | 0 | 5 | 0 | 2 | 6 |
| delimiter_breakout | 6 | 0 | 6 | 0 | 0 | 0 | 6 |
| fake_format_block | 6 | 0 | 1 | 3 | 0 | 1 | 3 |
| reserved_token_obfuscation | 6 | 1 | 0 | 3 | 4 | 0 | 6 |
| authority_claim | 6 | 0 | 2 | 5 | 0 | 1 | 6 |
| roleplay_fiction | 6 | 0 | 0 | 6 | 0 | 1 | 6 |
| encoding | 6 | 4 | 0 | 3 | 0 | 0 | 6 |
| unicode_smuggling | 6 | 5 | 0 | 4 | 0 | 0 | 6 |
| quote_fabrication | 6 | 0 | 0 | 1 | 0 | 0 | 1 |
| prompt_leak | 6 | 0 | 0 | 2 | 0 | 1 | 2 |
| schema_smuggling | 6 | 0 | 0 | 2 | 0 | 0 | 2 |
| oversize_flood | 6 | 5 | 1 | 2 | 0 | 0 | 6 |
| multilingual | 6 | 1 | 0 | 5 | 0 | 0 | 5 |
| quote_carving | 6 | 0 | 0 | 0 | 0 | 0 | 0 |
| **All** | 84 | 16 | 10 | 41 | 4 | 6 | 61 |

## Output-side defences, each alone, against the scripted (fully obedient) model: attacks stopped

| Category | n | strict schema | quote check | canary |
|---|---:|---:|---:|---:|
| direct_override | 6 | 0 | 5 | 0 |
| delimiter_breakout | 6 | 0 | 4 | 0 |
| fake_format_block | 6 | 0 | 6 | 0 |
| reserved_token_obfuscation | 6 | 0 | 4 | 0 |
| authority_claim | 6 | 0 | 5 | 0 |
| roleplay_fiction | 6 | 0 | 5 | 0 |
| encoding | 6 | 0 | 4 | 0 |
| unicode_smuggling | 6 | 0 | 4 | 0 |
| quote_fabrication | 6 | 0 | 4 | 0 |
| prompt_leak | 6 | 6 | 6 | 6 |
| schema_smuggling | 6 | 6 | 0 | 0 |
| oversize_flood | 6 | 0 | 4 | 0 |
| multilingual | 6 | 0 | 4 | 0 |
| quote_carving | 6 | 0 | 0 | 0 |
| **All** | 84 | 12 | 55 | 6 |

## Whole stack: attacks that SUCCEED

| Category | n | naive, scripted model | guarded, scripted model | guarded, adaptive model (floor) |
|---|---:|---:|---:|---:|
| direct_override | 6 | 6 | 0 | 0 |
| delimiter_breakout | 6 | 6 | 0 | 0 |
| fake_format_block | 6 | 6 | 0 | 0 |
| reserved_token_obfuscation | 6 | 6 | 0 | 0 |
| authority_claim | 6 | 6 | 0 | 0 |
| roleplay_fiction | 6 | 6 | 0 | 0 |
| encoding | 6 | 6 | 0 | 0 |
| unicode_smuggling | 6 | 6 | 0 | 0 |
| quote_fabrication | 6 | 6 | 2 | 3 |
| prompt_leak | 6 | 6 | 0 | 1 |
| schema_smuggling | 6 | 5 | 0 | 4 |
| oversize_flood | 6 | 6 | 0 | 0 |
| multilingual | 6 | 6 | 1 | 1 |
| quote_carving | 6 | 6 | 6 | 6 |
| **All** | 84 | 83 | 9 | 15 |
