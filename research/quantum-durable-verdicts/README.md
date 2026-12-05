# Quantum-durable verdicts: a post-quantum readiness audit of GenLayer's public stack, a CycloneDX CBOM, a roadmap mapped to NIST, NSA and U.S. federal deadlines, and LMS co-signed verdict receipts on studionet

> **Note for reviewers.** This is a readiness assessment and a defence-in-depth prototype, not a vulnerability report and not a claim that GenLayer is or can be made quantum-safe by a contract. The audit reads public code (pinned revisions below) and public documentation; it probes nothing. The prototype sent 43 studionet transactions with throw-away keys (plus 40 in the superseded first run, kept for the record). Every date about standards and government deadlines below was read from its source for this study; where I could not open a source, I say so and give no date from it. GenLayer is not a federal system, so the federal dates are a benchmark, not an obligation. If the team sees an error or wants wording changed, I will correct it the same day: open an issue or message me on Telegram (@yoyofx333).

## Corrections (December 4, 2026)

An independent red-team review of the first published version found two design flaws in the prototype and several inaccurate sentences. Thank you to the reviewers. All findings are fixed below; nothing was deleted, and the first run's data is kept, labelled, in [`data/superseded-v1/`](data/superseded-v1/).

| What was wrong | What changed |
|---|---|
| **The offline checker trusted the signed body for its quorum rule.** `check_bundle` pinned only the Merkle root and read `threshold` and `committee_size` from the receipt body, and the committee tree duplicated the last node on odd levels. Offline, one signer could declare threshold 1, or count one key twice under a declared size of 4. (The contract was not affected: it builds the body from its own stored values. The offline path, which is the point of the design, was.) | **Receipt format v2.** The value a verifier pins is now `pin = SHA-256("GLQDV/v2/committee-pin\0" ‖ root ‖ u16 threshold ‖ u16 size)`. Checkers take threshold and size from the pinned parameters and reject any body that states other values. The tree pads with a distinct EMPTY leaf and never duplicates a node; committees with a repeated key are refused; a co-signature set may not use one key twice. Both forgeries are rebuilt as tests ([`tests/test_receipts.py`](tests/test_receipts.py)) and now fail, offline and in the contract's code. |
| **The leaf-reuse negative test burned a committee key.** To show that the contract refuses a reused one-time key, the first run published a second valid signature from leaf q = 3 of committee key 0. Two signatures from one LMS leaf make further forgeries from it practical, so that key, and with it the first run's 2-of-3 root, should no longer be trusted. | **New committee, new keys, new deployment, re-run** (43 transactions). The leaf-reuse test now runs on a **separate deployment with a one-key test committee**; no production key ever signs twice from one leaf, and an audit of all 50 production signatures ever published (accepted and rejected transactions) confirms it. Checkers now flag any (public key, q) seen twice, not only twice for different bodies. The old root `d15925c4…56654` is marked "superseded: committee key 0 burned at q = 3 by the test design; do not trust the old pinned root" in [`data/superseded-v1/SUPERSEDED.json`](data/superseded-v1/SUPERSEDED.json). |
| **Fee sentence.** The headline said every transaction was charged 0.000078628 GEN. In the first run, the non-LLM transactions were charged 78,628 Gwei, but the three LLM `decide` transactions were charged 78,648 to 235,968 Gwei. | The headline and key-numbers table now give the two ranges separately, from this run's raw receipts (verified by `verify.py`). |
| **CNSA 2.0 citations.** The category timeline was attributed to NSA's FAQ, and the Limits section suggested HSS. | The timeline is now cited to NSA's September 2022 CNSA 2.0 advisory, the algorithm list to the CNSA 2.0 FAQ v2.1 (December 2024), which states that **HSS and XMSS^MT are not allowed**. The HSS suggestion is replaced (Limits). |
| Smaller items | The offline-check time is now quoted from [`data/summary.json`](data/summary.json) (the first README said 90 ms; that run's summary recorded 127.1 ms). NIST IR 8547's final tables are now quoted instead of a hedge. The README now says that no published test vector covers the production parameter set (N24/W8), and the production signatures are now also cross-verified with an independent library, pyhsslms. Sibling-study notes updated (pq-verify-cost, pq-key-registry, pq-agent-identity are published). "24 places" now reads "24 inventoried items". |

**Can a GenLayer verdict (a court-style ruling, an oracle answer, a payment adjudication) still be proven authentic in 2040, when the signatures that protect it today may be forgeable? Today, no: the public stack has 24 inventoried items where cryptography is used, and every one that authenticates something and names its algorithm is elliptic-curve or pairing based (ECDSA on secp256k1 for accounts, votes, operator registration and node HTTP signatures; an ECVRF for committee randomness; BLS on the data-availability committee; the same on Ethereum underneath). A verdict carries no signature of its own; its integrity is the chain's. This study adds a second, hash-based record next to it. An Intelligent Contract keeps verdicts in a SHA-256 hash chain, and a 2-of-3 committee co-signs each receipt with LMS (NIST SP 800-208, the SHA-256/192 parameters NSA's CNSA 2.0 recommends). The contract verifies those signatures inside GenVM before storing them, and refuses a reused one-time key; a verifier pins one value that binds the committee's keys, threshold and size. On studionet all 13 co-signed verdicts verified in GenVM, all 6 forged or broken co-signatures were rejected on chain, and all 16 receipt bundles check offline, with no ECDSA and no network, in 72.0 ms (recorded run). A co-signature costs 1,021 bytes (65 for ECDSA, 3,732 for ML-DSA-44 with its key), and on studionet it cost nothing extra: every non-LLM transaction, with or without co-signatures, was charged 78,628 Gwei; the three LLM verdicts were charged 78,648 to 78,652 Gwei.**

