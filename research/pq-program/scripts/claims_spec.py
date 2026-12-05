"""Claims spec for the README: every number printed in README.md, where it comes from, and how it is rendered.

Kinds
  json: (study, file, path) -> value; render(value) must equal `shown`; `context` must be a substring of README.md
  text: a verbatim substring of a source study's README (`source`); every string in `shown` must appear in both
        `source` and `context`
  map:  computed by verify.py from data/component_map.json (this study's own table, itself checked against the
        CBOM inventory of quantum-durable-verdicts)
  structural: dates and labels of this document itself; checked for presence only
Run scripts/build_index.py to turn this into data/claims_index.json.
"""

QE, QDV, REG, PVC, VRF, VB, PAI, EJA = (
    "quantum-exposure", "quantum-durable-verdicts", "pq-key-registry", "pq-verify-cost",
    "pq-committee-vrf", "pq-vote-budget", "pq-agent-identity", "ethpq-judge-audit")
S = "data/summary.json"
VBR = "data/results.json"  # pq-vote-budget keeps its numbers in results.json (it has no summary.json)

CLAIMS = []


def J(cid, study, file, path, render, shown, context):
    CLAIMS.append(dict(id=cid, kind="json", study=study, file=file, path=path, render=render,
                       shown=shown, context=context))


def T(cid, study, source, shown, context, file="README.md"):
    CLAIMS.append(dict(id=cid, kind="text", study=study, file=file, source=source,
                       shown=shown if isinstance(shown, list) else [shown], context=context))


def M(cid, metric, shown, context):
    CLAIMS.append(dict(id=cid, kind="map", study="pq-program", file="data/component_map.json",
                       metric=metric, shown=shown, context=context))


def X(cid, shown, context, reason):
    CLAIMS.append(dict(id=cid, kind="structural", shown=shown if isinstance(shown, list) else [shown],
                       context=context, reason=reason))


# ---------------------------------------------------------------- structural
X("date", ["4", "2026"], "Date: December 4, 2026 (UTC)", "date of this document")
X("date-fee", ["4", "2026"], "fee policy on December 4, 2026", "date of the studies' runs (same day as this document)")

# ---------------------------------------------------------------- executive summary
EX1 = "The audit in quantum-durable-verdicts inventoried 24 cryptographic uses: 15 would fall to forgery by a quantum computer running Shor's algorithm, 9 of them high impact."
J("qdv-inv-rows", QDV, S, ["inventory_rows"], "int", "24", EX1)
J("qdv-inv-forgery", QDV, S, ["inventory_by_exposure", "forgery"], "int", "15", EX1)
J("qdv-inv-high", QDV, S, ["inventory_high_impact"], "int", "9", EX1)
EX2 = "74 of 74 owner addresses, behind 100% of Bradbury's self-stake (testnet GEN)"
J("qe-owners-exposed", QE, S, ["across_networks", "owner_addresses_exposed"], "int", "74", EX2)
J("qe-owners-recovered", QE, S, ["key_recovery", "owner_addresses_both_networks_recovered"], "int", "74", EX2)
J("qe-owner-stake-pct", QE, S, ["networks", "bradbury", "roles", "owner", "self_stake_pct_by_class", "exposed"], "pctv0", "100", EX2)
EX3 = "verifiers for XMSS, ML-DSA and SLH-DSA agree with 870 of 870 official test cases, and one verification takes 0.35 ms (Lamport) to 58.9 ms (SLH-DSA-SHA2-128f) in GenVM's own interpreter, against 10.6 ms for pure-Python ECDSA recovery"
J("pvc-vectors-total", PVC, "data/vector_results_full.json", ["total", "verify_cases"], "int", "870", EX3)
J("pvc-vectors-agree", PVC, "data/vector_results_full.json", ["total", "agree"], "int", "870", EX3)
J("pvc-lamport-ms", PVC, S, ["headline", "lamport_sha256_wasm_ms"], "f2", "0.35", EX3)
J("pvc-max-ms", PVC, S, ["headline", "max_wasm_ms"], "f1", "58.9", EX3)
J("pvc-ecdsa-ms", PVC, S, ["headline", "ecdsa_k1_wasm_ms"], "f1", "10.6", EX3)
EX4 = "a 5-seat round's signatures grow from 715 to 26,620 bytes (37.2× per signature), and on Bradbury's busiest day signatures would become 89.1% of consensus transaction bytes"
J("vb-seats-ex", VB, VBR, ["per_round_auth_bytes", "ECDSA-secp256k1", "5"], "keyint", "5", EX4)
J("vb-ecdsa-5", VB, VBR, ["per_round_auth_bytes", "ECDSA-secp256k1", "5"], "int", "715", EX4)
J("vb-mldsa-reg-5", VB, VBR, ["per_round_auth_bytes", "ML-DSA-44 | registered key", "5"], "int", "26,620", EX4)
J("vb-ratio-mldsa", VB, VBR, ["ratios_vs_ecdsa_per_signature", "ML-DSA-44", "registered"], "f1", "37.2", EX4)
J("vb-share-mldsa", VB, VBR, ["claims", "C2", "observed_mldsa44_share_all"], "pct1", "89.1", EX4)
EX5 = "it pays only from about 119 signatures per phase, against a largest Bradbury committee of 13"
J("vb-nstar", VB, VBR, ["aggregation", "N_star_point"], "int", "119", EX5)
J("vb-largest-committee", VB, VBR, ["aggregation", "largest_committee_seen", "bradbury"], "int", "13", EX5)
EX6 = "verified 960 of 960 proofs in GenVM"
J("vrf-proofs-genvm", VRF, S, ["c1_proofs_verified_in_genvm"], "int", "960", EX6)
J("vrf-proofs-js-live", VRF, S, ["js_live_proofs_verified"], "int", "960", EX6)
EX7 = "the last revealer can almost double its next-seat chance (1.94×)"
J("vrf-c4-ex", VRF, S, ["c4_worst_ratio_exact"], "f2", "1.94", EX7)
EX8 = "Use the registry's lock-in as the bridge to a vote-signature upgrade aimed at the 2030 to 2031 benchmark dates."
T("eo-dates-ex", QDV, "post-quantum key establishment by **December 31, 2030**, post-quantum digital signatures by **December 31, 2031**", ["2030", "2031"], EX8)
EX9 = "(78,628 Gwei per transaction whatever the cryptography)"
J("qdv-fee-ex", QDV, S, ["fee_non_llm_gwei_min"], "int", "78,628", EX9)

