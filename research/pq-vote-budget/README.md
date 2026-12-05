# The post-quantum vote budget: what replacing ECDSA on GenLayer's consensus votes costs in bytes, per round and per day, and when hash-based aggregation pays

> **Note for reviewers.** This is arithmetic on saved chain data and published sizes, not a measurement of a post-quantum GenLayer. It sends no transactions and changes nothing. Raw Bradbury vote transactions are **not** saved in this kit, so three of the five consensus transaction sizes are estimates. They are labelled, given ranges, and carried through every total. If the team sees an error or wants wording changed, I will correct it the same day: open an issue or message me on Telegram (@yoyofx333).

**GenLayer's consensus votes are ECDSA-signed chain transactions (gap B2 in [quantum-durable-verdicts](../quantum-durable-verdicts/)). If each one carried a post-quantum signature instead, how many bytes would a round and a day add? A 5-seat round needs 11 signatures (one proposal, five commits, five reveals): 715 bytes with ECDSA today, 7.3 KB with Falcon-512, 26.6 KB with ML-DSA-44, 34.2 KB with leanSig/XMSS and 86.4 KB with SLH-DSA-128s, when each validator's public key is registered once. Sending the key with every signature adds 54% for ML-DSA-44 and 135% for Falcon-512, and almost nothing for the hash-based schemes. On Bradbury's busiest day (about 893 transactions, range 721–1,413), consensus traffic would grow from about 4.2 MB to 31.6 MB with ML-DSA-44, and signatures would go from 18% of consensus transaction bytes to 89%. A hash-based aggregate proof (leanMultisig's published 360 KiB) is smaller than individual leanSig signatures only from about 119 signatures in one phase. That is nine times Bradbury's largest committee (13), so aggregation does not pay at GenLayer's committee sizes, appeals included. Three of four pre-registered claims held. The fourth, that today's signatures are under 10% of consensus bytes, failed: they are already 14–21%, because vote transactions are small.**

Date: December 4, 2026 (UTC). Author: 3books / ForeignRiches Capital, Clarke validator operator. Data: [`data/results.json`](data/results.json) (every number below), [`data/per_round.csv`](data/per_round.csv), [`data/null_control.csv`](data/null_control.csv). Pre-registration: [`data/prereg.json`](data/prereg.json), SHA-256 `a6bf76e9…f0984c`, written before any number was computed and pinned by a test. Code: [`scripts/budget.py`](scripts/budget.py) (Python standard library, no network). Independent check: [`scripts/recompute.py`](scripts/recompute.py) (54 of 54 agree, [`data/crosscheck.json`](data/crosscheck.json)). One command: `python3 reproduce.py`. Hashes: [`MANIFEST.json`](MANIFEST.json).

## Key numbers

