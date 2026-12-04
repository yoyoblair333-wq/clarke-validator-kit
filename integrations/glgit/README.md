# glgit: consensus-safe GitHub facts for GenLayer Intelligent Contracts

A small, dependency-free library that lets any Intelligent Contract ask GitHub five questions
through public, unauthenticated endpoints, and get an answer validators agree on **exactly**:

```python
commit_exists("octocat", "Hello-World", "7fd1a60b01f91b314f59955a4e4d4e80d8edf11d")   # {"found": True}
file_hash("octocat", "Hello-World", "7fd1a60b…", "README")
# {"found": True, "size": 13, "sha256": "03ba204e…", "git_blob_sha1": "980a0d5f…"}
pr_merged("octocat", "Hello-World", 6)
# {"found": True, "merged": True, "merged_at": "2012-03-06T23:06:50Z", "merge_commit_sha": "ca63dc8d…"}
release_by_tag("genlayerlabs", "genvm", "v0.3.0-rc7")
# {"found": True, "tag": "v0.3.0-rc7", "published_at": "2026-06-19T12:26:42Z", "prerelease": False}
latest_release("genlayerlabs", "genvm")          # same shape
```

It ships with an example contract, **RepoFacts**, that records these facts on chain so other
contracts (bounties paid on merge, escrow released on a tagged release, audits pinned to a file
hash) can read them without touching the web.

Status: `genvm-lint check` passes (lint and validation, RepoFacts: 7 methods). Tests: **102 passed**
(GenVM v0.2.16 SDK, genlayer-test 0.29.2). Deployed and exercised on studionet:
[docs/LIVE_EVIDENCE.md](docs/LIVE_EVIDENCE.md).

## Why this source is hard to agree on

| Problem | What glgit does |
|---|---|
| The unauthenticated API allows **60 requests an hour per IP address**, and validators may share addresses. A limited validator gets `403`, which looks a lot like "no" | **Three outcomes, never two.** Every answer is classified `ok`, `missing`, `limited` or `error`. Only GitHub's own clean 404 means "does not exist". A rate limit, a 5xx, a redirect, a proxy's HTML 404 or an oversized body means **unknown**, returned as `{}`. A rate-limited validator can never vote "this commit does not exist" |
| The budget is small | One API request per fact. File bytes come from `raw.githubusercontent.com`, which is not on the API budget. Commit existence falls back to `github.com/<repo>/commit/<sha>.patch` when the API is limited. RepoFacts stores each permanent fact once, so it is fetched once |
| API responses are full of values that change: counters, titles, `updated_at`, download counts, URLs | The agreed result holds **only fields that cannot change**: a full commit id, the bytes at a pinned commit, a merged pull request's merge time and merge commit, a release's tag and publish time |
| An open pull request's `merge_commit_sha` is a test merge that GitHub recomputes | For an unmerged pull request that field is blanked. Two validators reading a few seconds apart get the same dict |
| Short commit ids can become ambiguous as a repository grows; branch names move | Only the full 40-character commit id is accepted. Files are read at a commit, never at a branch |
| Two validators may take different routes (API or fallback) | `commit_exists` returns just `{"found": bool}`, which both routes can establish, so the route is not part of the result |
| A leader could claim "not found" or "unknown" to block something | Validators repeat the read. One that finds the commit disagrees with "not found"; one that gets an answer disagrees with `{}` |
| A response for the wrong object | The commit id, pull request number, base repository and tag in the response must match what was asked. Otherwise the answer is unknown |

The consensus rule is strict equality: the leader produces a small canonical dict, each validator
runs the same read and agrees only if its own dict is **equal**.

## Use it

GenVM contracts deploy as one file, so the library is inlined. Put `# @@GLGIT@@` in your contract
under `from genlayer import *` and `import hashlib, json, re`, then run `python build.py`
(it writes `contracts/<name>.py` from `src/<name>.py`).

```python
@gl.public.write
def claim_bounty(self, bounty_id: int) -> None:
    b = self.bounties[bounty_id]
    pr = pr_merged(b.owner, b.repo, b.pr_number)
    if not pr:
        raise gl.vm.UserError("[EXPECTED] GitHub gave no usable answer; try again later")
    if not (pr["found"] and pr["merged"]):
        raise gl.vm.UserError("[EXPECTED] that pull request is not merged")
    ...pay out, record pr["merge_commit_sha"]...
```

Always handle all three outcomes: a dict with `found: True`, a dict with `found: False`, and `{}`.

### API

| Function | Result when found | Endpoint used |
|---|---|---|
| `commit_exists(owner, repo, sha)` | `{"found": True}` | `api.github.com/repos/…/git/commits/<sha>`, then `github.com/…/commit/<sha>.patch` if the API is limited or failing |
| `file_hash(owner, repo, sha, path)` | `{"found": True, "size", "sha256", "git_blob_sha1"}` | `raw.githubusercontent.com/<owner>/<repo>/<sha>/<path>` |
| `pr_merged(owner, repo, number)` | `{"found": True, "merged", "merged_at", "merge_commit_sha"}` | `api.github.com/repos/…/pulls/<number>` |
| `release_by_tag(owner, repo, tag)` | `{"found": True, "tag", "published_at", "prerelease"}` | `api.github.com/repos/…/releases/tags/<tag>` |
| `latest_release(owner, repo)` | same as above | `api.github.com/repos/…/releases/latest` |