# ---------------------------------------------------------------- section 2
Q2 = "(rows A7, B1, B3, B6, B8)"  # no digits outside IDs; nothing to claim
E1 = "([quantum-exposure](../quantum-exposure/), snapshot block 811,932): all 74 owner addresses across Bradbury and Clarke have revealed their public key, 48 of 49 Bradbury operator addresses have sent transactions"
J("qe-block", QE, S, ["head_block"], "int", "811,932", E1)
J("qe-owners-2", QE, S, ["across_networks", "distinct_owner_addresses_both_networks"], "int", "74", E1)
J("qe-op-exposed", QE, S, ["networks", "bradbury", "roles", "operator", "addresses_by_class", "exposed"], "int", "48", E1)
J("qe-op-total", QE, S, ["networks", "bradbury", "roles", "operator", "distinct_addresses"], "int", "49", E1)
E2 = "the median Bradbury operator had sent 12,982 transactions. The address that can upgrade both staking contracts had sent 7,498. One owner address holds 43.8% of Bradbury's self-stake."
J("qe-op-median", QE, S, ["networks", "bradbury", "roles", "operator", "tx_count", "median"], "int", "12,982", E2)
J("qe-upgrade-tx", QE, S, ["shared_upgrade_address", "tx_count"], "int", "7,498", E2)
J("qe-largest-owner", QE, S, ["networks", "bradbury", "owner_concentration", "largest_owner_stake_pct"], "pctv1", "43.8", E2)
T("qdv-019", QDV, "the 0.19.x staking ABI stores the operator's secp256k1 public key in the validator wallet at join (row A6)", "0.19", "the 0.19.x staking ABI stores the operator's public key")

T("std-fips", QDV, "NIST FIPS 203, 204, 205, all published **August 13, 2024**", ["203", "204", "205", "13", "2024"],
  "| NIST FIPS 203, 204, 205 | ML-KEM, ML-DSA and SLH-DSA, published August 13, 2024 |")
T("std-sp", QDV, "NIST SP 800-208, **October 2020**", ["800", "2020"], "| NIST SP 800-208 (October 2020) |")
T("std-fips140", QDV, "(FIPS 140 Level 3 or higher, section 8.1)", ["140", "3"], "(FIPS 140 Level 3)")
T("std-cnsa-adv", QDV, "Cybersecurity Advisory U/OO/194427-22, PP-22-1338), **September 2022**", ["2022"], "| NSA CNSA 2.0 advisory (September 2022) |")
T("std-cnsa-name", QDV, "The Commercial National Security Algorithm Suite 2.0", ["2.0"], "NSA CNSA 2.0 advisory")
T("std-cnsa-sw", QDV, "software and firmware signing 2025 / 2030", ["2025", "2030"],
  "Software and firmware signing: support and prefer by 2025, exclusively by 2030.")
T("std-cnsa-web", QDV, "web browsers, servers and cloud services 2025 / 2033", ["2025", "2033"],
  "Web browsers, servers and cloud services: 2025 / 2033.")