| What | Number | Kind |
|---|---:|---|
| Signatures per round with N seats (1 proposal + N commits + N reveals) | 1 + 2N; 11 at N = 5 | model; Bradbury's mix is 0.99 proposals, 5.01 commits and 5.01 reveals per transaction |
| Per-round authentication bytes at N = 5, registered key: ECDSA / Falcon-512 / ML-DSA-44 / leanSig / SLH-DSA-128s | 715 / **7,326** / **26,620** / 34,232 / 86,416 | arithmetic on published sizes |
| Same, key sent with every signature | 715 / 17,193 / 41,052 / 34,804 / 86,768 | arithmetic |
| Same at a 7-seat appeal / 19-seat recompute, ML-DSA-44 registered | 36,300 / 94,380 | arithmetic |
| Multiple of ECDSA, registered key: Falcon-512 / ML-DSA-44 / leanSig / SLH-DSA-128s | **10.2×** / **37.2×** / 47.9× / 120.9× | per signature, so the same at any N |
| Multiple of ECDSA, key in every tx | 24.0× / 57.4× / 48.7× / 121.4× | per signature |
| Bradbury's busiest day, consensus transactions | **893** (721–1,413) | estimated from 10,000-block windows; no daily series is saved |
| Consensus bytes that day, all five transaction types: ECDSA → ML-DSA-44 registered | **4.23 MB → 31.63 MB** (3.03–8.99 → 25.15–52.35) | estimate; ranges cover the day count and the transaction-size estimates |
| ...Falcon-512 registered / leanSig registered / SLH-DSA-128s | 11.23 / 39.68 / 94.86 MB | estimate |
| Signature share of consensus transaction bytes that day: ECDSA → ML-DSA-44 registered | **18.4% → 89.1%** (13.7–20.8% → 85.2–90.5%) | estimate |
| Whole Bradbury history, commit + reveal signatures only (49,992): ECDSA / ML-DSA-44 / with key | 3.25 / 120.98 / 186.57 MB | equals [quantum-exposure](../quantum-exposure/)'s table to the 0.01 MB (control) |
| Aggregation crossover N*, leanSig (3,112 B) against one 359.5 KiB proof | **119** signatures per phase (range 44–357) | arithmetic on leanMultisig's published benchmark |
| ...against the smaller 216.9 KiB recursion proof | 72 | arithmetic |
| Largest committee seen: Bradbury / studionet / the retired deployment | 13 / 19 / 49 | [full-history](../full-history/), [replicate-od-security](../replicate-od-security/) |
| Null control: 75 saved raw signed transactions decomposed into envelope + calldata + signature fields | **75 of 75 exact**; constant-envelope model total within 0.15%, worst single transaction 8.8% off | measured on saved bytes |
| Independent recompute agreeing with every headline | 54 of 54 | `scripts/recompute.py` |

## Pre-registered claims and outcomes

The claims, pass rules, point estimates and ranges were fixed in [`data/prereg.json`](data/prereg.json) before computing. The file has not changed since (a test checks its hash). Outcomes are in `data/results.json` → `claims`.

| # | Claim | Pass rule | Pre-registered point (range) | Observed | Verdict |
|---|---|---|---|---|---|
| C1 | Per-round authentication with ML-DSA-44, registered keys, is ≥ 30× ECDSA | ratio ≥ 30 | 37.2 (30–40) | **37.23** | **pass**, inside range |
| C2 | On Bradbury's busiest day, authentication goes from **< 10%** to **> 50%** of consensus transaction bytes | both halves | ECDSA 25% (15–40%); ML-DSA 90% (80–97%) | ECDSA **18.4%** (13.7–20.8%); ML-DSA **89.1%** (85.2–90.5%) | **fail**: the > 50% half holds, the < 10% half does not. I expected this failure at registration ("expected_verdict" in the file). Both point estimates fell inside their ranges |
| C3 | Falcon-512 with registry ≤ 12× ECDSA | ratio ≤ 12 | 10.2 (10–11) | **10.25** | **pass**, inside range. 666 bytes is Falcon's padded maximum, so this is an upper bound |
| C4 | Aggregation crossover N* > 5 | N* > 5 | 70 (50–130) | **119** (44–357) | **pass**, inside range. Stronger than stated: N* is above every Bradbury committee, so aggregation does not pay even on appeal rounds |
| Null | ECDSA byte model reproduces saved raw transactions within 1% | max error ≤ 1% per transaction | — | exact decomposition 75/75; constant-envelope model: total 0.15%, worst single transaction 8.8% | **pass for totals, fail per transaction** (see below). No raw *vote* transaction is saved, so the null runs on owner and admin transactions |

**Why C2 failed, and why that matters.** A commit transaction carries 132 bytes of calldata, and its whole signed form is about 253 bytes. The 67 bytes of signature fields (yParity, r, s with their RLP prefixes) are already a quarter of it. GenLayer's vote messages are tiny, so the signature is a large share of them already. The pre-registered "< 10%" assumed bulkier transactions. The practical reading is the other half of the claim: under any post-quantum scheme, signatures become **61–97%** of all consensus bytes, whichever scheme and key design you pick.

## How this differs from existing kit work

