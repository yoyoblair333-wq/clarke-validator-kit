# Optimistic Democracy by the numbers: every figure in Whitepaper v2's Appendix A, derived from scratch

**GenLayer Whitepaper v2 ends with a table of protocol numbers: a committee ladder that runs from 5 to 1537, a 1543-validator example, a successor threshold of 768, and two "design margins" (γ ≈ 0.0671 and ≈ 0.06043). This walkthrough rebuilds each of them from first principles, starting from the question of why a committee of LLM validators should vote at all. All five Appendix A figures, and five supporting figures printed nearby in Part 2, reproduce to every printed digit. Two scripts that share no code agree on every check, and both run offline.**

Written for a developer who is new to GenLayer. You need high-school probability and nothing else. Every number below can be re-run with one command.

---

## TL;DR

| id | printed figure | source (PDF page) | derived here | verdict |
|---|---|---|---|---|
| A1 | Hoeffding-sufficient γ ≈ 0.0671 | WP p. 9, 10, 15; P2 p. 24 | 0.0670832788817… | reproduced exactly |
| A2 | exact binomial top-round margin ≈ 0.06043 | WP p. 9, 10, 15; P2 p. 24 | 0.0604304552870… | reproduced exactly |
| A3 | ladder 5, 7, 11, 13, …, 767, 769, 1535, 1537 | WP p. 7, 15; P2 p. 17 | 18 entries; the hidden middle is 23, 25, 47, 49, 95, 97, 191, 193, 383, 385 | reproduced exactly |
| A4 | N = 1543 → 1535-member successor after eight juries | WP p. 8, 15; P2 p. 17 | 5 + 1538 = 1543 consumed; 766 + 769 = 1535; 0 left for a ninth jury | reproduced exactly |
| A5 | ⌊1535/2⌋ + 1 = 768 | WP p. 8, 15; P2 p. 18 | 768 | reproduced exactly |
| B1 | 5-vote round at γ = 0.2 errs 16.3% | WP p. 8; P2 p. 6, 20 | 4077/25000 = 16.308% | reproduced exactly |
| B2 | frozen threshold for 1543 would be 772 | P2 p. 18 | 772 | reproduced exactly |
| B3 | ladder work ratio 4595/769 ≈ 5.9753, 4595/770 ≈ 5.9675 ("less than six times") | WP p. 8; P2 p. 12 | same fractions; worst integer case at k = 770 | reproduced exactly |
| B4 | P2 §E.3 table (31.7%, 16.3%, 5.8%, 0.86%, 0.12%; n ≥ 139, 35, 16, 9, 7) | P2 p. 20 | all ten cells | reproduced exactly |
| B5 | fixed-Agree leader: 8.4%, 34.8%, 18.1% (and 5.8%) | P2 p. 20 | 8.37%, 34.83%, 18.08%, 5.792% | reproduced exactly |

