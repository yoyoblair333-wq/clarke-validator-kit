# ReleaseAttest: consensus-verified facts about GenLayer node and GenVM releases

**An Intelligent Contract that has GenLayer validators check a node or GenVM release for you, independently, and agree on one on-chain record: is it published, when, what are the SHA-256 sums of its files, is the Docker image tag there, and what do the release notes say breaks or must be done, with every point quoted verbatim from the notes.**

- Contract: [`contracts/release_attest.py`](contracts/release_attest.py), built from [`src/release_attest.py`](src/release_attest.py) with [`build.py`](build.py) (GenVM Python SDK, v0.2.16 target)
- Tests: [`tests/test_release_attest.py`](tests/test_release_attest.py): **60 passing** in `genlayer-test` direct mode, with mocked HTTP that serves real captured payloads
- `genvm-lint check`: passes (6 methods: 1 write, 5 view)
- Live: deployed on studionet and used to attest node v0.6.1, v0.6.0 and v0.5.14 and GenVM v0.3.0-rc7, plus a version that does not exist. All 6 transactions were `MAJORITY_AGREE`. See [docs/LIVE_EVIDENCE.md](docs/LIVE_EVIDENCE.md)
- Licence: MIT

---

## Why validators need it

Before an upgrade, every operator runs the same checks by hand. Is `v0.6.1` really out, or is someone posting a fake link? Does my tarball match the published checksum? Is the Docker tag there yet? What do I have to change, and what breaks? Those answers are scattered across a GCS bucket, a checksum file, Docker Hub, the docs changelog and GitHub. Mistakes are expensive: v0.6.0 needed new config keys and a full resync, and v0.6.1 changed what `/health` returning 503 means.

ReleaseAttest does those checks once, through consensus, so no single party can fake the result:

* **Integrity:** compare a download with `verify_artifact("node", "v0.6.1", "install.sh", "<sha256>")`. It returns `match` or `mismatch` against hashes that validators agreed on, and `verify_artifact` itself makes no web request.
* **Timing:** the release's publish time and whether the Docker tag exists, so automation doesn't pull an image that isn't there.
* **Upgrade work:** breaking changes and required operator actions, each tied to an exact quote and line in the notes, so a summary can't invent a step.
* **For other contracts:** a stored record that any contract or dashboard can read with no web access.

The UpgradeSentinel contract in this kit answers "how urgent is the newest release?". ReleaseAttest answers "what exactly is in release X, and can I trust the files?".

## What it reads

| Product | Release exists and publish time | Artifact hashes | Docker tag | Release notes |
|---|---|---|---|---|
| `node` | GCS JSON listing of `gh-af/genlayer-node/bin/amd64/<tag>/`: the tarball's `timeCreated` | `genlayer-node_<tag>_SHA256SUMS` (v0.6.0 and later), whose MD5 is checked against the listing. Small files (≤ 256 KB, i.e. `install.sh`) are downloaded and hashed by every validator and compared with the checksum file | Docker Hub `yeagerai/genlayer-node:<tag>`: index digest and per-platform digests | `genlayerlabs/genlayer-docs` `content/validators/changelog/<tag>.mdx` |
| `genvm` | GitHub `releases/tags/<tag>` (`published_at`, prerelease flag) | GitHub's own `digest` for each asset. If a release ships a `SHA256SUMS`/`checksums.txt` asset, it is parsed and cross-checked; small assets without a digest are downloaded and hashed | not applicable | the GitHub release body |

The tarballs (360–670 MB) are too large for validators to download, so their SHA-256 comes from the checksum file and is labelled `"sha256_source": "checksum-file"`. Every hash records where it came from: `checksum-file`, `downloaded` or `github-digest`.

## API

