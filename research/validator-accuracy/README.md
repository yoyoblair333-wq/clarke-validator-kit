# What five-seat vote splits can and cannot say about validator agreement and committee size on GenLayer

**This study looks at how votes split in five-seat rounds on GenLayer's Bradbury testnet; it does not rate any individual validator. Of 4,731 rounds in which all five validators voted, 4,640 were unanimous agree, and 50 had two or more disagree votes, of which 20 were accepted 3–2. To ask what those splits imply, I fitted simple statistical models that sort rounds into a class where validators mostly agree and a class where they mostly disagree. In the models tried, a five-seat majority accepts roughly a third to over a half of the rounds in the mostly-disagree class, and adding seats lowers that slowly. These are scenarios, not measurements: the classes are inferred from voting patterns, the simplest model is rejected by the data, and no transaction's correctness was checked.**

## Key numbers

| | Bradbury | Retired deployment (d3) |
|---|---|---|
| Five-seat rounds with five agree/disagree votes (used for the main fit) | 4,731 | 19,108 |
| Five-seat rounds with at least one timeout (used in the timeout analysis) | 214 | 2,519 |
| Share of rounds where all five agreed | 98.1% | 97.2% |
| Sensitivity: P(agree) in class A | 99.84% (99.79–99.90) | 99.76% (99.73–99.79) |
| Specificity: P(disagree) in class N | 58.9% (48.2–68.1) | 71.2% (67.8–74.5) |
| Share of rounds in class N (model estimate) | 1.16%, about 55 rounds | 1.66%, about 318 rounds |
| Majority of five accepts a round in class N (two-class model) | 33.6% (18.9–53.5) | 14.8% (10.9–19.3) |
| Same, under the correlated and three-class readings | 36.3% and 57.8% | 20.9% and 45.8% |
| Rounds where the majority outcome is not the model's most likely class | 20 (0.42%) | 88 (0.46%) |
| Fit of the two-class model, G² on 2 df | 24.5 (p = 5 × 10⁻⁶) | 144.9 (p = 3 × 10⁻³²) |
| Pairwise correlation left inside class N | 0.11 | 0.16 |
| Class-N acceptance at five seats if two disagree votes reject, two-class model | 9.6% (3.9–21.1) | 2.6% (1.7–4.0) |
| Same, under the correlated and three-class readings | 15.1% and 28.8% | 7.9% and 24.7% |
| Class-N acceptance by a majority of thirteen, independent / correlated / three-class (model projection; no committee of that size was observed) | 25.4% / 33.3% / 65.4% | 5.1% / 17.3% / 52.1% |

Intervals in brackets are 95% bootstrap intervals. They treat rounds as independent draws and may be miscalibrated, probably too narrow, if rounds cluster by contract or time, which these counts cannot show. Every modelled row is a scenario inside a model: the two-class model is rejected on both networks (the G² row), and the correlated and three-class readings are alternatives, not better-supported estimates.

Date: December 3, 2026. Data: aggregates already in this repository from chain 4221 (Bradbury and the retired third deployment, "d3"); the chain was not queried for this study. Code: [`fit.py`](fit.py) (standard library and numpy, fixed seeds, under a minute). The two networks are fitted separately throughout and never pooled. **Terms.** The models sort rounds into class A (validators mostly agree) and class N (validators mostly disagree). I use those letters, and "class-N acceptance rate" (a majority agrees in a class-N round) and "class-A rejection rate" (a majority disagrees in a class-A round), instead of "acceptable", "false accept" and "false reject", because those words would imply a verified outcome and none was verified. "Sensitivity" is the model's rate of agreeing in class A and "specificity" its rate of disagreeing in class N; neither is accuracy against a known answer. Some data files keep the older names in their column headers (`false_accept_...`, `share_acceptable`); they mean the same class-based quantities. Every number below is in [`data/`](data/); the headline values are in [`data/summary.json`](data/summary.json).

## Summary

