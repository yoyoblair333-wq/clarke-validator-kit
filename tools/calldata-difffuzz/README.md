# calldata-difffuzz: do GenLayer's calldata implementations agree byte for byte?

> **Note for reviewers.** This is a differential-testing tool and one measurement. It is not an attack on any network. It ran 7 encoders and 8 decoders from 5 GenLayer repositories over 100,000 generated values and 50,586 malformed inputs, all offline. It then confirmed the reachable cases on studionet with 4 transactions and read calls from a throw-away key. **Two security-relevant behaviours are being reported privately to the GenLayer team.** This page contains no reproduction detail for them. The 291 malformed inputs and the one studionet probe connected to them are left out of the published data, and only their counts appear here. If the team sees an error or wants wording changed, I will fix it the same day: open an issue or message me on Telegram (@yoyofx333).

**The question: GenLayer has at least five independent implementations of its calldata format. A contract's arguments and results pass through several of them (SDK → Studio → GenVM host → Python runner → SDK), so do they encode the same bytes and accept or reject the same malformed inputs? Mostly yes. All 7 encoders produced identical bytes for every one of the 93,125 generated values the reference can encode. All 8 decoders read those bytes back identically, except for 128 values nested deeper than 128. But the pre-registered pass criterion (0 divergences) failed. 7,003 values diverge, from three root causes, and none of them is version skew. The biggest: genlayer-js 2.2.0 silently turns a lone UTF-16 surrogate into U+FFFD, where every Python implementation refuses it. In 346 of those 6,740 cases it emits map keys out of order or duplicated, which every other decoder, studionet included, rejects. On malformed bytes, the GenVM Python, Studio and Rust decoders agree; the two client SDKs do not. genlayer-js accepts 1,762 inputs that GenVM rejects (overlong ULEB128, duplicate or unsorted keys, invalid UTF-8). genlayer-py accepts 202 (all overlong ULEB128). On studionet, every malformed probe was rejected exactly where GenVM's own decoder rejects it, and genlayer-js decodes the rejected transactions' calldata as ordinary calls.**

Date: December 4, 2026 (UTC 23:25 to 00:15). Author: 3books / ForeignRiches Capital, Clarke validator operator. Network: studionet `https://studio.genlayer.com/api` (chain 61999). Pre-registration: [`data/prereg.json`](data/prereg.json) (sha256 `650544…ff82`, recorded 23:25:50 UTC, before any fuzzing or network call; it lists what I already knew from reading the source). Numbers: [`data/summary.json`](data/summary.json). Independent check: [`verify.py`](verify.py) (23 checks on the published data, PASS). Tests: [`tests/`](tests/) (24, pass). Hashes: [`MANIFEST.json`](MANIFEST.json). Nothing was filed upstream and nothing was committed.

## Implementations (pinned)

| Name in tables | What | Version, commit | Role |
|---|---|---|---|
| genlayer-py | `genlayer_py/abi/calldata` (PyPI wheel, byte-identical to the tag) | v0.19.2 `0a87db36` | Python client SDK |
| genlayer-js | `abi.calldata` from `npm install genlayer-js@2.2.0` (tarball sha256 `ad596016…`) | v2.2.0 `87ddb682` | JS client SDK |
| studio-backend | `backend/node/genvm/origin/calldata.py` | v0.123.6 `41c7366b` | Studio node |
| genvm-py-std rc7 | `genlayer/calldata/__init__.py` | v0.3.0-rc7 `b84d5b83` | in-contract Python std (newest public) |
| genvm-py-std v0.2.16 | `genlayer/py/calldata.py` | v0.2.16 `387e1a66` | in-contract Python std (**what studionet runs**, see C3) |
| genvm-rs rc7 / rs-codec rc7 | `executor/crates/calldata` `decode` / `decode_obj::<Value>` | v0.3.0-rc7 | GenVM host and Rust SDK |
| genvm-rs v0.2.16 | `executor/sdk-rs/src/calldata/{bin,types}.rs`, copied unchanged | v0.2.16 | Rust SDK |

Each implementation's own calldata files run unchanged ([`cdfuzz/pyworker.py`](cdfuzz/pyworker.py), [`cdfuzz/jsworker.mjs`](cdfuzz/jsworker.mjs), [`adapters/rs/`](adapters/rs/)). Values cross process boundaries as a flat neutral text ([`cdfuzz/ct.py`](cdfuzz/ct.py)), so 2,000-deep values never hit a JSON nesting limit. Reference: the GenVM spec ([`01-calldata.rst`](https://github.com/genlayerlabs/genvm/blob/v0.3.0-rc7/doc/website/src/spec/04-contract-interface/01-calldata.rst)). Where the spec is silent (overlong ULEB128, trailing bytes, duplicate keys, the key order, depth), the GenVM rc7 Python decoder is the reference and the case is labelled *spec-silent*.