T("std-cnsa-2035", QDV, "quantum-resistant by **2035**", ["2035"], "National security systems quantum-resistant by 2035")
T("std-faq", QDV, "version 2.1, December 2024", ["2024"], "| NSA CNSA 2.0 FAQ v2.1 (December 2024) |")
T("std-faq-dates", QDV, "new NSS acquisitions CNSA 2.0 compliant from January 1, 2027; equipment that cannot support CNSA 2.0 phased out by December 31, 2030; CNSA 2.0 algorithms mandated by December 31, 2031",
  ["1", "2027", "31", "2031"], "New NSS acquisitions compliant from January 1, 2027; CNSA 2.0 algorithms mandated by December 31, 2031")
T("std-cnsa-name-2", QDV, "CNSA 2.0 algorithms mandated", ["2.0"], "CNSA 2.0 algorithms mandated by")
T("std-faq-quote", QDV, '"The multi-tree algorithms HSS and XMSS^MT are not allowed."', [], '"The multi-tree algorithms HSS and XMSS^MT are not allowed."')
T("std-eo", QDV, "Executive Order 14412, signed **June 22, 2026**", ["14412", "22", "2026"], "| Executive Order 14412 (June 22, 2026) |")
T("std-eo-dates", QDV, "post-quantum key establishment by **December 31, 2030**, post-quantum digital signatures by **December 31, 2031**. CISA, with NIST, to publish minimum elements for a cryptographic bill of materials within 270 days",
  ["31", "2030", "2031", "270"],
  "post-quantum key establishment by December 31, 2030, post-quantum signatures by December 31, 2031; CISA and NIST to publish CBOM minimum elements within 270 days")
T("std-omb", QDV, "OMB M-26-15, **June 24, 2026**", ["24", "2026"], "| OMB M-26-15 (June 24, 2026) |")
T("std-omb-phases", QDV, "Phases: 1 (2026-2027) strategy and inventory; 2 (2027-2028) pilots; 3 (2028-2030) prioritised migration, including key establishment; 4 (2031) signature migration; 5 (2035) full migration",
  ["1", "2026", "2", "2027", "3", "2028", "4", "2031", "5", "2035"],
  "Phases: 1 (2026-2027) strategy and inventory; 2 (2027-2028) pilots; 3 (2028-2030) prioritised migration; 4 (2031) signature migration; 5 (2035) full migration.")
T("std-omb-tls", QDV, "TLS 1.3 by January 2, 2030", ["1.3", "2", "2030"], "TLS 1.3 by January 2, 2030")
T("std-ir", QDV, "NIST IR 8547 (final), **October 2026**", ["8547", "2026"], "| NIST IR 8547, final (October 2026) |")
T("std-ir-dates", QDV, "deprecated after 2030, disallowed after 2035**", ["2030", "2035"],
  "deprecated after 2030, disallowed after 2035 |")
T("eth-2029", QDV, 'core post-quantum infrastructure "approximately 2029"', ["2029"], 'core post-quantum infrastructure "approximately 2029"')
T("fips206", VB, "FIPS 206, not yet published", ["206"], "pq-vote-budget notes FIPS 206, not yet published")
T("std-sec3", QDV, "## 3. Roadmap: GenLayer post-quantum migration mapped to standards and deadlines", [], "(§3 there, with its source list)")

