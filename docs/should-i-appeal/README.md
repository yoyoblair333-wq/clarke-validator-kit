# Should I appeal? A guide and offline calculator for GenLayer appellants

**In plain English.** Appealing a GenLayer verdict pays off only if you are surer than a break-even belief, and only if you can post the whole charge. Part 4 of GenLayerLabs Research's series gives that break-even in closed form: **1/(1 + ζ)**, where ζ is the profit per unit of bond if you win, raised by your costs and lowered by your own stake. The bond size cancels out, so the bar is the same at every rung of the appeal ladder; what changes is who can still afford the bond, which grows 110-fold from the first rung to the eighth. **The number most appellants need is 40% if a win pays 2.5× the bond, as GenLayer's docs say, and 66.7% if it pays 1.5×, as Part 4 reads the rule.** The two sources disagree, so this calculator shows both. It also tells you how likely it is that somebody else appeals first, that nobody appeals, or that several people waste money racing (Theorem D.2), and why an appeal the protocol counts as "successful" is not the same as a corrected error (Proposition E.7).

Date: 5 December 2026. Source: Part 4, *Multi-Agent Appeal Games in Aggregate Disambiguation Systems* (Lago, Castellana, Nemše, August 2026; PDF sha256 `68f7f4da…f78a`), theorem IDs as in [`../../research/claims-ledger`](../../research/claims-ledger). Pre-registered in [`PREREG.md`](PREREG.md) at commit `b0ebac7`, together with 75 test vectors, **before any calculator code was written**. Independently verified.

## Open it

- **Browser:** open [`index.html`](index.html). One file, no network access (a Content-Security-Policy forbids it), works offline.
- **Command line** (Python 3, standard library only):

```
python3 calc.py report --q 0.55 --B 100 --zeta 1.5 --f 30 --K 500 --N 3 --W 2
python3 calc.py decide --q 0.8 --B 100 --zeta 0.5 --K 500
python3 calc.py entry --N 10 --v 1 --s 0.3 --g 0.4
python3 calc.py availability --B 200 --N 5
python3 calc.py credibility --a 0.6 --c 0.75
```

- **Guide:** [`GUIDE.md`](GUIDE.md): who should appeal, when, expected value, bond sizing, risks, 11 worked examples. Every paragraph cites a Part 4 theorem and page, a docs line at `genlayer-docs@264e880`, or a measurement in this repository.

## What it computes

| Question | Output | Part 4 |
|---|---|---|
| Is it worth it to me? | break-even belief, expected value, verdict | eq. (1) p.11; Prop D.5 eq. (4) p.15; Cor C.3 p.13 |
| Can I post it? | cash needed (bond + funding), highest affordable rung | Prop D.5 p.15; ladder table p.15 |
| Will someone else appeal? | equilibrium submission probability, P(nobody appeals), P(someone else does), P(you are first), wasted submissions | Theorem D.2 p.14 |
| Can anyone afford this bond? | A_N(B) under the paper's illustrative capital law | Prop D.5 eq. (5) p.15; S1.2 p.21 |
| Is "successful" the same as "corrected"? | χ = a·c and its two failure parts | Prop E.7 p.17 |
| For protocol designers | the reward that implements a chosen threshold; the cost of a wrong threshold | Theorem C.2 p.13; Prop C.4 p.13 |

The return multiple is an input with both presets visible: 1.5× (Part 4 §F.2 p.19) and 2.5× (docs @264e880 `appeal-process.mdx` line 64, and 365/365 appeals on the retired third deployment in [`../../research/appeal-economics`](../../research/appeal-economics)).

## Results

`python3 verify.py` (standard library + `node`) runs everything below and writes [`verify_results.json`](verify_results.json).