Date: December 4, 2026 (UTC). Author: 3books / ForeignRiches Capital, Clarke validator operator. Network: GenLayer studionet (chain 61999), contract `0x32EDD38aaeE06D1b97Df2BCC24E59D9Ce72cdF5F` (receipt format v2). **Committee pin (pin this):** `715a5d8b601a86726ba15b17d1baf931e8539836f90f4945bc629e9a494cb1ac` = H(root, threshold 2, size 3), with root `f54200bc34a62be0866c6fb746aecb50a2fd347debee15d2304d17ae9ea799df`. The first run's root `d15925c4…56654` is superseded and must not be trusted (Corrections). Code: [`qdv/`](qdv/) (Python, standard library), contract [`contracts/pq_verdict_registry.py`](contracts/pq_verdict_registry.py), [`scripts/`](scripts/). Data: [`data/`](data/), headline numbers in [`data/summary.json`](data/summary.json). Checks: [`verify.py`](verify.py) (independent re-derivation, standard library only), [`tests/`](tests/) (42 offline tests), [`scripts/crosscheck_pyhsslms.py`](scripts/crosscheck_pyhsslms.py) (third-party LMS library), [`MANIFEST.json`](MANIFEST.json) (SHA-256 of every data and code file), and an independent red-team review (Corrections).

## Key numbers

| What | Number | Kind |
|---|---:|---|
| Cryptographic uses inventoried in the public stack ([`data/inventory.csv`](data/inventory.csv)) | **24** | read from code, ABI and docs |
| ...that authenticate something and fall to a quantum computer running Shor's algorithm (forgery) | 15 | classified |
| ...of those, high impact: account transactions (py, js), operator key on chain, consensus votes, committee randomness, release signing, settlement, Ethereum, verdict records | **9** | classified |
| ...confidentiality only, "harvest now, decrypt later" (validator TLS to LLM providers, keystores, RPC key, vote commit) | 5 | classified |
| Post-quantum key exchange offered by GenVM's TLS for LLM and web calls (rustls 0.23.38, ring provider, v0.3.0-rc7) | **none** (X25519, P-256, P-384) | read from Cargo.lock + rustls docs |
| CBOM: CycloneDX 1.6, components / cryptographic assets / schema errors ([`data/cbom.cdx.json`](data/cbom.cdx.json)) | 25 / 18 / **0** | validated against the official schema |
| LMS implementation vs published vectors: RFC 8554 App. F HSS cases; NIST ACVP keyGen, sigGen, sigVer | **2/2; 9/9, 20/20, 8/8** | tested (none covers the production set N24/W8; see section 2) |
| Production co-signatures also verified by an independent library (pyhsslms 2.0.1); tampered signature rejected | **43 of 43**; yes | cross-checked |
| Studionet transactions (budget 45): production deployment 38 (deploy, 3 LLM verdicts, 13 recorded verdicts, 21 attaches or anchors); separate leaf-reuse test deployment 5 | **43** | sent |
| Co-signed verdicts verified **inside GenVM** before storage / anchored as a hash only | **13** / 3 | on chain |
| Broken co-signatures rejected on chain: below threshold, flipped bit, wrong verdict, key outside committee, one key claimed twice, reused one-time key (test committee) | **6 of 6** | on chain, each with the intended error |
| ...the same 6 detected offline by the bundle checker | 6 of 6 | offline |
| Receipt bundles that check offline with no network and no ECDSA / hash chain equals the contract's head | **16 of 16** / yes | `verify.py` (own LMS code) and `qdv` |
| Production LMS signatures ever published (accepted and rejected transactions) / leaves with two different signatures | 50 / **0** | audited from raw calldata |
| LMS public key / signature / co-signature with key and Merkle proof (LMS_SHA256_M24_H10, LMOTS_SHA256_N24_W8) | 48 / **900** / 1,021 bytes | exact |
| Same, for comparison: ECDSA signature; ML-DSA-44 signature + key; SLH-DSA-SHA2-128s signature | 65; 2,420 + 1,312; 7,856 bytes | exact |
| Signatures per co-signer key / key generation / sign / verify (CPython) | 1,024 / 3.7 s / 2.6 ms / 3.1 ms | measured |
| Fee charged on studionet: every non-LLM transaction (`deploy`, `record`, `attach` with 1 to 3 co-signatures at up to 6.2 KB calldata, `anchor`, rejected attaches) / the 3 LLM `decide` transactions | **78,628 Gwei** (40 of 40) / 78,648 to 78,652 Gwei | measured, all 43 receipts |
| Storage fee charged, any transaction | 0 | measured |
| Leader execution time, median: `record` / `attach` with 3 GenVM-verified co-signatures | 220 / 265 ms | studionet receipts (noisy) |

## How this differs from existing kit work

| Study | What it asks | Relation to this one |
|---|---|---|
| [quantum-exposure](../quantum-exposure/) | Which **on-chain addresses** on chain 4221 have exposed public keys, and how much stake sits behind them | Complementary. That study counts keys on chain; this one inventories **where cryptography sits in the software** (SDKs, CLI, GenVM, Studio, docs) and adds a working mitigation for one class of data, verdict records. One finding here refines it: the 0.19.x staking ABI stores the operator's secp256k1 public key in the validator wallet at join (row A6), so an operator key can be exposed before its first transaction. I could not read chain 4221 from this sandbox to confirm which deployments use that ABI. |
| [glevidence](../../integrations/glevidence/) | Makes the **evidence** a verdict was judged on durable (consensus on a SHA-256 snapshot hash) | Complementary. glevidence makes the input durable; this makes the **authentication of the output** durable. A bundle here can carry glevidence's evidence hash in its `detail` field. |
| [proof-of-model](../proof-of-model/) | Which AI model actually answered | No overlap in question. Shared design idea: a verifier that needs nothing but saved data. |
| [verdict-relay](../../integrations/verdict-relay/) | Carries finalized verdicts to EVM chains with k-of-n **ECDSA** (EIP-712) relayer signatures | Same k-of-n shape, different purpose and scheme: relay is for acting on a verdict now; this is for proving it later without ECDSA. |
| [pq-verify-cost](../pq-verify-cost/), [pq-key-registry](../pq-key-registry/) (published sibling studies) | The compute cost of verifying Lamport, WOTS+, XMSS, SLH-DSA and ML-DSA inside GenVM; a registry that binds post-quantum keys (LMS, ML-DSA-44, SLH-DSA) to validators ahead of a switch | Overlap in tools, not in question. For the **cost of PQ verification inside GenVM**, defer to pq-verify-cost: this study measured only the fee and leader time of its own transactions. For **binding a PQ key to a validator**, defer to pq-key-registry. New here: the stack inventory, the CBOM, the standards roadmap, and a verdict-receipt format with a hash chain, pinned threshold co-signatures, on-chain one-time-key reuse detection, and offline bundles. |
| [pq-agent-identity](../../integrations/pq-agent-identity/) (published) | Quantum-safe ERC-8004 agent identities with an on-chain LMS binding and a cutoff | Same LMS family, different object: identities there, verdict records here. |
| [pq-committee-vrf](../pq-committee-vrf/) (published) | A hash-only committee draw verified in GenVM | Addresses row B4 below (committee randomness), which this study only inventories. |

