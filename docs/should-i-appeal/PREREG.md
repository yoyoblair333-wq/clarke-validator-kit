# Pre-registration: "Should I appeal?" guide and calculator

Committed on 5 December 2026, **before any calculator code exists**. This commit holds only this file, the independent oracle (`vectors/oracle.py`) and the vectors it printed (`vectors/vectors.json`). Everything later is tested against these vectors unchanged. Any change to a vector after this commit is a deviation and will be listed in the README with its reason.

## Sources (pinned)

- **Part 4:** J. M. Lago, A. Castellana, E. Nemše, *Multi-Agent Appeal Games in Aggregate Disambiguation Systems*, GenLayerLabs Research, August 2026. PDF sha256 `68f7f4dae2e666da50624006ad4f77c003bae4c18a95c1a5706f7a4ac554f78a` (same file as `research/parts-2-4-companion` and `research/claims-ledger`). Page numbers are the printed page numbers of that PDF.
- **Theorem IDs** follow `research/claims-ledger/ledger.json` (`P4:Corollary:C.3`, `P4:Theorem:D.2`, …).
- **GenLayer docs** at `genlayer-docs@264e880` for the return multiple and the appeal charge:
  - `pages/understand-genlayer-protocol/core-concepts/optimistic-democracy/appeal-process.mdx` lines 39–44 (charge = bond + induced-work funding) and line 64 (principal + 1.5× profit = 2.5× total; funding is consumed, not multiplied);
  - `pages/developers/consensus-v06-migration.mdx` line 143 and `pages/validators/network-keeper-roles.mdx` line 23 (same 2.5×).
- **Measured appeal facts** reused, not re-measured: `research/appeal-economics` (profit 1.5× bond in 365/365 d3 appeals on chain 4221) and `research/accepted-messages-appeals` (studionet: at most 2 appeals per transaction, the 3rd refused with `CanNotAppeal` in 2/2).

## What the calculator computes (fixed now)

One model, the risk-neutral appellant of Part 4 eq. (1) p.11, with Proposition D.5's cost structure p.15:

U(q) = q·ζB − (1 − q)·B + x + q·V − m0 − λB − f

| Symbol | Meaning (plain words) | Part 4 |
|---|---|---|
| q | your probability that the appeal is *classified as successful* | q_i, eq. (1) p.11 |
| B | the bond you lose if it fails | B, eq. (1) |
| ζ | net reward per unit bond on success (R = ζB) | ζ, Prop D.5 p.15 |
| m0 | fixed costs (gas, monitoring, effort) | m_i0, Prop D.5 |
| λ | cost of locking capital, per unit bond | λ_i, Prop D.5 |
| x | value to you of the re-check, whatever its result | x_i, eq. (1) |
| f | induced-work funding you pay with the bond (docs@264e880) | **not in Part 4**: entered as a cost, like m0 |
| V | value to you only if the verdict is overturned | **not in Part 4**: our substitution x = q·V into eq. (1) |

Outputs, each tied to its source:

1. **Break-even belief** q* = (B(1+λ) + m0 + f − x) / (B(1+ζ) + V). With f = V = 0 this is eq. (4), Prop D.5 p.15; with λ = x = 0, ζ = ½ it is Cor C.3 p.13 / §4.1 p.7: 2/3 + 2m/(3B).
2. **Expected value** U(q) as above (eq. (1) p.11). Appeal is *worthwhile* iff U > 0 (strict, eq. (4)).
3. **Affordable** iff capital K ≥ B + f (Prop D.5 p.15 says K ≥ B; + f is the docs' charge). Verdict "appeal" iff affordable and worthwhile.
4. **Ladder:** validator-appeal juries 7, 13, 25, 49, 97, 193, 385, 769 and bond n′W (table p.15); the highest rung with n′W + f ≤ K.
5. **Others appealing** (Theorem D.2 p.14): regime, equilibrium p_N, P(no appeal) = (1−p)^N, expected redundant submissions N·p − (1 − (1−p)^N), plus P(at least one of the other N−1 submits) = 1 − (1−p)^(N−1) and P(you are first | you submit) = (1 − (1−p)^N)/(N·p).
6. **Capital availability** (Prop D.5 eq. (5) p.15 under S1.2's lognormal, p.21): A_N(B) = 1 − Φ(ln(B/median)/σ)^N.
7. **All-pay stress limit** (Prop D.3 p.14): mean bid s/N, total s.
8. **Corrective credibility** (Prop E.7 p.17): χ = a·c, 1 − χ = (1 − a) + a(1 − c); from counts â = A/E, ĉ = C/A, χ̂ = C/E.
9. **For protocol designers:** Theorem C.2 eq. (3) p.13 calibrated reward R = ((1−q*)B + m)/q*, and Prop C.4 p.13 uniform-belief regret κ/2·(t − q*)².

The return multiple is a visible input with two presets: ζ = 0.5 ("1.5× returned", Part 4 §F.2 p.19) and ζ = 1.5 ("2.5× returned", docs@264e880 and the d3 measurement). The calculator never picks one silently.

## Vectors (75, in `vectors/vectors.json`)

| Kind | n | Pass rule |
|---|---|---|
| `paper_exact`: numbers printed in Part 4 (2/3; 2/3 + 2m/(3B); B cancels; ladder 7…769; 109.9 and 110; full entry at g = s/N = 0.03 with 9 redundant; no entry at g = v+s = 1.3; A = 0.5 at the median; s/N; C/E) | 14 | every printed digit; computed values within 1e-9 relative |
| `paper_figure`: Fig 1 right (14 points) and Fig 2 right (11 points) | 25 | within 1e-9 relative of the oracle **and** within the figure-read tolerance used by `research/parts-2-4-companion` (±0.015 Fig 1, ±0.02 Fig 2) of the digitized read |
| `worked`: 11 worked examples for the guide | 11 | 4 significant figures (and 1e-9 relative), booleans equal |
| `edge`: boundaries, ties, tiny/huge bonds, K = B, q* < 0 and > 1, rung affordability, Thm C.2 at both readings | 17 | 1e-9 relative or 1e-12 absolute; strings/booleans equal |
| `error`: inputs outside the hypotheses | 8 | both implementations refuse with the same error code |

The oracle is independent of the calculator: exact fractions for the closed forms; for Theorem D.2 the *definition* of the submit-minus-wait advantage (Binomial enumeration, 60-digit Decimal, 300 bisection steps) rather than the closed form; `math.erfc` for Φ (the calculator must carry its own Φ, because the HTML has no library).

## Success criteria (all must hold)

- S1. Python CLI passes 75/75 vectors.
- S2. The HTML page's own JavaScript, run under node by `verify.py`, passes 75/75 vectors, and agrees with the Python CLI on 2,000 seeded random inputs per function within 1e-12 relative (1e-12 absolute near zero), with identical regimes, booleans, rungs and error codes.
- S3. Property tests pass: q* nondecreasing in m0, λ, f; nonincreasing in x, V, ζ; q* independent of B when m0 = x = f = V = 0; sign U = sign(q − q*); Theorem C.2's identity U = (B+R)(q − q*); D_N strictly decreasing in p and equal to the enumeration; p_N nonincreasing in g; P(no appeal) > 0 and redundant > 0 in the interior; redundant = N−1 at full entry; A_N in [0,1], nonincreasing in B, nondecreasing in N; Prop E.7's three identities; affordable rung nondecreasing in K.
- S4. Negative controls: each of at least 8 deliberately wrong variants (e.g. 1.5× used as the net reward when 0.5 is meant, P(no appeal) with N−1, ladder n+1, A without the complement, χ = a + c − ac, capital check without the funding, strict K > B, regime boundaries swapped) fails at least one vector.
- S5. The HTML loads nothing external (no `http(s)://` in `src`/`href`/`import`/`fetch`) and the whole verification runs offline in under 1 s per implementation call batch.
- S6. Every factual sentence in `GUIDE.md` that states a result carries a Part 4 ID and page, or a docs/measurement pin.
- S7. `MANIFEST.sha256` matches every file.

If S1–S7 hold the item is done. A failure is reported as a failure, not fixed by editing vectors.
