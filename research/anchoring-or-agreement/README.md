# Anchoring or agreement? Why GenLayer validators disagree less with a same-family leader

> **Note for reviewers.** This is an offline analysis of studionet receipts that other kit studies had already saved. It sends **no transactions**: the pre-registered live top-up (C3) was gated on the offline result and on its own power, and neither gate opened. Validators are named only by model family. Hypotheses, thresholds and a power analysis were fixed in [`data/prereg.json`](data/prereg.json) before any odds ratio was split by mode; what had already been seen is listed there and below. **Two of the pre-registered hypotheses failed, including the main one, and they are reported as they came out.** If the team sees an error or would like any wording changed, I will correct it the same day: open an issue or message me on Telegram (@yoyofx333).

**The question.** [receipts-atlas](../receipts-atlas/) found that a validator disagrees less often with a leader that runs its own model family (odds ratio 0.39). There are two explanations, and they call for different fixes. **(a) Anchoring:** a validator whose model *reads* the leader's output defers to text that sounds like its own. The fix would be to compare in code, blind. **(b) Shared outputs:** same-family models produce the same answer, right or wrong. The fix would be decorrelated seating ([decorrelated-consensus](../decorrelated-consensus/)). GenLayer's equivalence modes separate the two. Under `strict_eq` or a code comparison, no model ever reads the leader's output. Under `prompt_comparative` and `prompt_non_comparative`, the validator's model does.

**The answer.** The affinity is present where no model reads the leader's output. It is not stronger where a model does.

- **Blind modes:** validators disagreed with a same-family leader in 25 of 318 votes (7.9%), against 610 of 3,218 (19.0%) for other leaders. OR **0.26** (95% CI 0.16 to 0.43), Holm p = 1.5×10⁻⁸, over 1,276 transactions.
- **Comparative mode:** 9 of 45 (20.0%) against 49 of 310 (15.8%), OR 1.11 (0.41 to 3.02).
- **Interaction:** the pre-registered anchoring test needed OR_blind / OR_comparative ≥ 1.5. Observed **0.24** (0.08 to 0.72), p = 0.011, the opposite direction.

Most of the atlas effect comes from blind-mode transactions: 313 of its 474 informative same-family votes. Anchoring cannot produce affinity there. On gold-labelled blind seats, same-family validators agree more often with the leader both when it is right (+9.5 points, 2.4 to 12.1) and when it is wrong (+13.7 points, −6.4 to 23.1, only 21 seats). That is the signature of shared outputs, with shared errors as one part of it.

**What this does not show:** that anchoring is absent. The comparative cell had 21% power. In the by-design subset, where the same inputs ran under every mode, the ratio is 0.55 (0.11 to 2.90), so a modest anchoring increment cannot be ruled out there.

Date: 5 December 2026 (UTC). Author: 3books / ForeignRiches Capital, Clarke validator operator. Network: GenLayer studionet (chain 61999), receipts from 2026-12-04. Portal type: Research & Analysis. Inputs: the kit at commit `92f0506`, read from git objects ([`data/inputs/SOURCES.json`](data/inputs/SOURCES.json)). Code: [`anchor/`](anchor/). Independent verifier: [`verify.py`](verify.py), **84 of 84 checks agree** ([`data/verify_report.json`](data/verify_report.json)), including a re-read of the raw receipts. Pre-registration: `2026-12-05T00:44:05Z`, with one wording-only amendment at `00:49:28Z`, recorded in the file. Prior art: [`data/prior_art.md`](data/prior_art.md). No contract, so `genvm-lint` does not apply. One command: `python3 reproduce.py`.

## Claims table (pre-registered)

