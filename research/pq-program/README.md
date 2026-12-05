# A post-quantum program for GenLayer: one sequenced roadmap built from the kit's seven verified post-quantum studies

> **Note for reviewers.** This is a synthesis, not new measurement. It sends no transactions, runs no new benchmark and adds no new external claim: every number below is read from a sibling study's own data file, and every standards date is one that [quantum-durable-verdicts](../quantum-durable-verdicts/) already read at its source. [`verify.py`](verify.py) re-reads each of those files and checks every cited value; [`data/claims_index.json`](data/claims_index.json) says where each number comes from. The roadmap is a proposal for the team to correct, not a claim about GenLayer's plans. GenLayer is not a federal system, so the federal dates are a benchmark, not an obligation. If the team sees an error or wants wording changed, I will correct it the same day: open an issue or message me on Telegram (@yoyofx333).

Date: December 4, 2026 (UTC). Author: 3books / ForeignRiches Capital, Clarke validator operator. Repository: `yoyoblair333-wq/clarke-validator-kit`, folder `research/pq-program/`. Sources: [quantum-exposure](../quantum-exposure/), [quantum-durable-verdicts](../quantum-durable-verdicts/) (as corrected; see its Corrections section), [pq-key-registry](../pq-key-registry/), [pq-verify-cost](../pq-verify-cost/), [pq-committee-vrf](../pq-committee-vrf/), [pq-vote-budget](../pq-vote-budget/), [pq-agent-identity](../../integrations/pq-agent-identity/), and [ethpq-judge-audit](../ethpq-judge-audit/) as context. Checks: [`verify.py`](verify.py) (standard library only), [`reproduce.py`](reproduce.py), [`MANIFEST.json`](MANIFEST.json).

## 1. Executive summary

**Where GenLayer stands.** Every place in GenLayer's public stack that authenticates something and names its algorithm uses elliptic-curve or pairing cryptography. The audit in quantum-durable-verdicts inventoried 24 cryptographic uses: 15 would fall to forgery by a quantum computer running Shor's algorithm, 9 of them high impact. On chain, the public key of every Bradbury and Clarke owner address is already recoverable from a past signature: 74 of 74 owner addresses, behind 100% of Bradbury's self-stake (testnet GEN). A public key is not a private key, and no study here predicts when, or whether, a machine able to exploit this will exist.

**What the kit has shown works today, with no protocol change.** Post-quantum signatures can be verified inside GenVM in pure Python. In pq-verify-cost, verifiers for XMSS, ML-DSA and SLH-DSA agree with 870 of 870 official test cases, and one verification takes 0.35 ms (Lamport) to 58.9 ms (SLH-DSA-SHA2-128f) in GenVM's own interpreter, against 10.6 ms for pure-Python ECDSA recovery. The LMS verifiers in pq-key-registry and quantum-durable-verdicts pass NIST's ACVP vectors. Three working contracts build on this: hash-based co-signed verdict receipts that can be checked offline in 2040 without ECDSA, a registry that binds post-quantum keys to validators years ahead of a switch, and quantum-safe agent identities with a cutoff. All three ran on studionet, and every planned attack was refused.

**What needs a protocol upgrade.** Consensus votes (row B2) are ECDSA chain transactions. With ML-DSA-44 and registered keys, a 5-seat round's signatures grow from 715 to 26,620 bytes (37.2× per signature), and on Bradbury's busiest day signatures would become 89.1% of consensus transaction bytes. Hash-based aggregation does not help at GenLayer's committee sizes: it pays only from about 119 signatures per phase, against a largest Bradbury committee of 13.

**What is still open research.** No standard post-quantum VRF exists. The kit's hash-only committee draw keeps √stake selection unbiased and verified 960 of 960 proofs in GenVM, but it is not a drop-in replacement: it makes committees predictable once an epoch's beacon is public, and the last revealer can almost double its next-seat chance (1.94×). Settlement on Arbitrum and Ethereum (rows C1 to C3) is outside GenLayer's control.

**The recommendation.** Start now with what costs no protocol change: publish and maintain the CBOM, co-sign releases with LMS, switch node TLS to a hybrid ML-KEM provider, open the key registry for voluntary registration, and offer verdict receipts to contracts whose records must last. Use the registry's lock-in as the bridge to a vote-signature upgrade aimed at the 2030 to 2031 benchmark dates. Treat committee randomness and settlement as research and coordination tracks with their own decision points. Every measured number here comes from studionet, whose fee was flat (78,628 Gwei per transaction whatever the cryptography), so none of it is a mainnet cost estimate.

