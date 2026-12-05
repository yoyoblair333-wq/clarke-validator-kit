# How tight are Part 2's committee guarantees on GenLayer's real stake? Exact panel error against the Serfling and successive-PPSWOR bounds

**Part 2 of GenLayer's research series proves two bounds on how often a randomly drawn committee gets the majority wrong. Theorem C.4 covers uniform draws, and Theorem C.6 covers the stake-weighted draws the protocol actually uses. On the committee sizes that fit GenLayer's real pools, both bounds are valid but loose. No bound ever fell below the true error, in 1,215 exact checks. On Clarke's 42-seat uniform case at n = 23 or 25, Theorem C.4 sits 8× to 3,350× above the exact error. It is below 0.5 in only 10 of 90 cells. Theorem C.6 is vacuous (≥ 1) in all 48 heterogeneous Bradbury cells at n ≤ 13, and it is never informative in the 72 heterogeneous cells on Clarke's current stake (its smallest value there is 0.78). It becomes informative only when every validator is equally accurate, which is the case where its own text reduces it to plain Hoeffding, or at Bradbury's n = 47.**

Plain English. Suppose you size a committee by asking "which n makes the proven error bound fall below 1%?" On pools of 33 to 48 validators whose accuracy differs at all, the answer is "none". The true error falls below 1% at 9 to 33 seats, depending on how accurate validators are. A bound-certified "5-seat committee" certifies nothing: every bound is ≥ 1 in every heterogeneous 5-seat cell, while the exact error there is between 3.9% and 35%. For sizing, compute the exact error, which takes a second (`size_committee.py`). Keep the bounds for proofs.

Two further results came out of the work:

- **Remark C.7's table does not follow from Theorem C.6 as printed.** Ten of its 12 cells reproduce. The two cells at n = 1535 (α = 0.9 and 0.5) reproduce only if the coefficient (1+4α²) in the theorem's variance proxy is read as (1+4α). Which is right depends on the cited source (Ben-Hamou, Peres and Salez, Theorem 2), which was not consulted here. It is reported as a question, not as an error ([AMENDMENT-1.md](AMENDMENT-1.md)).
- **A simple transfer bound makes Theorem C.4 usable on Clarke's near-equal stake.** At the snapshot, every eligible Clarke validator holds between 42,000 and 43,000 GEN, so the weight ratio is α = 0.988. Under successive weighted sampling, every ordered draw is at most α⁻ⁿ times as likely as under the uniform draw. So P(error) ≤ α⁻ⁿ × (Theorem C.4). The factor is 1.34 at n = 25. This "NU" bound is informative in the same 10 of 90 cells as Theorem C.4. Theorem C.6 is informative in 10 of 90 Clarke cells too, but only in the equal-accuracy (HOM) ones; with any spread in accuracy it is informative in none.

---

## Results at a glance

Pools (stake snapshot at chain-4221 block 811,932, 4 Dec 2026; weight = (0.6·self + 0.4·delegated)^0.5):

| pool | N | weight ratio α | design | role |
|---|---:|---:|---|---|
| CG: Clarke genesis, idealised (42 × 42,000 GEN) | 42 | 1 | uniform | primary |
| CS: Clarke snapshot, validators ≥ 42,000 GEN | 33 | 0.9883 | successive PPSWOR | primary |
| BR: Bradbury, selectable validators | 48 | 0.3432 | successive PPSWOR | primary |
| CA: Clarke, all 49 registered (16 below minimum) | 49 | 0.0048 | successive PPSWOR | secondary |

Grid: three mean agreement levels p̄ (0.6, 0.7, 0.8) × five profile shapes × the ladder sizes 5, 7, 11, 13, 23, 25 and 47 that are smaller than N. That gives 285 primary cells and 105 secondary cells. Profiles: HOM, everyone at p̄; TWO, a quarter of the pool at 0.45, either the smallest or the largest stakes; LIN, accuracy spread over p̄ ± 0.15, rising or falling with stake.

**Share of cells where the bound is informative (below 0.5)**, with the ratio of the raw bound to the exact error:

