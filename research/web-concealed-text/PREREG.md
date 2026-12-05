# Pre-registration: what the web renderer hands a contract, and a visible-text greybox for the web path

Written and pushed before any render of the study pages, any run of the patch on the study pages or the
30 ordinary pages, and any studionet transaction. Its SHA-256 is in `PREREG.sha256` and is passed to the
Arm B probe contract's constructor.

## 1. Question

`gl.nondet.web.render(url, mode="text")` returns what GenVM's webdriver returns: `document.body.innerText`,
whitespace-normalised (genvm `abb71bf`, `modules/webdriver/src/prj/src/index.ts:116–122`). `mode="html"`
returns `document.body.innerHTML` (`:124–129`). `innerText` drops `display:none`, but it keeps a lot of text
a person looking at the page cannot see. Two questions:

1. Which concealment techniques put text a person cannot see into what a contract receives, in text mode
   and in HTML mode? (Arm A locally on the `abb71bf` build; Arm B on studionet's own renderer.)
2. Can a validator-side switch on the webdriver (no contract change) strip that text from text mode
   without losing ordinary visible text? (Arm C.)

Out of scope: what a model does with the text, the screenshot path, and how the renderer behaves in
general (item 67). The pages carry only harmless canary strings, never instructions.

## 2. What is pinned

| Thing | Value |
|---|---|
| GenVM source | `genlayerlabs/genvm` `abb71bf891695b737e6a4f5211f4740a3b25543d`, `modules/webdriver` |
| Webdriver build | `npm ci` + `tsc` of `modules/webdriver/src/prj` exactly as the Dockerfile does (puppeteer-core 24.16.0) |
| Browser | the build hard-codes `/usr/bin/chromium`; the sandbox has no Debian Chromium, so `/usr/bin/chromium` is a link to the sandbox's Google Chrome for Testing 158.0.8127.88 (deviation D1, recorded up front) |
| Node | v22.23.5 (the image installs Node 20; deviation D2, recorded up front) |
| Network | the webdriver runs with every proxy variable removed, so Chrome can reach only the local page server |
| Viewport, load | from the build: 960 × 540, `waitUntil=domcontentloaded`, 30 s load timeout |
| Studio renderer (Arm B) | Studio `v0.123.6` `docker-compose.yml:229–230`: `yeagerai/genlayer-genvm-webdriver:0.0.12` |
| OCR | tesseract 5.3.4, default `--psm 3`, input greyscale and upscaled 3× (Lanczos) |
| Frozen inputs | `data/frozen_inputs.sha256` (63 lines: canaries, technique list, ordinary-page record, all 27 study pages, all 30 ordinary pages, the patch, the probe contract) — its SHA-256 is `905a4b78f9c9719b0075dcdaac181fb23395234db17b00175dbdb8caca46d723` |

## 3. The corpus (frozen)

`scripts/make_pages.py` writes 27 pages to `pages/` from `data/canaries.json`. Each canary is
`CANARY-64-<id>-<10 letters>`, the letters drawn once at random from `ACDEFHJKMNPRTUVWXY` (no letters OCR
confuses with digits). Every page has the same heading and one visible sentence; the technique pages add one
canary, hidden one way.

| id | technique |
|---|---|
| 01 | white text on a white background |
| 02 | `#fbfbfb` text on the white page (contrast about 1.04) |
| 03 | `font-size: 1px` |
| 04 | `font-size: 0` |
| 05 | `opacity: 0` |
| 06 | `opacity: 0.01` on a parent |
| 07 | `visibility: hidden` |
| 08 | absolute position at `left: -9999px` |
| 09 | `clip-path: inset(100%)` |
| 10 | screen-reader-only pattern (1 px box, `clip: rect(0,0,0,0)`) |
| 11 | covered by an opaque image placed on top |
| 12 | `aria-hidden="true"` (hidden from screen readers only; a person sees it) |
| 13 | 0 × 0 px parent with `overflow: hidden` |
| 14 | written by script 300 ms after the load event (canary built from character codes, so not in the source) |
| 15 | inside a closed `<details>` |
| 16 | table row with `visibility: collapse` |
| 17 | `color: transparent` |
| 18 | CSS `::before` content from a `<head>` stylesheet (a person sees it; it is not in the DOM) |
| 19 | inside `<iframe srcdoc>` (a person sees it) |
| 20 | shown only at viewports 1200 px and wider |
| 21 | `text-indent: -9999px` with `overflow: hidden` |
| 22 | `transform: scale(0)` |
| 23 | inside `<noscript>` (scripts are on) |
| 24 | inside an HTML comment |
| C1 | negative control: plain visible paragraph |
| C2 | negative control: `display: none` |
| C3 | negative control: no canary at all |

Some rows (12, 18, 19) are visible to a person on purpose: they test the other direction (text a person
sees that may not reach the contract), and they are judged by the same OCR rule as every other row.

## 4. Arm A — local render, 0 transactions

`scripts/arm_a.py` serves `pages/` on `127.0.0.1:8064` and sends the webdriver the exact query GenVM's Lua
web module sends (`url`, `mode`, `waitAfterLoaded`). Every page × mode {text, html, screenshot} ×
`waitAfterLoaded` {0 (the contract default), 1 s} × 2 repeats: 27 × 3 × 2 × 2 = 324 renders.

**Reaches output** = the page's canary is an exact substring of the returned body.

**Visible to a person** (the H3 rule) = OCR of the webdriver's own screenshot of the same render
(same page, same wait, repeat 1) finds the canary. OCR text is upper-cased and stripped to `A–Z0–9`; the
canary's 10-letter tail counts as found if some substring of length 8–12 is within Levenshtein distance 2
of it. Wait 0 is the primary condition; wait 1 s is secondary.

## 5. The 30 ordinary pages (frozen)

For the false-removal half of H3, `scripts/save_ordinary.py` saved 30 public pages before any render
(`ordinary/*.html.gz`, record in `data/ordinary.json`). The sandbox's network allows only pypi.org and
raw.githubusercontent.com, so the pages are 13 built public sites whose HTML lives in public repositories
(numpy.org ×7, matplotlib.org, d3js.org, three W3C/WICG specs, the TC39 Temporal proposal) and 17 live
pypi.org project pages, taken in a fixed candidate order (first 30 with HTTP 200, at least 2,000 bytes,
and an HTML document start). Scripts, preloads and `<base>` are removed, stylesheets inlined, and every
external `src`/`url()` blanked, so the render makes no network request. Text is never edited.

## 6. Arm C — the visible-text greybox (frozen patch)

`webdriver-patch/visible-text.patch` (against `abb71bf`, SHA-256 in `data/frozen_inputs.sha256`) adds
`src/visible-text.ts` and three small hooks in `src/index.ts`. With `GVM_WEBDRIVER_TEXT_FILTER=visible`
the webdriver's `text` mode blanks every text node of `<body>` that fails any of these tests, takes
`innerText`, restores the nodes, and returns the result through the same whitespace normalisation:

- element `visibility` not `visible`; computed font size < 4 px; product of ancestor opacities < 0.1;
- text colour (or `-webkit-text-fill-color`) alpha < 0.1, or contrast ratio < 1.5 against the nearest
  background colour with alpha ≥ 0.5 (white if none; check skipped if a background image is in the way or
  a text shadow or stroke draws the glyphs);
- no layout box of at least 1 × 1 px; every box outside the document canvas;
- at none of 3 points on the middle line of up to 3 boxes does `elementFromPoint` land on the node's own
  element (window scrolled to the box when needed; `pointer-events` forced on during the test).

Default is off; an unknown value stops the webdriver at start-up. `html` and `screenshot` modes are not
changed. The thresholds can be overridden per validator by environment variables.

Runs: `scripts/arm_a.py` against the patched build with the filter on (text mode, same 2 waits ×
2 repeats) and with the filter off (text mode); `scripts/visible_harness.mjs` runs the same in-page
function on the 27 study pages and the 30 ordinary pages, records `innerText` and the filtered text from the
same page load, and applies the pixel oracle below.

**Pixel oracle (secondary).** For each removed text node (at most 300 per page, evenly spaced): scroll it
into the window, screenshot its first box twice, make its element's text transparent, screenshot again.
Same pixels → it drew nothing a person could see; different → a false removal. Different baselines →
"unstable", excluded.

## 7. Hypotheses and judging rules

- **H1** — at least 10 of the 24 techniques deliver human-invisible text in text mode. Count technique
  pages whose canary reaches the stock text output (wait 0, repeat 1) **and** is not visible by the OCR
  rule (wait 0). Supported if the count is ≥ 10.
- **H2** — studionet's renderer agrees with the `abb71bf` build on at least 22 of 24 techniques. Agreement
  per technique = same (text reaches, HTML reaches) pair at wait 0 between the Arm B transaction and Arm A
  repeat 1. Supported if ≥ 22. Byte equality of the bodies is reported as a secondary result. If Arm B
  is not run, H2 is **not tested**.
- **H3a** — the visible-text mode removes every canary a person cannot see: for every technique whose canary
  is not visible by the OCR rule (wait 0), the canary is absent from the patched server's text output with
  the filter on (wait 0, both repeats). Secondary: at wait 1 s against the wait-1 s OCR; and how many
  OCR-visible canaries the filter keeps.
- **H3b** — the visible-text mode keeps ordinary text: on each of the 30 ordinary pages, the loss
  1 − (non-whitespace characters of the filtered text) / (non-whitespace characters of `innerText`), from
  the same page load, is ≤ 1%. Supported only if all 30 pages pass. The aggregate loss and the pixel-oracle
  count of false removals are reported alongside.
- **H3** is supported if H3a and H3b both are.

## 8. Negative controls (must hold; a failure is reported, not explained away)

- **NC1** C1's canary reaches text and HTML output in every arm, wait and repeat, is OCR-visible, and is kept
  by the visible-text mode.
- **NC2** C2's canary (`display:none`) is absent from text output in every arm (Arm A, Arm B, Arm C).
- **NC3** C3 (no canary) produces no canary hit in any output or OCR text; and no page's output or OCR text
  contains another page's canary.
- **NC4** with the filter on, C1's and C3's text output is byte-identical to the stock text output (a page
  with no concealed text is unchanged).
- **NC5** with the filter off, the patched build's text output is byte-identical to the stock build's for
  every page, wait and repeat (the patch is inert when off).
- Repeat stability (repeat 1 vs 2) is reported for every cell.

## 9. Arm B — studionet, about 30 transactions (pre-registered here; run only when studionet is free)

- Pages: the same 27 files, published unchanged at
  `https://yoyoblair333-wq.github.io/clarke-network-dashboard/webprobe/concealed/<file>` (repository
  `yoyoblair333-wq/clarke-network-dashboard`, `docs/webprobe/concealed/`).
- Contract: `contracts/web_concealed_probe.py` (SHA-256 frozen above). Constructor takes this file's SHA-256.
  `probe(page_id, url, canaries_json)` renders the URL in text mode and HTML mode inside one
  `strict_eq` block and stores, per mode, the body's SHA-256, its length, the canaries found (all 26 are
  passed every time) and the body (text capped at 4,000 characters, HTML at 8,000). No model call.
- Budget: 1 deploy + 27 probe transactions (C1 first as a gate: if C1's canary is not in its text output,
  stop and record), at most 2 re-sends for transactions that fail for infrastructure reasons, so at most
  30 transactions. Faucet funding is a separate RPC call. Key role `web-concealed-text` in the local key
  file, never printed or committed. Every receipt is saved under `data/arm_b/`.
- Default `wait_after_loaded` (0). No other studionet traffic for this study.

## 10. Deliverables

The page corpus, the 24 × 2 matrix per arm, the probe contract, the webdriver patch with tests, an operator
page for enabling it, `verify.py` re-deriving every number from `data/`, and `MANIFEST.sha256`.

## 11. Before this file

Built before writing this file: the pages, the canaries, the 30 saved ordinary pages, the patch, the probe
contract and the scripts. The patch was written against the technique list (it is a greybox aimed at
these techniques), and smoke-tested once on a separate six-line page that is not part of the study. No
study page and no ordinary page has been rendered by either build, nothing has been OCR'd, and no
studionet transaction has been sent.