## Claims table

| # | Pre-registered claim | n | Result | Verdict |
|---|---|---:|---|---|
| C1 | 0 cross-implementation divergences on generated values | 100,000 | **7,003 divergent** (7.0%): RC1 6,740 · RC2 128 · RC3 135; 0 version-skew-only | **Fail → 3 bug candidates** |
| C2 | All decoders make the same accept/reject decision on malformed inputs | 50,586 (586 hand-built + 50,000 mutants) | **2,081 disagree**: 1,790 published + 291 withheld (private report); GenVM py (both versions), Studio and Rust rc7 (both paths) never accept what the reference rejects | **Fail → client SDKs** |
| C3 | Each reachable candidate confirmed on studionet (≤ 20 tx) | 4 tx, 13 published reads | All 16 published probes behaved as predicted; 1 further probe is part of the private report | **Pass** |
| K1 | GenVM's own decoding corpora: everything the reference accepts is decoded identically by all 8 | 114 + 165 files | py-std corpus 52/52; Rust corpus **81/82** (the 1 is a depth-129 input, RC2); 5 rejected corpus files are withheld (private report) | Met for py; **1 miss for Rust, explained** |
| K2 | GenVM's encoding corpus, materialised with GenVM's own builder: all encoders agree | 35 of 63 files materialise | 35/35 identical | Met |
| P1 | Broken encoder (keys sorted by UTF-16 units) is caught | 93,125 | flagged on 2,013 | Power OK |
| P2 | Broken encoder (negative ints off by one) is caught | 93,125 | flagged on 26,084 | Power OK |
| P3 | Broken decoder (accepts overlong ULEB128) is caught | 50,295 published | flagged on 202 | Power OK |

## C1: generated values (seed 20261204)

Strata (exact counts in `summary.json`): ints at ±2^k±3 for k ≤ 300 (includes ±2^256) 15,000 · random ints ≤ 320 bits 10,000 · strings (ASCII, BMP, astral; 6% with lone surrogates) 14,000 · bytes 6,000 · `[s, s.encode()]` bytes-vs-str pairs 2,000 · Address 3,000 · null/bool 3,000 · empty containers 2,000 · nested arrays 14,000 · nested maps with ordering-hostile keys (U+E000/U+FFFD vs U+10000, prefixes, `""`) 23,000 · SDK call shapes 7,500 · deep chains (depth 1 to 2,000) 500.

| Root cause | Values | Who disagrees | Within one release? | Kind |
|---|---:|---|---|---|
| **RC1** lone surrogate in a string or key | 6,740 | genlayer-js encodes (as U+FFFD); all 4 Python encoders refuse (`UnicodeEncodeError`); Rust cannot hold the value (counted as unrepresentable, not a divergence) | yes (genlayer-js vs genlayer-py, both latest) | **bug candidate (genlayer-js)** |
| ...JS output is valid calldata, value changed to U+FFFD | 6,394 | | | silent data change |
| ...JS output is *invalid* calldata (keys unsorted 323, duplicate 22, both 1) | 346 | every decoder except genlayer-js rejects it | | genlayer-js emits calldata only it can read |
| **RC2** nesting deeper than 128 | 128 | Rust rc7 (`decode` and `decode_obj`) reject (`MaxDepthExceeded`); every Python decoder, JS and Rust v0.2.16 accept | yes (py-std rc7 vs rs rc7) | spec-silent limit, inconsistent across one release |
| **RC3** Python recursion limit on encode | 135 | at depth 500 to 2,000 the Python encoders hit `RecursionError` at different depths (std uses 2–3 frames per level, genlayer-py fewer); JS and Rust encode | partly | implicit, environment-dependent limit |
| unexplained | **0** | | | |

Every decoder produced the same value from the reference bytes for 92,997 of 93,125 values; the other 128 are RC2. `verify.py` re-encoded all 93,125 with its own spec-only encoder: 0 byte mismatches.

## C2: malformed inputs (seed 20261205)

Published subset: 50,295 inputs (523 hand-built + 49,772 mutants). Withheld for private disclosure: 291 (63 hand-built + 228 mutants), counted in [`data/withheld.json`](data/withheld.json).

| Decoder | Accepts input the reference rejects (published subset, of 37,168) |
|---|---:|
| genlayer-js 2.2.0 | **1,762** |
| genlayer-py 0.19.2 | **202** (all overlong ULEB128) |
| genvm-rs v0.2.16 | 6 (depth 1,000: Python decoders hit `RecursionError`; v0.2.16 Rust has no depth limit) |
| genvm-py-std rc7 / v0.2.16, studio-backend, genvm-rs rc7, rs-codec rc7 | 0 |