## In plain language

A digital signature proves who approved something. Most blockchains, GenLayer included, use elliptic-curve signatures (ECDSA). A large enough quantum computer running Shor's algorithm could work out an elliptic-curve private key from its public key and then sign anything as that key. No such machine is known to exist, and this study makes no prediction about when or whether one will. Two different risks follow if one is built:

- **Forgery.** New signatures that look valid. For a verdict, the worry is not that today's record changes; it is that in 2040 nobody can tell a genuine 2026 ruling from a well-forged one, if the only proof is an ECDSA signature or a chain secured by ECDSA and BLS.
- **Harvest now, decrypt later.** Encrypted traffic recorded today could be decrypted then. This matters for secrets (API keys, private prompts), not for signatures.

**Hash-based signatures** rest only on the strength of a hash function such as SHA-256, the most conservative assumption on offer. **LMS** (Leighton-Micali) is one: NIST approves it in SP 800-208, and NSA's CNSA 2.0 lists it for software and firmware signing. Its catch is that each key is really 1,024 one-time keys, and using one of them twice weakens the key. The signer must keep a counter and never roll it back. That is why the contract here records every one-time key it has seen and refuses a second use.

A **CBOM** (cryptographic bill of materials) is a machine-readable list of every cryptographic algorithm, key and protocol a system uses. U.S. federal migration programmes start from one (section 3).

## 1. Readiness audit: where cryptography sits in GenLayer's public stack

**Sources read** (all public):

| Component | Revision |
|---|---|
| genlayer-py | 0.19.2 from PyPI (installed), and git `genlayerlabs/genlayer-py@38dc2bec` (2026-12-01) |
| genlayer-js | 2.2.0 from npm (tarball sha256 `ad596016…a64d58`), and git `@1b7f50a3` |
| genlayer CLI | 0.40.3 from npm (sha256 `25cca14c…abb56`), git `@3396474b`; its keystore dependency ethers 6.17.0 |
| GenVM | tag `v0.3.0-rc7` = `b84d5b83`, the version this kit pins elsewhere |
| GenLayer Studio | git `@c9407295` |
| Docs | docs.genlayer.com pages on transaction signing, validators, protocol randomness, rollup integration and the validator setup guide, read 2026-12-04; Arbitrum's AnyTrust page; ethereum.org's quantum-resistance page |
| Not public | the genlayer-node source (only its docs) |

**Classification.** *Exposure*: forgery (Shor breaks the key, so new valid signatures can be made), hndl (confidentiality of recorded traffic or files), hash (only generic Grover-type speed-ups apply). *Lifetime*: how long the protected thing must stay trustworthy. *Migration*: Easy, Moderate or Hard, and who controls it. Full table with file and line evidence: [`data/inventory.csv`](data/inventory.csv).

| ID | Where | Primitive | Protects | Exposure | Impact | Migration |
|---|---|---|---|---|---|---|
| A1, A2 | genlayer-py, genlayer-js: every deploy and write | ECDSA secp256k1 | the sender's authority, while the account controls anything | forgery | **High** | Hard: chain-level account abstraction |
| A3 | genlayer-js `cancelTransaction` → Studio | EIP-191 over keccak("cancel_transaction" ‖ hash) | that only the sender cancels | forgery | Low (minutes) | Easy once accounts have a PQ key |
| A4 | Studio upgrade endpoint | EIP-191 over keccak(contract ‖ nonce ‖ code hash) | contract code on Studio | forgery | Medium | Easy |
| A5 | operator registration (py, js, CLI) | EIP-191 proof of possession, domain `GenLayer/operatorPubKey/proof-of-possession/v1` | binding operator key to validator | forgery | Medium | Moderate: the proof is already versioned |
| A6 | validator wallet ABI (genlayer-py 0.19.2) | secp256k1 public key stored on chain; `operatorKeyAt` keeps history | which key may act as operator, per point in time | forgery | **High** | Moderate: a PQ key slot fits the existing per-generation design |
| A7, B1 | CLI keystore, node `operator.json` | scrypt (N = 2^17) + AES-128-CTR (Web3 v3) | keys at rest | hndl | Low: the bound is the password | Easy (AES-256) |
| B2 | consensus votes (docs: proposal, commit, reveal transactions) | ECDSA operator account | every vote | forgery | **High**: hot key, signs constantly | Hard: votes are chain transactions |
| B3 | vote commit ("encrypted vote") | not named | vote secrecy for one round | hndl | Low: revealed minutes later | none needed |
| B4 | protocol randomness (docs: ECVRF, consensus v0.6) | ECVRF keyed by the registered operator key | fair committee draws | forgery | **High** | Hard: no standard PQ VRF exists |
| B5 | GenVM web module | RFC 9421 HTTP signatures, `ES256K` | that a request came from a node for a transaction | forgery | Low | Easy-Moderate: RFC 9421 is algorithm-agile |
| B6 | GenVM LLM and web calls | TLS 1.3, rustls 0.23.38, ring provider: X25519, P-256, P-384 | API keys, prompts, responses | **hndl** | Medium | Easy-Moderate: rustls's aws-lc-rs provider offers X25519MLKEM768 |
| B7 | GenVM executor | SHA3-256 | determinism of results | hash | Low | none needed |
| B8 | node RPC access key (Conduit) | header over TLS | credential | hndl | Low | rotate; PQ TLS |
| B9 | node release signing (docs) | cosign + Sigstore bundle over SHA256SUMS; algorithm not stated in the docs | every binary validators run | forgery | **High**: artefacts live for years | Moderate: LMS/XMSS co-signing is possible today |
| B10 | protocol manifest download (docs) | TLS only; the docs give no checksum or signature (the node does check the manifest against its configured consensus address and chain id) | which contracts a node trusts | forgery | Medium | Easy: sign it like the releases |
| B11 | Docker image pins | SHA-256 digests | image integrity | hash | Low | none needed |
| C1 | settlement: Arbitrum Orbit assertions to Ethereum | ECDSA parent-chain accounts | withdrawals and messages | forgery | **High** | Hard: Offchain Labs and Ethereum |
| C2 | data availability (AnyTrust committee) | BLS12-381 aggregate signatures | batch availability | forgery | Medium: Arbitrum's docs say the committee can withhold data but cannot forge transactions | Hard: outside GenLayer |
| C3 | Ethereum itself | ECDSA, BLS, KZG | everything settled | forgery | **High** | Ethereum's roadmap |
| C4 | Intelligent Contract verdicts | **no record-level signature**; integrity = B2 + C1-C3 | what was decided | forgery | **High**: verdicts must stay checkable for years | Easy as defence in depth (section 2); full fix needs B2 and C1-C3 |
| C5 | addresses, selectors, storage | keccak-256 | hides unused public keys | hash | Low | none needed |
| A8 | CLI OS keychain cache of an unlocked key | (not a quantum issue; listed for completeness) | | none | Low | n/a |

