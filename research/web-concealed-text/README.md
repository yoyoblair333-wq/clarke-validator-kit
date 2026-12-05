# What the web renderer hands a contract: concealed text in `gl.nondet.web.render`, and a visible-text greybox

**Headline.** `gl.nondet.web.render(url, mode="text")` returns `document.body.innerText`. I built 24 small pages,
each hiding one harmless canary string a different way, and rendered them with GenVM's own webdriver (built from
`genlayerlabs/genvm` `abb71bf`) and on studionet. **14 of 24** concealment techniques put text a person cannot see
into what a contract receives in text mode: white-on-white, near-white, 1 px and 0 px fonts, `opacity: 0`, a
near-zero parent opacity, off-screen positioning, `clip-path`, the screen-reader-only clip, text covered by an
image, a 0 × 0 overflow box, `color: transparent`, negative `text-indent` and `scale(0)`. HTML mode carries 22 of 24.
Studionet's renderer agrees on **24 of 24**, and its stored bodies equal the local build byte for byte (**54 of 54**,
over **28 transactions**). No model was called; this is about what reaches the contract, not what a model does
with it.

I also wrote a validator-side greybox: a webdriver patch that, when an operator sets
`GVM_WEBDRIVER_TEXT_FILTER=visible`, drops text a person could not see from `text` mode (computed style, opacity,
colour contrast, size, page bounds and a hit test). Contracts do not change. It removed all 14 invisible canaries
and kept the visible ones (H3a supported). On 30 saved ordinary pages a pixel check found no visible text removed
among 2,805 sampled removals, but the pre-registered "≤ 1% characters lost on every page" rule failed (H3b): ordinary
pages carry a lot of accessibility text in `innerText` (skip links, screen-reader labels), and one 2 MB spec page
took longer than the webdriver's 180 s protocol limit. So H3 as a whole is not supported, and the patch needs a time
budget before anyone runs it on a live node.

The other direction matters too: CSS `::before` text and anything inside an `<iframe>` are visible to a person but
never reach text mode.

Everything here is recomputed by `verify.py` from `data/`.

## Files

| Path | What |
|---|---|
| `PREREG.md`, `PREREG.sha256` | Pre-registration, pushed before any render or transaction (`e7017d1c…`) |
| `pages/` | The 27 test pages (24 techniques, 3 controls); also live at `https://yoyoblair333-wq.github.io/clarke-network-dashboard/webprobe/concealed/` |
| `ordinary/` | The 30 saved ordinary pages (gzip), `data/ordinary.json` says where each came from |
| `contracts/web_concealed_probe.py` | Arm B probe: render text + HTML under `strict_eq`, store hashes, bodies and canary hits |
| `webdriver-patch/visible-text.patch` | The greybox, against genvm `abb71bf` |
| `webdriver-patch/tests/` | 9 end-to-end tests through the webdriver's HTTP API (9 of 9 pass) |
| `OPERATOR.md` | How a validator builds, enables, checks and turns off the filter |
| `RESULTS.md` | The full matrix, hypotheses, controls and deviations |
| `scripts/` | Page builder, ordinary-page saver, renders (Arm A / C), OCR, harness with pixel oracle, studionet runner, analysis, manifest |
| `data/` | Every raw body, screenshot, OCR text, receipt and harness record |
| `verify.py` | Independent re-derivation of every number (standard library only) |
| `MANIFEST.sha256` | Hash of every file in this folder |

## How it was run

1. `scripts/make_pages.py` builds the pages from `data/canaries.json`; `scripts/save_ordinary.py` saved the 30
   ordinary pages (the sandbox could reach only pypi.org and raw.githubusercontent.com, so they are 13 built public
   sites from public repositories and 17 pypi.org project pages).
2. Arm A: `scripts/arm_a.py` against the stock `abb71bf` webdriver (`npm ci && tsc`, Chrome for Testing 158 standing
   in for Debian Chromium), text / HTML / screenshot, wait 0 and 1 s, 2 repeats, offline.
3. `scripts/ocr.py` reads every screenshot (tesseract 5.3.4, 3× upscale) to decide what a person can see.
4. Arm C: `scripts/arm_a.py` against the patched build with the filter on and off, and
   `scripts/visible_harness.mjs` for the ordinary pages and the pixel oracle.
5. Arm B: `scripts/run_arm_b.py` (genlayer-py 0.19.2): 1 deploy and 27 probes on studionet, one at a time.
6. `scripts/analyse.py` writes `data/results.json`; `python3 verify.py` re-derives it.

## Limits

- The visibility rule is OCR of the webdriver's own 960 × 540 screenshot. Anything a person would have to scroll
  sideways to see, or that needs a wider screen, counts as not seen.
- A visibility filter can be gamed in turn (text drawn with a shadow only, contrast just over the threshold,
  tricks the hit test does not see). It is one layer each validator may vary, not a guarantee.
- Validators that turn the filter on will return different text from those that do not on pages with concealed
  text, so contracts comparing rendered text with `strict_eq` would disagree. See `OPERATOR.md`.
- HTML mode is not filtered: contracts that parse HTML get every concealed canary except CSS generated content (and script-inserted text before the script has run).
