# AI monoculture map: how much of GenLayer's consensus rides on a few LLM providers, and what one provider's outage or change of behaviour would do

> **Note for reviewers.** This is a resilience study, not a vulnerability report. It reads public configuration and this kit's own saved studionet transactions, sends no new transactions, and models what would happen if a provider failed. It does not claim that any provider is unreliable, and it does not say what any third-party Bradbury or Clarke validator runs: that is not public, so every testnet figure is a labelled scenario. Studionet is a development network whose setup GenLayer can change at any time. If the team sees an error or would like any wording changed, I will correct it here the same day: open an issue or message me on Telegram (@yoyofx333).

**GenLayer's safety argument is a jury of validators that think independently, ideally on different AI models. This study maps how independent the models really are, layer by layer, and simulates what happens when one shared dependency fails. On studionet, where every validator's setup is public, the jury is diverse at the model level (12 first-choice model families) but not underneath: 16 of the 20 validators reach all of their models through one LLM router, and all 20 have the same model, gpt-6.1-sol, somewhere in their fallback chain. In a simulation of 200,000 transactions, if that router stopped answering, 93% of studionet transactions would stall. For testnets, where setups are private, the same model gives a simple budget: stalls stay under 1% while no more than 25% of validators depend on one provider with no working fallback, and accepted results stay under 1% "decided by one model's new behaviour" only while no more than 10% answer with the same model first. Fallback chains fix outages, but only if failures are fast; they do nothing for a model that changes its answers. Only first-choice diversity does that.**

