# Burden flip: does reversing a contract's default expose verdicts that are unanimous but wrong?

> **Note for reviewers.** This is a pre-registered experiment, not a vulnerability report. Claims, estimators and pass rules were fixed in [`data/prereg.json`](data/prereg.json) (written `2026-12-05T01:39:43Z`) before the first studionet transaction (`01:40:54Z`). It sent **94 studionet transactions** from a throw-away key, against a pre-registered cap of 98. **Three of the six pre-registered claims did not pass.** They are reported as they came out. If you see an error or want wording changed, open an issue or message me on Telegram (@yoyofx333) and I will correct it the same day.

**The problem.** Kit study [difficulty-aware-finality](../difficulty-aware-finality/) (DAF) found that 14 of the network's 68 wrong accepted verdicts look safe on every agreement signal: the vote was unanimous, it was the first round, and every independent re-run gave the *same wrong answer*. Votes and re-runs cannot see these errors. [jury-vs-single](../jury-vs-single/) traced most legal-reading errors to a single shared sentence in the prompt: "if the text does not establish that the answer is yes, answer no."

**The motivating fact (checked here, offline).** **61 of DAF's 68 wrong accepted verdicts (89.7%) are the contract's own fallback answer.** 26 are legal "no" answers on gold-"yes" items, the default the prompt prescribes (12 from jury-vs-single, 14 from replicate-od-security). 35 are prediction-market "UNKNOWN" answers. **Caveat:** 21 of those 35 are correct or defensible abstentions, not confident errors. In 8, the expected verdict was UNKNOWN, and the upstream rule scored every abstention as wrong. In 15, the evidence fetch failed (2 rounds are in both groups). The confidently wrong fallback answers are therefore the 26 legal "no"s plus at most 14 market UNKNOWNs.

**The experiment.** The same 88-item LegalBench contract was asked the same questions with the default reversed: "if the text does not establish that the answer is **no**, answer **yes**." The question is whether a verdict that changes when the burden flips is a per-item warning that votes and re-runs miss. A contract, **FlipGate**, uses that warning on chain: it finalizes a verdict only if the verdict survives the flip.

**What the data say.** The flip strongly separates the frozen blindspot items from matched right items. **10 of 17 blindspot items flipped, against 1 of 34 right items (difference 55.9 points, 95% CI 30.1 to 75.6; one-sided Fisher p = 1.4×10⁻⁵).** The plain re-run noise floor was 0 of 10. It is not enough to make a safe fast path. **Only 5 of DAF's 14 safe-looking wrong verdicts flipped (4 of 9 items).** On the legal rounds, "finalize only if stable under flip" gave **14.7% error at 75.1% coverage** (bootstrap CIs 6.6–23.7% and 59.5–87.0%). That is better than DAF's 20.2% at 71.2%, but nearly three times the 5% target. The neutral three-way prompt (yes / no / undetermined, with no default) moved the blindspot items at least as often (12 of 17) and rarely used "undetermined" (1 of 17). **The prescribed default is what does the damage. Reversing it is one way to remove it, not a special detector.** On chain, FlipGate matched the offline computation exactly: 51 of 51 per-transaction decisions and 162 of 162 batch decisions, including a repeat.

