# Pre-registration: the eleven rules between `gl.nondet.web.render` and the page, each shown on studionet

Committed and pushed before the first studionet transaction. Changes after this commit go to `PREREG_AMENDMENTS.md`, dated, with the reason. The sha256 of this file is in `PREREG.sha256`.

## Question

When an Intelligent Contract calls `gl.nondet.web.render(url, mode=..., wait_after_loaded=...)`, what does it get back, and when does it get an error instead? The answer is spread over four layers: the Python standard library, the GenVM host, the Lua web module and the webdriver (headless Chromium driven by Puppeteer). The docs page on web access (genlayer-docs `264e880`, `pages/developers/intelligent-contracts/features/web-access.mdx`, 104 lines) states none of the rules below. I state each rule from the source, then show it on studionet with one small page and one transaction, so builders can see the behaviour of the webdriver studionet actually runs, not only the source.

Item 64 (text a page hides from people) is a separate study; this one does not test concealed text.

## Pins

| What | Pin |
|:--|:--|
| GenVM source | `genlayerlabs/genvm` `abb71bf891695b737e6a4f5211f4740a3b25543d` |
| Studio | `genlayer-studio` `v0.123.6` (`41c7366b4384e6d2f50133d51b3c242bf50282af`); `docker-compose.yml:229-230` runs `yeagerai/genlayer-genvm-webdriver:0.0.12` |
| Contract runner on studionet | `py-genlayer:1jb45aa8ynh2a9c9xn3b7qqh8sm5q93hwfp7jqmwsfhh8jpz09h6` (v0.2 API, the one studionet accepts) |
| SDK | genlayer-py `0.19.2` |
| Probe pages | `yoyoblair333-wq/clarke-network-dashboard` commit `62c951bb9fb51f690c2531552ce746ad942a58c6`, served by GitHub Pages at `https://yoyoblair333-wq.github.io/clarke-network-dashboard/webprobe/rules/`; byte copies in `pages/` |

The source pins are what the rules are read from. Studionet's webdriver image `0.0.12` may be older than `abb71bf`; I could not read the image (Docker Hub is not reachable from my build machine), so every rule is reported with the build it was observed on: arm L is the `abb71bf` webdriver run locally, arm S is studionet.

## The eleven rules (source says)

| Rule | Source says | Source lines (genvm `abb71bf` unless noted) |
|:--|:--|:--|
| R01 | Text mode returns `document.body.innerText`, then each line is trimmed, every run of whitespace inside a line becomes one space, and 3 or more newlines become 2. | `modules/webdriver/src/prj/src/index.ts:50-56, 116-123` |
| R02 | HTML mode returns `document.body.innerHTML`: the body only. The `<title>`, `<meta>` tags and JSON-LD in `<head>` never arrive (and neither do the `<html>`/`<body>` tags themselves). | `index.ts:125-129` |
| R03 | Navigation waits for `domcontentloaded`, not `load` or network idle. Content written later is missing unless the contract passes `wait_after_loaded`, which is a sleep after that event. | `index.ts:93, 232-234, 258-269`; std `runners/genlayer-py-std/src/genlayer/nondet/web.py:137-190` |
| R04 | `wait_after_loaded` is capped at 60 s twice: the host clamps it (`max_wait_after_loaded` default 60 s) and the webdriver clamps it again (`GVM_WEBDRIVER_MAX_WAIT_AFTER_LOADED`, default 60 s). | `modules/implementation/src/web/handler.rs:60-70`, `config.rs:10-12`; `index.ts:35-38, 258-269` |
| R05 | The page load times out after 30 s; a timeout comes back as resulting status 408 (`Navigation timeout`). | `index.ts:58-60, 93, 232` |
| R06 | The viewport is 1920/2 × 1080/2 = 960 × 540, so a responsive page shows the layout it would show on a tablet. | `index.ts:241` |
| R07 | The Lua module raises a non-fatal `WEBPAGE_LOAD_FAILED` (with `status` and `body` in its context) for any resulting status outside 200-299 and 304. | `modules/install/config/genvm-web-default.lua:4-6, 33-45` |
| R08 | A navigation error not classified as timeout (408), DNS (502), refused or offline (503) or certificate (495), and a navigation that yields no response, comes back as 418. | `index.ts:31, 58-71, 101-106` |
| R09 | A page whose JavaScript heap passes 1,024 MB (`GVM_WEBDRIVER_MAX_PAGE_HEAP_MB`, checked every 200 ms) comes back as 507. | `index.ts:33, 141-200, 289-294` |
| R10 | Only `http` and `https` URLs are rendered; any other scheme raises `SCHEMA_FORBIDDEN` before the webdriver is called. | `modules/install/lib/genvm-lua/lib-web.lua:27-32, 62-71`; `genvm-web-default.lua:10` |
| R11 | The host reads the webdriver's answer only up to `size_limit`, which is not a contract parameter: it is 3/4 of the contract's remaining memory, and a render needs at least 128 MiB free, so the limit is never below 96 MiB. A larger body is not cut: the read fails with `READING_BODY`, a fatal error. | `executor/src/wasi/genlayer_sdk.rs:1063-1087`; `genvm-web-default.lua:24`; `modules/implementation/src/scripting/mod.rs:271-286, 309-318` |

