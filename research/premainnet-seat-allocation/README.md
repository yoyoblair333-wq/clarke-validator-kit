# Who gets GenLayer's first mainnet validator seats? An independent audit of the Pre-Mainnet Staking allocation rule

> **Note for reviewers.** This is a model of an allocation rule, written to help tune it before mainnet. It is not a report of anyone gaming it. No wallet was probed and nothing was sent to any network. Every rule I model is labelled as official or reported, and the parts GenLayer has not published (seat count, lottery, how withdrawals affect points) are treated as parameters and swept. The questions, thresholds and seeds were committed in [`prereg.json`](prereg.json) before any simulation ran, and 4 of the 9 pre-registered claims failed. They are reported as failed. Every number below is recomputed by `python reproduce.py` and independently verified by `verify.py`, which shares no code with the simulation. If the team sees an error or wants wording changed, I will correct it the same day: open an issue or message me on Telegram (@yoyofx333).

**Headline.** Points under Pre-Mainnet Staking are capital-days: 1 point per GEN per day. That makes the rule fair over time: someone who joins late needs exactly the same GEN-days as someone who joined early. The weak point is identity. If one holder may spread its stake across many wallets, a "top N wallets" leaderboard turns into proportional allocation among large holders, and the small-holder tail is cut off. In my baseline (50,000 holders, Pareto α = 1.3, 1,543 seats, 30 days), the 10 largest holders end up with **33.4%** of seats (95% range across stake draws 19.4% to 83.6%), although they hold **9.3%** of the stake. With one wallet each they would hold 0.65%, so splitting multiplies their share by about 52. One third of the seats then sits with just **10** holders (Nakamoto coefficient). Those ten, acting together, would hold a strict majority of a 5-seat committee in **21.1%** of committees. A new entrant who brings 5% of all stake and splits it would take **34.8%** of seats, and with them a majority in **23.2%** of 5-seat committees. The reported hybrid rule (about a third of seats for 42K-staked Clarke operators, a lottery for the rest) cuts that same entrant to **8.4%** of seats. An enforced per-entity cap of 3 seats cuts it to **3** seats. Point accrual has a second, independent risk. If points come from one daily reading of the balance, a deposit held for one hour across the reading earns **24** times the points per GEN-hour of continuous accrual. If points use each day's minimum balance, it earns nothing. The fixes are simple and are listed at the end with their measured effect.

---

## 1. What the rules are: official vs reported

Full quotations and links are in [`data/sources.json`](data/sources.json), retrieved 2026-12-05.

| Rule | Status | Where it comes from |
|---|---|---|
| Pre-Mainnet Staking decides the node seats; at mainnet the Foundation backs a set of validators with its own GEN | **official** | GenLayer's Telegram channel, post 128 (links GenLayer's X post of 6 Nov 2026) |
| 1 Staking Point per GEN per day, no minimum, no weighting, from "THE DAY" (token arrival) to mainnet | **official, via quotation** | GenLayer X thread of 2 Nov 2026, as quoted by The Industry Spread (3 Nov) and reposts (4 Nov). x.com blocks automated reads, so I could not fetch the post itself |
| Unclaimed airdrop GEN counts as staked while locked | **official, via quotation** | same |
| Portal stake can be withdrawn at any time | **official, via quotation** | same. The thread does not say what a withdrawal does to points already earned |
| A live Portal leaderboard decides seats; winners start as validators backed by Foundation GEN | **official, via quotation** | same |
| Validator minimum 42,000 GEN, delegation minimum 42 GEN, 7-epoch unbonding | **official** | Technical Whitepaper v2 §6.6; docs (setup guide calls 42,000 "a protocol default, not a guaranteed current network setting") |
| Selection weight (0.6·self + 0.4·delegated)^0.5; strict majority of 5, 7, 11, … | **official** | docs staking page; whitepaper v2 §4 |
| **1,543 mainnet seats** | **reported** | airdrops.io Weekly Radar (Nov 21–27) and a community repost. Whitepaper v2 uses N = 1543 only as "the documented N = 1543 scenario" for appeal capacity and calls it "an illustrative capacity path". The docs say the active-set size is governance-configurable and give no number |
| **About a third of seats to early contributors with 42K GEN staked + 30 days on a Clarke node; smaller stakers enter a lottery** | **reported** | airdrops.io Weekly Radar only; not found in any GenLayer source I could read |
| Iván Raskovsky's X article "Clarke and Pre-Mainnet Staking, explained"; the 2 Dec newsletter | **not read** | x.com refused automated reads and I found no mirror. Nothing here depends on them |
| Accrual granularity, per-wallet vs per-person ranking, lottery ticket rule, holding requirement after award | **not stated** | treated as parameters |