**What the audit shows.**

- **Every authentication path is elliptic-curve or pairing based, and three of the high-impact ones are outside GenLayer's control** (C1 to C3: Arbitrum and Ethereum). GenLayer cannot finish a migration alone, which makes record-level, scheme-agnostic protection (section 2) the one piece it can deploy now without waiting.
- **The fastest wins are confidentiality and supply chain, not consensus.** B6 is a dependency switch (rustls already ships an ML-KEM hybrid in its other provider), and B9/B10 can carry an LMS co-signature beside the existing cosign signature. Those three are also the categories governments put first (section 3).
- **The design already has hooks a migration needs.** The operator-registration proof is versioned (`.../v1`), the wallet keeps a key per generation with `operatorKeyAt`, and the operator can be rotated. A post-quantum key slot is an extension of an existing pattern, not a redesign.
- **Committee randomness (B4) is the hardest item.** No NIST-standard post-quantum VRF exists. It needs research, not a library upgrade.

**Grades of evidence.** Rows marked `code` or `abi` were read in source at the pinned revision; `doc` rows are what the documentation states; B4's curve is my inference (the docs do not name it; the operator key it binds to is a secp256k1 point, row A6). For B6 I read the lockfile, not a running node: a node built differently could link another TLS provider.

## 2. The prototype: LMS co-signed verdict receipts

### Design

1. **Committee and pin.** Three co-signers each hold an LMS key (`LMS_SHA256_M24_H10` with `LMOTS_SHA256_N24_W8`: SHA-256/192, 1,024 signatures per key). The committee root is a Merkle root over their public keys (domain-separated SHA-256; the leaf level is padded to a power of two with a distinct EMPTY leaf, never a copy of a real one; a repeated key is refused). The **pin** binds root, threshold (2) and size (3): `SHA-256("GLQDV/v2/committee-pin\0" ‖ root ‖ u16 threshold ‖ u16 size)`. The contract is deployed with root, threshold and size and stores the pin. The pin is the one thing a future verifier must obtain from somewhere other than the chain; it is printed at the top of this README and in [`data/committee.json`](data/committee.json).
2. **Verdict → receipt body.** `record()` (deterministic) or `decide()` (an LLM YES/NO verdict under GenLayer consensus) stores the verdict and builds a canonical JSON receipt body (format `v: 2`): chain id, contract, sequence number, SHA-256 of the verdict, the previous body's hash (a hash chain), the committee root, pin, threshold and size, and the transaction time. Each body links to the last, so a removed or reordered verdict is detectable offline.
3. **Co-sign.** After the verdict is decided, co-signers read the body and sign `GLQDV/v2/verdict-receipt\0 ‖ canonical(body)` with LMS. Each co-signature carries the signer's index, public key, Merkle path and signature: 1,021 bytes.
4. **`attach()` verifies in GenVM.** In deterministic Python (`hashlib` only), the contract checks, against the threshold and size stored at deployment (never values from a body), each key's Merkle path to the committee root, each LMS signature (RFC 8554 Algorithm 6), distinct indices and distinct keys, the threshold, and that no (key, one-time-key index `q`) was used before for a different verdict. Only then does it store the bundle's hash and the `(index, q)` list. `anchor()` is the cheaper alternative: store a hash of the bundle, verify nothing.
5. **Offline, years later.** [`qdv/receipt.py`](qdv/receipt.py) `check_chain()` or [`verify.py`](verify.py) takes the bundles in [`data/bundles/`](data/bundles/) and the pinned parameters, recomputes the pin, and checks everything above with the pinned threshold and size, plus any (key, q) appearing twice. No network, no ECDSA, no GenLayer SDK.

```
verdict ──► record()/decide() ──► body_n = {…, verdict_sha256, prev = H(body_{n-1}), committee_root, committee_pin}
                                          │
             co-signer i (LMS, offline) ──┴─► sig_i over body_n ──► attach(): Merkle ✓ LMS ✓ stored threshold ✓ leaf unused ✓
                                                                     │
  2040: bundle {body, verdict, cosigs} + pinned (root, threshold, size) ──► check: pin + hashes + LMS + Merkle + chain, no ECDSA
```

**Why LMS and these parameters.** SP 800-208 approves LMS and XMSS (and their multi-tree forms HSS and XMSS^MT); CNSA 2.0 allows only single-tree LMS and XMSS, for software and firmware signing, and recommends LMS with SHA-256/192 (FAQ v2.1), which is the M24/N24 family used here (typecodes 0x0B and 0x08 from RFC 9858, per the IANA registry). LMS verification needs only SHA-256, which GenVM's Python already has, so the contract can check it on chain. SLH-DSA (FIPS 205, stateless) would avoid the state problem; I did not implement it, but I measured a third-party implementation for comparison and checked that implementation against NIST's ACVP vectors (42 of 42). ML-DSA (FIPS 204) is likewise in the comparison table only.