| # | Claim | Pre-set pass rule | Observed | n | Verdict |
|---|---|---|---|---|---|
| C1 | Same-family affinity where the validator's model **sees** the leader's output (comparative) | OR < 1 and Holm p < 0.05 | OR **1.11** [0.41, 3.02], Holm p 1.00 | 45 / 310 votes, 16 strata, 131 tx | **not met** (power 21%, see below) |
| B1 | Same-family affinity where **no model** sees the leader's output (blind) | OR < 1 and Holm p < 0.05 | OR **0.26** [0.16, 0.43], Holm p 1.5×10⁻⁸ | 318 / 3,218 votes, 75 strata, 1,276 tx | **met** |
| C2 | Anchoring adds: OR_blind / OR_comparative | ≥ 1.5 and p < 0.05 | **0.24** [0.08, 0.72], p 0.011 (opposite direction) | as above | **not met** |
| C2s | Secondary: OR_blind / OR_sighted (comparative + non-comparative) | ≥ 1.5 and p < 0.05 | 0.29 [0.11, 0.77], p 0.013 | 82 / 602 sighted votes | not met |
| C3 | Live: comparative mode agrees ≥ 10 points more with **wrong** same-family leaders than blind mode (≤ 100 tx) | run only if (a) offline inconclusive and (b) power ≥ 0.8 within 100 tx | (a) no: C2's upper bound 0.72 < 1.5. (b) power **0.015**: 3.2 informative votes expected per 100 tx | 0 tx sent | **not run (gate)** |
| K1 | Control: leader-family flag shuffled within each stratum, 10,000 times | null median in [0.9, 1.1] | null median **0.998** (95% of shuffles 0.68 to 1.44); observed 0.264; no shuffle reached it (p = 0.0001) | blind | met |
| K2 | Placebo: the leader returns a supplied text, so its family cannot shape the output | 95% CI includes 1 | OR 1.39 [0.40, 4.83] | 61 / 560 votes, 3 strata, 87 tx | met (weak: 3 strata) |
| K3 | Control: deterministic transactions (no model call) | 95% CI includes 1 | OR 1.07 [0.23, 5.09] | 51 / 538 votes, 218 tx | met |

Machine-readable: [`data/claims.csv`](data/claims.csv). Every number: [`data/results.json`](data/results.json), headline subset in [`data/summary.json`](data/summary.json).

## Key numbers, each computed two ways

The producer is [`anchor/`](anchor/), in plain Python. The verifier is [`verify.py`](verify.py), which imports nothing from `anchor/`:

- It reads the study logs and the raw receipts straight from git at the pinned commit.
- It labels modes with its own code.
- It recomputes every odds ratio, interval and p-value with `statsmodels`' `StratifiedTable`, and the Holm step with `multipletests`.
- It re-runs the shuffle control with NumPy and a different seed.

| Quantity | Producer | Verifier | Data |
|---|---|---|---|
| Atlas effect reproduced before the mode split (contract × family) | OR 0.388 [0.275, 0.549] | same | 474 informative same-family votes |
| ...of which from blind / comparative / non-comparative / placebo / scripted / unclassified transactions | 313 / 45 / 37 / 61 / 11 / 7 | | `summary.json` `informative_same_family_seats_by_mode` |
| Blind: disagree with same-family / other leader | 25 of 318 (7.9%) / 610 of 3,218 (19.0%) | same counts | |
| Blind OR (contract × mode × family) | **0.26** [0.16, 0.43]; transaction-cluster bootstrap [0.14, 0.40] | 0.26 [0.16, 0.43] | |
| Comparative: same-family / other | 9 of 45 (20.0%) / 49 of 310 (15.8%) | same counts | |
| Comparative OR | **1.11** [0.41, 3.02]; bootstrap [0.26, 4.01] | same | |
| Non-comparative: same-family / other; OR | 2 of 37 / 27 of 292; 0.56 [0.11, 2.83] | same | |
| Ratio OR_blind / OR_comparative (C2) | **0.24** [0.08, 0.72], p = 0.011 | same | |
| By-design subset (same inputs under every mode; item × mode × family strata): blind / comparative / non-comparative | 0.25 [0.10, 0.65] / 0.46 [0.12, 1.80] / 0.61 [0.10, 3.82] | **recomputed from the raw receipts**: identical counts and ORs | eq-benchmark `data/tx/*.json`, greybox-league `transactions.jsonl.gz` |
| ...ratio blind / comparative in that subset | 0.55 [0.11, 2.90], p = 0.48 | | |
| Blind, model-calling tasks only | 0.21 [0.13, 0.37] | | |
| Blind, leaving out each study in turn | 0.18 to 0.34 | | 16 studies |
| Gold-labelled blind votes, **wrong** leader: agree with same-family / other | 19 of 21 (90.5%) / 155 of 202 (76.7%); +13.7 points [−6.4, 23.1] | same counts | decorrelated-consensus `seats_gold.csv` |
| Gold-labelled blind votes, **right** leader | 53 of 53 (100%) / 553 of 611 (90.5%); +9.5 points [2.4, 12.1] | same counts | |

Brackets are 95% intervals: Robins-Breslow-Greenland for odds ratios, Newcombe for differences of shares. "Bootstrap" resamples whole transactions 1,000 times (seeded); it allows for the correlation among the rounds and votes of one transaction.

