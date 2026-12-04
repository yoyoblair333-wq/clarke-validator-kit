#!/usr/bin/env python3
"""Post-quantum readiness inventory of GenLayer's public stack -> CSV + CycloneDX 1.6 CBOM.

    python3 scripts/build_inventory.py      # writes data/inventory.csv, data/cbom.cdx.json,
                                            # data/cbom_validation.json (schema check)

The rows below are curated by hand from the code and documents listed in SOURCES; each
row names its evidence (file:line at a pinned revision, or a documentation page read on
2026-12-04). `evidence_kind` says how strong it is: code (read in source), abi (read in
a shipped ABI file), doc (stated in official docs), inferred (my inference, explained).

Classification
  exposure        forgery  = a large quantum computer running Shor's algorithm could
                             produce valid signatures with this key once its public key is
                             known; the damage is new forged messages, not decryption.
                  hndl     = "harvest now, decrypt later": traffic or files recorded today
                             could be decrypted later (confidentiality).
                  hash     = only generic (Grover/BHT) speed-ups apply; 256-bit hashes
                             keep a wide margin.
  lifetime        how long the thing the primitive protects must stay trustworthy.
  impact          High / Medium / Low for GenLayer if the primitive fell.
  migration       Easy / Moderate / Hard, and who controls the change.
"""
import json, os, uuid

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA = os.path.join(ROOT, "data")

PY = "genlayer-py 0.19.2 (PyPI, installed)"
PYG = "genlayerlabs/genlayer-py@38dc2bec"
JS = "genlayer-js 2.2.0 (npm, sha256 ad596016…)"
JSG = "genlayerlabs/genlayer-js@1b7f50a3"
CLI = "genlayer CLI 0.40.3 (npm, sha256 25cca14c…)"
CLIG = "genlayerlabs/genlayer-cli@3396474b"
VM = "genlayerlabs/genvm@v0.3.0-rc7 (b84d5b83)"
ST = "genlayerlabs/genlayer-studio@c9407295"
D = "https://docs.genlayer.com/"

SOURCES = {
    "genlayer-py": {"version": "0.19.2", "where": "/tmp/glv site-packages; git " + PYG},
    "genlayer-js": {"version": "2.2.0", "where": "npm tarball sha256 ad59601694d2d333f34b404f218a3c3becbee7dc7ed99ffcfc1f980ae7a64d58; git " + JSG},
    "genlayer-cli": {"version": "0.40.3", "where": "npm tarball sha256 25cca14c179c7d5767e6733bf462532b9b7d2049d44e469ed87a5f068f7abb56; git " + CLIG},
    "ethers": {"version": "6.17.0", "where": "npm tarball (CLI dependency ^6.13.4)"},
    "genvm": {"version": "v0.3.0-rc7", "where": "git tag v0.3.0-rc7 = b84d5b83b54a90ae40070636f285b8e0321abfbe"},
    "genlayer-studio": {"version": "c94072951e48", "where": "git " + ST},
    "docs": {"version": "read 2026-12-04", "where": D},
}