![Dependency map of studionet's 20 validators](charts/dependency_map.png)

Date: December 3, 2026 (US Pacific; receipts are timestamped December 4 UTC). Author: 3books / ForeignRiches Capital, Clarke validator operator. Code: [`monoculture/`](monoculture/) (Python), tests in [`tests/`](tests/) (37). Outputs: [`data/`](data/), charts in [`charts/`](charts/). Every simulated figure is a mean over seeded Monte Carlo runs (seeds from `20261204`), with a 95% range in the CSV files.

## Key numbers

| What | Number | Kind |
|---|---:|---|
| Studionet validators whose every model call goes through one LLM router (`router.ygr.ai`) | **16 of 20** | observed (validator list) |
| Studionet validators with gpt-6.1-sol somewhere in their fallback chain | **20 of 20** (5 as first choice) | observed |
| Effective number of independent gateways on studionet (1 / Herfindahl index) | **1.47** | observed |
| Effective number of first-choice model families, and of model makers | 7.7 and 5.9 | observed |
| Rounds in 906 re-read receipts where gpt-6.1-sol was among the validators whose vote counted | 663 of 1,041 (64%) | observed |
| Rounds decided only by router-routed validators | 364 of 1,041 (35%) | observed |
| Disagree share by first-choice family on LLM transactions | 13.5% to 32.8%, χ² = 39.6, df 11, p = 4×10⁻⁵ | observed (descriptive) |
| If the router's calls hang: studionet transactions stalled (undetermined after 4 rounds) | **92.8%** [92.6–93.0] | simulated |
| If the router fails fast (Studio then borrows another validator's provider) | 50.9% stalled | simulated |
| If gpt-6.1-sol changes its answers: accepted with its new answer | 5.6%, and a 7-seat appeal would reverse 95% of those | simulated |
| If OpenAI's two families (gpt-6.1-sol, gpt-oss-120b) change their answers | 10.8% accepted with the new answer | simulated |
| Testnet-style network (Bradbury's 48 stakes): largest share of validators that can depend on one provider, no fallback, with < 1% of transactions stalled | **25%** (0.9% stalled; 21% stall at 50%) | simulated |
| Same, largest share answering first with one model, with < 1% accepted on its changed answer | **10%** (0.3%; 3.8% at 20%, 49% at 50%) | simulated |
| At 50% on one model: share of those changed results a 7-seat appeal reverses | 47.5% | simulated |
| Default GenVM v0.3.0-rc7 config with all four default keys: every validator's first choice | llama-3.3-70b via Heurist | read from code |
| Same config, only `OPENROUTERKEY` set (the key this kit's `setllm.sh` asks for) | no backend at all | read from code |

"Observed" means read from studionet's public validator list or from transaction receipts. "Read from code" means read from GenVM's public release or GenLayer's docs. "Simulated" means the model in section 3, with every assumption listed there.

## In plain language

Every GenLayer validator that runs an AI-dependent transaction calls a large language model. It does so through a chain: a first-choice model, then fallbacks if the first one fails. Each call also passes through a **gateway**, the web service the node actually connects to (a provider's own API, or an aggregator such as OpenRouter that forwards to many models). And each model is built by a **maker** (OpenAI, Google, Anthropic and so on).

Consensus needs a majority of a committee (3 of 5) to agree with the leader. Two kinds of shared failure can break that:

- **An outage.** If many validators depend on the same gateway or model and it stops answering, many seats go silent at once. If fewer than three seats in a committee can answer, the round fails; after the allowed rotations the transaction is **undetermined** (it stalls).
- **A change of behaviour.** If a model is updated and starts answering differently, every validator using it moves together. If they hold the majority of a committee, the network accepts the new answer, and nobody inside consensus disagrees, because the validators that could have disagreed were outvoted or were never seated. I call this a **flip**: the outcome follows one provider's new behaviour. It is not necessarily wrong; it is no longer an independent judgement.

Terms: **first choice** is the model a validator tries first; **fallback chain** is the ordered list it tries next; **fail fast** means a broken provider returns an error quickly, so the next one can be tried; **hang** means it does not answer within the time the validator has, so no fallback runs in time.

## 1. What studionet actually runs (observed)

**Sources.**

- [`data/studionet_validators_raw.json`](data/studionet_validators_raw.json): studionet's `sim_getAllValidators` (20 validators, created 2026-11-18, stake 100 each), read once. It holds each validator's provider, model label, gateway URL, the *name* of its key variable (no key values; a test checks this) and, for router validators, the routing policy.
- [`data/seats.jsonl`](data/seats.jsonl): 906 transactions that this kit's earlier studies had already sent to studionet (listed by [`scripts/find_tx_hashes.py`](scripts/find_tx_hashes.py) from 10 study folders, 912 hashes; 6 were not found). I re-read each with `eth_getTransactionByHash` and kept, per seat, the address, vote, model label, gateway, Studio's borrowed fallback, and the provider that was billed for LLM tokens ([`scripts/fetch_receipts.py`](scripts/fetch_receipts.py); paced, read-only). **No new transactions were sent**: the saved receipts already covered every validator many times over.

**How each chain was read.** A router validator's policy filters to three model families and scores them with fixed weights (100, 10, 1) plus small price, latency and success-rate terms that add up to at most 1, then takes the best and moves to the next candidate on failure (`["always", {"action": "next_candidate"}]`). So the weights fix the order ([`chains._policy_order`](monoculture/chains.py), tested). An OpenRouter validator lists its models in order. Studio adds one more layer: if a seat's whole chain fails, it tries one other validator's provider, picked at random (`select_random_different_validator` in `backend/validators/__init__.py`, used by `backend/node/llm.lua`, genlayer-studio `main` @ `c9407295`). The receipts agree: the borrowed validator changes between transactions for the same address.

| Layer | What the 20 validators depend on |
|---|---|
| Gateway | LLM router 16, OpenRouter 4. **Every validator uses exactly one gateway for its whole chain.** |
| First-choice family | gpt-6.1-sol 5; gemini-3.5-flash-lite 3; claude-sonnet-5.5 3; one each of deepseek-v4.1-flash, gpt-oss-120b, grok-4.3, mistral-large-2512, kimi-k2.7-code, qwen3.8-27b, glm-5.3, minimax-m3, gemma-4-31b |
| Anywhere in the chain | gpt-6.1-sol **20**, gemini-3.5-flash-lite 12, gpt-oss-120b 10, claude-sonnet-5.5 7 |
| Maker, anywhere in the chain (inferred from the model name) | OpenAI 20, Google 13, Anthropic 7, six others 1–2 each |

**What the receipts show** ([`data/summary.json`](data/summary.json), `observed`):

| | Count |
|---|---:|
| Transactions, rounds, seats | 906, 1,045, 5,243 |
| Votes: agree / disagree / timeout / idle (cancelled after quorum) | 2,075 / 499 / 24 / 1,602 |
| Seats billed for LLM tokens | 2,037 |
| ...of which billed to the seat's own provider label | 2,037 (Studio's borrowed fallback was never used) |
| LLM calls by first-choice family: gpt-6.1-sol, gemini-3.5-flash-lite, claude-sonnet-5.5 | 25%, 16%, 15% |
| Later rounds of a transaction (rotations and appeals) seated with a different set of validators | 141 of 141 |
| Rounds where the counted votes came from 1 / 2 / 3 / 4+ distinct families | 11 / 165 / 609 / 256 |

- **The receipts record the provider label, not the model that answered.** A router validator's tokens are billed to `policy:prd-…`, so if the router fell back from, say, kimi to gpt-6.1-sol, the receipt would look the same. The study of Studio Next in this repository ([studio-validators](../studio-validators/)) reached the same limit. Model diversity on studionet can be measured at the configuration level but not at the level of the answer.
- **Families vote differently.** On LLM transactions, the share of disagree votes ranges from 13.5% (deepseek-v4.1-flash) to 32.8% (minimax-m3); the difference is beyond chance (χ² = 39.6, df 11, p = 4×10⁻⁵). This is descriptive: families were seated on different transactions, and Studio cancels slower seats once the outcome is fixed. It is still direct evidence that which model sits on a seat changes the vote, which is the premise of the behaviour-change scenarios.
- **Sample limits.** All 906 transactions are this kit's own (benchmarks, integrations, scenario tests), sent between 02:00 and 04:00 UTC on December 4. Several were built to produce disagreement, so the raw disagree share (19.4%) is not used as background noise (section 3).

## 2. What a default operator depends on (read from code and docs)

I cannot see what third-party testnet validators run. I can read what the software points a new operator at.

**GenVM's public default** (v0.3.0-rc7 release artifact, the one [docs-vs-code](../docs-vs-code/) pinned; `genvm-linux-amd64.tar.xz` sha256 `029df682…4cb5`). [`scripts/pin_defaults.py`](scripts/pin_defaults.py) copies the backends into [`data/genvm_rc7_llm_backends.json`](data/genvm_rc7_llm_backends.json) with the hashes of the three files the rules come from:

- `genvm-module-llm.yaml` enables `heurist` (llama-3.3-70b), `anthropic` (claude-haiku-4-5), `xai` (grok-3, `meta.priority: -5`) and `google` (gemini-2.5-flash); `openai` and `atoma` are `enabled: false`. The OpenRouter `dev` backend in the source tree is deleted by the release build (`support/scripts/patch-llm-config.py`).
- A backend whose key variable is empty is dropped at start (`llm/mod.rs`: "could not detect key for backend").
- `genvm-llm-default.lua` orders backends by `meta.priority` (highest first), ties by backend name in reverse (`return a > b`), and on any provider error moves to the next backend ("lets fall back to retry"). If none answers, the prompt fails with `NO_PROVIDER_FOR_PROMPT`.
- `lib-llm.lua` gives the equivalence-judge templates the `bool` format, and only `supports_json` models qualify for it. claude-haiku-4-5 is `supports_json: false`, so it never judges equivalence.

Result: with all four default keys, every validator's chain is **heurist (llama-3.3-70b) → google (gemini-2.5-flash) → xai (grok-3)** for judging (anthropic third for plain text). The default makes every validator's first choice identical. With only `OPENROUTERKEY`, the key this kit's own [`scripts/setllm.sh`](../../scripts/setllm.sh) asks for and the first one the node's `.env` template lists, the public default reads **no** backend (docs-vs-code finding F01).

**The node's release config and greybox chain** (node v0.5.7+). Its YAML ships only in the node tarball, which I could not read, so this is from the docs (`greybox-setup-guide.md`, genlayer-docs `264e880c`): the default greybox text chain is deepseek-v3.2 → qwen3-235b → claude-haiku-4.5 → kimi-k2 → glm-5 via OpenRouter, then llama-3.3 via Heurist and via io.net. With only `OPENROUTERKEY`, all five run through one gateway. The guide itself warns that a node with OpenRouter alone "has no fallback" and "votes Timeout on every transaction needing an LLM" when that provider goes down.

If every validator ran one of these setups unchanged ([`data/default_setups.csv`](data/default_setups.csv), simulated on Bradbury's stakes):

| Setup | Incident | Stalled | Flipped |
|---|---|---:|---:|
| rc7 default, four keys | Heurist down, fails fast | 0% | 0% |
| rc7 default, four keys | Heurist down, calls hang | **100%** | 0% |
| rc7 default, four keys | llama-3.3-70b changes its answers | 0% | **100%** |
| greybox release config, `OPENROUTERKEY` only | OpenRouter down | **100%** | 0% |
| greybox release config, OpenRouter + Heurist + io.net keys | OpenRouter down, fails fast | 0% | 0% |
| greybox release config, OpenRouter + Heurist + io.net keys | OpenRouter down, calls hang | **100%** | 0% |
| any setup shared by everyone | its first-choice model changes its answers | 0% | **100%** |

The 100% flip row is the purest form of monoculture: when everyone asks the same model, a change in that model is invisible to consensus. Votes stay unanimous and appeals find nothing to overturn. Real testnets are surely more varied than this; the point of section 4 is to say how varied they need to be.

## 3. The model

[`monoculture/model.py`](monoculture/model.py). One transaction at a time:

| Step | Rule | Source / label |
|---|---|---|
| Seat state | Each seat walks its own chain. A candidate hit by the incident fails with probability `severity` (1 = full outage). **Fail fast**: go to the next candidate. **Hang**: the seat is lost. A seat that answers is BASE (unaffected model) or CHANGED (a model whose answers changed; all CHANGED seats give the same new answer). A seat with nothing left is DOWN. | GenVM default Lua and the router policy (fall through on error). Whether a broken provider fails fast or hangs is **assumed**; both are reported. |
| Studio's borrowed fallback | On studionet only: a seat whose chain is exhausted by fast failures tries one other validator's chain, picked at random. | genlayer-studio `llm.lua`; receipts confirm the random reassignment |
| Background noise | Independently of any incident, a seat times out with probability 1.1% and an answering seat dissents (matches nobody) with probability 0.97%. | Bradbury's measured rates over 24,725 votes ([vote-independence](../vote-independence/)). Studionet's own 19.4% is used only as a sensitivity case. |
| Committee | 5 validators without replacement; studionet uniform (all stake 100), testnet scenarios weighted by √stake over Bradbury's 48 validators; the leader is a random seat. | docs; [mechanism-abm](../mechanism-abm/), [stake-economics](../stake-economics/) |
| Vote | The leader proposes its answer; a DOWN leader times out. Another seat agrees if its answer equals the leader's. Accepted if agreeing seats, leader included, are a strict majority (3 of 5). | docs ("majority"); threshold **assumed**, as in mechanism-abm |
| Rotation | A round that is not accepted is followed by a new leader and a fresh committee, up to 3 more rounds; then undetermined. | studionet receipts: `config_rotation_rounds` 3, and 141 of 141 rotations drew a new committee |
| Appeal check | For each flipped result: 7 fresh validators; the appeal reverses it if a strict majority of them give the BASE answer. Reported as the share an appeal *would* reverse, if someone appealed. | docs (N + 2 fresh validators) |
| Outputs | Share of transactions accepted with the BASE answer, accepted with the CHANGED answer (flipped), and undetermined (stalled); first-round acceptance; mean rounds. | |

**What the model does not capture.** Real outages are partial and short; providers return different answers on different prompts rather than all-or-nothing (the "changed" state is the worst case for a given share); a model's change may be an improvement; and leader timeouts in GenLayer have their own idleness rules that I do not model.

**Checks** ([`tests/test_model.py`](tests/test_model.py)): the Monte Carlo matches an exact enumeration of every committee and leader seat within 0.5 points; the exact enumeration matches the closed-form binomial result when seats are identical; four rounds compound as four independent tries; weighted committee draws follow their weights; and the full-monoculture and full-outage limits come out at exactly 100%.

## 4. Results

### 4.1 Studionet as configured today

![Studionet incident outcomes](charts/studionet_incidents.png)

From [`data/studionet_incidents.csv`](data/studionet_incidents.csv) (86 incidents: each gateway, family and maker, out and changed; 200,000 simulated transactions each). Without an incident, 0.0% stall and 97.95% are accepted in the first round.

| Incident | Seats lost or changed (lost includes the 1.1% background timeouts) | Stalled | Flipped | Appeal would reverse a flip |
|---|---:|---:|---:|---:|
| LLM router down, calls hang | 80% lost | **92.8%** | – | – |
| LLM router down, fails fast (Studio borrows a provider) | 64% lost | 50.9% | – | – |
| OpenRouter down, calls hang | 21% lost | 0.3% | – | – |
| gpt-6.1-sol down, fails fast | 1% lost | 0.0% | – | – |
| gpt-6.1-sol down, calls hang | 26% lost | 0.8% | – | – |
| OpenAI down (both families), calls hang | 31% lost | 1.9% | – | – |
| gpt-6.1-sol changes its answers | 24% changed | 0.4% | **5.6%** | 95% |
| OpenAI changes its answers (both families) | 29% changed | 0.8% | **10.8%** | 90% |
| Google changes its answers | 20% changed | 0.2% | 2.3% | 99% |
| claude-sonnet-5.5 changes its answers | 15% changed | 0.1% | 0.6% | 99% |

- **The single shared gateway dominates everything else.** Every single-model outage costs studionet under 2%, because each router policy falls back across families. A router outage takes all three of a validator's candidates at once. Studio's borrowed-provider fallback saves about half the transactions when failures are fast, and only because 4 validators sit on a second gateway.
- **gpt-6.1-sol being in every chain does not hurt in an outage, but it concentrates answers.** It is the first choice of a quarter of the seats, which makes it the one model whose change would flip a visible share of outcomes. Appeals would catch most such flips, but only if someone appeals.

### 4.2 Testnet-style networks: the diversity budget

![Stall and flip rates against the share of validators that depend on one provider](charts/share_curves.png)

From [`data/share_sweep.csv`](data/share_sweep.csv). Bradbury's 48 validators, committees drawn by √stake; a random share of them (by count) depends only on provider X; the rest use providers the incident does not touch; 20 random draws of which validators depend on X per point.

| Share depending only on X | X down: stalled | X changes answers: flipped | Appeal (7) would reverse a flip |
|---:|---:|---:|---:|
| 10% | 0.03% | 0.3% | 100% |
| 15% | 0.09% | 1.2% | 99% |
| 20% | 0.35% | 3.8% | 97% |
| 25% | 0.88% | 7.1% | 93% |
| 30% | 1.9% | 11.8% | 88% |
| 40% | 7.2% | 27.0% | 72% |
| 50% | 21.1% | 49.0% | 48% |
| 75% | 78.9% | 91.9% | 6% |

- **Outages are forgiving up to about a quarter.** Rotation draws a fresh committee up to three more times, so a provider used by 25% of validators stalls under 1% of transactions. Past 40% the curve turns steeply upward.
- **Changes of behaviour are not forgiving.** At 20% the network already accepts the changed answer on 3.8% of transactions, and from about half the changed answer is the network's answer, with appeals reversing fewer than half of them.
- **Committees of 7** (if every round used 7 seats) lower the flip rate at small shares (1.7% instead of 3.8% at 20%) and move the flip threshold from 10% to 15%; the outage threshold stays at 25%.

### 4.3 Do fallback chains help?

From [`data/fallback_checks.csv`](data/fallback_checks.csv): half of Bradbury's validators depend on X.

| What the dependent half has after X | X down, fails fast | X down, calls hang | X and Y down together | X changes answers |
|---|---:|---:|---:|---:|
| nothing | 20.2% stalled | 20.2% | 20.2% | 48.3% flipped |
| its own second provider | **0.0%** | 20.2% | 0.0% | 48.3% flipped |
| one second provider Y shared by all of them | 0.0% | 20.2% | 20.2% | 48.3% flipped |

Three lessons: a fallback only helps if the broken provider fails before the validator's deadline; a fallback everyone shares moves the single point of failure instead of removing it; and no fallback helps against a change of behaviour, because a changed model still answers.

### 4.4 Sensitivity

From [`data/sensitivity.csv`](data/sensitivity.csv), for the headline studionet incidents (all four are in the file). Sensitivity runs use 50,000 transactions each, so their base values differ from section 4.1 by up to 0.2 points:

| Variant | Router down: stalled | gpt-6.1-sol changes: flipped |
|---|---:|---:|
| Base case (full outage, fail fast, background noise from Bradbury) | 50.9% | 5.4% |
| Calls hang | 92.7% | – |
| Half of calls fail (fail fast / hang) | 0.0% / 7.7% | – |
| A fifth of calls fail (fail fast / hang) | 0.0% / 0.1% | – |
| No background noise | 48.8% | 5.7% |
| Background dissent ×3 | 52.7% | 5.3% |
| Background dissent at studionet's observed 19.4% | 67.9% | 4.1% (and 5.6% stalled) |
| No rotations (one round only) | 84.4% | 4.1% (25.5% stalled) |
| No Studio borrowed fallback | 92.7% | 5.4% |
| Committees of 7 | 59.1% | 2.3% |

The ordering of the findings survives every variant. Partial outages matter much less than full ones when failures are fast, and much more when they hang. One assumption changes the outage results qualitatively rather than in degree, and I could not verify it: **how a seat whose every provider failed is scored**. The node docs say it votes Timeout, which is what the model assumes; if failed seats could instead agree with each other on an error result, an outage would end in settled error results rather than stalls. I have raised this with the team directly rather than in this README.

## 5. Recommendations

1. **Add a diversity indicator to validator dashboards** at three layers, gateway, maker and first-choice model family, each as the largest share of selection weight and as an effective number (1 / Herfindahl index). Studionet today scores 1.47 effective gateways. The model suggests two working targets for testnets: **no gateway or provider that 25% or more of selection weight depends on without a working fallback**, and **no first-choice model family above 10–15% of selection weight**. GenVM's default Lua already writes per-provider call and error counts to `data_dir/stats.sqlite` (`provider_stats` in `Teardown`), so operators could report this without new instrumentation.
2. **Make fallback chains cross gateways and fail fast.** A chain is only as good as its slowest broken link: set per-provider timeouts so the next candidate still fits in the validator's time, and put at least one candidate behind a different gateway from the first. For studionet, a cheap step is to give router validators a direct second route, as the 4 OpenRouter validators effectively provide today.
3. **Spread first choices, not just fallbacks.** Behaviour changes are only diluted by first-choice diversity. On studionet, gpt-6.1-sol is the first choice of 5 validators and a fallback for all 15 others; spreading last-resort models across families also keeps answers diverse during a partial outage, when many seats end up on their last resort at once.
4. **Ship a two-key default and say so in setup.** The `.env` template and setup guide could recommend two keys on different gateways, and `doctor`'s single-backend warning (mentioned in the greybox guide) could also flag a single *gateway*. The same applies to this kit's own `setllm.sh`, which asks for one OpenRouter key today.
5. **Record the model that answered** in receipts, not just the provider label, so that diversity can be audited from outcomes and not only from configuration (as the studio-validators study also recommends).
6. **When a widely used model changes, watch for it.** A sudden drop in disagreement between validators on the same model, or a jump in disagreement between families, is the signature of a behaviour change. Appeals reverse most flips in the model, but only when they are filed.

## 6. Limits, and what is verified and what is not

| Claim | Status |
|---|---|
| Studionet's 20 validators, gateways, policies and chain order | **Verified** from `sim_getAllValidators` (one read, saved). Order inferred from the policy weights, which is how the policy scores; the router service itself is not public. |
| Receipt counts in section 1 | **Verified**, 906 re-read receipts. Sample is this kit's own transactions over two hours. |
| Which model actually answered a router call | **Not observable**: receipts record the provider label. |
| Studio's borrowed fallback | **Verified** in genlayer-studio `main` @ `c9407295` (July 2026) and consistent with the receipts; I cannot confirm studionet runs this exact version. |
| GenVM default order and capability filter | **Verified** in the public v0.3.0-rc7 release. Node v0.6.x bundles GenVM v0.6.0-rc17, which has no public source; its default may differ. |
| Node release config and greybox chain | **From docs only**; the YAML ships in the node tarball, which I could not read. |
| Model maker of each family | **Inferred** from the model name. Open-weight families may be served by third parties, so a "maker outage" may not reach them. |
| What any Bradbury or Clarke validator runs | **Unknown.** Section 4.2 is a what-if over shares, not a claim about the testnets. |
| Fail fast or hang, majority threshold, rotations with fresh committees on testnets, background noise | **Assumed**, each varied in section 4.4. |
| Scoring of a seat with no working provider | **Assumed to be a timeout** (node docs); not verified on studionet. |
| Appeal reversal rates | Model only: assumes an appeal is filed and that 7 fresh validators judge as in the original round. |

## 7. Reproduce

Python 3.11+ with numpy, scipy, matplotlib and pytest (`pip install -r requirements.txt`). From this folder:

```bash
./run_all.sh            # about 2 minutes, no network: analysis, charts, 37 tests
./run_all.sh --refetch  # also re-read the validator list and the 906 receipts from studionet (about 20 minutes, paced)
```

`run_all.sh` runs `python -m monoculture.experiments` (writes every CSV and `data/summary.json`), `python -m monoculture.charts` and `python -m pytest`. `scripts/pin_defaults.py <extracted genvm-linux-amd64 v0.3.0-rc7>` regenerates the pinned GenVM config. Seeds are fixed, so a rerun gives the same numbers.

## Files

| File | What it is |
|---|---|
| [`monoculture/chains.py`](monoculture/chains.py) | Fallback chains: studionet policies, GenVM default rules, greybox chain, model makers |
| [`monoculture/observed.py`](monoculture/observed.py) | Receipt analysis and exposure counts |
| [`monoculture/model.py`](monoculture/model.py) | Seat states, Monte Carlo, exact enumeration |
| [`monoculture/experiments.py`](monoculture/experiments.py), [`charts.py`](monoculture/charts.py) | Every run and chart in this README |
| [`scripts/`](scripts/) | Finding saved hashes, re-reading receipts, pinning the GenVM config |
| `data/studionet_validators_raw.json`, `data/seats.jsonl`, `data/source_tx_hashes.csv`, `data/fetch_log.json` | Inputs as read |
| `data/genvm_rc7_llm_backends.json`, `data/bradbury_stake.json` | Pinned GenVM backends; Bradbury stakes from stake-economics (no names) |
| `data/summary.json`, `data/*.csv` | Outputs |

Part of [clarke-validator-kit](../../README.md) · 3books / ForeignRiches Capital.