| pool | bound | informative | ratio min | median | max |
|---|---|---:|---:|---:|---:|
| CG | C.4 optimised (theorem) | 10/90 | 5.97 | 18.6 | 3,350 |
| CG | C.4 coarse 2e^(−nγ²/2) | 0/90 | 6.14 | 23 | 5,800 |
| CS | C.6 optimised (theorem) | 10/90, all HOM | 2.85 | 12.6 | 13,400 |
| CS | NU = α⁻ⁿ·C.4 (theorem, this study) | 10/90 | 6.32 | 20.9 | 4,850 |
| CS | C.4 optimised (reference, not a theorem here) | 10/90 | 5.96 | 18.2 | 3,610 |
| BR | C.6 optimised (theorem) | 17/105 (13 HOM + 4 at n = 47) | 2.85 | 14.7 | 1.1 × 10⁷ |
| BR | NU (theorem) | 0/105 | 1,140 | 2.8 × 10⁷ | 9.7 × 10²⁶ |
| BR | C.4 optimised (reference, not a theorem here) | 20/105 | 5.43 | 20 | 1.5 × 10⁵ |

The full table, including C6alt and the CA pool, is in `run_log.txt` and `results.json`. Every cell is in `data/cells.csv`, and every odd n is in `data/curves.csv`.

**Pre-registered hypotheses (from the backlog, frozen before computing):**

| | statement | verdict |
|---|---|---|
| H1 | On CG, C.4 is within 10× of the exact error in all 30 cells with n ≥ 23 | **does not hold.** 10/30 cells are within 10×, and all 10 are at p̄ = 0.6, where the bound is 1.31 to 1.38, above 1 and so vacuous. At p̄ = 0.7 the ratio is 46× to 61×. At p̄ = 0.8 it is 766× to 3,350×. |
| H2 | On BR, C.6 is vacuous at every n ≤ 13 | **does not hold as stated.** 48 of 60 cells are vacuous. The other 12 are all HOM (Δ = 0), where Theorem C.6's own clause gives the direct bound e^(−2nγ²). Every heterogeneous cell (48/48) is vacuous. Reading C.6 as (1+4α) changes nothing. |

**Gates:**

| gate | result |
|---|---|
| G0: Remark C.7 table reproduced (±0.0005) | **fails, 10/12** (as printed). 12/12 with (1+4α); see above |
| G1: Monte Carlo (10⁶ draws per profile) vs exact | **passes.** 8 of 285 cells fall outside the 95% Wilson interval (the 99th percentile allowed is 23). 0 fall outside the Bonferroni interval (z = 3.75). CA: 0/105 |
| G2: no theorem bound below the exact error | **passes** on all 1,215 (pool, profile, odd n) rows. The uniform C.4 number was also never below the exact error on the weighted pools, although it is not a theorem there |
| G3: quadrature vs exact rational brute force (9-validator sub-pool) | **passes,** max \|difference\| 1.1 × 10⁻¹⁶ |

**Smallest committee meeting a target (sizing penalty), from `data/sizing.csv`.** These are odd sizes below N. Each range covers all five profile shapes. "Theorem bound" means C.4 on CG and the better of C.6 and NU on CS and BR; "HOM" marks a value reached only when everyone is equally accurate.

| pool, p̄ | exact ≤ 10% | exact ≤ 1% | theorem bound ≤ 10% | theorem bound ≤ 1% |
|---|---:|---:|---:|---:|
| CG, 0.8 | 5 | 11 to 13 | 35 | none below 42 |
| CS, 0.8 | 5 | 11 to 13 | 31 (NU); HOM 13 (C.6) | none; HOM 27 (C.6) |
| BR, 0.8 | 3 to 5 | 9 to 15 | none; HOM 13 (C.6); 37 for the C.4 reference | none; HOM 27; 47 for the C.4 reference |
| CG and CS, 0.7 | 9 | 29 to 31 | none; HOM 29 on CS | none |
| BR, 0.7 | 9 to 13 | 27 to 33 | none; HOM 29 | none |
| CG, 0.6 | 39 to 41 | never below 42 | none | none |
| CS, 0.6 | never below 33 | never | none | none |
| BR, 0.6 | 33 to 43 | never below 48 | none | none |

**Clarke's snapshot behaves like the uniform design.** On CS the exact error under successive weighted sampling differs from the uniform-draw error by at most 0.84% (relative) across the 90 cells.

## Practical guidance: committee sizing on Clarke

