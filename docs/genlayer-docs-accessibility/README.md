# docs.genlayer.com, accessibility-audited: WCAG 2.2 AA on every page, and a patch that fixes it

**In plain English:** People who use a screen reader, a keyboard instead of a mouse, or who need strong colour contrast had a harder time with GenLayer's documentation than they should. Every one of the 241 built pages of `genlayer-docs` failed at least one automated WCAG 2.2 AA check, in light mode, on mobile and in dark mode. Across those three views the checker found **14,905** serious or critical problems. They come from 8 causes: code colours too faint to read, unnamed icon links and buttons, no page language, code blocks the keyboard cannot scroll, small tap targets, 20 screenshots with no description, and an untitled video. The ready-to-apply patch in [`patch/`](patch/genlayer-docs-a11y.patch) fixes all of them. After the patch the same audit finds **0** serious or critical problems on all 241 pages in all three views. The patch also adds a skip link, a stronger focus ring and a CI test, so new problems fail the pull request.

Independently verified: the audit plan was committed before the first page was checked ([PREREG.md](PREREG.md), commit `cc1b3e1`). The checker was shown to catch planted faults and to stay quiet on a clean page. `python3 -I verify.py` re-derives every number below from the raw results.

## Results

Engine: axe-core 4.11.4 in headless Chromium, rules tagged WCAG 2.0/2.1/2.2 level A and AA. Target: `genlayer-docs` @ `264e880`, built and served locally. No request was made to docs.genlayer.com.

| Pre-registered measure | Before | After the patch |
|:--|--:|--:|
| Serious + critical violations (elements), all 3 views | **14,905** | **0** |
| desktop, light | 8,335 | 0 |
| mobile, light | 3,351 | 0 |
| desktop, dark | 3,219 | 0 |
| Of which critical | 540 | 0 |
| Rule-page pairs | 2,686 | 0 |
| Page-views with at least one serious/critical violation | 723 of 723 | 0 of 723 |
| Distinct violating elements fixed / remaining / new | | 14,847 / 0 / 0 |

Per rule (elements, with pages in brackets; full table in [results/per_rule.md](results/per_rule.md), per page in [results/per_page.csv](results/per_page.csv)):

| Rule (WCAG) | What it means here | Desktop light | Mobile | Desktop dark | After |
|:--|:--|--:|--:|--:|--:|
| `color-contrast` (1.4.3) | Code-highlighting colours for strings, numbers, comments and parameters at 2.0–4.3:1 on the code background; dark-mode comments at 3.3:1; the dark "Ctrl K" search hint at 3.4:1 | 6,449 (110) | 971 (11) | 1,333 (205) | 0 |
| `link-name` (2.4.4, 4.1.2) | The logo link and the GitHub, Telegram, X and Discord icon links have no name | 1,200 (240) | 1,200 (240) | 1,200 (240) | 0 |
| `scrollable-region-focusable` (2.1.1) | Code blocks and tables that scroll sideways cannot be reached by keyboard | 174 (66) | 800 (182) | 174 (66) | 0 |
| `html-has-lang` (3.1.1) | No `lang` on `<html>` | 241 (241) | 241 (241) | 241 (241) | 0 |
| `button-name` (4.1.2) | The "Copy page" drop-down arrow button has no name | 240 (240) | 0 | 240 (240) | 0 |
| `target-size` (2.5.8) | Short table-of-contents and breadcrumb links under 24 px | 10 (5) | 118 (89) | 10 (5) | 0 |
| `image-alt` (1.1.1) | 20 Studio screenshots with no `alt` | 20 (7) | 20 (7) | 20 (7) | 0 |
| `frame-title` (4.1.2) | The Studio intro video `<iframe>` has no title | 1 (1) | 1 (1) | 1 (1) | 0 |

Pre-registered success criteria:

