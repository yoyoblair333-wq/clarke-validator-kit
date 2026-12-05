# Pre-registration: Clarke quick-start in six languages

Written on 5 Dec 2026, before any edition was written. The checks, their pass rules and the sources are fixed here. `verify.py` implements exactly these checks; if a check has to change later, the change is listed at the end of this file with its reason, and this original text stays.

## What is being built

- `QUICKSTART.en.md`: an English Clarke validator quick-start. It covers install, config, operator key import, `genlayernode doctor`, the health and alert changes in node v0.6.1, and the ten most common fixes.
- Five editions in the languages of GenLayer's research guide: Spanish (`es`), Simplified Chinese (`zh`), Russian (`ru`), Turkish (`tr`) and Korean (`ko`). Each one is written in that language, not translated word for word. Every command, flag, path, address, config key and code block stays byte-identical to the English source.
- `GLOSSARY.md` and `glossary.json`: the terms each edition uses, aligned with the terms GenLayer's own translated research site uses.

## Sources (pinned)

| Source | Pin |
|---|---|
| `genlayerlabs/genlayer-docs`: `pages/validators/*.mdx`, `content/validators/clarke.yaml`, `content/validators/config.yaml`, `content/validators/changelog/v0.6.0.mdx`, `v0.6.1.mdx` | commit `264e880c4b432e29166db62d8d6d6266b65ebfd5` |
| `genlayerlabs/research`: `index.html` (the `GL_I18N` term maps for es, zh, ru, tr, ko) and `{es,zh,ru,tr}/index.html` | commit `9ffae92cf4d102a8527a074eafbbd830af2ea721` |
| `yoyoblair333-wq/clarke-validator-kit`: `README.md`, `install.sh`, `config/config.clarke.yaml`, `scripts/*.sh`, `docs/FAQ.md`, `docs/TROUBLESHOOTING.md`, `docs/OPERATIONS.md` | commit `67ee3de5342400d35b22c7027f16faa7987f9a84` |
| GenLayer CLI (npm `genlayer`) | version `0.40.3` |

`SOURCES.lock` records the SHA-256 of every source file that was read.

## Checks and pass rules

English is the reference edition. "Section" means the text between two headings.

| ID | Check | Pass rule |
|---|---|---|
| C1 | Fenced code blocks: each edition has the same blocks as English, in the same order, with the same info string and byte-identical content | 0 differing blocks in every edition |
| C2 | Coverage: every English block appears in each edition, and no edition has a block English lacks | 0 missing, 0 extra |
| C3 | Inline code: per section, the multiset of inline code spans equals the English one | 0 differing sections |
| C4 | Links: per section, the multiset of link targets equals the English one | 0 differing sections |
| C5 | Headings: same number of headings, same levels in the same order, same leading section number | 0 mismatches |
| C6 | Config keys: every dotted config key in inline code and every key path in a YAML block exists in the official `config.yaml` or `clarke.yaml` | 0 unknown keys |
| C7 | Links resolve: relative links point at a file in this repo; `docs.genlayer.com` links map to a page or file in the pinned genlayer-docs commit (and `#anchor` to a heading on that page); `github.com` links to this repo map to a file at the pinned kit commit; any other link appears verbatim in a pinned source | 0 dead links |
| C8 | Provenance: every non-blank, non-comment line of every shell and YAML block in the English edition appears, after trimming surrounding whitespace, as a whole line in a pinned source file | 0 lines without a source |
| C9 | Shell syntax: every `bash`/`sh` block passes `bash -n` (placeholders such as `<OPERATOR_ADDRESS>` replaced by a word first) | 0 failures |
| C10 | CLI flags: every `--flag` on a `genlayer ...` line exists as an option in the pinned CLI build | 0 unknown flags |
| C11 | Clarke constants: the consensus address, chain id, genesis block, network name, provider and RPC URLs shown in the guide equal the values in the official `clarke.yaml` | all equal |
| C12 | Glossary: the research-site terms recorded in `glossary.json` equal the `GL_I18N` values in the pinned research `index.html`, and each term marked as used appears in its edition | 0 mismatches, 0 unused |
| C13 | Real translation: for `zh`, `ko` and `ru`, at least 50% of the letters in prose (outside code) are in the native script; for `es` and `tr`, no prose line longer than 40 characters is identical to an English prose line | all five pass |

## What the score means

The backlog's success test has two parts: the checker (C1 to C13 above) and at least one native-speaker review sign-off per language. A language counts toward the final score only when it passes both. Review sign-offs are recorded in `README.md` as they arrive; until then the score for the review part is 0 of 5, and that is stated in the README.

## Changes after pre-registration

- No check or pass rule changed.
- Added after the editions were written: `negative_controls.py`, which plants ten deliberate errors and confirms that the matching checks fail. It adds evidence; it does not change C1 to C13.
- `verify.py` reads the pinned sources from `sources/` by default, filled by `fetch_sources.sh`.
