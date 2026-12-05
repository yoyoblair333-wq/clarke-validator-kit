# Should I appeal? A plain-language guide for GenLayer appellants

<!-- no-claim -->
This guide turns the results of *Multi-Agent Appeal Games in Aggregate Disambiguation Systems* (Part 4 of GenLayerLabs Research's series, August 2026) into decisions an appellant can make. Every statement names the theorem and page it rests on (printed page numbers of the Part 4 PDF, sha256 `68f7f4da…f78a`), or a pinned docs commit or measurement. The calculator next to this file (`index.html`, or `calc.py` on the command line) computes every number below.

<!-- no-claim -->
Symbols: q = how sure you are the appeal will be judged successful; B = the bond; ζ = the profit per unit of bond if you win; f = the induced-work funding you pay with the bond; m0 = your other costs; K = the cash you can lock up.

## 1. The short answer

Appeal only if you are surer than the break-even belief, and only if you can post the whole charge. For a risk-neutral appellant with no other costs, the break-even belief is 1/(1 + ζ): the bond B cancels out (Cor C.3 p.13; §F.2 p.19).

- If a win pays back **1.5× the bond** (the reading in Part 4: profit ζ = ½), break-even is **2/3, about 66.7%** (Cor C.3 p.13; §4.1 p.7).
- If a win pays back **2.5× the bond** (GenLayer's docs at `genlayer-docs@264e880`, `appeal-process.mdx` line 64: principal plus 1.5× profit), break-even is **40%**. The retired third deployment paid exactly this profit in 365 of 365 appeals (`research/appeal-economics`).
- The two sources disagree, so the calculator shows both and never picks one silently (Part 4 §F.2 p.19 vs docs @264e880).

## 2. Who should appeal

You should appeal when your expected gain is positive. Part 4's appellant payoff is U = q·R − (1 − q)·B + x − m: win the reward R with probability q, lose the bond otherwise, plus any value x the re-check has for you, minus your costs m (eq. (1) p.11). Solving U = 0 gives the break-even belief; with a cost that grows with the bond (λ per unit) it is q* = (1 + λ + (m0 − x)/B)/(1 + ζ) (Prop D.5 eq. (4) p.15).

- **Costs raise the bar.** Gas, monitoring and effort m push break-even to 2/3 + 2m/(3B) under the 1.5× reading (Cor C.3 p.13; §4.1 p.7). The bar is highest for small bonds, where a fixed cost is large relative to B (eq. (4) p.15).
- **Locked capital raises the bar.** If tying up the bond costs you a fraction λ of it, break-even rises to (1 + λ)/(1 + ζ) (Prop D.5 eq. (4) p.15).
- **A personal stake lowers the bar.** If the re-check is worth x to you whatever happens, break-even falls by x/((1 + ζ)B) (eq. (4) p.15). A large enough stake makes appealing worthwhile at any belief, which is exactly why private incentives and the network's interest can diverge (Prop B.1 p.11; §3.1 p.4).
- **The funding counts as a cost.** GenLayer's appeal charge is "at least bond + funding", and the funding is consumed by the work it schedules rather than multiplied as profit (docs @264e880, `appeal-process.mdx` lines 39–44 and 64). The calculator adds it to your costs. This is our reading of the docs; Part 4's model has the bond only (Prop D.5 p.15).
- **Value only if the verdict flips.** If you gain V only when the outcome changes, the calculator uses x = q·V in eq. (1) p.11, which gives q* = (B(1 + λ) + m0 + f − x)/(B(1 + ζ) + V). This substitution is ours, not a Part 4 result (eq. (1) p.11).

## 3. Can you afford it, and how bonds grow

Being right is not enough: you must post the bond before the appeal resolves, so you can appeal only if your cash K is at least B (Prop D.5 p.15). With the docs' charge you need B + f (docs @264e880 `appeal-process.mdx` line 44).

- Validator-appeal juries grow 7, 13, 25, 49, 97, 193, 385, 769, and the bond is n′W, so the last bond locks about 109.9 times the first (table p.15; Fig. 2 p.6; §3.2 p.4).
- The break-even belief does not change from rung to rung, because both the downside and the upside scale with the bond (§3.2 p.4; §F.2 p.19). What changes is who can still afford to appeal (Prop D.5 p.15).
- The share of potential appellants able to post the bond can only fall as the bond grows, and it is only an upper bound on whether anyone appeals (Prop D.5 eq. (5) p.15). The calculator shows this under the paper's illustrative lognormal capital (median 100W, σ = 1), which the paper says is not a capital audit (S1.2 p.21; Fig. 2 p.6).
- On studionet a transaction accepted at most 2 appeals; the 3rd was refused with `CanNotAppeal` in 2 of 2 tries (`research/accepted-messages-appeals`). So you may not get a later rung at all, whatever the table says (§F.4 p.20).

## 4. When: you are not the only one watching

Only the first valid appeal buys the next round, so several watchers face a race and a free-rider problem at once (§4.2 p.7; Definition D.1 p.14).

- In the paper's entry game with N identical watchers, nobody submits if the cost of submitting g is at least v + s (the shared value v plus the first-mover prize s); everybody submits if g ≤ s/N; in between each submits with a probability p that solves one equation (Theorem D.2 p.14).
- In that middle range two failures happen together: with probability (1 − p)^N nobody appeals, and on average N·p − (1 − (1 − p)^N) submissions are wasted (Theorem D.2 p.14). With N = 10, v = 1, s = 0.3 and g = 0.4, each submits with probability 14.75%, nobody appeals 20.28% of the time and 0.678 submissions are wasted (Fig. 1 p.5; S1.1 p.21).
- When everyone submits, exactly N − 1 submissions are redundant: nine of ten in the paper's example (Theorem D.2 p.14; §3.1 p.4).
- A bigger first-mover prize can turn into a fee war instead of more reliable appeals: in the all-pay limit the racers spend the whole prize, s/N each (Prop D.3 p.14). The paper calls this a stress test, not a gas estimate (§D.2 p.15).
- The calculator also reports two numbers derived from the same equilibrium: the chance that at least one other watcher submits, 1 − (1 − p)^(N−1), and the chance you are first if you submit, (1 − (1 − p)^N)/(N·p) (proof of Theorem D.2 p.14).
- Uniform ordering is the paper's simplification; real sequencing, fee bids and reverts must be measured before trusting the numbers (§4.2 p.7; §F.1 p.18).

## 5. Risks

- **You can lose the whole bond.** A failed appeal costs its appellant at least the posted bond on every covered path (Mechanism Invariant F.1 p.19). GenLayer's docs say a failed validator appeal's bond goes to the majority-aligned validators of that appeal round (docs @264e880 `appeal-process.mdx` line 65).
- **"Successful" is not "corrected".** The protocol pays on a comparison of outcome categories, not on whether the final answer is right (eq. (1) note p.11; Remark B.2 p.12). The bonds prove the work is paid for, not that the appeal policy is optimal (Prop F.4 p.19), and they do not prove that a protocol-successful appeal corrects an error (§F.3 p.19).
- **Corrections need two things.** The share of wrong verdicts eventually corrected is χ = a·c: a is the share that gets an appeal at all, c the share of those that the next panel corrects; 1 − χ = (1 − a) + a(1 − c) splits the misses into "nobody appealed" and "appealed but not corrected" (Prop E.7 p.17; Definition E.6 p.17). With a = 60% and c = 75%, only 45% of errors are corrected; 40% are lost for want of an appeal and 15% despite one (Prop E.7 p.17).
- **Your incentive and the network's can differ.** No fixed bond and reward makes private and social decisions agree for every kind of transaction when the stakes vary independently (Prop B.1 p.11). A big private stake can make you appeal a socially minor case, and no stake can leave an important error unappealed (§3.1 p.4).
- **The model is risk-neutral.** If losing the bond would hurt you more than its face value, your real break-even is higher than the calculator's (eq. (1) p.11; §5 p.8).

## 6. Worked examples (the calculator's pre-registered vectors)

All numbers to 4 significant figures, computed independently before the calculator existed (`vectors/vectors.json`, IDs in brackets; Cor C.3 p.13, Prop D.5 p.15, Theorem D.2 p.14, Prop E.7 p.17).

| # | Situation | Break-even | Expected value | Verdict |
|---|---|---|---|---|
| W01 | 80% sure, bond 100, win pays 1.5× (Part 4), cash 500 | 0.6667 | +20.00 | appeal |
| W02 | 50% sure, bond 100, win pays 2.5× (docs), cash 500 | 0.4000 | +25.00 | appeal |
| W03 | 70% sure, bond 100, 1.5×, costs 10 | 0.7333 | −5.000 | don't |
| W04 | 55% sure, bond 100, 2.5×, funding 30, cash 120 | 0.5200 | +7.500 | worth it, but 130 needed |
| W05 | 45% sure, bond 100, 1.5×, re-check worth 40 to you | 0.4000 | +7.500 | appeal |
| W06 | 70% sure, bond 100, 1.5×, locking the bond costs 10% | 0.7333 | −5.000 | don't |
| W07 | 30% sure, bond 100, 2.5×, funding 30, 200 if the verdict flips | 0.2889 | +5.000 | appeal |

| # | Situation | Result |
|---|---|---|
| W08 | 10 watchers, v = 1, s = 0.3, g = 0.4 (Fig. 1 p.5) | each submits 14.75%; nobody 20.28%; someone else 76.22%; you first if you submit 54.05%; 0.6777 wasted |
| W09 | 3 watchers, v = 50, s = 20, g = 30 | each submits 41.44%; nobody 20.08%; someone else 65.71%; you first 64.28%; 0.4441 wasted |
| W10 | bond 200W, 5 potential appellants, lognormal capital (Fig. 2 p.6) | 75.32% chance at least one can post it |
| W11 | 60% of errors appealed, 75% of those corrected | 45% corrected; 40% lost unappealed; 15% lost despite appeal |

## 7. What GenLayer could do with this

- **Choose the reward on purpose.** The reward that makes a private appellant appeal exactly when the network wants it is R = ((1 − q*)·B + m)/q* for a target threshold q* (Theorem C.2 eq. (3) p.13). Today's 2.5× docs rule corresponds to q* = 40% and Part 4's 1.5× reading to 2/3 (Theorem C.2 p.13; Cor C.3 p.13). Either is only right if the network's own break-even is that number for the transactions concerned (Cor C.3 p.13).
- **Price the cost of a wrong threshold.** Under a uniform belief, using t instead of q* costs κ/2·(t − q*)² per cell, so if the network's true break-even were 40% but appellants used 2/3, the loss would be κ/2 × 0.0711 ≈ 0.0356κ (Prop C.4 p.13; vector E17).
- **Measure both correction channels.** Report the share of errors appealed and the share of appeals that correct, not raw appeal counts (Prop E.7 p.17; §4.3 p.8).
- **Consider exclusive appeal slots.** A lottery that gives one eligible watcher an exclusive slot, with fallbacks after timeouts, removes the race and reduces each slot holder's choice to Theorem C.2's single decision; the paper offers this as a design candidate, not a description of the protocol (Corollary D.4 p.15).
