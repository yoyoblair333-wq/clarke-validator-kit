# Theory: what the finality guarantee says, what it assumes, and where it breaks

## 1. Setting

A transaction's consensus round ends with a proposal the majority accepted. Before that verdict becomes final, the contract computes an integer risk score s ∈ [0, 10⁶] from signals that exist before finality (§4). It then either **FINALIZES** the verdict on the fast path (s ≤ λ̂) or **ABSTAINS**: it returns UNKNOWN, extends the appeal window, or escalates. Let Y = 1 if the verdict is wrong against the truth. The quantity we want to control is the **selective risk**

  R(λ) = P(Y = 1 | s ≤ λ),

the error rate among verdicts that are finalized fast.

## 2. The calibration rule (Learn-then-Test, fixed sequence)

Given n calibration rounds (s_i, Y_i) with known truth (canaries) and a grid λ_1 < λ_2 < … < λ_G fixed in advance:

1. For g = 1, 2, …: let m_g = #{i : s_i ≤ λ_g} and k_g = Σ_{s_i ≤ λ_g} Y_i, and p_g = P(Binomial(m_g, α) ≤ k_g).
2. Stop at the first g with p_g > δ. Output λ̂ = λ_{g−1}, or "never finalize" if g = 1.

The p-value is computed exactly: p_g ≤ δ ⇔ 10⁶ · Σ_{i ≤ k} C(m, i) a^i (10⁶ − a)^{m−i} ≤ δ_ppm · (10⁶)^m with α = a / 10⁶. All quantities are integers (Python big integers), so every GenVM node gets the same bit.

**Theorem (Angelopoulos et al. 2021, Learn then Test; fixed-sequence form).** Suppose the calibration rounds and the new round are i.i.d. draws (exchangeability suffices for the version that conditions on m_g). Then

  P_calibration( R(λ̂) > α ) ≤ δ.

*Proof sketch.* For each g, H_g : R(λ_g) > α. Conditional on m_g, the k_g errors among the rounds with s ≤ λ_g are Binomial(m_g, R(λ_g)), so under H_g, P(p_g ≤ δ) ≤ δ: p_g is a valid p-value. Fixed-sequence testing in a pre-set order controls the family-wise error rate at δ without correction: the first true null in the order is rejected with probability ≤ δ, and every later rejection requires rejecting it first. λ̂ is the last rejected null, so R(λ̂) > α implies a true null was rejected. ∎

Remarks.
- The guarantee holds **for any score**, even a useless one. A bad score only lowers coverage. Control C1 tests this: the shuffled score never finalized anything.
- The guarantee is about the population risk at λ̂. The error rate on a finite test set adds binomial noise around R(λ̂). A single test half can exceed α while the guarantee holds.
- **Minimum calibration evidence.** At δ = 0.10 the fast path needs at least m rounds with score ≤ λ in calibration: α = 5%: 45 rounds with 0 errors, 77 with 1, 105 with 2. α = 10%: 22 / 38 / 52. α = 20%: 11 / 18 / 25. These are exact (`summary.json` → `X4`). They set the size of a contract's canary budget.
- **Fixed-sequence order matters.** Walking up from the strictest threshold stops at once if the strictest bucket holds too few calibration rounds, even if a looser threshold would pass. That happened in the time split (15 calibration rounds at λ = 0). It is a property of the pre-registered procedure, not a bug, and it is the price of using no multiplicity correction.

## 3. Assumptions, and how each one failed here

| Assumption | Why it matters | What the data showed |
|---|---|---|
| **Exchangeability at the unit of calibration** (rounds) | The binomial p-value treats calibration rounds as independent | Rounds cluster: re-runs of one item, one prediction-market question across runs, one dispute case across 8 manipulations. Under 500 random family-grouped splits, finalized error averaged 11.7% at α = 5% and 11.6% at α = 10% (H1b). At α = 20% the round-level rule held on average (16.1%). Calibrating on one round per family restores independence but leaves too few units (≈ 77 families per half) to finalize anything below α = 20% |
| **Calibration and deployment come from the same task mix** | R(λ) depends on the mix of difficulty | Task shift breaks it (H3): calibrating on judge-bias, multilingual and prediction-market rounds and deploying on legal-reading rounds gave 20.2% error among finalized verdicts (17 of 84) at a 5% target |
| **The score sees difficulty** | Otherwise coverage is low (the guarantee still holds) | Partly. Inside one task mix the score separates well (AUROC 0.96 on the time-split test half). Across all accepted rounds, 14 of the 68 wrong verdicts (21%) look safe on *every* signal: unanimous, substantive, first round, and every independent re-run gave the same wrong answer |

The last row is the deep point. The kit's earlier studies found that validator errors share one item-difficulty factor. That factor also makes **re-runs agree with each other on the wrong answer**. A signal built from agreement (votes or re-runs) therefore cannot see the hardest items: it reads them as easy. A difficulty estimator built only from agreement inherits the same blind spot as the committee it is meant to check.

## 4. The score (pre-registered weights, no fitting)

  v = ⌊10⁶ d / (a + d)⌋, r = ⌊10⁶ j / k⌋ (or 150,000 if k = 0)
  s = min(10⁶, 2v + r + 300,000·abstain + 200,000·appeal)

Here a counts agree seats including the leader, d counts disagree seats, k counts independent re-runs (other transactions on the same item or a paraphrase), j counts re-runs that answered differently, abstain marks UNKNOWN/INVALID proposals, and appeal marks a round after a rejected or appealed one. A learned alternative (ridge logistic on a fit fold, M2) was pre-registered as secondary. It did not do better.

## 5. Per-contract calibration (Mondrian) as the safe fallback

If each contract calibrates only on its own canaries, a contract without enough canaries never gets a fast path. Every verdict then goes the slow way. Under the task-shift split this variant finalized **0 of 118** verdicts and so made **0** fast-path errors, where the pooled rule made 17. The guarantee then holds per contract, under exchangeability within that contract. The cost is that every new contract must pay for ≥ 45 canaries (α = 5%) before it can finalize fast.

## 6. What would make the guarantee hold

1. **Cluster-aware calibration.** Use a family (item) as the unit, or a bound that accounts for within-family correlation. This needs more families than these studies have.
2. **Shift-aware weights.** Weighted conformal / SCoRE-style weights when the task mix of live traffic is known. This needs a model of the shift.
3. **Signals outside agreement.** These include evidence coverage (did the fetch succeed; did the contract see the source text) and adversarial or perturbation probes that change the surface of an item while keeping its answer. They are not in the receipts these studies saved, so they are untested here.
