# What your contract gets from a web page: the eleven rules between `gl.nondet.web.render` and the page

**In plain English:** when an Intelligent Contract renders a web page, it does not get what you see in your browser. Between the contract and the page sit four layers: the Python standard library, the GenVM host, a Lua web module and a headless Chromium webdriver. Together they decide what arrives. I read the rules out of the source (genvm `abb71bf`), wrote one small test page per rule, and rendered each one from a contract on studionet, so every rule is shown on the webdriver studionet actually runs (`0.0.12`), not only in code. **9 of the 11 rules hold exactly as the source says; none differs; 2 were deliberately not provoked** (the 1 GB memory limit and the ~96 MiB body limit, which are not safe to hit on a shared service). One thing does differ from the source build: studionet's browser runs without `abb71bf`'s 1 GB heap flag and reports coarse memory numbers, so the 507 rule cannot be assumed to behave as the source reads there.

The builder version, with examples: [my blog post](https://yoyoblair333-wq.github.io/clarke-network-dashboard/blog-web-render-rules.html). Paste-ready docs text for `features/web-access.mdx`: [`docs_patch/web-access-render-rules.mdx`](docs_patch/web-access-render-rules.mdx).

Independently checkable: the rules, pages, checks and predictions were committed before the first transaction (`PREREG.md`, sha256 `ea0d07f30dbe3e787235ad43a77b4a4b4a6d99d066ea7155e2de8b4d941ec862`, commit `2c5a8141`). `python3 -I verify.py` re-derives every number from `data/` with the standard library only: 21/21 checks, including the negative control and the pre-registration hashes. Amendments made during the run are in `PREREG_AMENDMENTS.md`.

## The rules

| # | Rule | Source (genvm `abb71bf`) | Studionet |
|:--|:--|:--|:--|
| 1 | Text mode is `body.innerText`, whitespace collapsed (lines trimmed, runs to one space, blank lines to one) | `webdriver/src/prj/src/index.ts:50-56, 116-123` | held |
| 2 | HTML mode is the body only: no `<title>`, meta tags or JSON-LD | `index.ts:125-129` | held |
| 3 | The page counts as loaded at `DOMContentLoaded`; later content needs `wait_after_loaded` | `index.ts:93, 232-234` | held |
| 4 | `wait_after_loaded` is capped at 60 s, by the host and again by the webdriver | `implementation/src/web/handler.rs:60-70`, `config.rs:10-12`; `index.ts:35-38` | held (75 s asked, 60.0 s waited) |
| 5 | The page load times out at 30 s → status 408 | `index.ts:58-60, 93` | held |
| 6 | The viewport is 960 × 540, so responsive pages show their tablet layout | `index.ts:241` | held (text and PNG) |
| 7 | Any status outside 2xx/304 raises `WEBPAGE_LOAD_FAILED` (status and body in the context) | `install/config/genvm-web-default.lua:4-6, 33-45` | held (404) |
| 8 | An unclassified navigation failure, or no response, comes back as 418 (timeout 408, DNS 502, refused 503, certificate 495) | `index.ts:31, 58-71, 101-106` | held (a download: 418) |
| 9 | A page over 1,024 MB of JS heap comes back as 507 | `index.ts:33, 141-200, 289-294` | not provoked; the renderer's flags differ from `abb71bf` |
| 10 | Only `http` and `https` are allowed (`SCHEMA_FORBIDDEN` otherwise) | `install/lib/genvm-lua/lib-web.lua:27-32, 62-71` | held (`ftp:`, `data:`) |
| 11 | The body is read up to `size_limit` (3/4 of free contract memory, at least 96 MiB); a bigger body fails with `READING_BODY`, it is not cut | `executor/src/wasi/genlayer_sdk.rs:1063-1087`; `implementation/src/scripting/mod.rs:271-286` | not provoked; 4.6 MB came back whole |

Studio `v0.123.6` `docker-compose.yml:229-230` pins the webdriver image `yeagerai/genlayer-genvm-webdriver:0.0.12`. Full per-rule observations, the control, and all 16 transaction hashes: [`RESULTS.md`](RESULTS.md). Concealed text (what a page hides from people but a renderer may still read) is a separate study, `research/web-concealed-text`.

## Method (short)

- **Two arms.** Arm L: the `abb71bf` webdriver built and run locally against local copies of the pages, with the host's scheme check, 60 s clamp and status check reproduced (`scripts/local_source_arm.py`). Arm S: studionet, through `contracts/render_rules_probe.py` (runner `py-genlayer:1jb45aa8…`), one transaction per rule. The leader renders each spec once and stores the length, sha256 and (when short) the full text, or the exception; validators accept the leader's record without rendering again, so each page is visited once per transaction.
- **Pages** are plain static test pages on my dashboard site (`clarke-network-dashboard/docs/webprobe/rules/`, commit `62c951bb`), copied byte for byte into `pages/`.
- **Negative control.** `control.html` (static text, no scripts) was rendered in text and html mode in all 11 probe transactions: one text hash and one html hash throughout, equal to arm L.
- **Not provoked, and why.** In a local pilot, a page that grew its heap to 1,300 MB stalled the `abb71bf` renderer for 200 s and the webdriver answered HTTP 500 instead of 507 (`data/local/pilot_P1_heap_1300mb.txt`); the host turns that into a fatal error. That is not something to do to a shared renderer. R11's limit needs ~100 MB of page text.
- **Studionet use:** 16 transactions (the hard cap): faucet, 2 deploys, 11 probes, 2 re-sends. One probe failed because the webdriver was unreachable, and the first contract's queue stalled; both are in `PREREG_AMENDMENTS.md` and `RESULTS.md`.

## Files

- `PREREG.md`, `PREREG.sha256`, `PREREG_AMENDMENTS.md`, `prereg/plan.json` (URLs and modes), `prereg/rules.json` (frozen checks)
- `contracts/render_rules_probe.py`, `pages/` (the probe pages)
- `scripts/` (`run_studionet.py`, `resume_studionet.py`, `local_source_arm.py`, `snapshot_status.py`, `common.py`)
- `data/studionet/` (run log, receipts saved without the validators' `node_config`, which no check uses, the contracts' stored records, final status snapshot), `data/local/` (arm L and pilot P1)
- `results/verdicts.json` (written by `verify.py --write`), `RESULTS.md`, `docs_patch/web-access-render-rules.mdx`, `MANIFEST.sha256`

## Reproduce

```bash
python3 -I verify.py                                   # offline, standard library only
# arm L: build genvm abb71bf modules/webdriver/src/prj (npm ci && npx tsc), run `node dist/index.js -p 4455`,
# serve pages/ over HTTP, then:
python3 scripts/local_source_arm.py http://127.0.0.1:4455 http://127.0.0.1:8765/ out.json
```

## Limits

- The `0.0.12` image could not be inspected (Docker Hub is not reachable from my build machine); what it runs is inferred from behaviour. Rules 1-8 and 10 behaved identically to `abb71bf`; the renderer flags behind rule 9 do not.
- Rule 4 shows the 60 s cap but not which of the two clamps applied it.
- One run per rule. The control shows no variation, but a busier renderer could time out differently near the 30 s limit.
