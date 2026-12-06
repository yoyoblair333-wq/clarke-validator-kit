# Do the config blocks on the validator docs match the files the node ships?

**Plain-English headline:** yes, and they have stayed that way. The four big blocks
operators copy from the docs (the 123-line Alloy config, the 99-line compose file, the
80-line monitoring services and the 75-line `config.yaml`) match the shipped files line for
line. Across 176 docs commits since July 2025 they drifted only 3 times, for at most 6 days.
One practical gap: the docs tell operators to pin the node image, but `env.example` sets
`NODE_VERSION=latest`. The checker used here runs on any docs tree and can go in CI.

Pre-registered (`PREREG.md`, pushed before the run), 0 transactions. Details: `RESULTS.md`.

## Results in short

| | |
|---|---|
| Candidate blocks today | 18: 7 exact, 3 drifted (2-12 lines, example values only), 8 examples with no shipped file |
| Image pins | 4 images, none pinned two ways; 3 by digest, the node image by `${NODE_VERSION:-latest}` |
| Unknown config keys in page blocks | 0 on inspection (1 flagged, a parser miss on a `<deploy-block>` placeholder) |
| History | 176 commits, 3 drift episodes in the `config.yaml` mirror (6, 6 and 0 days), none open |

Hypotheses: H1 supported as registered but benign, H2 not supported, H3 supported as
registered but a false positive. Controls NC1-NC3 pass.

## Use it

```bash
cd research/docs-snippet-drift
python3 scripts/snippet_drift.py --pages <genlayer-docs>/pages --shipped <genlayer-docs>/content/validators
```

It prints `DRIFT` (a page block that no longer matches its file, with the page-only lines),
`PIN` (an image pinned two ways) and `KEY` (a config key a page sets that the template lacks),
and exits 1 on any. `--json` gives the full table. For your own server, point `--shipped` at
your install folder to see which page blocks your files differ from.

## Reproduce

```bash
python3 -I verify.py                     # offline, recomputes every number
python3 -I scripts/history.py <genlayer-docs clone with history> && python3 -I scripts/analyze.py
```

## Files

| Path | What |
|---|---|
| `scripts/snippet_drift.py` | the checker |
| `scripts/history.py`, `scripts/analyze.py` | history arm and analysis |
| `scripts/config_history.py` | the config parser, copied unchanged from `research/node-config-history` |
| `tests/` | 5 unit tests |
| `data/pages/`, `data/shipped/`, `data/side/env.example` | genlayer-docs at `a171ba9e` (CC-BY-4.0 text, MIT code; `data/*.txt`) |
| `data/history.json` | per-commit block classes for the 176 commits |
| `data/results.json` | everything `verify.py` checks |
