#!/usr/bin/env python3
"""Run axe-core over every frozen route of a locally served genlayer-docs build.

Usage:
  audit.py --base http://127.0.0.1:3001 --routes data/routes.json \
           --axe /path/to/axe.min.js --out raw/before [--workers 4]

For each route and each configuration in CONFIGS it loads the page, waits for
network idle, injects axe-core and runs it with the pre-registered tags. One
gzip JSON file per configuration is written: a list of records

  {"route", "config", "status", "final_url", "axe_version",
   "violations": [axe violation objects, nodes trimmed to target/html/impact/any/all/none],
   "incomplete": [same shape], "passes_count", "inapplicable_count", "error"}

Nothing in this script touches the network beyond --base.
"""
import argparse
import gzip
import json
import os
import queue
import sys
import threading
import time

from playwright.sync_api import sync_playwright

TAGS = ["wcag2a", "wcag2aa", "wcag21a", "wcag21aa", "wcag22aa", "best-practice"]

CONFIGS = {
    "desktop-light": {"viewport": {"width": 1280, "height": 800}, "scheme": "light"},
    "mobile-light": {"viewport": {"width": 390, "height": 844}, "scheme": "light", "mobile": True},
    "desktop-dark": {"viewport": {"width": 1280, "height": 800}, "scheme": "dark"},
}

AXE_OPTIONS = {
    "runOnly": {"type": "tag", "values": TAGS},
    "resultTypes": ["violations", "incomplete"],
}


def trim_node(n):
    def checks(lst):
        return [{"id": c.get("id"), "impact": c.get("impact"), "message": c.get("message"),
                 "data": c.get("data") if c.get("id") == "color-contrast" else None}
                for c in (lst or [])]
    return {"target": n.get("target"), "html": (n.get("html") or "")[:400],
            "impact": n.get("impact"), "any": checks(n.get("any")),
            "all": checks(n.get("all")), "none": checks(n.get("none"))}


def trim_rule(r):
    return {"id": r["id"], "impact": r.get("impact"), "tags": r.get("tags", []),
            "help": r.get("help"), "helpUrl": r.get("helpUrl"),
            "nodes": [trim_node(n) for n in r.get("nodes", [])]}


def new_context(browser, cfg):
    kw = {"viewport": cfg["viewport"], "color_scheme": cfg["scheme"],
          "reduced_motion": "reduce"}
    if cfg.get("mobile"):
        kw.update({"is_mobile": True, "has_touch": True, "device_scale_factor": 2})
    ctx = browser.new_context(**kw)
    # next-themes (used by nextra-theme-docs) reads localStorage "theme"
    ctx.add_init_script("try{localStorage.setItem('theme', %s)}catch(e){}" % json.dumps(cfg["scheme"]))
    return ctx


def audit_one(page, base, route, axe_src, config_name):
    rec = {"route": route, "config": config_name, "status": None, "final_url": None,
           "axe_version": None, "violations": [], "incomplete": [],
           "passes_count": None, "inapplicable_count": None, "error": None}
    try:
        resp = page.goto(base + route, wait_until="networkidle", timeout=60000)
        rec["status"] = resp.status if resp else None
        rec["final_url"] = page.url[len(base):] if page.url.startswith(base) else page.url
        page.wait_for_timeout(300)
        page.add_script_tag(content=axe_src)
        res = page.evaluate("async (o) => { const r = await axe.run(document, o);"
                            " return {v: r.violations, i: r.incomplete, ver: r.testEngine.version,"
                            " p: r.passes.length, n: r.inapplicable.length}; }", AXE_OPTIONS)
        rec["axe_version"] = res["ver"]
        rec["violations"] = [trim_rule(r) for r in res["v"]]
        rec["incomplete"] = [trim_rule(r) for r in res["i"]]
        rec["passes_count"] = res["p"]
        rec["inapplicable_count"] = res["n"]
        rec["html_class"] = page.evaluate("document.documentElement.className")
    except Exception as e:  # recorded, never silently dropped
        rec["error"] = repr(e)[:500]
    return rec


def run_config(base, routes, axe_src, config_name, workers):
    cfg = CONFIGS[config_name]
    q = queue.Queue()
    for i, r in enumerate(routes):
        q.put((i, r))
    out = [None] * len(routes)

    def worker():
        with sync_playwright() as p:
            browser = p.chromium.launch()
            ctx = new_context(browser, cfg)
            page = ctx.new_page()
            while True:
                try:
                    i, r = q.get_nowait()
                except queue.Empty:
                    break
                rec = audit_one(page, base, r, axe_src, config_name)
                if rec["error"]:  # one retry on a fresh page
                    page.close()
                    page = ctx.new_page()
                    rec = audit_one(page, base, r, axe_src, config_name)
                out[i] = rec
            browser.close()

    ts = [threading.Thread(target=worker) for _ in range(workers)]
    for t in ts:
        t.start()
    for t in ts:
        t.join()
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--base", required=True)
    ap.add_argument("--routes", required=True)
    ap.add_argument("--axe", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--workers", type=int, default=4)
    ap.add_argument("--configs", default=",".join(CONFIGS))
    a = ap.parse_args()
    routes = json.load(open(a.routes))["routes"]
    axe_src = open(a.axe).read()
    os.makedirs(a.out, exist_ok=True)
    for c in a.configs.split(","):
        t0 = time.time()
        recs = run_config(a.base, routes, axe_src, c, a.workers)
        path = os.path.join(a.out, f"axe-{c}.json.gz")
        with gzip.open(path, "wt", encoding="utf-8") as f:
            json.dump({"config": c, "tags": TAGS, "options": AXE_OPTIONS, "base": a.base,
                       "records": recs}, f, sort_keys=True)
        errs = sum(1 for r in recs if r["error"])
        nv = sum(len(n["nodes"]) for r in recs for n in r["violations"])
        print(f"{c}: {len(recs)} routes, {errs} errors, {nv} violation nodes, {time.time()-t0:.0f}s",
              flush=True)


if __name__ == "__main__":
    sys.exit(main())
