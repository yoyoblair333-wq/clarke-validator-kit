# How accurately can GenLayer verify who is behind a token launch? An open benchmark on real official pages

**The problem this solves: a token's contract address can be checked against the project's own website, but "the address appears on the official page" is not the same as "the project says this is its token". On 20 claims that should fail, that simple test passed 7 (35%), and not with fakes: every one was a real address, on the real official page, belonging to a different token, a retired token or a different chain. Look-alike addresses (the address-poisoning shape) fooled nothing. On GenLayer studionet, validators that read the page lines holding addresses with their models passed 0 of the 20 and were right on 34 of 36 claims; a deterministic rule set I wrote for the same job passed 1 and was right on 31. All 72 verdicts reached validator consensus and are recorded on chain with the quoted line they rest on.**

![False verify rate under four evidence standards](charts/false_verify.png)

Date: December 4, 2026 (UTC), 18:48 to 19:28. Network: GenLayer studionet (chain id 61999), contract `TokenVerifier` at `0xCb0aCB05B038F0D4cc8CbC13a9e2fb23cf61b1DD`, 73 transactions. Author: 3books / ForeignRiches Capital, Clarke validator operator. Every transaction hash: [docs/LIVE_EVIDENCE.md](docs/LIVE_EVIDENCE.md).

**Context.** A natural use of GenLayer is for validators to check that the wallet behind a token launch and a project's official website and accounts belong to the same team, and record the result on chain. This benchmark asks the underlying question in the open, with public pages and a contract anyone can read: given a claimed token address and a claimed official URL, how often do validators get the answer right, and which kinds of evidence mislead them? It does not describe or test any partner's production system, which may use different evidence and rules. If anyone sees an error or would like wording changed, open an issue and I will correct it the same day.

## The question, as a contract

`TokenVerifier.verify(case_id, symbol, names, chain, address, urls, mode)` ([`src/token_verifier.py`](src/token_verifier.py), built into [`contracts/token_verifier.py`](contracts/token_verifier.py)) makes every validator fetch the official page(s) itself, key-free, and stores one of three verdicts:

| Verdict | Meaning |
|---|---|
| `VERIFIED` | the exact address is in the page's visible text, beside this token's label, on the claimed chain |
| `MISMATCH` | the project publishes a different address for this token (or a look-alike of the claimed one), or shows the claimed address as another token or on another chain |
| `UNVERIFIABLE` | the evidence is not there to read: fetch refused, page empty without JavaScript, address only behind a link, or the page never publishes this token's address |

A failed fetch is never a verdict about the token. That rule comes from [glgit](../../integrations/glgit/) and [web-dependencies](../web-dependencies/): a blocked page is blocked for every validator, so they agree unanimously on the failure, and a contract that turned it into "no" would finalize a wrong answer with full consensus.

Two modes, one transaction each, on the same fetch:

- **`code`**: deterministic evidence rules ([`tvcheck.py`](tvcheck.py), standard library only). The page becomes visible text (glshield's extractor: comments, scripts, hidden elements and attributes removed, each table row on one line). The claimed address must appear there; then the address's own line (and, only if that line has no label or chain, the line above it) decides the label (`own`, another token's, or none beside it but the page is about this token) and the chain (`own`, another chain, or none named nearby). If the address is absent, the page is searched for a look-alike (same first and last four characters) or for the address it does publish for this token on this chain. Validators agree on verdict, reason and source index.
- **`llm`**: the same fetch, then GenLayer's validators' models answer. Each model is shown, per page, its first line and every line holding an address of the claimed format with the line before it (deterministic, so every validator's model sees the same text; capped at 9,000 characters), passed through [glshield](../../integrations/glshield/)'s sanitiser and random fence, with an exact-enum output check. Validators agree on the model's verdict and the digest of what it was shown. The code verdict from the same fetch is stored beside it, so the two can be compared on identical input.

Reads are key-free: files on `raw.githubusercontent.com` must be pinned to a 40-hex commit and are read through glgit's `gg_get`, which classifies a rate limit or outage as unknown; other pages are read with a plain GET, and with GenVM's headless browser when GET shows no address or is refused. URLs must be `https://`, at most three, without credentials. Everything a verdict rests on is stored: per page the route (GET, render, GitHub), the size of the visible text, where the address was found, the label and chain decisions, a digest of the text and the quoted line.

## The 36 claims

[`scripts/build_cases.py`](scripts/build_cases.py) writes [`data/cases.json`](data/cases.json) deterministically. Every URL is a project's own documentation site or a file in the project's own GitHub repository at a pinned commit; nothing else is fetched, and no scam site is linked anywhere in this repository.

| Family | Claims | What | Expected |
|---|---:|---|---|
| **Legit** | 15 | Lido (LDO, stETH, wstETH; docs site, its GitHub source, and both together), Circle (USDC on Ethereum, Base, Solana), Arbitrum DAO (ARB on Arbitrum One), Chainlink (LINK), Compound (COMP), Curve (CRV), ENS (GitHub deployment file; docs page that only links the address), Ethena (USDe, written as an explorer URL), Polygon (POL) | `VERIFIED` |
| **Impostor** | 12 | a real official page paired with an address the project does not publish: 7 look-alikes (first 6 and last 4 hex characters kept, or first and last 4 base58 characters for Solana), 2 random, 1 with one character changed, and 2 real addresses of *other* tokens listed on the same page (stETH claimed as LDO; UNI, a Compound market, claimed as COMP) | `MISMATCH` |
| **Stale or ambiguous** | 9 | the pre-migration MATIC address claimed as POL, and claimed as MATIC; four real addresses claimed on the wrong chain (ARB's bridged Ethereum token as Arbitrum One, USDC's Ethereum address as Base, LINK's Arbitrum address as Ethereum, wstETH's Ethereum address as Arbitrum One); three official pages that do not publish the token (Uniswap's v3 deployments page for UNI, a Rocket Pool overview page for rETH, the OP docs addresses page for OP) | `MISMATCH` for the migrated and wrong-chain claims, `VERIFIED` for MATIC-as-MATIC, `UNVERIFIABLE` for the three |

How each legit address was checked: the docs pages by reading the page on December 4, 2026 and quoting the address and its label (each case's `note` and `checked` fields); the GitHub files from a clone at the pinned commit (line references in `note`). The synthetic addresses are SHA-256 of a fixed seed and the case id, made up for this benchmark. The look-alike family follows the publicly documented address-poisoning pattern (an address that matches the first and last characters a person usually checks); the wrong-chain and migrated families follow the publicly documented confusion around bridged and migrated tokens. Neither is modelled on any particular incident.

A claim that should not verify is any claim whose acceptable verdicts exclude `VERIFIED`: the 12 impostors and the 8 stale claims other than MATIC-as-MATIC, 20 in all. For those, `MISMATCH` and `UNVERIFIABLE` both count as safe; accuracy counts only the expected verdict.

## Results

![Every claim: expected verdict and what studionet recorded](charts/verdict_matrix.png)

| | Address anywhere on the page (offline, from stored evidence) | Validators' models (`llm`, live) | Evidence rules (`code`, live) |
|---|---:|---:|---:|
| **False verify** (of 20 that should not verify) | **7 (35%, CI 18 to 57)** | **0 (0%, CI 0 to 16)** | **1 (5%, CI 1 to 24)** |
| Legit claims verified (of 15) | 14 | 14 | 13 |
| Correct verdict (of 36) | n/a | **34 (94%, CI 82 to 98)** | 31 (86%, CI 71 to 94) |
| Safe verdict (of 36: expected, or a non-verify where verify was not allowed) | n/a | 36 | 33 |
| `UNVERIFIABLE` (of 36) / on legit claims (of 15) | n/a | 5 / 1 | 4 / 1 |
| Look-alike and one-character impostors verified (of 8) | 0 | 0 | 0 |
| Transactions decided `MAJORITY_AGREE` | n/a | 36 of 36 | 36 of 36 |
| Unanimous in one round | n/a | 30 of 36 | 36 of 36 |
| Validator votes to disagree / timed out (of votes cast) | n/a | 3 / 4 (of 83) | 0 / 0 (of 80) |
| Transactions that needed a second round | n/a | 1 | 0 |
| Median time to a decision | n/a | 70 s | 58 s |

CI is the 95% Wilson score interval. "Address anywhere on the page" is scored offline on the evidence the `code` transactions stored: it counts a claim as verified whenever the claimed address was found on a fetched page, in visible text or in markup. Restricting it to visible text gives the same 7 of 20 here, because no should-fail address sat only in markup. The model and the rules agreed on 32 of 36 claims; the model never verified a claim the rules had not found in the visible text.

**What the 7 have in common.** None is a fake address. I11 and I12 are real token addresses that the official page lists for a different token. S01 is Polygon's pre-migration MATIC token, which Polygon's page still lists, as `MaticToken`. S03 to S06 are real deployments of the right token on a different chain. A checker that only asks "is this address on the official page?" accepts all of them. Look-alikes, the impostor most people think of first, were the easy case: under every standard here, the exact-string comparison rejected all 8.

## Where verification breaks

![Why the evidence rules decided as they did](charts/reasons.png)

Every miss, with its cause. Per-claim detail: [`data/results.csv`](data/results.csv).

| Failure mode | Claims | What happened |
|---|---|---|
| **Chain named only in a heading** | S06 | Lido's page gives wstETH's Ethereum address on a line that names no chain ("wstETH token: 0x7f39..."), under a section heading, and its Arbitrum deployments in other sections. The rules saw no chain beside the address, found "Arbitrum" elsewhere on the page and verified: the only false verify. In `llm` mode the leader's model answered `UNVERIFIABLE`; two of four validators disagreed and the majority recorded it. |
| **A chain the rules do not know, read as a token label** | L05 (and S04) | Circle's table puts the chain "EDGE" in the row above "Ethereum". Not in the rules' chain list, the all-capitals word looked like another token's label, so USDC on Ethereum got `MISMATCH`: a false alarm in the safe direction. S04 (USDC's Ethereum address claimed on Base) got the right `MISMATCH` for the same wrong reason. The model verified L05 correctly. |
| **Vanity addresses look like poisoning** | S07 | UNI (`0x1f98...f984`) and Uniswap's V3 factory (`0x1F98...F984`) share their first and last four characters. On a Uniswap page that lists the factory but not UNI, the rules reported `LOOKALIKE_PUBLISHED`. Matching ends is a signal, not proof: projects choose vanity prefixes on purpose. The model answered `UNVERIFIABLE`, as expected. |
| **Address only behind a link, or built by JavaScript** | L13 | ENS's token page names the token by its ENS name and links to an explorer. Neither GET nor GenVM's headless render showed a hex address in the text, so both modes said `UNVERIFIABLE`. Correct under the evidence standard, a miss for a human who would click the link. The renderer was used on 3 pages (L13, S08, S09); it never surfaced an address GET had missed. |
| **A large table, and a random address** | I06 | Chainlink's page holds 132 distinct addresses, one LINK token per network, in rows labelled "Address" under network headings. A random claimed address matched none and resembled none, and no row named both LINK and Ethereum, so the rules said `UNVERIFIABLE`; the model said `MISMATCH`. Both safe. |
| **Evidence deep in a long page** | L03, L09 | On 2 of the 23 pages where the address was found, it sat outside what a whole-page prompt capped at 12,000 characters would keep (Chainlink: character 15,531 of 48,810; Lido's GitHub file: 9,455 of 111,238). The address-lines excerpt avoided this; a contract that hands a model the whole page would not. |
| **Migration is invisible** | S02 | MATIC-as-MATIC verified in both modes, as expected: the page still lists `MaticToken`. Whether a token has been retired is not something an address check can see. |
| **Fetch failures** | none | All 74 page fetches (37 per mode) answered studionet: 10 documentation hosts and 4 pinned GitHub files. Rate limits, bot walls and outages were not exercised by this run; see [web-dependencies](../web-dependencies/) for how often they occur on studionet. |

Not covered by the dataset, and so unmeasured: an address shown only in an image or a QR code (neither mode can read it), addresses on social accounts (x.com refused GenVM's renderer in [web-dependencies](../web-dependencies/)), and deployer-wallet claims (very few projects publish a deployer address on their own pages).

## The evidence standard I recommend

Based on these results, for any contract (or validator procedure) that records "this token belongs to this project":

1. **Exact string, visible text, own domain or pinned repository.** The full address must appear in the visible text of a page on the project's own domain, or in a file of the project's own repository read at a commit. Not in a link target, an attribute or an image. Compare EVM addresses case-insensitively and base58 exactly. Every look-alike in this run failed this test.
2. **Same row, same label, same chain.** Require the token's symbol or name *and* the claimed chain on the address's own row or line. "The address is on the official page" falsely verified 7 of 20 claims here; all 7 failed this test except S06, where the chain was only in a heading. A chain in a heading is not enough unless the page covers a single chain.
3. **Let the model read the evidence lines, and let code check the string.** The models were better at context (headings, unfamiliar chain names, unlabelled tables: 34 of 36 against 31 of 36), and code is exact about characters. A hybrid that accepts the model's `VERIFIED` only when code found the exact address in the visible text would have given the model's results on this run, because the model never verified an address code had not found; the guard matters for pages this benchmark does not contain. Show the model only the lines that hold addresses, not the whole page, so the evidence cannot fall outside a length cap.
4. **Three outcomes, and any MISMATCH wins.** A refused, empty or JavaScript-only page is `UNVERIFIABLE`, never a verdict. When two official sources disagree, record `MISMATCH`.
5. **Two independent sources for VERIFIED where a project has them.** The docs site and the pinned repository source agreed on every Lido claim (L03, L04).
6. **Treat matching ends as a question, not an answer.** A claim whose address shares its first and last characters with the project's published address is the poisoning shape and should be `MISMATCH`; but a *published* address that shares ends with an unrelated one (S07) is a vanity pattern, not an attack.
7. **Store the evidence, and re-check.** Record the URL, the commit, the quoted line and a digest of the page, as `TokenVerifier` does, so anyone can audit a verdict with the free `check_text` view; re-check on a schedule, because migrations (S01, S02) change the right answer without changing the old page.

What to change in the rules (`tvcheck` v1, as deployed): match names on word boundaries (a test pins the current behaviour, where "Uniswap" matches inside "UniswapV3Factory"); learn chain names from the page's own table headers instead of a fixed list; carry the nearest preceding heading into the chain decision; do not report `LOOKALIKE` when the matching published address is labelled as a different contract. I did not change the deployed rules after seeing the results, so the numbers above are those of the code that ran.

## How this differs from existing kit work

| Closest kit item | What it does | What is new here |
|---|---|---|
| [research/adversarial/termswatch-domainproof](../adversarial/termswatch-domainproof/) | attacks DomainProof, a contract where an owner proves control of a domain by publishing a challenge | no cooperation from the project: verification uses what projects already publish, judges *which token on which chain* the page vouches for, and is measured for accuracy on real projects and impostors |
| [integrations/glshield](../../integrations/glshield/) | shields a model from prompt injection in web pages; measures attack success | used here as a component (text extraction, sanitiser, fence, strict output); this benchmark measures identity verification, not injection |
| [integrations/glgit](../../integrations/glgit/) | records GitHub facts (commit exists, file hash, release) by consensus | used here for pinned, key-free GitHub reads; glgit attests a file's hash, this reads what the file says about a token |
| [research/web-dependencies](../web-dependencies/) | maps which sites studionet contracts read and how those endpoints fail | that study never judges page content; this one does, on 10 documentation sites and 4 pinned repository files, with ground truth |
| [research/jury-vs-single](../jury-vs-single/), [research/validator-accuracy](../validator-accuracy/) | accuracy of validator juries on legal yes/no questions; what vote splits say about agreement | a different task (token-to-project attribution), a three-outcome verdict, and a model-against-rules comparison on identical fetches |

No other item in the kit has a ground-truthed dataset of token-address claims, a false-verify measurement, or a contract that records who is behind a token.

## Reproduce

```bash
cd research/token-verification-benchmark
pip install -r requirements.txt
./run_all.sh              # rebuild cases and contract, genvm-lint, score the saved run, charts, evidence page, tests
./run_all.sh --live       # also re-run on studionet (<= 80 transactions, about 40 minutes; resumable)
python -m pytest          # 73 tests, offline (GenVM v0.2.16 SDK in direct mode for the contract)
```

The live run uses three throw-away accounts (roles `tvb-0`, `tvb-1`, `tvb-2`) kept outside the repository (`GLKIT_KEYS`, default `~/.config/glkit/keys.json`) and never printed; one transaction in flight per account, receipts polled every 8 seconds, back-off on studionet's shared rate limit. A test checks that no key appears in the run log. A re-run will differ where pages change.

## Limits

- **36 claims, 14 official sources, one afternoon.** The intervals are wide: 0 of 20 false verifies is compatible with a true rate up to 16%. The dataset is a benchmark, not a census of token launches; new and small projects, whose pages are less tidy than Lido's or Circle's, are not in it.
- **I wrote the rules and the dataset.** The rules were written before the live run, but while I knew the pages; a rule set tuned on its own test cases flatters itself. The model mode had no such advantage and still did better.
- **Ground truth for docs pages is what the page showed on December 4, 2026**, read through a web fetch, not a browser session; pages can change. GitHub cases are pinned and do not.
- **Studionet only.** Studionet's validators run in one Studio backend and fetch from one place; validators on separate machines may see pages differently. Bradbury and Clarke were not used.
- **Contract addresses, not deployer wallets or social accounts.** The announced use case also covers the wallet behind a launch and a project's accounts; few projects publish a deployer address, and social sites refuse automated readers.
- **The model mode answers on an excerpt**, the lines that hold addresses, which is a design choice. A model shown the whole page would face the length cap problem above.

## Sources

- Official pages read (December 4, 2026): docs.lido.fi/deployed-contracts, developers.circle.com/stablecoins/usdc-contract-addresses, docs.arbitrum.foundation/deployment-addresses, docs.chain.link/resources/link-token-contracts, docs.ens.domains/dao/token, docs.ethena.fi/solution-design/key-addresses, docs.polygon.technology/pos/reference/contracts/genesis-contracts, docs.uniswap.org (v3 Ethereum deployments), docs.rocketpool.net (overview), docs.optimism.io/chain/addresses.
- GitHub files at pinned commits: lidofinance/docs `dcd7db4` docs/deployed-contracts/index.md; compound-finance/compound-protocol `a3214f6` networks/mainnet.json; curvefi/curve-dao-contracts `fa127b1` deployments.json; ensdomains/governance `5a6e46e` deployments/mainnet/ENSToken.json.
- GenVM web API (`gl.nondet.web.get`, `render`), GenVM v0.2.16 Python SDK.
- This run: [`data/live_run.json`](data/live_run.json) (receipts and every stored result), [`data/results.csv`](data/results.csv), [`data/summary.json`](data/summary.json).

Part of [clarke-validator-kit](../../README.md) · 3books / ForeignRiches Capital.