Two corrections to my backlog wording, made from the source before any transaction: R08 is not "a page that never answered" in general (DNS failure is 502 and a refused connection 503; 418 is the fallback for everything else and for no response), and R11 is not a cut (it is an error).

## Probes (one page and one transaction per rule)

`prereg/plan.json` lists the exact URLs and modes. Every transaction also renders the control page in text and html mode first (records 0 and 1).

| Rule | Page | What the transaction renders | Predicted on studionet |
|:--|:--|:--|:--|
| R01 | `r01-text.html` (a `<pre>` with double spaces, tabs, leading/trailing spaces, 4 blank lines; three `&nbsp;`) | text | lines trimmed, no whitespace runs, at most one blank line in a row; `R1-PRE two spaces and tabs`, `R1-NBSP three no-break spaces` |
| R02 | `r02-html.html` (title, description, og:title and JSON-LD markers in `<head>`) | html, text | body marker present; none of the head markers; no `<title`, `<head`, `<body`, `<html` |
| R03 | `r03-late.html` (`R3-EARLY` written before DOMContentLoaded, `R3-LATE` 3 s after) | text; text with `wait_after_loaded="6s"` | first without `R3-LATE`, second with it |
| R04 | `r04-wait-cap.html` (prints milliseconds since the script ran, every 100 ms) | text with `wait_after_loaded="75s"` | `R4-ELAPSED-MS` between 58,000 and 63,000 (not about 75,000) |
| R05 | `r05-load-timeout.html` (a head script holds the parser 38 s) | text | `WEBPAGE_LOAD_FAILED`, status 408 |
| R06 | `r06-viewport.html` (prints `innerWidth`×`innerHeight` and a 600/1024 px breakpoint) | text, screenshot | `R6-VIEWPORT=960x540`, `R6-LAYOUT=tablet`; PNG 960 × 540 |
| R07 | `r07-missing.html` (does not exist; GitHub Pages answers 404) | text | `WEBPAGE_LOAD_FAILED`, status 404 |
| R08 | `r08-download.bin` (4 KB served as `application/octet-stream`, which Chromium downloads: `net::ERR_ABORTED`) | text | `WEBPAGE_LOAD_FAILED`, status 418 |
| R09 | `r09-heap.html` (holds 64 MB and prints `performance.memory`) | text | not provoked; recorded: `limit-MB` (1,120 on arm L, which is what `--max-old-space-size=1024` gives) |
| R10 | `ftp://ftp.example.com/...`, `data:text/plain,...`, and the control page over plain `http://` | text ×3 | `SCHEMA_FORBIDDEN` twice; the http control renders |
| R11 | `r11-big.html` (131,072 numbered lines, 4,587,680 characters of text) | text | not provoked; recorded: returns whole, sha256 equal to arm L |

**Why R09 and R11 are not provoked.** R11's limit is at least 96 MiB of rendered text; a page that big is not a harmless test of a shared service. For R09, pilot P1 (below) showed that on the `abb71bf` build a page growing its heap to 1,300 MB did not reach the 507 branch: the renderer stalled for 200 s and the webdriver answered HTTP 500, which the host turns into a fatal `STATUS_NOT_OK`. Tying up studionet's shared renderer for minutes is not acceptable, so R09 is recorded from what the page can see (`performance.memory`, the number the monitor reads) and is not scored as held.

## Pilots (disclosed, not scored)

- **Arm L dry run.** Before this file, I ran every probe through the `abb71bf` webdriver locally (`scripts/local_source_arm.py`, which also does what the Lua module and host do: scheme check, 60 s clamp, status check). Result: `data/local/arm_L_abb71bf.json`. All nine provoked rules are HELD on arm L under the checks below. Nothing was sent to studionet.
- **P1.** The first R09 page (grow to 1,300 MB) on arm L: HTTP 500 after 200.2 s (`data/local/pilot_P1_heap_1300mb.txt`). The page was then replaced.