| Study | What it asks | Relation |
|---|---|---|
| [quantum-exposure](../quantum-exposure/) | Which keys are exposed; a signature-size table for ML-DSA and SLH-DSA over Bradbury's 49,992 commit + reveal events | **Partial overlap, reused as a control.** Its totals (3.25 / 120.98 / 186.57 MB) are reproduced exactly here. New here: rounds by committee size including appeals; proposals, activations and finalizations; Falcon-512 and leanSig/XMSS; whole-transaction bytes with the RLP envelope, so a *share* rather than signature bytes alone; the busiest day; and the aggregation crossover. That study's limitations section names aggregation and non-FIPS schemes as not evaluated |
| [pq-key-registry](../pq-key-registry/) | A working on-chain registry that binds PQ keys to validators | Complementary. This study prices what the registry saves in bandwidth (the "registered key" rows). That study prices the registry's storage (about 158 KB for 49 ML-DSA-44 validators, projected). Together: one ML-DSA-44 key record (about 3.2 KB as that prototype stores it) is repaid after 3 of that validator's signatures, since each saves 1,312 bytes; the projected 158 KB for 49 validators is repaid after about 120 signatures network-wide, roughly 11 rounds |
| [pq-verify-cost](../pq-verify-cost/) | Compute and fee of verifying PQ signatures inside GenVM | Complementary: compute, not bytes. Its measured key and signature sizes are the cross-check for this study's cited sizes (they agree) |
| [quantum-durable-verdicts](../quantum-durable-verdicts/) | Readiness audit; names the vote gap B2 | This study prices B2 |
| [replicate-od-security](../replicate-od-security/), [full-history](../full-history/) | Committee sizes, appeal ladders, event counts | Inputs only |

**Overlap verdict:** no duplication. One table (whole-history ML-DSA/SLH-DSA vote-signature megabytes) repeats quantum-exposure's, on purpose, as a control. Everything else is new.

## In plain language

Every GenLayer vote is a small blockchain transaction signed with ECDSA, the elliptic-curve scheme a future quantum computer could break. Swapping it for a post-quantum scheme makes every signature bigger, between 10 and 121 times bigger depending on the scheme. Some schemes also need the signer's public key next to each signature, because unlike ECDSA the key cannot be recovered from the signature. A **registry** stores each validator's key once on chain so that only the signature travels. **Aggregation** folds many signatures into one proof; for hash-based signatures this needs a succinct proof system, and today's proofs are a few hundred kilobytes.

- **ML-DSA-44** (FIPS 204): lattice-based, 2,420-byte signature, 1,312-byte key.
- **Falcon-512 / FN-DSA-512** (FIPS 206, not yet published): lattice-based, smallest here at 666 bytes (maximum), 897-byte key.
- **SLH-DSA-SHA2-128s** (FIPS 205): hash-based and stateless, 7,856-byte signature, 32-byte key.
- **leanSig / XMSS**: hash-based and stateful, Ethereum's candidate for validators. 3,112-byte signature and 52-byte key in the parameters of the Ethereum key-registry proposal.

## Method

1. **Event mix per transaction** from the full Bradbury history ([full-history](../full-history/) `stats.json`: 4,988 transactions; 4,954 proposals, 25,000 commits, 24,992 reveals, 4,982 finalizations; activations counted as transactions + 38 leader rotations + 11 validator replacements). Each event is assumed to be one signed transaction, which is what the 12 sampled Bradbury transactions show. The same assumption is in quantum-exposure.
2. **Round model.** A round with N seats has 1 + 2N signatures. N ∈ {5, 7, 11, 13, 17, 19, 23, 49}: Bradbury's 5, 7 and 13; studionet's 7, 11, 17 and 19; and the retired deployment's 23 and 43–49.
3. **Transaction sizes today.** Envelope and signature-field bytes come from the 8 saved type-2 raw transactions (median 52 + 67 bytes). Calldata per type:

   | Type | Calldata (bytes) | Basis |
   |---|---:|---|
   | commit | 132 | observed: 4 of 12 sampled Bradbury transactions emitted `VoteCommitted` |
   | finalize | 68 | observed: 6 samples, selector `0xd99bf203` |
   | activation | 548 | observed: 1 sample emitted `TransactionActivated` |
   | reveal | 228 (196–292) | **estimate**: `revealVote` in genlayer-py's consensus ABI is 196 bytes; the validator wallet added 32 to `commitVote` (100 → 132) |
   | proposal | 740 (356–2,048) | **estimate**: one sampled 740-byte wallet call I could not classify, taken as the point. Range from the bare `proposeReceipt` head to a 2 KB receipt |

   Event topics were identified by hashing the event signatures in genlayer-py's consensus ABI.