# ---------------------------------------------------------------- section 3
C1 = "CycloneDX 1.6, 25 components, 18 cryptographic assets, 0 schema errors"
J("qdv-cbom-spec", QDV, S, ["cbom_spec"], "str", "CycloneDX 1.6", C1)
J("qdv-cbom-comp", QDV, S, ["cbom_components"], "int", "25", C1)
J("qdv-cbom-assets", QDV, S, ["cbom_crypto_assets"], "int", "18", C1)
J("qdv-cbom-errors", QDV, S, ["cbom_schema_errors"], "int", "0", C1)
J("qe-owners-map", QE, S, ["across_networks", "owner_addresses_exposed"], "int", "74", "74 of 74 owner keys recovered")
J("qe-owners-map2", QE, S, ["key_recovery", "owner_addresses_both_networks"], "int", "74", "74 of 74 owner keys recovered")
R1 = "26 studionet transactions, 13 accepted and 13 refused as planned, 0 unexpected"
J("reg-sent", REG, S, ["transactions", "sent"], "int", "26", R1)
J("reg-acc", REG, S, ["transactions", "accepted_as_planned"], "int", "13", R1)
J("reg-rej", REG, S, ["transactions", "rejected_as_planned"], "int", "13", R1)
J("reg-unexp", REG, S, ["transactions", "unexpected"], "int", "0", R1)
R2 = "registry for 4 validators and 9 keys: 13,158 bytes (`storage.total_bytes`); 48 of 49 Bradbury operators exposed"
J("reg-validators", REG, S, ["registry_final", "validators"], "int", "4", R2)
J("reg-keys", REG, S, ["registry_final", "keys"], "int", "9", R2)
J("reg-storage", REG, S, ["storage", "total_bytes"], "int", "13,158", R2)
J("qe-op-exposed-2", QE, S, ["networks", "bradbury", "roles", "operator", "addresses_by_class", "exposed"], "int", "48", R2)
J("qe-op-total-2", QE, S, ["networks", "bradbury", "validators"], "int", "49", R2)
B2 = "26,620 bytes per 5-seat round with ML-DSA-44 and registered keys, against 715 for ECDSA (`per_round_auth_bytes`); 28.9 ms per ML-DSA-44 verification"
J("vb-mldsa-reg-5b", VB, VBR, ["per_round_auth_bytes", "ML-DSA-44 | registered key", "5"], "int", "26,620", B2)
J("vb-seats-b2", VB, VBR, ["per_round_auth_bytes", "ML-DSA-44 | registered key", "5"], "keyint", "5", B2)
J("vb-ecdsa-5b", VB, VBR, ["per_round_auth_bytes", "ECDSA-secp256k1", "5"], "int", "715", B2)
J("pvc-mldsa44-ms", PVC, S, ["headline", "mldsa_44_wasm_ms"], "f1", "28.9", B2)
B4 = "960 proofs verified in GenVM, 6 of 6 tampers rejected; 548-byte proof (`c3_proof_bytes_depth16`); last-revealer bias 1.94×"
J("vrf-proofs-b4", VRF, S, ["c1_proofs_verified_in_genvm"], "int", "960", B4)
J("vrf-tampers-b4", VRF, S, ["c1_tampers_rejected_on_chain_with_planned_code"], "contains", "6 of 6", B4)
J("vrf-proof-bytes-b4", VRF, S, ["c3_proof_bytes_depth16"], "int", "548", B4)
J("vrf-c4-b4", VRF, S, ["c4_worst_ratio_exact"], "f2", "1.94", B4)
T("rfc9421", QDV, "RFC 9421 HTTP signatures", ["9421"], "RFC 9421 is algorithm-agile")
J("qdv-lms-sig-b9", QDV, S, ["lms_signature_bytes"], "int", "900", "LMS signing measured for verdicts (900-byte signature")
C4 = "13 co-signed verdicts verified in GenVM; 16 bundles check offline in 72.0 ms (`offline_check_ms_all_bundles`); 1,021 bytes per co-signature"
J("qdv-cosigned", QDV, S, ["verdicts_pq_cosigned_and_verified_in_genvm"], "int", "13", C4)
J("qdv-bundles", QDV, S, ["offline_bundles_valid"], "int", "16", C4)
J("qdv-offline-ms", QDV, S, ["offline_check_ms_all_bundles"], "f1", "72.0", C4)
J("qdv-cosig-bytes", QDV, S, ["cosignature_bytes_with_key_and_proof"], "int", "1,021", C4)
AP1 = "870 of 870 official vector cases (`data/vector_results_full.json`, `total`); 66/66 valid and 11/11 tampered on studionet (`headline.valid_accepted`, `headline.tampered_rejected`); fee identical to a no-op in 89/89 writes"
J("pvc-vectors-ap", PVC, "data/vector_results_full.json", ["total", "agree"], "int", "870", AP1)
J("pvc-vectors-ap2", PVC, "data/vector_results_full.json", ["total", "verify_cases"], "int", "870", AP1)
J("pvc-valid", PVC, S, ["headline", "valid_accepted"], "contains", "66/66", AP1)
J("pvc-tampered", PVC, S, ["headline", "tampered_rejected"], "contains", "11/11", AP1)
J("pvc-fee-identical", PVC, S, ["headline", "receipt_fee_identical"], "contains", "89/89", AP1)
AP2 = "20 of 20 attacks blocked, all in code (`attacks_blocked`, `attacks_blocked_in_code`); 13 of 14 legitimate actions accepted (`controls_passed`); 57 of 57 records equal in an offline replay"
J("pai-blocked", PAI, S, ["attacks_blocked"], "int", "20", AP2)
J("pai-attacks", PAI, S, ["attacks"], "int", "20", AP2)
J("pai-in-code", PAI, S, ["attacks_blocked_in_code"], "int", "20", AP2)
J("pai-controls-passed", PAI, S, ["controls_passed"], "int", "13", AP2)
J("pai-controls", PAI, S, ["controls"], "int", "14", AP2)
J("pai-replay-eq", PAI, S, ["offline_replay_records_equal"], "int", "57", AP2)
J("pai-replay", PAI, S, ["offline_replay_records"], "int", "57", AP2)