So the study treats 1,543 seats and the one-third / lottery split as *assumptions* and also runs 514 and 3,000 seats. If GenLayer publishes different numbers, the conclusions that depend on them are marked below.

## 2. Boundary with earlier studies in this repository

I searched the other 80 folders in `research/` for "pre-mainnet", "staking point", "leaderboard" and "1,543". None of them studies how mainnet seats are *allocated*. The closest ones, and where this study stops:

- [`committee-capture`](../committee-capture/) measures committee capture on **Bradbury's existing 48 validators** under √stake selection, with stake taken from chain. This study asks the step before that: **who gets a seat at all** under the Pre-Mainnet Staking rule. It reuses only the general sampling formula (hypergeometric, strict majority), for a different set: equal-weight Foundation-backed seats.
- [`stake-economics`](../stake-economics/) and [`validator-earnings`](../validator-earnings/) cover inflation rewards and splitting gains **after** a validator is active. This study involves no rewards.
- [`staking-events`](../staking-events/) catalogues staking-contract event logs; no overlap.
- [`peer-prediction-scoring`](../peer-prediction-scoring/) scores validator votes; no overlap.
- [`mechanism-abm`](../mechanism-abm/) and [`pq-committee-vrf`](../pq-committee-vrf/) cover vote incentives and the committee draw. A VRF is mentioned here only as a recommendation for the seat lottery.

## 3. Questions, pre-registered

Committed before any simulation in [`prereg.json`](prereg.json) (SHA-256 in [`prereg.sha256`](prereg.sha256); its own commit precedes the results commit). **Result: 5 of 9 claims passed.** Each claim, its pre-registered test, and the outcome:

| Claim | Test | Outcome |
|---|---|---|
| P1: free splitting raises the top-10 seat share ≥ 10× over one wallet each (pure leaderboard) | median ratio ≥ 10 | **pass**, 52× |
| P2 (control): in a points-proportional lottery, splitting into 10 wallets changes expected seats < 5% for holders with 0.01% to 0.1% of points | ratio CI inside [0.95, 1.05] | **fail**: 1.04 (0.98 to 1.10) at 0.01%, and 1.64 (1.62 to 1.67) at 0.1% |
| P3: one ticket per wallet multiplies win odds by about k | ratio in [9, 11] for k = 10 | **pass**, 9.12 |
| P4: daily-snapshot accrual gives 24× points per GEN-hour for a 1-hour deposit; daily-minimum gives 0 | exact | **pass** |
| P5: under continuous accrual, late entry needs the same GEN-days | exact | **pass** |
| P6: Nakamoto coefficient (⅓ of seats) ≤ 25 at baseline, pure leaderboard with splitting | median | **pass**, 10 |
| P7: largest holder wins a 5-seat committee majority with probability > 1% | median, exact | **fail**: 0.88% |
| P8: a √-weighted lottery beats the split leaderboard, but splitting erases ≥ half the gain | top-10 share | **fail**: splitting into up to 100 wallets erased only 3.2% of the gain |
| P9 (null): equal stakes give Gini 0 and top-10 share 10/S under every rule | exact | **fail** for the three split-lottery rules (randomness gives some equal holders a second seat); pass for the other seven |

The failures tell us something. P2 shows that "proportional lottery, one seat per wallet" is split-neutral only for holders who expect well under one seat. Larger holders gain by splitting. P9's failure is lottery noise, not a code error: the leaderboard rules pass it exactly. P7 just misses its threshold, but the coalition numbers in §5 carry the security point.

