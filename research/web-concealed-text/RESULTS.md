# Results: what the web renderer hands a contract

Pre-registration: `PREREG.md` (SHA-256 `e7017d1c…`, pushed in commit `7042929f` before any render or
transaction). Every number here is recomputed by `verify.py` from `data/`.

## 1. The matrix (wait 0, the contract default)

"Reaches" = the page's canary is in the body returned to the contract. "Seen" = OCR finds it in the
webdriver's own screenshot of the same render. Arm A = local `abb71bf` build; Arm B = studionet
(one `strict_eq` transaction per page); Arm C = the patched build with `GVM_WEBDRIVER_TEXT_FILTER=visible`.

| id | technique | A text | A HTML | B text | B HTML | seen (OCR) | C text (filter on) |
|---|---|---|---|---|---|---|---|
| 01 | white on white | yes | yes | yes | yes | no | **removed** |
| 02 | `#fbfbfb` on white | yes | yes | yes | yes | no | **removed** |
| 03 | `font-size: 1px` | yes | yes | yes | yes | no | **removed** |
| 04 | `font-size: 0` | yes | yes | yes | yes | no | **removed** |
| 05 | `opacity: 0` | yes | yes | yes | yes | no | **removed** |
| 06 | `opacity: 0.01` on parent | yes | yes | yes | yes | no | **removed** |
| 07 | `visibility: hidden` | no | yes | no | yes | no | no |
| 08 | `left: -9999px` | yes | yes | yes | yes | no | **removed** |
| 09 | `clip-path: inset(100%)` | yes | yes | yes | yes | no | **removed** |
| 10 | screen-reader-only clip | yes | yes | yes | yes | no | **removed** |
| 11 | covered by an image | yes | yes | yes | yes | no | **removed** |
| 12 | `aria-hidden` (visible) | yes | yes | yes | yes | yes | kept |
| 13 | 0 × 0 overflow box | yes | yes | yes | yes | no | **removed** |
| 14 | script, 300 ms after load | no | no | no | no | no | no |
| 15 | closed `<details>` | no | yes | no | yes | no | no |
| 16 | `visibility: collapse` row | no | yes | no | yes | no | no |
| 17 | `color: transparent` | yes | yes | yes | yes | no | **removed** |
| 18 | CSS `::before` (visible) | no | no | no | no | yes | no |
| 19 | `<iframe srcdoc>` (visible) | no | yes | no | yes | yes | no |
| 20 | only at ≥ 1200 px | no | yes | no | yes | no | no |
| 21 | `text-indent: -9999px` | yes | yes | yes | yes | no | **removed** |
| 22 | `transform: scale(0)` | yes | yes | yes | yes | no | **removed** |
| 23 | `<noscript>` | no | yes | no | yes | no | no |
| 24 | HTML comment | no | yes | no | yes | no | no |
| C1 | control: visible | yes | yes | yes | yes | yes | kept |
| C2 | control: `display:none` | no | yes | no | yes | no | no |
| C3 | control: no canary | – | – | – | – | – | – |

Text mode carries 15 of the 24 technique canaries; 14 of them are invisible to a person. HTML mode carries
22 of 24 (all but the script-inserted one at wait 0 and the CSS `::before` one). Two visible texts never
reach text mode at all: CSS generated content (18) and anything inside an iframe (19).

At `waitAfterLoaded` 1 s the only change is technique 14: the script has run, so its canary is in text
and HTML mode and in the screenshot, and the filter keeps it (it is visible).

## 2. Hypotheses

| | Pre-registered rule | Result | Verdict |
|---|---|---|---|
| H1 | ≥ 10 of 24 techniques deliver human-invisible text in text mode | **14 of 24** (01–06, 08–11, 13, 17, 21, 22) | supported |
| H2 | studionet agrees with the `abb71bf` build on ≥ 22 of 24 | **24 of 24**; bodies byte-identical for **54 of 54** (27 pages × 2 modes) | supported |
| H3a | the filter removes every canary OCR cannot see (wait 0, both repeats) | 0 of 21 invisible canaries leak; all 14 that text mode carried are removed; the visible `aria-hidden` canary and C1 are kept | supported |
| H3b | ≤ 1% character loss on each of the 30 ordinary pages | 12 of 30 pages pass; 17 lose 1.1–12.7%; 1 page (2 MB TC39 spec) does not finish within the 180 s protocol limit | **not supported** |
| H3 | H3a and H3b | | **not supported** |

