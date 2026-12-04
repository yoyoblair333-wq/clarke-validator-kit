# A post-quantum key registry for GenLayer validators: register the new key years before the switch

> **Note for reviewers.** This is a design and a working prototype, not a vulnerability report. Nothing here touches Bradbury, Clarke or any real validator. The demo ran on studionet with throwaway identities, and every post-quantum key in it is a test key derived from one throwaway secret and marked test-only. No private key, classical or post-quantum, appears in this folder (leak scan: 0 hits). If the team sees an error or wants wording changed, I will fix it the same day: open an issue or message me on Telegram (@yoyofx333).

**Can GenLayer validators commit to a post-quantum (PQ) public key now, well before the network changes signature scheme, in a way that is bound to their current identity, can be rotated, cannot be replayed and is safe for stateful hash-based keys? Yes. I built the registry Ethereum researchers proposed for their validators, adapted to GenLayer's owner, operator and ValidatorWallet roles, as one Intelligent Contract. It verifies every signature on chain in pure Python: LMS (NIST SP 800-208), ML-DSA-44 (FIPS 204), SLH-DSA-SHA2-128s (FIPS 205) and the operator's secp256k1 co-signature, so no off-chain verification step is needed. On studionet, 26 of 26 transactions ended as planned: 13 registrations, rotations, a revocation, a compromise report and a lock-in were accepted, and 13 attacks were refused with the intended error. The refused attacks were replay, cross-validator replay, cross-registry replay, a mismatched key, a wrong operator, a non-owner sender, tampered ML-DSA and SLH-DSA proofs, a duplicate key, LMS leaf-index reuse, a non-admin lock, rotation without the current PQ key after lock-in, and a retired key. Every transaction cost the same fee, 0.0000786 GEN, whatever the scheme or calldata size, and the whole registry for 4 validators and 9 keys holds 13,158 bytes.**

Date: December 4, 2026 (UTC); transactions sent 22:48 to 23:01 UTC, all FINALIZED. Network: GenLayer studionet (chain 61999). Contract: `0xC59e37AA2408E6Aeb1c3F4d8Dc3b53ec95c123BA` ([`contracts/pq_key_registry.py`](contracts/pq_key_registry.py), deploy `0xe0ccb565…ebb3`). Every step with its hash: [`data/steps.csv`](data/steps.csv). Raw transactions: [`data/live/transactions.jsonl.gz`](data/live/transactions.jsonl.gz). Numbers: [`data/summary.json`](data/summary.json). Checks: [`verify.py`](verify.py) (independent libraries and an independent re-derivation of every outcome) and [`tests/`](tests/) (56 offline tests, including 199 official NIST ACVP vectors). One command regenerates every number: `python3 reproduce.py`. Hashes: [`MANIFEST.json`](MANIFEST.json). Author: 3books / ForeignRiches Capital, Clarke validator operator.

## Key numbers

| What | Number | Source |
|---|---:|---|
| Studionet transactions sent (cap 100) | 26 | `transactions.sent` |
| ...accepted as planned / refused as planned / unexpected | **13 / 13 / 0** | `transactions` |
| Distinct refusal codes exercised | 9 (`E_SEQ`, `E_OPERATOR_SIG` ×3, `E_POP` ×3, `E_NOT_OWNER`, `E_DUP_KEY`, `E_INDEX_REUSE`, `E_ADMIN`, `E_LOCKED`, `E_OLD_SIG`) | `rejections_by_code` |
| Outcomes an independent re-derivation (other libraries, no shared code) agrees with | 26 of 26 | `verify.py` |
| Signature schemes verified **on chain** in pure Python | LMS-SHA256 (M32 and M24), ML-DSA-44, SLH-DSA-SHA2-128s, plus secp256k1 ecrecover | `capabilities`, `schemes` |
| Fee per transaction, every one of the 26 | 78,628,000,000,823 wei (0.0000786 GEN; three were 235 wei more) | `cost.distinct_fees_wei` |
| Fee for the whole demo | 0.00204 GEN | `cost.fee_total_wei` |
| Registry storage after the demo (4 validators, 9 keys, 5 burned LMS leaves) | 13,158 bytes | `storage.total_bytes` |
| Stored key record: SLH-DSA-128s / LMS-M24 / LMS-M32 / ML-DSA-44 | 311 / 433 / 449-554 / 2,863-2,916 bytes | `schemes.*.stored_bytes_per_key_record` |
| Public key / signature bytes: LMS-M32-H10-W4 · LMS-M24-H10-W4 · ML-DSA-44 · SLH-DSA-128s | 56/2,508 · 48/1,500 · 1,312/2,420 · 32/7,856 | `schemes` |
| Ethereum proposal for comparison (XMSS) | 52-byte key, 3,112-byte signature | ethresear.ch 25040 |
| Leader processing time per transaction, accepted and refused | 215-506 ms (too noisy to price verification; ML-DSA registrations were the slowest, 458 and 477 ms) | `cost.leader_processing_ms` |
| Local CPython verify, median: LMS · SLH-DSA-128s · ML-DSA-44 · ecrecover | 0.3 · 2.5 · 4.1 · 3.5 ms | `data/bench_local.json` |
| Days an LMS key of height 10 / 20 lasts at the median Bradbury operator's signing rate (about 1,527 a day, an assumption) | **0.7** / 687 | `lms_lifetime` |
| Official NIST ACVP vectors passed (LMS 25, ML-DSA 90, SLH-DSA 84) | 199 of 199 | `tests/test_vectors.py` |