The 1,790 published disagreements, by the rule the input breaks ([`data/c2_disagreements.csv`](data/c2_disagreements.csv), assigned by [`cdfuzz/specref.py`](cdfuzz/specref.py)): invalid UTF-8 1,431 (+35 in combination) · overlong ULEB128 196 (+5) · unsorted keys 52 (+32) · duplicate keys 40 · depth > 128 34 (+1). Inside the reference group no disagreement was version skew: every one persists when only the newest version of each component is compared.

genlayer-py's decoder rejects duplicate and unsorted keys only through `assert`, so under `python -O` it would accept them. I did not run that.

## C3: studionet (4 transactions, peak 20 requests/minute, 0 non-200)

Contract [`contracts/calldata_echo.py`](contracts/calldata_echo.py) reports what the contract actually received. Calldata went out as exact bytes through genlayer-py 0.19.2's transport. For the genlayer-js probes, the bytes are exactly what genlayer-js 2.2.0's own `encode(makeCalldataObject(...))` returns. Records: [`data/live/run.json`](data/live/run.json) (one probe record withheld, see above).

| Probe | Sent | Node result | Note |
|---|---|---|---|
| R00 controls | `s("a")`, `m({"a":1,"b":2})` | ok | |
| **R01 / W01** | genlayer-js `s("\uD800")`, `put("a\uD800")` | contract received code point **65533**; W01 FINALIZED, `last()` = `97,65533` | RC1 confirmed on chain: a different value than the caller passed, accepted silently |
| R02, R03 / **W03** | genlayer-js maps with keys `\uD800,\uE000` / `\uD800,\uDC00` | rejected: `DecodingError: unordered calldata keys`; W03 FINALIZED with execution ERROR | RC1 invalid branch confirmed |
| R04–R08 / **W02** | overlong header, duplicate key, unsorted keys, `0x0c ff`, trailing byte | all rejected by the runner's decoder; W02 FINALIZED with ERROR (`most significant octet can not be zero`) | genlayer-js decodes W02's on-chain calldata as `put("a")` and W03's as `put({"\uFFFD": 2})` |
| R11 | nesting depth 1,100 | `RecursionError` in the runner's decoder | RC3 on chain |
| R12 | contract returns `[memoryview(b"\x01\x02"), "after"]` | host refused the result (`SystemError: 2: inval`) | the E1 memoryview bug cannot leak malformed bytes here |

**Which std studionet runs.** Every line number in the node's tracebacks (`calldata.py` 238/245/265/269/279/282/286, `_genlayer_runner.py` 68/156/170/180) matches GenVM **v0.2.16** exactly. That is the runner pinned by the `py-genlayer:1jb45aa8…` header that kit contracts use. So in this setup the node-side reference is v0.2.16 Python, and C1/C2 found it identical to rc7 Python on every input except error-message text.

## E1 (exploratory, pre-registered as such): host-language types

| Encoder | Input type | Changes the bytes (of 3,000 values that contain bytes) |
|---|---|---:|
| genlayer-py | `bytearray` or `memoryview` instead of `bytes` | 2,529: encoded as an **array of integers**, not bytes |
| genvm-py-std (both), studio | `memoryview` | 2,528: written **raw, with no type or length header** (`mem.extend(b.tolist())`), so the output is not valid calldata |
| genvm-py-std (both), studio | `bytearray` | 0 |
| genlayer-js | `number` for safe ints, plain object for maps, `Buffer` for bytes | 0 |

So genlayer-py does not round-trip its own output: its decoder returns `memoryview` for bytes, and its encoder turns that into an int array. `encode(decode(encode(b"ab")))` gives `15 89 06 91 06` (`[97, 98]`), not `13 61 62`. This was re-run in a clean venv ([`data/repros.json`](data/repros.json)).

## Findings, with hand-decoded hex (spec: low 3 bits = type, rest = value)

| # | Bytes | Walkthrough | GenVM (py, rs) | genlayer-py | genlayer-js |
|---|---|---|---|---|---|
| F1 | JS `encode("\uD800")` → `1c ef bf bd` | `0x1c` = 3<<3 \| 4: str, length 3; `ef bf bd` = UTF-8 of U+FFFD | (would refuse to encode) | refuses | encodes U+FFFD |
| F2 | JS `encode(Map{"\uD800":1,"\uDC00":2})` → `16 03 efbfbd 09 03 efbfbd 11` | `0x16` = 2<<3 \| 6: map, 2 entries; key len 3 "U+FFFD" → int 1 (`0x09`); key len 3 "U+FFFD" again → int 2 (`0x11`) | reject (duplicate) | reject | accepts its own output |
| F3 | `89 00` | ULEB groups `0x09`, then `0x00` with continuation: value 9 in 2 bytes, the last group is zero, so it is non-minimal. 9 = 1<<3 \| 1: int 1 | reject | **accepts 1** | **accepts 1** |
| F4 | `16 01 61 00 01 61 10` | map of 2: "a" → null, "a" → true | reject | reject (assert) | **accepts {"a": true}** |
| F5 | `0c ff` | str, length 1, byte `ff` is not UTF-8 | reject | reject | **accepts "�"** |
| F6 | 129 nested arrays `0d…0d 05` | `0x0d` = array of 1; `0x05` = empty array | py accepts, **rs rc7 rejects** | accepts | accepts |

