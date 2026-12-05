# Pull request text for genlayerlabs/genlayer-docs

Base: `main` @ `264e880c4b432e29166db62d8d6d6266b65ebfd5`. Apply with `git apply upstream/genlayer-docs.patch`
(or copy the three files under `upstream/genlayer-docs/pages/`).

## Title

docs: add genlayer-py 0.20 migration guide

## Body

genlayer-py 0.20.0rc1 is on PyPI with breaking changes and no migration page. This adds one.

**What changes**

- New page `pages/developers/genlayer-py-0-20-migration.mdx`, listed in `pages/developers/_meta.json` after the Consensus v0.6 migration.
- `pages/api-references/genlayer-py.md`: the install note still told readers to pin "the v0.19 release candidate"; 0.19.2 is now stable. It now says how to pin 0.20.0rc1 and links the new page.

**What the page covers** (0.19.2 -> 0.20.0rc1)

1. `testnet_asimov` removed.
2. `calldata.encode` / `decode` / `to_str`: first argument positional-only.
3. Decoded bytes are `bytes`, not `memoryview` (affects `read_contract` results).
4. `bytearray` / `memoryview` arguments are sent as bytes, not as a list of ints.
5. `ContractMethod` is a `TypedDict` (`isinstance` raises).
6. Calldata errors are `EncodingError` / `DecodingError` with new messages (still `GenLayerError`).
7. No account: `GenLayerError` instead of `AttributeError`.
8. RPC reply without `result`: `GenLayerError` instead of `KeyError`.

Plus a "Coming after rc.1" section for what is already on `main` (`38dc2be`): the client no longer subclasses web3 `Eth`, and chain presets are slotted dataclasses. Each has a fix that already works on 0.19.2.

**How it was checked**

- The list comes from a public-API diff of the two PyPI wheels (`inspect`, cross-checked by an AST scan), a behaviour probe of the calldata layer, and an annotation-stripped diff of every function body. Every row the diff marks breaking is either covered on the page or listed under "Flagged by the API diff, but not breaking" with the reason.
- Every before/after snippet on the page was executed against Studionet: each "before" passes on 0.19.2 and fails on 0.20.0rc1 with the quoted error; each "after" passes on 0.19.2, 0.20.0rc1 and `main` @ `38dc2be`.
- The existing genlayer-py snippets in the docs (58 items: code blocks, generated signatures, enum values) were checked against 0.20.0rc1; none break.
- `node scripts/check-protocol-docs.js` and `node scripts/check-v06-release-docs.js` pass, including with this page added to the release-docs list (Python blocks parse, internal links resolve).

Evidence and scripts: https://github.com/yoyoblair333-wq/clarke-validator-kit/tree/main/docs/genlayer-py-0.20-migration

**Note for maintainers:** 0.20 is still a release candidate. This page may be better merged with the final 0.20.0 release, or kept as an RC note until then.
