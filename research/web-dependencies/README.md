# What GenLayer reads: the websites and APIs behind studionet's Intelligent Contracts, and which single outage would hit the most

> **Note for reviewers.** This is a resilience study, not a vulnerability report. It reads contract sources and transaction records that studionet serves publicly, and sends 49 transactions of its own to one small probe contract. No contract, wallet or contract author is named: contracts appear only in counts, and a domain is named only when it belongs to a public organisation or when contracts from at least three different deployers reach it. Nothing here says any website or API is unreliable in general; every probe result is what GenVM on studionet saw on one morning (December 4, 2026, 05:48 to 06:32 UTC). If the team or a site operator sees an error or would like any wording changed, I will correct it here the same day: open an issue or message me on Telegram (@yoyofx333).

**Half of studionet's Intelligent Contracts read the web, and one company sits under more of them than any other: GitHub is reached by 606 of the 2,794 deployed web-reading contracts (21.7%). On the network side, Cloudflare fronts 20 of the 36 most-used endpoints I probed, and those endpoints carry 18% of observed web transactions. The URLs themselves mostly come from users, not from code: only 31% of web-reading contracts fix the host they fetch. In a live probe from a studionet contract, 6 of the 36 endpoints failed in all three rounds (a 403 bot wall, a 401, two 429 rate limits, a retired gateway, a 401 DataDome wall), and validators fetching the same URL at the same moment split on 6 of 30. Endpoint volatility did not predict consensus trouble (Spearman rho = -0.21, p = 0.26); how a contract compares what it fetched did. Web reads with no AI involved ran into consensus trouble in 13.5% of transactions, against 30.9% for AI-only transactions.**