4. **Post-quantum transaction.** The (yParity, r, s) fields are replaced by one RLP byte string holding the signature, plus a second string holding the key when it is not registered.
5. **Busiest day.** No per-day series is saved. Bradbury ran about 12,486 blocks a day (first consensus event, block 705,773 at Nov 25 12:18 UTC, to block 811,932 at Dec 4 00:21 UTC). The busiest 10,000-block window (from block 710,000) had 721 transactions. A day is that window plus a uniform share of its busier neighbour: 893 transactions. The bounds are the window alone (721) and the window plus all of its neighbour (1,413).
6. **Aggregation.** N* is the smallest N for which N individual signatures exceed one aggregate proof: 359.5 KiB for 1,400 leanXMSS signatures, and 216.9 KiB for 2→1 recursion (leanMultisig README). The range combines both proofs with the 1.01–5.03 KiB signature sizes in eprint 2025/055.

## Controls and cross-checks

- **Null control (prereg).** All 75 raw signed transactions saved by quantum-exposure (67 legacy, 8 type 2) were decoded with this study's RLP code. Envelope + calldata item + signature items re-add to the raw length in **75 of 75**. The simplified model (one median envelope per type) is off by 0.15% in total but by up to 8.8% on single transactions, because nonce and gas fields vary in length. So the per-transaction 1% rule fails for the simplified model, and day totals (sums over hundreds of transactions) are the level at which the model holds. None of these 75 is a vote transaction.
- **Sizes vs measurement.** ML-DSA-44 (1,312 / 2,420), SLH-DSA-128s (32 / 7,856) and ECDSA (65) match the sizes [pq-verify-cost](../pq-verify-cost/) measured from running implementations. leanSig's 3,112 bytes and pq-verify-cost's measured RFC 8391 XMSS (2,500 / 2,820) both fall inside eprint 2025/055's 1.01–5.03 KiB. Falcon-512 was **not** measured in the kit; its sizes come from the IETF draft only.
- **Totals vs quantum-exposure.** 3.25, 120.98, 186.57, 392.74 and 394.34 MB reproduced to the 0.01 MB.
- **Second script.** `recompute.py` shares no code with `budget.py`. It uses exact fractions and its own transaction parser, and checks 54 values. On its first run it disagreed on the busiest day. The cause was a wrong timestamp constant in the recompute script itself, not in the main script. After the fix, 54 of 54 agree.
- **Leak and wording scan.** 0 hits against the local key file, which was read only for comparison and never printed; 0 hits for the generic private-key pattern.

## Limitations and strongest counter-argument

**Strongest counter-argument: votes should not stay one signed transaction each.** If GenLayer moved vote authentication into the consensus contract (verify a registered PQ key per vote, then batch votes from many rounds into one carrier transaction signed once), the per-vote cost would be the signature alone. Then the "share of transaction bytes" framing (C2) loses meaning, and cross-round batching could reach aggregation's N* = 119 even though single rounds never do. On Bradbury's busiest day the whole network produced about 186 commits an hour (893 × 5.01 / 24), so one proof every 40 minutes or so would cover 119 commits, at the price of that much delay or a separate fast path. This study prices today's one-transaction-per-vote structure. It does not rule out a batched design, and a batched design is where hash-based aggregation could pay. A second counter: bytes are not cost. On studionet the fee was flat whatever the calldata ([pq-key-registry](../pq-key-registry/), [quantum-durable-verdicts](../quantum-durable-verdicts/)). Where chain 4221 publishes its data, and at what price, is not established, so I report bytes, not money.