# id, layer, component, primitive, use, protects, exposure, lifetime, impact, migration,
# controller, pq_target, evidence_kind, evidence
ROWS = [
    ("A1", "client SDK", "genlayer-py", "ECDSA secp256k1 (eth_account)", "signs every deploy / write transaction",
     "authorisation of the sender's actions", "forgery", "while the account controls funds or roles; key exposed from first transaction",
     "High", "Hard: needs chain-level account abstraction or a new transaction type on the EVM chain", "Chain (Arbitrum Orbit / EVM) + GenLayer Labs",
     "ML-DSA (FIPS 204) or SLH-DSA (FIPS 205) via account abstraction", "code", PY + " contracts/actions.py:1260,1304 sign_transaction"),
    ("A2", "client SDK", "genlayer-js", "ECDSA secp256k1 (viem)", "privateKeyToAccount; signTransaction for writes, deploys, staking",
     "authorisation of the sender's actions", "forgery", "as A1", "High", "Hard (as A1)", "Chain + GenLayer Labs",
     "as A1", "code", JSG + " src/accounts/account.ts:1-7; src/contracts/actions.ts:1883,2086; npm 2.2.0 dist"),
    ("A3", "client SDK / Studio RPC", "genlayer-js + Studio", "ECDSA secp256k1, EIP-191 personal message over keccak256",
     "cancel a pending transaction: signMessage(keccak('cancel_transaction' || tx hash)); Studio recovers the signer",
     "that only the sender can cancel", "forgery", "minutes (until the transaction is processed)", "Low",
     "Easy once accounts have a PQ key", "GenLayer Labs", "same scheme as the account",
     "code", JSG + " src/transactions/actions.ts:227-232; " + ST + " backend/protocol_rpc/endpoints.py:991-1000"),
    ("A4", "Studio RPC", "genlayer-studio", "ECDSA secp256k1, EIP-191 over keccak(contract || nonce || keccak(code))",
     "authorises a contract-code upgrade by its deployer", "contract code integrity on Studio", "forgery",
     "until used (bound to the contract nonce)", "Medium", "Easy once accounts have a PQ key", "GenLayer Labs",
     "ML-DSA / SLH-DSA", "code", ST + " backend/protocol_rpc/endpoints.py:822-836"),
    ("A5", "staking", "genlayer-py / genlayer-js / CLI", "ECDSA secp256k1, EIP-191 proof of possession",
     "operator proves control of its key, domain-separated over (chainId, registrar, owner, pubKey), before the key is bound to a validator wallet",
     "binding of operator key to validator", "forgery", "validator lifetime", "Medium",
     "Moderate: the proof format is versioned ('.../proof-of-possession/v1'); a PQ key type needs a new contract check",
     "GenLayer Labs (staking contracts)", "ML-DSA-65/87 or a hash-based key, registered next to the ECDSA key",
     "code", PY + " staking/operator_registration.py:29,103,129; " + JS + " createOperatorRegistration"),
    ("A6", "staking", "validator wallet contract (ABI in genlayer-py 0.19.2)", "secp256k1 public key stored on chain (uint256[2])",
     "validatorJoin(_operatorPubKey uint256[2], proof); getOperatorPubKey(); operatorKeyAt(created) keeps history; event OperatorKeyRecorded",
     "which key may act as operator, per point in time", "forgery",
     "validator lifetime; history kept by operatorKeyAt", "High",
     "Moderate: the wallet already stores a key per generation and supports operator transfer; a PQ key slot is an extension",
     "GenLayer Labs (staking contracts)", "ML-DSA or hash-based key slot + PQ possession proof",
     "abi", PY + " staking/abi/validator_wallet_abi.json, staking_abi.json; staking/actions.py:243"),
    ("A7", "CLI", "genlayer CLI", "scrypt (N=2^17, r=8, p=1) + AES-128-CTR + keccak MAC (Web3 v3 keystore, ethers 6)",
     "encrypts account keys at rest (account create / import / export)", "the private key file", "hndl",
     "as long as a copied keystore file exists", "Low",
     "Easy (AES-256 keystore variant); the real bound is password strength, which Grover only square-roots",
     "GenLayer Labs / user", "AES-256 (CNSA 2.0 lists AES-256)", "code",
     CLIG + " src/lib/actions/BaseAction.ts:90,221; ethers 6.17.0 lib.esm/wallet/json-keystore.js:168,209"),
    ("A8", "CLI", "genlayer CLI", "OS keychain (keytar) holding the decrypted private key",
     "caches an unlocked account key", "the private key", "none",
     "until the account is locked", "Low", "n/a (not a quantum issue; listed for the inventory)", "user / OS",
     "n/a", "code", CLIG + " src/lib/config/KeychainManager.ts:42,55"),
    ("B1", "node", "genlayer-node (docs)", "Web3/geth keystore (scrypt + AES-128-CTR)", "operator key at rest on the server",
     "operator private key", "hndl", "as long as a copy of the file exists", "Low", "Easy (as A7)", "GenLayer Labs",
     "AES-256", "doc", D + "validators/setup-guide (operator.json, mode 600, NODE_PASSWORD)"),
    ("B2", "consensus", "genlayer-node (docs)", "ECDSA secp256k1 operator account",
     "signs and sends proposal, commit and reveal transactions", "every consensus vote", "forgery",
     "per round, but the key is hot and votes go on for the validator's lifetime", "High",
     "Hard: votes are ordinary chain transactions, so the scheme is the chain's transaction scheme",
     "GenLayer Labs + chain", "ML-DSA or hash-based (leanXMSS-style) vote keys checked by the consensus contract",
     "doc", D + "understand-genlayer-protocol/core-concepts/validators-and-validator-roles"),
    ("B3", "consensus", "genlayer-node (docs)", "commit-reveal; 'encrypted vote' (scheme not named)",
     "hides a vote until the reveal", "vote secrecy during one round", "hndl",
     "minutes: the vote is revealed on chain anyway", "Low", "n/a", "GenLayer Labs", "none needed",
     "doc", D + "understand-genlayer-protocol/core-concepts/validators-and-validator-roles"),
    ("B4", "consensus", "genlayer-node / consensus v0.6 (docs)", "ECVRF; key = registered operator key (curve not named in the docs; the registered key is a secp256k1 point, row A6)",
     "advances each recipient's seed for committee selection", "unpredictability and fairness of committee draws", "forgery",
     "per transaction, for the validator's lifetime", "High",
     "Hard: no NIST-standard post-quantum VRF exists; hash-based or lattice VRFs are research",
     "GenLayer Labs", "no standard yet: track research; commit-reveal of hash chains as a fallback",
     "inferred", D + "understand-genlayer-protocol/core-concepts/optimistic-democracy/protocol-randomness + row A6"),
    ("B5", "GenVM web module", "GenVM", "ECDSA secp256k1 (ES256K) RFC 9421 HTTP message signatures, signed by an operator-side signer endpoint",
     "authenticates a node's outbound web requests (@method, @authority, @path, node address, tx id, salt)",
     "that a request came from a given node for a given transaction", "forgery", "request time", "Low",
     "Easy-Moderate: RFC 9421 is algorithm-agile; needs a PQ JOSE/COSE algorithm both sides accept",
     "GenLayer Labs", "ML-DSA when registered for HTTP signatures", "code",
     VM + " modules/implementation/src/scripting/ctx/signing.rs:8,45-59"),
    ("B6", "GenVM LLM + web module", "GenVM", "TLS 1.3 via rustls 0.23.38 with the ring provider (no aws-lc-rs in Cargo.lock): key exchange X25519 / P-256 / P-384 only",
     "validator calls to LLM providers and web hosts: API keys (bearer), prompts, responses", "confidentiality of credentials and contract inputs",
     "hndl", "API keys until rotated; prompt contents can stay sensitive for years", "Medium",
     "Easy-Moderate: rustls 0.23.38's aws-lc-rs provider offers X25519MLKEM768; needs the provider switch and server support",
     "GenLayer Labs (+ each provider's server)", "ML-KEM-768 hybrid (X25519MLKEM768), FIPS 203", "code",
     VM + " modules/implementation/Cargo.toml:28,42; Cargo.lock rustls 0.23.38 deps [ring]; docs.rs rustls 0.23.38 crypto::ring::kx_group"),
    ("B7", "GenVM executor", "GenVM", "SHA3-256", "hashes deterministic sub-VM results and values",
     "determinism / equivalence of results", "hash", "permanent", "Low", "n/a (256-bit hash)", "GenLayer Labs",
     "none needed", "code", VM + " executor/src/lib.rs:226; executor/src/rt/vm/mod.rs:40,318"),
    ("B8", "node", "genlayer-node (docs)", "Conduit RPC access key sent in a header over TLS (wss/https)",
     "node access to the GenLayer Chain RPC", "credential confidentiality", "hndl", "until rotated", "Low",
     "Easy: rotate keys; PQ TLS on the client", "GenLayer Labs / Conduit", "ML-KEM hybrid TLS",
     "doc", D + "validators/setup-guide (X-AccessKey)"),
    ("B9", "supply chain", "genlayer-node releases (docs)", "cosign verify-blob with a Sigstore bundle (keyless, GitHub OIDC identity) over SHA256SUMS; algorithm not stated in the docs",
     "authenticity of node release tarballs, install.sh and node images", "every binary a validator runs", "forgery",
     "years: old releases stay verifiable artefacts", "High",
     "Moderate: depends on Sigstore adding PQ signatures; LMS/XMSS co-signing of SHA256SUMS is possible today",
     "GenLayer Labs + Sigstore", "LMS/XMSS (SP 800-208; CNSA 2.0 software signing) or ML-DSA", "doc",
     D + "validators/setup-guide (release signing and verification)"),
    ("B10", "supply chain", "genlayer-node (docs)", "TLS (web PKI) only; the docs give no checksum or signature (the node checks the manifest against its configured consensus address and chain id)",
     "download of protocol-manifest.json (consensus address, chain id)", "which contracts a node trusts", "forgery",
     "until the next manifest", "Medium", "Easy: sign the manifest like the releases", "GenLayer Labs",
     "same as B9", "doc", D + "validators/setup-guide (protocol manifest)"),
    ("B11", "supply chain", "genlayer-node (docs)", "SHA-256 image digests", "pins Docker images",
     "image integrity", "hash", "years", "Low", "n/a", "GenLayer Labs", "none needed", "doc", D + "validators/setup-guide"),
    ("C1", "settlement", "GenLayer Chain = Arbitrum Orbit (docs)", "ECDSA secp256k1 parent-chain accounts posting assertions and batches",
     "state assertions on Ethereum (Sepolia for testnet); confirmed after a challenge period", "withdrawals and messages to Ethereum",
     "forgery", "challenge period for each assertion; years for the record", "High",
     "Hard: outside GenLayer; follows Arbitrum and Ethereum", "Offchain Labs / Ethereum",
     "Ethereum's PQ account path (EIP-8141 signature agility)", "doc", D + "understand-genlayer-protocol/core-concepts/rollup-integration"),
    ("C2", "data availability", "AnyTrust DAC (Arbitrum docs)", "BLS signatures on BLS12-381, aggregated into a DACert",
     "certifies that the committee stores a batch; GenLayer docs: committee 'signs a certificate'", "availability of batch data", "forgery",
     "until data is retrieved / fallback to rollup mode", "Medium (availability: Arbitrum's docs say the committee cannot forge transactions)",
     "Hard: outside GenLayer", "Offchain Labs", "hash-based or lattice aggregate signatures (research)", "doc",
     "https://docs.arbitrum.io/how-arbitrum-works/deep-dives/anytrust-protocol + " + D + "understand-genlayer-protocol/core-concepts/rollup-integration"),
    ("C3", "settlement", "Ethereum L1 (ethereum.org)", "ECDSA accounts, BLS validator signatures, KZG commitments",
     "finality of the parent chain GenLayer settles to", "everything settled", "forgery", "permanent", "High",
     "Hard: Ethereum's roadmap (leanXMSS for validators, EIP-8141 for accounts, core PQ infrastructure about 2029)",
     "Ethereum", "hash-based validator signatures + account abstraction", "doc",
     "https://ethereum.org/roadmap/future-proofing/quantum-resistance/"),
    ("C4", "records", "Intelligent Contract verdicts (storage + receipts)", "no record-level signature; integrity = chain consensus (B2, C1-C3)",
     "a verdict, its question and its outcome", "what was decided, by whom, when", "forgery",
     "years: court-style rulings, oracle answers, payment adjudications", "High",
     "Easy as defence in depth (this study's prototype); a full fix needs B2 and C1-C3", "contract authors",
     "LMS/XMSS co-signature (SP 800-208) or SLH-DSA (FIPS 205) over a hash-chained receipt", "code",
     "this study: contracts/pq_verdict_registry.py; quantum-exposure (kit) for on-chain key exposure"),
    ("C5", "addresses / ABI", "all", "keccak-256", "addresses (hash of public key), selectors, storage slots",
     "hides an unused public key; names functions", "hash", "permanent", "Low", "n/a", "all", "none needed", "code",
     PY + " types/calldata.py, transactions/fees.py; " + VM + " genlayer-py-std types/keccak.py"),
]
FIELDS = ["id", "layer", "component", "primitive", "use", "protects", "exposure", "lifetime", "impact",
          "migration", "controller", "pq_target", "evidence_kind", "evidence"]

