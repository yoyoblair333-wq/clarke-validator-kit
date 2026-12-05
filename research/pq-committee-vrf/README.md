# A hash-only, post-quantum committee draw for GenLayer: Merkle-committed per-epoch outputs verified inside GenVM, √stake selection kept unbiased, and the last-revealer bias measured

> **Note for reviewers.** This is a research prototype, not a drop-in replacement for GenLayer's ECVRF and not a vulnerability report. Nothing here touches Bradbury, Clarke or any real validator. The live part ran on studionet with throw-away keys (32 transactions, budget 40); the 48 "validators" are simulated by one key holder using Bradbury's epoch-9 stake table. Claims, tests and pass thresholds were written to [`data/prereg.json`](data/prereg.json) before the simulation and before any transaction. If the team sees an error or wants wording changed, I will correct it the same day: open an issue or message me on Telegram (@yoyofx333).

**Can GenLayer's ECVRF committee draw be replaced by a hash-only verifiable draw that GenVM can check, and does it keep √stake-weighted selection unbiased? As a mechanism, yes; as a drop-in, no. Each validator commits once to a Merkle root over its per-epoch outputs; in each epoch it reveals one output with a 548-byte proof. A contract checks every proof in GenVM, scores each validator with SHA-256 against a beacon built from the previous epoch's reveals, and draws a √stake-weighted committee using only integer arithmetic. On studionet, 20 of 20 epochs (960 proofs) verified in GenVM, and 6 of 6 tampered proofs were rejected with the planned error. Over 10,000 offline epochs on Bradbury's stake table, seat frequencies match √stake (first seat χ² = 62.5, df 47, p = 0.065; fitted exponent 0.47, 95% CI 0.44 to 0.51). A linear-stake draw on the same outputs is flagged (p ≈ 10⁻¹⁴⁰). An independent JavaScript verifier agreed on all 480,960 proofs and 20,020 committees. The cost is size and one bias. The proof is 548 bytes against 80 for an ECVRF. The last validator to reveal can withhold, which almost doubles its chance of a seat in the next draw: at most 1.94×, within the pre-registered 2× bound. Studionet charged every transaction the same 0.0000786 GEN, so its fee did not separate this design from a keccak-only baseline.**

Date: December 4, 2026 (UTC). Author: 3books / ForeignRiches Capital, Clarke validator operator. Network: GenLayer studionet (chain 61999), contract `0x4d4Ea29d7b24e6d0B92467e7E43d62D1a2DC416D` (deploy `0x4123b412…3811`). Pre-registration: `2026-12-04T23:26:13Z`, SHA-256 `da9419ca…a316`; first transaction `23:39:50Z`. Code: [`pqvrf/`](pqvrf/) (Python, standard library for the protocol), contract [`contracts/pq_committee_vrf.py`](contracts/pq_committee_vrf.py), independent verifier [`js/verify.mjs`](js/verify.mjs) (@noble/hashes 2.4.0), [`scripts/`](scripts/). Numbers: [`data/summary.json`](data/summary.json). One command: `python3 reproduce.py`. Hashes: [`MANIFEST.json`](MANIFEST.json).

## Key numbers