| Check | Result |
|---|---|
| S1. Python CLI vs the 75 pre-registered vectors | **75/75** |
| S2. The page's own JavaScript under node vs the same vectors | **75/75** |
| S2. JavaScript vs Python on 24,000 seeded random inputs (12 functions × 2,000, incl. 2,151 invalid inputs) | **0 disagreements** (tolerance 1e-12) |
| Part 4 printed numbers (2/3; 2/3 + 2m/(3B); B cancels; 7…769; "about 109.9"; "roughly 110"; full entry at s/N = 0.03 with 9 redundant; no entry at v+s = 1.3; A = 0.5 at the median; s/N; C/E) | **14/14 exact** |
| Part 4 figure points (Fig. 1 right: 14; Fig. 2 right: 11) | **25/25** within the digitized-read tolerance; exact to 1e-9 against the independent oracle |
| 11 worked examples to 4 significant figures | **11/11** |
| Edge cases (boundaries, ties, K = B, q* < 0 and > 1, tiny and huge bonds) and invalid inputs (same error code in both) | **17/17** and **8/8** |
| S3. Property tests (monotonicity, B cancels, Theorem C.2 identity, D_N = enumeration and decreasing, regimes, volunteer limit, all-pay mean, A_N bounds and monotonicity, Prop E.7 identities, normal CDF vs `math.erfc`) | **17/17 pass** |
| S4. Negative controls (12 deliberately wrong calculators, e.g. 1.5× read as net profit, P(no appeal) with N−1, ladder n+1, χ = a + c − ac, capital check without the funding, K > B instead of K ≥ B) | **12/12 caught** |
| S5. Offline: no external URL, `fetch`, import or stylesheet link in the page; speed | **pass**; 75 vectors in 0.001 s (Python), about 0.1 s (node, including start-up) |
| S6. Guide citations: every claim paragraph cites; every theorem named exists in the claims ledger on the cited page | **pass** (32 claim paragraphs, 35 theorem mentions, 0 mismatches) |
| S7. `MANIFEST.sha256` | **pass** |

## How GenLayer could adopt it

1. **Docs page.** Add a short "Should I appeal?" section to `appeal-process.mdx` with the break-even rule 1/(1 + ζ), the cost-adjusted form, and the reminder that the bond grows while the bar does not. Sections 1–3 of [`GUIDE.md`](GUIDE.md) are written to drop in.
2. **Embed in the explorer or Studio.** The calculator's core is one dependency-free script (`SIA.run(fn, input)`, about 145 lines between the `CALC-CORE` markers in `index.html`). Next to an Appeal button it can be prefilled with the bond and funding from `getAppealCharge`, so a user sees their break-even before signing.
3. **SDK helper.** A `break_even_belief(charge, return_multiple)` helper in genlayer-py/genlayer-js is a two-line port of `threshold` in [`calc.py`](calc.py); the vectors in [`vectors/vectors.json`](vectors/vectors.json) are ready-made conformance tests.
4. **Settle the multiple.** Part 4 (§F.2 p.19) and the docs disagree by a factor that moves the break-even from 66.7% to 40%. One of them should be corrected; the calculator's preset can then be fixed.

## Files

| File | What it is |
|---|---|
| [`PREREG.md`](PREREG.md) | Pre-registration: model, outputs, vectors, success criteria (commit `b0ebac7`) |
| [`vectors/oracle.py`](vectors/oracle.py), [`vectors/vectors.json`](vectors/vectors.json) | Independent oracle (exact fractions; Binomial enumeration in 60-digit Decimal; `math.erfc`) and its 75 vectors |
| [`calc.py`](calc.py) | Python library and CLI (stdlib only) |
| [`index.html`](index.html) | Offline calculator; its core is the same functions in JavaScript |
| [`GUIDE.md`](GUIDE.md) | Plain-language guide, every statement cited |
| [`LIMITATIONS.md`](LIMITATIONS.md) | What the theorems assume versus Clarke; unknown parameters |
| [`tests/`](tests) | Vector test, property tests, negative controls, shared checker |
| [`verify.py`](verify.py), [`verify_results.json`](verify_results.json) | One-command verification and its output |
| [`MANIFEST.sha256`](MANIFEST.sha256) | sha256 of every file above except `verify_results.json` (it records timings) |

## Deviations from the pre-registration

- **One property was stated too broadly.** PREREG S3 says q* is "nonincreasing in x, V, ζ". For x it always is. For V and ζ it holds whenever q* ≥ 0; when private value alone already pays (q* < 0), a larger denominator moves q* toward 0 without leaving the "always appeal" band. The test checks exactly that; no vector changed.
- No vector, tolerance or success criterion was changed after `b0ebac7`.

## Limitations (short)

The theorems assume a risk-neutral appellant who knows its belief, identical rival watchers, uniform ordering and independent capital. Clarke's return multiple, fee unit, funding, appeal window and appeal cap were not read from Clarke for this item; on studionet a transaction accepted at most 2 appeals ([`../../research/accepted-messages-appeals`](../../research/accepted-messages-appeals)). Details in [`LIMITATIONS.md`](LIMITATIONS.md).