## 4. Findings

### 4.1 Timing: points are capital-days, so the risk is in how they are read

- **Late entry is not an exploit under continuous accrual.** Reaching a fixed score needs the same GEN-days on any entry day (33,333 GEN for 30 days, or 1,000,000 GEN for the last day; P5). The real point is broader. Seats are bought with GEN-days, and GEN-days can be **rented** (borrowed GEN, or exchange-held GEN). The rule rewards capital that is *present*, not capital *committed* to the network.
- **The reading matters.** If points come from one reading of the balance per day, a deposit that is present only at the reading earns a full day's points: **24** times the points per GEN-hour of continuous accrual (P4). With a daily *minimum* balance it earns 0. Withdraw-anytime makes this cheap, because capital can leave right after the reading. I do not know which accrual GenLayer uses. This is a risk to rule out, not an observed problem.
- **After the award, nothing in the published rules keeps the winner's own GEN in place.** Seats are backed by Foundation GEN, and Portal stake is withdrawable at any time. A winner could therefore validate at mainnet with no own stake at risk. That is a design observation from the stated rules, not a simulation result.

### 4.2 Splitting and concentration

Baseline: 50,000 holders with Pareto(α = 1.3) stake from 500 GEN, 1,543 seats, 30 days, 200 stake draws per configuration. A plain leaderboard that seats the top 1,543 wallets, one wallet per holder, needs about **7,262** GEN held for 30 days. When holders split freely, it becomes D'Hondt apportionment of seats over holders' points. The price of a seat rises to about **18,460** GEN, only **462** holders get any seat, and the Gini coefficient among seat holders is **0.61**.

Why splitting concentrates seats beyond stake share: a leaderboard with free splitting gives each large holder roughly one seat per "cutoff" of points. It gives **nothing** to the long tail below the cutoff, and that tail holds most of the stake. So the top holders' share of *seats* exceeds their share of *stake*: 33.4% against 9.3% at baseline.

Sweep: pure leaderboard with free splitting (R1s), and the reported hybrid with rational splitting (R2):

| Configuration | Top-10 stake share | R1s top-10 seat share | R1s Nakamoto (⅓) | R2 top-10 seat share |
|---|---|---|---|---|
| Pareto α 1.1, N 10,000 | 26.0% | 49.2% | 4 | 18.7% |
| Pareto α 1.1, N 50,000 | 20.5% | 47.6% | 4 | 23.4% |
| Pareto α 1.3, N 10,000 | 14.1% | 34.4% | 10 | 10.9% |
| **Pareto α 1.3, N 50,000 (baseline)** | 9.3% | 33.4% | 10 | 9.9% |
| Pareto α 1.6, N 10,000 | 6.3% | 20.1% | 33 | 5.5% |
| Pareto α 1.6, N 50,000 | 3.3% | 19.6% | 34 | 3.6% |
| Pareto α 2.0, N 10,000 | 2.8% | 10.9% | 88 | 3.3% |
| Pareto α 2.0, N 50,000 | 1.3% | 10.8% | 89 | 1.8% |
| Lognormal σ 1.5 | 2.0% | 8.2% | 100 | 5.4% |
| Lognormal σ 2.5 | 12.7% | 26.0% | 18 | 16.0% |
| Baseline, 514 seats | 8.8% | 43.0% | 6 | 18.3% |
| Baseline, 3,000 seats | 8.9% | 27.7% | 17 | 7.3% |
| Baseline, 10% of 42K holders on Clarke | 8.5% | 31.4% | 12 | 8.6% |
| Baseline, all 42K holders on Clarke | 9.6% | 34.7% | 10 | 14.6% |

Raw medians and 95% ranges for every rule are in [`data/results.json`](data/results.json) (`summary`). Across every distribution tested, the free-split leaderboard gives the top 10 between about 2× and 8× their stake share.