1. **Size with the exact error, not with a bound.** At N = 33 to 48 the best valid bound costs 26 to 30 extra seats at a 10% target (p̄ = 0.8). With any spread in accuracy, no bound certifies 1% below N. `python3 size_committee.py --pool CS --pbar 0.8 --shape LIN-A --delta 0.01` prints the exact error for every odd n in about a second. You can pass your own per-validator p_i with `--p-file`.
2. **If you need a proof-grade number on Clarke's current stake, use NU = α⁻ⁿ × Theorem C.4.** At α = 0.988 the factor is 1.06 at n = 5 and 1.34 at n = 25, so it is about as tight as C.4. Do not use Theorem C.6 there. Its 4Δ²n variance branch is active at every ladder size up to 25, which makes it vacuous as soon as validators differ in accuracy (Δ > 0), even though the weights are nearly equal.
3. **NU stops working once stake spreads.** At Bradbury's α = 0.34 the factor α⁻ⁿ is 2.1 × 10² at n = 5. Theorem C.6 then becomes the only valid bound, and it is informative only at n = 47 or when everyone is equally accurate. If Clarke's active set ever includes sub-minimum stakes (pool CA, α = 0.005), neither bound says anything useful.
4. **Recompute NU's α from live stake before relying on it.** `refresh/refresh_stake_snapshot.py` re-reads the snapshot (see below). One validator staking 50,000 GEN would move α from 0.988 to 0.917, and the n = 25 factor from 1.34 to 8.8.

## Why NU is valid (this study's addition)

Under successive sampling, the j-th draw picks validator i with probability w_i / Σ_remaining w. Under a uniform draw it is 1/(number remaining). Their ratio is w_i·(N−j+1)/Σ_remaining w ≤ w_max/w_min = 1/α. So an ordered committee of size n is at most α⁻ⁿ times as likely under the weighted design as under the uniform one. The ballots given the committee have the same law under both, so P_w(error) ≤ α⁻ⁿ·P_u(error) ≤ α⁻ⁿ·(Theorem C.4 bound). G2 checks NU against the exact error in all 915 weighted rows; it never fails.

## Method

- **Pre-registration first.** [`prereg.json`](prereg.json) and [`PREREGISTRATION.md`](PREREGISTRATION.md) fixed the pools, profiles, panel sizes, bounds, exact method, tolerances, gates and hypotheses. They were committed (`d7163f0`) before any computation code existed. Gate G0 then failed. [`AMENDMENT-1.md`](AMENDMENT-1.md), committed (`404b3cf`) before the main grid ran, added the C6alt sensitivity variant. It lists every alternative reading that was tried. All verdicts use the pre-registered C.6.
- **Exact error, everywhere.**
  - Uniform design: a generating-function DP.
  - Successive PPSWOR: the exponential-clock representation (the committee is the first n arrivals of independent Exp(w_i) clocks). It is integrated over log-time by composite Gauss–Legendre, with a DP that marks the validator arriving last.
  - Checks on the PPSWOR computation: doubling the nodes changes no value by more than 10⁻⁹ relative; the arrival density integrates to 1 within 3.4 × 10⁻¹⁵; Σπ_i(n) = n within 4 × 10⁻¹⁴; brute-force rational enumeration agrees (G3).
  - No cell needed Monte Carlo for its exact value. The 10⁶-draw simulation (seed 20261205) is an independent validation (G1).
- **Bounds as printed.**
  - Theorem C.4 and C.6 are optimised over t by a 20,001-point grid plus golden-section refinement.
  - γ_w,n uses exact inclusion probabilities, because Part 2 stresses it is not the naive stake mean.
  - Reported bounds are clipped at 1; the ratios use raw values.
- **Independent verification.** `verify.py` uses only the Python standard library and shares no code with `fpb.py`. It:
  - re-solves the Remark C.7 table under both readings;
  - recomputes all 30 H1 cells in exact rational arithmetic (max relative difference 2.7 × 10⁻¹⁵);
  - recomputes inclusion probabilities by a different quadrature (Simpson with Richardson, leave-one-out polynomial division), and from them every γ_w, the H2 verdict and all 15 scores;
  - recomputes 7 headline PPSWOR exact errors;
  - re-checks G3 by enumerating ordered draws in rationals;
  - recounts the Monte Carlo gate.

  Result: 24/24 checks pass (`verify_results.json`).

## How to run

```
python3 -m pip install numpy scipy
python3 run_all.py            # about 5-20 min: results.json, data/cells.csv, data/curves.csv, data/sizing.csv, run_log.txt
python3 verify.py             # about 2-3 min, standard library only; exit 0 = all checks pass
python3 size_committee.py --pool CS --pbar 0.7 --shape LIN-A --delta 0.01
python3 refresh/test_refresh_mock.py   # offline test of the snapshot reader against a mock RPC
```

