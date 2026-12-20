# genlayer CLI: what `--help` lists vs what the docs say

Measured 20 Dec 2026. Inputs:

- Published npm package `genlayer` 0.40.5 (published 2026-12-12) and 0.40.3 (2026-11-26). Both expose the same command tree.
- `genlayerlabs/genlayer-docs` at commit 264e880 (2026-11-26), the 69 pages that cover the CLI (`api-references/genlayer-cli*`, `tools/genlayer-cli.mdx`, `staking-guide.mdx`).

`cli-help.json` holds every `--help` node (97 command nodes, 101 distinct flags). `results-0.40.5.json` and `results-0.40.3.json` hold the comparison. `verify.py` re-checks the headline numbers from the raw text and runs a planted-tree control (10 checks pass).

## Findings

1. **Two flags in the docs do not exist in the CLI.**
   - `genlayer receipt --status <status>` is documented in `api-references/genlayer-cli.mdx` (line 240) and `api-references/genlayer-cli/transactions/receipt.mdx` (line 19). `genlayer receipt --help` lists `--wait-until` instead, and `--wait-until` appears nowhere in the docs.
   - `genlayer init --branch develop` is shown in `developers/intelligent-contracts/tools/genlayer-cli.mdx` (line 80). `genlayer init --help` lists `--headless --localnet-version --numValidators --ollama --reset-db`.
2. **30 command nodes have no docs.** Examples: `estimate-fees`, `network add`, `network remove`, `staking initiate-operator-transfer`, `staking complete-operator-transfer`, `staking joined-validators`, `balances`, `lifecycle`, the whole `wallet` group (4 nodes) and the whole `vesting` group (18 nodes).
3. **41 flags never appear in the docs.** Examples: `--fees`, `--fee-preset`, `--gas-limit`, `--valid-until` and `--wallet` on `deploy` and `write`; `--non-interactive`, `--funding-source` and `--yes` on `staking wizard`; `--sort-by` and `--explorer-url` on `staking validators`; `--json` on `estimate-fees` and two staking commands.

## Method

- Walk `genlayer --help` recursively (depth 4), record each node's options, skip the Arguments section.
- A command counts as documented if `genlayer <path>` appears in a CLI docs page, or its last word is a listed sub-command line.
- A flag counts as documented if the literal string appears in those pages.
- A docs flag counts as stale if it appears in the pages and in no help node.

## Limits

- String matching: a flag that is described but never spelled out would be missed, and one mentioned in prose only counts as documented.
- The docs commit is 24 days older than 0.40.5, so some gaps may already be fixed on the live site.
- Help text was read from the published package, not from the source repo.

Run: `python3 -I compare.py cli-help.json <docs-checkout> out.json` then `python3 -I verify.py <docs-checkout>`.