Other rules at baseline, everyone splitting rationally: the hybrid gives the top 10 **9.9%** of seats with a Nakamoto coefficient of **215**. A √-weighted lottery gives them **1.7%**, but only because I capped splitting at 100 wallets per holder (§4.4). An enforced cap of 3 seats per entity gives Nakamoto **172**; a cap of 10 gives **57**.

### 4.3 The lottery: fairness for small stakers

In the baseline only 158 holders (median) have 42,000 GEN or more, so most people can reach a seat only through the lottery. This is the reported hybrid's lottery for the remaining seats (1,543 − 514 = 1,029), tickets in proportion to points, one seat per wallet, baseline holders. It shows a single-wallet holder's chance of at least one seat (20,000 draws per level; Wilson intervals in [`data/results.json`](data/results.json)):

| Stake held all 30 days | 100 GEN | 1,000 GEN | 10,000 GEN | 42,000 GEN | 250,000 GEN |
|---|---|---|---|---|---|
| Chance of a seat | 0.14% | 1.2% | 11.4% | 40.2% | 95.1% |

So about 1,000 GEN gives a 1% chance, about 10,000 GEN gives 10%, and a validator-minimum holding gives about 40%. A proportional lottery is roughly fair per GEN for small holders. Large holders are capped by "one seat per wallet", and that cap is exactly what splitting removes (P2: ×1.64 at 0.1% of points). A one-ticket-per-wallet lottery is worse: 10 wallets give 9.12× the odds (P3), so it rewards wallet count, not stake.

### 4.4 Square-root weighting does not survive free identities

√-weighting helps small holders only if each person has one identity. That is the standard assumption of quadratic voting (Lalley and Weyl 2018), and Douceur (2002) explains why it fails without a certifier. Here, splitting into up to 100 wallets erased only 3.2% of the √ lottery's advantage (P8 failed). But an entrant who splits into 1,543 wallets still takes 4.8% of seats with 5% of stake: close to proportional, so the advantage over linear disappears. √-weighting is therefore no defence against a determined splitter. It only helps against casual ones.

### 4.5 Consequence for committee capture

At mainnet every Foundation-backed seat carries the same weight, if the Foundation backs winners equally, since docs weight is (0.6·self + 0.4·delegated)^0.5. A committee is then a draw without replacement from the seats. The probability that a coalition holds a strict majority is a hypergeometric tail, which I compute exactly. This is the same formula as Buterin's Sharding FAQ and OmniLedger's finite-pool analysis, and it is checked with exact rational arithmetic in `verify.py`.

- **Holders already in the set (baseline, free splitting):** the top-10 coalition holds a majority of a 5-seat committee in **21.1%** of committees. It holds the 5 *and then* a fresh 7-seat appeal committee in **3.7%**. The single largest holder does it in **0.88%** of committees.
- **A new entrant, by share of total stake** (50 stake draws, medians; [`data/results.json`](data/results.json) `attacker`):

| Entrant's stake share | 1% | 5% | 10% |
|---|---|---|---|
| Seats, free-split leaderboard | 8.6% | 34.8% | 55.2% |
| Majority of 5, free-split leaderboard | | 23.2% | 59.6% |
| Majority of 5 then 7 | | 4.5% | |
| Seats, reported hybrid (entrant splits) | | 8.4% | 17.7% |
| Majority of 5, reported hybrid | | 0.50% | 4.1% |
| Seats, cap of 3 per entity (enforced) | | 3 | |

These are probabilities of holding a committee majority, not of a wrong result being finalized: appeals, the tribunal and honest disagreement all sit in between. The model also assumes equal backing. If the Foundation backs winners in proportion to points, concentration in *weight* is higher than in *seats*.

## 5. Recommendations, with measured effect