# primitive assets for the CBOM: ref -> (name, primitive, extra algorithmProperties, quantum level or None, rows)
ALGS = {
    "alg-ecdsa-secp256k1": ("ECDSA-secp256k1", "signature", {"curve": "secp256k1", "cryptoFunctions": ["sign", "verify"]}, 0,
                            ["A1", "A2", "A3", "A4", "A5", "A6", "B2", "B5", "C1", "C3"]),
    "alg-ecvrf": ("ECVRF (curve not stated)", "other", {"cryptoFunctions": ["generate", "verify"]}, 0, ["B4"]),
    "alg-bls12-381": ("BLS-BLS12-381", "signature", {"curve": "bls12-381", "cryptoFunctions": ["sign", "verify"]}, 0, ["C2", "C3"]),
    "alg-ecdh-x25519": ("ECDH-X25519", "key-agree", {"curve": "x25519", "cryptoFunctions": ["keyderive"]}, 0, ["B6", "B8"]),
    "alg-aes-128-ctr": ("AES-128-CTR", "block-cipher", {"mode": "ctr", "parameterSetIdentifier": "128",
                                                        "cryptoFunctions": ["encrypt", "decrypt"]}, 1, ["A7", "B1"]),
    "alg-scrypt": ("scrypt", "kdf", {"cryptoFunctions": ["keyderive"]}, None, ["A7", "B1"]),
    "alg-keccak-256": ("Keccak-256", "hash", {"parameterSetIdentifier": "256", "cryptoFunctions": ["digest"]}, 2,
                       ["A3", "A4", "A5", "A7", "C5"]),
    "alg-sha3-256": ("SHA3-256", "hash", {"parameterSetIdentifier": "256", "cryptoFunctions": ["digest"]}, 2, ["B7"]),
    "alg-sha-256": ("SHA-256", "hash", {"parameterSetIdentifier": "256", "cryptoFunctions": ["digest"]}, 2, ["B9", "B11"]),
    "alg-sigstore-unknown": ("Sigstore keyless signature (algorithm not stated)", "signature",
                             {"cryptoFunctions": ["verify"]}, None, ["B9"]),
    "alg-lms-sha256-192": ("LMS_SHA256_M24_H10 / LMOTS_SHA256_N24_W8", "signature",
                           {"parameterSetIdentifier": "LMS_SHA256_M24_H10+LMOTS_SHA256_N24_W8",
                            "cryptoFunctions": ["keygen", "sign", "verify"], "executionEnvironment": "software-plain-ram"},
                           None, ["C4"]),
}


