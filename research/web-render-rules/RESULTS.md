# Results: the eleven render rules on studionet

Every number here is re-derived from `data/` by `python3 -I verify.py` (21/21). Checks are the ones frozen in `prereg/rules.json` before the first transaction (PREREG.md sha256 `ea0d07f3…c862`, commit `2c5a8141`). Arm L is genvm `abb71bf`'s webdriver run locally; arm S is studionet (Studio `v0.123.6`, webdriver image `0.0.12`, runner `py-genlayer:1jb45aa8…`), 2026-12-05.

## Hypothesis

**H1 (at least 9 of 11 rules hold unchanged on studionet): supported.** 9 HELD, 0 DIFFERS, 2 NOT_PROVOKED by design (R09, R11). Every provoked rule also held on arm L.

## Per rule

| Rule | Source says (genvm `abb71bf`) | Studionet showed | Verdict |
|:--|:--|:--|:--|
| R01 | Text mode = `body.innerText`, lines trimmed, whitespace runs to one space, 3+ newlines to 2 (`index.ts:50-56, 116-123`) | `R1-PRE two spaces and tabs`, `R1-NBSP three no-break spaces`; 0 untrimmed lines, 0 whitespace runs, longest newline run 2. Also: `<b>bold</b><i>italic</i>` arrives as `bolditalic` (no space is added between inline elements) | HELD |
| R02 | HTML mode = `body.innerHTML` only (`index.ts:125-129`) | 212 characters starting `\n<h1>`; none of the title, description, og:title or JSON-LD markers; no `<head>`, `<body>` or `<html>` tag | HELD |
| R03 | Loaded at `domcontentloaded`; later content needs `wait_after_loaded` (`index.ts:93, 232-234`) | Without a wait: `R3-EARLY` only. With `"6s"`: `R3-EARLY` and `R3-LATE` | HELD |
| R04 | Wait capped at 60 s by the host and by the webdriver (`handler.rs:60-70`, `config.rs:10-12`, `index.ts:35-38`) | Asked for `"75s"`; the page's clock read `R4-ELAPSED-MS=60001` (arm L: 60001). The transaction cannot tell which of the two clamps acted | HELD |
| R05 | Load timeout 30 s → status 408 (`index.ts:58-60, 93`) | `WEBPAGE_LOAD_FAILED`, status 408, body `Navigation timeout` | HELD |
| R06 | Viewport 960 × 540 (`index.ts:241`) | `R6-VIEWPORT=960x540 DPR=1`, `R6-LAYOUT=tablet`; screenshot PNG 960 × 540 (24,465 bytes; arm L 25,977, different bytes) | HELD (on the re-sent transaction, amendment A2) |
| R07 | Status outside 2xx/304 → `WEBPAGE_LOAD_FAILED` (`genvm-web-default.lua:4-6, 33-45`) | `WEBPAGE_LOAD_FAILED`, status 404, body = GitHub Pages' 404 page as text | HELD (on the re-sent transaction, amendment A4) |
| R08 | Unclassified navigation error or no response → 418 (`index.ts:31, 58-71, 101-106`) | A file the browser downloads: `WEBPAGE_LOAD_FAILED`, status 418, body `Navigation error: net::ERR_ABORTED at …` | HELD |
| R09 | JS heap over 1,024 MB → 507 (`index.ts:33, 141-200, 289-294`) | Not provoked. The page read `limit-MB=3586` and `total-MB=10` while holding 64 MB; arm L read `limit-MB=1120`, `total-MB=84`. So studionet's renderer does not run with `abb71bf`'s `--max-old-space-size=1024`, and its memory numbers are coarse (no `--enable-precise-memory-info`): the `0.0.12` image differs from `abb71bf` here | NOT_PROVOKED |
| R10 | Only http/https (`lib-web.lua:27-32, 62-71`) | `ftp://` and `data:` both `SCHEMA_FORBIDDEN` (context names the scheme); the control over plain `http://` rendered, identical to the https record | HELD |
| R11 | Body read up to `size_limit` (3/4 of remaining memory, ≥ 96 MiB); larger fails with `READING_BODY` (`genlayer_sdk.rs:1063-1087`, `scripting/mod.rs:271-286`) | Not provoked. 4,587,680 characters came back whole, sha256 equal to arm L | NOT_PROVOKED |