## Power analysis (done first, and the reason the verdict is worded as it is)

[`anchor/power.py`](anchor/power.py) uses only the design: how many same-family and other votes each stratum holds, and each stratum's pooled disagree rate. It simulates disagree votes under chosen odds ratios and applies the pre-registered tests 2,000 times each ([`data/power.json`](data/power.json), hashed into the pre-registration).

| Cell | Informative strata / same-family votes | Power at OR 0.39, Holm α (α = 0.05) |
|---|---|---|
| Comparative | 16 / 45 | **9%** (21%) |
| Non-comparative | 15 / 37 | 0.2% (1.5%) |
| Blind | 75 / 313 | **97%** (99%) |

For C2, with blind OR 0.39 and comparative 0.26 (anchoring adds half again), power is 1.6%. With blind OR 1.0 and comparative 0.39 (anchoring is the whole effect), power is 26%. So the data could show affinity in blind mode, and they did. They could not reliably show a moderate anchoring increment. B1 was added next to C1 and C2 for this reason. C3's gate (b) asked whether 100 live transactions would help. It used the gold-labelled greybox league: 3.2 informative votes are expected per 100 transactions (a wrong leader and a same-family voter at once), so power for a 10-point difference is 1.5%. Sending them would not have answered the question.

## In plain language

A GenLayer transaction is judged by a leader, which proposes an answer, and four validators, which vote on it. The contract chooses how they vote:

- **Exact comparison:** each validator runs the job itself and its code checks whether its answer equals the leader's. Its AI model never reads the leader's text.
- **Comparative:** each validator runs the job and then asks its own AI whether the two answers mean the same thing.
- **Non-comparative:** each validator asks its own AI only whether the leader's answer is acceptable.

If validators went easy on leaders that "sound like them", the effect would appear only where their AI reads the leader's text. It appears instead in exact comparison, the one place where no AI reads anything, and it is strongest there. The simplest explanation: the same model, given the same prompt, usually writes the same bytes. [consensus-noise-floor](../consensus-noise-floor/) measured this as 480 of 481 pairs on short answers. A leader from your family has usually already written your answer. An AI judge that accepts paraphrases removes part of the advantage a same-family leader has under exact matching, which fits the weaker effect seen in comparative mode.

## How this differs from existing work