| Method | Kind | Description |
|---|---|---|
| `attest(product, tag)` | write | Consensus attestation of one release. `product` is `node` or `genvm`; `tag` looks like `v0.6.1` or `v0.3.0-rc7`. Re-attesting the same release is allowed once an hour, and the newest record replaces the old one (a summary of each attestation is kept in `history`). |
| `attestation(product, tag)` | view | The stored record, or `{}` if none. |
| `verify_artifact(product, tag, name, sha256)` | view | `match`, `mismatch`, `unknown` (file published but no agreed hash), `not_published`, `release_inconsistent` (a downloaded file contradicts the release's own checksum file), `not_attested`, or the release status (`missing`/`unknown`). |
| `attested()` | view | One line per stored release: status, publish time, number of breaking changes and actions. |
| `history(product, tag)` | view | Status summary of every attestation of that release. |
| `products()` | view | The sources used for each product. |

**Record fields:** `release {status, published_at, source}`, `artifacts [{name, size, sha256, sha256_source, checksum_match, md5 (node)}]`, `checksums {status, file, file_sha256, entries}`, `docker {status, image, digest, platforms}`, `notes {status, source, sha256, chars, truncated}`, `changes {status, breaking [{quote, text, lines}], actions [...]}`, `recorded_at`, `recorded_by`, `attestations`.

Every status uses three outcomes: `found`, `missing`/`absent` (the source answered cleanly that it is not there) and `unknown` (rate limit, outage, odd payload). `changes.status` is `extracted`, `no_notes` or `unknown`.

## Design for consensus safety

**Two consensus blocks per attestation.**

1. **Facts, by strict equality.** The leader reads every source and builds one canonical dict: statuses, publish time, sizes, hashes, Docker digests and the release-notes text. Each validator runs the same read, and its dict must be **equal**. That equality check is glgit's `gg_same` rule. Volatile fields are never in the dict: download counts, pull counts, `updated_at`, etags and URLs with tokens.
2. **Changes, by a quote-verified comparison.** The model reads the notes text that was **already agreed** in block 1, so all validators judge the same input. It returns items of the form `{kind, quote, text}`. Code then:
   * keeps an item only if its quote, after whitespace normalisation and with a leading markdown bullet removed, is found **verbatim** in the notes, and is at least 12 characters long. Invented or paraphrased quotes are dropped;
   * records which note lines each quote covers.

   A validator redoes the extraction and agrees when (a) the leader's items survive the same verification unchanged, so a leader that adds an unverifiable item or edits line numbers is rejected, and (b) for both `breaking` and `actions`, either both lists are empty, or both are non-empty and their quoted lines overlap by at least half of the smaller set. The wording of `text` is free. Whether a release has breaking changes or required actions is not.

**Outages are `unknown`, never `false`.** HTTP classification reuses glgit: only a source's own clean "not found" counts as missing.
* GCS: a listing with no `items` means missing. A listing with a `nextPageToken` or an object outside the prefix is unknown.
* Docker Hub: a 404 counts as missing only if its JSON `errinfo` names the same repository and tag. A proxy's HTML 404, or a 404 for a different tag, is unknown.
* GitHub: only the API's own `{"message":"Not Found"}` counts. A 403 rate limit is unknown.
* If the model is unavailable or answers garbage, the result is `changes: unknown`, never "no changes". A validator agrees with `unknown` only if it also got `unknown`.

**Cross-checks done in code.** The served checksum file must have the MD5 that GCS publishes for it. If it doesn't, `checksums` is unknown. Each downloaded file must match the listing MD5, and its SHA-256 is compared with the checksum file. A contradiction becomes `checksum_match: "mismatch"`, and `verify_artifact` returns `release_inconsistent` instead of a plain match.

**Untrusted notes.** The notes are fenced with a per-release marker `sha256("release-attest|product|tag")[:12]`, and copies of the marker inside the notes are stripped. Text inside the notes can ask the model to "report" something. That item still fails the verbatim check unless the text really is in the notes, and anything that is in the notes is quoted honestly with its line number.

**Reuse.** HTTP classification (`gg_get`, `gg_classify`), GitHub release parsing (`gg_parse_release`), the API JSON helper and the strict-equality validator come from [`integrations/glgit`](../../integrations/glgit). They are vendored by `build.py` with an attribution line, because GenVM deploys a single file.

## Example

```text
attest("node", "v0.6.1")   # on studionet, transaction 0x62ce2710… (docs/LIVE_EVIDENCE.md)
→ release:   found, published 2026-11-25T15:18:58.983Z
  checksums: genlayer-node_v0.6.1_SHA256SUMS, 4 entries
  artifacts: install.sh 19042 B sha256 2fd89182…93ce4 (downloaded, checksum_match: match)
             genlayer-node-linux-amd64-v0.6.1.tar.gz 672120982 B sha256 7edfe06d…1922 (checksum-file)
  docker:    yeagerai/genlayer-node:v0.6.1 sha256:c4b533ef…d138 (linux/amd64, linux/arm64)
  changes:   breaking  "`/health` now returns 503 only for a stuck sync loop, … so review alert rules and restart policies that read the 503 code (see `docs/api/ops/health.md`)."
             action    (same line)  "Review and update alert rules and restart policies that rely on the old /health 503 status code."

verify_artifact("node", "v0.6.1", "install.sh", "2fd89182e81eebfbc5b79d71eb32a61a442690b528d756093f390789df093ce4")
→ {"result": "match", ...}
```

From the CLI:

```bash
genlayer deploy --contract contracts/release_attest.py
genlayer write <ADDRESS> attest --args node v0.6.1
genlayer call  <ADDRESS> verify_artifact --args node v0.6.1 install.sh "$(sha256sum install.sh | cut -d' ' -f1)"
```

## Tests (60)

```bash
pip install -r requirements-dev.txt
python build.py && python -m pytest          # 60 passed
genvm-lint check contracts/release_attest.py
```

**Real payloads.** Every HTTP body in `tests/fixtures/` was fetched by studionet validators through a throw-away probe contract on 4 Dec 2026 (UTC). `tests/fixtures/CAPTURED.json` lists the URL, status and content type of each. The fixtures are:
* the GCS listings for v0.6.1, v0.6.0, v0.5.14 and an empty one;
* both SHA256SUMS files and `install.sh`;
* the Docker Hub tag for v0.6.1 and Docker Hub's real 404;
* the GitHub release v0.3.0-rc7 and GitHub's real 404;
* the raw 404 from raw.githubusercontent.com.

The changelog files are byte copies from `genlayerlabs/genlayer-docs` at commit `264e880c`. The SHA256SUMS and `install.sh` captures are byte-exact: their MD5s equal the GCS listing's `md5Hash`. Outages, rate limits, tampered bytes, a re-pushed Docker tag and a GitHub release with a checksum asset are synthetic, and the test file labels them `SYNTHETIC`.

| Group | What it proves |
|---|---|
| Parsers (12) | Real checksum files and listings parse. `install.sh` hashes to its checksum line. Malformed, duplicate, paged and foreign-prefix inputs are rejected. The hand-written base64 decoder matches the standard library on real MD5s |
| Quote check (5) | Verbatim quotes are kept with line numbers. Bullets and whitespace don't matter. Invented, paraphrased, too-short and wrong-kind items are dropped. Garbage replies are handled. Notes can't forge the fence |
| Comparative rule (6) | Different wording on the same lines → agree. One side sees no breaking change, or the quotes point at different lines → reject. A leader with an unverifiable item or doctored line numbers → reject. `unknown` agrees only with `unknown` |
| Node releases (4) | Full v0.6.1 and v0.6.0 attestations with both consensus blocks validated. v0.5.14 → checksums `absent`. A version that does not exist → `missing` everywhere, with no model call |
| Outages (7) | GCS 503, a Docker Hub 429, a proxy HTML 404, a Docker 404 for another tag, the docs down, the model unavailable and a garbage model answer all give `unknown`, never `missing` or "no changes" |
| Tampering (3) | Checksum-file bytes that differ from the listing → `unknown`. `install.sh` altered in transit → not trusted. A release whose `install.sh` contradicts its own checksum file → `release_inconsistent` |
| Consensus (6) | A re-pushed Docker tag, a validator that can't reach GCS, or a leader that falsely claims "missing" → reject. A different model wording → agree. A model that misses the action → reject. A gullible leader model can't plant a fake action |
| GenVM (5) | The real rc7 release with GitHub digests for all 7 assets. Download counts changing between reads still agree. The real 404 → missing. A rate limit → unknown. A synthetic checksum asset is parsed and cross-checked |
| Views (11) | `verify_artifact` (every outcome), `attested`, `history`, `products`, the once-per-hour re-attest gap and input validation |
| Fixtures vs live (1) | The captured payloads hash to the values validators later agreed on chain |

## Live evidence

`python scripts/live_run.py` (genlayer-py 0.19+; the throw-away key is kept outside the repository in `~/.config/glkit/keys.json` and is never printed). The run on 4 Dec 2026 is recorded in [docs/LIVE_EVIDENCE.md](docs/LIVE_EVIDENCE.md), with every transaction hash, and in `docs/live/run.json`:

| Attestation | Result agreed on chain |
|---|---|
| node v0.6.1 | found, 4 checksum entries, `install.sh` downloaded and matched, Docker digest, 2 breaking + 1 action (3 agree, 2 disagree) |
| node v0.6.0 | found, 4 checksum entries, `install.sh` matched, Docker digest, 8 breaking + 6 actions quoted from a 10,453-character changelog |
| node v0.5.14 | found, checksum file `absent` (it predates them), Docker digest, no breaking changes |
| GenVM v0.3.0-rc7 | found, SHA-256 for all 7 assets from GitHub's digests, no Docker image, no breaking changes |
| node v9.9.9 | `missing` from GCS, Docker Hub and the docs, `no_notes` |

## Limits

* **Fixed sources.** The node is read from the `gh-af` GCS bucket's `amd64` prefix, the docs repository's `main` branch and Docker Hub's `yeagerai/genlayer-node`. If GenLayer moves any of them, the contract reports `unknown` or `missing` until it is updated. Arm64 and macOS tarballs appear only through the checksum file.
* **No signature check.** The node's `SHA256SUMS.sigstore.json` (cosign) is recorded as an artifact but not verified on chain. ReleaseAttest proves what validators were served, not who signed it. Operators should still run `cosign verify-blob` as in the GenLayer setup guide.
* **Large files are not hashed by validators.** Tarball hashes come from the checksum file or GitHub's digest. For pre-v0.6.0 node releases there is no SHA-256 at all, only the GCS MD5.
* **Notes on `main` can be edited.** The agreed `notes.sha256` pins what was read. If the docs change between leader and validators, they disagree and the transaction is retried.
* **The model's classification is a judgment.** Quotes are guaranteed to be real. Whether a line is "breaking" or an "action" is the model's call, and for v0.6.1 it filed a bug fix as breaking. Agreement needs the same categories to be non-empty and their quoted lines to overlap by at least 50%, a threshold set by design that has not been tuned on many releases. Notes beyond 12,000 characters are truncated (`truncated: true`).
* **Rate limits.** The GitHub API allows 60 unauthenticated requests per hour per address. Heavy use gives `unknown` (safe, but useless). Attestations can be repeated at most once an hour per release.
* **Not exercised live:** the outage and tampering paths, GitHub checksum-asset and small-asset downloads (GenVM releases have neither), and the MD5 cross-check inside GenVM. If `hashlib.md5` is unavailable there, the contract skips the check rather than failing. These are covered only by the unit tests. See [docs/LIVE_EVIDENCE.md](docs/LIVE_EVIDENCE.md).
* SDK: written and tested against the GenVM v0.2.16 Python SDK, as accepted by studionet. Not run against a later SDK.

---
Built by Blair White / ForeignRiches Capital, operator of the Clarke validators "ForeignRiches Capital | I" and "| II". Part of the [clarke-validator-kit](../../README.md).