The spec text does not say F3 to F6 must be rejected. GenVM's own decoders, and the node, reject F3 to F5. So the two SDKs' decoders are more lenient than the chain. A transaction the chain refused can be shown by a client as a normal call (C3: W02, W03).

## Limitations and strongest counter-argument

- **Strongest counter-argument:** "These are client-side quirks, and consensus is unaffected." That is right for consensus. Every validator runs the same GenVM, and C2 found the node-side decoders (v0.2.16 and rc7 Python, Studio, Rust rc7) in full agreement. So nothing here shows a validator split. What the findings do show is that the SDKs disagree with the chain: one silently changes values (RC1) and both accept bytes the chain rejects (C2). Those are correctness bugs for apps, not for consensus.
- The reference is my choice where the spec is silent. A reader can hold that duplicate keys or overlong ULEB128 are "allowed by the spec". In that case F3 to F5 are spec gaps, not SDK bugs. Either way, the implementations disagree.
- RC3 depends on the environment (CPython's recursion limit and how deep the caller already is). The exact depths will move on another machine.
- Studionet runs an unpublished host on top of the v0.2.16 runner. My reading of R12 comes from the error text, **not** from host source.
- Responsible disclosure: 291 C2 inputs, 5 K1 corpus rows and 1 studionet probe are withheld until the GenLayer team has seen the private report. `verify.py` checks that the published and withheld counts add up to the pre-registered totals.
- Not covered: GenVM's Rust encoding corpus (it needs the `arbitrary` crate's materialisation), `python -O`, browsers other than Node 22, Bradbury/testnet, the EVM-ABI calldata modules.
- Bug in my own harness, found and fixed: CPython's 4,300-digit int→str guard made one 6,000-digit corpus integer look like a Python reject. I lifted the guard in the adapters only and re-ran K1. C1 and C2 inputs stay below 1,000 digits, so they were not affected.

## Overlap with existing kit work

[replicate-genlayer-py](../../research/replicate-genlayer-py/), [replicate-genlayer-js](../../research/replicate-genlayer-js/) and [replicate-genvm](../../research/replicate-genvm/) each ran one project's own test suite (replicate-genvm reports the Rust calldata tests 20/20). None of them put implementations against each other, fuzzed calldata, or tested malformed bytes. One link: replicate-genvm found the studionet runner hash among the rc7 runners. This study's tracebacks show that this runner's calldata and dispatch code is the v0.2.16 code. Verdict: **no duplication**; this work is complementary.

## Reproduce

```bash
cd tools/calldata-difffuzz
python3 reproduce.py           # (published data) regenerate the 100,000 values from the seed and match hashes, analyze, verify.py, pytest, leak scan (offline, ~1 min)
python3 reproduce.py --full    # + fetch pinned sources, clean venv/npm, build Rust adapter, rerun all 15 implementations
                               #   over C1/C2/K1/K2/E1, clean-install repros, then the disclosure split (cdfuzz/redact.py)
work/venv/bin/python -m cdfuzz.live plan   # what the studionet run sends (no network)
work/venv/bin/python -m cdfuzz.live run    # the C3 run (resumable; cap 20 tx, 20 req/min, key role "cdfuzz" in ~/.config/glkit/keys.json)
```

## Verified and not verified

| Claim | Status |
|---|---|
| Every count in this README | **Verified**: `verify.py` recomputes it from the published matrices with its own spec-only codec (23 checks, PASS; 2 more run where the withheld data is present) |
| Reference bytes equal the spec, for all 93,125 encodable values | **Verified** (independent encoder, 0 mismatches) |
| F1 to F5 and E1 reproduce in a clean `pip install genlayer-py==0.19.2` and a clean `npm install genlayer-js@2.2.0` | **Verified** ([`data/repros.json`](data/repros.json)) |
| Node behaviour for the published probes R00 to R12 and W01 to W03 | **Verified on studionet**, 4 December 2026 |
| Studionet runs the v0.2.16 calldata/runner code | **Verified** by matching line numbers. The host version is **not verified** |
| Cause of R12 inside the host | **Not verified** (no host source) |
| No key from `keys.json` in this folder | **Verified** by [`scripts/leak_scan.py`](scripts/leak_scan.py) |

Part of [clarke-validator-kit](../../README.md) · 3books / ForeignRiches Capital, Clarke validator operator.

https://github.com/yoyoblair333-wq/clarke-validator-kit/blob/main/tools/calldata-difffuzz/README.md
