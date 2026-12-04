# glgit live evidence: RepoFacts on GenLayer studionet

Network: GenLayer studionet. Contract (RepoFacts): [`0x371231De8645284c0b945B808cDd805865798eE5`](https://explorer-studio.genlayer.com/address/0x371231De8645284c0b945B808cDd805865798eE5). Sender: `0xf6D418D1ab9BEA0E41bFC683F57FE253Aa36dafb`.
Run on 2026-12-04 (UTC) with `scripts/live_run.py`, first transaction at 2026-12-04T02:06:56Z, last at 2026-12-04T02:09:09Z. Raw record: [live/run.json](live/run.json).
SHA-256 of the deployed source, equal to `contracts/repo_facts.py` in this folder: `d7fe78c258d46978c8504bbb076265ff90756cc136ad8718e493682114ea219b`.

10 transactions. Every one was decided `MAJORITY_AGREE`. 10 executed successfully and 0 rolled back with the library's own "no data" error, which is the intended result for those 0 (see the table).
During these transactions each validator fetched the public endpoints itself; nothing was mocked.

## Transactions

| # | What was asked | Method and arguments | Consensus | Outcome | Transaction |
|---|---|---|---|---|---|
| 1 | Deploy `contracts/repo_facts.py` | deploy | MAJORITY_AGREE (4 agree, 0 disagree, 1 idle) | deployed | [`0xbcd0bfe4…`](https://explorer-studio.genlayer.com/tx/0xbcd0bfe4efeaa26bae867760fea45d004f3309789ae82057a98e670a056f8da4) |
| 2 | Commit `7fd1a60b…` in `octocat/Hello-World` | `record_commit("octocat", "Hello-World", "7fd1a60b01f91b314f59955a4e4d4e80d8edf11d")` | MAJORITY_AGREE (3 agree, 0 disagree, 2 idle) | returned `{"found":true}` | [`0xe2db979c…`](https://explorer-studio.genlayer.com/tx/0xe2db979c91dc4c3d99e6f49cd8c4b501d50c7922f403822c6197f8aaea2ce1b8) |
| 3 | Commit `0000…0001` in the same repository (it does not exist) | `record_commit("octocat", "Hello-World", "0000000000000000000000000000000000000001")` | MAJORITY_AGREE (3 agree, 0 disagree, 2 idle) | returned `{"found":false}` | [`0x01dbe7af…`](https://explorer-studio.genlayer.com/tx/0x01dbe7aff3651e6908cbd0f4ae32efc57cb04562cc9a59bb7bff054208ec0df4) |
| 4 | `README` at commit `7fd1a60b…` | `record_file("octocat", "Hello-World", "7fd1a60b01f91b314f59955a4e4d4e80d8edf11d", "README")` | MAJORITY_AGREE (3 agree, 0 disagree, 2 idle) | returned `{"found":true,"git_blob_sha1":"980a0d5f19a64b4b30a87d4206aade58726b60e3","sha256":"03ba204e50d126e4674c005e04d82e84c21366780af1f43bd54a37816b6ab340","size":13}` | [`0x30bfaa9e…`](https://explorer-studio.genlayer.com/tx/0x30bfaa9eeba1f613433853a96c6db93d26552c6b3be44e39940d2f66869d85e3) |
| 5 | `NOPE` at the same commit (no such file) | `record_file("octocat", "Hello-World", "7fd1a60b01f91b314f59955a4e4d4e80d8edf11d", "NOPE")` | MAJORITY_AGREE (4 agree, 0 disagree, 1 idle) | returned `{"found":false}` | [`0x801d5eb1…`](https://explorer-studio.genlayer.com/tx/0x801d5eb107733b21e429efe69f9ac60c9ae4f35da23db3faf98a01f9b674358d) |
| 6 | `integrations/glfeeds/glfeeds.py` in this repository at commit `51e1d398…` | `record_file("yoyoblair333-wq", "clarke-validator-kit", "51e1d398760a6198ae513a724093bd62b0df3eb1", "integrations/glfeeds/glfeeds.py")` | MAJORITY_AGREE (4 agree, 0 disagree, 1 idle) | returned `{"found":true,"git_blob_sha1":"986973f1be7e2e64a07ca4b38b547c3e48d4b2e3","sha256":"cc841f87a7238ea0e13de3686e9323b2c3e5d3e16cced2f15682f9bbd5c27bba","size":8160}` | [`0xbd5c5ca7…`](https://explorer-studio.genlayer.com/tx/0xbd5c5ca77f35c3349503b3520d14c30817c7d387546e55f8734e5e7c4213207c) |
| 7 | Pull request #6 of `octocat/Hello-World` (merged in 2012) | `record_pr("octocat", "Hello-World", 6)` | MAJORITY_AGREE (4 agree, 0 disagree, 1 idle) | returned `{"found":true,"merge_commit_sha":"ca63dc8d9a40887bda7b670c5ce947b84e600de7","merged":true,"merged_at":"2012-03-06T23:06:50Z"}` | [`0xfa333da0…`](https://explorer-studio.genlayer.com/tx/0xfa333da0adac4e6f16d97b29d6cea424161b10b1059158309f7ad64f3f0d1ac4) |
| 8 | Pull request #1 of `octocat/Hello-World` (closed without merging) | `record_pr("octocat", "Hello-World", 1)` | MAJORITY_AGREE (4 agree, 0 disagree, 1 idle) | returned `{"found":true,"merge_commit_sha":"","merged":false,"merged_at":""}` | [`0x6bece893…`](https://explorer-studio.genlayer.com/tx/0x6bece893b77d2a1da2b184c7c1db524588c2678fa4551188231f42ff41b7ccb6) |
| 9 | Release `v0.3.0-rc7` of `genlayerlabs/genvm`, pinned by tag | `record_release("genlayerlabs", "genvm", "v0.3.0-rc7")` | MAJORITY_AGREE (4 agree, 0 disagree, 1 idle) | returned `{"found":true,"prerelease":false,"published_at":"2026-06-19T12:26:42Z","tag":"v0.3.0-rc7"}` | [`0x71ae909a…`](https://explorer-studio.genlayer.com/tx/0x71ae909ad91304a6bae28bea79042387f86d005b8e47e347b642b44f361249e4) |
| 10 | Latest release of `genlayerlabs/genvm` | `check_latest_release("genlayerlabs", "genvm")` | MAJORITY_AGREE (3 agree, 0 disagree, 2 idle) | returned `{"found":true,"prerelease":false,"published_at":"2026-06-19T12:26:42Z","read_at":"2026-12-04T02:08:57Z","tag":"v0.3.0-rc7"}` | [`0x81906ab8…`](https://explorer-studio.genlayer.com/tx/0x81906ab8aa12f407aaac2e368fc593bcb110131fe7133232a514f7525c6a991f) |

"Idle" is the vote label the network reported for the remaining validators; we read it as "had not voted when the transaction was decided", which is our interpretation and not something the receipt states. No validator voted to disagree in this run.

## Reads after the writes

| Read | Value |
|---|---|
| `fact("commit", "octocat/hello-world@7fd1a60b01f91b314f59955a4e4d4e80d8edf11d")` | `{"found": true}` |
| `fact("commit", "octocat/hello-world@0000000000000000000000000000000000000001")` | `{}` |
| `fact("file", "octocat/hello-world@7fd1a60b01f91b314f59955a4e4d4e80d8edf11d:README")` | `{"found": true, "git_blob_sha1": "980a0d5f19a64b4b30a87d4206aade58726b60e3", "sha256": "03ba204e50d126e4674c005e04d82e84c21366780af1f43bd54a37816b6ab340", "size": 13}` |
| `fact("file", "yoyoblair333-wq/clarke-validator-kit@51e1d398760a6198ae513a724093bd62b0df3eb1:integrations/glfeeds/glfeeds.py")` | `{"found": true, "git_blob_sha1": "986973f1be7e2e64a07ca4b38b547c3e48d4b2e3", "sha256": "cc841f87a7238ea0e13de3686e9323b2c3e5d3e16cced2f15682f9bbd5c27bba", "size": 8160}` |
| `fact("pr", "octocat/hello-world#6")` | `{"found": true, "merge_commit_sha": "ca63dc8d9a40887bda7b670c5ce947b84e600de7", "merged": true, "merged_at": "2012-03-06T23:06:50Z"}` |
| `fact("pr", "octocat/hello-world#1")` | `{}` |
| `fact("release", "genlayerlabs/genvm@v0.3.0-rc7")` | `{"found": true, "prerelease": false, "published_at": "2026-06-19T12:26:42Z", "tag": "v0.3.0-rc7"}` |
| `fact("latest", "genlayerlabs/genvm")` | `{"found": true, "prerelease": false, "published_at": "2026-06-19T12:26:42Z", "read_at": "2026-12-04T02:08:57Z", "tag": "v0.3.0-rc7"}` |

## Full transaction hashes

1. `0xbcd0bfe4efeaa26bae867760fea45d004f3309789ae82057a98e670a056f8da4`
2. `0xe2db979c91dc4c3d99e6f49cd8c4b501d50c7922f403822c6197f8aaea2ce1b8`
3. `0x01dbe7aff3651e6908cbd0f4ae32efc57cb04562cc9a59bb7bff054208ec0df4`
4. `0x30bfaa9eeba1f613433853a96c6db93d26552c6b3be44e39940d2f66869d85e3`
5. `0x801d5eb107733b21e429efe69f9ac60c9ae4f35da23db3faf98a01f9b674358d`
6. `0xbd5c5ca77f35c3349503b3520d14c30817c7d387546e55f8734e5e7c4213207c`
7. `0xfa333da0adac4e6f16d97b29d6cea424161b10b1059158309f7ad64f3f0d1ac4`
8. `0x6bece893b77d2a1da2b184c7c1db524588c2678fa4551188231f42ff41b7ccb6`
9. `0x71ae909ad91304a6bae28bea79042387f86d005b8e47e347b642b44f361249e4`
10. `0x81906ab8aa12f407aaac2e368fc593bcb110131fe7133232a514f7525c6a991f`

## What this run shows, and what it does not

* The file hash can be checked against git itself. For `integrations/glfeeds/glfeeds.py` at commit `51e1d398…`, `git rev-parse 51e1d39:integrations/glfeeds/glfeeds.py` in a clone prints `986973f1be7e2e64a07ca4b38b547c3e48d4b2e3`, the same value validators agreed on as `git_blob_sha1`. `git show 51e1d39:integrations/glfeeds/glfeeds.py | sha256sum` prints the agreed `sha256`.
* "Not found" answers (transactions 3 and 5) were agreed by validators and returned to the caller, and the reads show they were not stored. The same holds for the closed, unmerged pull request (transaction 8).
* The merged pull request, the commit, the two files and the tagged release were stored and can now be read by any contract with no web request.
* Not shown live: the rate-limit paths. GitHub did not rate-limit the validators during this run, so "API limited, fall back to github.com" and "everything limited, revert with nothing stored" are covered by the unit tests only (`tests/test_glgit.py`, mocked HTTP). A separate probe on the same day saw `x-ratelimit-limit: 60` with between 27 and 59 requests remaining on different validators, so the limit is real and shared.
* Studionet is a test network run by GenLayer. This is not a mainnet or Bradbury/Asimov testnet deployment.