TL = "**Tally of the 24 rows** (from [`data/component_map.json`](data/component_map.json)): measured 4, design 7, open 8, n/a 5. Of the 9 high-impact forgery rows, 3 have a measured prototype (A6, B4, C4), 2 have a design (B2, B9) and 4 are open (A1, A2, C1, C3)."
M("map-rows", "rows", "24", TL)
M("map-measured", "status:measured", "4", TL)
M("map-design", "status:design", "7", TL)
M("map-open", "status:open", "8", TL)
M("map-na", "status:n/a", "5", TL)
M("map-high", "high_forgery", "9", TL)
M("map-high-measured", "high_forgery:measured", "3", TL)
M("map-high-design", "high_forgery:design", "2", TL)
M("map-high-open", "high_forgery:open", "4", TL)

ROW_ECDSA = "| ECDSA secp256k1 (today) | 65-byte signature | 10.6 | pq-verify-cost |"
J("pvc-ecdsa-sig", PVC, S, ["headline", "ecdsa_k1_sig_bytes"], "int", "65", ROW_ECDSA)
J("pvc-ecdsa-ms-t", PVC, S, ["headline", "ecdsa_k1_wasm_ms"], "f1", "10.6", ROW_ECDSA)
ROW_LMS = "| LMS SHA-256/192, H10, W8 (verdict receipts) | 48 / 900 | 3.1 (CPython, not GenVM) | quantum-durable-verdicts |"
J("qdv-lms-pk", QDV, S, ["lms_public_key_bytes"], "int", "48", ROW_LMS)
J("qdv-lms-sig", QDV, S, ["lms_signature_bytes"], "int", "900", ROW_LMS)
J("qdv-lms-verify", QDV, S, ["lms_verify_ms"], "f1", "3.1", ROW_LMS)
ROW_LMS32 = "| LMS SHA-256, M32 H10 W4 (agent identities) | 56 / 2,508 | | pq-key-registry |"
J("reg-lms32-pk", REG, S, ["schemes", "LMS_SHA256_M32_H10/LMOTS_SHA256_N32_W4", "public_key_bytes"], "int", "56", ROW_LMS32)
J("reg-lms32-sig", REG, S, ["schemes", "LMS_SHA256_M32_H10/LMOTS_SHA256_N32_W4", "signature_bytes"], "int", "2,508", ROW_LMS32)
ROW_XMSS = "| XMSS-SHA2_10_256 | 68 / 2,500 | 19.9 | pq-verify-cost |"
J("pvc-xmss-pk", PVC, S, ["headline", "xmss_sha2_10_256_pk_bytes"], "int", "68", ROW_XMSS)
J("pvc-xmss-sig", PVC, S, ["headline", "xmss_sha2_10_256_sig_bytes"], "int", "2,500", ROW_XMSS)
J("pvc-xmss-ms", PVC, S, ["headline", "xmss_sha2_10_256_wasm_ms"], "f1", "19.9", ROW_XMSS)
ROW_ML44 = "| ML-DSA-44 | 1,312 / 2,420 | 28.9 | pq-verify-cost |"
J("pvc-ml44-pk", PVC, S, ["headline", "mldsa_44_pk_bytes"], "int", "1,312", ROW_ML44)
J("pvc-ml44-sig", PVC, S, ["headline", "mldsa_44_sig_bytes"], "int", "2,420", ROW_ML44)
J("pvc-ml44-ms", PVC, S, ["headline", "mldsa_44_wasm_ms"], "f1", "28.9", ROW_ML44)
ROW_ML87 = "| ML-DSA-87 (CNSA 2.0's level) | 2,592 / 4,627 | 57.4 | pq-verify-cost |"
T("cnsa-level", QDV, "| ML-DSA-87 (CNSA 2.0's level) |", ["2.0"], ROW_ML87)
J("pvc-ml87-pk", PVC, S, ["headline", "mldsa_87_pk_bytes"], "int", "2,592", ROW_ML87)
J("pvc-ml87-sig", PVC, S, ["headline", "mldsa_87_sig_bytes"], "int", "4,627", ROW_ML87)
J("pvc-ml87-ms", PVC, S, ["headline", "mldsa_87_wasm_ms"], "f1", "57.4", ROW_ML87)
ROW_SLH = "| SLH-DSA-SHA2-128s | 32 / 7,856 | 19.8 | pq-verify-cost |"
J("pvc-slh-pk", PVC, S, ["headline", "slh_sha2_128s_pk_bytes"], "int", "32", ROW_SLH)
J("pvc-slh-sig", PVC, S, ["headline", "slh_sha2_128s_sig_bytes"], "int", "7,856", ROW_SLH)
J("pvc-slh-ms", PVC, S, ["headline", "slh_sha2_128s_wasm_ms"], "f1", "19.8", ROW_SLH)
J("vrf-proof-bytes-t", VRF, S, ["c3_proof_bytes_measured_in_blob"], "int", "548",
  "| Hash-only committee proof (depth 16) | 548-byte proof | | pq-committee-vrf |")