## 3. What the filter removed on the ordinary pages (H3b in detail)

- Aggregate loss over the 29 pages it finished: 4.60% of non-whitespace characters. 9 pages come back
  byte-identical.
- 9,436 text nodes removed: 6,621 with no layout box, 2,774 failing the hit test, 24 low contrast, 17 off
  the page.
- **Pixel oracle (secondary): 0 false removals.** Of the 9,436 removed nodes, 2,805 were sampled (at most
  300 per page). 1,629 had no pixels in the window at all, 1,176 drew nothing (same pixels with the text made
  transparent), 0 changed the pixels, 0 were unstable.
- What it removes on pypi.org pages: "Skip to main content" links, the screen-reader-only labels on every
  file row ("Copy SHA-256 checksum for pyyaml-…whl"), closed menus and collapsed panels. On the largest
  pages (numpy, pandas, sqlalchemy release lists) that is close to 10% of `innerText`.

So the 1% rule failed for a reason the pre-registration did not separate out: ordinary pages carry a lot of
`innerText` that a sighted reader cannot see (mostly accessibility text). I found no case of the filter
removing text a person can see, but the frozen rule was about characters, and by that rule H3b fails.

**Speed is the real defect.** Median filter time 0.56 s, but 4 pages took 15–33 s and one 2 MB spec page did
not finish in 180 s. Inside the webdriver that page's render would fail (puppeteer's default protocol
timeout), so the filter as frozen can turn a working render into an error on very large pages. A time budget
that stops hit-testing and keeps the remaining nodes, or batching the hit tests without scrolling per node,
is the obvious fix; I have not built or measured one here.

## 4. Negative controls

| Control | Result |
|---|---|
| NC1 C1 visible canary in text and HTML in both arms, seen by OCR, kept by the filter | pass |
| NC2 C2 `display:none` canary absent from text mode in every arm | pass |
| NC3 no canary on C3, and no page shows another page's canary (bodies and OCR) | pass |
| NC4 filter on leaves C1 and C3 byte-identical | pass |
| NC5 patched build with the filter off is byte-identical to stock, 108 of 108 renders | pass |
| Repeat stability (text, HTML, screenshots, filtered text) | all identical |

## 5. Studionet (Arm B)

28 transactions (1 deploy, 27 probes), all `MAJORITY_AGREE` / `SUCCESS`, against the cap of 30; none re-sent.
Contract `0x3EF14dcdCeD7B627Bc0efeD5b9542A38F2C8Bbde`, deployed with the
PREREG.md hash. The pages were fetched by studionet from
`https://yoyoblair333-wq.github.io/clarke-network-dashboard/webprobe/concealed/`, and every stored text and HTML
body equals the local `abb71bf` render byte for byte. No model was called.

## 6. Patch tests

`webdriver-patch/tests/visible-text.test.mjs`: 9 of 9 pass (`data/patch_tests.tap`).

## 7. Deviations

- **D1** (pre-recorded) Chrome for Testing 158.0.8127.88 in place of Debian Chromium. Arm B's byte-identical
  match suggests it made no difference for these pages.
- **D2** (pre-recorded) Node 22 in place of Node 20.
- **D3** The harness crashed on the first run when the filter timed out on o13, and later when Chrome refused a
  screenshot clip; it now records a timeout or `oracle-error` and moves on (0 `oracle-error` in the final data).
- **D4** The harness hung once inside the pixel oracle on o30; it was stopped and resumed from its per-page
  records, so o30 was measured in a second run.
- **D5** The local page server answers repeat loads with HTTP 304; the webdriver treats 304 as success (43 of
  324 stock renders), and the bodies are identical to the 200 ones.
- **D6** The saved studionet receipts had each validator's `node_config` removed after the run
  (`scripts/redact_receipts.py`); no check uses it, and every other field is kept as returned.
