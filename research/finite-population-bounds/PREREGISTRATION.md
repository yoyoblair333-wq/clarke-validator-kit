# Pre-registration: finite-population bounds on GenLayer's real stake

Frozen 5 Dec 2026 and committed before any computation code existed. The machine-readable version is [`prereg.json`](prereg.json); its SHA-256 is in `PREREGISTRATION.sha256`. If this file and `prereg.json` disagree, `prereg.json` wins.

## Question

Part 2 of GenLayer's research series proves two one-round guarantees for a committee drawn from a finite pool:

- **Theorem C.4** (p.15): uniform draws without replacement, Serfling plus Hoeffding.
- **Theorem C.6** (p.16): successive probability-proportional-to-weight draws without replacement (the deployed selector's law, Remark B.1). Remark C.7 warns it "can be numerically weak under weight imbalance".

How far above the exact panel error does each bound sit on the stake profiles GenLayer actually has?

## Inputs

- Part 2 PDF at `genlayerlabs/research` @ `9ffae92`, SHA-256 `05650b58…a69198a6b`.
- Stake snapshot: `data/inputs/validators_block811932.csv`, a byte-identical copy of `research/quantum-exposure/data/validators.csv` (chain 4221, block 811,932, 4 Dec 2026 00:21 UTC). The Clarke RPC is not reachable from this build, so this is the most recent snapshot in the kit. `refresh/` holds a script to re-read it from a validator server.
- Selection weight `(0.6·self + 0.4·delegated)^0.5`.

## Pools

| id | role | pool | design |
|---|---|---|---|
| CG | primary | Clarke genesis, idealised: 42 equal seats | uniform |
| CS | primary | Clarke snapshot: the validators with ≥ 42,000 GEN (33 expected). Clarke is in epoch 0, so nobody is selectable yet; this eligibility rule is an assumption | successive PPSWOR |
| BR | primary | Bradbury: the 48 selectable validators | successive PPSWOR |
| CA | secondary | Clarke, all 49 registered, including 16 below the minimum | successive PPSWOR |

Panel sizes: the ladder sizes 5, 7, 11, 13, 23, 25, 47 that are smaller than N. Every odd n < N is computed for curves only.

## Agreement profiles

Unweighted pool mean p̄ ∈ {0.60, 0.70, 0.80}, five shapes each (15 profiles per pool):

- **HOM**: everyone at p̄.
- **TWO-A / TWO-D**: a quarter of the pool at 0.45 (the smallest / the largest stakes), the rest raised to keep the mean.
- **LIN-A / LIN-D**: evenly spread over p̄ ± 0.15, with accuracy rising / falling with stake.

## Bounds compared

- **C4opt**: Theorem C.4 optimised over t. A theorem only on CG. On weighted pools it is shown as a labelled uniform reference.
- **C4coarse**: 2e^(−nγ²/2).
- **C6opt**: Theorem C.6 optimised over t, using exact inclusion probabilities for γ_w,n.
- **NU** (this study's addition, not in Part 2): α^(−n) × C4opt. It is valid for successive PPSWOR because each ordered draw's likelihood ratio to the uniform draw is at most 1/α per step.

Bounds are clipped at 1 for reporting. Tightness ratios are given both clipped and raw.

## Exact computation

- **Uniform design**: a generating-function DP. verify.py repeats it in exact rationals.
- **Successive PPSWOR**: the exponential-clock representation, integrated by Gauss–Legendre quadrature with a convergence check, and checked against brute-force rational enumeration on a 9-validator sub-pool.
- **Monte Carlo**: 10⁶ draws per (pool, profile), seed 20261205, Wilson intervals.

## Gates

- **G0**: Remark C.7's 12-cell table is reproduced to ±0.0005.
- **G1**: Monte Carlo agrees with the exact values: the 95% misses do not exceed the 99th percentile of Binomial(K, 0.05), and no cell falls outside a Bonferroni interval. This differs from the backlog's "every cell" wording on purpose, because about 5% of cells miss a 95% interval by chance.
- **G2**: no theorem bound falls below the exact error. Any violation is minimised and reported neutrally.
- **G3**: the brute-force check passes.

## Hypotheses (from the backlog, frozen)

- **H1**: on CG, C4opt is within 10× of the exact error (raw ratio ≤ 10) in all 30 cells with n ≥ 23.
- **H2**: on BR, C6opt is vacuous (≥ 1) in every applicable cell with n ≤ 13.

**Score**: the share of primary cells where each bound is informative (< 0.5), per pool.

**Secondary**: ratio distributions, the sizing penalty (smallest n meeting δ = 0.10 and 0.01, exact vs bound), the gap between uniform and PPSWOR exact error on CS, and the CA sensitivity pool.

## Not reused

`research/parts-2-4-companion` (Part 2 Fig. 3 on its synthetic 199-validator population) and `research/od-by-the-numbers` are cited, not imported. No code is shared.
