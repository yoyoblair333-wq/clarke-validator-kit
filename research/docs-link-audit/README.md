# genlayer-docs internal link audit

An offline check of every internal link and anchor in the genlayer-docs site source at commit 264e880 (github.com/genlayerlabs/genlayer-docs, 20 Dec 2026).

## Result

- 241 page files, 432 internal links, 72 of them with a `#anchor`.
- **25 links do not resolve**: 17 point to a page that does not exist at that route, 8 point to a heading that is not in the target page.
- **One route is defined twice:** `pages/api-references/genlayer-cli.mdx` and `pages/api-references/genlayer-cli/index.mdx` both map to `/api-references/genlayer-cli`.
- 59 redirect rules from `next.config.js` were applied before a link was called broken, including wildcard and chained rules, so old URLs that redirect are not counted.

Hand-checked in the source: there is no heading "How it compares" in `what-is-genlayer.mdx`; `grey-boxing.mdx` exists only under `pages/_temp/`; there is no page for `/developers/intelligent-contracts/tools/genlayer-testing-suite`; `first-intelligent-contract.mdx` exists but `your-first-intelligent-contract` does not; `equivalence-principle.mdx` has no heading for the comparative or non-comparative patterns the example pages link to (its Pattern 3 heading reads "LLM Comparison (Comparative)").

## Three groups

1. **Links in the example pages and guides to headings that were renamed or removed** (anchors).
2. **Links to pages that moved or never existed** (for example `your-first-intelligent-contract`, `types`, the testing-suite tool page, `/security-and-best-practices/grey-boxing`).
3. **Repo-relative links copied into the site from README files** (`docs/validator-guide.md`, `LICENSE`, `gen_dbg_traceTransaction.md`, `../../deploy/configuration.md#...`), which resolve on GitHub but not on the site.

## All 25

| Kind | Page | Link |
|---|---|---|
| missing-anchor | `pages/FAQ.mdx` | `/understand-genlayer-protocol/what-is-genlayer#how-it-compares` |
| missing-page | `pages/_temp/security-and-best-practices/universal-attacks.mdx` | `/security-and-best-practices/grey-boxing` |
| missing-page | `pages/api-references/genlayer-cli.mdx` | `docs/validator-guide.md` |
| missing-page | `pages/api-references/genlayer-cli.mdx` | `docs/delegator-guide.md` |
| missing-page | `pages/api-references/genlayer-cli.mdx` | `LICENSE` |
| missing-page | `pages/api-references/genlayer-node.mdx` | `gen_dbg_traceTransaction.md` |
| missing-page | `pages/api-references/genlayer-node.mdx` | `../../deploy/configuration.md#consensus-configuration` |
| missing-page | `pages/api-references/genlayer-node/gen/gen_getTransactionData.mdx` | `gen_dbg_traceTransaction.md` |
| missing-page | `pages/api-references/genlayer-node/ops/snapshot.mdx` | `../../deploy/configuration.md#consensus-configuration` |
| missing-page | `pages/api-references/genlayer-test.md` | `docs/direct-runner.md` |
| missing-page | `pages/api-references/genlayer-test.md` | `docs/studio-runner.md` |
| missing-page | `pages/api-references/genlayer-test.md` | `tests/examples/contracts` |
| missing-page | `pages/api-references/genlayer-test.md` | `CONTRIBUTING.md` |
| missing-page | `pages/api-references/genlayer-test.md` | `LICENSE` |
| missing-page | `pages/developers.mdx` | `/developers/intelligent-contracts/types` |
| missing-page | `pages/developers.mdx` | `/developers/intelligent-contracts/your-first-intelligent-contract` |
| missing-anchor | `pages/developers/intelligent-contracts/examples/fetch-github-profile.mdx` | `/developers/intelligent-contracts/equivalence-principle#comparative-equivalence-principle` |
| missing-anchor | `pages/developers/intelligent-contracts/examples/fetch-web-content.mdx` | `/developers/intelligent-contracts/equivalence-principle#comparative-equivalence-principle` |
| missing-anchor | `pages/developers/intelligent-contracts/examples/github-profile-projects.mdx` | `/developers/intelligent-contracts/equivalence-principle#comparative-equivalence-principle` |
| missing-anchor | `pages/developers/intelligent-contracts/examples/github-profile-summary.mdx` | `/developers/intelligent-contracts/equivalence-principle#comparative-equivalence-principle` |
| missing-anchor | `pages/developers/intelligent-contracts/examples/github-profile-summary.mdx` | `/developers/intelligent-contracts/equivalence-principle#non-comparative-equivalence-principle` |
| missing-anchor | `pages/developers/intelligent-contracts/examples/llm-hello-world-non-comparative.mdx` | `/developers/intelligent-contracts/equivalence-principle#non-comparative-equivalence-principle` |
| missing-page | `pages/developers/intelligent-contracts/features.mdx` | `types` |
| missing-page | `pages/developers/intelligent-contracts/features/upgradability.mdx` | `/developers/intelligent-contracts/tools/genlayer-testing-suite` |
| missing-anchor | `pages/developers/intelligent-contracts/tools/genlayer-cli.mdx` | `/getting-started#installation-of-the-genlayer-cli` |

## Method and limits

- Links are read from Markdown `[text](url)` and `href="..."`, outside fenced code blocks. External `https:` links are not fetched.
- Anchors use GitHub-style heading slugs (lower case, punctuation dropped, spaces to hyphens, repeats numbered) plus explicit `id="..."` attributes.
- A route with two source files is checked against the headings of both.
- Not checked: images, links built in JSX components, links inside `.cmdx` files, and whether a redirect target page renders in the deployed site.
- A link can be correct in the deployed site and still be flagged here if the site adds a rewrite outside `next.config.js`; the 25 items are therefore candidates to confirm, each with its file for a one-minute check.

## Re-run

```
git clone https://github.com/genlayerlabs/genlayer-docs && git -C genlayer-docs checkout 264e880
python3 -I audit.py genlayer-docs
python3 -I verify.py genlayer-docs
```