## Scoring

Checks per rule are frozen in `prereg/rules.json`; `verify.py` implements them. An error record counts as cause X when X is among the causes the exception reports, and its status is the `status` in the exception's context.

- **HELD**: every check passes. **DIFFERS**: any check fails; the post then lists both behaviours. **NOT_PROVOKED**: R09 and R11, by design; recorded, never counted as held.
- **H1**: at least 9 of the 11 rules are HELD on studionet. Since R09 and R11 cannot count, H1 is supported only if all of R01-R08 and R10 hold.
- **Negative control.** The control page (`control.html`, static text, no scripts or styles) is rendered in text and html mode in every one of the 11 probe transactions. NC1: all 11 text records have one sha256, and all 11 html records have one sha256. NC2: the text record equals arm L's. NC3: the control over plain http (R10) equals the text record. Any difference is noise and is reported, not explained away.
- **Secondary (no verdict):** each studionet record is compared with arm L's by sha256 (or by cause and status for errors).

## Studionet use

- A fresh throw-away key (role `web-render-rules` in `~/.config/glkit/keys.json`, outside the repo, never printed).
- Planned transactions: 13 (1 faucet call, 1 deploy, 11 probes). Hard cap: 16 including retries. A probe is re-sent only if its transaction failed for a reason that is not the rule's outcome (for example a timeout before a receipt); every attempt stays in `data/studionet/run.json`.
- Fees from `client.estimate_transaction_fees()`. Validators accept the leader's record without rendering, so each spec is one browser visit.
- Reads: one `get_runs` after the last probe.

## Frozen files

| File | sha256 |
|:--|:--|
| `contracts/render_rules_probe.py` | `097b6568d2fead9fe20705620b207e3d6fcdffab5fb609c967576d09da0eccac` |
| `prereg/plan.json` | `363057695262aa83ce43d59743517db4307cc4eaf566efeeeee45be4be44b500` |
| `prereg/rules.json` | `a51a6cb72fa9fc8166a6003921979f2dfe5beb15fbf1af78f3e2f0cf1514c504` |
| `scripts/common.py` | `6564f11013041f1b83b8b585c5bb394ce6024f9a58e3e760d6ea2881c2f36eb5` |
| `scripts/run_studionet.py` | `4f4eec80cb6b04bfb26d42e6af0cfb1010dbd360c6afd5b1b39e349704228a06` |
| `scripts/local_source_arm.py` | `c43ec585d21d089ed6c76881f67a411691d26d03cfdc7451315f7c74b6c24629` |
| `data/local/arm_L_abb71bf.json` | `e0022101ac62f9a157aa4206fee00503c4764c4fff445c5493809f8193f98f97` |
| `data/local/pilot_P1_heap_1300mb.txt` | `2a803c0be2e8c31ee2cb2aae87f25174c4713282e8c404c99d5574dc76beefa0` |
| `pages/control.html` | `83a263e3b0e802a1411e29b1d0c374fa3770659b2fb0623812e44dd67ed615d0` |
| `pages/index.html` | `0ffdeb2316516e93b2afab7cf77c6235f0b45517433ebb9f3b1d27c564aa1ad6` |
| `pages/r01-text.html` | `c525633b325f1f48786aecfe8882d08c9fe65af6328db2e8c2c76b135024228f` |
| `pages/r02-html.html` | `2ac7b6df5e3b493406df64a0953b8e46fb84a883ef1603780a2158cb623b268a` |
| `pages/r03-late.html` | `4ef6f85d67d06864aa516fcbac5ff5615d2f4ce718a93e94e938f23bbd2829e0` |
| `pages/r04-wait-cap.html` | `0d4821c838b3a8628c13e6e435d51731eeb5676399edacffd6c277c87e630985` |
| `pages/r05-load-timeout.html` | `574ccca99a24e53669fb7e5eaaede44f7d8b617378dd5f8c36933fffa2e4ff95` |
| `pages/r06-viewport.html` | `81d5ad37d9e5a1d53645889640e788aea90b41381d3d1bbd4dfd466cbf6463bc` |
| `pages/r08-download.bin` | `a2e659dacb4691e887ac0139f8893d04764ee197d70fb73d3190d56113d18e3e` |
| `pages/r09-heap.html` | `08b98cdaf2a05be0264314744eb2c59fe322f55d859e70593c78044ce0d4e7ff` |
| `pages/r11-big.html` | `0c0ecc2902d030895a87145b642f47dee5d65b4b9414e94633aff97488f042ab` |