T("vrf-depth16", VRF, "Proof per validator-epoch at Merkle depth 16", ["16"], "| Hash-only committee proof (depth 16) |")
FEE = "Every studionet fee in these studies was the same flat 78,628 Gwei (0.0000786 GEN)"
J("qdv-fee", QDV, S, ["fee_non_llm_gwei_max"], "int", "78,628", FEE)
J("reg-fee-gwei", REG, S, ["cost", "fee_spent_wei", "median"], "gwei", "78,628", FEE)
J("reg-fee-gen", REG, S, ["cost", "fee_spent_wei", "median"], "gen7", "0.0000786", FEE)
J("pvc-fee-gwei", PVC, S, ["receipt_fee_values", 0], "gwei", "78,628", FEE)
J("vrf-fee-gwei", VRF, S, ["c3_fees", "all_tx_fees_wei_distinct", 0], "gwei", "78,628", FEE)

# ---------------------------------------------------------------- section 4
J("qdv-cbom-errors-a1", QDV, S, ["cbom_schema_errors"], "int", "0",
  "the kit's CBOM validates against CycloneDX 1.6 with 0 errors")
J("qdv-cbom-spec-a1", QDV, S, ["cbom_spec"], "str", "CycloneDX 1.6", "the kit's CBOM validates against CycloneDX 1.6 with 0 errors")
T("omb-phase1", QDV, "M-26-15 phase 1", ["1"], "lines up with M-26-15 phase 1")
T("cnsa-sw-a3", QDV, "software and firmware signing 2025 / 2030", ["2025", "2030"], "(prefer by 2025, exclusively by 2030)")
A5 = "26 of 26 studionet steps as planned; LMS, ML-DSA-44 and SLH-DSA verified on chain; 199 of 199 NIST ACVP vectors"
J("reg-sent-a5", REG, S, ["transactions", "sent"], "int", "26", A5)
J("reg-planned-a5", REG, S, [["transactions", "accepted_as_planned"], ["transactions", "rejected_as_planned"]], "sum", "26", A5)
J("reg-vectors", REG, S, ["test_vectors"], "sumnum", "199", A5)
A6 = "13 co-signed verdicts verified in GenVM; 6 of 6 broken co-signatures rejected; 16 of 16 bundles check offline"
J("qdv-cosigned-a6", QDV, S, ["verdicts_pq_cosigned_and_verified_in_genvm"], "int", "13", A6)
J("qdv-neg-a6", QDV, S, ["negative_cases_rejected_on_chain"], "contains", "6 of 6", A6)
J("qdv-bundles-a6", QDV, S, ["offline_bundles_valid"], "int", "16", A6)
J("qdv-verdicts-a6", QDV, S, ["verdicts_recorded"], "int", "16", A6)
A7 = "pq-verify-cost (870 of 870 vectors), pq-agent-identity (20 of 20 attacks blocked)"
J("pvc-vectors-a7", PVC, "data/vector_results_full.json", ["total", "agree"], "int", "870", A7)
J("pai-blocked-a7", PAI, S, ["attacks_blocked"], "int", "20", A7)
D1 = "at the median operator's rate of about 1,527 signatures a day, a height-10 LMS key lasts 0.7 days and a height-20 key 687 days"
J("reg-rate", REG, S, ["lms_lifetime", "signatures_per_day"], "int", "1,527", D1)
J("reg-h10", REG, S, ["lms_lifetime", "by_height", "H10", "days_at_that_rate"], "f1", "0.7", D1)
J("reg-h20", REG, S, ["lms_lifetime", "by_height", "H20", "days_at_that_rate"], "int", "687", D1)
D2 = "one 48-reveal epoch carries 26,425 bytes of calldata against 1,656 for a keccak-only baseline"
T("vrf-48", VRF, "One epoch, 48 reveals in one transaction: calldata", ["48"], D2)
J("vrf-epoch-calldata", VRF, S, ["c3_fees", "epoch_reveal_48_proofs", "median_calldata_bytes"], "int", "26,425", D2)
J("vrf-onion-calldata", VRF, S, ["c3_fees", "onion_keccak_epoch_48_reveals", "median_calldata_bytes"], "int", "1,656", D2)
T("dates-phaseB", QDV, "post-quantum key establishment by **December 31, 2030**, post-quantum digital signatures by **December 31, 2031**", ["2030", "2031"],
  "Aimed at the 2030 to 2031 benchmark dates (EO 14412, CNSA 2.0, NIST IR 8547).")
