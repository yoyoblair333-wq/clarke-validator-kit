# Limitations: what the theorems assume versus Clarke

The calculator is exact for Part 4's models. Whether those models describe an appeal on Clarke is a separate question. This file lists every gap I know of. Page numbers are the printed pages of the Part 4 PDF.

## What the theorems assume

| Assumption | Where | What happens on a real network |
|---|---|---|
| The appellant is risk-neutral and knows its belief q | eq. (1) p.11; Definition C.1 p.12 | A risk-averse appellant needs a higher belief than the calculator shows. Beliefs are not calibrated by anything in the protocol. |
| One exclusive trigger, or N *identical* watchers | Theorem C.2 p.13; Definition D.1 p.14 | Real watchers differ in stake, cost and information. Theorem D.2's symmetric equilibrium is a reduced form. |
| Uniform random order among simultaneous appeals | Definition D.1 p.14; §F.1 p.18 | Clarke's sequencer, fee bids, reverts and timing decide who is first; the paper says these are "declared stress models, not sequencer facts" (p.18). |
| Independent liquid capital, lognormal median 100W, σ = 1 | Prop D.5 p.15; S1.2 p.21 | Illustrative only. No appellant capital distribution, credit market or delegation is modelled (§F.2 p.19). |
| A binary stop-or-re-evaluate decision on a fixed resolution | §4.2 p.7; §F.1 p.18 | Leader appeals, timeouts, regeneration, multi-category outcomes, idle-seat replacement and voided paths are outside the model (§F.4 p.20). |
| The success reward is a fixed multiple of the bond | Cor C.3 p.13; Prop D.5 p.15 | Matches GenLayer's documented rule for validator appeals. Leader-appeal bond handling "depends on the prior status and the result of the new round" (docs @264e880 `appeal-process.mdx` line 66) and is not modelled. |

## Clarke parameters the calculator does not know

These are inputs, not facts built into the tool. None was read from Clarke for this item.

- **The return multiple.** Part 4 reads the deployed rule as "returns 1.5B", net reward B/2 (§4.1 p.7; §F.2 p.19). GenLayer's docs at `264e880` say principal plus 1.5× profit, 2.5× in total (`appeal-process.mdx` line 64; `consensus-v06-migration.mdx` line 143; `network-keeper-roles.mdx` line 23), and the retired third deployment on chain 4221 paid 1.5× profit in 365 of 365 appeals (`research/appeal-economics`). Clarke's own payout has not been measured here. Backlog item 5 (whitepaper parameters checked on chain) would settle it.
- **The fee unit W and the induced-work funding f.** Both come from `getAppealCharge` at the moment of appeal (docs @264e880 `appeal-process.mdx` lines 39–44). The calculator treats f as fully spent; if part of it is refunded at finalization, your true break-even is lower than shown.
- **How many appeals a transaction allows.** Studionet allowed 2 and refused the 3rd with `CanNotAppeal` (2/2; `research/accepted-messages-appeals`), and the paper notes there is no stand-alone appeal counter in the archived contract (§F.4 p.20). The 8-rung ladder (table p.15) is the nominal sequence, not a promise that every rung is reachable on Clarke.
- **The appeal window.** Governance-managed and shortened after an unsuccessful validator appeal (docs @264e880 `appeal-process.mdx` line 70). Timing is not modelled.
- **The ladder itself.** Jury sizes 7, 13, …, 769 come from the paper's pinned artifacts (table p.15) and match the docs' "5, then 7, then 11" start (`appeal-process.mdx` line 35); the docs say these are protocol parameters that can change.
- **Who else is watching (N), their value v, the first-mover prize s and the submission cost g.** Entirely user-supplied. The "fill from section 1" button sets s = max(0, U − x) and v = max(0, x); this mapping is a convenience of this tool, not a result of the paper.
- **a and c in corrective credibility.** No labelled set of erroneous GenLayer verdicts exists yet, so neither factor is known (Prop E.7 p.17; §G p.20).

## Implementation limits

- Floating-point arithmetic in both implementations. They agree with each other within 1e-12 on 24,000 random inputs and with the exact oracle within 1e-9 relative on all 75 vectors; at Theorem D.2's boundaries (p within 1e-8 of 0 or 1) quantities near zero are good to about 1e-12 absolute, not relative.
- The normal CDF is computed by a series and a continued fraction written for this page (there is no maths library in a self-contained HTML file); it matches Python's `math.erfc` within 1e-12 relative on 2,000 random points in [−12, 12].
- The monotonicity of q* in x, V and ζ holds whenever q* ≥ 0. When private value alone already pays (q* < 0, the "always" band), a larger denominator moves q* toward 0 without leaving the band; the property test checks exactly that.
- No figure in Part 4 prints its values; the 25 figure points are the digitized reads used by `research/parts-2-4-companion`, compared at that study's tolerances (±0.015 and ±0.02).