1. **In the model, validators almost never disagree in class A, and agree a large share of the time in class N.** Sensitivity is above 99.7% on both networks. Specificity is 59% on Bradbury and 71% on d3. Within the model a single disagree vote is therefore strong evidence about the class and a single agree vote is weak evidence. Whether the leader's result in a class-N round was in fact incorrect is not something this study can check.
2. **Within the model, a threshold below a majority separates the classes better.** With sensitivity near 1, two disagree votes out of five are rare in class A (the model's class-A rejection rate at that threshold is 0.0025% on Bradbury). All of the gain from accuracy-weighted voting in section 3 comes from the lower threshold; weighting validators by their accuracy changes nothing measurable. The size of the gain depends on the class structure: at five seats on Bradbury the class-N acceptance rate at a threshold of two is 9.6%, 15.1% or 28.8% under the three readings.
3. **In these models committee size moves the class-N acceptance rate slowly.** Under independence each seat added between 5 and 13 lowers the Bradbury class-N acceptance rate by about one percentage point. If the correlation measured within class N at five seats is carried to larger committees, the rate falls from 36% at five seats to 33% at thirteen. That is a projection from models that are themselves rejected at five seats; the repository has no first-round data at any other size to test it, and what happens beyond thirteen depends on an assumed shape (section 3).
4. **The two-class picture is too simple, and the data cannot say what replaces it.** A three-class model (mostly agree, split, mostly disagree) reproduces the table on both networks, but it has as many parameters as the table has degrees of freedom, so reproducing the table is automatic and not a test, and on Bradbury it does so only by putting one class at a disagree rate of exactly 100%. I use it as an alternative structure, not as better-fitting evidence. On Bradbury a model with no classes at all, only a per-round propensity to disagree, fits about as well. Which rounds had an incorrect result is not something vote counts can settle.
5. **Per-validator accuracy is not estimable from what is in the repository.** I report how often each named validator disagrees in contested rounds (a strictness shift) and, for each address, how often it disagrees when most of its committee does, with intervals. Neither is an accuracy. I do not estimate a sensitivity and specificity pair per validator, and nothing here ranks validators by correctness.

## What data exist, and which model I could fit

I looked for per-round, per-validator vote records (round, validator, vote, leader, deployment) in the `data/` folders of [vote-independence](../vote-independence/), [speed-vs-dissent](../speed-vs-dissent/), [full-history](../full-history/), [bradbury-consensus](../bradbury-consensus/), [validator-reliability](../validator-reliability/), [consensus-timing](../consensus-timing/) and [appeal-economics](../appeal-economics/). None holds them. What is there:

| File | What it holds | Rows used |
|---|---|---|
| `vote-independence/data/stats.json` | Five-seat rounds: counts of rounds by number of disagree votes (0–5), by number of timeouts (0–5), and the contested splits with no timeout | 4,945 Bradbury rounds, 21,627 d3 rounds |
| `vote-independence/data/contested.json` | Per validator name: votes cast in contested five-seat rounds (rounds with at least one agree and one disagree vote) and how many were disagree | 43 names per network (461 and 3,590 votes) |
| `speed-vs-dissent/data/against_majority_bradbury.csv`, `against_majority_retired.csv` | Per validator address: seats where most of the other committee members dissented, and the validator's own vote | 44 and 58 addresses (133 and 3,820 votes cast) |
| `full-history/data/stats.json` | Appeal counts and outcomes | context only |

From the first file I rebuilt the exact table of complete rounds by split ([`data/inputs_split_counts.csv`](data/inputs_split_counts.csv)). Rounds with zero timeouts and k disagree votes, k = 0 to 5: Bradbury 4,640 / 41 / 20 / 14 / 4 / 12; d3 18,569 / 227 / 88 / 56 / 55 / 113. The reconstruction is exact arithmetic on that file: the four contested splits with no timeout and the unanimous-disagree count are given, and unanimous agree is the number of rounds with no timeout minus those five (4,731 − 91 = 4,640; 19,108 − 539 = 18,569). For rounds with a timeout I know how many disagree votes they had but not the joint count of disagrees and timeouts.

**Vote codes.** I did not re-derive them. [full-history](../full-history/) checked vote types against round results: types 1 and 2 (finished with return, finished with error) count as agree, 3 is timeout, 4 is disagree. [speed-vs-dissent](../speed-vs-dissent/) gives the same reading, calls it an inference from the node API's execution-result codes, and notes that one genlayer-js table labels the codes differently. A round, per vote-independence, is the set of reveals for one transaction up to the last vote. If that mapping is wrong, everything here is wrong with it.

**What that allows.**

- *Fitted exactly:* the special case of the Dawid-Skene model in which every validator has the same sensitivity and specificity. That special case is a mixture of two binomial distributions for the number of disagree votes in a round; it is not the per-rater model the name usually refers to. With shared rates the number of disagree votes in a round is a sufficient statistic, so the split table loses nothing.
- *Fitted under a constraint:* one strictness parameter per named validator, from contested-round counts.
- *Not estimable:* a separate sensitivity and specificity per validator; pairwise residual correlation for specific pairs; anything by leader, since no file ties votes to the leader.
- *Not joinable:* the per-name and per-address files, because no file in the repository maps one to the other.

## 1. The published method

**Dawid and Skene (1979).** "Maximum Likelihood Estimation of Observer Error-Rates Using the EM Algorithm", *Applied Statistics* 28(1), 20–28. The paper is paywalled; I read its abstract on IDEAS/RePEc and the model as set out in the Stan User's Guide, which gives the marginal likelihood below and says Dawid and Skene derive the same per-item equation as their equation 2.7 for the E-step. Each item has an unobserved category (a latent class; the paper calls it the true category) drawn with prevalence π. Each rater j has a response distribution for every latent class (a confusion matrix; for two categories, a sensitivity and a specificity). Given the latent class, raters respond independently. The likelihood of an item is the sum over categories of the prevalence times the product of each rater's response probability. EM (expectation-maximisation) alternates between the posterior probability of each item's category and re-estimating the prevalence and confusion matrices from those posteriors. Nothing in the model needs ground truth; it also means the latent class is defined only by the pattern of agreement among raters.

**Whitehill, Ruvolo, Wu, Bergsma and Movellan (2009)**, "Whose Vote Should Count More" (NeurIPS; the GLAD model), which I read in full. The probability that labeler i is correct on item j is 1 / (1 + exp(−αᵢβⱼ)), where αᵢ is the labeler's ability and 1/βⱼ the item's difficulty, fitted by EM with a gradient step. It is a different formulation from Dawid-Skene, not that model plus one parameter: labeler expertise and item difficulty are estimated jointly through one logistic term, where Dawid-Skene gives each rater a full response table and has no item term. In the paper's simulation with item difficulty (averages over 20 runs) the error was 4.5% for GLAD, 8.4% for Dawid-Skene and 11.2% for majority vote. My two-class fit has no item term. Section 2 shows that fit is rejected, but the rejection does not show that item difficulty is the cause; unequal validators, node failures and clustering of rounds would also produce it.

**Condorcet's jury theorem.** As stated in the Stanford Encyclopedia of Philosophy entry "Jury Theorems": if voters are correct independently (unconditionally, not just given the facts of the case) and with the same probability above one half, the probability that a majority is correct increases with (odd) group size and tends to 1. Each extension below changes one of those assumptions and keeps the others, and none of them, as reported in the sources I opened, gives a numerical error floor from a pairwise correlation alone. The floors in section 3 come from the shape I assume for the shared component, and section 3 shows them moving when the shape changes.

**Heterogeneous voters.** This paragraph and the next two describe Boland, Nitzan and Paroush, and Ladha from secondary summaries, not from the papers. I did not open Boland (1989, *The Statistician*). Kanazawa (1998), which I did open, reports Boland's result as: the theorem's conclusion holds for a group of n voters with unequal competences when the mean competence exceeds 1/2 + 1/(2n). The SEP entry adds that without equal competence the majority's reliability need not increase with size.

**Optimal weights.** I did not open Nitzan and Paroush (1982, *International Economic Review*) or Shapley and Grofman (1984, *Public Choice*). Berend and Kontorovich (2013, arXiv:1312.0451), which I did open, state the Nitzan-Paroush result: with independent votes, known competences pᵢ and equal prior odds, the optimal rule is a weighted majority with weights log(pᵢ / (1 − pᵢ)), which is the naive-Bayes rule. That formula assumes each voter is equally likely to be right in either state. When the two error rates differ, as they do here, the optimal rule needs a separate likelihood ratio for an agree vote and for a disagree vote; that is the "Bayes rule" in section 3. The Wikipedia "Jury theorem" page gives the same formula and says Shapley and Grofman analyse how dependence between voters changes the optimal rule; I rely on it only for that attribution. I also read the abstract of Nitzan and Paroush (1984, *Theory and Decision*), which states that independent voting is always at least as good as any pattern of dependence.

**Correlated votes.** I did not open Ladha (1992, *American Journal of Political Science*); the two IDEAS records I opened for his related papers carry no abstract. Kanazawa (1998) summarises the result as: the theorem still holds as long as the votes are not too correlated, and refers to Ladha for the bound. The SEP entry explains why votes are typically correlated (voters share evidence and context, which are common causes) and gives the conclusion I use in section 3: when votes are independent only conditional on the shared facts, a growing group converges on what the facts support, not on the truth: "the group cannot beat the facts."

## 2. The same measurement on GenLayer

**Model.** Each round has a hidden class, A or N. The classes are defined by the fit and nothing else: A is the class in which validators mostly agree, N the one in which they mostly disagree. Every validator agrees with probability s (sensitivity) in class A and disagrees with probability c (specificity) in class N, independently of the others given the class. The share of class A is π. I fitted π, s and c by EM from 50 random starting points per network with fixed seeds ([`data/em_restarts.csv`](data/em_restarts.csv)). Five exchangeable votes give six possible splits, so the table has five free proportions; this model uses three parameters and leaves two degrees of freedom to test it, and the test below rejects it. The estimates in this section are therefore the best values inside a model the data do not support, and "sensitivity" and "specificity" are that model's parameters, not rates measured against known outcomes. Intervals are the 2.5th and 97.5th percentiles over 2,000 bootstrap resamples of rounds ([`data/bootstrap_ci.csv`](data/bootstrap_ci.csv)).

### Estimates

| | Bradbury | d3 |
|---|---|---|
| Share of rounds in class A, π | 98.84% (98.46–99.14) | 98.34% (98.15–98.53) |
| Sensitivity, s | 99.84% (99.79–99.90) | 99.76% (99.73–99.79) |
| Specificity, c | 58.9% (48.2–68.1) | 71.2% (67.8–74.5) |
| Overall accuracy of one vote, πs + (1 − π)c | 99.37% (99.12–99.53) | 99.29% (99.20–99.37) |

Overall accuracy is dominated by the 98% of rounds in class A and should be read against the trivial rule that always agrees, which scores 98.84% on Bradbury and 98.34% on d3 by the same measure (it is right whenever the round is in class A). The fitted validator is about half a point (Bradbury) and one point (d3) above a rule that checks nothing, so overall accuracy says little; the informative quantity is the specificity.

### Posterior class by vote split

The model's probability that a round is in class N, given its split ([`data/posterior_by_split.csv`](data/posterior_by_split.csv)):

| Split (agree–disagree) | Majority outcome | Bradbury rounds | P(N) | d3 rounds | P(N) |
|---|---|---:|---:|---:|---:|
| 5–0 | accept | 4,640 | 0.01% | 18,569 | 0.003% |
| 4–1 | accept | 41 | 11.2% | 227 | 3.4% |
| 3–2 | accept | 20 | 99.1% | 88 | 97.3% |
| 2–3 | reject | 14 | 100.0% | 56 | 100.0% |
| 1–4 | reject | 4 | 100.0% | 55 | 100.0% |
| 0–5 | reject | 12 | 100.0% | 113 | 100.0% |

The majority outcome and the model's most likely class differ in exactly the 3–2 rounds: 20 on Bradbury (0.42% of rounds) and 88 on d3 (0.46%). Adding the 4–1 rounds in proportion to their posterior gives an expected share of 0.53% (0.30% to 0.91%) on Bradbury and 0.49% (0.38% to 0.61%) on d3. The reason is arithmetic: with sensitivity 99.84%, two or more of five validators objecting to a class-A round is expected in about 2.5 of every 100,000 class-A rounds, so the model reads any 3–2 as a class-N round that three validators let through.

### Fit against simpler and richer models

G² is the likelihood-ratio statistic against the observed table; lower is better and 0 is a perfect fit ([`data/model_fits.csv`](data/model_fits.csv)).

| Model | Parameters | Bradbury G² (df) | d3 G² (df) |
|---|---:|---:|---:|
| One class, one disagree probability | 1 | 845.2 (4) | 6,182.9 (4) |
| Two classes, one accuracy (s = c) | 2 | 326.2 (3) | 1,314.9 (3) |
| Two classes, sensitivity and specificity | 3 | 24.5 (2) | 144.9 (2) |
| Three classes (Bradbury: one rate at the boundary) | 5 | 0.07 (0) | 0.00 (0) |
| No classes; a per-round disagree propensity (beta-binomial) | 2 | 6.4 (3) | 26.9 (3) |

The p-values in the summary table compare G² with a chi-square distribution, which is an approximation when expected counts are small, as several are here. I checked it by parametric bootstrap: 1,000 tables per network simulated from the fitted two-class model with the same number of rounds, each refitted ([`data/summary.json`](data/summary.json), `g2_parametric_bootstrap`). The 95th percentile of simulated G² was 6.3 on Bradbury and 5.9 on d3 (chi-square: 5.99), the largest simulated values were 12.0 and 11.6, and none reached the observed 24.5 or 144.9, so p is below 0.001 on both by this method too. Both calculations treat rounds as independent. If rounds cluster by contract or by time, G² is inflated and both p-values are too small; the repository's counts carry no round identifiers, so I could not address that, and it remains open.

A single shared accuracy is rejected against separate sensitivity and specificity (likelihood ratio 301.7 on Bradbury and 1,170.0 on d3, 1 df). The one-accuracy fit returns 99.5% and 99.4%, which describes only the agreeable majority of rounds.

The two-class model is itself rejected. To illustrate where the misfit sits (this locates it and does not explain it): the model predicts 3.9 unanimous-disagree rounds on Bradbury where there were 12, and 13.6 rounds at 1–4 where there were 4. On d3 it predicts 58 unanimous-disagree rounds against 113.

The three-class row is not a test. Five parameters for five degrees of freedom reproduce any such table, so its G² near zero is automatic, and on Bradbury one of its rates sits on the boundary (exactly 100%), where AIC and the usual large-sample approximations do not hold. It is in the table as an alternative structure only.

### Identifiability checks

Two questions are separate here. **Are the mixture parameters identified?** Yes, up to the naming of the classes. With exchangeable seats, the six split counts are determined by the first five moments of the round-level disagree probability under whatever mixing distribution is assumed. A two-class model makes that probability a two-point distribution, which has three parameters and is fixed by its first three moments when the two rates differ and both classes have positive share. So three votes per round are enough, five are more than enough, and the two spare moments are the two degrees of freedom of the fit test. The same count says three classes (five parameters) need five votes, which is exactly what the table has, with nothing left to test. **Is correctness identified?** No. Nothing in vote counts says which class holds the right results, or whether the classes line up with right and wrong at all. The checks below (restarts, profile) show that the numerical optimum is stable; they are not evidence on either question.

- **Label switching.** The likelihood is unchanged if the classes swap names (π → 1 − π, with the two disagree probabilities exchanged). Of the 50 EM runs, 31 on Bradbury and 21 on d3 ended at the mirror-image solution; all 50 reached the same log-likelihood on each network. I call the class with the lower disagree rate class A. That is a convention: the data cannot say that the common class is the correct one. The bootstrap applies the same convention to every resample.
- **Boundary solutions.** The two-class estimates are interior (no rate at 0 or 1) on both networks. The three-class fit on Bradbury is not: the mostly-disagree class has a disagree rate of exactly 100%, which is why its G² is 0.07 and not 0, and a boundary solution invalidates AIC (a fit score that penalises parameters; lower is better) and the large-sample approximations behind its interval, so I do not rely on either for that fit.
- **Likelihood profile for specificity** ([`data/profile_specificity.csv`](data/profile_specificity.csv)). Fixing c on a grid from 0.30 to 0.99 and maximising over π and s, the 95% profile interval is 0.52 to 0.66 on Bradbury and 0.69 to 0.73 on d3. Twice the log-likelihood drop is 5.1 at c = 0.50 and 167.8 at c = 0.95 on Bradbury. I expected unanimity-dominated data (98.3% of Bradbury rounds are unanimous one way or the other) to leave the profile flat. It is not flat. Every round enters the likelihood, the 4,640 unanimous-agree rounds included (they fix the class share and the sensitivity), but the specificity is determined almost entirely by how the 91 other rounds are spread across the splits, and within this model that spread is informative.
- **That precision is conditional on a model the data reject.** Specificity is weakly identified in a different sense: it depends on the class structure. In the three-class fit below, the single 59% splits into a class where validators disagree 40% of the time and a class where they disagree essentially always. On Bradbury the classless beta-binomial fits with G² = 6.4 on 3 df (p = 0.095) and an AIC of 1,161.7 against 1,181.8 for two classes (the three-class value, 1,161.4, is in the data file but is not valid at a boundary solution). So Bradbury's vote counts do not establish that there are discrete classes at all. On d3 the classless model is rejected (p = 6 × 10⁻⁶).

### Is anything left after conditioning on the class?

Conditional independence means that once the class is known, one validator's vote tells nothing about another's. With shared rates I can test it only for an average pair ([`data/residual_correlation.csv`](data/residual_correlation.csv)).

| Pairwise correlation of disagree votes | Bradbury | d3 |
|---|---:|---:|
| Raw, no conditioning | 0.51 | 0.63 |
| Within class A (posterior-weighted) | 0.001 | 0.003 |
| Within class N (posterior-weighted) | 0.11 | 0.16 |
| Within class N, if that is the three-class fit's split and mostly-disagree classes together | 0.20 | 0.31 |

The latent class absorbs most of the raw correlation: complete Bradbury rounds contain 206 pairs of disagree votes, where independent voting at the pooled rate predicts 3.3 and the two-class model predicts 191.3 (d3: 1,716, 38.5 and 1,613.0). [vote-independence](../vote-independence/) reported the same excess over independence (239 against 4.8 on all Bradbury five-seat rounds) and read it as dissent being "mostly a property of the transaction"; this fit puts a number on "mostly". What remains is concentrated in class N, where the correlation is 0.11 to 0.16. The posterior-weighted figures are biased toward zero because the same fit that assigns the classes is trying to explain the correlation, so I do not treat them as upper bounds, and I give the three-class figures as an alternative. I have no proof that they are lower bounds either.

vote-independence also found two specific pairs on d3 that agree or oppose more than their strictness predicts. I cannot test pair-level residuals without per-round votes.

**The three-class fit.** Classes ordered by disagree probability ([`data/summary.json`](data/summary.json), `three_class`; intervals from 500 bootstrap resamples):

| Class | Bradbury share | P(disagree) | d3 share | P(disagree) |
|---|---:|---:|---:|---:|
| Mostly agree | 98.52% | 0.11% | 97.84% | 0.16% |
| Split | 1.24% (0.85–2.14) | 39.6% (24.6–49.9) | 1.34% (1.07–1.87) | 36.5% (25.5–46.0) |
| Mostly disagree | 0.24% (0.11–0.48) | 100% (90.0–100) | 0.83% (0.65–0.99) | 93.2% (89.5–96.6) |

The two networks agree closely on the split class: a little over 1% of rounds, in which each validator disagrees a bit less than 40% of the time. This model has as many parameters as the table has degrees of freedom, so its fit is automatic and proves nothing, and on Bradbury the mostly-disagree class sits at the 100% boundary, which invalidates AIC and the usual approximations; 36 of 50 restarts on Bradbury and 46 of 50 on d3 reached its maximum, and the others stopped at lower local optima. I use it as one description of what the residual correlation could be: class-N rounds are of two kinds, and in one of them validators are close to a coin toss that leans toward agreeing.

The address-level proxy from speed-vs-dissent is consistent with the mostly-disagree class: when most of the rest of a committee dissented, validators dissented in 99 of 133 votes on Bradbury (74%, 95% Wilson interval for a proportion 66% to 81%) and 3,557 of 3,820 on d3 (93.1%).

### Timeouts

The main fit drops rounds with a timeout, which is valid if timeouts are unrelated to the class and the vote. To check, I fitted all five-seat rounds (4,945 and 21,627) with three responses (agree, disagree, timeout) in two versions: timeouts at one rate regardless of class, which is the "missing at random" assumption, and timeouts at a class-specific rate ([`data/timeouts_three_response.csv`](data/timeouts_three_response.csv)). Because the joint count of disagrees and timeouts per round is not in the repository, both are fitted to an 11-cell table: the six complete-round splits, and rounds with a timeout by number of disagree votes.

| | Bradbury | d3 |
|---|---:|---:|
| Timeout rate per seat, class A / class N | 0.8% / 5.9% | 2.0% / 18.0% |
| Likelihood ratio, class-specific against common rate (1 df) | 32.8 | 811.2 |
| Sensitivity among votes cast: complete rounds / missing at random / third response | 99.84 / 99.82 / 99.84% | 99.76 / 99.57 / 99.76% |
| Specificity among votes cast: complete rounds / missing at random / third response | 58.9 / 59.3 / 57.1% | 71.2 / 67.8 / 60.8% |
| Rounds with two or more timeouts: observed / predicted by the third-response fit | 46 / 5.5 | 609 / 264.6 |

A common timeout rate across the two classes is rejected: in the fit, timeouts are seven to nine times as frequent in class-N rounds. That does not establish the mechanism (slow transactions, node failures and the class itself are not separated). On Bradbury this barely moves the estimates. On d3 the specificity among votes cast falls from 71% to 61%, and if a timeout is counted as failing to reject, the chance that a seat rejects a class-N round is 50%. Neither version reproduces the clustering of timeouts ([`data/timeouts_margin_check.csv`](data/timeouts_margin_check.csv)), which agrees with vote-independence's finding that some transactions are slow for everyone. The timeout fits are themselves rejected (G² = 29.8 and 377.5 on 5 df), so I use them only for the direction of the effect.

### Per-validator estimates

**Strictness, by name** ([`data/validator_strictness.csv`](data/validator_strictness.csv)). `contested.json` gives one ratio per validator, the share of its contested-round votes that were disagree. One ratio cannot identify two parameters, so I imposed a constraint: validator j's log-odds of disagreeing are the network baseline plus a shift δⱼ, the same shift in both classes. A positive shift is a stricter validator: lower sensitivity, higher specificity. The other four seats are treated as average validators, and the shifts are shrunk toward a common mean with a normal prior whose spread is estimated from the data. Intervals are 95% posterior intervals given the round-level fit; they are not bootstrap intervals, because I cannot resample rounds for per-validator counts.

| | Bradbury | d3 |
|---|---:|---:|
| Validators | 43 | 43 |
| Contested votes / disagree | 461 / 166 | 3,590 / 1,428 |
| Spread of shifts, σ (log-odds) | 0.48 | 0.52 |
| Likelihood ratio against no spread (one shared strictness); p from the 50:50 boundary mixture | 1.9 (p = 0.085) | 46.0 (p = 6 × 10⁻¹²) |
| Specificity implied by the constraint, lowest to highest validator | 49% to 73% | 46% to 93% |
| Sensitivity implied by the constraint, lowest to highest validator | 99.70% to 99.90% | 98.70% to 99.92% |

The null hypothesis of no spread puts the variance on the edge of its range, so the reference distribution for the likelihood ratio is an equal mixture of zero and a chi-square on 1 df; the p-values above already use it (half the plain chi-square tail), and no correction was needed. On d3 validators clearly differ; on Bradbury the counts are too small to say (the largest is 27 votes). This matches vote-independence's chi-square tests on the same file. The implied sensitivities and specificities follow from the constraint and are not measurements of any validator's accuracy. If strict validators are strict because they run a better check, their sensitivity need not be lower, and the file cannot tell the two apart. The file lists every validator with its interval; I do not single any out, and a high or low shift is not evidence of misconduct or of inaccuracy: it says how often a validator disagreed in contested rounds, nothing about whether it was right.

**Specificity proxy, by address** ([`data/validator_specificity_proxy.csv`](data/validator_specificity_proxy.csv)). For each address, the share of its votes that were disagree in seats where most of the other committee members dissented, with a Wilson interval. This is the majority-vote estimate that Dawid-Skene starts from, applied to one cell. On d3, 49 addresses have at least 15 such votes; their median is 95.5%. No Bradbury address has 15 such votes, so the Bradbury rows are not usable individually. These d3 counts include appeal rounds and the 43-to-49-seat rounds that followed successful appeals, so they describe a different mix of rounds from the five-seat fit.

## 3. Committee size

Both models used for these projections, the independent two-class fit and the common-shock version, are rejected on the five-seat table, and no first-round committee of any other size was observed; everything in this section for sizes other than five is a projection from a rejected model, shown to 13 seats. Larger sizes are in [`data/committee_error_large.csv`](data/committee_error_large.csv) and [`data/common_shock_shapes.csv`](data/common_shock_shapes.csv) as extrapolation only.

Two rates are kept apart. **Class-N acceptance**: a majority agrees although the round is in class N. **Class-A rejection**: a majority disagrees although the round is in class A. **Overall mismatch** weights the two by the class shares.

Three models ([`data/committee_error.csv`](data/committee_error.csv)):

- *Independent:* the two-class fit as it stands.
- *Common shock:* the same π, s and c, with each round's disagree probability drawn from a beta distribution so that the pairwise correlation within each class equals the residual measured above (0.11 in N and 0.001 in A on Bradbury; 0.16 and 0.003 on d3). This is a beta-binomial model. It is calibrated to those correlations, not fitted, and it does not reproduce the five-seat table either (G² = 16.7 on Bradbury and 58.7 on d3; it predicts 7.0 unanimous-disagree rounds on Bradbury against 12 observed). Matching a mean and a pairwise correlation does not fix the shape of the shared component, and the large-committee figures depend on the shape. As a second scenario I kept the same mean and correlation within class N and replaced the beta by two equally likely values ([`data/common_shock_shapes.csv`](data/common_shock_shapes.csv)): disagree probabilities of 43% and 75% on Bradbury, 53% and 89% on d3. At five seats the two shapes nearly agree (Bradbury 36.3% and 36.9%; d3 20.9% and 22.4%). At thirteen they are 33.3% and 36.5% on Bradbury and 17.3% and 20.2% on d3. Beyond that they separate completely (in the data file, the large-committee limit is 29.6% for the beta and 50% for the two-point shape on Bradbury, and 13.8% and 0 on d3), so the long-run behaviour is set by the assumed shape, not by the data; both are scenarios. The common-shock columns for sizes other than five are an extrapolation: they assume the beta shape and that the same correlation holds at every committee size, and the repository has no first-round data at another size to test either assumption.
- *Three-class:* the three-class fit, counting both the split and the mostly-disagree class as class N.

**class-N acceptance rate of a simple majority**

| Seats | Bradbury independent | common shock | three-class | d3 independent | common shock | three-class |
|---:|---:|---:|---:|---:|---:|---:|
| 3 | 36.8% | 38.0% | 54.8% | 20.1% | 23.4% | 43.5% |
| 5 | 33.6% | 36.3% | 57.8% | 14.8% | 20.9% | 45.8% |
| 7 | 31.1% | 35.2% | 60.1% | 11.1% | 19.4% | 47.8% |
| 9 | 29.0% | 34.4% | 62.1% | 8.5% | 18.5% | 49.5% |
| 11 | 27.1% | 33.8% | 63.9% | 6.5% | 17.8% | 50.9% |
| 13 | 25.4% | 33.3% | 65.4% | 5.1% | 17.3% | 52.1% |

- **Marginal gain.** Under independence each added seat from 5 to 13 lowers the Bradbury class-N acceptance rate by 1.3, 1.1, 0.9 and 0.8 percentage points (per seat, for each step of two), and on d3 by 1.8, 1.3, 1.0 and 0.7. Under the common-shock model the gain per seat is 0.6 points from 5 to 7 on Bradbury and 0.2 from 11 to 13.
- **Why size helps so little.** Condorcet's theorem needs each voter to side with the majority-relevant answer more often than not; here that means disagreeing in class N more than half the time. A specificity of 59% clears that bar by nine points, so the majority improves very slowly. In the three-class reading the split rounds are below the bar (validators disagree about 40% of the time), and there a larger committee accepts *more* often. That is the SEP entry's "cannot beat the facts": more seats converge on what the typical validator does with that transaction.
- **Class-A rejections are negligible at every size in these models:** 4 × 10⁻⁸ at five seats on Bradbury under independence.
- **Overall mismatch** at five seats is 0.39% on Bradbury (0.20% to 0.76%) and 0.25% on d3 under independence, 0.42% and 0.35% under the common shock, and 0.86% and 0.99% under three classes.

**Sizes beyond 13 are not tabulated here.** The seat counts needed to reach a target class-N acceptance rate are in `committee.size_needed` in the summary file, and I do not rely on them: under independence the Bradbury answer for a 1% rate is 167 seats at the point estimate but runs from 39 seats to not reached at any size across the bootstrap interval for specificity (68.1% down to 48.2%, which is below one half, where a larger majority does worse); on d3 it is 27, running from 21 to 41.

An overall mismatch below 1% is met by a single validator (its overall error is 0.63% on Bradbury and 0.71% on d3) because class-N rounds are rare; a rule that always accepts has an overall error of 1.16% and 1.66%. That target is uninformative; the class-N acceptance rate is the one to look at.

**Equal weights against log-odds weights** ([`data/threshold_rules.csv`](data/threshold_rules.csv), [`data/weighted_vs_equal.csv`](data/weighted_vs_equal.csv)). For validators with equal rates, the Bayes rule (prior odds plus each vote's log likelihood ratio) reduces to a threshold on the number of disagree votes. Because an agree vote carries a likelihood ratio of about 2.4 on Bradbury (s / (1 − c)) and a disagree vote one of about 375 (c / (1 − s)), the threshold is far below a majority:

| Seats | Majority threshold | Error-minimising threshold | Bradbury class-N acceptance: majority → that threshold | d3: majority → that threshold |
|---:|---:|---:|---:|---:|
| 5 | 3 | 2 | 33.6% → 9.6% | 14.8% → 2.6% |
| 7 | 4 | 2 | 31.1% → 2.2% | 11.1% → 0.30% |
| 9 | 5 | 2 (d3: 3) | 29.0% → 0.46% | 8.5% → 0.33% |
| 13 | 7 | 3 | 25.4% → 0.17% | 5.1% → 0.005% |

The class-A rejection rate at five seats with a threshold of two is 0.0025% on Bradbury and 0.0057% on d3. These figures assume independent votes within a class. Under the other two readings the two-vote threshold still lowers the class-N acceptance rate, by less ([`data/threshold_two_by_model.csv`](data/threshold_two_by_model.csv)):

| Five seats, reject at two disagree votes | Bradbury class-N acceptance: majority → two votes | d3: majority → two votes |
|---|---:|---:|
| Independent within class | 33.6% → 9.6% | 14.8% → 2.6% |
| Common shock | 36.3% → 15.1% | 20.9% → 7.9% |
| Three classes | 57.8% → 28.8% | 45.8% → 24.7% |

The modelled class-A rejection rate at that threshold stays below 0.013% in all six cells. On the observed tables the rule would have changed the outcome of the 3–2 rounds and no others among complete rounds: 20 of the 50 Bradbury rounds with two or more disagree votes (0.42% of complete rounds) and 88 of 312 on d3 (0.46%). A further 6 Bradbury and 117 d3 rounds had exactly two disagree votes and at least one timeout; the repository does not say how those were decided.

Five cautions on reading the threshold tables:

- **What is computed is "reject at two votes", not "escalate at two votes".** The tables give the error rates if a round with two disagree votes were rejected outright. Sending it to a further round, which is what recommendation 1 describes, has different final error rates that depend on what the next committee does. I have not modelled that outcome.
- **"Error-minimising" assumes the two errors cost the same.** The Bayes threshold weighs a class-N acceptance and a class-A rejection equally. On a chain they do not cost the same (a class-N acceptance finalises a result; a class-A rejection costs a round, fees and delay), and the relative cost is not something I have.
- **Lowering the threshold lowers acceptance mechanically.** With the votes held fixed, any lower threshold rejects more rounds and so accepts fewer rounds of every class. The real question is how many harmful acceptances are avoided against how many class-A rejections and how much delay, and that is open.
- **The three readings do not classify the same transactions.** A round the two-class model puts in class N may be "split" under three classes. That the three agree in direction is weaker support than three independent checks would be.
- **Votes would not stay fixed.** Under a new rule two dissenters could force extra rounds, fees and delay on any transaction (griefing), and honest validators would face different payoffs.

For unequal validators I drew committees from the fitted strictness distribution (1,500 draws per size, exact over all vote patterns). This part is illustrative: once validators differ, the split counts are no longer a sufficient summary of the votes, the shared-rate estimates the draws are centred on are averages over whoever was seated, and the strictness distribution itself rests on the one-shift constraint. At five seats on Bradbury the class-N acceptance rate is 34.3% for an equal-weight majority, 34.3% for symmetric Nitzan-Paroush weights log(p / (1 − p)) on each validator's overall accuracy, and 9.9% for the full Bayes rule; on d3, 15.7%, 15.7% and 2.9%. The symmetric weights never change the outcome, because every validator's overall accuracy is close to 99%, so the weights are nearly equal and a weighted majority is the same as a simple one. They are also the wrong weights for this case: with a sensitivity near 99.8% and a specificity near 59% the two kinds of vote carry very different evidence, which only the class-specific Bayes rule uses. The Bayes rule's gain is the threshold effect again (9.9% against 9.6% for the plain two-vote threshold with identical validators). Weighting validators by accuracy is not worth its complexity on this evidence.

**What GenLayer does.** Per the docs' appeal-process page and [committee-capture](../committee-capture/): the first round seats 5; an appeal seats N + 2 fresh validators (7); if their majority differs, the transaction is recomputed in a round of 11; later sizes are not given. Appeals must be requested and bonded. In the tables above, 5, 7 and 11 seats give independent-model class-N acceptance rates of 33.6%, 31.1% and 27.1% on Bradbury. An appeal is a second, separate majority, not a pooled vote of 12, so it adds a second chance to reject; by the same model a fresh 7 rejects a class-N round 69% of the time. That only happens if someone appeals: [full-history](../full-history/) counted 33 appeals on Bradbury with none overturned, and on d3 353 of 588 seven-seat appeals overturned, from seven wallets in what that study reads as scripted testing. I do not use appeal outcomes as ground truth.

## 4. Where GenLayer differs from the published setting

- **There is no ground truth, and the leader frames the question.** Dawid and Skene's raters each classify an item. A GenLayer validator is asked whether the leader's output is equivalent to its own. Class A here means "the kind of result nearly every validator agrees with", and a leader output that is incorrect in a way every model shares would sit in class A.
- **Votes are correlated within a class, and the cause is not identified.** Validators run LLMs, and several may run the same one, but this study has no data on which model or provider any validator uses, so shared models are a possible cause and not a finding. The residual correlation of 0.11 to 0.16 inside class N (0.20 to 0.31 on the three-class reading) is what the vote counts show of it. The jury theorem's independence is not available, and the results above on correlated voters apply.
- **Votes may be shaped by the payment rule.** speed-vs-dissent found that a disagree vote in the minority went unpaid in the 50 single-round transactions where payments were measured. Under that rule the expected payoff of a disagree vote is lower than that of an agree vote whenever the outcome is uncertain, whatever a validator's diligence. The rates here were measured under a rule where a minority disagree vote is unpaid; I cannot separate that from other causes (disagreement between models, node faults, round difficulty).
- **A disagree vote is not always a judgement.** The docs treat a validator-side exception or LLM error as a disagree (cited in speed-vs-dissent). Some of class N, and some of the split class, may be rounds with execution or connectivity errors, which the vote codes do not distinguish, and not rounds where the leader's result was incorrect.
- **Timeouts carry information.** In the fit they are seven to nine times as frequent in class N, so dropping them is not neutral, and a timed-out seat is a seat that did not reject.
- **Raters are not fixed.** Committees are drawn by stake from a changing set, and the two networks ran different parameters and traffic.

## Recommendations

1. **Model escalating on two disagree votes instead of three.** On Bradbury, 3–2 rounds have a 99.1% model probability of being in class N and 4–1 rounds 11.2%. A rule that sends any five-seat round with two or more disagree votes to a further round would have touched 20 more Bradbury rounds in 4,731 (0.42%) and lowers the modelled class-N acceptance rate from 33.6% to 9.6% under independence, to 15.1% with the residual correlation and from 57.8% to 28.8% under three classes. vote-independence and committee-capture reached the 3–2 trigger from other directions. This is a hypothesis for a protocol model that includes fees and incentives, not a tested change, and the evidence here does not price its costs:
   - each escalated round is a further round of validator work and fees, and I have not costed that or who would pay it;
   - the rates were measured under a rule where a minority disagree vote is unpaid (speed-vs-dissent), and I cannot separate that from other causes (disagreement between models, node faults, round difficulty). Under a two-vote rule a second dissenter is no longer in a losing minority, so validators would be expected to vote differently and the 0.42% and the class-A rejection figure need not carry over;
   - two seats out of five could then force a further round, so two faulty or colluding validators can delay any transaction, and the docs count a validator-side exception or LLM error as a disagree vote;
   - the modelled class-A rejection rate (0.0025%) rests on the sensitivity estimated inside a model the data reject.
2. **Do not count on larger first-round committees alone to reduce acceptance of rounds in class N.** Going from 5 to 13 seats lowers the modelled class-N acceptance rate from 33.6% to 25.4% under independence and from 36.3% to 33.3% in the common-shock extrapolation, at 2.6 times the seats. No committee of another size was observed, so this is a model result.
3. **Raise specificity directly.** The lever with the most effect in these tables is the per-validator chance of rejecting a class-N round. Paying or at least not penalising minority dissent (speed-vs-dissent's recommendation), and canary transactions with a known-bad result (see [canary-transactions](../canary-transactions/)), both aim at it. Removing the fee penalty for dissent could raise justified dissent, unjustified dissent or both, and nothing here says which. Canaries would also give the ground truth this study lacks.
4. **Publish per-round votes.** A table of round, validator, vote, leader and deployment would allow the full Dawid-Skene fit: a sensitivity and specificity per validator, residual correlation per pair, and a test of whether strict validators are more or less accurate. The strictness spread on d3 (σ = 0.52 log-odds) says there is something to estimate. Per-round votes would allow richer estimation; they would not establish which votes were correct.
5. **Skip accuracy weights for now.** Log-odds weights on overall accuracy changed no outcome in the simulation, because overall accuracy is nearly the same for every validator.
6. **Treat timeouts as non-votes that lean toward "problem".** A round with timeouts is more likely to be a class-N one (timeout rate 5.9% against 0.8% per seat on Bradbury), which is an argument for replacing timed-out seats before deciding.

## How this was reviewed

Before publishing, the study was checked by a separate Claude session that re-ran and refitted the analysis (an AI-assisted computational check, not conventional peer review). What it did and found:

- **Re-ran `fit.py`** from a scratch copy of the inputs. All 16 output files matched the published ones byte for byte.
- **Refitted the two-class model with its own code**, by direct numerical maximisation of the likelihood instead of EM, from many random starts per network. It recovered the same estimates to six figures on both networks (Bradbury: share in class A 98.84%, sensitivity 99.84%, specificity 58.9%, five-seat class-N acceptance 33.6%, G² = 24.5 on 2 df; d3: 98.34%, 99.76%, 71.2%, 14.8%, G² = 144.9 on 2 df), the same posterior by split, the same residual correlations, and the same seats-needed figures (167 and 27). The matrix of second derivatives at the maximum is positive definite on both networks, so the three parameters are locally identified once the labels are fixed.
- **Recomputed the committee tables** for 5 to 13 seats under independence and under the two-vote rule; they match `data/committee_error.csv` and `data/threshold_rules.csv`.
- **Traced the inputs.** The split table follows exactly from `vote-independence/data/stats.json`, and Bradbury and d3 are never pooled in the code.
- **Opened three sources** (the Stan User's Guide section, the GLAD paper, and the first 100,000 characters of the SEP entry) and found them described accurately, with two wording corrections below.

Changes made after the review:

- Retitled, and rewrote the lead, so that neither promises per-validator accuracy; the lead now opens with what was not measured and states the observed counts before the model.
- Stated that "sensitivity" and "specificity" are parameters of a model-defined class, and that the fitted model is the equal-rater special case of Dawid-Skene (a two-component binomial mixture).
- Put the 34% beside the 36% and 58% from the other class structures, and added that it rests on about 55 rounds.
- Labelled the common-shock results for sizes other than five as an untested extrapolation, and added its misfit on the five-seat table (G² = 16.7 and 58.7), which the first draft did not report.
- Computed the two-vote threshold under the correlated and three-class readings (15.1% and 28.8% on Bradbury against 9.6%), which the first draft left out, and added the observed counts the rule would have changed.
- Added the costs the recommendation does not price: further rounds, the unpaid minority vote under today's rule, and the ability of two seats to force a further round.
- Added the range of seats needed at the ends of the specificity interval (39 to not reached on Bradbury).
- Flagged the boundary solution in the Bradbury three-class fit (a class rate of exactly 100%).
- Removed a per-name "implied overall accuracy" column from `data/validator_strictness.csv` and renamed the implied-rate columns, so the file cannot be read as an accuracy ranking of named validators.
- Corrected the description of the Stan guide's reference to equation 2.7 and added that the GLAD simulation figures are averages over 20 runs.
- Removed a few lines of dead code from `fit.py`. No number published in the first draft changed; the changes to `data/` are the new threshold file, new summary entries, and the column changes above.

ChatGPT review (December 3, 2026; an AI-assisted critique of the full README, not conventional peer review; verdict "major revision", 13 points). All 13 were applied, two of them with no change to a number: identification of the mixture separated from identification of correctness, with the moment argument; a parametric-bootstrap calibration of G² (new: p below 0.001 on both networks) and a statement that clustering is unaddressed; the dependence caveat moved next to the headline interval, with the reason no cluster bootstrap is possible; four over-strong sentences reworded (residual correlation as a lower bound, timeouts "not missing at random", correlation "by model and provider", class-A rejections "negligible"); the sentence on which rounds carry information corrected; a two-point alternative to the beta common shock (new: the large-committee limit moves from 29.6% to 50% on Bradbury and from 13.8% to 0 on d3); the boundary test for the strictness spread stated (the published p-values already used the 50:50 mixture, so none changed); "reject" separated from "escalate", with equal error costs, griefing, mechanical lowering and non-matching classes added; two recommendations qualified; GLAD described as a separate formulation and its authors listed in the paper's order (the proceedings index, which I had followed, orders them differently), jury-theorem assumptions and the asymmetric-error weighting rule stated; the always-agree comparison added beside overall accuracy; the review wording changed; and the section below added. Nothing was rejected.

Gemini review (December 3, 2026; an AI-assisted critique of the full text, not conventional peer review; 10 points). All were applied: the lead cut to one short plain-language paragraph with every other figure moved to the Key numbers table; "acceptable", "false accept" and "false reject" replaced throughout by class A, class N, class-N acceptance and class-A rejection, with the reason stated once (CSV column names were left as they are and the README says so); the sufficiency caveat for unequal validators and the reworded moments sentence; the three-class fit described everywhere as automatic at zero degrees of freedom, with AIC not valid at the Bradbury boundary, and as an alternative structure only; the committee section opened with the fact that both projection models are rejected at five seats, and its tables capped at 13 seats, with larger sizes left in data files as extrapolation; the misfit example labelled as illustrative; the payment-rule sentence reworded; neutral wording for validators and nodes, and the mentions of one address at 0%, of a possibly misconfigured node and of one operator's share of seats removed; "latent class" for Dawid-Skene and the secondary-source note at first mention. Nothing was rejected. No number changed in this pass and `fit.py` was not touched.

## Limits

- **The latent class is a model construct.** No transaction's correctness was verified. Class A is simply the larger class, the one in which validators mostly agree. If validators share a blind spot, the model puts the result in class A.
- **The model is rejected.** The two-class, independent-votes fit fails on both networks. The sensitivity, specificity and class share are the best values within a model known to be too simple, and the bootstrap intervals describe sampling error only, not that misfit.
- **Class structure is not identified.** Three classes fit exactly with no degrees of freedom left; on Bradbury a classless model fits about as well. The committee tables differ by a factor of two to three between readings (five-seat class-N acceptance on Bradbury: 34%, 36% or 58%). Treat them as scenarios.
- **Shared rates.** Every validator is given the same sensitivity and specificity in the round-level fit. vote-independence shows they differ. With heterogeneous validators the split counts are not sufficient: they no longer contain all the information in the votes, the shared-rate estimates are averages over whoever was seated, and the committee projections that draw from the strictness distribution are illustrative only.
- **Per-validator results are not accuracy estimates.** They rest on a constraint (one shift in both classes) and on treating the other four seats as average validators. Contested rounds with timeouts are included in `contested.json`, which the formula ignores. The per-name and per-address tables cannot be joined.
- **The common-shock correlation is a lower bound** and the beta distribution is an assumption. The calibrated model does not reproduce the five-seat table (G² = 16.7 and 58.7). Extrapolating the same correlation to any size other than five is untested; no five-seat data can check it, so "levels off near 30%" and "not reached" are statements about that assumption, not observations.
- **The headline class-N acceptance rate rests on few rounds.** The class N is about 55 Bradbury rounds by the model's own estimate, and which rounds are in it depends on the class structure. The interval (19% to 53%) covers sampling error only.
- **The two-vote threshold was evaluated under three model readings, none of them a model of behaviour.** No calculation here includes fees, the cost of further rounds, or how validators would vote under a different rule.
- **Rounds are not independent of each other.** A few contracts account for much of the traffic (full-history), so the effective sample may be smaller than the round count, and all intervals and p-values may be miscalibrated under that dependence (probably too narrow and too small). A bootstrap that resamples contracts or time blocks would address it; the split counts carry no round identifiers, so it cannot be done from the repository.
- **Vote codes are an inference** made by the earlier studies, and incomplete rounds are excluded upstream.
- **Timeout analysis uses a coarsened table**, because the joint count of disagree votes and timeouts per round is not in the repository.
- **Two testnets, one window each.** Bradbury covers about eight days to December 3, 2026; d3 was partly scripted test traffic. Test tokens, test stakes. Behaviour under real value may differ.
- **Selection is ignored.** Committees are treated as random draws of exchangeable validators; in practice selection is weighted by stake, so seats are not spread evenly across validators ([bradbury-consensus](../bradbury-consensus/)).

## What a fuller treatment would add

- **Independently adjudicated transactions**, including unanimous ones, so that correctness is observed and not inferred. Without them a result every validator accepts can never be counted as wrong.
- **Partial-identification bounds** on the class-N acceptance rate from the five-seat counts alone, without choosing a parametric form for the round-level disagree probability.
- **Cluster-aware uncertainty and out-of-sample validation:** resampling by contract or time block, and fitting on one period to predict the splits of another.
- **A game-theoretic model** with incentives, adversarial dissent, escalation costs and appeals, in which a threshold change alters how validators vote.
- **Stake-weighted selection and provider concentration:** who is seated, and which validators share a model or provider.
- **Uncertainty propagated through the extrapolations,** so that figures for committees larger than five carry intervals that include the choice of shape and not only sampling error.

## Sources

Opened for this study:

- Dawid, A. P. and Skene, A. M. (1979), record and abstract: https://ideas.repec.org/a/bla/jorssc/v28y1979i1p20-28.html (the paper itself is paywalled and was not opened).
- Stan User's Guide, "Data coding and diagnostic accuracy models" (Dawid-Skene model and likelihood): https://mc-stan.org/docs/2_33/stan-users-guide/data-coding-models.html
- Whitehill, Ruvolo, Wu, Bergsma, Movellan (2009; author order as printed on the paper, the proceedings index lists them in another order), "Whose Vote Should Count More: Optimal Integration of Labels from Labelers of Unknown Expertise": https://papers.nips.cc/paper_files/paper/2009/hash/f899139df5e1059396431415e770c6dd-Abstract.html and https://papers.nips.cc/paper_files/paper/2009/file/f899139df5e1059396431415e770c6dd-Paper.pdf
- Stanford Encyclopedia of Philosophy, "Jury Theorems" (first 100,000 characters of the page): https://plato.stanford.edu/entries/jury-theorems/
- Kanazawa (1998), "A brief note on a further refinement of the Condorcet Jury Theorem for heterogeneous groups" (source for Boland 1989 and Ladha 1992 as summarised): https://personal.lse.ac.uk/Kanazawa/pdfs/MSS1998.pdf
- Berend and Kontorovich (2013), "Consistency of weighted majority votes" (source for the Nitzan-Paroush rule): https://arxiv.org/pdf/1312.0451
- Nitzan and Paroush (1984), "The significance of independent decisions in uncertain dichotomous choice situations", abstract: https://link.springer.com/article/10.1007/BF00140055
- Wikipedia, "Jury theorem" (attribution of the log-odds weights and of Shapley and Grofman's topic only): https://en.wikipedia.org/wiki/Jury_theorem
- Ladha, records without abstracts (nothing taken from them): https://ideas.repec.org/p/fth/waslbp/155.html and https://ideas.repec.org/a/eee/jeborg/v26y1995i3p353-372.html
- GenLayer docs, appeal process, read December 3, 2026: https://docs.genlayer.com/understand-genlayer-protocol/core-concepts/optimistic-democracy/appeal-process

Cited but not opened: Boland (1989), Ladha (1992), Nitzan and Paroush (1982), Shapley and Grofman (1984). Their results are given as the opened sources report them.

Earlier reports in this repository: [vote-independence](../vote-independence/), [speed-vs-dissent](../speed-vs-dissent/), [full-history](../full-history/), [committee-capture](../committee-capture/), [canary-transactions](../canary-transactions/), [bradbury-consensus](../bradbury-consensus/).

Part of [clarke-validator-kit](../../README.md) · Blair White / ForeignRiches Capital.
