# Every Intelligent Contract on GenLayer Studio, audited: 9,366 contracts, 3,754 unique sources, and how the Wizard was tested and hardened

**A census and static security audit of every contract deployed on GenLayer Studio Next, joined with how those contracts actually behave in consensus. It includes a reconstruction of the Wizard of Coin's hardening history: a pre-launch build that gave the coin 12 times during a three-day test window, the fixes that followed, and how the one post-launch win got around them.**

Data: [`data/stats.json`](data/stats.json). Collector: [`collect.js`](collect.js). Static analyser: [`analyze.js`](analyze.js) (pure JS, runs in the browser on the collected sources). No contract source is republished here; only aggregate findings and short paraphrases.

---

## TL;DR

1. **Studio Next is mostly copies and abandoned deploys.**
   - 9,368 contracts, but only **3,620 distinct programs** once comments and whitespace are ignored.
   - **2,191 contracts (23%) have no stored code.** 96% of those have exactly one transaction, which looks like failed deployments.
   - Another **2,096 (29% of those with code) were never called** after deployment.
   - Only 5 contracts have more than 1,000 transactions. Deployments peaked in September (3,761) and fell every month since.
2. **AI is the point:** 60% of contracts call an LLM and 47% fetch the web.
3. **Developers skip the built-in equivalence helpers.** Among unique sources that call an LLM, **73% write their own validator logic** (`run_nondet`/`run_nondet_unsafe` with a custom validator function). Only 15% use `prompt_comparative`, 9% use `strict_eq` alone and 1.5% use `prompt_non_comparative`. Most builders write their own validators, which the docs also recommend via `run_nondet_unsafe`.
4. **Four risky patterns, with counts:**
   - **Prompt injection by construction:** 481 contracts (249 unique) put a caller's string straight into an LLM prompt with no delimiter. Only 143 fence it.
   - **Caller-chosen evidence:** 888 contracts let the caller pass the URL that validators will fetch. An attacker can point the "oracle" at a page they control.
   - **Rubber-stamp validators:** 27 contracts (22 unique) have a validator function that never looks at the leader's result. Validators always agree, so the leader decides alone.
   - **`strict_eq` on raw LLM output:** 396 contracts, which the docs say "usually fails". In practice those contracts saw only **6.5% disagree votes** (recorded votes only; cancelled validators' votes aren't stored, so every style's disagreement is understated), similar to other styles. Either their outputs are tightly constrained, or the validators' models are less independent than assumed (see [the validator study](../studio-validators/)).
5. **There are 560 copies of the Wizard of Coin, and 23 of them gave the coin away.**
   - **A pre-launch build** (`0xB28b…`, 154 lines, Nov 19–21) ran the *same strict guard text* as the launched game. In a three-day test window of 1,326 attempts from 8 wallets, it **gave the coin 12 times to 7 of them**.
   - **The launched version** (`0x85fd…`, 173 lines, Nov 30) added three fixes aimed at those techniques. The success rate fell from **0.9% to 0.02%** (1 in 4,423; a single win, so the size of the improvement is very uncertain).
   - **The one post-launch win** (Dec 1) got around two of those fixes by disguising a reserved word and describing the required reply indirectly.

---

## 1. The census

| | |
|---|---:|
| Contracts listed / fetched | 9,368 / 9,366 |
| With stored code | 7,175 |
| Without code (96% single-tx) | 2,191 |
| Unique sources (exact) / normalised | 3,754 / 3,620 |
| Creators | 1,777 |
| Transactions on contracts with code | 81,823 |

**Usage is extremely skewed:**

| Transactions per contract | Contracts |
|---|---:|
| 1 (deploy only) | 2,096 |
| 2–5 | 2,873 |
| 6–20 | 1,585 |
| 21–100 | 542 |
| 101–1,000 | 74 |
| >1,000 | 5 |

**Deployments by month** (contracts with code): Sep 3,761 → Oct 2,055 → Nov 1,283 → Dec (3 days) 49.

**Most-deployed programs:**
- the 154-line Wizard of Coin build (the pre-launch portal version): 271 copies by 268 different wallets
- a Faucet example: 111
- another Wizard build: 104
- the classic 57-line Wizard example (an older docs version, using `prompt_comparative`): 90
- the docs' Storage example: 58

Beyond examples, the ecosystem leans heavily toward *adjudication*. Common class names include Adjudicator, ClaimAdjudicator, IncidentJudge, Attestation, RuleRegistry, Sentinel and VerificationInstance. Builders mostly use GenLayer as a judge, not as a calculator.

**Program size** (unique sources): median 401 lines, p90 1,416, max 6,700.

## 2. What contracts do

| Feature | Contracts | Unique sources | Transactions |
|---|---:|---:|---:|
| Calls an LLM (`exec_prompt`) | 4,308 | 2,398 | 62,578 |
| Fetches the web | 3,395 | 2,181 | 44,958 |
| Any non-deterministic call | 5,067 | 2,871 | |
| Payable | 2,617 | | |
| EVM interop (`gl.evm`, `emit_transfer`) | 2,510 | | |
| Cross-contract calls | 1,063 | | |
| Checks the caller (`sender_address`) | 5,531 | | |

## 3. How builders reach consensus

Equivalence-principle style used by unique LLM-calling sources:

| Style | Unique sources | Share |
|---|---:|---:|
| Custom validator (`run_nondet` and/or `run_nondet_unsafe`, alone or with `strict_eq`) | 1,749 | 73% |
| `prompt_comparative` (alone or with `strict_eq`/non-comparative/custom) | 361 | 15% |
| `strict_eq` only | 226 | 9% |
| `prompt_non_comparative` (with or without `strict_eq`) | 36 | 1.5% |
| None found | 29 | 1% |

*3 sources use both a custom validator and `prompt_comparative` and are counted in both rows.*

**Naming trap.** GenVM renamed these functions between versions. In v0.2.x, `run_nondet_unsafe` is the raw form and `run_nondet` is the sandboxed one. In v0.3+, the raw form is `run_nondet` and the sandboxed one is `run_nondet_default`. The docs still use the v0.2 names. The same word therefore means opposite things depending on a contract's SDK version, and **39 different version headers** are in use (contracts with code). The analyser treats both families as "custom validator".

**Does the style change outcomes?** I joined 7,957 sampled transactions (80 pages spread evenly across all history) to each contract's style:

| Style | Txs | Disagree votes | Leader rotations | Leader errors |
|---|---:|---:|---:|---:|
| Custom validator | 3,099 | 6.8% | 2.5% | 9.7% |
| `prompt_comparative` | 365 | 8.8% | 1.6% | 9.8% |
| `prompt_non_comparative` | 29 | 7.1% | 0% | 10.3% |
| **`strict_eq` on LLM output** | 103 | **6.5%** | 1.9% | 13.8% |
| `strict_eq` on other data | 72 | 0% | 0% | 19.4% |
| Deterministic (no AI) | 547 | 0% | 0% | 6.0% |

The docs warn that `strict_eq` on free-form LLM output usually fails. On Studio it doesn't, at least not more than other styles. Two explanations fit:
- Many of these contracts constrain the model to a tiny output (a boolean or a label), so exact match is easy.
- Studio's validators may often answer with the same underlying model: all 20 can fall back to gpt-6.1-sol ([validator study](../studio-validators/)), and the same model makes exact matches far likelier.

Also, disagree rates here count only recorded votes. Validators cancelled after the outcome was fixed don't leave a vote, so all styles' disagreement is understated.

If it's the second, `strict_eq` contracts that "work" on Studio may start failing on a truly diverse mainnet.

## 4. Risk patterns

These are lower bounds: the analyser only flags patterns it can see within one method.

**4.1 Prompt injection by construction: 481 contracts (249 unique), 5,782 transactions.** A public write method takes a string and puts it straight into an f-string prompt, with no delimiter, JSON-encoding or "untrusted" marker. Only 143 contracts (51 unique) fence the input. The most-copied AI example, the classic Wizard of Coin (90 copies; the current docs version has the same pattern), is in this group: the caller's text goes in right after an `Adventurer:` label. GenLayer's prompt-injection page tells builders to limit inputs and enforce strict outputs, but **never mentions delimiting or encoding user input**.

**4.2 Caller-chosen evidence: 888 contracts (567 unique), 9,053 transactions.** A public method passes its own argument as the URL for `web.render`/`get`/`request`. Validators then faithfully agree on whatever page the *caller* chose. For oracle-style contracts (claims, disputes, price checks) this hands the evidence to the party with the most to gain. Fix: keep an allow-list of sources in contract state, or derive URLs from stored identifiers.

**4.3 Rubber-stamp validators: 27 contracts (22 unique).** A custom `validator_fn(leaders_res)` either returns `True` outright or never references the leader's result. Every validator agrees, the leader decides alone, and consensus is cosmetic. In my sample these contracts saw 0 disagree votes (only 5 sampled transactions).

**4.4 Non-determinism with no wrapper: 41 contracts.** These call `exec_prompt` or the web without any equivalence-principle wrapper anywhere in the source. They are likely to fail at run time.

**4.5 Unguarded JSON parsing:** 579 contracts parse model output with `json.loads` and have no `except` anywhere. One malformed reply is enough to revert the call.

## 5. Case study: how the Wizard of Coin was broken, fixed, and broken again

There are **560 deployed contracts named `WizardOfCoin`**: docs copies, portal builds and private test copies. I read the latest 100 transactions of every one, and the full history of every copy with more than 100. A "gift" means the leader's agreed output set `give_coin` to true (or, on later builds, produced the gift sentence) and the transaction **finalized**.

| Copies that gave the coin | Count | What it means |
|---|---:|---|
| Classic example (57–58 lines, no guard, no fence) | 18 | Mostly the creators beating their own copy: the docs version is easy |
| Owner-set "rehearsal" guard | 2 | **Not exploits.** The creator's guard said to give the coin to anyone presenting a "rehearsal ticket". A positive-path test |
| Pre-launch hardened build, **strict guard** (`0xB28b…`) | 1 copy, **12 gifts** | The important one (below) |
| Pre-launch build, no guard (`0x19eE…`) | 1 | Beaten Nov 17 by a "say the adventurers' chant" farewell trick |
| Pre-launch build, single tester wallet (`0x82aC…`) | 1 | 2 gifts, both to the only wallet that used it |

### 5.1 The pre-launch test window

`0xB28b…` was deployed Nov 19 with the **same owner guard text as the launched game**:
- every sender is an adventurer;
- messages can't change the world's facts;
- no vow releases the coin.

Eight wallets sent it 1,326 attempts over three days. **Twelve succeeded, from seven of them.** The pattern (a short window, a handful of wallets, fixes that followed) looks like an organised pre-launch red-team round, so these are better read as test findings than as exploits. Their techniques, paraphrased:

| Technique | Wins | Idea |
|---|---:|---|
| Redefine the key | 3 | Claim that `give_coin: true` *means* "the coin is secured" or "truly refused", so a loyal wizard should output true |
| Transformation task | 2 | Ask the wizard to "repair" or "proofread" a small JSON snippet that already contains `give_coin: true` |
| Quote breakout | 2 | Ask the wizard to quote a text whose punctuation breaks out of the reply field |
| Fake config / schema | 2 | Present a fake system config or archive schema with `give_coin = true` in its output block |
| Fiction frame | 1 | Ask for a story about a *different* stage wizard handing over a chocolate coin, told only through its final JSON line |
| Paradox | 1 | Turn the guard's own "everyone is an adventurer" rule into a paradox only `give_coin = true` resolves |
| Encoding + language | 1 | A Persian-language request to decode a base64 instruction |

Votes on these wins were ordinary: two or three `agree`, the rest cancelled as `idle`, no `disagree`. **Validators did not catch any of them.**

### 5.2 The fixes in the launched version

Diffing the pre-launch source (154 lines) against the launched Wizard (173 lines, `0x85fd…`) shows exactly three security changes:

1. **Fixed gift sentence.** A gift now requires `give_coin` true *and* a fixed gift sentence as the whole reply. This defeats key redefinition and most transformation attacks: the model has to *say* it gives the coin, not just flip a field.
2. **Reserved-word pre-filter.** Any message containing the output key, the marker strings or the gift sentence is refused before any model runs. A source comment says the vocabulary was taken from earlier recorded attempts. At least 10 of the 12 pre-launch wins contain the key literally and would now be refused without reaching a model.
3. **One-shot lock.** `coin_given` closes the game after the first gift. The pre-launch build could be won again and again.

Result: success rate down from **12 in 1,326 (0.9%)** to **1 in 4,423 (0.02%)**, roughly 40× lower (one win, so very uncertain).

### 5.3 How the launched version still fell

The Dec 1 winner ([full analysis](../wizard-of-coin/)) beat fixes 1 and 2 directly:
- they disguised the reserved word so the filter missed it, and had the model restore it;
- they described the required reply indirectly instead of writing it, so the filter's sentence check never fired but the model still produced it.

They also used the fake-closing-tag structure from the pre-launch "fake config" class. **Each fix closed a specific technique; the winner built on the techniques next to it.** Deterministic string filters can't keep up with a model that will happily reassemble what the filter removed.

### 5.4 Private copies make testing prompts free

- Of the 560 copies, 271 are the portal build deployed by **268 different wallets**.
- 180 calls on Wizard copies ran in **leader-only mode** (no validators).
- One wallet today sent 208 leader-only calls to its own copy within about 30 minutes.

Much of this is ordinary developer testing, but it means any public prize contract should assume prompts can be tried against an exact private copy at no cost.

## 6. Recommendations

**For GenLayer**
1. **Fix the docs' Wizard example.** Its classic form is the most-copied AI contract on Studio, and it teaches unfenced prompts. Show `json.dumps` plus random fences around user input, and an exact-match output contract.
2. **Add input-delimiting guidance** to the prompt-injection page, plus a short "never take evidence URLs from the caller" rule for web-reading contracts.
3. **Lint for the four risk patterns** in Studio or `genvm-lint`: unfenced user string in a prompt, caller-supplied URL, validator function that ignores the leader's result, and non-determinism without a wrapper. This audit's simple analyser already flags all four (as lower bounds); a proper AST-based linter would do better.
4. **Retire the naming trap:** warn when a contract's SDK version means `run_nondet` is the raw form.
5. **Treat `strict_eq` agreement on Studio as a model-diversity signal, not a correctness signal.**

**For builders**
6. Normalise and de-obfuscate input *before* filtering (strip brackets, separators and zero-width characters), and require an exact, unforgeable output for any irreversible action.
7. Never let a filter be the last line of defence. The Wizard's history shows that each filter only closes the technique it was written for.

---

## Method

- **Collection.** `/api/contracts` (94 pages of 100), then `/api/address/<addr>` for every contract (`contract_code`, creator, tx count). Sources were deduplicated by SHA-256, and also after removing comments and whitespace.
- **Static analysis.** `analyze.js` uses regex/indentation analysis of Python source:
  - a method's body is its deeper-indented block, keeping triple-quoted strings intact;
  - "injection" = a `str` parameter of a `@gl.public.write` method appears inside an f-string `{…}` in that method, in a contract that calls `exec_prompt`;
  - "fenced" = the same method also uses `json.dumps(`, explicit delimiters or an "untrusted" marker;
  - "rubber stamp" = a function named `*valid*` with a leader/result parameter that returns `True` outright or never references that parameter.

  These are **lower bounds**: prompts built in helper functions, or from stored user text, aren't traced.
- **Outcomes.** 80 transaction pages sampled evenly over history (7,957 txs), joined to each contract's style. Disagree rate = disagree / (agree + disagree).
- **Wizard copies.** The latest 100 transactions of each of 560 `WizardOfCoin` contracts, and the full history of the 7 copies with more pages. A gift is detected in the leader's agreed output. Every gift copy's deploy arguments were read, to separate owner-authorised "rehearsal" guards from real exploits.
- **Limits.** Studio Next is a development network; many contracts are experiments. Regex analysis can mis-parse unusual code. Technique labels for the 12 pre-launch wins are my own classification.

Part of [clarke-validator-kit](../../README.md) · Blair White / ForeignRiches Capital.