## 2. Threat model and the standards clock

**Two risks, from quantum-durable-verdicts §"In plain language".** *Forgery*: a large quantum computer running Shor's algorithm could derive an elliptic-curve private key from its public key and sign anything as that key; the worry for a verdict is that a later reader cannot tell a genuine ruling from a forged one. *Harvest now, decrypt later*: encrypted traffic recorded today could be decrypted later; this matters for secrets such as LLM API keys and prompts (rows A7, B1, B3, B6, B8), not for signatures. Hash-based schemes (LMS, XMSS, SLH-DSA) rest only on the hash function.

**Exposure is already on chain** ([quantum-exposure](../quantum-exposure/), snapshot block 811,932): all 74 owner addresses across Bradbury and Clarke have revealed their public key, 48 of 49 Bradbury operator addresses have sent transactions (so their keys are recoverable too; that study inferred this and did not run the recovery), and the median Bradbury operator had sent 12,982 transactions. The address that can upgrade both staking contracts had sent 7,498. One owner address holds 43.8% of Bradbury's self-stake. Quantum-durable-verdicts adds that the 0.19.x staking ABI stores the operator's public key in the validator wallet at join (row A6), so an operator key can be exposed before its first transaction.

**The clock.** All dates below were read at their sources by quantum-durable-verdicts (§3 there, with its source list); this study re-checks the wording against that README and adds none. They are a benchmark for planning, not obligations for GenLayer.

| Source | What it sets |
|---|---|
| NIST FIPS 203, 204, 205 | ML-KEM, ML-DSA and SLH-DSA, published August 13, 2024 |
| NIST SP 800-208 (October 2020) | LMS and XMSS; signing in hardware modules that do not export keys (FIPS 140 Level 3); the stored index must be updated before a signature is released |
| NSA CNSA 2.0 advisory (September 2022) | Software and firmware signing: support and prefer by 2025, exclusively by 2030. Web browsers, servers and cloud services: 2025 / 2033. National security systems quantum-resistant by 2035 |
| NSA CNSA 2.0 FAQ v2.1 (December 2024) | ML-KEM-1024, ML-DSA-87, AES-256, SHA-384/512, LMS (SHA-256/192 recommended) and XMSS; "The multi-tree algorithms HSS and XMSS^MT are not allowed." New NSS acquisitions compliant from January 1, 2027; CNSA 2.0 algorithms mandated by December 31, 2031 |
| Executive Order 14412 (June 22, 2026) | For agency high value assets and high impact systems: post-quantum key establishment by December 31, 2030, post-quantum signatures by December 31, 2031; CISA and NIST to publish CBOM minimum elements within 270 days |
| OMB M-26-15 (June 24, 2026) | Phases: 1 (2026-2027) strategy and inventory; 2 (2027-2028) pilots; 3 (2028-2030) prioritised migration; 4 (2031) signature migration; 5 (2035) full migration. Inventory feeds a central CBOM; TLS 1.3 by January 2, 2030 |
| NIST IR 8547, final (October 2026) | Quantum-vulnerable signatures (ECDSA, EdDSA, RSA) and key establishment: deprecated after 2030, disallowed after 2035 |

Industry context from the same source list: Ethereum targets core post-quantum infrastructure "approximately 2029" (ethereum.org, as quoted in quantum-durable-verdicts). Falcon-512 (FN-DSA) appears below only for size comparison; pq-vote-budget notes FIPS 206, not yet published.

## 3. Component map: every cryptographic use, the study that addresses it, and what was measured

Rows and their exposure and impact are copied from the CBOM inventory in quantum-durable-verdicts ([`data/inventory.csv`](../quantum-durable-verdicts/data/inventory.csv), [`data/cbom.cdx.json`](../quantum-durable-verdicts/data/cbom.cdx.json): CycloneDX 1.6, 25 components, 18 cryptographic assets, 0 schema errors). `verify.py` checks each row's exposure and impact against that CSV. Status: **measured** = a prototype ran and was measured (studionet or GenVM's interpreter); **design** = a written design or arithmetic only; **open** = no study addresses it yet, or it is outside GenLayer's control; **n/a** = no migration needed. The exact JSON field of every number is in [`data/claims_index.json`](data/claims_index.json); [`data/component_map.json`](data/component_map.json) holds this table as data.