* Every function returns `{"found": False}` when GitHub cleanly says the thing does not exist
  (or is not public), and `{}` when the answer is unknown.
* `owner` and `repo` are case-insensitive and lower-cased. `sha` is the full 40-hex commit id.
* `git_blob_sha1` is the id git itself gives the file (`git rev-parse <sha>:<path>`), so the
  on-chain value can be checked against any clone. `sha256` is over the same raw bytes.
* `path` is a plain relative path (letters, digits, `. _ + @ -` and `/`); files up to 1 MB.
* `latest_release` is the one value here that moves. If a release is published while validators
  are reading, they disagree and the transaction is retried. Store it with the time it was read.
* Bad arguments raise `gl.vm.UserError` starting with `[EXPECTED]`.

Pure helpers you can reuse or test: `gg_classify`, `gg_parse_commit`, `gg_hash_bytes`,
`gg_parse_pr`, `gg_parse_release`, `gg_repo`, `gg_sha`, `gg_path`, `gg_tag`.

## RepoFacts (example contract, `src/repo_facts.py`)

* `record_commit`, `record_file`, `record_pr`, `record_release`: read by consensus. A permanent positive fact is stored once and then served from storage. "Not found" and "not merged yet" are returned but not stored, because they can become true later. Unknown reverts and stores nothing
* `check_latest_release(owner, repo)`: stored with `read_at`, refreshed at most every 10 minutes per repository
* `fact(kind, key)`: any stored reading, `{}` if none
* `file_matches(owner, repo, sha, path, sha256_hex)`: true only if the file was recorded with that hash

## Tests (`tests/test_glgit.py`, 102)

* **Real answers:** GitHub responses captured on 4 Dec 2026: a commit object, the API's 404 body, the patch text, raw file bytes, the two plain-text 404 bodies, a merged and a closed pull request and a release (the last three trimmed to the relevant fields)
* **HTTP classifier:** clean 404s are `missing`; 5 rate-limit shapes are `limited`; 9 other answers (proxy 404 pages, 5xx, redirects, blocked repositories) are `error`
* **Parsers:** volatile fields do not change the result; 9 inconsistent pull-request payloads, 7 bad release payloads and garbage inputs are rejected; the file hash equals git's own blob id, checked against the blob id printed in the real patch
* **Contract, commits (direct mode):** found and stored; clean 404 answered but not stored; API limited then fallback finds it; fallback can also say not found; validator on the fallback agrees with a leader on the API; everything limited is unknown; a limited validator does not confirm "not found"; a validator that sees the commit rejects "not found"; wrong commit in the answer; proxy 404; stored fact needs no web; input rules
* **Contract, files, pull requests, releases:** hashes, binary content, missing file, differing bytes rejected, outage and oversize unknown, path rules; merged stored once, unmerged re-read until merged, volatile fields tolerated, limited unknown, wrong repository unknown; release by tag, unknown tag, draft, latest with read time and refresh gap, a release published between leader and validator is a disagreement

```
pip install -r requirements-dev.txt
python build.py && python -m pytest          # 102 passed
genvm-lint check contracts/repo_facts.py     # lint + validation passed
```

## Live evidence

RepoFacts was deployed to GenLayer studionet on 4 Dec 2026 and sent 10 transactions against the
real GitHub endpoints. All 10 were decided `MAJORITY_AGREE` and executed successfully. One of them
hashed `integrations/glfeeds/glfeeds.py` from this repository at a pinned commit; the agreed
`git_blob_sha1` equals what `git rev-parse` prints for that file in a local clone. Contract
address, every transaction hash, the returned values and the reads are in
[docs/LIVE_EVIDENCE.md](docs/LIVE_EVIDENCE.md); the raw record is `docs/live/run.json`. To repeat
it: `python scripts/live_run.py` (needs `genlayer-py` 0.19 or newer; the throw-away key is kept
outside the repository).

## Limits

* **Rate limits are handled, not removed.** With 60 unauthenticated API requests an hour per address, heavy use will see `{}` answers and reverted calls. That is the safe failure, and nothing wrong is stored, but it is still a failed call. `pr_merged` and the release functions have no key-free fallback. Store facts once, as RepoFacts does.
* **"Exists" means reachable through that repository's URL.** GitHub serves commits and files that live only in a fork through the parent repository's URL. `commit_exists` and `file_hash` do not prove a commit is on a particular branch. If that matters, also require a merged pull request whose `merge_commit_sha` you check.
* **"Not found" also covers "not public".** A private or deleted repository gives the same 404.
* **History can be rewritten.** A force-push does not change what a commit id points to, but an unreferenced commit can eventually disappear from GitHub. A stored fact says what validators saw at that time.
* **Releases can be edited or deleted** by the repository owner. `published_at` is stable for a release that stays published.
* **Files:** up to 1 MB; Git LFS files hash as their pointer text, not the large file; paths with spaces or non-ASCII characters are refused.
* **The patch fallback** treats a `200` whose body starts with `From ` as "exists". An empty commit may produce an empty patch, which is treated as unknown, not as missing. Very large commits can exceed the body cap on the fallback and are then unknown.
* **Renamed repositories** answer with a redirect, which is treated as unknown. Use the current name.
* **Not exercised live:** GitHub did not rate-limit the validators during the live run, so the rate-limit and fallback paths ran only in the unit tests.
* SDK: written and tested against the GenVM v0.2.16 Python SDK, the version the test runner and studionet accepted. It has not been run against a later SDK.

MIT licensed.