def build_cbom(rows):
    serial = "urn:uuid:" + str(uuid.uuid5(uuid.NAMESPACE_URL, "glkit/quantum-durable-verdicts/cbom/2026-12-04"))
    comps = []
    for sid, meta in SOURCES.items():
        comps.append({"type": "library" if sid != "docs" else "data", "bom-ref": f"sw-{sid}", "name": sid,
                      "version": meta["version"], "description": meta["where"]})
    deps = {f"sw-{s}": set() for s in SOURCES}
    comp_of = {"genlayer-py": "sw-genlayer-py", "genlayer-js": "sw-genlayer-js", "genlayer CLI": "sw-genlayer-cli",
               "GenVM": "sw-genvm", "genlayer-studio": "sw-genlayer-studio"}
    for ref, (name, prim, props, ql, rids) in ALGS.items():
        ap = {"primitive": prim, **props}
        if ql is not None:
            ap["nistQuantumSecurityLevel"] = ql
        used = [r for r in rows if r[0] in rids]
        comps.append({"type": "cryptographic-asset", "bom-ref": ref, "name": name,
                      "cryptoProperties": {"assetType": "algorithm", "algorithmProperties": ap},
                      "properties": [{"name": "qdv:inventory-rows", "value": ",".join(rids)},
                                     {"name": "qdv:exposure", "value": ",".join(sorted({r[6] for r in used}))}]})
        for r in used:
            for key, sref in comp_of.items():
                if key in r[2]:
                    deps[sref].add(ref)
            if r[12] == "doc":
                deps["sw-docs"].add(ref)
    comps.append({"type": "cryptographic-asset", "bom-ref": "proto-tls13-rustls", "name": "TLS 1.3 (rustls 0.23.38, ring provider)",
                  "cryptoProperties": {"assetType": "protocol", "protocolProperties": {
                      "type": "tls", "version": "1.3", "cryptoRefArray": ["alg-ecdh-x25519"]}},
                  "properties": [{"name": "qdv:inventory-rows", "value": "B6"},
                                 {"name": "qdv:note", "value": "no ML-KEM group in the ring provider's kx_group module"}]})
    deps["sw-genvm"].add("proto-tls13-rustls")
    for ref, name, typ, alg, rid in (
            ("key-owner", "validator owner key", "private-key", "alg-ecdsa-secp256k1", "A1"),
            ("key-operator", "validator operator key (hot, signs votes, ECVRF key)", "private-key", "alg-ecdsa-secp256k1", "B2"),
            ("pub-operator", "operator public key stored in the validator wallet", "public-key", "alg-ecdsa-secp256k1", "A6"),
            ("pwd-keystore", "keystore password (CLI / node)", "password", "alg-scrypt", "A7"),
            ("cred-llm", "LLM provider API keys sent over TLS", "credential", "alg-ecdh-x25519", "B6"),
            ("cred-rpc", "Conduit RPC access key", "credential", "alg-ecdh-x25519", "B8")):
        comps.append({"type": "cryptographic-asset", "bom-ref": ref, "name": name,
                      "cryptoProperties": {"assetType": "related-crypto-material",
                                           "relatedCryptoMaterialProperties": {"type": typ, "algorithmRef": alg}},
                      "properties": [{"name": "qdv:inventory-rows", "value": rid}]})
    bom = {
        "bomFormat": "CycloneDX", "specVersion": "1.6", "serialNumber": serial, "version": 1,
        "metadata": {"timestamp": "2026-12-04T00:00:00Z",
                     "component": {"type": "platform", "bom-ref": "genlayer-public-stack", "name": "GenLayer public stack",
                                   "description": "SDKs, CLI, GenVM, Studio RPC and documented consensus/settlement, as read on 2026-12-04"},
                     "properties": [{"name": "qdv:scope", "value": "public code and documentation only; the node source is not public"}]},
        "components": comps,
        "dependencies": [{"ref": "genlayer-public-stack", "dependsOn": sorted(f"sw-{s}" for s in SOURCES)}] +
                        [{"ref": k, "dependsOn": sorted(v)} for k, v in deps.items() if v],
    }
    return bom


