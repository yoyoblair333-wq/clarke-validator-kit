# glevidence: web evidence that outlives the web page, for GenLayer verdicts and their appeals

**When a GenLayer jury decides from a web page, nothing durable says what that page said: every validator fetches it live, the receipt keeps no copy, and by the time of an appeal or an audit the page has moved on. glevidence makes the jury agree on the evidence itself. The leader's fetch is turned into a deterministic snapshot, validators fetch again and vote on its sha256, the verdict stores the hash, the source URL and the fetch time, and the model then judges exactly the agreed snapshot. An off-chain helper takes that snapshot out of the transaction record and files it under its own hash. On studionet, an Open-Meteo reading changed within 19 minutes of a verdict (the live hash no longer matched), and an appeal jury still verified the archived snapshot against the stored hash and re-judged the same bytes: same answer, same input digest, 3 of 3 validators agreeing. A copy with one digit changed was refused in code before any model ran. Across 9 endpoints, validators reproduced the raw-byte hash on 5; with glevidence's canonical snapshot plus digit masking, on 9.**

![Validator agreement on the evidence hash, per endpoint and policy](docs/results.png)

| | Raw bytes | Canonical snapshot | Canonical, digits masked |
|---|---:|---:|---:|
| **Live on studionet, one `capture` transaction per cell** | | | |
| Static pages (5) that reached consensus on the hash | 4 | **5** | **5** |
| Volatile pages (4) that reached consensus on the hash | 1 | 2 | **4** |
| Validator votes to disagree, all 9 endpoints | 12 | 6 | **0** |
| **Appeal replay on studionet** (Open-Meteo, London) | | | |
| Verdict at 18:44 UTC, observation of 18:30 | YES, 3 agree | | |
| Live recheck at 19:02 UTC | live hash differs (`same_snapshot: false`), 3 agree | | |
| Appeal with the archived snapshot, 19:04 UTC | `MATCH`, re-judged YES, upheld, same input digest, 3 agree | | |
| Appeal with the snapshot's temperature 11.4 changed to 21.4 | `HASH_MISMATCH`, `EVIDENCE_REJECTED`, no model call, 3 agree | | |
| **Offline** | | | |
| Tests | 57 passed, `genvm-lint` passes | | |

32 studionet transactions in all (budget 50), every hash in [docs/LIVE_EVIDENCE.md](docs/LIVE_EVIDENCE.md). The verdict's archived evidence is [`evidence/sha256/5ae70d9e….txt`](evidence/sha256/5ae70d9ea9b0568724ec9587ef846fb63fc3fadab5a46917ab5368dd37d4c29c.txt), 435 bytes, IPFS CIDv1 `bafkreic244gz5knqk2dsj3evq7xyi35wh7b7vwvvururpk2tndotpvgctq`.

## Why it matters for appeals and audits

GenLayer settles subjective questions with a jury of validators, and lets the losing side appeal to a larger jury. Both assume the jurors look at the same facts. For a question about a web page they do not:

* **The page changes before the appeal.** This kit's [web-dependencies](../../research/web-dependencies/) probe found 15 of 30 popular endpoints returning different bytes minutes apart, 8 even after every digit was masked. An appeal jury that fetches the page again judges a different page from the first jury. If the page now says something else, the appeal overturns a correct verdict, or upholds a wrong one, for reasons that have nothing to do with either jury's judgement.
* **Nobody can see what the first jury saw.** A studionet receipt keeps each block's output and each validator's vote, but not the web response, not the URL fetched and not a hash of the body ([web-dependencies](../../research/web-dependencies/), section 1). A regulator, an auditor or a party preparing an appeal can read the verdict but cannot reconstruct its evidence.
* **Validators may each have judged different text.** In the usual pattern every validator fetches the page and asks its own model. If the page shifted between the leader's fetch and a validator's, they disagreed about the evidence, not the answer, and the receipt cannot tell the two apart.

glevidence closes all three. The jury first reaches consensus on *what it saw* (the snapshot hash), and only then judges it, so every juror's model reads the same bytes. The hash, URL, time and canonicalisation rules are part of the verdict in contract storage. The bytes are in the transaction record and in a content-addressed archive. An appeal presents the archived bytes, the contract checks them against the stored hash in deterministic code, and the new jury judges the same evidence, whatever the live page says now. An auditor needs no node and no trust in the archive: hash the file, compare with the verdict.