## Claims, checks and results

Each claim is stated as a measurement, with the command that checks it and the pass threshold. The expected outcome of every live step was fixed in the plan ([`scripts/live_demo.py`](scripts/live_demo.py), `PLAN`) and written to `run.json` before that step's transaction was sent. This table itself was written after the run.

| # | Claim (what is measured) | Check | Pass threshold | Observed |
|---|---|---|---|---|
| C1 | The pure-Python verifiers agree with NIST's ACVP vectors for LMS sigVer/keyGen, ML-DSA sigVer (pure) and SLH-DSA sigVer (128s/128f, pure) | `pytest tests/test_vectors.py` | 199 of 199, negative cases included | 199 of 199 |
| C2 | Each scheme round-trips, and any tamper to message, signature (4 positions), key or length fails | `pytest tests/test_crypto_roundtrip.py` | all parameter sets | 4 of 4 sets, plus cross-checks with pyhsslms, dilithium-py, slh-dsa, eth-keys |
| C3 | The signer-side guard never hands out an LMS leaf twice (100 concurrent reservations, restored backup, second machine, exhaustion, re-sign) | `pytest tests/test_state_guard.py` | 0 reused leaves | 0 |
| C4 | The deployed bytecode source is the tested source and passes the GenVM linter | `pytest tests/test_build.py` | identical; lint and validation pass | identical; pass |
| C5 | Every studionet step ends with the planned outcome | `verify.py` (chain receipts) | 26 of 26 | 26 of 26 (13 accepted, 13 refused with the planned code) |
| C6 | An independent re-derivation (no shared code, other libraries) predicts the same outcome for every step | `verify.py` | 26 of 26 | 26 of 26 |
| C7 | Re-executing the recorded transactions offline against the same contract reproduces the chain's outcomes, final state, storage bytes and audit-log head | `scripts/crosscheck_offline.py` | exact equality | exact (13,158 = 13,158 bytes; same `log_head`) |
| C8 | In every control pair, the refusal appears only in the treated step | `reproduce.py` | 5 of 5 pairs | 5 of 5 |
| C9 | The fee charged does not depend on scheme, calldata size or outcome on studionet | `reproduce.py` (two fee derivations) | at most 1,000 wei spread across the 26 transactions | 235 wei spread; both derivations agree |
| C10 | No secret the study handled appears in this folder | `scripts/leak_scan.py`, `verify.py` | 0 hits | 0 of 616 candidate secrets |

## In plain language

A quantum computer large enough to run Shor's algorithm would break the elliptic-curve keys every GenLayer validator uses today. The [quantum-exposure](../quantum-exposure/) census in this kit found that all 74 Bradbury and Clarke owner addresses have already revealed their public keys on chain. Nobody knows when or whether such a machine will exist, but swapping a whole validator set's keys in a hurry is the dangerous way to do it.

In June 2026, Coratger, Wambsgans, Ladislaus, Thiery and Drake proposed a calmer route for Ethereum: a **public key registry**. Validators register a post-quantum public key long before the protocol switches, as a "low-pressure warm-up", so key generation and cold storage are sorted out years ahead. I found no such proposal for GenLayer, in this kit or in the GenLayer docs pages I read. This study designs one for GenLayer's roles, builds it as an Intelligent Contract and attacks it on studionet.

Terms used below:

- **Owner, operator, ValidatorWallet**: GenLayer's three validator addresses. The owner (cold) controls stake and changes the operator, the operator (hot, on the node) signs votes, and the ValidatorWallet is a contract that is the validator's on-chain identity.
- **Proof of possession (PoP)**: a signature by the new key over the registration itself. It proves the registrant holds the private key and stops anyone registering someone else's public key.
- **Stateful hash-based signature (LMS, XMSS)**: a key made of many one-time keys (leaves). Each leaf may sign **once**. Signing two different messages with one leaf leaks enough to forge, so the signer must track which leaves it has used (its *state*).
- **Stateless schemes (ML-DSA, SLH-DSA)**: no state to track. ML-DSA is lattice-based and fast with large keys; SLH-DSA is hash-based with tiny keys and large signatures.
- **Lock-in**: the moment after which a broken classical key alone can no longer change a validator's PQ key.

## How this differs from existing kit work

| Study | Its question | Overlap with this study |
|---|---|---|
| [quantum-exposure](../quantum-exposure/) | Which GenLayer keys have already exposed their public key, what they control, and what a migration would have to move | **Complementary, no duplication.** It is the inventory and lists "key registration, revocation, recovery and rotation" among cross-cutting requirements it did not measure, and estimates storing 49 ML-DSA-44 keys once at 64,288 bytes. This study builds and tests that registry. I reuse one of its numbers, the median Bradbury operator transaction count (12,982), for the LMS lifetime estimate |
| quantum-durable-verdicts (sibling, in progress; not in the repository when this was written) | Post-quantum co-signatures on verdicts and a cryptographic bill of materials (CBOM) | **None by design.** That work signs verdicts and inventories algorithms. This one registers validator keys. Neither signs consensus votes. A verdict co-signature scheme could look up its signers' PQ keys in this registry rather than carrying them in each signature |
| [docs-vs-code](../docs-vs-code/) | Where the docs and the shipped CLI disagree | Notes that the operator must be an imported CLI account "because it signs the proof of possession". This registry reuses that Phase 3 pattern (operator key proves possession, owner sends) and adds a PQ proof beside it |
| [upgrade-keys](../upgrade-keys/), [upgrade-in-flight](../upgrade-in-flight/) | Who can upgrade the consensus and staking contracts; what an upgrade does to transactions in flight | None on data. The cut-over plan below borrows their point that parameter changes should be announced and take effect at known times |

I searched every kit README for "post-quantum", "proof of possession", "key registry", "XMSS", "LMS" and "ML-DSA". Apart from quantum-exposure and docs-vs-code (which mentions the classical operator proof of possession), none of them discusses a post-quantum key registry.

## 1. The proposal this adapts

Source: "Exploring the Design Space for a Post-Quantum Public Key Registry for Ethereum Validators", ethresear.ch topic 25040, June 1, 2026. My notes, with short quotes: [`data/sources/ethresearch_25040.md`](data/sources/ethresearch_25040.md). In paraphrase:

- Ethereum's move off BLS is phased. A registry fork comes first and the signature switch "several forks later". The authors pick stateful XMSS, because each validator signs once per slot, and register a 52-byte key (a 32-byte Merkle root plus a 20-byte public parameter). That comes to about 52 MiB for a million validators.
- Registration is authorised by the withdrawal address or the current BLS key, and carries "a single valid XMSS signature over the registration payload" as proof of possession, plus a sequence number for rotation.
- The registry must be hash-function-agile. Rollout uses a per-block cap, incentives, and near the deadline, inactivity leaks or forced exits.
- In replies, potuz calls the registry "a clear no brainer" separate from the choice of scheme. TMerlini points out that key exhaustion covers end of life but not compromise, and asks for an explicit revocation record. chugarchugarr argues the registered key is "a duty credential rather than the authority that controls its own successor".

GenLayer's side, from docs.genlayer.com ([notes](data/sources/genlayer_docs.md)): the owner is the cold key that controls stake and "changes the operator", through a delayed two-step operator transfer. The operator is the node's hot key that signs activations, proposals, commits and reveals. Phase 3 registration already makes the operator key sign a proof of possession bound to the owner and chain. New deposits activate two epochs later, and exits unlock seven epochs after `exitEpoch`. None of these pages mention post-quantum keys.

## 2. Design

### 2.1 Who signs what

One canonical payload is signed by up to three keys, and the transaction must come from a fourth:

| Signer | Why | Checked how |
|---|---|---|
| **Owner** (sends the transaction) | The owner is GenLayer's authority over the validator. Following chugarchugarr's point, the authority controls the successor key and the PQ key does not | `sender == owner` (`E_NOT_OWNER`) |
| **Operator** (classical co-signature, EIP-191 over SHA-256 of the payload) | Binds the PQ key to the validator's *current* operator, the key that actually votes today, as Phase 3 PoP does | secp256k1 ecrecover in the contract (`E_OPERATOR_SIG`) |
| **New PQ key** (proof of possession) | Proves the registrant holds the key; nobody can register someone else's public key | PQ verification in the contract (`E_POP`) |
| **Current PQ key** (on rotation and revocation) | Continuity. Optional while the registry is open, **required after lock-in**, so that a quantum attacker who breaks the owner key cannot swap the PQ key | PQ verification (`E_OLD_SIG`, `E_LOCKED`) |