10 of 10 pre-registered figures reproduce. No discrepancies were found. Three reading notes that a newcomer could trip on are in [What the numbers do and do not say](#7-what-the-numbers-do-and-do-not-say).

**Sources.** `github.com/genlayerlabs/research` at commit `9ffae92cf4d102a8527a074eafbbd830af2ea721` (22 Oct 2026), the build behind the series guide at `genlayerlabs.github.io/research`:

- WP = `papers/genlayer-whitepaper-v2.pdf`, SHA-256 `ab2ec10a…ae92d66974`
- P2 = `papers/part-2-adaptive-economic-disambiguation.pdf`, SHA-256 `05650b58…a69198a6b`

The full hashes are in [`PREREGISTRATION.md`](PREREGISTRATION.md). Page numbers are PDF page indices.

**Method.** The list of figures and the rule for "reproduced" were fixed in [`PREREGISTRATION.md`](PREREGISTRATION.md) and committed on their own before any derivation code existed (SHA-256 in `PREREGISTRATION.sha256`; commit `6333258`). [`derive.py`](derive.py) is the teaching notebook. It uses 60-digit arithmetic (mpmath) and exact fractions. [`verify.py`](verify.py) is an independent check that uses only the Python standard library. It does not solve for any number. Instead it *certifies* each printed rounding with exact integer arithmetic. For example, A2 holds if and only if the exact error is above 10⁻⁶ at γ = 0.060425 and at or below 10⁻⁶ at γ = 0.060435.

---

## 1. Why majority committees?

An intelligent contract can ask a question that has no byte-exact answer, such as "did this article report a delay?" Each GenLayer validator answers by running its own LLM, so its verdict is a noisy sample. The whitepaper (WP p. 5) makes this precise:

- Picture every possible run of an evaluator on the task: different models, sampling randomness, web fetches. Let **μ** be the fraction of those runs that would say *agree*.
- The **reference decision** is what an infinitely large committee would decide: $D_\infty = \mathbb{1}[\mu \ge 1/2]$.
- The **clarity** of the task is $\gamma = |\mu - 1/2|$. A clear task has μ near 0 or 1. A contested one has μ near ½.

A committee of $n$ independent validators gets the decision wrong only when a majority lands on the wrong side by bad luck. Suppose $\mu = \tfrac12 + \gamma$, so $D_\infty$ is *accept*. The number of agree votes is then $X \sim \mathrm{Binomial}(n, p)$ with $p = \tfrac12+\gamma$, and for odd $n$

$$
\Pr[\text{error}] = \Pr\!\left[X \le \lfloor n/2 \rfloor\right] = \sum_{k=0}^{\lfloor n/2\rfloor} \binom{n}{k} p^k (1-p)^{n-k}.
$$

![error vs committee size](figures/fig1_error_vs_size.png)

*Figure 1. Solid lines are the exact error and dashed lines are the Hoeffding bound (Section 2). Values for γ = 0.05 / 0.1 / 0.2 at n = 1, 5, 25, 101, 401 are printed at the top of `run_log.txt`.*

Three intuitions carry through the rest of the walkthrough:

1. **Error falls exponentially in n, and the rate is set by γ².** Halving the clarity needs about four times the committee for the same error. This is why the paper says clarity, not model perfection, is the quantity that governs reliability.
2. **No committee rescues a coin-flip task.** At γ = 0 the error is exactly ½ for every n (the script checks this).
3. **"Certifies reproducibility, not truth" (WP p. 5).** The guarantee is about matching $D_\infty$, the decision of the declared population of evaluators. If every model shares the same blind spot, $D_\infty$ itself is wrong, and a bigger committee reproduces that mistake more reliably. Whether the votes really are independent is a separate, empirical question. In this kit, [`replicate-od-security`](../replicate-od-security/) measures it on live validators, and [`ai-monoculture`](../ai-monoculture/) maps how many seats share a model provider.

## 2. A1: the Hoeffding margin, γ ≈ 0.0671

> "At n = 1535 and target disagreement probability 10⁻⁶, Hoeffding supplies the sufficient margin γ ≈ 0.0671" (WP p. 9)

Hoeffding's inequality bounds the chance that an average of $n$ independent 0/1 votes falls $\gamma$ below its mean:

$$\Pr[\text{error}] \le e^{-2n\gamma^2}.$$

Set the right-hand side equal to the target $\delta$ and solve:

$$
\gamma_H = \sqrt{\frac{\ln(1/\delta)}{2n}} = \sqrt{\frac{\ln 10^6}{3070}} = \sqrt{\frac{13.81551\ldots}{3070}} = 0.0670833\ldots \;\to\; \mathbf{0.0671}.
$$

`verify.py` certifies the rounding without taking a square root: 3070 × 0.06705² = 13.8018 ≤ ln 10⁶ = 13.8155 < 3070 × 0.06715² = 13.8430.

The margin is **sufficient**: any task at least this clear is guaranteed to meet the target. It is not **necessary**, because Hoeffding uses only the mean and the range of each vote.

## 3. A2: the exact margin, γ ≈ 0.06043

> "exact homogeneous binomial calculation reaches the target at about 0.06043 (Figure 7)" (WP p. 9–10)

Instead of bounding the error, compute it. A 1535-seat committee errs when at most 767 seats agree. Find the smallest γ with

$$\Pr\!\left[\mathrm{Bin}\!\left(1535, \tfrac12+\gamma\right) \le 767\right] \le 10^{-6}.$$

The left side falls steadily as γ grows, so bisection pins the answer down. Each evaluation sums 768 exact terms at 60 digits. The result is **γ = 0.0604304552870…**, which rounds to 0.06043.

`verify.py` works with exact integers. It writes $p = a/s$ and compares $\sum_k \binom{n}{k} a^k (s-a)^{n-k}$ with $10^{-6}\,s^{n}$. These are integers of about 20,000 digits, so there is no rounding at all. The test shows that the error is above 10⁻⁶ at 0.060425 and at or below 10⁻⁶ at 0.060435, and also brackets the value in (0.0604304, 0.0604305].

![top-round margins](figures/fig3_top_round_margins.png)

*Figure 2 (after WP Figure 7). Both curves cross the 10⁻⁶ line. Hoeffding asks for about 11% more clarity (ratio 1.1101).*

A sanity check by normal approximation gives 0.06022, about 0.0002 below the exact value. This far out in the tail, the normal curve slightly understates the binomial tail, which is why the paper computes the tail exactly.

## 4. A3: the size ladder 5, 7, 11, 13, …, 1535, 1537

> "The nominal FeeManager entries are 5, 7, 11, 13, . . . , 767, 769, 1535, 1537." (WP p. 7)

The "…" hides a simple rule. P2 Definition D.1 says appeal rounds are "previous normal + 2". WP p. 7 says a successor "can combine the prior normal committee (minus its leader) with the appeal jury". Together these give:

$$
a_j = m_j + 2, \qquad m_{j+1} = (m_j - 1) + a_j = 2m_j + 1,
$$

which from $m_0 = 5$ gives the closed forms $m_j = 6\cdot 2^j - 1$ (normal) and $a_j = 6\cdot 2^j + 1$ (appeal). P2 Corollary A.14 uses the same forms. The full ladder has 18 entries:

`5, 7, 11, 13, 23, 25, 47, 49, 95, 97, 191, 193, 383, 385, 767, 769, 1535, 1537`

![ladder](figures/fig2_ladder.png)

*Figure 3. Bars show committee sizes on a log scale. The green line counts fresh validators consumed (Section 5).*

Each appeal roughly doubles the committee. That is what makes appeals powerful: by Section 1, doubling n squares the Hoeffding bound. It is also why bonds "grow geometrically" (WP Figure 5 caption).

## 5. A4: why N = 1543 gives a 1535-member successor after eight juries

> "For the documented N = 1543 scenario, eight appeal juries through size 769 can lead to a 1535-member normal successor." (WP p. 8)

The accounting rule (WP p. 7) is that appeal juries "draw from previously unconsumed validators", while normal successors "reuse eligible survivors". Count the fresh validators along the path:

$$
\underbrace{5}_{\text{round 0}} + \underbrace{7 + 13 + 25 + 49 + 97 + 193 + 385 + 769}_{\text{eight juries} \;=\; 1538} = 1543.
$$

So 1543 is exactly the number of validators needed to seat all eight juries. The eighth successor is $(767 - 1) + 769 = 1535$. A ninth jury would need 1537 unconsumed validators, and none are left. A neat cross-check: each successor drops one leader, and $1543 - 8 = 1535$.

`verify.py` does not use these sums. It simulates 1543 validator identities, draws each jury from the unused set, builds each successor as (committee minus its leader) plus the jury, and checks that no identity is duplicated. It ends with 8 juries, a 1535-member committee and 0 unused validators.

## 6. A5: the threshold 768 (and the 772 that is *not* used)

> "Its ballot state is reset and its strict-majority threshold is 768." (WP p. 8)

The smallest strict majority of an odd committee of $n$ is $\lfloor n/2 \rfloor + 1$, so for 1535 it is **768**. P2 Remark D.11 (p. 18) adds the contrast: a threshold frozen at the active set of 1543 would be **772**. The pinned voting contract counts against the realized committee length, not the validator universe.

### Supporting figures (Tier B)

- **B1/B4, small committees.** At n = 5 and γ = 0.2, $\Pr[\mathrm{Bin}(5, 0.7) \le 2] = 4077/25000 = 16.308\%$. The P2 p. 20 table reproduces cell by cell. Its "bound informative from n ≥" column is the smallest integer $n > 2\ln 2/\gamma^2$: 138.6 → 139, 34.7 → 35, 15.4 → 16, 8.7 → 9, 6.8 → 7.
- **B5, a leader that always agrees with itself.** Four ordinary seats plus a fixed Agree vote: the panel accepts when at least 2 of the 4 agree. This gives 8.37% (target accept, pA = 0.7), 34.83% (target reject, pA = 0.3) and 18.08% (pA = 0.2), against 5.792% with five exchangeable seats.
- **B3, the cost of climbing.** If an oracle stopped the ladder at the first adequate rung, the seats paid divided by the previous rung peak at 4595/769 ≈ 5.9753, at the 769 → 1535 step (cumulative work through 1535 is 4595). For integer sizes the worst case is k = 770, giving 4595/770 = 919/154 ≈ 5.9675. That is the "less than six times" in WP p. 8.

![ladder work](figures/fig4_ladder_work.png)

### What each rung buys (a teaching table, not a paper figure)

This table shows the minimum clarity at which one round of each normal size reproduces $D_\infty$ with error at most 10⁻³ or 10⁻⁶.

| n | exact, 10⁻³ | exact, 10⁻⁶ | Hoeffding, 10⁻³ | Hoeffding, 10⁻⁶ |
|---:|---:|---:|---:|---:|
| 5 | 0.4524 | 0.4953 | 0.8311 | 1.1754 |
| 11 | 0.3751 | 0.4631 | 0.5603 | 0.7925 |
| 23 | 0.2888 | 0.3927 | 0.3875 | 0.5480 |
| 47 | 0.2134 | 0.3076 | 0.2711 | 0.3834 |
| 95 | 0.1542 | 0.2295 | 0.1907 | 0.2697 |
| 191 | 0.1103 | 0.1668 | 0.1345 | 0.1902 |
| 383 | 0.0784 | 0.1196 | 0.0950 | 0.1343 |
| 767 | 0.0556 | 0.0852 | 0.0671 | 0.0949 |
| 1535 | 0.0394 | 0.0604 | 0.0474 | 0.0671 |

How to read the table:

- Each doubling of n shrinks the needed clarity by about 1/√2.
- A Hoeffding value above 0.5 means the bound can never certify that target at that size, because the largest possible clarity is 0.5.
- At n = 5, a 10⁻⁶ guarantee needs μ ≥ 0.9953: essentially unanimous evaluators. Small committees are cheap but only trustworthy on near-unanimous tasks. Contested tasks are what appeals are for.
- Hoeffding at 767 for 10⁻³ equals Hoeffding at 1535 for 10⁻⁶ (both are 0.0671). Doubling the committee squares the bound.

## 7. What the numbers do and do not say

- **The margins are model diagnostics, not contract parameters.** WP Appendix A says so directly: "the two statistical margins are model diagnostics rather than contract parameters". They assume one homogeneous, independent vote probability for every seat. They are also not a clarity floor: "Neither number is a necessary clarity floor" (WP p. 9).
- **"≈ 0.06043" is a rounding.** The exact crossing is 0.0604304…, so at exactly γ = 0.06043 the error is 1.00018 × 10⁻⁶, a hair above the target. This changes nothing in practice, but it is worth knowing if you plug the printed value back in.
- **The ladder's last entry is nominal.** 1537 is in the FeeManager table, but on the N = 1543 path it can never be seated (0 validators remain). P2's statistical model also represents the 1537 request as an involve-all round of 1535 (P2 Definition D.1). The N = 1543 path is "an illustrative capacity path, not a protocol-wide appeal-count invariant" (WP p. 8).
- **Related folders in this kit, and how this one differs.**
  - [`formal-model`](../formal-model/) model-checks the state machine.
  - [`committee-capture`](../committee-capture/) models stake-weighted seat selection.
  - [`appeal-economics`](../appeal-economics/), [`appeal-window`](../appeal-window/) and [`consensus-timing`](../consensus-timing/) measure appeals and timing on chain.
  - [`replicate-od-security`](../replicate-od-security/) tests the independence assumption with live votes.
  - This folder only re-derives the printed closed-form figures. It measures nothing on chain.

## 8. Check your understanding

1. A task has μ = 0.55. Is it "clearer" than a task with μ = 0.40?
2. Why does the error exponent depend on γ² rather than γ?
3. Hoeffding says γ ≥ 0.0671 is enough at n = 1535. A task has γ = 0.062. Does it fail the 10⁻⁶ target?
4. Without the paper, compute the committee size after the third appeal jury.
5. How many fresh validators does a transaction consume if it goes through exactly four juries?
6. Why is the successor threshold 768 and not 772?
7. Every validator runs the same model and that model misreads a question, so μ = 0.1 when the true answer is *yes*. What does a 1535-seat committee do?
8. Halving γ from 0.1 to 0.05: roughly how much bigger must the committee be for the same Hoeffding bound?

<details><summary>Answers</summary>

1. No. Clarity is |μ − ½|: 0.05 against 0.10. The μ = 0.40 task is twice as clear, and its reference decision is *reject*.
2. Each vote's deviation from its mean is bounded, so the sum's spread grows like √n. The error exponent is (shift)²/(spread)², which is (nγ)²/n = nγ².
3. No. Hoeffding is only sufficient. The exact margin is 0.06043, and 0.062 is above it, so this task meets the target (`exact_majority_error(1535, 0.062)` in `derive.py` is about 5.4 × 10⁻⁷).
4. 23 → jury 25 → successor (23 − 1) + 25 = 47.
5. 5 + 7 + 13 + 25 + 49 = 99.
6. The pinned voting rule takes a strict majority of the *realized* committee (1535), not of the validator universe (1543): ⌊1535/2⌋ + 1 = 768.
7. It reliably returns *no*: it reproduces D∞ = 0 with error far below 10⁻⁶. The guarantee is reproducibility against the declared population, not truth. Shared errors are an independence problem, not a committee-size problem.
8. About 4×, because n scales with 1/γ².

</details>

## 9. Limitations

- This folder checks arithmetic against the papers' own models: homogeneous, independent votes and a fixed-column benchmark. It does not test whether deployed validators satisfy those assumptions.
- The A4 accounting follows the path the paper describes, in which each jury is followed by a normal successor built from survivors plus the jury. Paths with unsuccessful appeals (the minus-two sizing brake), leader timeouts and active-set snapshots are not modeled.
- The figures come from a dated draft (whitepaper v2 at research-repo commit `9ffae92`). A later revision could change them. Re-run both scripts against a new PDF's printed values.
- Tier B was limited to figures printed near the Appendix A numbers. Simulation-based figures (for example the 2.0% watcher result on WP p. 8) need Part 2's simulator and were not checked.

## Reproduce

```bash
pip install 'mpmath>=1.3' matplotlib     # derive.py only; verify.py needs nothing
python3 derive.py        # ~35 s: prints every check, writes results.json and figures/
python3 -I verify.py     # <1 s: independent certificates, exit code 0 if all pass
sha256sum -c MANIFEST.sha256
```

Tested with Python 3.13, mpmath 1.4.1 and matplotlib 3.11. The scripts make no network calls.

## Files

| file | what it is |
|---|---|
| `PREREGISTRATION.md`, `PREREGISTRATION.sha256` | figures and pass rule, committed before any code |
| `derive.py` | notebook-style teaching script (`# %%` cells) |
| `verify.py` | independent standard-library certificates |
| `results.json`, `verify_results.json`, `run_log.txt` | outputs of the two scripts |
| `figures/*.png` | the four charts |
| `MANIFEST.json`, `MANIFEST.sha256` | SHA-256 of every file above |

All figures were independently verified by two separate implementations.