1. **Accrue points on each day's minimum balance, not on one reading.** Effect: the 1-hour-deposit advantage goes from 24× to 0 (§4.1). It costs nothing and is invisible to honest stakers.
2. **Require winners to keep their own stake locked from award until some epochs after mainnet**, for example the 7-epoch unbonding period or longer. Effect: seats come with own capital at risk instead of Foundation GEN alone, and capital rented only for the leaderboard becomes expensive. This is not simulated; it follows from the published rules.
3. **Do not run a pure top-N wallet leaderboard.** If seats go by rank, cap seats per verified entity. Effect at baseline: the Nakamoto coefficient (⅓ of seats) rises from 10 to 172 with a cap of 3, or 57 with a cap of 10. A 5%-stake entrant is held to 3 seats. A cap is only as good as the entity check behind it. Unenforced, it is the free-split row.
4. **For the lottery, use tickets in proportion to points, drawn from a public randomness source** (a VRF or a committed beacon) so that nobody can grind the draw. Never use one ticket per wallet: that multiplies odds by wallet count (9.12× for 10 wallets). Effect: the hybrid cuts a 5%-stake entrant from 34.8% to 8.4% of seats.
5. **Make each seat cost something that does not scale with splitting**: one Clarke node with its own uptime record per seat, as in the reported 30-day rule. Each extra seat then needs another running node, which is a per-seat cost that capital alone cannot buy.
6. **Publish the rules that are still unstated**: seat count, accrual method, what a withdrawal does to points, per-wallet or per-person ranking, and the lottery's ticket rule. Each of them moves the numbers above.

## 6. The strongest counter-argument, and limitations

**Counter-argument.** The leaderboard may be only an *eligibility* signal. The Foundation decides whom it backs, can check identities off-chain, can refuse obvious clusters of wallets, and can withdraw its delegation. Running each extra seat also costs real money: a server, LLM API credits and uptime. On that reading, the free-split rows describe a rule nobody intends to run. I agree that this is the likeliest outcome. The point of the study is to show *how much* depends on those discretionary checks, so that they get written down: with no entity check, a holder with 5% of stake can take about a third of the seats.

**Limitations.**
- The stake distribution is assumed (Pareto and lognormal, swept), not observed. GEN holdings at THE DAY are not public yet.
- 1,543 seats and the one-third / lottery split are reported, not official (§1).
- "Rational splitting" assumes every holder splits optimally. Real behaviour lies between the honest and split columns.
- Committee results assume equal per-seat weight and that a coalition always votes together.
- Fairness and attacker figures use the baseline only, with 8 and 50 stake draws respectively. Their ranges reflect stake draws, not every modelling choice.
- Nothing here is observed on chain. It is a model of a rule, for use before the rule is final.

## 7. Reproduce

```
pip install numpy scipy        # tested with numpy 2.x, scipy 1.x
python reproduce.py            # about 10 minutes on 2 cores; --no-sim re-checks the existing results
python verify.py               # independent check only
```

`reproduce.py` checks the pre-registration hash, reruns every simulation with the seeds in `prereg.json`, evaluates the pre-registered claims ([`data/claims.json`](data/claims.json)), and confirms that every number in this README is present in [`data/headline.json`](data/headline.json). It then runs `verify.py` and writes [`MANIFEST.json`](MANIFEST.json) (SHA-256 of every file). `verify.py` imports nothing from `seats/`. It redraws the baseline stakes from the seed spec, recomputes the leaderboard and cap allocations with a heap-based D'Hondt instead of a cutoff search, recomputes every committee probability with exact integer combinatorics, re-derives the accrual and lottery arithmetic, and re-estimates the lottery split effect with a different sampler ([`data/verify_report.json`](data/verify_report.json)).

Files: `prereg.json`, `prereg.sha256`, `seats/model.py` (rules and metrics), `seats/run.py` (experiments), `reproduce.py`, `verify.py`, `data/sources.json`, `data/results.json`, `data/claims.json`, `data/headline.json`, `data/verify_report.json`, `MANIFEST.json`.

Method sources: Balinski and Young, *Fair Representation* (D'Hondt/Jefferson); Efraimidis and Spirakis (2006), weighted sampling without replacement; Buterin, Sharding FAQ, and Kokoris-Kogias et al., OmniLedger (IEEE S&P 2018), committee tail probabilities; Douceur (2002), the Sybil attack; Lalley and Weyl (2018), quadratic voting; Srinivasan and Lee (2017), Nakamoto coefficient.