T("eo-name-b", QDV, "Executive Order 14412", ["14412"], "(EO 14412, CNSA 2.0, NIST IR 8547)")
T("cnsa-name-b", QDV, "CNSA 2.0", ["2.0"], "(EO 14412, CNSA 2.0, NIST IR 8547)")
T("ir-name-b", QDV, "NIST IR 8547", ["8547"], "(EO 14412, CNSA 2.0, NIST IR 8547)")
T("reg-7epochs", REG, "Announced at least 7 epochs ahead", ["7"], "announced at least 7 epochs ahead")
B3 = "per round at 5 seats: ML-DSA-44 26,620 bytes, Falcon-512 7,326, leanSig 34,232, SLH-DSA-128s 86,416 (registered keys); busiest Bradbury day 4.23 MB to 31.63 MB of consensus traffic with ML-DSA-44"
J("vb-seats-b3", VB, VBR, ["per_round_auth_bytes", "ML-DSA-44 | registered key", "5"], "keyint", "5", B3)
J("vb-mldsa-b3", VB, VBR, ["per_round_auth_bytes", "ML-DSA-44 | registered key", "5"], "int", "26,620", B3)
J("vb-falcon-b3", VB, VBR, ["per_round_auth_bytes", "FN-DSA-512 (Falcon-512) | registered key", "5"], "int", "7,326", B3)
J("vb-lean-b3", VB, VBR, ["per_round_auth_bytes", "leanSig/XMSS | registered key", "5"], "int", "34,232", B3)
J("vb-slh-b3", VB, VBR, ["per_round_auth_bytes", "SLH-DSA-SHA2-128s | registered key", "5"], "int", "86,416", B3)
J("vb-day-ecdsa", VB, VBR, ["busiest_day_bytes", "point", "ECDSA-secp256k1", "all_consensus_tx_bytes"], "mb2", "4.23", B3)
J("vb-day-mldsa", VB, VBR, ["busiest_day_bytes", "point", "ML-DSA-44 | registered key", "all_consensus_tx_bytes"], "mb2", "31.63", B3)
D3a = "sending the key with every signature adds 54% for ML-DSA-44 (41,052 against 26,620 bytes per round)"
J("vb-key-overhead", VB, VBR, [["per_round_auth_bytes", "ML-DSA-44 | key in every tx", "5"], ["per_round_auth_bytes", "ML-DSA-44 | registered key", "5"]], "overpct0", "54", D3a)
J("vb-mldsa-key-5", VB, VBR, ["per_round_auth_bytes", "ML-DSA-44 | key in every tx", "5"], "int", "41,052", D3a)
J("vb-mldsa-reg-d3", VB, VBR, ["per_round_auth_bytes", "ML-DSA-44 | registered key", "5"], "int", "26,620", D3a)
D3b = "Falcon-512 is the smallest (10.2× ECDSA per signature, against 37.2× for ML-DSA-44) but FIPS 206 is not yet published"
J("vb-ratio-falcon", VB, VBR, ["ratios_vs_ecdsa_per_signature", "FN-DSA-512 (Falcon-512)", "registered"], "f1", "10.2", D3b)
J("vb-ratio-mldsa-d3", VB, VBR, ["ratios_vs_ecdsa_per_signature", "ML-DSA-44", "registered"], "f1", "37.2", D3b)
T("fips206-d3", VB, "FIPS 206, not yet published", ["206"], D3b)
D3c = "(crossover about 119 signatures per phase, range 44 to 357; Bradbury's largest committee was 13)"
J("vb-nstar-d3", VB, VBR, ["aggregation", "N_star_point"], "int", "119", D3c)
J("vb-nstar-lo", VB, VBR, ["aggregation", "N_star_range_over_sig_and_proof", 0], "int", "44", D3c)
J("vb-nstar-hi", VB, VBR, ["aggregation", "N_star_range_over_sig_and_proof", 1], "int", "357", D3c)
J("vb-largest-d3", VB, VBR, ["aggregation", "largest_committee_seen", "bradbury"], "int", "13", D3c)
RC1 = "first-seat χ² p = 0.065 over 10,000 offline epochs, fitted exponent 0.47 (95% CI 0.44 to 0.51), a linear draw flagged"
J("vrf-p", VRF, S, ["c2_primary_p"], "f3", "0.065", RC1)
J("vrf-epochs", VRF, S, ["c2_offline_epochs"], "int", "10,000", RC1)
J("vrf-beta", VRF, S, ["c2_beta_hat_first_seat", "beta_hat"], "f2", "0.47", RC1)
J("vrf-beta-lo", VRF, S, ["c2_beta_hat_first_seat", "ci95", 0], "f2", "0.44", RC1)
J("vrf-beta-hi", VRF, S, ["c2_beta_hat_first_seat", "ci95", 1], "f2", "0.51", RC1)
T("vrf-ci95", VRF, "(95% CI 0.44 to 0.51)", ["95"], RC1)
J("vrf-linear-flag", VRF, S, ["c2_power_control_linear_flagged"], "flag", "flagged", "a linear draw flagged")
RC2 = "a 548-byte proof against 80 to 81 bytes for an ECVRF"
J("vrf-proof-rc", VRF, S, ["c3_proof_bytes_depth16"], "int", "548", RC2)
T("vrf-ecvrf", VRF, "80 (edwards25519) / 81 (P-256)", ["80", "81"], RC2)
RC3 = "the last revealer's advantage is 1.94×, and 3.63× and 6.45× for coalitions of two and three. Per-transaction draws dilute it to 1.08× at 600 draws an epoch"
J("vrf-c4-rc", VRF, S, ["c4_worst_ratio_exact"], "f2", "1.94", RC3)
J("vrf-coal2", VRF, S, ["c4_not_pre_registered", "coalition_best_of_2^c_smallest_validator_k5", "2"], "f2", "3.63", RC3)
J("vrf-coal3", VRF, S, ["c4_not_pre_registered", "coalition_best_of_2^c_smallest_validator_k5", "3"], "f2", "6.45", RC3)
J("vrf-pertx", VRF, S, ["c4_not_pre_registered", "per_transaction_draws_ratio_smallest_validator_k5", "600"], "f2", "1.08", RC3)
J("vrf-pertx-key", VRF, S, ["c4_not_pre_registered", "per_transaction_draws_ratio_smallest_validator_k5", "600"], "keyint", "600", RC3)
T("rfc3161", QDV, "RFC 3161 timestamps", ["3161"], "such as RFC 3161 timestamps")

