#!/usr/bin/env python3
"""Save the 30 ordinary public pages used for the H3 false-removal check (run once, before any render).

    python3 scripts/save_ordinary.py

Rule (PREREG.md section 5): walk CANDIDATES in order and keep the first 30 that return HTTP 200 with a
body of at least 2,000 bytes whose first 2 KiB contains "<!doctype html" or "<html" (so template sources
are skipped). The sandbox can reach only pypi.org and raw.githubusercontent.com, so the candidates are
built public sites whose HTML lives in public repositories (numpy.org, matplotlib.org, d3js.org, W3C/WICG
and TC39 specs, served on their own domains or *.github.io) followed by live pypi.org project pages. Each kept page is saved offline-ready:
  * every <script>, <link rel=preload|modulepreload|prefetch|preconnect|dns-prefetch>, <base> and
    <meta http-equiv=refresh> is removed;
  * every <link rel=stylesheet> is fetched and inlined as <style> (one level of @import is inlined too);
  * every remaining url(...) in CSS that is not a data: URL becomes url("data:,");
  * src/srcset/poster on img, source, video, audio, iframe, embed, object, input become empty
    (iframes get about:blank), so the render makes no network request.
Text content is never edited. data/ordinary.json records URL, fetch time, status and the SHA-256 of
the saved file.
"""
import hashlib
import json
import os
import re
import sys
import time
from datetime import datetime, timezone
from urllib.parse import urljoin

import requests
from bs4 import BeautifulSoup

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
OUT = os.path.join(ROOT, "ordinary")
UA = "Mozilla/5.0 (X11; Linux x86_64) render-study/1.0"

CANDIDATES = [
    "https://raw.githubusercontent.com/numpy/numpy.github.com/main/index.html",
    "https://raw.githubusercontent.com/numpy/numpy.github.com/main/about/index.html",
    "https://raw.githubusercontent.com/numpy/numpy.github.com/main/learn/index.html",
    "https://raw.githubusercontent.com/numpy/numpy.github.com/main/news/index.html",
    "https://raw.githubusercontent.com/numpy/numpy.github.com/main/community/index.html",
    "https://raw.githubusercontent.com/numpy/numpy.github.com/main/install/index.html",
    "https://raw.githubusercontent.com/numpy/numpy.github.com/main/citing-numpy/index.html",
    "https://raw.githubusercontent.com/matplotlib/matplotlib.github.com/gh-pages/index.html",
    "https://raw.githubusercontent.com/d3/d3.github.com/master/index.html",
    "https://raw.githubusercontent.com/WICG/scroll-to-text-fragment/main/index.html",
    "https://raw.githubusercontent.com/WICG/ua-client-hints/gh-pages/index.html",
    "https://raw.githubusercontent.com/w3c/webappsec-csp/gh-pages/index.html",
    "https://raw.githubusercontent.com/w3c/aria-practices/gh-pages/index.html",
    "https://raw.githubusercontent.com/tc39/proposal-temporal/gh-pages/index.html",
    "https://raw.githubusercontent.com/jupyter/jupyter.github.io/main/index.html",
    "https://raw.githubusercontent.com/isocpp/CppCoreGuidelines/gh-pages/index.html",
    "https://pypi.org/project/requests/",
    "https://pypi.org/project/numpy/",
    "https://pypi.org/project/flask/",
    "https://pypi.org/project/django/",
    "https://pypi.org/project/pandas/",
    "https://pypi.org/project/pytest/",
    "https://pypi.org/project/rich/",
    "https://pypi.org/project/httpx/",
    "https://pypi.org/project/black/",
    "https://pypi.org/project/pydantic/",
    "https://pypi.org/project/click/",
    "https://pypi.org/project/beautifulsoup4/",
    "https://pypi.org/project/scrapy/",
    "https://pypi.org/project/sqlalchemy/",
    "https://pypi.org/project/fastapi/",
    "https://pypi.org/project/jinja2/",
    "https://pypi.org/project/pyyaml/",
    "https://pypi.org/project/boto3/",
    "https://pypi.org/project/typer/",
    "https://pypi.org/project/pillow/",
]
N = 30
DROP_LINK_REL = {"preload", "modulepreload", "prefetch", "preconnect", "dns-prefetch", "icon",
                 "apple-touch-icon", "manifest", "alternate"}
