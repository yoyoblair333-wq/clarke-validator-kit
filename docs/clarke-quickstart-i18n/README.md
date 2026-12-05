# Clarke validator quick-start in six languages

A short guide that takes a fresh Ubuntu server to a running GenLayer Clarke validator, in English and in the five languages of GenLayer's research guide: Spanish, Simplified Chinese, Russian, Turkish and Korean.

Every command was verified: each one is copied unchanged from GenLayer's official documentation or from this kit's tested scripts, and a checker proves that all six editions carry exactly the same commands, config keys, paths, addresses and links.

| Edition | File | Review status |
|---|---|---|
| English (source) | [QUICKSTART.en.md](QUICKSTART.en.md) | Reference edition |
| Español | [QUICKSTART.es.md](QUICKSTART.es.md) | Checker passes; native review wanted |
| 简体中文 | [QUICKSTART.zh.md](QUICKSTART.zh.md) | Checker passes; native review wanted |
| Русский | [QUICKSTART.ru.md](QUICKSTART.ru.md) | Checker passes; native review wanted |
| Türkçe | [QUICKSTART.tr.md](QUICKSTART.tr.md) | Checker passes; native review wanted, lower confidence |
| 한국어 | [QUICKSTART.ko.md](QUICKSTART.ko.md) | Checker passes; native review wanted, lower confidence |

## Scope

Each edition covers the same eleven sections:

1. Server requirements and the three validator addresses (owner, operator, validator wallet).
2. Registering the validator with the GenLayer CLI on `testnet-clarke`.
3. The Conduit RPC key and the LLM key.
4. Installing the node with this kit's `install.sh`, plus the optional cosign signature check from the official guide.
5. The Clarke config values (`consensus.consensusaddress`, `node.network`, the protocol manifest).
6. Secrets and operator key import.
7. `genlayernode doctor` before the first start, including the new `v0.6.0` and `v0.6.1` options and codes.
8. Starting the node, checking on it, phone alerts.
9. The `/health` and alert changes in node `v0.6.1`.
10. The ten most common fixes, taken from this kit's [FAQ](../FAQ.md) and [troubleshooting](../TROUBLESHOOTING.md) pages.
11. Where to get more help.

Not covered: building a node without the kit step by step, Docker-only installs, monitoring stacks, failover, delegation and governance. The English [FAQ](../FAQ.md), [troubleshooting](../TROUBLESHOOTING.md) and [operations runbook](../OPERATIONS.md) stay the full reference; this folder is the translated entry point to them.

## What "verified" means

[`verify.py`](verify.py) runs thirteen checks, fixed in [PREREG.md](PREREG.md) before any edition was written:

| Check | What it proves |
|---|---|
| C1, C2 | Every code block in every edition is byte-identical to the English one, in the same order; none is missing or extra. |
| C3 | Section by section, every edition has the same inline code (commands, flags, paths, keys, error strings) as English. |
| C4, C7 | Section by section, the same links; every link resolves (repo files, pages and headings in the pinned genlayer-docs commit, or a URL that appears in a pinned source). |
| C5 | Same headings, same levels, same numbering. |
| C6 | Every config key named exists in the official `config.yaml` or `clarke.yaml`. |
| C8 | Every line of every shell and YAML block appears as a whole line in a pinned official page or kit file. |
| C9, C10 | Every shell block passes `bash -n`; every CLI flag exists in GenLayer CLI `0.40.3`. |
| C11 | The Clarke address, chain id, genesis block, network name, provider and RPC URLs equal the official `clarke.yaml`. |
| C12 | The glossary matches the terms of GenLayer's translated research guide, and the editions use them. |
| C13 | Each edition is really written in its language (native-script share for zh, ko, ru; no copied English prose for es, tr). |