Date: 5 December 2026 (UTC). Author: 3books / ForeignRiches Capital, Clarke validator operator. Network: GenLayer studionet (chain 61999). Contract: [`contracts/burden_flip.py`](contracts/burden_flip.py), deployed at [`0x2A41bEEe909bF7606589b746469D8bD4cE1e9b1E`](https://explorer-studio.genlayer.com/address/0x2A41bEEe909bF7606589b746469D8bD4cE1e9b1E), passes `genvm-lint` ([`data/genvm_lint.txt`](data/genvm_lint.txt)). Every number is in [`data/summary.json`](data/summary.json). [`verify.py`](verify.py) re-derives them from the raw receipts (**20 of 20 checks agree**, [`data/verify_report.json`](data/verify_report.json)). Prior art: [`data/prior_art.md`](data/prior_art.md). One command: `python3 reproduce.py`.

## Shared asset: blindspot-set v1 (frozen, write-once)

[`data/blindspot_v1.json`](data/blindspot_v1.json), SHA-256 `faab73849d1ee09d2bd55780f4bd1cd4f1f54636b34f7a7068d03c8d0c29944c` ([`data/blindspot_v1.sha256`](data/blindspot_v1.sha256)). It was frozen before the pre-registration and never edited afterwards. [`scripts/freeze_blindspot.py`](scripts/freeze_blindspot.py) refuses to overwrite it, and `--check` re-derives it byte for byte.

- **W (17 items):** every distinct jury-vs-single / replicate-od-security item with at least one wrong accepted round in DAF's `rounds.csv`. 15 have gold "yes". The reference label is the item's wrong accepted label: "no" for 14 items, "invalid" for 2, "yes" for 1.
- **R (34 items):** 2 right items per W item (items with no wrong accepted round), matched on type and gold label. Ranking: `int(SHA-256("blindspot-v1|R|" + w_id + "|" + candidate_id), 16)`, lowest first. Slots are filled round-robin over W in sorted id order. Tier 1 (same type and gold) is tried before tier 2 (same gold) and tier 3 (same type), and each right item is used once. Realised: 29 tier-1 pairs, 4 tier-2 and 1 tier-3. Only 29 right gold-"yes" items exist, so one gold-"yes" W item received a gold-"no" partner.
- Each entry carries a text pointer (file, line, line SHA-256, and SHA-256 of question + text), the gold label, the reference label and every saved round.

## Claims table (pre-registered)

| # | Claim | Pre-set pass rule | Observed | n | Verdict |
|---|---|---|---|---|---|
| C1 | Flip rate W − R | ≥ 30 points and one-sided Fisher p < 0.01 | 58.8% vs 2.9%: **+55.9 pts** [30.1, 75.6], p = 1.4×10⁻⁵ | 17 / 34 items | **met** |
| C2 | Flip rate on right items | ≤ 20% | **2.9%** (1/34) [0.5, 14.9] | 34 | **met** |
| C3 | DAF's 14 safe-looking-but-wrong verdicts | ≥ 9 of 14 flip | **5 of 14** rounds (4 of 9 items) | 14 rounds | **not met** |
| C4 | FlipGate on legal rounds | finalized error ≤ 5% and coverage ≥ 60% | coverage **75.1%** [59.5, 87.0], error **14.7%** [6.6, 23.7]; DAF M1: 20.2% at 71.2% | 118 rounds (81 observed, post-stratified) | **not met** |
| C5 | Gold-"yes" blindspot items | ≥ 80% flip | **60%** (9/15) [36, 80] | 15 | **not met** |
| C6 | On chain = offline | 100% identical | **51/51** per-transaction decisions, **162/162** batch decisions (2 transactions) | 53 transactions | **met** |

Machine-readable: [`data/claims.csv`](data/claims.csv); full outputs: [`data/results.json`](data/results.json). Brackets are Wilson 95% intervals for rates, the Newcombe interval for the difference, and a 4,000-sample stratified item bootstrap for C4.

## Key numbers, each computed two ways

The producer is [`bflip/`](bflip/). The verifier is [`verify.py`](verify.py). It imports nothing from `bflip/`, reads the raw receipts in [`data/live/`](data/live/), and matches each transaction to its item by the question and text in its own calldata (not by the run log). It uses scipy for Fisher and Mann–Whitney.

| What | Value | `summary.json` field | Second way |
|---|---:|---|---|
| Wrong accepted verdicts / fallback answers among them | 68 / 61 | `motivating_fact.*` | verifier recount: same |
| Judge transactions decided (of 91 planned) | 91 (90 agree, 1 disagree) | `live.*` | verifier, from receipts: 91 |
| Flipped W / R | 10 / 1 | `C1.W_k`, `C1.R_k` | same |
| Fisher one-sided p | 1.41×10⁻⁵ | `C1.fisher_p` | scipy: identical to 1e-9 |
| Safe-looking wrong rounds / flipped | 14 / 5 | `C3.*` | own re-run computation: same |
| FlipGate coverage / finalized error (post-stratified) | 75.1% / 14.7% | `C4.coverage`, `C4.error_finalized` | own estimator: identical |
| Noise floor (default-no re-run moved) | 0 / 10 | `controls.noise_moved` | same |
| AUROC on the sampled legal rounds: M1 / gain from the flip flag | 0.426 / +0.143 | `controls.auroc_M1`, `controls.auroc_gain` | scipy Mann–Whitney: identical |
| Neutral arm: W moved / "undetermined" | 12 / 1 | `controls.neutral_W_*` | same |
| On-chain decisions identical | 51/51, 162/162 | `C6.*` | verifier, re-reading the gate calldata and returned bits: same |

## Controls

| Control | Result | Reading |
|---|---|---|
| **Noise floor** (10 R items re-run with the original default-no prompt) | 0 of 10 moved (CI 0–27.8%) | On right items, plain re-runs and the flip both leave the verdict in place (flip: 1 of the same 10). |
| **Permutation null** for the AUROC gain over DAF's M1 score (2,000 item-level permutations) | M1 0.426 → 0.570 with the flip flag; gain +0.143, **p = 0.039** | The gain is above chance at 5% but not at the 1% level. On this case-enriched sample M1 itself ranks below chance, because the blindspot rounds were chosen as the ones agreement missed. |
| **Neutral three-way arm** (yes / no / undetermined, no default) on 17 W + 13 R | W: 12/17 moved (11 to the opposite answer, 1 "undetermined"), 11/17 right against gold (flip arm 10/17). Paired with the flip arm: 0 items moved only by the flip, 2 only by neutral (McNemar p = 0.5). R: 2/13 moved (1 "undetermined", 1 no consensus) | Removing the default-no rule is what moves the verdicts. A permission to abstain is almost never used. The flip is not better than the neutral prompt, and the neutral prompt does not tilt right gold-"no" items toward "yes". |

**Sensitivities (pre-registered).** Without the 2 W items whose reference label is "invalid" (any yes/no answer counts as a flip for them): 8/15 against 1/34, +50.4 points, p = 1.1×10⁻⁴. Excluding no-consensus verdicts changes nothing in the flip arm, which had none. C3 per distinct item: 4 of 9.

## Results in plain language

1. **The default is the bug, and the motivating fact holds.** About nine in ten wrong accepted verdicts are the contract's fallback. On legal items that is a "no" on a gold-"yes" item, exactly as the prompt instructs. On market items it is mostly an honest "UNKNOWN", 21 of 35 of which are correct or defensible abstentions.
2. **The flip separates blindspot items from right items, but the comparison is easier than it looks.** 29 of the 34 matched right items have gold "yes", and a yes-default can hardly move a right "yes". Among right gold-"no" items, which the yes-default *can* push the wrong way, 1 of 5 flipped. C4's stratified estimate gives these items their population weight (42 right gold-"no" items, 5 observed).
3. **It does not reach the errors that agreement cannot see.** Of DAF's 14 safe-looking wrong verdicts, 9 stayed "no" even with "answer yes unless the text says no". On those 5 items (9 rounds) the models read the text as actually establishing "no". One example is a twelve-month term "from the date hereof" (`clause-8b3c7409`), which they did not count as an expiry date. Another is `merger-2ea9cb67`, whose text says "actual (and not the constructive or imputed) knowledge" while its gold label says constructive. jury-vs-single already flagged that label as contested. These are disagreements with the gold label's legal reading, not default effects, and no change of default exposes them.
4. **As a fast-path gate it improves on agreement but stays far from safe.** FlipGate finalized 13 of the 30 wrong legal rounds. Error among finalized verdicts went from DAF's 20.2% to 14.7% at similar coverage. On chain it costs one extra judgement per verdict.
5. **What a contract author should do.** Do not write a hidden answer into the prompt. The neutral prompt was as accurate on the blindspot items (11 of 17 right) as the flipped one, without a yes-tilt. Where a default is needed, the flip-and-compare gate is a cheap, verifiable warning light, and on chain it gave exactly the offline decisions.

## How it works

```
 item (question, text) ──► BurdenFlip.judge(q, t, mode, prior) ──► "<label>|<decision>"
   mode "no"      JuryJudge prompt, byte-identical (test)            label: strict_eq consensus over validators
   mode "yes"     same prompt, burden reversed                       decision = FlipGate(prior, label):
   mode "neutral" yes / no / undetermined, no default                  "finalize" iff prior in {yes,no} and label == prior

 pinned table "FLIPGATE v1\n<prior> <flip_label>\n…" + SHA-256 ──► gate_batch ──► {"n", "finalized", "bits"}   (no model call)
```

## Method

1. **Inputs** ([`data/inputs/`](data/inputs/), byte copies with SHA-256 in `SOURCES.json`): DAF's 365 gold-labelled rounds, the 88 jury-vs-single items, the JuryJudge contract (to test byte identity of the prompt), prediction-market fetch outcomes and peer-prediction gold labels (for the motivating-fact caveat).
2. **Arms** (one transaction per item per arm, in a SHA-256-shuffled order). Baseline: the saved default-no receipts (no new transactions). Flip: all 51 W + R items. Neutral: 17 W items plus 13 R items chosen by hash. Noise: 10 R items chosen by hash, run with the default-no prompt.
3. **Verdict and flip.** The verdict is the decided transaction's agreed label. A transaction without majority agreement counts as `no_consensus`, which is a flip in the primary analysis. An item flips if its verdict differs from its reference label.
4. **C4 estimator.** All 118 accepted legal rounds (DAF's study-split test set), post-stratified by item stratum. W (all 17 observed) and right gold-"yes" items (all 29 observed) have weight 1. Right gold-"no" items (5 of 42 observed) have weight 8.4. A 4,000-sample bootstrap resamples items within strata (seed 20261205).
5. **Live** ([`bflip/live.py`](bflip/live.py)). One throw-away key under role `burdenflip`, written only under an exclusive lock on `keys.json.lock` and never printed. Every request was spaced at least 2.6 s apart (fewer than 25 per minute) and carried a custom UA header. The run is resumable, records each transaction hash before waiting, and never re-sends a decided step. It was interrupted once by a host restart and resumed without a duplicate send. 94 transactions in total: 1 deploy, 91 judgements, 2 gate batches. Raw receipts and the run log are in [`data/live/`](data/live/).

## Limitations and the strongest counter-argument

**Strongest counter-argument:** "A yes-default flips 'no' answers to 'yes'. Your blindspot items are mostly gold-'yes' items answered 'no', and your right items are mostly gold-'yes' items answered 'yes'. C1 measures the prompt's yes-tilt, not wrongness."

**Answer:** Partly true. That is why C1 passing is not the headline. Three results address it. (a) Among right gold-"no" items, where a yes-tilt would show, 1 of 5 flipped, and C4 weights that stratum to its population of 42. Even so, the gate stayed at 14.7% error. (b) The neutral prompt has no yes-tilt, and it moved the same blindspot items (12 of 17; no item moved under the flip but not under neutral) while moving 2 of 13 right items. (c) The most important errors, DAF's safe-looking 14, mostly did **not** flip (9 of 14 held). The flip is a real but partial signal, and its main lesson is about the default itself.

Other limits:

- **Small samples.** 17 W items and 34 R items; the C3 rounds share 9 items. Only 5 right gold-"no" items were observed, so the C4 interval is wide.
- **One run per item per arm.** Run-to-run noise on W items under the flipped prompt was not measured. 11 of 17 W items already had mixed default-no labels across saved runs, against 3 of 34 R items, so part of the W–R gap may be general instability rather than an effect of the default. The noise-floor control was run on R items only, as pre-registered.
- **Selection.** W is defined by past errors on the same items, so it is enriched for hard items by construction. The AUROC control runs on this case-enriched sample (M1 = 0.43 there, against 0.79 on all of DAF's verdicts).
- **Gold labels.** Expert legal readings can be argued. jury-vs-single flagged one contested MAUD label, and several safe-looking errors rest on a broad reading.
- **Market items held out.** UNKNOWN versus forced choice on prediction markets was analysed offline only (the motivating-fact caveat), not run live.
- **Network.** Studionet only (20 validators, 12 model families). No Bradbury, Clarke or mainnet behaviour, and no fee claim.

## Verified vs not verified

**Verified:**
- Every headline number, two ways ([`verify.py`](verify.py), 20 of 20 checks, from raw receipts).
- The default-no prompt is byte-identical to JuryJudge's, and the flipped prompt differs only in the rule sentence (pytest, 41 tests including GenVM direct mode).
- On-chain FlipGate: 51/51 per-transaction decisions and 162/162 batch decisions, with an identical repeat.
- The blindspot set re-derives byte for byte. The pre-registration predates the first transaction (test).
- `genvm-lint` passes. Leak scan: 0 hits against every key in `keys.json` ([`data/leak_scan.json`](data/leak_scan.json)). SHA-256 of every file is in [`MANIFEST.json`](MANIFEST.json).

**Not verified:**
- A safe (≤ 5% error) fast path from the flip (C4 failed).
- That the flip exposes agreement-invisible errors in general (C3 failed: 5 of 14).
- Flip-arm run-to-run stability on W items; other default wordings; non-legal tasks; adversarial callers who choose the default.
- Bradbury, Clarke, mainnet, or any fee effect.

## Reproduce

```bash
python3 reproduce.py              # offline: check blindspot -> analyze -> summary -> lint -> pytest -> verify -> leak scan -> MANIFEST
python3 reproduce.py --snapshot   # first re-copy inputs from the sibling kit studies
python3 reproduce.py --live       # resume/re-send studionet transactions (needs /tmp/glv/bin/python; <= 98 tx; decided steps never re-sent)
```

## Data attribution

Items are from LegalBench (CUAD, ContractNLI, MAUD and LegalBench rule tasks; CC BY 4.0), as licence-checked in [jury-vs-single](../jury-vs-single/). Gold-labelled rounds come from [difficulty-aware-finality](../difficulty-aware-finality/) and the studies it cites. No sibling study was modified.