URL_RE = re.compile(r"url\(\s*(['\"]?)(?!data:)[^)'\"]*\1\s*\)", re.I)
IMPORT_RE = re.compile(r"@import\s+(?:url\()?\s*['\"]?([^'\")\s;]+)['\"]?\s*\)?[^;]*;", re.I)


def get(s, url):
    return s.get(url, timeout=30, headers={"User-Agent": UA, "Accept-Language": "en"})


def clean_css(s, css, base, depth=0):
    def imp(m):
        if depth > 0:
            return ""
        try:
            r = get(s, urljoin(base, m.group(1)))
            if r.status_code == 200:
                return clean_css(s, r.text, r.url, depth + 1)
        except Exception:  # noqa: BLE001 - an unreachable import is dropped, as recorded in the rule
            pass
        return ""
    css = IMPORT_RE.sub(imp, css)
    return URL_RE.sub('url("data:,")', css)


def save(s, url, html, final_url):
    soup = BeautifulSoup(html, "html.parser")
    for t in soup.find_all(["script", "base"]):
        t.decompose()
    for t in soup.find_all("meta", attrs={"http-equiv": re.compile("refresh", re.I)}):
        t.decompose()
    for link in soup.find_all("link"):
        rel = {r.lower() for r in (link.get("rel") or [])}
        if "stylesheet" in rel and link.get("href"):
            css = ""
            try:
                r = get(s, urljoin(final_url, link["href"]))
                if r.status_code == 200:
                    css = clean_css(s, r.text, r.url)
            except Exception:  # noqa: BLE001
                pass
            st = soup.new_tag("style")
            if link.get("media"):
                st["media"] = link["media"]
            st.string = css
            link.replace_with(st)
        elif rel & DROP_LINK_REL or "stylesheet" in rel:
            link.decompose()
    for st in soup.find_all("style"):
        if st.string:
            st.string = clean_css(s, st.string, final_url)
    for t in soup.find_all(style=True):
        t["style"] = URL_RE.sub('url("data:,")', t["style"])
    for t in soup.find_all(["img", "source", "video", "audio", "embed", "object", "input", "track"]):
        for a in ("src", "srcset", "poster", "data"):
            if t.has_attr(a):
                t[a] = ""
    for t in soup.find_all(["iframe", "frame"]):
        t["src"] = "about:blank"
        if t.has_attr("srcdoc"):
            del t["srcdoc"]
    return str(soup)


def main():
    os.makedirs(OUT, exist_ok=True)
    s = requests.Session()
    kept, tried = [], []
    for url in CANDIDATES:
        if len(kept) >= N:
            break
        rec = {"url": url, "fetched_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")}
        try:
            r = get(s, url)
            rec["status"] = r.status_code
            head = r.text[:2048].lower()
            ok = (r.status_code == 200 and len(r.content) >= 2000
                  and ("<!doctype html" in head or "<html" in head))
        except Exception as e:  # noqa: BLE001
            rec["error"] = type(e).__name__
            ok = False
        if ok:
            name = "o%02d.html" % (len(kept) + 1)
            body = save(s, url, r.text, r.url)
            with open(os.path.join(OUT, name), "w", encoding="utf-8", newline="\n") as fh:
                fh.write(body)
            rec.update(file=name, sha256=hashlib.sha256(body.encode()).hexdigest(), bytes=len(body.encode()))
            kept.append(rec)
        rec["kept"] = ok
        tried.append(rec)
        print(url, rec.get("status"), rec.get("error", ""), "kept" if ok else "", flush=True)
        time.sleep(0.5)
    json.dump({"rule": "first 30 candidates in list order with HTTP 200, >= 2000 bytes, <!doctype html or <html in the first 2 KiB",
               "tried": tried, "kept": kept}, open(os.path.join(ROOT, "data", "ordinary.json"), "w"), indent=1)
    if len(kept) < N:
        sys.exit("only %d pages kept" % len(kept))


if __name__ == "__main__":
    main()