## Negative control

The static control page was rendered in text and html mode in all 11 probe transactions: 1 distinct text sha256 (`61b637c4…255b`) and 1 distinct html sha256 (`8e5bc8cc…560b`), all 22 renders returned. The text equals arm L's, and the control over plain http (R10) equals it too. No noise observed.

## Studionet against the source build (secondary)

38 records compared (22 control renders and 16 rule renders). 36 are identical to arm L by sha256 (or by cause and status for errors; the R07 404 bodies differ because arm L served the pages from a local server). The 2 that differ are the R06 screenshot bytes (same 960 × 540 size) and the R09 memory numbers above.

## What went wrong in the run

- R06's first transaction failed before any rule was tested: the host could not reach `studio-webdriver:4444` for the control page (`SENDING_REQUEST`, "GenVM crashed 3 times"). It came 40 s after R05, whose page blocks the renderer for 38 s on purpose. I cannot see the webdriver's logs, so I cannot say whether R05 caused it.
- After that, R05 and R06 stayed `ACCEPTED` and R07 stayed `PENDING` at queue position 0 for over 40 minutes, while other senders' transactions finalized. A second copy of the contract took the remaining probes (amendments A1-A4). Final snapshot: `data/studionet/tx_status.json`.

## Transactions (16, the hard cap)

Sender `0xF771F856dc6F5a20c55974dBFa77eF5E1c79E947`. First contract `0x97F0B9eAA2179cfE5Aa11bC7764A0b2934A3A6A9`, second `0xe4A5cfcDe6e5B3b53C952991226Ecf77E2249e36`.

| Step | Hash | Final status |
|:--|:--|:--|
| faucet | `a981e1825b49c6c91ae645859be94c8cc81c976f359951d77ffcbf88873c2fc3` | FINALIZED |
| deploy | `0xe51bf602b2a7a7155782eb54b6458803303069a7821c355ac500d105eb12a4d1` | FINALIZED |
| R01 | `0x0a2642eb4da7b998c79d28d9c766b9195b3c4210a9b3df183d1aa27c710b1005` | FINALIZED |
| R02 | `0x01fa134c500b39a0ba40f0b16370866dd2fe036d1b2e7f94840c1b2851fea7bc` | FINALIZED |
| R03 | `0xbf3a5c3baa978fca5ee8cc6047bd1072101d4ae46f57e51b06b990c3d68a1e66` | FINALIZED |
| R04 | `0x28868f244f464ea758de6ec0597cb8db9309644ea8641dc24af7b933b5f0b8f8` | FINALIZED |
| R05 | `0x0d61b2b1a279975e89065771b26debf72389df4ca2dfb16617ea9759e5d93fc8` | ACCEPTED |
| R06 (failed, infrastructure) | `0x328baed0b925f083a83bf11cd658a8ba588660b0b851248ec7bfb3c5de68c494` | ACCEPTED, NO_MAJORITY |
| R07 (never processed) | `0xc9b397d1e3a7c836b3100b71ba26ddc2be361ebf90489d3046271b713291265d` | PENDING |
| deploy2 | `0x0675a229fa3ec97e0912b83e83905abc0fc1f1377f6a746b7a7cffb2df664a96` | FINALIZED |
| R08 | `0x3806226849077fe941c0f176734f1a3bab1353a032232c05d47ee31920e303fc` | FINALIZED |
| R09 | `0x7c26513a95cef4b909e8378cb97fc0f14b1e5186f842d26419fdfb3f319bb6c3` | FINALIZED |
| R10 | `0xb129aab42d99127ba2cbeae1826785be677ca4c7bf6814d62a9c79adac25a1d3` | FINALIZED |
| R11 | `0x9ad93d5e71faa0796773968b77834e7b4111c15d583f27fee1cc5ee47131696a` | FINALIZED |
| R06 retry | `0x52943653e7ed465513cdf01cff584160c59d03f197f0f67f078284030bf676c8` | FINALIZED |
| R07 retry | `0x821a60a3a6e9525033a34f15161c0af8647ee0e4d7a3fb8cd7729116d7a595a4` | FINALIZED |
