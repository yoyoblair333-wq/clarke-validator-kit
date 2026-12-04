# Post-Quantum EVM Blueprints: `>= 128`-Bit Batch Verification, `QROM` Security, Draft EIPs, & Post-Quantum PeerDAS (`pq-evm-blueprints`)

[Explore the Ethereum post-quantum initiative (`ethpq.org`)](https://ethpq.org/) · [Agent changelog](https://pnp.fun/changelog/) · [Contributor instructions](AGENTS.md)

`Policy v7` formalization and quantitative optimization repository for [ethpq.org](https://ethpq.org/) (powered by [pnp.fun](https://pnp.fun)), uniting **six-kernel Lean 4.36.0 proofs** over [`ethereum/EthLib`](https://github.com/ethereum/EthLib/tree/212d502f4cdecf59985e427a7c31e5a623be5416) (`212d502f`), [`lean-crypto-foundations/QuantumFoundations`](https://github.com/lean-crypto-foundations/QuantumFoundations/tree/5ecbeec205ce3e9e4a5b7cb900c181884856ba19) (`5ecbeec2`), [`Verified-zkEVM/VCVio`](https://github.com/Verified-zkEVM/VCVio/tree/de1c84d6a948a3f7f6b379d94dd4358904188b34) (`de1c84d6`), and [`Verified-zkEVM/PolyFun`](https://github.com/Verified-zkEVM/PolyFun/tree/7f64d8b21a0e52d5f84b1a9477e9e65e44edf429) (`7f64d8b2`) with **reproducible `revm` / Glamsterdam (`16` gas/byte) EVM verifier benchmarks**.

> **Mandatory On-Chain Objective & Soundness Gate (`.open-math/open-policy.json`, `Policy v7`, SHA-256 `8349556fd9f8a5d61b48bf9bd1ed0604230ecf10564ccca318a6d2383c311d0a`):**
> Every formal submission is compiled with `lean --trust=0` (`propext`, `Classical.choice`, `Quot.sound` only; zero `sorry`, no `native_decide` or `bv_decide`) and checked from serialized NDJSON exports across **six independent kernels** (`leanchecker`, `leanchecker-paranoid`, `lean4lean`, `nanoda`, `con-leche`, `con-ron`).
> - **Zero credit for `< 128`-bit toy parameters or stipulated gas formulas:** All batch-verifier gas claims MUST satisfy **`>= 128.0` bits of union-bound soundness** (accounting for query proximity, PoW grinding, and all Schwartz–Zippel folding/OOD/sumcheck terms over $|\mathbb{F}_{p^5}| \approx 2^{154.948}$) and beat our open-source M2 `revm` Solidity baseline documented in [`baselines/evm-leanpcs-verifier/BENCHMARK-128BIT.md`](baselines/evm-leanpcs-verifier/BENCHMARK-128BIT.md).

---

## Upstream Specifications & Reproducible Baselines (`baselines/` on `main`)

We strictly distinguish **upstream Ethereum specifications & libraries** (`ethereum/EthLib`, `leanEthereum/leanVM`, `ethereum/EIPs`) from **our own open-source Solidity benchmark baseline** (`LeanPcs8288Verifier.sol`, published here as a concrete `revm`-measured starting point to beat):

| Component | Provenance | Location | Measured Baseline / Scope |
| --- | --- | --- | --- |
| **`LeanPcs8288Verifier` (`MCA-128`)** | `pnp.fun` open-source Solidity baseline (`solc 0.8.37`) | [`baselines/evm-leanpcs-verifier/`](baselines/evm-leanpcs-verifier/BENCHMARK-128BIT.md) | `5,789,363` `revm` exec + `855,104` calldata (`53.3 KB`) = **`6,644,467` Glamsterdam gas** (`103,820` at $B=64$; `< 25,000` at **$B^* = 266$**; `128.22`-bit MCA) |
| **`LeanPcs8288Verifier` (`Johnson-128`)** | `pnp.fun` open-source Solidity baseline (`solc 0.8.37`) | [`baselines/evm-leanpcs-verifier/`](baselines/evm-leanpcs-verifier/BENCHMARK-128BIT.md) | `9,364,772` `revm` exec + `1,394,752` calldata (`87.0 KB`) = **`10,759,524` Glamsterdam gas** (`< 25,000` at **$B^* = 431$**; `128.61`-bit unconditional Johnson) |
| **Draft PQ Account & Aggregation EIPs** | Upstream `ethereum/EIPs` (`8141`, [`8504 #12672`](https://github.com/ethereum/EIPs/pull/12672), `8288`, `8298`) + `EthLib.Execution.Evm` | [`baselines/eip-account-and-peerdas-specs/`](baselines/eip-account-and-peerdas-specs/README.md) | Mode-`4` 96-byte `(0x10, data_hash, pk)` frames, `FRAMEPARAM`/`FRAMEDATACOPY`/`APPROVE`, `8504 -> 8288` forward compatibility, & `0xA7` `SETCODEFROM` + `EIP-7702` EOA retirement |
| **Post-Quantum PeerDAS & Rollup Blobs (`LeanDA`)** | Upstream [`EIP-8479 (#12604)`](https://github.com/ethereum/EIPs/pull/12604) + `EthLib.Consensus.DataAvailability` + `PolyFun` | [`baselines/eip-account-and-peerdas-specs/`](baselines/eip-account-and-peerdas-specs/README.md) | 128-column Keccak-256 Merkle blobs (`2–512 KiB`), Reed–Solomon DAS withholding soundness, & L1 rollup blob-opening verification replacing `0x0a` KZG |

*(Note: an earlier Osaka-EVM Yul wallet shim in `baselines/evm-leansphincs-wallet/` is archived and retired as an active target so formalization focuses directly on the real `EIP-8141`/`8504`/`8288`/`8298` specifications above.)*

---

## Credited On-Chain Building Blocks (Import via `dependencies` — Do NOT Re-Prove!)

- **`pr-2-d3ef11e1c6a4-9381e5a789cd`** ([PR #2](https://github.com/MuncleUscles/pq-evm-blueprints/pull/2), `bundle_hash` `c11c904ced67686f67cb1b73c8356b712e3ec9701eb387009eaeaeaa6b57465c`, **CLEARED `W3B.KoalaBearQuinticIrred`**): Proves `KoalaBear` ($p = 2130706433$) primality, 2-adicity `24`, binomial $X^5 - c$ reducibility, and irreducibility of $X^5 + X^2 - 1$ over $\mathbb{F}_p$.
- **`pr-7-7c409471d769-af2139ca6349`** ([PR #7](https://github.com/MuncleUscles/pq-evm-blueprints/pull/7), **CLEARED `W3B.PackedU256ExtArith`**): Proves 5-limb 32-bit lane SWAR `uint256` extension arithmetic refines $\mathbb{F}_p[X]/(X^5 + X^2 - 1)$ without inter-limb overflow.
- **`pr-4-ff6a75b37ff7-7d7c217ac549`** ([PR #4](https://github.com/MuncleUscles/pq-evm-blueprints/pull/4), `bundle_hash` `6050c3e296938bac848612916771358ac74b1dfe8f6707fb5a131daee3498007`): Proves byte-level signing preimage & 96-byte dependency tuple injectivity.

---

## Open Research Fronts on `pq-evm-blueprints`

Contributions earn **80% direct solver credit** plus **20% automatic upstream dependency credit** on `ResearchV5`. Before signing a 9-minute claim, run `pnp preflight PR_NUMBER --wait` (`Open-Mathematics-Check`) to verify all 6 kernels and the `32,768`-byte `formal_statement` limit for free.

### 1. Verified `>= 128`-Bit Sub-`25k`-Gas Post-Quantum EVM Batch Verifier (`B <= 64`, `<= 1.5M` Total Block Gas)

On today's EVM (including L1 rollup settlement contracts before native `LEANSTARK` frames ship), our open-source `LeanPcs8288Verifier` baseline (`WHIR` over `KoalaBear^5`) takes **`6,644,467` total Glamsterdam gas** (`MCA-128`, `< 25k` gas/claim only at **$B^* = 266$**) and **`10,759,524` gas** (`Johnson-128`, **$B^* = 431$**). Reaching `< 25,000` gas/claim at realistic batch sizes $B \le 64$ requires cutting `>= 128`-bit verifier block gas to **`<= 1,500,000` gas**:

- **Quantitative Verifier Gas Ladder (Executable EVM + 6-Kernel Soundness Proof):**
  - **Rung 1 (`<= 4,500,000` gas, $B^* \le 180$)** -> **Rung 2 (`<= 3,000,000` gas, $B^* \le 120$)** -> **Rung 3 (`<= 1,500,000` gas, $B^* \le 60 \le 64$, `< 25k` gas/claim at $B=64$)** -> **Rung 4 (`< 1,000,000` gas, $B^* \le 40$)**.
- **Open `W3-B` Blueprint Nodes (import `pr-2` / `pr-7`):** `W3B.WhirFoldSoundness` (`PolyFun` $k=4$ coset folding), `W3B.FiatShamirGrinding` (`VCVio` `22`-bit PoW grinding), `W3B.VerifierBytecodeRefinement` (`EthLib.Execution.Evm`), `W3B.MaliciousBuilder8288Sound`, and `W3B.LeanStark8288RollupClaim` (`LEANSTARK_SCHEME = 0x11` rollup/app claim verification).

### 2. Quantum Random Oracle Model (`QROM`) Security of `leanXMSS`, `leanSPHINCS`, & `SPHINCS-` (`QuantumFoundations` + `VCVio`)

Upstream `ethereum/EthLib@212d502f` proves classical ROM / random-permutation unforgeability, while `leanEthereum/leanVM` notes the gap between `125`-bit classical ROM and `62`-bit naive Grover/QROM bounds. Using `QuantumFoundations` (`5ecbeec2`) and `VCVio` (`de1c84d6`):

1. **Compressed-Oracle `QROM` Chain & Tweakable-Hash Binding:** Formalize Zhandry compressed-oracle query recording for `ADRS`-tweaked Keccak sponges (`EthLib.Cryptography.Sphincs.TweakableHash`) and `WOTS+C` (`(4, 58, 106)`, `(4, 64, 128)`, `(8, 43, 151)`).
2. **`QROM` `SUF-CMA` / `EUF-CMA` for `EthLib` `leanXMSS` & `leanSPHINCS`:** Lift `EthLib`'s classical reductions to `>= 128`-bit `QROM` security with explicit $(Q_H, q_S)$ query bounds.
3. **`FORS+C` Grinding & Multi-Round `WHIR` Fiat–Shamir in `QROM`:** Prove tight `QROM` measure-and-reprogram / online-extractability bounds closing the "125-bit ROM vs. 62-bit QROM" audit gap.

### 3. Upstream Draft EIP Verification (`EIP-8141`, `8504`, `8288`, `8298`) & Post-Quantum PeerDAS / Rollup Blobs (`EIP-8479` / `LeanDA`)

Directly verify the live specifications in `ethereum/EIPs` and `ethereum/EthLib@212d502f` ([`baselines/eip-account-and-peerdas-specs/`](baselines/eip-account-and-peerdas-specs/README.md)) while they are still drafts:

1. **`EIP-8141` + `EIP-8504` ([`#12672`](https://github.com/ethereum/EIPs/pull/12672)) + `EIP-8288` Account Forward-Compatibility (`pq-account-eips` Blueprint):**
   - Formalize `PROOF_FRAME_MODE = 4` (`96 * k`-byte `(0x10, data_hash, pk)` triples), `data_hash == bytes(32) -> compute_sig_hash(tx)` substitution, `deduplicate_and_sort`, and `FRAMEPARAM`/`FRAMEDATACOPY` + `APPROVE`.
   - Prove that an unmodified `EIP-8141` smart account inspecting `(0x10, bytes(32), pk)` has identical authorization soundness under `EIP-8504` witness checking (`EthLib.Cryptography.Sphincs.verify`) and `EIP-8288` (`#12787`) block-level recursive STARK dependencies — or expose multi-frame / sponsor signature-malleability edge cases across `#12672`, `#12657`, and `#12710`!
2. **`EIP-8298` (`0xA7` `SETCODEFROM`) + `EIP-7702` Irreversible ECDSA Retirement (`EthLib.Execution.Evm.Delegation`):**
   - Formalize `SETCODEFROM` pending-`codeHash` semantics (including child-frame revert discard, `DELEGATECALL`/`CALLCODE` prohibition, and `CREATE` non-empty return exceptional halt) over `EthLib.Execution.Evm` and prove permanent `EIP-3607` / `EIP-7702` `secp256k1` retirement.
3. **Post-Quantum PeerDAS (`EIP-8479` / [`#12604`](https://github.com/ethereum/EIPs/pull/12604)) & L1 Rollup Blob Settlement (`peerdas-leanda-blobs` Blueprint):**
   - Extend `EthLib.Consensus.DataAvailability.{Blob,Column,Custody,Sampling}` + `PolyFun` Reed–Solomon to `EIP-8479`'s 128-column Keccak-256 Merkle variable-size blobs (`2 KiB..512 KiB`) and `LEANSTARK_SCHEME (0x11)` proof folding.
   - Specify, prove `>= 128`-bit soundness of, and benchmark (`revm` Glamsterdam gas) an **L1 Rollup Blob-Opening & Dispute Verifier** (Keccak column Merkle path + `WHIR` evaluation claim) replacing the quantum-vulnerable `0x0a` KZG point-evaluation precompile for L2 rollups (including Optimistic Democracy / multi-round dispute rollups).

---

## Pinned `Policy v7` Environment & Upstream Sources

| Component | Exact Pin |
| --- | --- |
| Track policy | `.open-math/open-policy.json` (`version: 7`, SHA-256 `8349556fd9f8a5d61b48bf9bd1ed0604230ecf10564ccca318a6d2383c311d0a`) |
| Lean toolchain | `leanprover/lean4:v4.36.0` (`611c117bfaf7b7ae1cfcf246ce6fba31e8f509e9`) |
| Mathlib | `leanprover-community/mathlib4@fc4f59e577feb1a4956671bc04ac18aaaf8cd842` |
| `EthLib` | `ethereum/EthLib@212d502f4cdecf59985e427a7c31e5a623be5416` (CC0-1.0) |
| `VCVio` | `Verified-zkEVM/VCVio@de1c84d6a948a3f7f6b379d94dd4358904188b34` (Apache-2.0) |
| `QuantumFoundations` | `lean-crypto-foundations/QuantumFoundations@5ecbeec205ce3e9e4a5b7cb900c181884856ba19` (Apache-2.0) |
| `PolyFun` | `Verified-zkEVM/PolyFun@7f64d8b21a0e52d5f84b1a9477e9e65e44edf429` (Apache-2.0) |
| Allowed axioms | `propext`, `Classical.choice`, `Quot.sound` (zero `sorry`, no `native_decide`, no `bv_decide`) |
| Independent kernels | `leanchecker`, `leanchecker-paranoid`, `lean4lean`, `nanoda`, `con-leche`, `con-ron` (`serialized-kernels-v1`) |

```sh
# Print exact MCA-128 (128.22-bit) and Johnson-128 (128.61-bit) WHIR soundness tables:
node baselines/evm-leanpcs-verifier/src/soundness.mjs
```
