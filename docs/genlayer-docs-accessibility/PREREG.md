# Pre-registration: WCAG 2.2 AA audit of docs.genlayer.com (genlayer-docs @ 264e880)

Committed before the first audit run of any docs page. The only runs made before this commit were two smoke tests of the harness on the two standalone control pages in `controls/` (planted page: the six planted rules, one node each; clean page: 0 violations). No docs page had been audited.

## 1. What is audited

- **Source:** `genlayerlabs/genlayer-docs` at `264e880c4b432e29166db62d8d6d6266b65ebfd5` (26 Nov 2026), which was also the head of `main` when cloned on 5 Dec 2026. Shallow clone, `npm ci`, `npm run build` (exit 0, 242 static pages generated).
- **Served locally** by `next start -p 3001` on 127.0.0.1. No request goes to docs.genlayer.com or any other live site.
- **Page list (frozen in [data/routes.json](data/routes.json)): 241 routes.** Every prerendered page in `.next/server/pages/**/*.html` (242), minus `/500` (the error template; `next start` serves the 404 page for `GET /500`), unioned with the repo's own `scripts/list-docs-routes.js` (173 routes, all already in the built set). Categories: 173 `nav` (in the route lister), 56 `built-not-in-lister` (mostly generated CLI and SDK reference pages), 11 `unlisted-underscore` (`_temp`, `_providers`, `_advanced` pages that are built and reachable), 1 `error-page` (`/404`, expected HTTP 404).
- **Configurations (3):** `desktop-light` 1280×800; `mobile-light` 390×844, touch, DPR 2; `desktop-dark` 1280×800 with `prefers-color-scheme: dark` and the theme's `localStorage.theme = "dark"`. Reduced motion on. Each page is loaded to network idle plus 300 ms before axe runs.

## 2. Engine and rule set

- **axe-core 4.11.4** from the npm registry, `axe.min.js` SHA-256 `fb83a4378d978ecb7d2dae48a3a3778a84c971ac692f3afd45d714fba89c0f0d`, injected into the page. Chromium 158.0.8127.88 headless via Python Playwright 1.63.0.
- **Scored rules:** every axe rule tagged `wcag2a`, `wcag2aa`, `wcag21a`, `wcag21aa` or `wcag22aa`. That is the automatable part of WCAG 2.2 level AA. (Deviation from the backlog's list: `wcag21a` is added, because the 2.1 level-A criteria are part of 2.2 AA conformance.)
- **Supplementary (reported, not scored):** rules tagged only `best-practice` (for example `region`, `landmark-*`, `heading-order`). They run in the same pass and are listed separately.
- axe `incomplete` ("needs review") results are recorded and counted, but are not violations. The dark-mode `color-contrast` incompletes on the manual sample are reviewed by hand (M6).

## 3. Units and severity mapping

- **Violation node:** one element flagged by one scored rule on one route in one configuration. This is the headline unit.
- **Rule-page pair:** a (route, configuration, rule) with at least one node.
- **Distinct element:** a (configuration, rule, CSS target) seen on one or more routes.
- **Severity** is the axe impact of the node: `critical` → Critical, `serious` → Serious (these two together are **blocking**), `moderate` → Moderate, `minor` → Minor.
- **Site-wide vs page-level:** a distinct element that appears on 50% or more of the 173 `nav` routes in a configuration is **site-wide** (layout, navbar, sidebar, footer, theme). The rest are **page-level** (content of one page or a few). Site-wide elements are then attributed by reading the selector and the rendering source: **repo** (rendered by `theme.config.tsx`, `components/`, `pages/_app`, `styles`) or **upstream theme** (rendered by `nextra-theme-docs` and not configurable from the repo).
- A route that still errors after one retry is reported as **not audited** and stays in the denominator.

## 4. Manual checks (what axe cannot test)

On a seeded sample ([data/sample.json](data/sample.json): `random.Random(20261205)`, 12 `nav` routes plus `/` = 13 pages), scripted where possible and recorded per page:

- **M1 skip link.** The first Tab stop is a "skip to content" link that moves focus into the main content and is visible when focused.
- **M2 focus visible.** For each of the first 30 Tab stops, the focused element shows an indicator: a non-`none` outline with width > 0, or a non-`none` box-shadow, or a visible change of computed style between unfocused and focused. Screenshots of 3 stops are checked by eye.
- **M3 focus order.** The Tab sequence follows the visual reading order: header, then sidebar, then content, then the table of contents. Count reversals (a stop whose region comes earlier in that order than the previous stop's region).
- **M4 search by keyboard.** The search box is reachable by Tab, and typing a query shows results that can be reached by keyboard and opened with Enter.
- **M5 mobile menu by keyboard** (`mobile-light`). The menu button is reachable by Tab, has an accessible name, and opens the navigation with Enter.
- **M6 dark-mode contrast.** On the 13 pages in `desktop-dark`, every axe `color-contrast` node, violation or incomplete, is listed. Incompletes are resolved by computing the ratio from the computed foreground colour and the painted background where possible.
- **M7 alt text quality.** Every image in the source (`<img>`/`<Image>` tags and Markdown images in `pages/` and `components/`) is looked at, by eye, and classed: informative with a good alt; informative with a poor alt (file name, "image", or not describing the content); informative with no alt; decorative (alt should be empty). Each new alt is written from what the image shows.

## 5. The fix patch and what counts as fixed

- The patch changes only repo-controlled files: page content (alt text), components, theme configuration and CSS. No file in `node_modules` is changed. Issues that only an upstream `nextra-theme-docs` change can fix are labelled **upstream theme** and reported, not patched. A repo-level CSS override of a theme colour counts as repo-fixable.
- The patch also adds `tests/a11y.e2e.spec.ts`. It fails when any route has a new serious or critical scored violation.
- **Fixed** means: a violation node (route, configuration, rule, target) is present in the before audit and absent in the after audit. Both audits use the same harness, configurations, route list and axe version, on a rebuild of the patched tree.
- **Success criteria**, reported pass or fail as they come out:
  - **S1.** 0 blocking (serious or critical) scored violation nodes across 241 routes × 3 configurations after the patch.
  - **S2.** No regression: no rule-page pair in the after audit that is absent in the before audit.
  - **S3.** The patched tree passes `npm run build` (exit 0).
  - **S4.** The new CI test passes on the patched build, fails on the unpatched build, and fails on a planted violation.
  - **S5.** Every image without alt text, and every poor alt found in M7, has a written alt in the patch.

## 6. Negative controls (the audit is invalid if any fails)

- **C1 planted page** ([controls/planted.html](controls/planted.html)): exactly `html-has-lang`, `color-contrast`, `image-alt`, `label`, `button-name` and `link-name`, one node each, flagged on the planted element, in all 3 configurations.
- **C2 clean page** ([controls/clean.html](controls/clean.html)): 0 scored violations in all 3 configurations.
- **C3 in situ:** on 3 seeded docs routes (`sample.json` → `insitu`), five planted elements are injected into `<main>`. Each of the 5 rules must rise by exactly 1 node, and the planted element must be flagged. Every other rule's count must be unchanged.

## 7. Verification

`verify.py` (standard library only) re-derives every headline number in `results/summary.json` and the README from the raw gzip axe JSON in `raw/before/` and `raw/after/`, checks the control results, and checks `MANIFEST.sha256`.