### 2.2 The payload

`GLPQREG1 ‖ chain id (8) ‖ registry address (20) ‖ action (1) ‖ ValidatorWallet (20) ‖ owner (20) ‖ operator (20) ‖ sequence (4) ‖ scheme id (2) ‖ key length (2) ‖ PQ public key ‖ previous key id (32)` ([`pqreg/payload.py`](pqreg/payload.py)).

Every field that decides what is authorised is inside it. That is why a byte-for-byte replay fails on the sequence number, a replay to another validator, registry or chain fails the operator signature, and a signature by the retired key fails after rotation. ML-DSA and SLH-DSA sign it in their FIPS "pure" mode with the context string `GLPQREG1`. LMS signs it directly. The key id is `SHA-256("GLPQREG1/key" ‖ scheme ‖ public key)`.

### 2.3 Key types

| Scheme | Standard | Public key / signature | State | Fit for GenLayer |
|---|---|---|---|---|
| LMS_SHA256_M32_H10 / LMOTS W4 | RFC 8554, NIST SP 800-208 | 56 / 2,508 B | **stateful**, 1,024 signatures | Low-frequency **authority** key (registration, rotation, owner actions). Not a vote key: about 0.7 days of votes at the median operator rate |
| LMS_SHA256_M24_H10 / W4 (SHA-256/192) | SP 800-208 | 48 / 1,500 B | stateful | Same role, smaller. Taller trees (H20: about 687 days; H25) cost far more key generation |
| ML-DSA-44 | FIPS 204 | 1,312 / 2,420 B | stateless | **Duty** key for frequent signing (votes); largest stored record |
| SLH-DSA-SHA2-128s | FIPS 205 | 32 / 7,856 B | stateless | Hash-only assumptions with no state; small key, big signature; a conservative fallback for either role |
| XMSS / XMSS^MT | RFC 8391, SP 800-208 | 52 / 3,112 B (Ethereum's variant) | stateful | Not implemented here. LMS stands in for it because NIST publishes ACVP vectors for LMS and its verification is plain SHA-256. The state rules below apply unchanged |

The registry is hash- and family-agile by construction. The scheme id travels in the payload, and the demo rotated LMS to ML-DSA, ML-DSA to LMS, and ML-DSA to SLH-DSA.

**Recommendation.** Register two kinds of key. Use a stateful hash-based **authority** key, which needs only a few signatures in its life and rests on the most conservative assumption (hash functions only), for the registry and owner actions. Use a stateless **duty** key (ML-DSA-44, or SLH-DSA if lattice assumptions are a concern) for votes. Ethereum can make XMSS its vote key because a validator signs once per 12-second slot and the post sizes the tree for that (2^32 leaves). GenLayer operators sign at irregular, much higher rates: the median Bradbury operator address had sent 12,982 transactions, roughly 1,527 a day if all of them fell after Bradbury's first transaction. At that rate a stateful vote key needs height 20 or more. Its state then becomes an operational hazard on every node restart and failover. The setup guide already warns never to run two nodes with the same operator key, and with a stateful key that mistake would be a forgery risk, not just a double vote.

### 2.4 Rotation, revocation, compromise

- **Rotate** (owner + operator + new PoP; + current PQ key, required after lock-in). The old key's record is kept with status `rotated`.
- **Revoke** (owner + operator; + current PQ key after lock-in): an explicit end-of-authority record, as TMerlini asked for, with the sequence number and time.
- **Compromise report** (`report_index_reuse`, permissionless). Anyone holding a valid LMS signature at a leaf the registry has already seen used for a *different* message can file it. The key is then marked `compromised` and its validator must register a fresh key. Exhaustion needs no expiry field, because a key with no leaves left cannot sign, as the Ethereum post also notes.

### 2.5 The state guard for stateful keys

Reusing an LMS or XMSS leaf is catastrophic, so the design guards it twice.

**Signer side** ([`pqreg/state.py`](pqreg/state.py)):

1. **Reserve before sign.** The next leaf is written, flushed and fsync'd under an exclusive file lock *before* a signature exists. A crash burns a leaf, which is safe, and never hands one out twice.
2. **Never go backwards.**
3. **Do not trust a restored file.** The signer starts above `max(local state, highest leaf the registry has seen)` (`lms_floor`). That defeats both restore-from-backup and a second machine holding a copy of the key, the two classic ways stateful keys get reused.
4. **One message per leaf.** A retry of an interrupted send re-signs only the same message at the same leaf, and the randomiser is derived deterministically, so the retry yields the identical signature rather than a second one-time signature.

**Chain side.** Every LMS signature the contract accepts burns its `(key, leaf)` with the message digest. A second use of the leaf is refused (`E_INDEX_REUSE`), and a valid pair proves compromise (`report_index_reuse`). The demo forged exactly that pair with a test-only bypass, which refuses non-test keys. The chain refused the rotation that carried it, then accepted the report and marked the key compromised.

### 2.6 Cut-over plan (in GenLayer epochs)

| Phase | What changes | Gate |
|---|---|---|
| **R0 Warm-up** (now, testnets) | Registry open and voluntary. Owners register authority and duty keys; `status()` publishes coverage in basis points | None |
| **R1 Required for new validators** | `validatorJoin`'s Phase 3 registration also carries the PQ key and its PoP. Keys take effect at an epoch boundary, two epochs later like deposits, so a key never changes in the middle of a round | Coverage of new joins |
| **R2 Lock-in** (`set_phase(1)`, demonstrated) | Rotation and revocation need the current PQ key. Announced at least 7 epochs ahead, the exit unbonding period, so anyone who disagrees can leave first. Validators still without a key are quarantined from selection (an existing mechanism), not slashed | Coverage near 100% of stake |
| **R3 Dual signing** | Votes carry the operator ECDSA signature and the duty-key signature. A mismatch between them is evidence of a problem | Client support; signature-size budget (see quantum-exposure) |
| **R4 PQ only** | Classical signatures no longer authorise votes or registry changes. Owner authority moves to the PQ authority key | A recovery rule for lost PQ keys (open question) |

## 3. Implementation

- **Contract** ([`src/pq_key_registry.py`](src/pq_key_registry.py) → [`contracts/pq_key_registry.py`](contracts/pq_key_registry.py), 1,153 lines, `genvm-lint check` passes, standard `py-genlayer:1jb45aa8…` header). [`build.py`](build.py) pastes the verifiers from [`pqreg/`](pqreg/) in verbatim between marked blocks, and a test checks that the deployed file equals the build output. Write methods: `submit` (register, rotate or revoke), `report_index_reuse`, `set_phase`, `enroll`. Views: `get_validator`, `get_key`, `lms_floor`, `status`, `storage_report`, `capabilities`.
- **Verification is all on chain, all pure Python**: LMS ([`pqreg/lms.py`](pqreg/lms.py)), ML-DSA ([`pqreg/mldsa.py`](pqreg/mldsa.py), all three sets), SLH-DSA ([`pqreg/slhdsa.py`](pqreg/slhdsa.py), all twelve sets), and Keccak-256 plus secp256k1 ecrecover with a low-s rule ([`pqreg/secp.py`](pqreg/secp.py)). On studionet `capabilities()` reported `hashlib.shake_128/256` present, which ML-DSA needs. The commit-and-verify-off-chain fallback was therefore **not needed and not built**. The contract keeps a SHA-256 hash chain over every accepted action (`log_head`), which `verify.py` recomputes.
- **Validator-side CLI** ([`cli/pqreg_cli.py`](cli/pqreg_cli.py)): `keygen` (0600 file, refuses to overwrite, prints public facts only), `info`, `bundle` (reads `get_validator` and `lms_floor`, signs with the PQ keys and the operator's geth keystore, password in `GENLAYERNODE_PASSWORD` as the setup guide requires), `send` (from the owner keystore), `status`. `bundle --offline-validator` works air-gapped. Signing uses dilithium-py for ML-DSA and the slh-dsa package for SLH-DSA, so the contract's verifiers are checked against signers I did not write.
- **Validator set**: studionet has no GenLayer staking contract, so `enroll` is an admin-kept mirror of (wallet, owner, operator). In production, the registry would read GenStaking or the ValidatorWallet instead, and would be the natural place to hook R1.

## 4. Live results (studionet)

Runner: [`scripts/live_demo.py`](scripts/live_demo.py) (resumable; arguments and the budget count are written before each send; at most 20 requests a minute including genlayer-py's own; User-Agent `clarke-validator-kit-research/1.0 (pq-key-registry)`). Four validators: V1-V4.

| Step | What | Outcome |
|---|---|---|
| S00 | Deploy with V1-V4 enrolled | ok |
| S01 / S02 / S03 / S04 | V1 registers LMS-M32, V2 LMS-M24, V3 ML-DSA-44, V4 SLH-DSA-128s | ok ×4 |
| S05 | V1 rotates LMS → ML-DSA-44; old LMS key co-signs at leaf 1 | ok |
| S06 | V3 rotates ML-DSA-44 → LMS without the old key (allowed while open) | ok |
| S07 | V2 revokes its LMS key (old key co-signs at leaf 1) | ok |
| A01 | Resend S01 byte for byte | refused `E_SEQ` |
| A02 | V1's rotation signatures re-aimed at V4, sent by V4's owner | refused `E_OPERATOR_SIG` |
| A03 | Key X claimed, PoP by key Y | refused `E_POP` |
| A04 | Bundle co-signed by another validator's operator | refused `E_OPERATOR_SIG` |
| A05 | Sent by the operator, not the owner | refused `E_NOT_OWNER` |
| A06 / A07 | ML-DSA / SLH-DSA PoP with one byte flipped | refused `E_POP` ×2 |
| A08 | V2 registers V4's already-registered key | refused `E_DUP_KEY` |
| A09 | Bundle signed for another registry address | refused `E_OPERATOR_SIG` |
| A10 | V3's LMS key co-signs a rotation at leaf 0, already used by its PoP (forged with the test-only bypass) | refused `E_INDEX_REUSE` |
| S08 | V1's owner files A10's signature as evidence; V3's key becomes `compromised` | ok |
| S09 / S10 | V3 and V2 register fresh keys (ML-DSA-44, SLH-DSA-128s) | ok ×2 |
| A11 | V1's owner tries to lock the registry | refused `E_ADMIN` |
| S11 | Admin locks in (phase 1) | ok |
| A12 | After lock-in, V1 rotates without its current PQ key | refused `E_LOCKED` |
| S12 | After lock-in, V1 rotates ML-DSA-44 → SLH-DSA-128s with its current key | ok |
| A13 | V1 rotation co-signed by its retired ML-DSA key | refused `E_OLD_SIG` |

Every refused transaction reached consensus as `MAJORITY_AGREE` with a `UserError` that rolled the state back, and every one was `FINALIZED`. Final state: phase `locked`, 4 of 4 validators `active` (coverage 10,000 bp), 9 keys, 5 burned LMS leaves, 12 logged actions, `log_head f3a462d5…78ed`.

**Storage and cost.** 13,158 bytes in total: validator records 1,444 bytes (4), key records 11,064 bytes (9), burned-leaf records 650 bytes (5). Values are JSON with hex-encoded keys, so a binary layout would roughly halve the key bytes. Per validator with one active key that is about 670 bytes for SLH-DSA-128s or LMS and about 3,220 bytes for ML-DSA-44. Projected to Bradbury's 49 validators, that is roughly 33 KB and 158 KB (a projection, not a measurement). Ethereum's proposal stores 52 bytes per validator, about 13 times less than this projection for SLH-DSA and about 62 times less than for ML-DSA. Every transaction was charged the same 78,628,000,000,823 wei (three were 235 wei more), whether it carried 19 or 20,819 bytes of calldata and whether it verified an SLH-DSA signature or was refused on the first check. `storageFeeUsed` was 0 for all 26. This matches the [execution-benchmark](../execution-benchmark/) finding that studionet prices deterministic work at a flat fee, and the [fee-estimate-accuracy](../fee-estimate-accuracy/) single-attempt figure of 78,628 Gwei.

### Cross-check: every headline number derived two or three ways

`python3 reproduce.py` computes each number in three ways. (A) [`scripts/analyze.py`](scripts/analyze.py) uses this study's own `pqreg` package. (B) [`verify.py`](verify.py) is written from the spec with no `pqreg` import: its own payload encoder, pyhsslms, dilithium-py, slh-dsa and eth-keys, and fees computed as `paid_fee_value − total_refunded` instead of `primary_fee_spent`. (C) [`scripts/crosscheck_offline.py`](scripts/crosscheck_offline.py) re-executes all 26 recorded transactions against the same contract under a CPython stand-in for the SDK and compares the result with the studionet chain reads. Results: [`data/headline_crosscheck.json`](data/headline_crosscheck.json).

| Number | (A) analyze | (B) verify | (C) offline re-execution / chain read | Agree |
|---|---|---|---|---|
| Transactions sent / accepted / refused as planned | 26 / 13 / 13 | 26 / 13 / 13 | 26 / 13 / 13 | yes |
| Outcomes matched by the other derivation | n/a | 26 of 26 | 26 of 26 | yes |
| Refusals by code | 9 codes, 13 total | same | n/a | yes |
| Fee total | 2,044,328,000,022,103 wei | same (paid − refunded) | n/a | yes |
| Storage total | 13,158 B (chain read) | n/a | 13,158 B (offline) | yes |
| Audit-log head | `f3a462d5…78ed` | same (recomputed) | same | yes |
| Keys / burned LMS leaves | 9 / 5 | 9 / 5 | 9 / 5 | yes |

Derivations (A) and (C) share the contract code. Their agreement shows that the chain ran that code as tested. It does not show that the code is right; (B) and the NIST vectors cover that.

### Controls (where the effect must not appear)

Each pair varies one thing. The refusal must appear in the treated step and not in the control.

| Control (expected: accepted) | Treated (expected: refused) | Varied | Result |
|---|---|---|---|
| S10, intact SLH-DSA proof by key v2b | A07, same key, one byte flipped | signature integrity | ok / `E_POP` |
| S01, first submission | A01, byte-for-byte resend | replay | ok / `E_SEQ` |
| S06, rotation without the old key, open phase | A12, rotation without the old key, after lock-in | phase | ok / `E_LOCKED` |
| S05, old LMS key co-signs at a fresh leaf | A10, old LMS key co-signs at a used leaf | leaf reuse | ok / `E_INDEX_REUSE` |
| S12, co-signed by the current key | A13, co-signed by the retired key | key currency | ok / `E_OLD_SIG` |

The fee is also a null result: the effect "a heavier verification costs more" did not appear. All 26 fees fell within 235 wei of each other (C9).

### Uncertainty budget

| Number | n | Spread / interval | Sources of error and variance |
|---|---|---|---|
| Outcomes (26 of 26 as planned) | 26 transactions, **one live run**, **one transaction per attack type** | none observed. Every transaction was unanimous among voting validators (23 had 3 agree + 2 idle, 3 had 4 agree + 1 idle) | Deterministic code with no LLM or web calls, so validator nondeterminism does not apply. Small n: each attack was tried once, with one key and one payload. Not rerun live (budget and time); reproduced offline exactly (C7) |
| Fee per transaction | 26 | min 78,628,000,000,823, max 78,628,000,001,058 wei | Studionet pricing only. A network that prices calldata or storage would not give a flat fee. Two derivations agree exactly |
| Storage bytes | 1 final state | exact; chain read and offline re-execution equal | Depends on the encoding (JSON with hex keys). The per-validator and 49-validator figures are projections from these records, not measurements |
| Leader processing time | 26 | 215-506 ms; no interval reported | Host overhead and network noise dominate. A refusal on the first check (215 ms) and a full SLH-DSA verification (247 ms) overlap. Not a cost model |
| Local verify timings | 15 runs each, one machine | median only | CPython, not GenVM WebAssembly; machine-dependent |
| LMS lifetime (0.7 / 687 days) | 1 input (median operator transaction count) | no interval | Assumes all 12,982 transactions fell after Bradbury's first transaction (8.5 days); earlier activity would lengthen the lifetimes. Operators vary from 0 to 25,177 transactions |
| Vector agreement (199 of 199) | 199 fixed vectors | exact | Covers only the parameter sets and interfaces NIST publishes; pre-hash modes not tested |

## Limitations and strongest counter-argument

**The strongest counter-argument.** A skeptical GenLayer engineer would say: *"This registry protects nothing. Votes are ordinary account transactions signed with secp256k1, as quantum-exposure found. Until the node and the consensus contract check PQ signatures, a registered PQ key is never used. And every registration is authorised by an owner transaction and an operator ECDSA signature, exactly the keys a quantum attacker would break. An attacker who can forge them can register their own PQ key."*

**My answer.** The first half is right: by itself the registry secures no vote, and R3 and R4 are only a plan. The second half is the reason to register early. A registration made while secp256k1 is still unbroken is authenticated by keys that are still sound. After lock-in, changing it needs the registered PQ key, so a later break of the classical keys cannot rewrite it (A12 and A13 show both rules holding on chain). The window that remains is before lock-in: an attacker who already holds an owner key could register their own PQ key first. Owners can see their entry with `get_validator` and revoke it, but this design does not close that window, and that is why the lock-in must be announced well ahead. Ethereum's proposal makes the same trade. The registry buys time and an orderly migration, not protection on its own.

Other limits:


- **Studionet, not a GenLayer validator network.** The validator set is an admin mirror, not read from GenStaking. The ValidatorWallet addresses are synthetic. Nothing here checks that a real owner or operator agrees.
- **XMSS is not implemented.** LMS stands in for it. Ethereum's XMSS variant (Poseidon2, KoalaBear, target-sum encoding) is a different construction, and its sizes are quoted, not measured.
- **Votes are not signed with the PQ keys.** R3 and R4 are a plan. The registry stores keys and verifies registry actions only.
- **Lost PQ key after lock-in.** The prototype has no recovery path. It needs governance, and the Ethereum post leaves it open too.
- **Epoch-aligned activation is not implemented.** Keys take effect immediately on studionet, which has no epochs. R1 says they should not in production.
- **Timing is not a cost model.** Leader processing time (215-506 ms) mixes host overhead with verification, and the local timings are CPython, not GenVM's WebAssembly.
- **Fee results are studionet's.** A network that prices storage or calldata would charge the 16 KB SLH-DSA registrations more.
- **The source pages were read through a web-fetch tool.** The sandbox's own HTTP client was refused for ethresear.ch and docs.genlayer.com, so those pages are paraphrased with dates, not saved and hashed.
- **My implementations are research code**, checked against NIST vectors and three independent libraries but not audited, and not constant-time. Verification handles no secrets, but the signing path (LMS) would need a hardened implementation for real keys.

## Reproduce

```
python3 reproduce.py          # ONE command: every README number from raw data, three derivations, controls, manifest, verify, leak scan
                              # (if the pinned libraries are missing it builds ./.venv from requirements.txt and re-runs itself there)
bash run_all.sh               # offline: build, genvm-lint, then reproduce.py --tests
bash run_all.sh --live        # also resume the studionet run (needs /tmp/glv with genlayer-py, dilithium-py, slh-dsa)
bash run_all.sh --vectors     # also re-extract the NIST ACVP vectors from usnistgov/ACVP-Server @ c719d09b
python3 verify.py             # independent check only
```

Raw data: `data/live/` (run log with every argument, raw transactions, chain reads, public halves of the test keys) and `data/vectors/` (NIST ACVP subsets), each hashed in [`data/RAW_SHA256SUMS`](data/RAW_SHA256SUMS). Every file is also hashed in `MANIFEST.json`, except `data/crosscheck_verify.json`, which `verify.py` rewrites on each run. Offline dependencies are in [`requirements.txt`](requirements.txt). The `pqreg` verifiers themselves are standard library only. The live runner keeps one throwaway role, `pqreg-demo`, in `~/.config/glkit/keys.json`, written only under an exclusive lock on `keys.json.lock`. All demo keys are derived from it and marked test-only ([`data/live/demo_keys_public.json`](data/live/demo_keys_public.json) lists their public halves). LMS leaf state lives in `~/.config/glkit/pqreg-state/`, outside the repository.

## Verified and not verified

| Claim | Status |
|---|---|
| The LMS, ML-DSA and SLH-DSA verifiers are correct | **verified** against 199 of 199 NIST ACVP vectors, including negative cases (`tests/test_vectors.py`), and in both directions against pyhsslms, dilithium-py and slh-dsa |
| Round trip, tamper (message, 4 signature positions, key, length) and cross-scheme cases | **verified** offline for all four parameter sets (`tests/test_crypto_roundtrip.py`) |
| The index guard never hands out a leaf twice: concurrent processes, restored backup, second machine, exhaustion, re-sign | **verified** offline (`tests/test_state_guard.py`, 9 tests) |
| Every headline number agrees across two or three derivations; 5 of 5 control pairs behave as controls | **verified** by `reproduce.py` |
| The deployed contract is the tested code | **verified**: build output equals the deployed file, blocks pasted verbatim, `genvm-lint` passes (`tests/test_build.py`) |
| Each studionet transaction ended as planned, for the stated reason | **verified** by `verify.py`. It replays the run from the raw transactions with its own payload encoder and other libraries, predicts every outcome independently (26 of 26 agree), checks the on-chain calldata carries the recorded arguments, and recomputes `log_head`, final validator and key state, burned leaves and the summary numbers |
| PQ verification runs inside GenVM | **verified** on studionet for LMS-M32, LMS-M24, ML-DSA-44 and SLH-DSA-SHA2-128s. ML-DSA-65/87, SLH-DSA-128f and SHAKE-128s are verified offline only |
| Fee does not depend on scheme or calldata size on studionet | **observed** for these 26 transactions |
| LMS lifetimes at the median operator rate | **estimate**: the rate assumes all 12,982 transactions fell after Bradbury's first transaction |
| The cut-over plan is right for GenLayer | **not verified**: a proposal for the team |
| No secret in this folder | **verified** by `scripts/leak_scan.py` (616 candidate secrets, 0 hits) and by `verify.py` |

If the GenLayer team sees an error, I will correct it: open an issue or message me on Telegram (@yoyofx333).