![Which organisations studionet's web-reading contracts depend on](charts/concentration.png)

Date: December 4, 2026 (UTC). Network: GenLayer studionet (`https://studio.genlayer.com/api`, chain id 61999). Author: 3books / ForeignRiches Capital, Clarke validator operator. Code: [`webdeps/`](webdeps/) (Python), [`scripts/`](scripts/), probe contract [`contracts/web_probe.py`](contracts/web_probe.py). Data: [`data/`](data/). Charts: [`charts/`](charts/). Tests: [`tests/`](tests/) (65, offline).

## Key numbers

| What | Number | Kind |
|---|---:|---|
| Contract sources parsed / that call the GenVM web API | 5,134 / **2,665 (51.9%)** | observed (source code) |
| Web call sites: `web.get` / `web.render` / `get_webpage` (older API) / `request` / `post` / `head` | 2,298 / 1,647 / 206 / 128 / 74 / 1 | observed |
| Deployed contracts that read the web | **2,794** | observed |
| ...whose code fixes the host it fetches | 854 (31%) | inferred (static dataflow) |
| ...whose host is chosen by the caller, and was seen in a transaction's arguments | 934 (33%) | observed (calldata) |
| ...whose host is chosen at run time and never seen | 1,006 (36%) | inferred |
| Distinct registrable domains reached / named in [`data/domains.csv`](data/domains.csv) | 375 / 128 | observed + inferred |
| Effective number of domains (1 / Herfindahl over contract-domain pairs) | **24.8** | computed |
| Share of contract-domain pairs on the top 5 / top 10 domains | 37.4% / 51.9% | computed |
| **Largest single operator: GitHub** (github.com, githubusercontent.com, github.io) | **606 contracts (21.7%)**, 16.3% of observed web transactions | inferred |
| Largest edge network by observed web transactions: **Cloudflare** | 415 contracts (14.9%), **18.2% of transactions** | probed headers |
| Largest by contracts: Fastly (raw.githubusercontent.com, bbc.com, arxiv.org) | 497 contracts (17.8%), 11.0% of transactions | probed headers |
| Finalized web-reaching transactions that ran a non-deterministic block (May 2025 to Dec 2026) | 6,330 in 1,294 contracts | observed (receipts) |
| ...with consensus trouble (a validator disagreed or timed out, or a second round was needed) | 1,985 (31.4%) | observed |
| Consensus trouble: AI-only transactions / web reads with no AI anywhere | **30.9%** (n 6,079) / **13.5%** (n 436) | observed |
| ...no-AI web reads fetched with GET / rendered in a browser | 12.3% (n 406) / 42.9% (n 14) | observed |
| ...host fixed in code / host supplied by the caller (all web transactions) | 21.5% / 40.5% | observed |
| Live probe: studionet transactions / endpoints / leader fetch time (median) | **49** / 36 / 0.7 s | probed |
| ...endpoints that failed in all three rounds | **6** (x.com rendered 403, pyth Hermes 401, ipfs.io 429, w3s.link 429, cloudflare-ipfs.com unreachable, reuters.com 401) | probed |
| ...contracts that reach one of those six hosts | 221 (7.9%) | inferred |
| ...endpoints whose raw body changed between rounds (minutes apart) / still changed after masking digits | 15 / 8 of 30 that answered | probed |
| ...validators fetching at the same moment split on the raw bytes | **6 of 30**; 4 of the 6 agreed once digits were masked | probed (votes) |
| ...failing endpoints on which validators nevertheless agreed unanimously | **6 of 6** | probed (votes) |
| Endpoint volatility vs observed consensus trouble, 29 hosts | Spearman rho = -0.21, permutation p = 0.26 | computed |

"Observed" means read from studionet's stored sources or transaction records. "Inferred" means derived by this study's static dataflow analysis or a curated mapping (domain to operator), with the method in section 1. "Probed" means measured by this study's own probe contract on studionet. "Computed" is arithmetic on the above.

## In plain language

An Intelligent Contract can read the web: GenVM gives it `gl.nondet.web.get` (an HTTP request) and `gl.nondet.web.render` (a page loaded in a headless browser). The leader fetches, every validator fetches again on its own, and the contract's equivalence rule decides whether their results agree. That makes every website a contract reads part of the contract's consensus:

- **If the site is down, slow, blocks bots or rate-limits**, every validator gets the failure. The transaction does not get a wrong answer by itself; it gets whatever the contract does with a failure.
- **If the site answers differently from one fetch to the next** (a price, a timestamp, a request id, a rotating advert), validators can disagree, the round fails, a new leader is tried, and the transaction may end undetermined.

This study maps which sites studionet's contracts read, how concentrated those reads are, and what the receipts and a live probe say about how those sites behave inside GenVM.

## 1. Data and method

**Corpus.** The 5,219 distinct contract sources (5,134 parse) and the 50,678 transaction records collected by this repository's [determinism-replay](../determinism-replay/) crawl of studionet: `gen_getContractCode` for 2,736 deployed contracts, plus earlier code versions recovered from pre-execution snapshots, and every transaction from or to 7,675 crawled addresses, May 2025 to December 2026. [`scripts/build_corpus.py`](scripts/build_corpus.py) reads that crawl (it stays outside the repository in `/tmp/determinism-raw`) and keeps only what this study needs. Bradbury and Clarke are not covered: chain 4221's RPC and the Bradbury explorer are not reachable from the environment used here (the egress proxy refuses both hosts).

**Static map** ([`webdeps/extract.py`](webdeps/extract.py)). For every call to the web API (`get`, `post`, `request`, `delete`, `head`, `patch`, `render`, their `.lazy` forms, aliases such as `web = gl.nondet.web`, and the older `gl.get_webpage`), a dataflow pass over the Python AST works out which URLs the call can receive. It follows the URL argument through local variables, loops over lists and dicts, f-strings, `+`, `%` and `.format()`, module and class constants, `self.<field>` assignments, helper functions (through every call site that refers to that helper by Python's scoping rules, so two nested `leader()` functions are not confused) and helper return values. Each URL becomes a template; its host is classified:

| Kind | Meaning | Call sites (best kind per site) |
|---|---|---:|
| literal | the whole URL is a constant | 312 |
| template | the host is constant, path or query filled in at run time | 1,007 |
| caller-supplied | the host comes from a public method's or constructor's argument | 623 |
| from storage | the host comes from a storage field (set earlier from an argument) | 1,152 |
| computed | the host comes from a response body, an LLM answer, string slicing, ... | 1,250 |
| unresolved | | 10 |

A host with only a constant suffix (`f"https://{chain}.blockscout.com/..."`) is reported as `*.blockscout.com`. Only hosts are kept; paths and queries are never stored, because they can carry API keys. The same pass records which equivalence rule each web call runs under (`strict_eq`, `prompt_comparative`, `prompt_non_comparative`, or a coded validator through `run_nondet`), and which web calls each public method can reach. The tests in [`tests/test_extract.py`](tests/test_extract.py) cover each rule on a synthetic contract.

**Units.** Hosts are grouped by registrable domain using the Public Suffix List bundled with `tldextract` (offline). Hosts under a hosting platform's tenant suffix (`*.github.io`, `*.vercel.app`, `*.s3.amazonaws.com`, ...) are collapsed to the platform, because a tenant's name can identify a person and the platform is the shared dependency. `example.com`, `.invalid`, `localhost` and IP addresses are dropped as placeholders. Domains are mapped to operators (GitHub, Wikimedia, X, ...) by a curated table in [`webdeps/domains.py`](webdeps/domains.py), which is an inference from public knowledge.

**Observed transactions** ([`webdeps/observe.py`](webdeps/observe.py)). A studionet record keeps the leader's output of every non-deterministic block (`eq_outputs`, one result-code byte and then the value or error text), the tail of GenVM's stderr, every validator's vote with the index of the block that disagreed, and the number of consensus rounds. It does not keep the raw web response, and it does not say which URL was fetched. So a transaction's hosts are **inferred**: the static hosts of the method it called, plus the hosts of URLs in its own arguments, plus any URL GenVM printed in a fetch error. Whether a block ran, failed, or split the validators is **observed**. A transaction counts as having **consensus trouble** when, in its final round, a validator voted disagree or timed out, or it needed more than one round.

**Live probe** ([`contracts/web_probe.py`](contracts/web_probe.py), [`scripts/probe_live.py`](scripts/probe_live.py), [`scripts/targets.py`](scripts/targets.py)). The 36 most-used hosts, each with one URL of the shape contracts use and fetched the way most contracts fetch it (GET for APIs, the renderer for pages). Two methods:

- `observe` (three rounds: A, then B five minutes later, then C forty minutes after A): only the leader fetches, and the receipt keeps per endpoint the HTTP status, body size, a few CDN and cache headers (presence only for ids and cookies), bot-wall markers, and four fingerprints of the body: `raw` (the bytes), `canon` (JSON re-serialised with sorted keys, or text with whitespace collapsed) and `mask` (`canon` with every digit run replaced by `0`). Pages fetched with the renderer get a plain GET beside them, because only GET returns a status and headers.
- `agree` (one transaction per endpoint): the leader and every validator fetch the URL and vote on whether their `raw` fingerprints are equal. The votes are the measurement. Where the vote split, a second `agree` compared `mask` fingerprints.

49 transactions in all (1 deploy, 12 observe, 36 agree), at most two leader rotations each. Every endpoint was fetched at most a few dozen times over 44 minutes, all public, unauthenticated, read-only URLs of GenLayer's own repositories, posts and handles or well-known public records. Left out on purpose: `opendata.aemet.es` (its URLs need an API key), `www.linkedin.com` (its terms forbid automated access to member profiles) and tenant hosts. The CDN is read from the headers (`cf-ray` is Cloudflare, `x-amz-cf-id` CloudFront, `x-fastly-request-id` or `x-timer` Fastly, and so on; [`webdeps/analysis.py`](webdeps/analysis.py), `provider_from`).

## 2. What contracts read

51.9% of studionet's contract sources call the web API, and most of those also call an LLM (2,386 of 2,665). By call site, raw HTTP (`get`, `request`, `post`, `head`: 2,501) and the browser renderer (`render`, `get_webpage`: 1,853) split about 57 to 43. 958 of the 4,354 web calls run under `strict_eq`, which needs every validator's result to be byte-identical; 818 under an LLM comparison (`prompt_comparative` or `prompt_non_comparative`), and 2,327 under a coded validator function (a call reached from more than one method can count under more than one rule).

![Where the URL comes from](charts/url_origins.png)

**Most of the web is chosen by users, not by code.** Only 854 of the 2,794 web-reading contracts (31%) fetch a host written into the contract. The rest fetch URLs that callers pass in or store: evidence links, proof URLs, repository paths, pages to judge. For 934 of them the caller's URLs appear in transaction arguments, so their domains are counted here; for 1,006 they never do (the URL arrives in a storage field that is not decoded, or is derived from other text), and those contracts have no known host at all. This is the largest blind spot of any dependency map of GenLayer: a third of web-reading contracts depend on whatever the next caller links to.

**The named domains** ([`data/domains.csv`](data/domains.csv)): GitHub's API and raw-file hosts first, then Wikipedia, BBC, Vercel-hosted apps, GenLayer's own sites (Studio's RPC, docs, portal), CoinGecko, X, Coinbase and Pyth. One pattern stands out: a family of 20 contracts reads the current time from five web pages (Cloudflare's `/cdn-cgi/trace` on three sites and two Ethereum beacon nodes' latest header), because GenVM's clock is the transaction's submission time ([determinism-replay](../determinism-replay/), section 5). Those five pages carry 5.5% of all observed web transactions.

## 3. Concentration and blast radius

![Blast radius](charts/blast_radius.png)

Across 3,164 contract-domain pairs the effective number of domains is 24.8: the top 5 domains hold 37.4% of the pairs and the top 10 hold 51.9%. That is diverse at the domain level, but domains are not independent:

| If this is down | Contracts that reach it | Of which reach nothing else known | Observed web transactions |
|---|---:|---:|---:|
| **GitHub** (API, raw files, Pages) | **606 (21.7%)** | 118 | 16.3% |
| ...raw.githubusercontent.com alone | 332 (11.9%) | 30 | 7.5% |
| ...api.github.com alone | 209 (7.5%) | 19 | 10.1% |
| Wikimedia | 178 (6.4%) | 21 | 3.6% |
| BBC | 156 (5.6%) | 60 | 3.4% |
| GenLayer's own sites | 135 (4.8%) | 26 | 2.9% |
| **Fastly** (edge for raw.githubusercontent.com, bbc.com, arxiv.org) | **497 (17.8%)** | 100 | 11.0% |
| **Cloudflare** (edge for 20 of 36 probed endpoints) | 415 (14.9%) | 113 | **18.2%** |

"Reach nothing else known" counts contracts whose every known host is in that unit and which fetch no run-time URL, so an outage leaves them with no source at all. Full rankings per host, domain, operator and provider are in [`data/blast_radius.csv`](data/blast_radius.csv).

The provider rows cover only the probed hosts, which account for 58.8% of contract-host pairs and 64.3% of observed transactions with a known host; the true Cloudflare and Fastly shares are higher, not lower. They also understate correlation in another way: on studionet every validator runs inside the same Studio backend and so, by inference, fetches from the same network location. A site that rate-limits or blocks that location blocks every validator at once (section 5).

## 4. What the receipts show

Of 7,977 finalized transactions whose called method reaches a web call, 6,330 actually ran a non-deterministic block. Fetch failures rarely surface: only 125 ended with a fetch error in the leader's output and 92 returned a value marked unavailable, because most contracts catch fetch errors and fall back to a default. The errors that did surface name HTTP 404 (37), 403 (24), 429 (7) and 5xx (10), and GenVM causes `WEBPAGE_LOAD_FAILED` (33), `MALFORMED_URL` (17), `SENDING_REQUEST` (13, for example a time API that no longer answers) and `TLD_FORBIDDEN` (4).

![Consensus trouble by kind of transaction](charts/consensus_trouble.png)

**Consensus trouble is mostly an AI matter, and the web adds its own.** 30.9% of transactions that only call an LLM ran into trouble. Web transactions that also involve an LLM are about the same (32.5%). Web reads with no AI anywhere (no LLM call in the contract, and the web result judged by `strict_eq` or a coded validator) had trouble in 13.5% of 436 transactions. Within those, GET reads had 12.3% and rendered pages 42.9% (only 14 transactions, so the interval is wide), and `strict_eq` 16.5% against 9.7% for coded validators. Across all web transactions, a host fixed in the code goes with 21.5% trouble and a caller-supplied host with 40.5%. Disagreement after a web call is real but is not the main source of failed rounds on studionet: the LLM is.

## 5. Live probe

![Live probe matrix](charts/probe_matrix.png)

Per endpoint: [`data/probe_endpoints.csv`](data/probe_endpoints.csv); the full transaction log, receipts and stored observations: [`data/probe_run.json`](data/probe_run.json).

**Six endpoints failed in every round**, and contracts that reach them (221, 7.9% of web-reading contracts) cannot get a good answer from them from studionet today:

| Endpoint | What GenVM got | Contracts that reach the host |
|---|---|---:|
| x.com (post pages, rendered) | 403, "Access to x.com was denied" (a plain GET returns 200 with a page that needs JavaScript) | 100 |
| hermes.pyth.network (latest price) | 401 | 52 |
| ipfs.io (gateway) | 429, rate limited | 51 |
| w3s.link (gateway) | 429, rate limited | 19 |
| cloudflare-ipfs.com (gateway) | no connection (`SENDING_REQUEST`); Cloudflare announced the retirement of this gateway in 2024 | 13 |
| www.reuters.com (rendered) | 401 behind a DataDome bot wall | 10 |

The two 429s come from IPFS gateways that throttle per client, which on studionet appears to be one shared client for all validators. Rate limits that are per IP turn into network-wide limits.

**On every one of the six, the validators agreed unanimously.** A blocked fetch is perfectly consistent: every validator gets the same 403. This is the quiet risk in web reads. A contract that turns "could not fetch" into a verdict ("no such post", "price 0", "claim rejected") finalizes that verdict with full agreement. Consensus protects against validators disagreeing, not against all of them seeing the same refusal.

**Volatility.** Of the 30 endpoints that answered, 15 returned the same bytes in all three rounds, 15 changed between rounds minutes apart, and 8 still changed after every digit was masked (live block lists, rendered news pages, GitHub's HTML with per-request tokens). When validators fetched the same URL at the same moment, 24 of 30 agreed byte for byte and 6 split: github.com's HTML, the three Cloudflare `/cdn-cgi/trace` pages, Open-Meteo's forecast and OSV's vulnerability record. Masking digits fixed 4 of the 6 (Open-Meteo's answer differs in a `generationtime_ms` field; the trace pages in their timestamp), and two stayed split (GitHub's HTML and one trace page). Fast-moving JSON (block heights, prices) agreed at the same moment though it changed minute to minute: a validator's fetch follows the leader's by a second or two.

## 6. Does a volatile endpoint mean consensus trouble?

![Volatility vs consensus trouble](charts/volatility_vs_trouble.png)

No, not by itself. Across the 29 probed hosts with at least 10 observed transactions, the number of probe rounds in which an endpoint's body changed does not track how often transactions reaching it ran into trouble (Spearman rho = -0.21, permutation p = 0.26). The scatter shows why. The five clock pages change on every fetch, yet transactions reaching them had trouble only 6 to 8% of the time, because the contracts that read them compare with a tolerance. Perfectly stable endpoints such as `docs.genlayer.com`, `httpbin.org/get` and Wikipedia's API sit at 47 to 69%, because what goes wrong there is the LLM judging the page, or a `strict_eq` over text the contract builds around the fetch. The endpoint sets the noise; the contract's comparison decides whether the noise becomes disagreement.

## 7. Recommendations

**For contract authors**

1. **Prefer a stable JSON API to a rendered page.** In the no-AI subset rendered pages had more than three times the trouble rate of GET reads, and every bot wall in the probe was on a page, not an API. If a page is all there is, extract the one fact you need before comparing.
2. **Canonicalise before you compare.** Parse JSON, keep only the fields the decision needs, drop request ids, generation times and fetch timestamps, and round numbers to fixed-point integers. Masking digits alone turned 4 of the 6 split endpoints into agreement. [glfx](../../integrations/glfx/), [gledgar](../../integrations/gledgar/), [glevm](../../integrations/glevm/) and [glsat](../../integrations/glsat/) show the pattern end to end on ECB rates, SEC filings, EVM chains and satellite weather.
3. **Ask for settled, addressable data.** A filing by accession number, a block by number, yesterday's weather from an archive, a commit by hash: values that will not change between the leader's fetch and the validators'. "The latest" of anything is a race.
4. **Never turn a failed fetch into an answer.** Return three outcomes: yes, no, and unknown. Unknown reverts or retries later. All six failing endpoints in the probe got unanimous agreement on the failure. [gledgar](../../integrations/gledgar/) treats a 403, a 429, a 5xx or a redirect as unknown for this reason.
5. **Spread fallbacks across operators, not just hosts.** `api.github.com` and `raw.githubusercontent.com` are one company; ipfs.io and w3s.link both answered 429 behind the same edge network. Read two or three independent sources and take a median with a tolerance, as [glfeeds](../../integrations/glfeeds/) does for prices (Coinbase, Kraken, CoinGecko).
6. **Do not use a web page as a clock.** It splits validators byte for byte. `gl.message_raw["datetime"]` is the transaction's own time, the same for every validator ([determinism-replay](../determinism-replay/)).
7. **Treat caller-supplied URLs as untrusted input.** They are two thirds of the web reads here and carry 40.5% trouble. Allow-list domains where you can, cap sizes, and clean a page before a model reads it ([glshield](../../integrations/glshield/)).
8. **Cache what was agreed.** Once a fetch has been accepted, store its value (or a hash of the evidence) in the contract and let later calls read the stored value. Every repeat fetch is another chance to disagree and another request against someone's rate limit.
9. **Check before deploying.** [preflight](../../tools/preflight/) flags the equivalence patterns that made validators disagree on studionet, offline, and can run a contract's inputs live.

**For GenLayer**

- Record, per web call, the host, HTTP status and a hash of the body in the transaction receipt. That would turn every inferred number in this study into an observed one, and let authors see why a round split.
- Document the network identity validators fetch from (on studionet, apparently one shared location) and any response caching, so authors can plan for per-IP rate limits.
- Consider a built-in "fetch once, attest, reuse" primitive for public data, which would also spare third-party sites the repeated fetches of every validator in every round.

## Reproduce

```bash
cd research/web-dependencies
pip install -r requirements.txt
# the studionet crawl from ../determinism-replay (raw data stays outside the repository):
#   (cd ../determinism-replay/scripts && python collect.py --minutes 40 --workers 4 && python sample_blocks.py --days 45 --calls 1500 --workers 5 --seed 7)
./run_all.sh            # build the private inputs, scan 5,219 sources, observe, analyse, chart, test (~2 min on 2 cores)
./run_all.sh --probe    # also re-run the live probe (<= 57 studionet transactions, about 45 minutes)
python -m pytest        # 65 tests, offline
```

The probe keeps a throw-away signing key outside the repository (`GLKIT_KEYS`, default `~/.config/glkit/keys.json`) and never prints it. A re-run will give different volatility and failure results: that is the point of the measurement. The static and receipt numbers move as studionet grows.

## Limits

- **Studionet only, and a crawl, not a census.** The crawl reached 3,652 contracts and roughly 2% of recent traffic ([determinism-replay](../determinism-replay/), section 1). Bradbury and Clarke contracts are not covered.
- **Which host a transaction fetched is inferred.** Receipts do not record URLs; the static map of the called method stands in, plus URLs in the call's arguments and in error text. A method that can reach several hosts counts for each. Hosts carried in storage structs that are not decoded are missed; 1,006 contracts have no known host.
- **The static map is an over- and under-approximation.** It follows helpers through every call site rather than one call path, and does not follow values through other contracts or through JSON fields. 235 contracts whose only web calls are run-time URLs also contain URL constants that may be what they fetch; they are not counted.
- **Operators and CDNs are inferences.** Operators come from a curated table; CDNs come from response headers seen by the probe, only for the 36 probed hosts. A CDN can serve one host from several networks.
- **"Consensus trouble" includes disagreements an LLM caused.** The no-AI subset isolates web reads, but it is small (436 transactions, 14 rendered).
- **The probe is one morning from one place.** Studionet's validators all run in one Studio backend, so the probe's "validators at the same moment" are close in time and, as far as can be told, share a network location; validators on separate machines would see more differences, not fewer. Rate limits and bot walls depend on the fetcher's reputation at that hour.
- **Bot-wall markers are text matches** ("captcha", "just a moment", ...) and count only on refused or very short pages.

## Sources

- GenVM web API: GenVM v0.2.16 release, `py-lib-genlayer-std`, `genlayer/gl/nondet/web.py` (`request`, `get`, `post`, `render`, `Response`).
- Studionet JSON-RPC (`eth_getTransactionByHash`, `gen_getContractCode`, `sim_getTransactionsForAddress`), read December 3 and 4, 2026 UTC; record layout as documented in [determinism-replay](../determinism-replay/) section 1.
- Public Suffix List as bundled with `tldextract` 5.4.0.
- This study's probe: contract and transactions in [`data/probe_run.json`](data/probe_run.json).

Earlier reports in this repository: [ai-monoculture](../ai-monoculture/) (the LLM side of the same question: which model providers consensus depends on), [determinism-replay](../determinism-replay/) (the crawl this study reuses; deterministic code), [validator-accuracy](../validator-accuracy/) and [vote-independence](../vote-independence/) (how validators disagree).

Part of [clarke-validator-kit](../../README.md) · 3books / ForeignRiches Capital.