## Quick start

GenVM deploys a contract as one file, so glevidence is pasted in. Put the marker under `from genlayer import *` and run `python build.py`, which writes `contracts/<name>.py` from `src/<name>.py` (glshield's canonicaliser is vendored in `vendor/` and pasted with it):

```python
# @@GLEVIDENCE@@

res = gle_capture_consensus(url, "GET", {"profile": "json", "drop": ["generationtime_ms"]}, "exact")
record = gle_record(res, str(gl.message_raw["datetime"]))     # store this with your verdict
answer = gls_run(question, res["snapshot"], {"answer": ("YES", "NO")}, html=False)   # judge the agreed snapshot
```

and later, in an appeal or an audit:

```python
gle_verify(record, archived_snapshot)    # {"ok": True, "reason": "MATCH", "sha256": ..., "cid": ...}
```

[`src/evidence_court.py`](src/evidence_court.py) (EvidenceCourt) is the whole pattern as a contract:

| Method | What it does |
|---|---|
| `capture(url, method, profile, level)` | evidence only: consensus on the snapshot hash, record stored, snapshot returned |
| `judge(question, url, method, profile, level)` | capture, then a glshield-guarded YES/NO on the agreed snapshot; a failed fetch is stored as `UNKNOWN`, never as an answer |
| `appeal(verdict_id, snapshot)` | checks the presented snapshot against the stored hash (no web, no model); if it matches, a new jury answers the same question on it; records `upheld` |
| `recheck(entry_id)` | fetches the source again now and records whether the live page still matches the evidence |
| `verify_archive(entry_id, archive_url)` | fetches an archived copy (for example from `raw.githubusercontent.com`) and records whether it matches |
| `check(entry_id, snapshot)`, `canonical(body, content_type, profile)` | free views: verify a copy; preview the snapshot a body would give |

Archive and verify off chain (no funded key: reads use a throw-away in-memory address):

```bash
python tools/archive.py archive <tx_hash> <contract>      # snapshot from the tx record, checked against get(id), filed by hash
python tools/archive.py verify evidence/sha256/<sha256>.txt <sha256>
python tools/archive.py verify https://raw.githubusercontent.com/.../<sha256>.txt <sha256>
python tools/archive.py cid <file>                        # sha256, IPFS CIDv1, git blob id
```

## How it works

| # | Step | Where | Deterministic |
|---|---|---|---|
| 1 | Leader fetches the URL (GET, or the renderer) | `gle_fetch` | no |
| 2 | Canonical snapshot from the bytes: **json** parsed and re-serialised with sorted keys and numbers kept as the literal the server sent (`1.10` stays `1.10`), optional `drop` keys and `keep` paths; **html** reduced to visible text with glshield (scripts, styles, `head`, comments and hidden elements dropped); **text** NFKC, invisible characters removed, LF line ends, spaces collapsed; **raw** the bytes unchanged; **auto** picks one; optional `strip` regexes; cut at 64 KiB on a character boundary and flagged | `gle_canonical` | yes |
| 3 | sha256 of the snapshot, the same digest as an IPFS CIDv1 (raw codec), and the **agreement view**: the snapshot itself (`exact`) or with every run of digits masked (`digits`) | `gle_build` | yes |
| 4 | The leader returns the record **and the snapshot** | `gle_capture` | |
| 5 | Each validator first checks the leader's result is honest (its snapshot hashes to its claimed sha256, CID, size and view; its profile id matches its profile), then fetches and canonicalises itself, and agrees only on the same URL, method, profile, status and view | `gle_consistent`, `gle_agree` | yes |
| 6 | The contract stores the record: URL, method, profile and profile id, HTTP status, format, size, truncated flag, sha256, CID, view hash, level, transaction time | `gle_record` | yes |
| 7 | The model judges the leader's agreed snapshot, so every juror reads identical input. glshield's input digest equals the snapshot's sha256 prefix whenever glshield removes nothing, which shows it | `gls_run` | no |
| 8 | Off chain: the snapshot is read from the transaction's returned value, checked against the record in contract storage, and written to `evidence/sha256/<sha256>.txt` with a manifest (record, tx, contract, CID, git blob id, public addresses) | `tools/archive.py` | yes |
| 9 | Appeal or audit: `gle_verify(record, bytes)` compares size, sha256 and CID | `gle_verify` | yes |

**Design choices that matter.**

* **The helper never re-fetches.** A second fetch of a volatile page archives a different page. The snapshot comes from the transaction record, the only copy the jury agreed on, and is accepted only if it matches the hash in contract storage.
* **A failed fetch is not evidence.** A 403, 429 or connection error is recorded with its status and no hash; validators agree on the status, and `judge` stores `UNKNOWN`. The web-dependencies probe saw validators agree unanimously on every one of six failing endpoints, which is how a refusal becomes a confident wrong verdict.
* **`digits` is a weaker guarantee, and the record says so.** Validators then agree that the leader's snapshot matches theirs up to numbers; the numbers in the stored snapshot are the leader's. For evidence whose numbers decide the verdict, use a profile that removes the volatile field by name (`drop`), as the Open-Meteo verdict does: it reached consensus with the temperature digits fully checked.
* **A lying leader is caught in code.** Validators recompute the leader's hashes from the leader's own snapshot before comparing views, so a leader cannot pair a real hash with doctored text or the reverse (`test_lying_leader_is_rejected`).

## Where the snapshot can live: what is actually reachable

| Place | Key-free write | Readable from GenVM on studionet | Content-addressed | Used here |
|---|---|---|---|---|
| The transaction record (leader's returned value) | yes, it is the transaction | yes, through the node API | via the stored hash | **yes, the source of truth for the helper** |
| A public GitHub repository (`evidence/sha256/…`) | yes, an ordinary commit | yes: `raw.githubusercontent.com` agreed byte for byte in this run (5 of 5) and in the web-dependencies probe | by sha256 in the path, and git's own blob id | **yes, files are written here; they become public when this folder is pushed** |
| IPFS public gateways (ipfs.io, dweb.link, w3s.link) | no: gateways retrieve, they do not store | no: ipfs.io and w3s.link answered 429 to every studionet fetch in the web-dependencies probe | yes (CIDv1 recorded) | CID recorded so the file can be pinned on any IPFS node; no gateway is relied on |
| Contract storage | yes | yes | n/a | only the record; snapshots up to 64 KiB would be costly to store per verdict |

The IPFS project describes its public gateways as best-effort, "not intended to be part of your critical path or production infrastructure", and says the ipfs.io gateway "is not a data storage host" ([docs.ipfs.tech, Public IPFS Utilities](https://docs.ipfs.tech/concepts/public-utilities/)). From the machine that built this kit, every IPFS gateway tried (ipfs.io, dweb.link, w3s.link, gateway.pinata.cloud, trustless-gateway.link) was refused by the egress proxy, while `raw.githubusercontent.com` and `api.github.com` answered 200. So the archive is a GitHub commit, with the CID alongside for anyone who runs an IPFS node: `ipfs add --cid-version=1` on the archived file gives the recorded CID, because snapshots are capped well under IPFS's 256 KiB block size and the CIDv1 of a single raw block is the sha256 of its bytes (checked against the published CID of `hello world`, `bafkreifzjut3te2nhyekklss27nh3k72ysco7y32koao5eei66wof36n5e`).

## How this differs from existing kit work

| Closest item | What it does | What glevidence adds |
|---|---|---|
| [glshield](../glshield/) | Cleans a page before the model reads it and fences it; validators agree on a 16-hex digest of the sanitised input | glshield's digest is a consistency check inside one transaction and is thrown away; nothing keeps the text. glevidence makes the evidence a first-class, stored, archived and re-verifiable object, adds non-HTML canonicalisation (JSON with verbatim numbers, `drop`/`keep`, raw), separates "agree on evidence" from "judge it", and adds the appeal and recheck paths. It reuses glshield's HTML-to-text and Unicode code unchanged (vendored, byte-identical, checked by a test) |
| [research/web-dependencies](../../research/web-dependencies/) | Measures which sites contracts read and how they behave; recommends "cache what was agreed" and "record a hash of the body" | That study diagnoses; this builds the fix it recommends, as a library and contract, and measures it: canonical snapshots plus masking took hash agreement from 5 to 9 of 9 endpoints, and an appeal survived a page change |
| [tools/ai-audit-trail](../../tools/ai-audit-trail/) (sibling build) | Turns any finished transaction into a regulator-ready decision record from what the receipt holds; lists the URLs a contract's source declares | It works after the fact and can only report what the receipt has; for web reads that is the declared URLs, not the page. glevidence works at decision time, inside the contract, so the jury commits to the evidence by consensus and the receipt then carries it. The two compose: an audit record of an EvidenceCourt transaction includes the evidence hash and snapshot in its leader output |
| [glfx](../glfx/), [gledgar](../gledgar/), [glevm](../glevm/), [glsat](../glsat/) | Consensus-safe reads of one specific source each | Source-agnostic, and about keeping the evidence rather than reading a particular value |

## Results

### 1. Hash agreement across validators

Nine endpoints, five static (content fixed by id or version) and four volatile (content that changes by design), each captured once per policy on 4 December 2026 between 18:45 and 19:12 UTC. A cell reached consensus when the transaction was decided `MAJORITY_AGREE`; votes are the final round's as the receipt lists them.

| Endpoint | Raw bytes | Canonical | Canonical, digits masked | What differed |
|---|---|---|---|---|
| raw.githubusercontent.com (genvm README) | agree | agree | agree | |
| earthquake.usgs.gov (one event) | agree | agree | agree | snapshot cut at 64 KiB |
| api.osv.dev (one advisory) | **split** (2 agree, 3 disagree) | agree | agree | raw bytes differ between fetches; the parsed JSON does not |
| arxiv.org (one abstract) | agree | agree | agree | |
| docs.genlayer.com | agree | agree | agree | raw cut at 64 KiB |
| github.com (organisation page) | **split** (3 disagree) | agree (4 agree) | agree | markup differs per request (most likely tokens in `head` and scripts, which the canonical text drops); visible text equal |
| api.open-meteo.com (current weather) | **split** | **split** | agree | `generationtime_ms` differs per response |
| eth.blockscout.com (latest blocks) | agree | agree | agree | validators fetched within seconds of the leader |
| cloudflare.com/cdn-cgi/trace | **split** | **split** | agree | the `ts=` timestamp |
| **Consensus reached** | **5 of 9** | **7 of 9** | **9 of 9** | |

Canonicalisation on its own fixed two splits (OSV's byte-level differences, GitHub's per-request markup); digit masking fixed the two left, both timestamps. The same Open-Meteo URL with the targeted profile `{"profile": "json", "drop": ["generationtime_ms"]}` and `exact` comparison reached consensus in both transactions that used it (the verdict and the recheck), which is the better choice when, as here, the digits are the evidence.

### 2. Appeal replay after the page changed

| Time (UTC) | Transaction | What happened |
|---|---|---|
| 18:44:04 | `judge` | 3 validators agree on snapshot `5ae70d9e…` (Open-Meteo's 18:30 observation for London, 11.4 °C) and on the verdict YES to "Does this weather report say the current temperature is above 0 degrees Celsius?" |
| 19:02 | archive | `tools/archive.py` reads the snapshot from the judge transaction, checks it against `get(1)` in contract storage, writes `evidence/sha256/5ae70d9e….txt` (435 bytes) and its manifest |
| 19:02:50 | `recheck` | 3 validators agree the live page now hashes to `4c95bab4…`, not `5ae70d9e…`: `same_snapshot: false` |
| 19:04:45 | `appeal` with the archived file | contract: `MATCH`; a new jury answers YES on the same bytes; `upheld: true`, `same_digest: true` (the appeal jury's model input equals the first jury's) |
| 19:06:18 | `appeal` with 11.4 changed to 21.4 | contract: `HASH_MISMATCH`, `EVIDENCE_REJECTED`; decided in deterministic code, no model call |

Running `tools/archive.py archive` again later, from a fresh process with a throw-away address, rebuilt byte-identical evidence and manifest files from the chain alone.

The weather did not change the answer here, which keeps the demonstration honest: the point is that the appeal judged the 18:30 evidence even though the live page had moved on, and that a doctored copy could not be substituted.

### 3. Offline

`python -m pytest`: 57 tests. Library (39): CID against the published `hello world` vector, CID structure, git blob id against `git hash-object`, profile validation, JSON canonicalisation (key order, whitespace, verbatim numbers, `drop`/`keep`, NaN refused), HTML visible text, text normalisation, `strip`, truncation, determinism across three `PYTHONHASHSEED` values in fresh interpreters, the digits view, agreement and disagreement, a lying leader in seven ways, failed fetches, verification, and the vendored glshield matching its sibling byte for byte. Contract (11, gltest direct mode with the real GenVM v0.2.16 SDK, web and model mocked): build current and `genvm-lint` clean, capture and validator replay, canonical agreement where raw splits, the appeal after the page changes, tampered evidence refused without a model, failed fetch as `UNKNOWN`, archive verification, views, bad arguments. Archive helper (7): receipt parsing, content-addressed writing, refusal when the snapshot does not match the chain, raw snapshots, CLI.

## Limits

* **Studionet only, one evening, one capture per cell.** Studionet's validators run in one Studio backend and fetch within seconds of each other from what appears to be one network location ([web-dependencies](../../research/web-dependencies/), section 5). Validators on separate machines and further apart in time will disagree more on volatile pages, not less. Most transactions had 3 voting validators.
* **The snapshot is the leader's.** Validators attest that it matches what they fetched (exactly, or up to digits); they do not co-sign it. Under `digits` the stored numbers are the leader's alone.
* **A canonical snapshot is not the page.** HTML becomes visible text, JSON loses formatting and dropped keys, everything is cut at 64 KiB (three of nine raw captures and the earthquake event's canonical captures were cut; a cut JSON snapshot is no longer valid JSON). Use `raw` when the exact bytes matter, `keep` to select what the verdict depends on. `auto` treats Markdown that contains HTML tags as HTML (the genvm README did); name the profile when that matters.
* **The archive is not yet public.** The evidence files are written to `evidence/` in this folder; they are reachable at `raw.githubusercontent.com` only once the folder is pushed. `verify_archive` against such a URL is tested offline with a mocked fetch, not live.
* **IPFS is addressed, not pinned.** The CID is recorded and reproducible, but no IPFS node holds the file unless someone pins it. Public gateways were rate-limited from studionet and unreachable from the build machine.
* **The transaction record is the durable copy only as long as the network keeps it.** Studionet can be reset; that is why the helper archives.
* **The recheck and appeal steps were logged after the fact.** Two commands of the live script ran at once and one overwrote the other's log; the three steps were recovered from the decided transactions on chain (marked in `docs/live/run.json`), and the script now merges its log on every save.

## Reproduce

```bash
cd integrations/glevidence
pip install -r requirements-dev.txt
python build.py --check && genvm-lint check contracts/evidence_court.py
python -m pytest                                  # 57 tests, offline
# live, studionet (genlayer-py >= 0.19; throw-away keys in ~/.config/glkit/keys.json, never printed)
python scripts/live_run.py judge                  # deploy + the verdict
python scripts/live_run.py bench 3                # 27 captures, 3 senders, paced
python scripts/live_run.py appeal                 # >= 15 minutes later: archive, recheck, two appeals
python tools/report.py && python tools/chart.py   # docs/LIVE_EVIDENCE.md, docs/live/summary.json, docs/results.png
```

## Files

| Path | What |
|---|---|
| [`glevidence.py`](glevidence.py) | the library (standard library only, plus vendored glshield) |
| [`vendor/glshield.py`](vendor/glshield.py) | byte-identical copy of [glshield](../glshield/glshield.py) |
| [`gle.py`](gle.py) | offline import of both, for tools and tests |
| [`src/evidence_court.py`](src/evidence_court.py), [`contracts/evidence_court.py`](contracts/evidence_court.py) | example contract, source and built |
| [`tools/archive.py`](tools/archive.py) | archive and verify helper |
| [`scripts/live_run.py`](scripts/live_run.py) | the studionet evaluation |
| [`tools/report.py`](tools/report.py), [`tools/chart.py`](tools/chart.py) | live record to evidence page and chart |
| [`evidence/`](evidence/) | archived snapshots by sha256, with manifests |
| [`docs/LIVE_EVIDENCE.md`](docs/LIVE_EVIDENCE.md), [`docs/live/`](docs/live/) | every transaction, vote and returned record |

Part of [clarke-validator-kit](../../README.md) · 3books / ForeignRiches Capital.