Runs are deterministic (fixed seed). Everything is offline.

### Refreshing the stake snapshot (untested here)

The Clarke RPC is not reachable from the machine this was built on. So the study uses the most recent snapshot already in this repository: `research/quantum-exposure/data/validators.csv`, block 811,932, copied byte-for-byte to `data/inputs/` (SHA-256 in `PREREGISTRATION.sha256`).

`refresh/refresh_stake_snapshot.py` re-reads it. It is read-only, uses the standard library only, and needs no keys. It calls `validatorsJoinedCount`, `getValidatorsJoined`, `validatorView` and `selectableValidators` on the Clarke and Bradbury staking contracts:

```
python3 refresh/refresh_stake_snapshot.py --rpc https://rpc.testnet-chain.genlayer.com --out data/inputs/validators_refreshed.csv
python3 run_all.py data/inputs/validators_refreshed.csv
```

Its ABI decoding passes the offline mock test. It has **not** been run against the live chain. A refreshed run is a new measurement and is not part of the pre-registration.

## Files

| file | what it is |
|---|---|
| `fpb.py` | pools, profiles, exact errors (uniform DP, PPSWOR quadrature), inclusion probabilities, bounds C4opt / C4coarse / C6opt / C6alt / NU, Monte Carlo, brute force |
| `run_all.py` | runs the pre-registered grid, gates, hypotheses and scores |
| `verify.py`, `verify_results.json` | independent standard-library re-derivation |
| `size_committee.py` | sizing calculator for one pool and profile |
| `prereg.json`, `PREREGISTRATION.md`, `PREREGISTRATION.sha256`, `AMENDMENT-1.md` | frozen plan and its one amendment |
| `results.json`, `run_log.txt`, `data/cells.csv`, `data/curves.csv`, `data/sizing.csv` | outputs |
| `data/inputs/validators_block811932.csv` | stake snapshot (input) |
| `refresh/` | snapshot refresher and its mock-RPC test |
| `MANIFEST.sha256` | SHA-256 of every file |

## Relation to other work in this repository (cited, nothing imported)

- [`parts-2-4-companion`](../parts-2-4-companion/) reproduces Part 2's printed figures, including Fig. 3's exact-vs-bound curves for Theorem C.4 on the paper's synthetic 199-validator population. This study does not re-score any of those. What is new here:
  - real stake pools and the weighted design;
  - Theorem C.6, for which that package notes the paper's "weighted-bound calibration table" has no printed values to check;
  - Remark C.7, which [`claims-ledger`](../claims-ledger/) lists as unchecked (it is now checked: 10/12 as printed);
  - the NU transfer bound.
- [`od-by-the-numbers`](../od-by-the-numbers/) derives Appendix A's ladder and margins for a homogeneous binomial committee. No overlap.
- [`committee-capture`](../committee-capture/) and [`jury-fairness`](../jury-fairness/) model who gets seated and capture odds on Bradbury's √stake weights. Their `stake_table` was used only to cross-check the snapshot totals (48 validators, 9,376,822 vs 9,376,830 GEN).

## Limitations

- **Agreement profiles are synthetic.** The 15 profiles are pre-registered families, not measured validator accuracies. The ratios depend on them, most of all on p̄. Per-validator accuracy on real tasks is not known.
- **One round, independent ballots.** Like Theorems C.4 and C.6, this covers a single fresh draw with ballots conditionally independent given the committee. It does not cover:
  - successor unions, leader deletion or replacements (Remark C.9);
  - shared-state correlation between ballots.
- **Clarke's eligibility is assumed.** Clarke was in epoch 0 at the snapshot, and no validator was selectable yet. CS assumes that only validators at or above the documented 42,000 GEN minimum will be eligible. CA shows what happens if not.
- **The snapshot is from 4 Dec 2026.** Stake on Clarke will change. NU is sensitive to the largest and smallest eligible stake, so recompute α before relying on it.
- **The weight formula is the documented one,** (0.6·self + 0.4·delegated)^0.5. It was not re-read from chain here.
- **The C.6 coefficient question is open.** G0's mismatch is unresolved without the cited source. Every verdict here uses the theorem as printed; C6alt changes 2 BR scores (17 → 15 informative) and no verdict.
- **Results hold only on the grid that was frozen in advance.** Ladder sizes of 47 and above exist only for the BR and CA pools, and conclusions about larger pools (such as the 1,543-seat scenario) are not drawn here.

Independently verified. Not submitted to the GenLayer Portal.