| Work | What it does | Overlap / difference |
|---|---|---|
| "Who Judges Matters" ([arXiv 2609.17857](https://arxiv.org/abs/2609.17857)) | 4 open-weight families judge each other pairwise, 9,312 judgements; same-family lift 3.4 to 8.4 points; judge-side likelihood attenuates it by 61% ("descriptive attenuation rather than causal mediation") | **Partial, concept only.** The judges always read the texts, so no blind condition exists. Familiarity and shared correctness are not separated; its limitations call for an experiment that varies familiarity at fixed quality. **Delta:** this study uses GenLayer's equivalence modes as the blind vs sighted contrast, on live consensus votes across 12 families. It finds the family effect without any model reading the text, and no increment when one does. Details: [`data/prior_art.md`](data/prior_art.md) |
| [receipts-atlas](../receipts-atlas/) | Found the effect (OR 0.39) and ruled out leader-draw bias and task mix within contract | **Source of the effect and the seat table**, reproduced here (0.388). It did not split by equivalence mode. Its open question, "why same-family leaders draw less dissent", is the one answered here |
| [decorrelated-consensus](../decorrelated-consensus/) | Correlation-repulsive seating; found studionet errors share one item-difficulty factor and that seating did not reduce wrong verdicts | Its gold seat table is re-used (X2). This study adds a family-specific excess on top of the shared factor, in agreement more than in errors |
| [consensus-noise-floor](../consensus-noise-floor/) | Same model, same short prompt: identical bytes 480 of 481 times | Supplies the mechanism for shared outputs under exact comparison. It did not relate votes to the leader's family |
| [equivalence-benchmark](../equivalence-benchmark/), [greybox-league](../greybox-league/) | The same inputs run under every equivalence mode | Used as the by-design cross-check (X1): mode assigned by design, item held fixed |
| [comparator-greyboxing](../comparator-greyboxing/) | The leader returns a supplied text; crafted outputs vs LLM comparators | Used as the placebo (K2): the leader's family cannot shape the output |

## Method

**Seats.** These are the atlas's seats with the atlas's rules: validator seats only (not the leader's own check), votes `agree` or `disagree` only, each seat's configured model family, and the leader of the same round. There are 5,103 votes.

**Modes** ([`anchor/modes.py`](anchor/modes.py), [`data/modes.csv.gz`](data/modes.csv.gz), hashed into the pre-registration). Each transaction is labelled, in this order:

1. The equivalence benchmark's own per-transaction log (principle assigned by design).
2. The greybox league's per-defence configuration (`strict_eq`, `verdict_rerun` and `leader_recheck` are blind; `prompt_comparative` and `non_comparative` are sighted).
3. The comparator study's log (placebo).
4. The fee study's per-call log. Its `disagree` methods vote by rule and are excluded as scripted.
5. For every other study, a scan of its contract source at the pinned commit for `gl.eq_principle.prompt_comparative(` / `prompt_non_comparative(` calls ([`data/inputs/source_scan.json`](data/inputs/source_scan.json)), plus a reading of each validator function, summarised per study in `STUDY_RULES`. In each blind study, the validator re-runs the task and compares fields in code.

Gas-simulator scenarios vote by `os.urandom` and are excluded. Transactions whose mode no log records stay `unclassified` and are excluded: 7 informative votes.

**Test.** Same-family exposure, disagree outcome, Mantel-Haenszel odds ratio stratified by contract × mode × validator family. That is the atlas's contract × family stratum, split by mode. The test is Cochran-Mantel-Haenszel with continuity correction, and Holm runs over the three modes. The interaction is the ratio of the two odds ratios, with a z test on the log scale. The by-design cross-check uses item × mode × family strata, so the same text is compared with itself.

**Controls.** K1 permutes the same-family flag within each stratum, 10,000 times. K2 is the controlled-leader placebo. K3 uses deterministic transactions (web, chain or arithmetic reads; no model call).

## What this means

1. **Blind comparison in code would not remove the affinity.** It is strongest under exact comparison (OR 0.26), where no model reads the leader's output.
2. **The mechanism is shared outputs.** A same-family leader has usually produced the validator's own answer. The excess agreement shows up when the leader is right (+9.5 points) and, less precisely, when it is wrong (+13.7 points, 21 seats). For safety, only the wrong-leader part matters, and it is the part with the least data.
3. **Seating is the right lever, but its pay-off is unproven.** Family-diverse seating targets this mechanism. On today's studionet, decorrelated-consensus found no fewer wrong verdicts, because errors there share one difficulty factor across families. What would settle it is a larger gold-labelled set with wrong leaders. Section "Limitations" says how large.

## Limitations and strongest counter-argument

**The case a skeptical reviewer would make.** "Mode is not randomised across your pool. The blind transactions are different contracts and tasks, many of them exact matches on labels or text, where same-model byte identity is strongest. Your comparative data are essentially one benchmark. The ratio may measure task, not whether the model reads the leader's output. Also, comparative judges are lenient, which leaves little room for any family effect. And power for C1 was 21%."

**Answer, with the data.**

1. *Task vs mode.* The by-design subset holds the input text fixed (item × mode × family strata). Every mode ran on the same benchmark items there. The direction holds (blind 0.25, comparative 0.46), but the ratio's interval is wide (0.55, 0.11 to 2.90), so **a modest anchoring increment cannot be excluded on matched items**. The primary C2 interval (upper bound 0.72) excludes the pre-registered 1.5 increment only under contract strata. With item strata, the comparative point estimate moves from 1.11 to 0.46. That sensitivity is real and is reported, not resolved.
2. *Leniency ceiling.* Comparative validators disagreed in 16% of votes with other leaders, not near zero. Their raw disagree share with same-family leaders was *higher* (20.0%).
3. *What is established regardless.* Anchoring is **not necessary** for the affinity. It appears at OR 0.26 where no model reads anything (B1, 97% power, all 10,000 shuffles above it, every leave-one-study-out estimate between 0.18 and 0.34). The live top-up would not have changed this. Its power gate failed on its own (1.5%), so the C3 decision did not depend on the contested interval.

**Other limitations.**

- **What was seen before pre-registration** (listed in `prereg.json`): the atlas's pooled OR and, during the data inventory, one per-contract table of same-family and disagree counts with all modes pooled, before any mode label existed. The power analysis read per-stratum pooled disagree rates. The pre-registration was amended once, at 00:49:28Z, to reword one note; no definition, threshold or hash changed.
- **One day, one network.** All receipts are studionet, 2026-12-04. Studio's validators and its LLM router are not Bradbury's.
- **Mode labels for 13 studies rest on reading their validator code.** The source scan supports this, and the reasons are in `modes.py`. A hand-written validator that passed the leader's text to a model would be mislabelled. None was found.
- **Cancelled (idle) and timed-out seats carry no vote** and are excluded. Early quorum cancels slower seats more often ([receipts-atlas](../receipts-atlas/)), so the votes kept are not a random sample of opinions.
- **Votes within one transaction are correlated.** The bootstrap intervals allow for this and are slightly wider. The blind interval excludes 1 either way.
- **The placebo (K2) is weak.** Almost every vote in the comparator study was a correct rejection, which leaves 3 informative strata.
- **Gold-labelled wrong-leader cells are small** (21 same-family blind votes; 1 in the comparative league cell), so the shared-*error* part of "shared outputs" is estimated imprecisely.
- **Family means the configured model.** Same-family pairs often share a gateway too. As in the atlas, model and route cannot be fully separated.

## Verified vs not verified

| Statement | Status | How |
|---|---|---|
| Mode labels of all by-design transactions match the study logs | **Verified** | `verify.py`, own parser, logs read from git |
| By-mode counts, odds ratios, CIs and p-values in the by-design subset | **Verified from raw receipts** | `verify.py` rebuilds every seat from eq-benchmark `data/tx/*.json` and greybox-league `transactions.jsonl.gz`; counts and ORs identical |
| Full-pool counts, ORs, CIs, p, Holm, C1/B1/C2 verdicts, K2/K3 | **Verified** | `verify.py` with its own join and mode rules on the atlas seat table, `statsmodels` |
| K1 shuffle control | **Verified** | NumPy, different seed, 10,000 shuffles; median in range, none reached the observed OR |
| Gold-label counts (X2, blind) | **Verified** | `verify.py` |
| Inputs equal the git objects at `92f0506`; pre-registered hashes unchanged | **Verified** | `verify.py` |
| The atlas's decoding of receipts for the 14 non-design studies | **Not re-derived here** | Verified by receipts-atlas's own `verify.py` (142 of 142) |
| Transaction-cluster bootstrap intervals; power simulation; C3 gate simulation | **Computed, not independently re-run** | `anchor/analyze.py`, `anchor/power.py`, seeded |
| Whether anchoring adds a modest increment on matched items | **Not settled** | Ratio 0.55 [0.11, 2.90] |
| Behaviour on Bradbury or other days | **Not tested** | |

**Scans.** A leak scan checks this folder for every key in `~/.config/glkit/keys.json`, and the public files for excluded wording. Result: 0 hits ([`data/leak_scan.json`](data/leak_scan.json)). No key was created or used: no transaction was sent.

## Reproduce

```bash
cd research/anchoring-or-agreement
pip install -r requirements.txt
python3 reproduce.py                 # offline, about 30 seconds: modes, power, analysis, summary, tests, verify, leak scan, MANIFEST
python3 reproduce.py --snapshot      # first re-copy the inputs from git at the pinned commit (KIT_REF to override)
python3 verify.py --show "C2"        # print the matching independent checks
```

`anchor.modes` refuses to overwrite the pre-registered label file if the labels change. `power.json` is regenerated byte-identically (seeded), and `verify.py` checks both hashes against `prereg.json`. `MANIFEST.json` holds the SHA-256 of every file and names the script that produced it. Tests: `python3 -m pytest` (offline).

## Files

| Path | What |
|---|---|
| `anchor/modes.py` | Equivalence mode of every transaction, with the source of each label |
| `anchor/data.py` | Affinity seats (atlas rules) joined with modes |
| `anchor/power.py` | Design-only power simulation (run before the pre-registration was frozen) |
| `anchor/analyze.py`, `anchor/stats.py` | Pre-registered tests, controls, cross-checks, gold shares, C3 gate |
| `scripts/snapshot.py` | Byte copies of inputs from git at `92f0506`, source scan |
| `scripts/build_summary.py`, `scripts/leak_scan.py`, `scripts/manifest.py` | Summary and claims table, scans, lineage |
| `verify.py` | Independent verifier (no shared code; raw receipts for the by-design studies) |
| `data/prereg.json`, `data/power.json`, `data/modes.csv.gz` | Pre-registration and the two files hashed into it |
| `data/results.json`, `data/summary.json`, `data/claims.csv`, `data/affinity_by_mode.csv` | Results |
| `data/verify_report.json`, `data/leak_scan.json`, `MANIFEST.json` | Checks and lineage |
| `data/prior_art.md` | Prior art and the delta |
| `tests/` | Offline tests: statistics, mode labels, planted and null effects, pre-registration integrity, README sync |