| | Result |
|:--|:--|
| S1: 0 serious/critical violations after the patch | **Pass** with patch v2. Patch v1 left **1**: the new skip link on the `/404` page in dark mode, where no docs layout exists ([results/summary_after_v1.json](results/summary_after_v1.json)). v2 shows the skip link only on docs-layout pages. Both audits are kept (`raw/after-v1/`, `raw/after/`). |
| S2: no rule-page pair that was not there before | **Pass** with v2. v1 failed on the same `/404` node. |
| S3: patched tree passes `npm run build` | **Pass** (v1 and v2: exit 0, 242/242 pages, all of the repo's own checks OK; [data/docs_build.txt](data/docs_build.txt)) |
| S4: new CI test passes patched, fails unpatched, fails a planted fault | **Pass.** Patched, full spec (346 tests): 344 passed in the first run. The 2 failures were timeouts on `/api-references/genlayer-node`, the longest page, at a 90 s limit; with the final 240 s limit both pass. Unpatched, the 26 sample tests all fail on real violations (`button-name`, `html-has-lang`, `link-name`, and on some pages `color-contrast` and `scrollable-region-focusable`). Planted page: fails in both schemes on all 6 planted rules; clean page passes (`results/ci_test_*.json`). |
| S5: every missing and poor `alt` rewritten | **Pass**: 31 of 42 images now have a new alt (20 missing, 9 poor, 2 adequate-but-generic) |
| Negative controls C1–C3 | **9/9 before, 9/9 after** (planted page: the 6 planted rules, one node each, in every view; clean page: 0; planted elements injected into 3 real pages: each of 5 rules +1, nothing else changed) |

### What axe cannot check: the manual sample

13 pages chosen by seed 20261205 ([data/sample.json](data/sample.json)), in light and dark mode ([scripts/manual.py](scripts/manual.py), results in `results/manual_*.json`).

| Check | Before | After |
|:--|:--|:--|
| M1 skip link is the first Tab stop and lands in the content | 0 of 26 (there was no skip link; the theme renders the target but not the link) | **26 of 26** |
| M2 every Tab stop shows a focus indicator | 780 of 780 | 780 of 780 |
| M2 (exploratory, not pre-registered) focus ring against the white page, light mode | 1.46:1 on 365 of 390 stops | **5.98:1** on the same 365 stops. The other 25 are mid-animation samples of the same ring on the two "Copy page" buttons, or stops with no ring layer. |
| M3 Tab order follows header → sidebar → content → table of contents | 0 reversals on 26 page-views | 0 reversals |
| M4 search reachable by Tab, results reachable by arrow keys, Enter opens one | 13 of 13 | 13 of 13 |
| M5 mobile menu button reachable by Tab, named "Menu", opens with Enter | 13 of 13 | 13 of 13 |
| M6 dark-mode contrast on the sample | 20 failing elements (comments, "Ctrl K" hint) | 0. axe left 200 elements as "needs review" (sidebar links under the sidebar footer, pseudo-elements). The sidebar ones were measured directly: 3,263 link and button readings, lowest 7.44:1 ([results/m6_sidebar_dark.json](results/m6_sidebar_dark.json)); screenshot checked by eye. |
| M7 alt-text quality, every image opened and looked at | 42 images: 20 no alt, 9 poor (for example five different screenshots all called "Node Log"), 2 adequate, 9 good, 2 correctly decorative | 31 rewritten from what each image shows ([data/alt_text_review.json](data/alt_text_review.json)) |

## The patch

[`patch/genlayer-docs-a11y.patch`](patch/genlayer-docs-a11y.patch) applies cleanly to `264e880` with `git apply`. It touches 21 files, all repo-controlled; nothing in `node_modules` changes.

| Change | Fixes |
|:--|:--|
| `pages/_document.js` (new): `<Html lang="en">` | `html-has-lang` on every page |
| `theme.config.tsx`: `aria-label` on the four social links; MDX `pre` and `table` get `tabIndex={0}` | `link-name`, `scrollable-region-focusable` |
| `components/icon.js`: logo SVG gets `role="img"`, a label and a `<title>` | logo `link-name` |
| `components/copy-page.tsx`: arrow button gets `aria-label`, `aria-haspopup`, `aria-expanded` | `button-name` |
| `pages/style.css`: light-mode code tokens (string `#116329`, constant `#0d5bb5`, comment `#57606a`, parameter `#953800`, each at least 4.5:1 on normal and highlighted code lines); dark comment `#959da5`; dark "Ctrl K" hint `#9ca3af`; 24 px minimum height for table-of-contents and breadcrumb links; a darker light-mode focus ring | `color-contrast`, `target-size`, focus visibility |
| `pages/_app.js`: the theme's own `SkipNavLink`, on docs-layout pages only | M1 (WCAG 2.4.1) |
| 11 `.mdx` pages: 31 `alt` texts; a `title` on the Studio video iframe | `image-alt`, `frame-title`, M7 |
| `tests/a11y.e2e.spec.ts` (new) + `@axe-core/playwright` dev dependency | CI guard (below) |

**The CI test.** The repo's `e2e.yml` workflow already runs `playwright test` on every pull request, so the new spec runs with no workflow change. For every route from `scripts/list-docs-routes.js`, in light and dark mode, it runs axe with the WCAG A/AA tags and fails on any serious or critical violation. Locally the full run took about 16 minutes with 8 workers. The longest page needs about a minute, so the spec sets a 240 s per-test limit.

## How GenLayer could adopt it

1. `git apply genlayer-docs-a11y.patch` on `main` (made against `264e880`; re-check `package-lock.json` if dependencies moved), then `npm install`.
2. Read the 31 alt texts in the diff. They describe what each screenshot shows; shorten them to house style if wanted.
3. Open the PR. The existing e2e workflow runs the new test. If the job gets close to its 40-minute limit, run `tests/a11y.e2e.spec.ts` as a separate job or shard it (`--shard`).
4. From then on, a page with an image without `alt`, a low-contrast colour or an unnamed control fails the PR, and the failure names the rule and the element.

## How it was done

1. **Pre-registration first** ([PREREG.md](PREREG.md), commit `cc1b3e1`): rule tags, the three views, the frozen list of 241 routes (every prerendered page except the `/500` template), the severity mapping, what counts as fixed, the success criteria and the controls.
2. **Build and serve:** shallow clone at `264e880`, `npm ci`, `npm run build`, `next start` on 127.0.0.1.
3. **Audit:** [scripts/audit.py](scripts/audit.py) loads each route in each view and injects axe-core 4.11.4 (SHA-256 `fb83a437…`). Violations and needs-review results are saved as gzip JSON in `raw/before/`.
4. **Controls:** [scripts/controls.py](scripts/controls.py) (C1–C3).
5. **Manual checks:** [scripts/manual.py](scripts/manual.py) (Tab walks, skip link, search, mobile menu, with screenshots in `results/screens/`); [scripts/m6_focus.py](scripts/m6_focus.py) and [scripts/m6_sidebar.py](scripts/m6_sidebar.py) (dark-mode contrast, focus-ring contrast); every image looked at for M7.
6. **Patch, rebuild, re-audit** with the identical harness into `raw/after/` (v2) and `raw/after-v1/`.
7. **Tables:** [scripts/summarize.py](scripts/summarize.py). **Verification:** [verify.py](verify.py) recounts everything from the raw JSON without importing the other scripts.

Reproduce: `python3 -I verify.py` (standard library only). To re-run the audit, build `genlayer-docs` at `264e880`, serve it on port 3001, serve `controls/` on port 3002, and run the scripts as shown in their headers.

## Limitations

- **Automated checks are not a conformance claim.** axe tests only part of WCAG 2.2 AA. The manual sample covers 13 of 241 pages. "0 violations" means 0 that axe can detect, plus the manual checks above. It does not mean the site conforms.
- **"Needs review" results are not counted.** After the patch axe still leaves 6,467 (desktop light), 867 (mobile) and 6,750 (desktop dark) elements as needs-review, mostly where the sidebar footer overlaps links or text sits over pseudo-elements. Only the dark-mode sidebar ones on the sample were measured by hand.
- **Mobile contrast is undercounted.** On a 390 px screen most code lines are scrolled out of view inside their block. axe marks those as needs-review rather than failing them, so the mobile column shows 971 contrast failures against 6,449 on desktop for the same pages.
- **Best-practice rules were not fixed** (not part of WCAG; reported only): 87 pages have no `<h1>` (mostly generated CLI reference pages), 5 tables have an empty header cell, 1–2 pages skip a heading level, and the `/404` template has no landmarks. `heading-order` varied between runs by ±1–3 pages with no related change, so it looks timing-dependent.
- **The fixes lean on the theme's class names** (`nextra-theme-docs` 2.13.4): `.nextra-toc`, `.nextra-breadcrumb`, `.nextra-search`, and the Shiki token variables. A move to Nextra 3 or 4 needs a re-check; the CI test would catch a regression.
- **`tabIndex={0}` goes on every code block and table,** including short ones that do not scroll. That adds Tab stops. Making only overflowing blocks focusable needs a small client-side script.
- **Search semantics are the theme's.** The search box works fully by keyboard (M4), but it does not expose combobox roles (`aria-expanded`, `aria-controls`). That needs an upstream Nextra change.
- **CI cost.** The test adds 346 checks (173 routes × 2 colour schemes) to the e2e job. See step 3 of the adoption list.
- **`package-lock.json`** was regenerated with npm 10.9.9. Besides the two new packages it drops a few `"peer": true` flags.
- **Third-party requests.** While loading, pages tried to reach Google Analytics and the YouTube embed. The docs site itself was never contacted. The YouTube frame's own contents were not audited.
- **Alt texts** were written by looking at each image. GenLayer may prefer shorter wording.