| ID | Where | Exposure | Impact | Addressed by | Status | Measured numbers (source field) |
|---|---|---|---|---|---|---|
| A1, A2 | SDK account transactions (py, js) | forgery | High | [quantum-exposure](../quantum-exposure/) (inventory only) | open | 74 of 74 owner keys recovered (`across_networks.owner_addresses_exposed`); needs chain-level account abstraction |
| A3 | `cancelTransaction` signature | forgery | Low | none | open | |
| A4 | Studio upgrade endpoint | forgery | Medium | none | open | |
| A5 | operator proof of possession | forgery | Medium | [pq-key-registry](../pq-key-registry/) | measured | 26 studionet transactions, 13 accepted and 13 refused as planned, 0 unexpected (`transactions`) |
| A6 | operator key stored on chain | forgery | High | [pq-key-registry](../pq-key-registry/); [quantum-exposure](../quantum-exposure/) | measured | registry for 4 validators and 9 keys: 13,158 bytes (`storage.total_bytes`); 48 of 49 Bradbury operators exposed |
| A7 | CLI keystore | hndl | Low | quantum-durable-verdicts (inventory) | design | AES-256 keystore proposed |
| A8 | CLI OS keychain cache | none | Low | n/a | n/a | |
| B1 | node `operator.json` keystore | hndl | Low | quantum-durable-verdicts (inventory) | design | as A7 |
| B2 | consensus votes | forgery | High | [pq-vote-budget](../pq-vote-budget/); [pq-key-registry](../pq-key-registry/) (plan R3); [pq-verify-cost](../pq-verify-cost/) | design | 26,620 bytes per 5-seat round with ML-DSA-44 and registered keys, against 715 for ECDSA (`per_round_auth_bytes`); 28.9 ms per ML-DSA-44 verification in GenVM's interpreter (`headline.mldsa_44_wasm_ms`) |
| B3 | vote commit encryption | hndl | Low | n/a | n/a | revealed minutes later |
| B4 | committee randomness (ECVRF) | forgery | High | [pq-committee-vrf](../pq-committee-vrf/) | measured (not drop-in) | 960 proofs verified in GenVM, 6 of 6 tampers rejected; 548-byte proof (`c3_proof_bytes_depth16`); last-revealer bias 1.94× (`c4_worst_ratio_exact`) |
| B5 | GenVM web HTTP signatures | forgery | Low | none | open | RFC 9421 is algorithm-agile |
| B6 | GenVM TLS to LLM and web | hndl | Medium | quantum-durable-verdicts (inventory) | design | no post-quantum key exchange offered, per GenVM's lockfile at the pinned release (not observed on a running node); provider switch to X25519MLKEM768 proposed |
| B7 | GenVM executor hash | hash | Low | n/a | n/a | |
| B8 | node RPC access key | hndl | Low | quantum-durable-verdicts (inventory) | design | rotate; PQ TLS |
| B9 | node release signing | forgery | High | [quantum-durable-verdicts](../quantum-durable-verdicts/) | design | LMS signing measured for verdicts (900-byte signature, `lms_signature_bytes`), not yet applied to releases |
| B10 | protocol manifest download | forgery | Medium | quantum-durable-verdicts (inventory) | design | sign the manifest like the releases |
| B11 | Docker image digests | hash | Low | n/a | n/a | |
| C1 | settlement assertions to Ethereum | forgery | High | none (Arbitrum, Ethereum) | open | outside GenLayer's control |
| C2 | AnyTrust data availability (BLS) | forgery | Medium | none (Arbitrum) | open | outside GenLayer's control |
| C3 | Ethereum itself | forgery | High | none (Ethereum roadmap) | open | outside GenLayer's control |
| C4 | Intelligent Contract verdicts | forgery | High | [quantum-durable-verdicts](../quantum-durable-verdicts/) | measured | 13 co-signed verdicts verified in GenVM; 16 bundles check offline in 72.0 ms (`offline_check_ms_all_bundles`); 1,021 bytes per co-signature (`cosignature_bytes_with_key_and_proof`) |
| C5 | addresses, selectors, storage keys | hash | Low | n/a | n/a | |

Two application-level uses are not CBOM rows but matter to builders:

| Use | Study | Status | Measured numbers (source field) |
|---|---|---|---|
| Verifying PQ signatures inside a contract | [pq-verify-cost](../pq-verify-cost/) | measured | 870 of 870 official vector cases (`data/vector_results_full.json`, `total`); 66/66 valid and 11/11 tampered on studionet (`headline.valid_accepted`, `headline.tampered_rejected`); fee identical to a no-op in 89/89 writes (`headline.receipt_fee_identical`) |
| ERC-8004 agent identities | [pq-agent-identity](../../integrations/pq-agent-identity/) | measured | 20 of 20 attacks blocked, all in code (`attacks_blocked`, `attacks_blocked_in_code`); 13 of 14 legitimate actions accepted (`controls_passed`); 57 of 57 records equal in an offline replay (`offline_replay_records_equal`) |

**Tally of the 24 rows** (from [`data/component_map.json`](data/component_map.json)): measured 4, design 7, open 8, n/a 5. Of the 9 high-impact forgery rows, 3 have a measured prototype (A6, B4, C4), 2 have a design (B2, B9) and 4 are open (A1, A2, C1, C3).

**Sizes and costs side by side** (each from the study named; sizes exact, times indicative):

| Scheme | Public key / signature (bytes) | Verify in GenVM's interpreter (ms) | Where measured |
|---|---:|---:|---|
| ECDSA secp256k1 (today) | 65-byte signature | 10.6 | pq-verify-cost |
| LMS SHA-256/192, H10, W8 (verdict receipts) | 48 / 900 | 3.1 (CPython, not GenVM) | quantum-durable-verdicts |
| LMS SHA-256, M32 H10 W4 (agent identities) | 56 / 2,508 | | pq-key-registry |
| XMSS-SHA2_10_256 | 68 / 2,500 | 19.9 | pq-verify-cost |
| ML-DSA-44 | 1,312 / 2,420 | 28.9 | pq-verify-cost |
| ML-DSA-87 (CNSA 2.0's level) | 2,592 / 4,627 | 57.4 | pq-verify-cost |
| SLH-DSA-SHA2-128s | 32 / 7,856 | 19.8 | pq-verify-cost |
| Hash-only committee proof (depth 16) | 548-byte proof | | pq-committee-vrf |

Every studionet fee in these studies was the same flat 78,628 Gwei (0.0000786 GEN) whatever the scheme, calldata size or number of verifications: quantum-durable-verdicts, pq-key-registry, pq-verify-cost and pq-committee-vrf each found this independently. It is studionet's fee policy on December 4, 2026, not a cost model.

## 4. Phased migration plan

The phases are ordered by what each needs, not by calendar. Each lists its dependencies and the decision the team would have to make. Benchmark dates are from §2.

### Phase A: now, with zero protocol change

Everything here is a node build, an operations change, or an Intelligent Contract that already ran on studionet.

| Step | Rows | What | Evidence it works | Depends on |
|---|---|---|---|---|
| A-1 | all | Adopt, publish and maintain the CBOM; name a migration owner | the kit's CBOM validates against CycloneDX 1.6 with 0 errors | nothing; lines up with M-26-15 phase 1 |
| A-2 | B6, B8 | Build GenVM's HTTP stack with a TLS provider that offers X25519MLKEM768; check which LLM providers negotiate it | quantum-durable-verdicts: rustls's aws-lc-rs provider offers it; not tested on a running node | a GenVM release |
| A-3 | B9, B10 | Add an LMS co-signature beside the cosign signature on `SHA256SUMS`; sign the protocol manifest | LMS signing and verification measured in quantum-durable-verdicts; CNSA 2.0 lists LMS for software and firmware signing (prefer by 2025, exclusively by 2030) | hardware-held keys (SP 800-208); a leaf-index policy |
| A-4 | A7, B1 | Offer an AES-256 keystore | design only | CLI and node release |
| A-5 | A5, A6 | Deploy the key registry as a voluntary warm-up (pq-key-registry phase R0): owners register a stateful hash-based **authority** key and a stateless **duty** key | 26 of 26 studionet steps as planned; LMS, ML-DSA-44 and SLH-DSA verified on chain; 199 of 199 NIST ACVP vectors | a production registry that reads GenStaking instead of an admin mirror (studionet has no GenLayer staking contract) |
| A-6 | C4 | Offer co-signed verdict receipts as an opt-in library for contracts whose records must last | 13 co-signed verdicts verified in GenVM; 6 of 6 broken co-signatures rejected; 16 of 16 bundles check offline | independent co-signers with hardware keys; publishing the committee pin outside the chain |
| A-7 | app | Publish the builder's guide for in-contract PQ verification and PQ agent identities | pq-verify-cost (870 of 870 vectors), pq-agent-identity (20 of 20 attacks blocked) | none |

**Decision point D1, key families.** pq-key-registry recommends LMS (or XMSS) for low-frequency authority actions and ML-DSA-44 (or SLH-DSA-128s) for frequent signing. The reason is measured: at the median operator's rate of about 1,527 signatures a day, a height-10 LMS key lasts 0.7 days and a height-20 key 687 days, so a stateful vote key would carry its state through every restart and failover. Decide before R1, because R1 fixes the key types validators must hold.

**Decision point D2, the cost basis.** If a future network charges calldata or GenVM compute, re-price with the measured byte counts and hash-call counts, not studionet's flat fee. pq-committee-vrf shows what changes: one 48-reveal epoch carries 26,425 bytes of calldata against 1,656 for a keccak-only baseline.

### Phase B: protocol upgrades (hard fork)

These change what the node and the consensus and staking contracts accept, so they need a coordinated upgrade. Aimed at the 2030 to 2031 benchmark dates (EO 14412, CNSA 2.0, NIST IR 8547).

| Step | Rows | What | Measured basis | Depends on |
|---|---|---|---|---|
| B-1 | A5, A6 | R1: `validatorJoin` carries the PQ keys and a v2 proof of possession; keys take effect at an epoch boundary | the existing proof of possession is versioned and the wallet keeps a key per generation (quantum-durable-verdicts) | D1 |
| B-2 | A5, A6 | R2 lock-in: after it, rotation and revocation need the current PQ key; announced at least 7 epochs ahead | on studionet, rotation without the PQ key after lock-in was refused (`E_LOCKED`) and a retired key's signature was refused (`E_OLD_SIG`) | coverage near 100% of stake |
| B-3 | B2 | R3 dual signing: votes carry the operator's ECDSA signature and the duty-key signature | per round at 5 seats: ML-DSA-44 26,620 bytes, Falcon-512 7,326, leanSig 34,232, SLH-DSA-128s 86,416 (registered keys); busiest Bradbury day 4.23 MB to 31.63 MB of consensus traffic with ML-DSA-44 | B-1; D3 |
| B-4 | B2, A5 | R4 PQ only: classical signatures stop authorising votes and registry changes | design only | a recovery rule for lost PQ keys (open) |

**Decision point D3, the vote signature.** Registering keys matters: sending the key with every signature adds 54% for ML-DSA-44 (41,052 against 26,620 bytes per round). Falcon-512 is the smallest (10.2× ECDSA per signature, against 37.2× for ML-DSA-44) but FIPS 206 is not yet published; ML-DSA-44 is standard today. Aggregation does not pay inside one round (crossover about 119 signatures per phase, range 44 to 357; Bradbury's largest committee was 13). pq-vote-budget's own counter-argument is the open alternative: verify votes against registered PQ keys inside the consensus contract and batch votes from many rounds into one carrier transaction, where aggregation could pay. That design is not measured.

### Phase C: open research and external coordination

| Track | Rows | State of evidence | What would close it |
|---|---|---|---|
| Committee randomness | B4 | The hash-only draw keeps √stake selection unbiased: first-seat χ² p = 0.065 over 10,000 offline epochs, fitted exponent 0.47 (95% CI 0.44 to 0.51), a linear draw flagged. Costs: a 548-byte proof against 80 to 81 bytes for an ECVRF; committees become computable once an epoch's beacon is public; the last revealer's advantage is 1.94×, and 3.63× and 6.45× for coalitions of two and three. Per-transaction draws dilute it to 1.08× at 600 draws an epoch | A decision on whether epoch-level predictability is acceptable; slashing for a missing reveal; a key-updatable hash-based VRF (cited in pq-committee-vrf) |
| Vote batching | B2 | Not measured (see D3) | A design and a studionet measurement of a batched, contract-verified vote carrier |
| Settlement | C1, C2, C3 | Outside GenLayer: Arbitrum and Ethereum | Coordination with Offchain Labs and the Ethereum roadmap. Until then GenLayer's own mitigation covers verdict records only: co-signed receipts (C4) with pins published off chain let a later reader tell which records the committee attested; they do not protect transactions, stake or settlement |
| Accounts | A1, A2 | Inventory only | Chain-level account abstraction on the EVM layer |
| Receipt time evidence | C4 | Receipts carry no trusted timestamp (quantum-durable-verdicts, Limits) | Independent time evidence, such as RFC 3161 timestamps or the chain head and pin published periodically elsewhere |

**Dependency order in one line.** CBOM (A-1) → registry warm-up (A-5) and D1 → R1 (B-1) → lock-in (B-2) → dual-signed votes (B-3, with D3) → PQ only (B-4, needs key recovery) ; in parallel: TLS (A-2), release signing (A-3), receipts (A-6); research: randomness (B4), vote batching, settlement (C1 to C3).

## 5. Open problems and honest limitations

- **Studionet only.** Every live number comes from studionet (chain 61999) with throw-away keys. Nothing ran on Bradbury, Clarke or a mainnet. pq-key-registry used an admin-kept validator mirror; pq-committee-vrf simulated 48 validators with one key holder.
- **Flat fees.** Studionet charged 78,628 Gwei per transaction whether it verified nothing or eight ML-DSA-87 signatures (pq-verify-cost: identical to a no-op in 89/89 writes). That is a fee policy, not a cost. Per-verification live times are below the network's timing noise (about 20 ms resolution in pq-verify-cost); the offline interpreter times are the better guide.
- **Byte budgets are arithmetic.** pq-vote-budget sends no transactions. Reveal and proposal sizes are estimates because no raw vote transaction is saved in the kit, and its pre-registered claim C2 failed: ECDSA signatures are already 13.7 to 20.8% of consensus bytes, not under 10%.
- **Trust moves, it does not vanish.** Verdict receipts are only as durable as the co-signers' LMS seeds; in the prototype all three seeds were software keys held by one person, which measures the mechanism but is not a k-of-n trust model. The committee pin's authenticity today rests on GitHub. The registry cannot stop an attacker who already holds an owner key from registering first, before lock-in.
- **Statefulness is an operational hazard.** quantum-durable-verdicts' own first run burned a committee key through its test design and had to be re-run (its Corrections section); LMS keys have a hard ceiling of 1,024 signatures at height 10, and CNSA 2.0 does not allow HSS or XMSS^MT to lift it.
- **Small samples.** pq-agent-identity's court matched 13 of 14 hand labels; its follow-up arms had 3 cases each. pq-committee-vrf's bias numbers are exact for one withholder and model-based for coalitions.
- **Research code.** None of the verifiers is audited or constant-time. They are checked against published vectors and independent libraries (pyhsslms, dilithium-py, slh-dsa, eth-keys, @noble/hashes), and verification handles only public data.
- **Not verified anywhere in the kit:** the ECVRF's curve (B4), which validator wallets on chain 4221 use the row-A6 ABI, the algorithm behind Sigstore release signing (B9), and TLS on a running node (B6).
- **Context from the ethpq judge audit.** GenLayer already judges Ethereum post-quantum research on ethpq.org: across 110 public submissions, 90 were judged and 0 of 90 verdicts differed from the live contract state. That audit is about the judging process, not about GenLayer's own cryptography, and is cited here only as context.
- **No prediction** is made about when a cryptographically relevant quantum computer will exist.

## 6. How to verify

One command per source study, from the repository root. Each was written by that study and is described in its README; this study did not modify any of them.

```bash
(cd research/quantum-exposure && python3 analyze.py)          # rebuilds its data/ outputs from saved chain reads
(cd research/quantum-durable-verdicts && python3 verify.py)
(cd research/pq-key-registry && python3 reproduce.py)
(cd research/pq-verify-cost && python3 verify.py)
(cd research/pq-committee-vrf && python3 reproduce.py)        # needs node and npm ci in js/
(cd research/pq-vote-budget && python3 reproduce.py)
(cd integrations/pq-agent-identity && python3 reproduce.py)
(cd research/ethpq-judge-audit && python3 verify.py)
```

For this synthesis:

```bash
python3 research/pq-program/verify.py      # re-reads every source file and checks every cited value
python3 research/pq-program/reproduce.py   # verify, leak scan, MANIFEST.json rebuild and check
```

`verify.py` does four things. It re-reads each source file named in [`data/claims_index.json`](data/claims_index.json) and checks the cited value; it checks that each value, rendered as printed, appears in this README in its stated context; it checks that every number in this README's prose and tables is covered by an indexed claim; and it checks the component map against the CBOM inventory and [`data/component_map.json`](data/component_map.json). It prints `PASS` only if all checks pass. No network is used.
