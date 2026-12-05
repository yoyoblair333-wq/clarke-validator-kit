# Limitations

- **Offline by design.** Every result comes from files at pinned commits. Nothing here proves
  the chain matches the books. Live mode does that, but it is untested against the real RPC: it
  was only run against a local mock server. Results are true at the pinned commits;
  later commits may differ.
- **The ABI artifacts are taken as published.** glnetdiff compares the Hardhat artifacts in
  genlayer-networks. It does not compile sources or compare on-chain bytecode with the
  artifacts. The runtime-code comparison (X4) strips the trailing CBOR metadata and zeroes
  unlinked library placeholders. Compiler settings or linked library addresses can still make
  code differ without any source change, so X4 is informational only.
- **Mapping rules are fixed by hand** (SPEC section 3): SDK roles to book keys, `Staking` as
  the union of `Staking`, `IGenLayerStaking` and the `contracts/staking/` facets, and
  `ValidatorWallet` to `ValidatorWalletBlueprint`. A different mapping could change C2 and C8.
  The 71 C11 notes are keys with no artifact of their own (ProxyAdmins, beacons, the GEN token,
  some libraries), not errors.
- **Strict subset rule.** C2 and C8 flag any preset entry that is missing from the mapped
  contract, even when it was included on purpose, for example an error from a library or a
  delegate that can surface through the proxy. The finding names the other artifacts that hold
  the entry, so a reader can judge.
- **Scope of sources.** Only the genlayer-py and genlayer-js testnet presets for Clarke and
  Bradbury are checked: genlayer-js on branches `v2` and `feat/testnet-clarke`. Not covered:
  genlayer-cli network definitions, genlayer-test, Studio and localnet presets, the
  `asimov` and older books, and the genlayer-docs pages beyond `networks.mdx`, the network
  sections of `setup-guide.mdx` and the two protocol manifests. The governance
  proof-of-concept's default RPC and explorer URLs are read but not compared with the docs.
- **Static readers.** The TypeScript reader handles the literal subset used by the presets
  (objects, arrays, strings, numbers, spreads, `as` casts, `defineChain`, named imports). The
  Python reader evaluates module-level assignments with `ast`. Both agreed with real
  evaluation (Node with esbuild, and the installed genlayer-py) on all six presets at the
  pinned commits. A future preset written in another style could be misread. If that happens,
  the reader marks the value opaque instead of guessing.
- **Finding locations.** A C2 or C8 finding points at the preset contract's address line (or at
  the ABI file), not at the line of the offending ABI entry. Section 2 of the README gives the
  entry lines for the current findings.
- **README parameters are compared as text.** A reworded value with the same meaning
  ("1 day" and "24 h") counts as a change. The README "Key addresses" labels are matched to
  book keys by name after removing parenthetical text.
- **Spot-check sample.** The pre-registered 30-item random sample is dominated by book keys,
  because they make up 225 of the 274 changes. To cover every change, every one was also
  re-checked (supplementary, 274 of 274).
- **CI example.** `ci/genlayer-networks-check.yml` is an untested example. It copies the
  pull-request checkout over the pinned genlayer-networks source, so the commit recorded in
  that run's provenance is the pinned one, not the pull request's.