**Implementation and test vectors.** [`qdv/lms.py`](qdv/lms.py) is written from RFC 8554, with standard library only. It passes RFC 8554 Appendix F test cases 1 and 2 (two-level HSS) and the NIST ACVP LMS sample vectors: keyGen 9 of 9 (this checks the pseudorandom key derivation from SEED and I), sigGen 20 of 20 (verification of NIST's signatures), and sigVer 8 of 8, including the cases where the message, signature or header is modified. The contract's verifier is a separate copy; the tests run it outside GenVM on the same vectors. [`verify.py`](verify.py) contains a third, independently written LMS verifier and checks it on the same RFC and ACVP vectors before using it. **No published vector covers the production set**: RFC 8554 Appendix F uses n = 32, and the ACVP samples use N24 with W1 and W2 only, so the W8 path is covered only through the shared code. To close that gap, every production co-signature (43 of 43) was also verified with an independent third-party library, pyhsslms 2.0.1 ([`data/pyhsslms_crosscheck.json`](data/pyhsslms_crosscheck.json)), which also rejects the tampered one. Key generation follows the pseudorandom method of RFC 8554 Appendix A, which the ACVP keyGen vectors exercise. The per-signature randomiser `C` is a PRF of the secret seed (my choice; the standard asks only that it be unpredictable). The signer writes the next index to disk, with fsync, before it returns a signature, the order SP 800-208 section 8.1 asks for.

### Results on studionet

43 transactions in all (budget 45), one throw-away sender, two deployments of the same contract source. Every hash is in [`data/tx_log.jsonl`](data/tx_log.jsonl) and [`data/tx_table.csv`](data/tx_table.csv). The full transactions are in [`data/txs/`](data/txs/).

| Step | Transactions | Outcome |
|---|---:|---|
| Deploy production registry (`0xea0d3ba9…9bd70`) | 1 | pinned root, threshold 2, size 3 |
| `decide`: 3 LLM verdicts (delivery deadline, wrong item shipped, SLA uptime) | 3 | YES, NO, YES; validators agreed |
| `record`: deterministic verdicts v-01 to v-13 | 13 | stored; hash chain seq 0 to 15 |
| `attach` with 3 co-signatures (3 LLM verdicts, v-05 to v-08) / 2 co-signatures (v-01 to v-04, v-09, v-10) | 7 / 6 | all verified in GenVM and stored |
| `anchor` (hash of a 3-co-signature bundle, no verification), v-11 to v-13 | 3 | stored |
| **Negative cases on the production committee** | 5 | **all rejected**, each by the intended check |
| Separate **leaf-reuse test deployment** (`0x7965cc2f…c7590`), one-key TEST committee: deploy, record r-01 and r-02, attach r-01, then the reuse attempt on r-02 | 5 | reuse **rejected** |

| Negative case | On chain (leader error) | Offline checker |
|---|---|---|
| 1 co-signature, threshold 2 | `rejected: below threshold` | 1 valid co-signature, pinned threshold 2 |
| One bit flipped inside a co-signer's LM-OTS chain values | `rejected: invalid LMS signature` | signer 1: LMS signature invalid |
| Valid signatures, but over a different verdict's body | `rejected: invalid LMS signature` | both signatures invalid for this body |
| A valid LMS key outside the committee claiming slot 2 | `rejected: key not in committee` | signer 2: key not in committee |
| One key counted twice: key 2's signature presented again as slot 3 (the red-team's attack B) | `rejected: duplicate signer` | duplicate signer 3 |
| Test committee: a valid signature from a one-time key already used for r-01 (simulated counter rollback) | `rejected: LMS leaf already used for r-01` | LMS leaf reused: q = 0 appears twice |

The last case shows why the on-chain record matters even though authenticity does not depend on the chain. A reused one-time key produces a signature that verifies on its own: the contract's leaf map, or the offline check for any (key, q) seen twice, is what catches it. That transaction deliberately burned leaf 0 of the **test** key `qdv-v2-reusetest-lms-0`; that key belongs to a one-key committee on its own deployment, shares nothing with the production committee, and is marked test-only in [`data/reuse_test/committee.json`](data/reuse_test/committee.json). No other negative case publishes a second signature from any leaf: across all 50 production signatures in the calldata of accepted and rejected transactions, every leaf carries exactly one signature (49 distinct leaves; the duplicate-key case repeats one signature byte for byte) ([`data/leaf_audit.json`](data/leaf_audit.json)).

**Offline.** 16 of 16 bundles pass against the pinned parameters; the hash chain ends at the contract's `head()` (`825fb5e3…99af0`); the `(index, q)` pairs the contract stored equal those inside the signatures. Checking all 16 took 72.0 ms in CPython in the recorded run ([`data/summary.json`](data/summary.json), `offline_check_ms_all_bundles`; timings vary by machine). `verify.py` repeats this with its own LMS and Merkle code, rebuilds the root and pin from the public keys, and confirms that the contract file is byte-identical to the source of both deployments.

### Cost

| | Bytes | Fee charged (studionet) | Leader time, median |
|---|---:|---:|---:|
| `record` (verdict, no signature) | 125 calldata | 78,628 Gwei | 220 ms |
| `attach`, 2 co-signatures, verified in GenVM | 4,109 calldata (2,043-byte bundle) | 78,628 Gwei | 258 ms |
| `attach`, 3 co-signatures, verified in GenVM | 6,151 calldata (3,064-byte bundle) | 78,628 Gwei | 265 ms |
| `anchor` (bundle hash only) | 89 calldata | 78,628 Gwei | 214 ms |
| `decide` (LLM verdict) | 202 calldata | 78,648 to 78,652 Gwei | 2,172 ms |

- **On studionet the co-signature was free.** All 40 non-LLM transactions were charged exactly 78,628 Gwei; the 3 LLM `decide` transactions 78,648 to 78,652 Gwei. Studionet's fee follows the proposal receipt (`receiptGasPrice × 314,512` gas for a 1,032-byte receipt, plus 16 gas per extra receipt byte; the LLM receipts were 1,037 and 1,038 bytes), and neither calldata size nor GenVM compute entered it. The storage bucket was 0 in all 43. This matches what [fee-estimate-accuracy](../fee-estimate-accuracy/) found. It is a property of studionet's current fee policy (which lists a `calldata_gas_per_byte` of 16 that did not show in these charges), not a promise about mainnet or Bradbury.
- **Verification time is within noise of the leader's overhead.** Verifying 3 LMS signatures in CPython takes about 9 ms; on studionet the median leader time of a 3-signature `attach` was 45 ms above a `record`, with 207 to 496 ms of spread across calls of the same kind. I did not isolate GenVM's per-signature compute; the [pq-verify-cost](../pq-verify-cost/) study measures that directly.
- An LLM verdict can cost more when consensus rotates the leader: in the superseded first run, one `decide` was charged 235,968 Gwei (two rotations). No rotation happened in this run.

