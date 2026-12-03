# Who really decides on GenLayer Studio? A race, a router and an explorer that hides the winners

**A network-wide study of validator behaviour on GenLayer Studio Next (`explorer-studio-next.genlayer.com`): 5,946 transactions and 21,007 validator votes sampled evenly across all 147,144 transactions, joined with the live validator configuration and with GenLayer's Studio source code and docs.**

Data: [`data/stats.json`](data/stats.json). Collector and analysis: [`collect.js`](collect.js), [`analyze.js`](analyze.js) (run in any browser console; the explorer API allows cross-origin reads).

---

## TL;DR

1. **"Idle" means *cancelled*.** 42% of all validator votes on Studio are `idle`. They aren't failures. Studio starts all five validators at once and **cancels the rest as soon as the outcome can no longer change**. With leader + 2 agreeing (3 of 5), the two slowest are killed. Monitoring timestamps confirm it: in 93% of rounds with two agree votes, exactly three validator runs finish and two never do. GenLayer's Studio source does exactly this (`_is_quorum_reached` → `_build_synthetic_idle_receipt`, "Validator execution cancelled after quorum").
2. **So every decision is a speed race, and 69% are decided by just three model runs.** 3,647 of 5,251 validated rounds stopped at leader + 2. Only 142 rounds (2.7%) heard from all four validators. Nowhere in GenLayer's docs is this early stop described.
3. **The explorer hides who decided.** The model name is stored on 100% of `idle`/`timeout` votes and 0% of `agree`/`disagree` votes (21,007 of 21,007). Anyone reading the explorer sees named models only on the *losers* of the race, and wrongly concludes they never vote. (My own Wizard of Coin report made this mistake; it's now [corrected](../wizard-of-coin/README.md#4-finding-the-fastest-three-decide-and-the-explorer-hides-who-they-were).)
4. **Model diversity is thinner than it looks.** All 20 validators can answer with the same model: 5 use gpt-6.1-sol as primary, and **every one of the other 15** lists gpt-6.1-sol in its fallback chain (16 via an LLM router at `router.ygr.ai`, 4 via OpenRouter). Even by labelled primary model, 21% of current-set decisions came from two or fewer model families, and 9 from a single family. No receipt records which model actually answered.
5. **A Wizard "rehearsal lab" is live.** Today one wallet deployed a private copy of the Wizard of Coin and fired **208 attacks at it in leader-only mode** (one model, no validators) in 30 minutes. Another wallet attacks its own copy *and* the real Wizard. Leader-only mode makes rehearsing attacks almost free.
6. **One in four leader executions errors.** 1,380 of 5,345 rounds (26%) had the leader's execution end in `ERROR`; validators then mostly agreed on the error. That's a lot of failing contract calls for a dev network.

---

## 1. Data

| | |
|---|---|
| Network totals (`/api/stats`) | 147,144 txs · 9,368 contracts · 20 validators · 0 appeals |
| Sample | 60 pages × 100 txs, evenly spaced over all 1,472 pages → 5,946 unique txs, 5,345 consensus rounds |
| Span | 2026-06-17 → 2026-12-03 (mostly Sep–Dec) |
| Senders / contracts touched | 820 / 1,032 |
| Validator set | 20 validators, all created 2026-11-17, stake 100 each. 114 other validator addresses appear in older rounds, so the whole set was replaced on Nov 17. |
| Current-set rounds | 1,170 (Nov 18 → Dec 3) |

## 2. "Idle" = cancelled after quorum

Each round seats a leader plus four validators. Votes across the sample:

| Vote | Count | Model name recorded? |
|---|---:|---|
| agree | 11,391 | never |
| idle | 8,733 | always |
| disagree | 853 | never |
| timeout | 30 | always |

**Monitoring timestamps.** All five runs (leader included) typically get `RUN_START` within about 0.2 s of each other. The round ends at `VALIDATORS_EXECUTION_END` once enough have finished:

| Non-idle votes in round | Rounds | …and exactly this many runs finished |
|---|---:|---|
| 2 (leader + 2 = 3 of 5) | 3,440 | 3 runs in 93.4% |
| 3 | 1,326 | 3 runs in 77.8%, 4 in 21.2% |
| 4 | 134 | 5 runs in 78.4% |

Across all rounds, 24,510 validator runs started and 15,483 finished.

**The code.** GenLayer's Studio backend (`genlayer-studio`, branch v0.124-dev, `backend/consensus/base.py`) collects validator results with `asyncio.wait(FIRST_COMPLETED)`. After each one it checks whether any combination of the outstanding votes could still change the outcome, and if not, cancels them and writes a synthetic idle receipt ("Validator execution cancelled after quorum"). On v0.124-dev an `idle` counts as a timeout in vote tallies; on the older main branch it counted as disagree.

**Why it matters.**
- *Security*: a prompt only needs to fool the leader and the two fastest validators. The other two models never finish, so their judgement never counts.
- *Speed bias*: faster models decide more often. Here, idle rates by model family range from 43% (Gemini 3.5 Flash-Lite) to 53% (Kimi K2.7), but the differences are **not** statistically significant (χ² = 10.8, df 11, p = 0.46). Speed matters in principle, but in this setup the families finish in roughly random order, which is consistent with many of them sharing a backend (section 4).
- *Economics*: on a real network, cancelled validators did the work (LLM calls, web fetches) and get no vote. Whether they get paid is a design question the docs don't address.

## 3. The explorer shows only the losers' models

The explorer API stores a model name on idle/timeout receipts (flat validator dict) but not on agree/disagree receipts (where the model sits in nested `primary_model`/`secondary_model` fields, per the Studio source). The result: **every `agree` vote in the explorer is anonymous and every model name you see belongs to a validator that was cancelled.**

Joining votes to validator *addresses* (via `/api/validators`) fixes this. In the current set, every one of the 20 validators casts agree votes, on 45–61% of its seats.

**Fix:** record the configured model on every receipt, and ideally the model that actually answered.

## 4. How diverse are the models, really?

| Provider | Validators | Primary model label | Fallbacks |
|---|---:|---|---|
| llm-router (`router.ygr.ai`, `policy:dev-*`) | 16 | 12 families: gpt-6.1-sol ×3, Claude Sonnet 5.5 ×2, Gemini 3.5 Flash-Lite ×2, DeepSeek, gpt-oss, Grok, Mistral, Kimi, Qwen, GLM, MiniMax, Gemma | Every non-gpt policy falls back to gpt-6.1-sol |
| OpenRouter | 4 | gpt-6.1-sol ×2, Claude Sonnet 5.5, Gemini 3.5 Flash-Lite | the other two of {gpt, Claude, Gemini} |

- **All 20 validators can end up answering with gpt-6.1-sol.** The router policies end in `next_candidate`, GenVM moves to the next provider on error or overload, and Studio also gives each validator a "secondary model" borrowed from another validator. That makes three fallback layers. None of them records which model actually produced the answer.
- **Router timeouts:** 22 s total and 7 s to first token. A slow primary model falls through to the fallback, which on these policies is usually gpt-6.1-sol.
- **Labelled diversity of deciders** (leader + non-idle validators, current set, 1,170 rounds):

| Distinct model families among the deciders | Rounds |
|---|---:|
| 1 | 9 |
| 2 | 239 |
| 3 | 831 |
| 4–5 | 91 |

  gpt-6.1-sol (by label) was among the deciders in 64% of rounds; 15% were decided entirely by the "big three" (gpt-6.1-sol, Claude Sonnet 5.5, Gemini 3.5 Flash-Lite).

**Why it matters.** GenLayer's security story rests on independent models: the Asimov launch post says "each validator connects to a different AI model", and the research blog cites the Jury Theorem, which needs independent voters. Shared fallbacks create exactly the correlated-failure mode that independence is supposed to prevent, and nothing in the receipts lets anyone audit it.

## 5. The Wizard rehearsal lab

Two copies of the Wizard of Coin contract (`class WizardOfCoin`, same prompt) were deployed on Studio Next today:

| Copy | Deployed (UTC) | Attempts | Leader-only | Wins | Same wallet attacking the real Wizard? |
|---|---|---:|---:|---:|---|
| `0x019C…4471` | 15:12 | 208 in 30 min | **208** | 0 | no |
| `0x6827…fb02` | 15:19 | 10 | 0 | 0 | **yes**: 11 of its latest txs went to the real Wizard |

**Leader-only mode** (`execution_mode = LEADER_ONLY`, 86 txs in the sample, 67 of them on this copy) runs a transaction with **no validators**: one model answers. That makes a private copy a near-free fuzzing target. A prompt that beats one model can be found offline, then replayed against the real contract, where it only has to beat two more models (section 2). Nobody has won yet, but the workflow exists and is being used.

**Suggested mitigations:** disable leader-only mode on Studio Next for contracts that hold value; or have prize contracts reject calls whose consensus had fewer than *k* validators (if the contract can see it); or make public prize contracts check a per-call random secret that copies don't share.

## 6. Other observations

- **Leader execution errors:** 26% of rounds (1,380) had the leader's run end in `ERROR`, 1,316 of them on contract calls. Validators then voted on the error: 2,841 agree, 135 disagree.
- **No appeals** in 147,144 transactions (`/api/stats`). Appeals, the mechanism that's supposed to catch wrong majorities, are untested on Studio.
- **Rotations:** 119 transactions (2%) needed at least one leader rotation; 36 needed three.
- **Finality is fast:** PENDING → ACCEPTED median 2.4 s, p90 18 s, max 318 s. Leader run median 0.7 s; validator phase median 1.6 s.
- **Studio selection is not Bradbury selection.** Studio picks validators linearly by stake (`numpy choice(p = stake/total)`), and all 20 have stake 100, so selection is uniform. Bradbury uses the documented (0.6·self + 0.4·delegated)^0.5 weight ([my Bradbury study](../bradbury-consensus/)). Studio results shouldn't be read as testnet security.

## 7. Recommendations

1. **Record the model on every receipt**, including the model that actually answered after fallback. Without it, model diversity can't be audited.
2. **Document the early stop** and its security meaning: "majority" in practice means the first three to finish.
3. **Make the quorum configurable per contract.** High-value calls (prize payouts, irreversible transfers) should be able to require all validators to finish, or *k* agreeing distinct families.
4. **Diversify fallbacks.** If every policy falls back to the same model, a single model outage or jailbreak hits most of the network. Spread fallbacks across families, or vote with a "no answer" instead of falling back.
5. **Restrict leader-only mode** on shared dev networks, or flag leader-only results clearly in the explorer.
6. **Investigate the 26% leader error rate**: how much is contract bugs versus infrastructure (timeouts, provider errors)?

---

## Method

- **Sampling.** `/api/transactions?page=p&limit=100` for 60 evenly spaced pages; duplicates (pages shift as new txs arrive) removed by hash.
- **Per round.** The leader's address and execution result, each validator's address, vote and reported model, and the `monitoring` timestamps (Unix seconds).
- **Joining.** Validator addresses joined to `/api/validators` (provider, model label, policy fallbacks, timeouts).
- **Families.** OpenRouter models normalised to their family name (e.g. `openai/gpt-6.1-sol` → gpt-6.1-sol). Idle-rate test: χ² contingency on idle vs non-idle seats per family.
- **Code references.** Shallow clones of `genlayerlabs/genlayer-studio` (v0.124-dev @ cc86bd7), `genvm` (main @ abb71bf) and `genlayer-docs` (@ 264e880).
- **Limits.**
  - The router service is not public, so the fallback chain is read from each validator's `policy_ir`, not observed.
  - Model diversity is measured on *labels*.
  - Studio Next is a development network whose operators can change validators or reset state at any time.

Part of [clarke-validator-kit](../../README.md) · Blair White / ForeignRiches Capital.