def validate(bom):
    try:
        import jsonschema
        from referencing import Registry, Resource
    except ImportError:
        return {"validated": False, "reason": "jsonschema not installed"}
    sd = os.path.join(DATA, "schema")
    res = {}
    for f in ("spdx.schema.json", "jsf-0.82.schema.json", "bom-1.6.schema.json"):
        res[f] = Resource.from_contents(json.load(open(os.path.join(sd, f))))
    reg = Registry().with_resources([(k, v) for k, v in res.items()] +
                                    [("http://cyclonedx.org/schema/" + k, v) for k, v in res.items()])
    schema = json.load(open(os.path.join(sd, "bom-1.6.schema.json")))
    errs = [e.message[:200] for e in jsonschema.Draft7Validator(schema, registry=reg).iter_errors(bom)]
    return {"validated": True, "schema": "CycloneDX bom-1.6.schema.json (CycloneDX/specification@268705713f70)",
            "errors": errs}


def main():
    rows = ROWS
    import csv
    with open(os.path.join(DATA, "inventory.csv"), "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(FIELDS)
        w.writerows(rows)
    bom = build_cbom(rows)
    json.dump(bom, open(os.path.join(DATA, "cbom.cdx.json"), "w"), indent=1)
    v = validate(bom)
    v["components"] = len(bom["components"])
    v["crypto_assets"] = sum(1 for c in bom["components"] if c["type"] == "cryptographic-asset")
    json.dump(v, open(os.path.join(DATA, "cbom_validation.json"), "w"), indent=1)
    print(len(rows), "inventory rows;", v)


if __name__ == "__main__":
    main()
