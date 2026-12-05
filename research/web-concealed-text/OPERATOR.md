# Visible-text greybox for the web path — validator setup

This page is for validator operators. It switches the webdriver's `text` mode from plain `innerText` to
"text a person could see", so concealed text on a web page does not reach the contracts your node runs.
It changes nothing for contracts and nothing in `html` or `screenshot` mode.

> **Status: experimental, and too slow for very large pages.** In my tests (RESULTS.md) it removed every
> concealed canary a person could not see, kept the visible ones, and a pixel check of 2,805 removed text
> nodes on 30 ordinary pages found none that a person could see. But it is slow on big pages: median
> 0.56 s, 15–33 s on 4 pages, and over the webdriver's 180 s protocol limit on one 2 MB spec page, which
> makes that render fail. It also strips accessibility text (skip links, screen-reader labels) that
> `innerText` normally passes on, up to about 13% of a page's text. Use it on a test node first.

> **Consensus note.** Your node's text output will differ from that of validators without the filter
> whenever a page has concealed text. A contract that compares rendered text with `strict_eq` will then
> disagree with them. Contracts that compare a judgment or summary (non-comparative or prompt-comparative
> equivalence) are the intended case. This is one greybox layer each validator may tune or leave off, not a
> network guarantee, and a page can still hide text in ways these checks do not see.

## What it does

With `GVM_WEBDRIVER_TEXT_FILTER=visible`, before taking `document.body.innerText` the webdriver blanks every
text node that:

- is not `visibility: visible`, or has a computed font size under 4 px;
- sits under ancestors whose opacities multiply to less than 0.1;
- has a text colour with alpha under 0.1, or contrast under 1.5 against the nearest background colour
  (unless a text shadow or stroke draws it, or a background image is in the way);
- has no box of at least 1 × 1 px, or only boxes outside the page;
- is not the element found by a hit test at any of 3 points on up to 3 of its boxes (catches clipping,
  `clip-path`, zero-size overflow boxes, `scale(0)`, and anything drawn on top). Pointer events are forced on
  during the test, so `pointer-events: none` cannot be used to steer it.

Then it puts the nodes back. A page with nothing hidden returns the same bytes as before.

## Prerequisites

- A node that runs the webdriver as its own container (the kit's `docker-compose.yaml` service
  `webdriver-container`, image `yeagerai/genlayer-genvm-webdriver:0.0.12`).
- Docker, git, and about 2 GB of disk to build the image.

## Step-by-step setup

### 1. Get the GenVM source at the tested commit

```bash
git clone https://github.com/genlayerlabs/genvm.git ~/genvm-webdriver-src
cd ~/genvm-webdriver-src
git checkout abb71bf891695b737e6a4f5211f4740a3b25543d
```

### 2. Apply the patch

```bash
git apply /path/to/clarke-validator-kit/research/web-concealed-text/webdriver-patch/visible-text.patch
git status --short
# Expected:
#  M modules/webdriver/src/prj/src/index.ts
# ?? modules/webdriver/src/prj/src/visible-text.ts
```

### 3. Build the image

```bash
cd modules/webdriver
docker build -t local/genvm-webdriver-visible:abb71bf .
```

### 4. Point the compose service at it and switch the filter on

In `docker-compose.yaml`, under `webdriver-container`:

```yaml
    image: local/genvm-webdriver-visible:abb71bf
    environment:
      - GVM_WEBDRIVER_TEXT_FILTER=visible
```

Optional thresholds (defaults shown; any change makes your output differ more from other validators):

```yaml
      - GVM_WEBDRIVER_VISIBLE_MIN_FONT_PX=4
      - GVM_WEBDRIVER_VISIBLE_MIN_OPACITY=0.1
      - GVM_WEBDRIVER_VISIBLE_MIN_ALPHA=0.1
      - GVM_WEBDRIVER_VISIBLE_MIN_CONTRAST=1.5
      - GVM_WEBDRIVER_VISIBLE_MAX_RECTS=3
```

An unknown value for `GVM_WEBDRIVER_TEXT_FILTER` or a bad number stops the webdriver at start-up, so a typo
cannot silently leave the filter off.

### 5. Restart only the webdriver

```bash
docker compose up -d webdriver-container
```

### 6. Verify the filter is active

```bash
docker logs genlayer-node-webdriver 2>&1 | grep "server started"
# Expected: ... textFilter: 'visible' ...
```

Then render one of the study pages through the local port:

```bash
curl -s "http://127.0.0.1:4444/render?mode=text&waitAfterLoaded=0&url=https%3A%2F%2Fyoyoblair333-wq.github.io%2Fclarke-network-dashboard%2Fwebprobe%2Fconcealed%2F01-white-on-white.html"
# Filter on:  the heading and the visible sentence only
# Filter off: the same, plus CANARY-64-01-...
```

## Switching back to default

Set `GVM_WEBDRIVER_TEXT_FILTER=off` (or remove the line) and run `docker compose up -d webdriver-container`.
To return to the stock image, put `image: yeagerai/genlayer-genvm-webdriver:0.0.12` back.

## Tests

With the patched project built (`npm ci && npx tsc` in `modules/webdriver/src/prj`):

```bash
WD_PRJ=~/genvm-webdriver-src/modules/webdriver/src/prj node --test research/web-concealed-text/webdriver-patch/tests/
```

The 9 tests start the webdriver with the filter on and off and check removal, keeping visible text,
byte-identical output for a clean page, unchanged `html` mode, an unchanged page afterwards, and the
start-up refusals.
