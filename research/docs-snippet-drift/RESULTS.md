# Results: config blocks on the validator docs pages vs the shipped files

Pre-registration: `PREREG.md` (commit `4d15ac3f`, sha256 `d4579c2b…be6e`), pushed before any
block was compared. Every number is recomputed by `verify.py` from `data/`. 0 transactions.

## Snapshot at genlayer-docs `a171ba9e`

30 pages, 6 shipped files, 18 candidate blocks: **7 exact**, **3 drifted**, 8 unrelated
(examples of their own, mostly GenVM YAML with no shipped home in the docs repository).

The four large mirrors are exact, every kept line in order:

| Page block | Shipped file | Lines compared |
|---|---|---|
| `monitoring.mdx` Alloy config | `alloy-config.river` | 123 |
| `setup-guide.mdx` compose file | `docker-compose.yaml` | 99 |
| `monitoring.mdx` monitoring services | `docker-compose-monitoring.yaml` | 80 |
| `setup-guide.mdx` config | `config.yaml` | 75 |

plus the Clarke (11 lines) and Bradbury (9 lines) overlays and a 3-line `config.yaml` excerpt.

- **H1 supported as registered; no defect on inspection.** The 3 drifted blocks are 2 to 12
  lines and differ only in example values: `genvm.permits: 32` (the template leaves it
  empty), a metrics block that uncomments the per-collector `interval` lines, and
  `operatorAddress: "0x..."` (the template has `""`).
- **H2 not supported.** 4 images, no name pinned two ways. 3 are pinned by digest (Alloy
  v1.22.0, docker-socket-proxy v0.5.0, the GenVM webdriver 0.0.12); the node image is
  `yeagerai/genlayer-node:${NODE_VERSION:-latest}`.
- **H3 supported as registered; a parser false positive on inspection.** The one key flagged,
  `consensus.genesis` (in the Clarke and Bradbury overlay blocks), is a commented example in
  the template written `# genesis: <deploy-block>`. The frozen value pattern does not accept
  a `<…>` placeholder, so the key was not seen. The overlays set it as an active key.

## History (amendment A1, exploratory, not pre-registered)

Added after the snapshot because a one-day snapshot cannot say whether agreement is the rule.
`scripts/history.py` ran the same checker at all **176** genlayer-docs commits from
2025-07-20 to 2026-11-26 that touched the validator pages or the shipped files.
A mirror is a block of 20 or more kept lines with a home.

| Mirror | Commits present |
|---|---|
| `setup-guide.mdx` > `config.yaml` | 176 |
| `setup-guide.mdx` > `docker-compose.yaml` | 141 |
| `monitoring.mdx` > `alloy-config.river` | 71 |
| `monitoring.mdx` > `docker-compose-monitoring.yaml` | 71 |

**3 drift episodes, all in the `config.yaml` mirror, longest 6 days, none open:**

| From | To | Days | What the page had that the file did not (read by hand) |
|---|---|---|---|
| 2025-12-03 (`d68f755`) | 2025-12-09 (`11eac14`) | 6 | Asimov RPC URLs, two contract-address keys, the wallet-address keys |
| 2025-12-13 (`fd5a910`) | 2025-12-19 (`42370d3`) | 6 | a `metrics.interval` line |
| 2026-07-30 (`ccba955`) | 2026-07-30 (`ee483bb`) | 0 | the `node.dev` block |

No commit had an image pinned two ways. Before 2026-03-20 the docs repository had no
`alloy-config.river` or compose-monitoring file, so the Alloy blocks of that time had no home
and were not judged.

## Negative controls

- **NC1 passed.** 89 ten-line windows of the six shipped files all classify as exact.
- **NC2 passed.** A window with one value changed classifies as drifted with that one line
  reported.
- **NC3 passed.** A block of planted keys classifies as unrelated.

## Side observation (not pre-registered)

`env.example` and the `.env` block in `setup-guide.mdx` both set `NODE_VERSION=latest`,
and the compose file falls back to `latest` too, while the same guide says "pin the exact
version approved for Bradbury Phase 3. The `latest` image can belong to an older release
family." The three other images are pinned by digest; the node image is the one an operator
must pin by hand.

## Weakest points

- This is mostly a confirmation: the mirrors look generated from the shipped files and are
  kept in step. The value is the measured record and a checker that can run in the docs CI.
- The shipped files are the docs repository's copies; they were not compared with the
  release tarball.
- The history arm was added after the snapshot result was known (A1).