# ---------------------------------------------------------------- section 5
L1 = "Every live number comes from studionet (chain 61999) with throw-away keys."
J("qdv-chain", QDV, S, ["network"], "contains", "61999", L1)
T("vrf-48-l", VRF, "the 48 \"validators\" are simulated by one key holder", ["48"], "pq-committee-vrf simulated 48 validators with one key holder")
L2 = "Studionet charged 78,628 Gwei per transaction whether it verified nothing or eight ML-DSA-87 signatures (pq-verify-cost: identical to a no-op in 89/89 writes)"
J("pvc-fee-l", PVC, S, ["receipt_fee_values", 0], "gwei", "78,628", L2)
J("pvc-identical-l", PVC, S, ["headline", "receipt_fee_identical"], "contains", "89/89", L2)
T("pvc-20ms", PVC, "about 20 ms per verification is the resolution of the live method here", ["20"], "(about 20 ms resolution in pq-verify-cost)")
L3 = "ECDSA signatures are already 13.7 to 20.8% of consensus bytes, not under 10%"
J("vb-share-lo", VB, VBR, ["claims", "C2", "ecdsa_share_range", 0], "pct1", "13.7", L3)
J("vb-share-hi", VB, VBR, ["claims", "C2", "ecdsa_share_range", 1], "pct1", "20.8", L3)
T("vb-10pct", VB, "authentication goes from **< 10%** to **> 50%**", ["10"], L3)
J("vb-c2-fail", VB, VBR, ["claims", "C2", "pass"], "passfail", "failed", "its pre-registered claim C2 failed")
L4 = "LMS keys have a hard ceiling of 1,024 signatures at height 10"
J("qdv-lms-per-key", QDV, S, ["lms_signatures_per_key"], "int", "1,024", L4)
T("reg-height10", REG, "Days an LMS key of height 10 / 20 lasts", ["10"], L4)
L5 = "pq-agent-identity's court matched 13 of 14 hand labels; its follow-up arms had 3 cases each"
J("pai-court", PAI, S, ["court_match"], "int", "13", L5)
J("pai-court-n", PAI, S, ["court_decided", "n"], "int", "14", L5)
J("pai-armA", PAI, S, ["followup", "armA_n"], "int", "3", L5)
J("pai-armB", PAI, S, ["followup", "armB_n"], "int", "3", L5)
L6 = "across 110 public submissions, 90 were judged and 0 of 90 verdicts differed from the live contract state"
J("eja-subs", EJA, S, ["funnel", "all", "index_entries"], "int", "110", L6)
J("eja-judged", EJA, S, ["funnel", "all", "judged"], "int", "90", L6)
J("eja-mismatch", EJA, S, ["cross_check_live_vs_evidence", "mismatches"], "len", "0", L6)
J("eja-compared", EJA, S, ["cross_check_live_vs_evidence", "judged_compared"], "int", "90", L6)

# ---------------------------------------------------------------- additional names and dates
T("qdv-2040", QDV, "proven authentic in 2040", ["2040"], "can be checked offline in 2040 without ECDSA")
T("cnsa-a3", QDV, "CNSA 2.0", ["2.0"], "CNSA 2.0 lists LMS for software and firmware signing")
T("sp-a3", QDV, "NIST SP 800-208", ["800"], "hardware-held keys (SP 800-208)")
T("reg-coverage", REG, "Coverage near 100% of stake", ["100"], "coverage near 100% of stake")
T("cnsa-l4", QDV, "CNSA 2.0", ["2.0"], "CNSA 2.0 does not allow HSS or XMSS^MT")
T("chain-4221", QDV, "chain 4221", ["4221"], "which validator wallets on chain 4221 use the row-A6 ABI")
