# Theory: decorrelated consensus

Notation. A transaction is an item t. Seat i on item t is wrong with indicator X_it ∈ {0,1}. e_i = E[X_it]. The pairwise **error correlation** is φ_ij = corr(X_it, X_jt). A committee S of size n accepts a wrong result when more than n/2 of its seats are wrong.

## 1. Security target as a function of measured correlation

**Exchangeable model.** Given the item, seats err independently with a common probability p_t, and p_t ~ Beta(α, β) across items with mean e and intra-class correlation

  ρ = 1/(α + β + 1),  α = e(1−ρ)/ρ,  β = (1−e)(1−ρ)/ρ.

For any a, b ≥ 0 the mixed moment is rational in α, β:

  M(a, b) = E[p^a (1−p)^b] = ∏_{i<a}(α+i) · ∏_{j<b}(β+j) / ∏_{t<a+b}(α+β+t).                (1)

**One round.** P_0(n) = Σ_{w > n/2} C(n,w) M(w, n−w).                                          (2)

**Appeal ladder** (what `core.p_wrong_final` computes). Every wrong accepted result is appealed; appeal j seats n_j = n_0 + 2j fresh validators who share the item's p and fail to overturn when at least half of them are wrong. Because rounds are conditionally independent given p,

  P_k = E[ P(W_0 > n_0/2 | p) · ∏_{j=1..k} P(W_j ≥ n_j/2 | p) ],                              (3)

a polynomial in p and 1−p of degree Σ n_j, so (1) evaluates it **exactly** as a fraction. This is how the contract does it.

**Floor.** For ρ = 0, P_k → 0 geometrically. For ρ > 0, every factor in (3) tends to 1 for p > 1/2, so

  lim_{k→∞} P_k = L_∞(e, ρ) > 0, and lim_{n→∞} P_0(n) = P(p > 1/2) = I_{1/2}(β, α).         (4)

**Sizing rule.** k*(ε) = min{k ≤ K : P_k ≤ ε}, and k* = −1 ("unreachable") when P_K > ε. The second outcome is the important one: at the correlation measured on studionet no number of N+2 appeals reaches 1% (section 4 of the README).

**Overturn probability and the bond.** q_k = 1 − P_k / P_{k−1} is the chance that appeal k overturns a still-wrong result. A correlation-aware appeal bond that keeps an honest appellant facing a wrong result at break-even is B_k ≤ q_k · R_k (R_k = reward on success). At e = 0.282, independence gives q_1 = 1 − 0.0145/0.1397 ≈ 0.90 (`H11.independent_p_wrong_final`); the measured correlation gives q_1 ≈ 0.13 (`H11.stock_p_wrong_final`: 1 − 0.2369/0.2732). Pricing bonds as if q were 0.90 overcharges nobody but silently overstates the security that appeals buy.

**Posterior given the vote split.** With a seats backing the proposal (leader included) and d rejecting it,

  P(proposal wrong | a, d) = M(a, d) / (M(a, d) + M(d, a)).                                   (5)

At the measured (e, ρ) = (0.282, 0.651), a unanimous 5-0 round is still wrong with probability 0.206; under independence it would be 0.0094. A 3-2 round is wrong with probability 0.474.

**Effective number of judges.** Kish: N_eff = n / (1 + (n−1) φ̄_S), φ̄_S = mean pairwise φ in S. N_eff ≤ 1/φ̄_S for every n (the ceiling of Hossain et al.).

## 2. The gold-free ledger

For binary answers, "a and b answered differently" ⇔ "exactly one of a, b is wrong", so

  D_ab = P(answers differ) = e_a + e_b − 2 P11_ab.                                             (6)

D_ab needs no gold label: it is counted from ordinary receipts. The marginals e_a come from **blind canaries** (transactions with a known answer that a validator cannot tell apart from normal traffic; kit study `independent-execution`). Then P11 = (e_a + e_b − D_ab)/2 (clipped to the Fréchet bounds) and φ_ab follows. Both are shrunk: e_a toward the pooled canary rate with 5 pseudo-seats, φ_ab toward the n-weighted mean φ with 10 pseudo-pairs. The identity (6) is asserted on every one of the 1,837 co-seated pairs in the data (`estimate.ledger`).

Bias: (6) is exact; the estimator is consistent if canaries are drawn from the same item distribution as normal traffic and are blind. If canaries are easier than real traffic, e_a is underestimated and φ is biased; the direction depends on the D_ab level.

## 3. Correlation-repulsive sortition that keeps stake fairness exactly

Let π_i ∈ [0,1], Σ π_i = n, be the inclusion probabilities the protocol wants (proportional to stake, √stake, or anything else, capped at 1). The **local pivotal method** repeats: pick an undecided unit i uniformly (hash-derived), pair it with the undecided unit j that has the **highest** estimated φ_ij, and update

  if π_i + π_j < 1: (π_i, π_j) ← (0, π_i+π_j) w.p. π_j/(π_i+π_j), else (π_i+π_j, 0);
  else:             (π_i, π_j) ← (1, π_i+π_j−1) w.p. (1−π_j)/(2−π_i−π_j), else (π_i+π_j−1, 1).

**Theorem 1 (exact marginals).** For every partner rule and every correlation matrix, P(i ∈ S) = π_i.
*Proof.* Each update leaves E[π_i'] = π_i and E[π_j'] = π_j (direct substitution; for the second branch the numerator is S(S−b) + (S−a)(a+b−S) = a(2S−a−b)). The vector π is a bounded martingale that ends in {0,1}^m with Σ = n after at most m−1 steps, so E[1{i∈S}] = π_i. ∎ The integer version (ppm, every draw = SHA-256(seed‖step‖tag) mod total) keeps the same identity exactly in integer units; `tests/test_core.py` enumerates every branch for small pools and checks equality as fractions.

Consequences. (i) Stake fairness does not depend on the correlation estimates; mis-measured or manipulated φ cannot change anyone's expected seat share. (ii) A validator gains nothing in **seat share** by faking diversity; it can only change **whom** it sits with.

**Lemma 2 (repulsion).** If i and j are pivoted together while π_i + π_j ≤ 1, they are never both selected afterwards. Pairing the most-correlated undecided partner therefore pushes correlated validators apart; it does not guarantee a lower E[φ̄_S] in general (later steps can re-pair), which is why the gain is measured rather than claimed.

**Unpredictability and grinding.** The committee is a deterministic function of the seed. With a beacon seed (e.g. the hash-only beacon of kit study `pq-committee-vrf`), nobody can predict it before the beacon. An adversary who can try g seeds gets P_capture(g) = 1 − (1 − P_capture)^g; any reduction in P_capture is therefore a multiplicative increase in grinding cost. Randomness is SHA-256 only: Grover's algorithm halves the preimage exponent (to 128 bits), which does not help an attacker choose among g valid seeds.

## 4. When can selection help at all?

Write X_it = 1{a_i G_t + b_i H_{f(i),t} + c_i ε_it > τ_i} (shared difficulty G, family factor H, idiosyncratic ε). Any committee drawn from the pool carries the shared component G; selection can only lower the family component. So the gain is bounded by the share of correlation that is **heterogeneous across pairs**. If φ is (nearly) constant across pairs, every committee of size n has the same φ̄_S and the same P_0(n), and decorrelated sortition reduces to ordinary sortition (H5, H6 curve). That is the honest prediction for studionet, where kit data already showed cross-family and same-family error correlation are about equal (0.52 vs 0.54).

Clones are the opposite extreme: φ ≈ 1 within the clone group and ordinary φ outside it. That is where repulsion has its largest effect (H8).