| What | Number | `summary.json` field |
|---|---:|---|
| On-chain epochs whose 48 proofs all verified **inside GenVM** | **20 of 20** (960 proofs) | `c1_epochs_accepted_in_genvm` |
| Tampered proofs rejected on chain with the planned error, epoch unchanged (wrong epoch, wrong path, reused leaf, key not in set, flipped bit, substituted root) | **6 of 6** | `c1_tampers_rejected_on_chain_with_planned_code` |
| ...and offline, Python / JavaScript | 6 of 6 / 6 of 6 | `c1_tampers_rejected_offline_*` |
| Offline epochs, Bradbury epoch-9 stakes (48 validators, k = 5) | 10,000 (480,000 proofs) | `c2_offline_epochs` |
| First-seat frequencies vs √stake: Pearson χ², df 47 | **62.49, p = 0.065** (pass: p > 0.01) | `c2_primary_*` |
| All-seat inclusion vs exact √stake inclusion probabilities, Monte Carlo null (1,000 histories) | X² = 43.96, **p = 0.43** | `c2_secondary_*` |
| Stake exponent fitted from first seats (documented 0.5) | **0.47** (95% CI 0.44 to 0.51) | `c2_beta_hat_first_seat` |
| Power control: linear-stake draw on the same outputs, same test | χ² = 812.6, **p = 3×10⁻¹⁴⁰, flagged** | `c2_power_control_linear_*` |
| Calibration: false alarms of the primary test on 1,000 simulated fair histories, α = 0.01 | 0.6% (95% CI 0.3 to 1.3%) | `c2_calibration_false_alarm_rate` |
| On-chain committees equal to the offline recomputation, Python / JavaScript | **20 of 20 / 20 of 20** | `c2_onchain_committees_match_*` |
| JavaScript re-verification: proofs / committees, 100% match | **480,960 / 20,020** (480,000 + 960; 10,000 √stake + 10,000 linear + 20 on chain) | `js_*` |
| Proof per validator-epoch at Merkle depth 16 (65,536 epochs per key) | **548 bytes** (pre-registered limit 563); ECVRF: 80 to 81 | `c3_proof_bytes_*` |
| One epoch, 48 reveals in one transaction: calldata | 26,425 bytes (keccak onion baseline: 1,656) | `c3_fees` |
| Fee charged per transaction, epoch reveal / keccak-only baseline | **78,628 Gwei / 78,628 Gwei** (ratio 1.000; studionet's fee is flat) | `c3_fees` |
| Last revealer's best-of-two advantage for its next seat, worst validator and committee size (exact) | **1.94×** (pre-registered bound 2×) | `c4_worst_ratio_exact` |
| Same, real-protocol Monte Carlo, smallest validator, k = 5 (20,000 trials) | 1.89× | `c4_mc_smallest_k5_ratio` |
| Studionet transactions sent (budget 40) | 32 | `transactions_sent` |

## Claims, checks and results

Claims, tests and thresholds are as pre-registered in [`data/prereg.json`](data/prereg.json) (written 13.6 minutes before the first transaction; that order can be checked on chain). This table records the outcomes after the run. Deviations are listed under [Deviations](#deviations-from-the-pre-registration).

| # | Claim | Pass threshold | Observed | Status |
|---|---|---|---|---|
| C1 | Valid proofs verify in GenVM Python; tampered proofs are rejected | 20/20 epochs (960 proofs) accepted; 6/6 tampers rejected with the planned code, epoch unchanged; 6/6 offline in both verifiers | 20/20, 960; 6/6 (`E_EPOCH`, `E_PROOF` ×3, `E_UNKNOWN`, `E_ROOT_COMMITTED`); 6/6 and 6/6 | **Pass** |
| C2 | The draw keeps √stake selection unbiased | first-seat χ² p > 0.01 and inclusion p > 0.01; linear draw flagged at p < 0.01; 20/20 on-chain committees match offline; JavaScript 100% | p = 0.065 and 0.43; linear p = 3×10⁻¹⁴⁰; 20/20 (Python and JS); 480,960 proofs and 20,020 committees | **Pass** |
| C3 | Proof size and cost | proof ≤ 563 bytes; fees reported | 548 bytes; 78,628 Gwei per transaction, same as the baseline | **Pass** (size); fee: no difference measurable on studionet |
| C4 | Last-revealer withholding advantage bounded | max ratio ≤ 2.0 over all 48 validators and k ∈ {5, 7, 13} | 1.94 (smallest validator, k = 5); Monte Carlo agrees (joint χ² p = 0.28) | **Pass**, but weak: the union bound guarantees ≤ 2, and the measured worst case nearly reaches it (see C4) |

## What GenLayer uses today (verified from docs and source)

- **Consensus v0.6 documents an ECVRF.** The protocol-randomness page ([source](https://github.com/genlayerlabs/genlayer-docs/blob/main/pages/understand-genlayer-protocol/core-concepts/optimistic-democracy/protocol-randomness.mdx), genlayer-docs `264e880c`, read 2026-12-04; [live page](https://docs.genlayer.com/understand-genlayer-protocol/core-concepts/optimistic-democracy/protocol-randomness)) says: `ConsensusManager` stores `recipientRandomSeed[recipient]`. The next input is `keccak256("GenLayer/ConsensusManager/seed-advance/v1" || current recipient seed)`. The responsible validator supplies "an ECVRF proof and its registered operator public key". The contract checks the key, verifies the proof, and stores the output as the next seed. The page also says: "The v0.6 seed advance is not an ordinary ECDSA-signature hash chain". The draw is not a threshold beacon: a validator can withhold its unique output, which the protocol treats as a liveness failure. The first seed comes from "transaction-creation entropy". The node changelog for v0.6.0 agrees: "Prove activations and leader proposals with an ECVRF proof from the operator key" (`content/validators/changelog/v0.6.0.mdx`).
- **The curve and cipher suite are not stated.** The docs do not name them, and the node and deployed-contract sources are not public. The operator key it is bound to is a secp256k1 point ([quantum-durable-verdicts](../quantum-durable-verdicts/), rows A6 and B4; the curve of the VRF itself is that study's inference). Either way it is elliptic-curve, so Shor's algorithm would break it.
- **The public reference contracts are older and differ.** In genlayer-studio `hardhat/contracts/v2_contracts/utils/RandomnessUtils.sol` (commit `c9407295`, July 2026; unchanged in `cc86bd7`, Nov 27, 2026), `updateRandomSeed` recovers an **ECDSA signature** over the EIP-191 hash of the seed and sets the new seed to `keccak256(signature)`. This is the "ECDSA-signature hash chain" that the v0.6 docs say they replaced. I did not check deployed bytecode.
- **Selection rule.** Weight = (α·self + (1−α)·delegated)^β with α = 0.6, β = 0.5 (`staking.mdx`). Members are drawn "randomly from the active set, weighted by validator selection weight", with successive draws excluding identities "already consumed by that selection" (protocol-randomness page). This kit measured on Bradbury that seats follow √stake: exponent 0.51, 95% CI 0.49 to 0.53 ([jury-fairness](../jury-fairness/)); see also [bradbury-consensus](../bradbury-consensus/).
- **No standard post-quantum VRF.** The ECVRF is specified in RFC 9381 (IRTF, Informational, August 2023), with proofs of 80 bytes (edwards25519) or 81 bytes (P-256). Its security rests on discrete logarithms, which Shor's algorithm breaks. NIST's post-quantum standards cover key establishment and signatures (FIPS 203, 204, 205, plus SP 800-208), as read in [quantum-durable-verdicts](../quantum-durable-verdicts/). I found no NIST standard for any VRF, classical or post-quantum.

## How this differs from existing kit work

| Study | Its question | Overlap |
|---|---|---|
| [quantum-durable-verdicts](../quantum-durable-verdicts/) | Post-quantum audit of the stack; LMS co-signed verdict receipts | **It names the gap this study works on**: committee randomness (row B4) is "the hardest PQ item, no NIST-standard PQ VRF exists". It gives no design. This study proposes one and measures it. No shared code. |
| [pq-key-registry](../pq-key-registry/) | Binding PQ **signature** keys to validators (LMS, ML-DSA, SLH-DSA) | None in scope: signatures and the key registry are **not** redone here. Shared idea: a commitment registered once, in a contract, that cannot be replaced. A deployment would register the Merkle root here under the PQ key that study binds. |
| [jury-fairness](../jury-fairness/), [bradbury-consensus](../bradbury-consensus/), [committee-capture](../committee-capture/) | Is the live draw √stake? What does capture cost? | Their measured selection rule is the target this design must reproduce; the stake table comes from [stake-economics](../stake-economics/). No new chain measurement here. |
| [reveal-timing](../reveal-timing/) | Who can see the ECVRF draw early, and who reveals votes last | Same kind of question, different object: there, the activator's ECVRF withholding; here, the last revealer's beacon withholding (C4). |

**Overlap verdict: no overlap in question.** This is the first kit study of the randomness primitive itself. It reuses kit data (stake table) and conventions (key handling, throttled studionet client, manifest, leak scan), not code.

## In plain language

GenLayer picks a small jury of validators for every transaction. To keep that fair, nobody may be able to steer who gets picked. Today each draw is driven by an **ECVRF**: a validator turns the current seed into a new random number with its elliptic-curve key and proves it did so honestly, and with only one possible answer. A large quantum computer could recover that key from its public half. The answer would still be unique, but the proof would no longer show that the key's owner made it.

This study replaces the elliptic curve with nothing but a hash function (SHA-256). Each validator writes down, in advance, a secret random number for every future epoch: 65,536 of them. It publishes only one 32-byte fingerprint of the whole list (a **Merkle root**). In each epoch it reveals that epoch's number together with a short proof that the number sits at the right place in the list. Nobody can swap a number after the fact, because that would change the root. Hash-based constructions are generally considered safe against quantum computers, needing at most larger outputs.

One problem remains. Each validator knows all its future numbers. If those numbers alone decided the jury, a validator could keep generating lists until it found a lucky one. So each epoch's jury also depends on a **beacon**: a hash of every number revealed in the previous epoch, which nobody can know when the list is fixed. The price is a small, well-known bias. Whoever reveals last can see the beacon both ways: with its number included, or withheld. It can choose. C4 measures how much that choice is worth.

## 1. Design (the specification the JavaScript verifier was written from)

| Item | Definition |
|---|---|
| Output | `y_e = SHA256("GLPQVRF/v1/y\0" ‖ sk ‖ u32(e))`, secret until revealed |
| Leaf | `SHA256("GLPQVRF/v1/leaf\0" ‖ u32(e) ‖ y_e)`; the leaf binds the epoch |
| Node | `SHA256("GLPQVRF/v1/node\0" ‖ left ‖ right)`; depth 16 |
| Commitment | Merkle root, registered once; a second registration for the same validator fails `E_ROOT_COMMITTED`, a reused root fails `E_DUP_ROOT` |
| Proof | `u32(e) ‖ y_e ‖ 16 sibling hashes` = **548 bytes**; leaf index = `e − first_epoch`, so each epoch has exactly one valid opening |
| Beacon | `beacon_{e+1} = SHA256("GLPQVRF/v1/beacon\0" ‖ u32(e) ‖ beacon_e ‖ for each revealer in id order: u16(id) ‖ y_e)`. Genesis: `SHA256("GLPQVRF/v1/genesis\0" ‖ SHA256(roots) ‖ entropy)`, entropy = the registration transaction's datetime (a trusted bootstrap, like v0.6's first seed) |
| Activation | genesis validators from epoch 1; a later key is eligible from **registration epoch + 2**, so its outputs were fixed before the beacon they meet existed |
| Score | `SHA256("GLPQVRF/v1/score\0" ‖ y_e ‖ beacon_e)` (H(y_e ‖ beacon_e), domain-tagged) |
| Weight | `isqrt((6·self + 4·delegated) / 10)`, stakes in wei: α = 0.6, β = 0.5 |
| Draw | `key = ((256·2⁶⁴ − log2fp(score + 1)) << 96) // weight`. Here `log2fp` is a fixed-point log₂ with 64 fractional bits, computed in integers by repeated squaring of a 128-bit mantissa. The committee is the k smallest keys (ties go to the lower id), and seat order is key order. Smallest −ln(U)/w is an exponential race, which is exactly successive weighted sampling without replacement (Efraimidis and Spirakis, *Information Processing Letters* 97(5), 2006; checked by exact enumeration in `tests/test_core.py`). Only integers are used, so GenVM, CPython and JavaScript agree bit for bit. |
| Baseline | keccak-only hash onion: register `keccak^4(seed)`; epoch e reveals a value whose keccak equals the last one (1 Keccak-256 per reveal; same beacon and draw) |

This is in the spirit of X-VRF (Buser et al., [ePrint 2021/302](https://eprint.iacr.org/2021/302)): one hash-based one-time output per epoch, with uniqueness enforced by what the chain has recorded. X-VRF builds on XMSS (maximum proof 3 KB per its abstract) and evaluates arbitrary inputs. This design is weaker and smaller. Its outputs are fixed at key generation, so it needs the beacon. Ghosh, Dutta and Mukhopadhyay ([ePrint 2026/052](https://eprint.iacr.org/2026/052), "Key Updatable Hash Based VRF") build a multi-layer XMSS-based post-quantum VRF with multiple evaluations per key and key updates, which addresses key renewal better than the single Merkle tree used here.

The contract ([`contracts/pq_committee_vrf.py`](contracts/pq_committee_vrf.py)) contains the block between the `PQVRF CORE` markers of [`pqvrf/core.py`](pqvrf/core.py) byte for byte (test-enforced). Its SHA-256 `a99ea4d3…fb7b` equals the deployed source. It passes `genvm-lint check` (lint and SDK validation).

## 2. Results

### C1: verification inside GenVM

| Step | Transactions | Outcome |
|---|---:|---|
| Deploy (depth 16, k = 5); register 48 validators (one batch, 3,168 bytes) | 2 | accepted; genesis beacon from entropy `2026-12-04T23:40:05.985402Z` |
| Reveal epochs 1-20, each 48 proofs in one transaction | 20 | **all accepted**; each returned its committee and the next beacon |
| Tamper transactions while epoch 11 was open (one proof each; register for the last) | 6 | **all rejected**, each with the planned code; the open epoch stayed 11 |
| Keccak onion baseline: register + 3 epochs | 4 | accepted |

| Tamper | What was sent | Error on chain (leader) |
|---|---|---|
| wrong epoch | validator 5's valid proof for epoch 12, sent in epoch 11 | `E_EPOCH validator 5` |
| wrong path | its epoch-11 proof with the level-2 sibling taken from validator 6's proof | `E_PROOF validator 5` |
| reused leaf | its epoch-10 output and path (already public), relabelled as epoch 11 | `E_PROOF validator 5` |
| key not in set | a valid proof under a root that was never registered, as id 48 | `E_UNKNOWN validator 48` |
| flipped bit | one bit of y flipped | `E_PROOF validator 5` |
| substituted root | validator 0 re-registers with a new root | `E_ROOT_COMMITTED validator 0 already committed a root` |

Every transaction hash is in [`data/live/tx_log.jsonl`](data/live/tx_log.jsonl) and [`data/live/tx_table.csv`](data/live/tx_table.csv). The full transactions are in [`data/live/txs/`](data/live/txs/), and the exact bytes sent are in [`data/live/blobs/`](data/live/blobs/). Each blob was found byte for byte inside its transaction's calldata.

### C2: is √stake selection kept unbiased?

Data: [`data/c2_stats.json`](data/c2_stats.json), [`data/c2_by_validator.csv`](data/c2_by_validator.csv).

Pre-registered tests on 10,000 offline epochs: 48 validators with Bradbury's epoch-9 self-stakes (42,004 to 425,176 GEN), k = 5, depth 16. The simulation keys are public by design, so anyone can regenerate every proof.

| Test | n | Statistic | p | Verdict |
|---|---:|---:|---:|---|
| **Primary:** first seat vs w/Σw (exact for successive sampling) | 10,000 | χ² = 62.49, df 47 | **0.065** | consistent with √stake |
| **Secondary:** all-seat inclusion vs exact inclusion probabilities (numerical integration; within 3.7×10⁻⁴ of 4,000,000 Monte Carlo draws), null from 1,000 simulated histories | 50,000 seats | X² = 43.96 (null median 42.3) | **0.43** | consistent |
| Per validator, both families, Bonferroni (family α 0.01, \|z\| > 3.88) | 48 × 2 | max \|z\| = 3.25 | | 0 flagged |
| Exponent fitted from first seats (profile likelihood) | 10,000 | β̂ = 0.474 | 95% CI 0.438 to 0.511 | includes the documented 0.5 |
| **Power control:** linear stake, same outputs and beacons | 10,000 | χ² = 812.6; β̂ = 0.977 (0.942 to 1.011) | **3×10⁻¹⁴⁰** | flagged, as required |
| Calibration: 1,000 simulated √stake histories | 1,000 | false alarms at 0.01 | 0.6% (0.3 to 1.3%) | test is not anti-conservative |
| Power vs linear (1,000 simulated linear histories) | 1,000 | flagged | 100% (99.6 to 100%) | |
| Sensitivity (not pre-registered): true β = 0.45 / 0.55 / 0.6 | 200 each | flagged | 6% / 5% / 60% | at 10,000 epochs the χ² test sees only large exponent errors; the β̂ interval (±0.036) is the sharper statement |

**On chain:** the 20 committees the contract computed equal the offline recomputation from the saved calldata in Python and in JavaScript (20 of 20 each), and all 20 beacons match. Per-validator counts with Wilson 95% intervals: [`data/c2_by_validator.csv`](data/c2_by_validator.csv).

### C3: size and cost

| | Hash-only draw (this design) | Keccak-only hash onion | ECVRF (RFC 9381) |
|---|---:|---:|---:|
| Proof per validator-epoch | **548 bytes** | 32 bytes | 80 (edwards25519) / 81 (P-256) |
| Hashes to verify one reveal | 17 SHA-256 (+1 for the score) | 1 Keccak-256 | elliptic-curve operations |
| Random access (check epoch e from the root alone) | yes | no: needs the previous reveal (or e hashes from the tip) | yes |
| Studionet epoch transaction, 48 reveals: calldata | 26,425 bytes | 1,656 bytes | not measured |
| **Fee charged** (median of 20 / 3) | **78,628 Gwei** | **78,628 Gwei** | |
| Leader time, median (range) | 2,295 ms (1,040 to 2,613) | 2,477 ms (1,206 to 2,551) | |
| Local CPython: verify one proof / draw 48 | 8.3 µs / 0.35 ms | 3.0 µs per keccak (pycryptodome) | |

- **On studionet both cost the same.** Every one of the 32 transactions cost 78,628 Gwei plus at most 1,294 wei. Studionet's fee follows the receipt, not the calldata or the compute; the storage bucket was 0. [fee-estimate-accuracy](../fee-estimate-accuracy/) and [execution-benchmark](../execution-benchmark/) found the same. Batched, that is 1.6 µGEN per validator-epoch. In a real deployment each validator would send its own reveal, so the cost would be one transaction per validator per epoch.
- **What if calldata were charged?** The transactions' own policy snapshot lists `calldata_gas_per_byte` 16 at a gas price of 250,000,000 wei. If that were applied (studionet did not apply it), an epoch would cost 0.000106 GEN against 0.0000066 GEN for the onion. That is 16 times more, or about 2.2 µGEN per validator-epoch.
- Leader times are bimodal (about 1.1 s or 2.4 s) for both methods, so GenVM's verification compute is below the noise. These are proofs at depth 16. Depth 20 (about a million epochs) would add 128 bytes.

### C4: the last revealer's choice

Data: [`data/c4_withholding.json`](data/c4_withholding.json), [`data/c4_by_validator.csv`](data/c4_by_validator.csv).

The last validator to reveal in epoch e has seen every other reveal. It can compute `beacon_{e+1}` with its own reveal (B1) and without it (B0). It knows its own `y_{e+1}` but nobody else's, so it keeps the beacon that gives it the smaller key. Its key becomes the smaller of two independent Exp(w) draws, which is Exp(2w). **For one draw, withholding is worth exactly a doubled weight.** The ratio also cannot exceed 2: a seat under the chosen beacon implies a seat under B0 or under B1, so its probability is at most the sum of the two (union bound). The pre-registered bound is therefore guaranteed for one withholder; what the measurement adds is how close to 2 it gets, which is closest for small validators and small committees.

| k | Worst ratio, exact (validator) | Best ratio (validator) | Two-epoch ratio, including the forfeited epoch-e seat |
|---:|---:|---:|---:|
| 5 | **1.936** (42,004 GEN) | 1.810 (425,176 GEN) | 1.443 |
| 7 | 1.913 | 1.750 | 1.422 |
| 13 | 1.842 | 1.579 | 1.359 |

Second way: a Monte Carlo of the real protocol (pqvrf hash functions end to end, 20,000 trials per case). It gave 1.889 / 1.926 / 1.858 for the smallest validator at k = 5 / 7 / 13, and 1.874 / 1.756 / 1.576 for the largest. One of 12 Monte Carlo 95% intervals missed its exact value (the largest validator's fair rate at k = 5, z = −2.37). Together the 12 agree with the exact values (χ² = 14.3, df 12, p = 0.28; this treats the fair and attack estimates within a case as independent, which is approximate).

Beyond the pre-registered single withholder (not pre-registered, so read as context):

| Scenario | Ratio to fair seats |
|---|---:|
| Coalition of c last revealers, 2^c beacons (smallest validator, k = 5): c = 1 / 2 / 3 | 1.94 / **3.63** / **6.45** |
| The same validator is last **every** epoch, myopic policy, 200,000 epochs: 42,004 GEN at k = 5 / 13; 425,176 GEN at k = 5 / 13 | 1.84 / 1.63; 1.59 / 1.28 |
| Score per transaction, H(y ‖ beacon ‖ tx), m draws per epoch (smallest, k = 5): m = 1 / 10 / 100 / 600 | 1.92 / 1.61 / 1.20 / **1.08** |

The bias is real and it compounds with collusion. It is cheap to dilute: Bradbury averaged about 600 rounds per epoch, and with that many per-transaction draws one withholding moves a validator's epoch total by about 8%. For comparison, GenLayer's v0.6 activator can also withhold its unique ECVRF output and force a fresh draw (protocol-randomness page; [reveal-timing](../reveal-timing/)). Withholding there costs a strike; here, a missing reveal should be slashable for the same reason.

## Every headline number, two ways

`reproduce.py` writes [`data/headline_crosscheck.json`](data/headline_crosscheck.json); every row must agree for the run to pass.

| Number | Way 1 | Way 2 |
|---|---|---|
| Offline proofs verified; proof-stream SHA-256; final beacon | Python (`pqvrf`) | JavaScript (@noble/hashes), from the streamed bytes |
| 10,000 √stake and 10,000 linear committees | Python file | JavaScript recomputation |
| Primary χ² and p | scipy, and by hand (`chi2.sf`) | JavaScript (own incomplete-gamma) |
| Exact inclusion probabilities | numerical integration | 4,000,000-draw Monte Carlo (max difference 3.7×10⁻⁴) |
| On-chain committees, beacons, 960 proofs, onion committees | Python replay of the calldata | JavaScript replay |
| Tamper outcomes | chain (leader error) | Python and JavaScript, offline |
| Fees | parsed from raw transactions | `tx_table.csv` |
| Proof size | formula 4 + 32 + 32·16 | measured in the sent blobs |
| C4 ratio | exact integration | real-protocol Monte Carlo |

## Controls

- **Power control:** the same chi-square test flags a linear-stake draw (p = 3×10⁻¹⁴⁰; 1,000 of 1,000 simulated linear histories).
- **Calibration control:** on simulated fair histories the test raises false alarms at 0.6%, below the nominal 1%.
- **Tamper controls:** the same validator, epoch and beacon were used for each tamper. The honest proof was accepted in the next transaction (epoch 11), and each tamper was rejected.
- **Baseline:** the keccak onion uses the same contract, the same draw and the same 48 validators. Only the verification differs.
- **Exactness:** the exponential-race integral equals brute-force enumeration of successive sampling on small cases (`tests/test_core.py`).

## Deviations from the pre-registration

1. **C4 Monte Carlo consistency.** I planned to report per-case agreement. One of 12 intervals missed (z = −2.37), so after seeing the results I added a joint χ² (p = 0.28). The pre-registered C4 criterion (exact ratio ≤ 2) is unaffected.
2. **Added after the fact, labelled "not pre-registered":** the β sensitivity table, coalitions, the sustained attacker, per-transaction draws, local timings, and the hypothetical calldata fee.
3. **Contract details not fixed in the pre-registration:** storing the genesis entropy, and sending one proof per tamper transaction. The design file `pqvrf/core.py` is byte-identical to the one hashed in the pre-registration (test-enforced).
4. **Onion seeds:** the third onion reveal is the seed itself, so those seeds are public. The leak scan covers every secret that must stay secret.
5. **Order of work:** the pre-registration preceded the first transaction, which is checkable on chain. That it also preceded the offline simulation is my statement and cannot be checked independently.

## Limitations and strongest counter-argument

**Strongest counter-argument: this is not a VRF in the sense GenLayer needs, and the hash onion is cheaper.** GenLayer's ECVRF gives every transaction a fresh output that nobody, including the prover, knows before activation. Here, once an epoch's reveals and beacon are public, **anyone can compute every committee of that epoch for any transaction ID** (with per-transaction scores), or the epoch's one committee, before the transaction is activated. That opens a window for targeted bribery or denial of service that the per-transaction ECVRF closes. The design also brings back a last-revealer bias (C4) that grows to 3.6× and 6.5× for two- and three-member coalitions. If a precommitted hash chain is acceptable, the keccak onion does the same job with 32-byte reveals and 16× less calldata. The Merkle tree buys only random access and stateless verification against one root. That matters for light clients and for missed epochs, not for the fee.

Other limits:

- **Research prototype.** Not audited and not constant-time; prover-side code builds the whole tree in memory (2 MB of leaves per key). Batched reveals are a budget shortcut: in the protocol each validator reveals in its own transaction, and one bad proof must not block the others. The contract rejects a whole batch.
- **Key lifetime.** Depth 16 covers 65,536 epochs, which is long for epochs of a day or more. But a per-transaction variant needing one leaf per draw would need XMSS-style multi-tree or key-updatable constructions (ePrint 2026/052). Rotation needs the two-epoch activation rule, which I tested only offline (`tests/test_contract_direct.py`).
- **Bootstrap.** The genesis beacon depends on the registration transaction's datetime, chosen by the network. It is a trusted setup, like v0.6's "transaction-creation entropy".
- **Hash security.** SHA-256 with 256-bit outputs. Quantum (Grover-type) search halves the margin; I did not analyse multi-target attacks across 48 × 65,536 leaves, and domain tags with epoch binding are the only mitigation in the design.
- **Simulated validators.** One key holder played 48 validators; studionet's five simulated validators executed the contract. Real network latency, missed reveals and slashing were not modelled. C4 assumes rivals' outputs are unknown to the attacker; a leaked output would increase the bias.
- **Stake snapshot.** Bradbury epoch-9 self-stakes as rebuilt by this kit (no delegation), not read live from the chain today.
- **Fees are studionet's.** They say nothing about mainnet or Bradbury pricing, where 26 KB of calldata per epoch could matter.
- **GenLayer's current randomness** is as documented. The ECVRF suite and the deployed bytecode were not verified, and the public reference contracts still show the older ECDSA chain.

## Reproduce

```bash
cd research/pq-committee-vrf
(cd js && npm ci)                 # @noble/hashes 2.4.0, pinned in package-lock.json
python3 reproduce.py              # offline, about 8 minutes: manifest check of the raw data, simulation streamed into the
                                  # JavaScript verifier, C2 and C4 statistics, both replays of the on-chain run,
                                  # two-way headline table, pytest (includes genvm-lint), leak scan, manifest check
/tmp/glv/bin/python scripts/run_studionet.py   # live (genlayer-py 0.19.2); resumable, never re-sends a logged job
/tmp/glv/bin/python scripts/fetch_results.py   # saves transactions, reads the contract, builds data/live/run.json
```

Python needs numpy, scipy, pycryptodome and pytest, plus genlayer-test for the in-process contract tests; node 18 or newer is also needed. The studionet client sends at most one request every 2.5 s (24 per minute) with User-Agent `glkit-pqvrf/1.0`. Live secrets come from one role, `pqvrf`, in `~/.config/glkit/keys.json`. They are written only under an exclusive lock on `keys.json.lock`, never printed, and the leak scan of every file in this folder found none of them (0 hits).

## Verified vs not verified

| Statement | Status |
|---|---|
| 960 proofs verified inside GenVM; 6 tampers rejected with the planned codes | **Verified** (raw transactions saved; Python and JavaScript replays) |
| On-chain committees and beacons equal the offline recomputation | **Verified**, two independent implementations |
| √stake unbiased on 10,000 offline epochs; linear flagged | **Verified** (pre-registered tests, controls) |
| Contract file equals the deployed source; passes genvm-lint | **Verified** (SHA-256; linter) |
| Fees: flat 78,628 Gwei, storage 0 | **Verified for these 32 studionet transactions only** |
| Withholding bound ≤ 2× for one withholder | **Verified** (exact and Monte Carlo); coalition and per-transaction figures are models |
| v0.6 uses an ECVRF bound to the operator key | **As documented** (docs and changelog); not checked on bytecode |
| The ECVRF curve and suite | **Not verified** (not public) |
| Security of the construction as a VRF (formal) | **Not claimed.** No proof is given; uniqueness rests on SHA-256 collision resistance and the commitment, unpredictability on SHA-256 as a PRF |
| That this could replace the ECVRF on mainnet | **Not claimed** (see the counter-argument) |

## Sources read for this study (December 4, 2026)

- GenLayer docs (genlayer-docs `264e880c`, 2026-11-26; and docs.genlayer.com): protocol-randomness, staking (selection weight), validators-and-validator-roles, consensus-v06-migration, validators changelog v0.6.0.
- genlayer-studio `hardhat/contracts/v2_contracts/utils/RandomnessUtils.sol` and `ConsensusManager.sol` at `c9407295` (and `cc86bd7`).
- RFC 9381, *Verifiable Random Functions (VRFs)*, rfc-editor.org (proof lengths, status).
- Buser et al., *Post-Quantum Verifiable Random Function from Symmetric Primitives in PoS Blockchain*, IACR ePrint 2021/302 (abstract).
- Ghosh, Dutta, Mukhopadhyay, *Key Updatable Hash Based VRF*, IACR ePrint 2026/052 (abstract).
- Kit studies cited above, and the stake table `stake-economics/data/bradbury_epochs.json` (SHA-256 recorded in [`data/sources/bradbury_stake_epoch9.json`](data/sources/bradbury_stake_epoch9.json)).