Latest result: **13 of 13 checks pass** for all five editions. The full report is in [results/verify-report.txt](results/verify-report.txt) and [results/verify-report.json](results/verify-report.json). To show the checker is not toothless, [`negative_controls.py`](negative_controls.py) plants ten deliberate errors (a changed flag, a dropped code block, a wrong genesis block, a renamed config key, English prose in the Spanish edition, and so on); it catches 10 of 10 ([results/negative-controls.txt](results/negative-controls.txt)).

To run it yourself:

```bash
./fetch_sources.sh
python3 verify.py
```

`fetch_sources.sh` downloads the pinned sources into `sources/` (ignored by git). The checker needs only Python 3 and `bash`.

## Sources

| Source | Pin | Used for |
|---|---|---|
| [genlayerlabs/genlayer-docs](https://github.com/genlayerlabs/genlayer-docs) | `264e880c4b432e29166db62d8d6d6266b65ebfd5` | Setup guide, Clarke config, `v0.6.0` and `v0.6.1` changelog, epoch zero, monitoring |
| [genlayerlabs/research](https://github.com/genlayerlabs/research) | `9ffae92cf4d102a8527a074eafbbd830af2ea721` | Terminology in es, zh, ru, tr and ko |
| This kit | `67ee3de5342400d35b22c7027f16faa7987f9a84` | `install.sh`, helper scripts, FAQ, troubleshooting, operations runbook |
| GenLayer CLI (npm `genlayer`) | `0.40.3` | CLI flags |

[SOURCES.lock](SOURCES.lock) lists the SHA-256 of every source file. [MANIFEST.sha256](MANIFEST.sha256) lists the SHA-256 of every file in this folder.

## Translation quality, stated plainly

- No edition has been reviewed by a native speaker yet. The backlog's success test counts a language only when it passes the checker **and** has at least one native-speaker sign-off, so the current score is **0 of 5** languages complete, with 5 of 5 passing the checker.
- Spanish, Simplified Chinese and Russian: written to read naturally, and the terms follow GenLayer's own translations. Expect small wording fixes in review.
- Turkish and Korean: lower confidence. The technical content and every command are checked, but the phrasing may sound stiff or unusual to a native reader. Treat these two as drafts until reviewed.
- Korean: GenLayer stopped publishing its Korean research guide on 22 Oct 2026. The Korean terms come from the glossary map that is still in the pinned site and from its last published Korean page; see [GLOSSARY.md](GLOSSARY.md).

## Native-speaker sign-off

| Language | Reviewer | Date | Result |
|---|---|---|---|
| es | open | | |
| zh | open | | |
| ru | open | | |
| tr | open | | |
| ko | open | | |

To sign off, read the whole edition against the English one and open a pull request that fills in your row (GitHub handle, date, "approved" or "approved with changes").

## Known limits

- The kit's `import-operator.sh` passes the operator keystore password to `genlayernode account import` as an argument for a moment. The official guide also describes installing the encrypted keystore file directly, which avoids this; every edition links to it.
- The kit checks the release's SHA-256 checksum but not its signature. Every edition gives the official cosign command for those who want the signature check.
- Commands were verified against their sources, their shell syntax and the CLI's option list. The quick-start as a whole was not re-run on a fresh server in every language; the steps are the ones this kit used to bring two Clarke validators online.
- Facts change with node releases. The pins above say exactly which version of each source this guide matches.

## How to contribute a correction

1. Open an issue or a pull request against this folder.
2. Wording fix in one language: change only prose in that edition. Do not touch code blocks, inline code or link targets.
3. Fix to a command, path, key or link: change `QUICKSTART.en.md` first, then the same text in all five editions, so they stay identical.
4. Run `./fetch_sources.sh && python3 verify.py`. It must end with `all_ok=True`.
5. Update `MANIFEST.sha256` with `sha256sum` over the folder's files (see the file's first line).

Terminology changes should follow GenLayer's research guide; if the research site changes a term, update `glossary.json`, `GLOSSARY.md` and the editions together.
