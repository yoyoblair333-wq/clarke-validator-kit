#!/usr/bin/env python3
"""Write data/prereg.json ONCE, before the offline simulation and before any studionet transaction.
Refuses to overwrite. Records the UTC time, the claims, tests, thresholds, the transaction plan and the
SHA-256 of the design file (pqvrf/core.py) as it stood at pre-registration."""
import hashlib, json, os, sys
from datetime import datetime, timezone

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(ROOT, "data", "prereg.json")
if os.path.exists(OUT):
    sys.exit("data/prereg.json exists; pre-registration is written once")
core = open(os.path.join(ROOT, "pqvrf", "core.py"), "rb").read()
stake = open(os.path.join(ROOT, "data", "sources", "bradbury_stake_epoch9.json"), "rb").read()
P = {
 "study": "pq-committee-vrf",
 "created_utc": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
 "written_before": ["offline 10,000-epoch simulation", "withholding analysis", "any studionet transaction"],
 "design_file_sha256": {"pqvrf/core.py": hashlib.sha256(core).hexdigest()},
 "stake_snapshot_sha256": {"data/sources/bradbury_stake_epoch9.json": hashlib.sha256(stake).hexdigest()},
 "parameters": {"hash": "SHA-256", "merkle_depth": 16, "proof_bytes_expected": 548,
                "committee_size_k": 5, "validators_n": 48, "alpha": 0.6, "beta": 0.5,
                "activation_delay_epochs_after_genesis": 2,
                "offline_epochs": 10000, "offline_sim_keys": "sha256('GLPQVRF/sim/v1/sk\\0' || u16(i)), public",
                "offline_genesis_entropy": "b'offline-sim-v1'",
                "onchain_epochs": 20},
 "claims": {
  "C1": {"claim": "Valid proofs verify inside GenVM (studionet); tampered proofs are rejected",
         "measure": "20 on-chain epoch reveal transactions, each carrying 48 proofs, are accepted; 6 tamper transactions are rejected with the intended error and leave the epoch counter unchanged; the same 6 tampers are rejected offline by the Python and the JavaScript verifier",
         "tamper_cases": {"wrong_epoch": "E_EPOCH", "wrong_path": "E_PROOF", "reused_leaf": "E_PROOF",
                          "key_not_in_set": "E_UNKNOWN", "flipped_bit": "E_PROOF", "substituted_root": "E_ROOT_COMMITTED"},
         "pass": "20/20 accepted (960/960 proofs), 6/6 rejected with the listed code, 6/6 offline (both verifiers)"},
  "C2": {"claim": "The draw keeps sqrt(stake)-weighted selection unbiased",
         "primary_test": "first seat (seat 1) of 10,000 offline epochs vs w_i / sum(w), Pearson chi-square, df 47",
         "secondary_test": "all 5 seats: Pearson X^2 of per-validator inclusion counts vs exact inclusion probabilities of successive weighted sampling without replacement (numerical integration), p-value from a Monte Carlo null of 1,000 simulated 10,000-epoch histories",
         "pass": "primary p > 0.01 and secondary p > 0.01",
         "power_control": "the same 10,000 epochs (same outputs y, same beacons) drawn with LINEAR stake weights must be flagged by the same primary test at p < 0.01",
         "calibration_control": "1,000 numpy-simulated sqrt-stake histories: the primary test rejects about 1% at alpha 0.01 (reported, no threshold)",
         "onchain_match": "the 20 on-chain committees equal the offline recomputation from the calldata, 20/20, in Python and in JavaScript",
         "crosscheck": "independent JavaScript verifier (@noble/hashes) re-verifies every offline (480,000) and on-chain (960) proof and recomputes every committee (10,000 + 20): 100% match"},
  "C3": {"claim": "Proof size and cost",
         "measure": "proof bytes per validator-epoch at depth 16; GEN fee, calldata bytes and leader time of an epoch reveal transaction vs a keccak-only hash-onion baseline epoch (same contract, same committee rule, 1 keccak per reveal)",
         "pass": "proof <= 563 bytes (0.55 KiB); fees reported with no threshold",
         "prediction": "548 bytes; studionet charges the same flat fee for both (earlier kit studies measured a flat 78,628 Gwei)"},
  "C4": {"claim": "Last-revealer withholding advantage is bounded",
         "measure": "a single last revealer who sees every other reveal of epoch e chooses to reveal or withhold y_e, which selects one of two beacons for e+1; ratio of its seat probability in e+1 (best of the two) to its fair seat probability, for every validator in the snapshot and committee sizes k in {5, 7, 13} (Bradbury's ordinary and appeal sizes)",
         "two_ways": "exact (numerical integration over the exponential race with a Poisson-binomial count of rivals) and Monte Carlo with the real hash-based protocol",
         "pass": "max ratio <= 2.0"}},
 "transaction_plan": {"deploy": 1, "register_batch": 1, "reveal_epochs": 20, "tamper": 6,
                      "onion_baseline_register": 1, "onion_baseline_epochs": 3, "total": 32, "budget": 40},
 "rate_limit": "<= 25 requests per minute (one request every 2.5 s), User-Agent glkit-pqvrf/1.0",
 "reporting_rule": "every claim is reported whatever the outcome; a failed claim is reported as failed"}
json.dump(P, open(OUT, "w"), indent=1)
print("prereg written", P["created_utc"])