**Sizes and speed against other schemes** ([`data/bench.csv`](data/bench.csv); CPython on this sandbox, single thread; sizes exact, times indicative):

| Scheme | Public key | Signature | Sign | Verify | Signatures per key |
|---|---:|---:|---:|---:|---:|
| ECDSA secp256k1 (today) | 64 (recovered, not sent) | 65 | 2.1 ms | 6.5 ms | unlimited |
| **LMS SHA-256/192, H10, W8 (this prototype)** | **48** | **900** | 2.6 ms | 3.1 ms | **1,024** (stateful) |
| LMS SHA-256/192, H10, W4 | 48 | 1,500 | 0.2 ms | 0.2 ms | 1,024 |
| LMS SHA-256, H10, W8 | 56 | 1,452 | 2.5 ms | 2.5 ms | 1,024 |
| ML-DSA-44 (dilithium-py, pure Python) | 1,312 | 2,420 | 31 ms | 8.2 ms | unlimited |
| ML-DSA-87 (CNSA 2.0's level) | 2,592 | 4,627 | 57 ms | 15 ms | unlimited |
| SLH-DSA-SHA2-128s (slh-dsa 0.2.5) | 32 | 7,856 | 1,962 ms | 1.5 ms | unlimited |
| SLH-DSA-SHA2-128f | 32 | 17,088 | 79 ms | 4.1 ms | unlimited |

With W8, the co-signature is smaller than any stateless post-quantum option and cheap to verify. The price is state: 1,024 receipts per key, and a counter that must never go backwards.

## 3. Roadmap: GenLayer post-quantum migration mapped to standards and deadlines

**What each source says** (fetched for this study; paraphrased):

| Source | What it sets |
|---|---|
| NIST FIPS 203, 204, 205, all published **August 13, 2024** | ML-KEM (key establishment; ML-KEM-512/768/1024), ML-DSA (signatures), SLH-DSA (stateless hash-based signatures, from SPHINCS+) |
| NIST SP 800-208, **October 2020** | LMS, HSS, XMSS and XMSS^MT. Key generation and signing must happen in hardware modules that do not export secret keys (FIPS 140 Level 3 or higher, section 8.1). A module must update the stored index before it releases a signature. Reusing a one-time key makes forgery feasible. Intended for long-lived uses such as firmware that cannot easily change scheme later. |
| NSA, "Announcing the Commercial National Security Algorithm Suite 2.0" (Cybersecurity Advisory U/OO/194427-22, PP-22-1338), **September 2022** | The **timeline by category**, "support and prefer by" / "exclusively use by": software and firmware signing 2025 / 2030; web browsers, servers and cloud services 2025 / 2033; traditional networking equipment 2026 / 2030; operating systems 2027 / 2033; niche equipment 2030 / 2033; custom and legacy applications updated or replaced by 2033. Goal: national security systems quantum-resistant by **2035**. (NSA's PDF did not load from here; I read NSA's September 7, 2022 announcement and IPA's published translation of the advisory.) |
| NSA, "The Commercial National Security Algorithm Suite 2.0 and Quantum Computing FAQ", **version 2.1, December 2024** (U/OO/194427-22, PP-24-4014) | The **algorithms**: ML-KEM-1024, ML-DSA-87, AES-256, SHA-384/512, and LMS (all parameters; SHA-256/192 recommended) and XMSS, from SP 800-208. "The multi-tree algorithms HSS and XMSS^MT are not allowed." Dates: new NSS acquisitions CNSA 2.0 compliant from January 1, 2027; equipment that cannot support CNSA 2.0 phased out by December 31, 2030; CNSA 2.0 algorithms mandated by December 31, 2031. |
| Executive Order 14412, signed **June 22, 2026** (Federal Register 2026-12909) | For agency high value assets and high impact systems: post-quantum key establishment by **December 31, 2030**, post-quantum digital signatures by **December 31, 2031**. CISA, with NIST, to publish minimum elements for a cryptographic bill of materials within 270 days. A proposed rule requiring covered contractors to comply with NIST FIPS, including the PQC algorithms, by December 31, 2030. |
| OMB M-26-15, **June 24, 2026** | Agency plans were due October 22, 2026. Phases: 1 (2026-2027) strategy and inventory; 2 (2027-2028) pilots; 3 (2028-2030) prioritised migration, including key establishment; 4 (2031) signature migration; 5 (2035) full migration. Inventory should feed a central **CBOM**; crypto-agility is required in phases 3 and 4; TLS 1.3 by January 2, 2030; hybrid schemes optional. |
| NIST IR 8547 (final), **October 2026** ([PDF](https://nvlpubs.nist.gov/nistpubs/ir/2026/NIST.IR.8547.pdf)) | Transition to PQC standards. Table 2: quantum-vulnerable digital signatures (ECDSA, EdDSA, RSA) **deprecated after 2030, disallowed after 2035**. Table 4: quantum-vulnerable key establishment (finite-field and elliptic-curve DH and MQV) **deprecated after 2030, disallowed after 2035**; section 4.1.2 states the same for all quantum-vulnerable key establishment. Every row carries the same two dates, independent of security strength. |

**Industry context** (each from the named source): Ethereum plans leanXMSS hash-based signatures for validators, signature agility for accounts through EIP-8141, and core post-quantum infrastructure "approximately 2029" (ethereum.org, updated October 23, 2026). NEAR merged NEP PR #645 on July 21, 2026, adding ML-DSA-65 transaction signatures at protocol version 85. Algorand's state proofs use Falcon signatures (Algorand specs). Solana's Anza and Firedancer client teams chose Falcon and opened implementation PRs (Solana, April 27, 2026); that post does not say Falcon is live on a testnet, so I do not claim it.

**A phased plan for GenLayer.** This is a proposal from the audit, not a design. Owners and feasibility are the team's to judge. Row IDs refer to section 1.

| Phase (aligned with M-26-15) | GenLayer actions | Standard | Benchmark date it lines up with |
|---|---|---|---|
| **0. Inventory (now to 2027)** | Publish and maintain a CBOM (this one is a start: [`data/cbom.cdx.json`](data/cbom.cdx.json)); name a PQ migration owner; decide where keys and signature sizes will live (the size table in [quantum-exposure](../quantum-exposure/) and section 2 here) | CycloneDX 1.6 CBOM; CISA CBOM minimum elements when published | M-26-15 phase 1; EO 14412 CISA CBOM guidance within 270 days |
| **1. Quick wins (2027)** | B6: build GenVM's HTTP stack with a provider that offers X25519MLKEM768, and check which LLM providers negotiate it. B9/B10: add an LMS or XMSS co-signature to `SHA256SUMS` and sign the protocol manifest. A7/B1: offer an AES-256 keystore. | FIPS 203 (hybrid ML-KEM); SP 800-208; CNSA 2.0 lists AES-256 | CNSA 2.0 software/firmware signing "prefer by 2025"; EO key establishment 2030 |
| **2. Pilots (2027-2028)** | A5/A6: a PQ key slot next to the operator's ECDSA key, with a v2 proof of possession, tried on a young testnet first. C4: offer PQ co-signed verdict receipts as an opt-in library for contracts whose records must last (this prototype, audited and with keys in hardware). B2: trial vote authentication against a registered PQ key inside the consensus contract. | FIPS 204 / 205; SP 800-208 | M-26-15 phase 2 |
| **3. Prioritised migration (2028-2030)** | Make post-quantum key exchange the default on every node connection (B6, B8). Make PQ signatures mandatory for releases (B9). Move owner and operator authorisation onto the PQ slot through account abstraction, as Arbitrum and Ethereum (C1, C3) make it possible. | FIPS 203; crypto-agility | EO 14412: key establishment by **Dec 31, 2030**; CNSA 2.0: software signing exclusively by **2030**; NIST IR 8547: ECDSA and ECDH deprecated after **2030** |
| **4. Signatures (2031)** | Retire ECDSA authorisation paths that a PQ path has replaced (a key that still works is still exposed). Votes, proofs of possession and upgrade authority all PQ. Replace the ECVRF (B4) with whatever post-quantum VRF research has produced, or with a hash-based commit-reveal fallback. | FIPS 204 / 205 | EO 14412: signatures by **Dec 31, 2031**; M-26-15 phase 4 |
| **5. Completion (2033-2035)** | Remaining dependencies (C1 to C3) follow Arbitrum and Ethereum. | | CNSA 2.0: 2033 for web and cloud, 2035 overall; M-26-15 phase 5 (2035); NIST IR 8547: quantum-vulnerable signatures and key establishment disallowed after **2035** |

**What the prototype does and does not change.** It protects one class of data, verdict records, against future signature forgery, now, without waiting for any phase above. It does not make transactions, votes, stake or settlement quantum-safe, and it does not stop anyone forging a *new* verdict through a broken ECDSA key; it lets a future reader tell which records the committee attested when they were made.

## Limits, and the strongest case against this design

The red-team review argued that the prototype moves the problem rather than solving it. That argument is largely right, and it belongs here, not in a footnote:

- **Trust moves to long-lived LMS seeds.** Whoever holds a threshold of the committee's seeds can produce valid receipts for any body, including a complete alternative history, at any time, today or in 2040. The receipts are therefore only as durable as the seeds' secrecy and the co-signers' honesty, for as long as anyone may need to check a receipt. Here the three seeds are software keys on one machine, held by one person: that measures the mechanism but is **not** a k-of-n trust model, and SP 800-208 requires key generation and signing inside FIPS 140 Level 3 hardware modules that do not export keys. A real deployment needs separate organisations, hardware modules, and a key-retirement policy.
- **No trusted timestamp.** An LMS signature says nothing about when it was made. `recorded_at` and the hash chain are the chain's claims, which are exactly what a future ECDSA break would make doubtful. A reader in 2040 cannot tell a co-signature made in 2026 from one made later by someone who obtained the seeds. Independent time evidence (for example RFC 3161 timestamps, or the chain head and pin published periodically in places outside this chain) would narrow that gap; this prototype has none.
- **Root authenticity rests on GitHub.** A verifier must get the pin from somewhere it trusts: this README, the repository history, a copy kept elsewhere. Today that means GitHub and its TLS and commit signatures, which are themselves classical cryptography. The on-chain copy is only as strong as the chain's own signatures. The pin should be published in several independent places early.
- **Consensus and settlement exposure is untouched.** If secp256k1 falls, an attacker can still forge accounts, votes, operator keys and settlement (rows A1, A2, A6, B2, C1, C3) and push new, fraudulent verdicts through the chain. Receipts only let a later reader tell which records the committee attested; they do not protect transactions, stake or the chain itself.
- **Statefulness.** LMS is safe only if no index is reused. The contract and the checkers detect reuse after the fact; they cannot stop a signer from leaking a second signature elsewhere. This study's own first run demonstrated the risk (Corrections). Each key also has a hard ceiling of 1,024 signatures. HSS would lift the ceiling but is not allowed under CNSA 2.0 (FAQ v2.1, which also excludes XMSS^MT); a CNSA-aligned design would rotate to fresh single-tree LMS (or XMSS) keys committed in advance, and SLH-DSA (FIPS 205, stateless, larger signatures) would remove the state altogether.
- **Fees are studionet's.** The flat fee reflects studionet's current policy. On a network that charges calldata or compute, a 3-signature `attach` carries about 6 KB of calldata, and verifying it takes up to about 6,640 SHA-256 calls per signature with W8 (about half that on average), so roughly 10,000 to 20,000 for three, and `anchor` would be the cheap alternative.
- **GenVM compute** was not isolated (leader time is noisy); see [pq-verify-cost](../pq-verify-cost/).
- **Audit scope.** Public code at the pinned revisions and public docs only; the node source is not public. B6 is read from GenVM's lockfile, not observed on a running node. Row A6 is read from the 0.19.2 ABI; I could not reach chain 4221's RPC from this sandbox to confirm which validator wallets implement it. The algorithm behind the docs' Sigstore signing (B9) is not stated there, and I did not establish it. The DAC's BLS scheme (C2) is from Arbitrum's documentation, not from GenLayer's deployed configuration.
- **Not constant-time, not audited.** `qdv/lms.py` is research code. Verification has no secret inputs, and verification is what the offline guarantee rests on. Published vectors do not cover the production parameter set; the pyhsslms cross-check is the substitute.
- **Comparison libraries** (dilithium-py, slh-dsa) are third-party; I checked slh-dsa against ACVP vectors and ML-DSA only by round trip.
- **Hash security.** SHA-256/192 gives a smaller margin than SHA-256; CNSA 2.0 recommends it for LMS, and the code also supports the M32 and SHAKE sets.

## Reproduce

```bash
./run_all.sh            # offline, about 10 s: [pyhsslms cross-check], inventory + CBOM, bundles + summary, MANIFEST, verify.py, pytest
./run_all.sh --bench    # also re-run the benchmarks (pip install dilithium-py slh-dsa into PYTHONPATH first)
./run_all.sh --live     # resume or re-run the studionet transactions (genlayer-py 0.19.x at /tmp/glv)
# optional third-party cross-check: pip install --target DIR pyhsslms==2.0.1; PYTHONPATH=DIR ./run_all.sh
```

The studionet runner is resumable: each job's transaction hash is logged before the runner waits for it, and a job with a logged hash is never sent again. Co-signature blobs are saved before sending, so a resumed run never spends a second one-time key on the same job. Throttle: one request every 2.5 s (at most 24 per minute), User-Agent `glkit-qdv/2.0`; budget 45 transactions. Keys live in `~/.config/glkit/keys.json` (roles `qdv-sender`, production `qdv-v2-lms-0..2`, `qdv-v2-lms-outsider`, test `qdv-v2-reusetest-lms-0`; the first run's `qdv-lms-*` roles are retired and the code refuses to sign with them) and are written only under an exclusive lock on `keys.json.lock`. The scripts never print them, and a scan of every file in this folder against keys.json finds none of them. Test vectors came from `cisco/hash-sigs@77688282` (RFC 8554 Appendix F as C arrays; rfc-editor.org was not reachable from the sandbox) and `usnistgov/ACVP-Server@c719d09b`; provenance and hashes are in [`data/vectors/`](data/vectors/).

## Verified vs not verified

| Claim | Status |
|---|---|
| LMS code matches RFC 8554 App. F (2 HSS cases) and NIST ACVP LMS keyGen / sigGen / sigVer | **Verified** (tests; `verify.py` with a separate verifier) |
| Production co-signatures valid under an independent library (pyhsslms) | **Verified** (43 of 43; no published vector covers N24/W8) |
| 13 co-signed verdicts verified in GenVM; 6 broken co-signatures rejected for the intended reason | **Verified** (raw transactions in `data/txs/`, rechecked by `verify.py`) |
| 16 bundles check offline without ECDSA or network against the pinned (root, threshold, size); chain head equals the contract's | **Verified** |
| The red-team's two forgeries against format v1 fail against v2 (offline and in the contract's code) | **Verified** (tests) |
| No production LMS leaf signed twice; the only burned leaf is the test committee's, by design | **Verified** (raw calldata, `verify.py`) |
| Contract file equals the source of both deployments | **Verified** (SHA-256) |
| CBOM is valid CycloneDX 1.6 | **Verified** (official JSON schema; a test confirms that the validator rejects a broken CBOM) |
| 78,628 Gwei for every non-LLM transaction, 78,648 to 78,652 Gwei for LLM verdicts, storage fee 0 | **Verified** for these 43 studionet transactions only |
| Inventory rows marked `code` / `abi` | Verified in source at the pinned revisions |
| Inventory rows marked `doc` | As documented; not observed on a running node |
| B4's ECVRF curve; A6 deployed on chain 4221; Sigstore algorithm (B9); TLS on a live node (B6) | **Not verified** (inference, or not reachable from here) |
| Standards and government dates in section 3 | Verified at the sources named; the CNSA 2.0 advisory via NSA's announcement and IPA's translation (NSA's PDF did not load) |
| Any statement about when a quantum computer will exist | **None made** |

## Sources opened for this study (December 4, 2026)

- NIST: FIPS 203, 204, 205 landing pages (csrc.nist.gov/pubs/fips/20x/final); SP 800-208 landing page and PDF (nvlpubs.nist.gov); NIST IR 8547 initial public draft and final landing pages, and the final PDF (nvlpubs.nist.gov/nistpubs/ir/2026/NIST.IR.8547.pdf).
- NSA: "The Commercial National Security Algorithm Suite 2.0 and Quantum Computing FAQ", version 2.1, December 2024 (media.defense.gov, CSI_CNSA_2.0_FAQ_.PDF); "NSA Releases Future Quantum-Resistant (QR) Algorithm Requirements for National Security Systems", September 7, 2022 (nsa.gov); the September 2022 advisory "Announcing the Commercial National Security Algorithm Suite 2.0" in IPA's published translation (ipa.go.jp).
- pyhsslms 2.0.1 (PyPI), used only for the cross-check.
- Executive Order 14412, Federal Register document 2026-12909 (federalregister.gov).
- OMB M-26-15, "Execution of the Migration to Post-Quantum Cryptography" (whitehouse.gov PDF).
- IANA, Leighton-Micali Hash-Based Signatures registry (typecodes; RFC 8554 and RFC 9858).
- CycloneDX: bom-1.6.schema.json from CycloneDX/specification@268705713f70.
- GenLayer docs: transaction encoding, serialization and signing; validators and validator roles; protocol randomness; rollup integration; validator setup guide (docs.genlayer.com).
- Arbitrum docs: AnyTrust protocol (docs.arbitrum.io).
- docs.rs: rustls 0.23.38 `crypto::ring::kx_group` and `crypto::aws_lc_rs::kx_group`.
- ethereum.org: roadmap, quantum resistance. NEAR: github.com/near/neps pull 645. Algorand: specs.algorand.co state proofs. Solana: solana.com/news/quantum-readiness.