Other limits:

- **No raw vote transaction is saved.** Reveal and proposal sizes are estimates. Commit, activation and finalize sizes come from 12 samples taken in one minute. The ranges carry this uncertainty, but a real per-transaction-type scan would replace it.
- **The busiest day is reconstructed** from 10,000-block windows, not from timestamps. The true maximum day could be anywhere in 721–1,413. Early Bradbury had only 7–11 validators, but committees were still 5 seats.
- **Aggregate proof sizes are benchmarks for 900–1,400 signatures**, and the source says its parameters are not final. Proofs over 5–50 signatures may be smaller, which would lower N*. To reach Bradbury's committee sizes, a proof would have to shrink to about 40 KB (13 × 3,112 bytes). Nothing published that I read shows that.
- **Falcon's 666 bytes is a maximum**, and its signing needs careful floating-point code. FIPS 206 is not final, so sizes could change.
- **Stateful leanSig/XMSS** suits Ethereum's one signature per slot. A GenLayer operator signs about 1,527 transactions a day ([pq-key-registry](../pq-key-registry/)), so the tree height and the state handling would differ. Sizes here use Ethereum's parameters.
- **No live test.** The optional 5–10 studionet transactions verifying a 5-signature ML-DSA bundle were **not** sent. [pq-verify-cost](../pq-verify-cost/) already measured single ML-DSA verification in GenVM; bundle verification is not shown here.
- **Hybrid signing** (ECDSA + PQ during a transition) adds the ECDSA bytes back on top. That is +65 bytes per signature, under 3% on top of ML-DSA-44.

## Reproduce

```
python3 reproduce.py
```

This runs `scripts/budget.py`, `scripts/recompute.py`, `pytest` (10 tests), `scripts/leak_scan.py` and `scripts/manifest.py`. It needs Python 3.11+ and pytest; there is no network access and no third-party cryptography. Inputs are copies of kit files, listed with their source paths and SHA-256 in [`data/inputs/PROVENANCE.json`](data/inputs/PROVENANCE.json).

## Sources

| Source | Used for |
|---|---|
| NIST FIPS 204, Table 2 — https://nvlpubs.nist.gov/nistpubs/FIPS/NIST.FIPS.204.pdf | ML-DSA-44 sizes |
| NIST FIPS 205, Table 2 — https://nvlpubs.nist.gov/nistpubs/FIPS/NIST.FIPS.205.pdf | SLH-DSA-128s sizes |
| IETF draft-ietf-cose-falcon-05, Table 1 — https://www.ietf.org/archive/id/draft-ietf-cose-falcon-05.html | FN-DSA-512 sizes; FIPS 206 status ("expected … late 2026 early 2027") |
| ethresear.ch topic 25040, Coratger, Wambsgans, Ladislaus, Thiery, Drake (June 1, 2026) — https://ethresear.ch/t/exploring-the-design-space-for-a-post-quantum-public-key-registry-for-ethereum-validators/25040 | leanSig/XMSS 3,112-byte signature, 52-byte key (via the notes in [pq-key-registry/data/sources](../pq-key-registry/data/sources/ethresearch_25040.md)) |
| IACR eprint 2025/055, "Hash-Based Multi-Signatures for Post-Quantum Ethereum", Section 8, Tables 2–3 — https://eprint.iacr.org/2025/055.pdf | leanSig size range 1.01–5.03 KiB |
| leanMultisig README — https://github.com/leanEthereum/leanMultisig | Aggregate proof sizes 359.5 / 330.5 / 216.9 KiB |
| pq.ethereum.org — https://pq.ethereum.org | Context: says PQ signatures "lack BLS's native aggregation properties" and links the two sources above; it gives no sizes itself |
| Kit: full-history, quantum-exposure, pq-verify-cost, pq-key-registry, replicate-od-security, quantum-durable-verdicts | Inputs and controls, as listed above |
