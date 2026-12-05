#!/usr/bin/env python3
"""Scripted parts of the manual checks M1-M5 (PREREG section 4) on the seeded sample.

Usage: manual.py --base http://127.0.0.1:3001 --sample data/sample.json --out results/manual_before.json
                 [--shots results/screens/before]

M1 skip link, M2 focus visible, M3 focus order (desktop-light and desktop-dark);
M4 search by keyboard (desktop-light); M5 mobile menu by keyboard (mobile-light).
Screenshots of three focus stops on "/" are written for the by-eye check.
"""
import argparse
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from playwright.sync_api import sync_playwright  # noqa: E402
import audit  # noqa: E402

N_STOPS = 30
REGION_ORDER = ["skip", "header", "sidebar", "content", "toc", "footer", "other"]

PROBE = """() => {
  const el = document.activeElement;
  if (!el || el === document.body) return null;
  const r = el.getBoundingClientRect();
  const cs = getComputedStyle(el);
  let region = 'other';
  if (el.matches('a[href^="#"]') && /skip/i.test(el.textContent || '')) region = 'skip';
  else if (el.closest('.nextra-toc')) region = 'toc';
  else if (el.closest('.nextra-sidebar-container')) region = 'sidebar';
  else if (el.closest('footer')) region = 'footer';
  else if (el.closest('.nextra-nav-container, header')) region = 'header';
  else if (el.closest('article, main')) region = 'content';
  const idx = (window.__a11yIdx = (window.__a11yIdx || 0) + 1);
  el.setAttribute('data-a11y-stop', String(idx));
  const name = (el.getAttribute('aria-label') || el.textContent || el.getAttribute('title') || el.getAttribute('placeholder') || '').trim().replace(/\\s+/g, ' ').slice(0, 60);
  return {idx, tag: el.tagName.toLowerCase(), name, href: el.getAttribute('href'), region,
          visible: r.width > 0 && r.height > 0 && r.bottom > 0 && r.right > 0 && r.top < innerHeight + 2000,
          rect: [Math.round(r.x), Math.round(r.y), Math.round(r.width), Math.round(r.height)],
          focused: {outline: cs.outlineStyle + ' ' + cs.outlineWidth + ' ' + cs.outlineColor,
                    shadow: cs.boxShadow, bg: cs.backgroundColor, border: cs.borderColor, deco: cs.textDecorationLine, color: cs.color}};
}"""

UNFOCUSED = """() => {
  if (document.activeElement) document.activeElement.blur();
  const out = {};
  document.querySelectorAll('[data-a11y-stop]').forEach(el => {
    const cs = getComputedStyle(el);
    out[el.getAttribute('data-a11y-stop')] = {outline: cs.outlineStyle + ' ' + cs.outlineWidth + ' ' + cs.outlineColor,
      shadow: cs.boxShadow, bg: cs.backgroundColor, border: cs.borderColor, deco: cs.textDecorationLine, color: cs.color};
  });
  return out;
}"""


def transparent(color):
    c = color.replace(" ", "")
    return c == "transparent" or c.endswith(",0)") or c == "rgba(0,0,0,0)"


def has_indicator(f, u):
    style, width, color = f["outline"].split(" ", 2)
    if style not in ("none", "hidden") and width != "0px" and not transparent(color):
        return True, "outline"
    if f["shadow"] not in ("none", "") and f["shadow"] != (u or {}).get("shadow"):
        return True, "box-shadow"
    if u and any(f[k] != u[k] for k in ("bg", "border", "deco", "color")):
        return True, "style-change"
    return False, None


def tab_walk(page, base, route, shots=None):
    page.goto(base + route, wait_until="networkidle", timeout=60000)
    page.wait_for_timeout(300)
    page.evaluate("() => { window.__a11yIdx = 0; document.activeElement && document.activeElement.blur(); }")
    stops = []
    for i in range(N_STOPS):
        page.keyboard.press("Tab")
        page.wait_for_timeout(40)
        s = page.evaluate(PROBE)
        if s is None:
            break
        stops.append(s)
        if shots and i in (0, 3, 8):
            page.screenshot(path=f"{shots}_stop{i+1}.png", clip={"x": 0, "y": 0, "width": 1280, "height": 400})
    unf = page.evaluate(UNFOCUSED)
    for s in stops:
        s["unfocused"] = unf.get(str(s["idx"]))
        ok, how = has_indicator(s["focused"], s["unfocused"])
        s["indicator"] = how
        s["indicator_ok"] = ok
    first = stops[0] if stops else None
    m1 = {"first_stop": first and {k: first[k] for k in ("tag", "name", "href", "region")},
          "skip_link_first": bool(first and first["region"] == "skip")}
    if m1["skip_link_first"]:
        page.goto(base + route, wait_until="networkidle")
        page.keyboard.press("Tab")
        page.keyboard.press("Enter")
        page.wait_for_timeout(200)
        page.keyboard.press("Tab")
        after = page.evaluate(PROBE)
        m1["after_skip_next_stop_region"] = after and after["region"]
        m1["skip_works"] = bool(after and after["region"] in ("content", "toc"))
    regions = [REGION_ORDER.index(s["region"]) for s in stops]
    reversals = sum(1 for a, b in zip(regions, regions[1:]) if b < a)
    return {"stops": stops, "M1": m1,
            "M2": {"stops": len(stops), "with_indicator": sum(s["indicator_ok"] for s in stops),
                   "without": [{"tag": s["tag"], "name": s["name"], "region": s["region"]} for s in stops if not s["indicator_ok"]]},
            "M3": {"region_sequence": [s["region"] for s in stops], "reversals": reversals}}


def search_check(page, base, route):
    page.goto(base + route, wait_until="networkidle", timeout=60000)
    page.evaluate("() => document.activeElement && document.activeElement.blur()")
    reached = None
    for i in range(N_STOPS):
        page.keyboard.press("Tab")
        is_search = page.evaluate("() => { const e = document.activeElement; return !!(e && e.tagName === 'INPUT' && e.closest('.nextra-search')); }")
        if is_search:
            reached = i + 1
            break
    res = {"tab_stops_to_search": reached}
    if reached:
        page.keyboard.type("validator", delay=30)
        page.wait_for_timeout(1500)
        res["results"] = page.evaluate("() => document.querySelectorAll('.nextra-search ul li a').length")
        res["input_aria"] = page.evaluate("() => { const e = document.activeElement; return {role: e.getAttribute('role'), expanded: e.getAttribute('aria-expanded'), controls: e.getAttribute('aria-controls'), label: e.getAttribute('aria-label') || e.getAttribute('placeholder')}; }")
        before = page.url
        page.keyboard.press("ArrowDown")
        page.keyboard.press("Enter")
        page.wait_for_timeout(1500)
        res["navigated"] = page.url != before
        res["url_after"] = page.url[len(base):]
    return res


def mobile_menu_check(page, base, route):
    page.goto(base + route, wait_until="networkidle", timeout=60000)
    page.evaluate("() => document.activeElement && document.activeElement.blur()")
    reached = None
    for i in range(N_STOPS):
        page.keyboard.press("Tab")
        if page.evaluate("() => !!(document.activeElement && document.activeElement.classList.contains('nextra-hamburger'))"):
            reached = i + 1
            break
    res = {"tab_stops_to_menu": reached}
    if reached:
        res["name"] = page.evaluate("() => document.activeElement.getAttribute('aria-label') || document.activeElement.textContent.trim()")
        res["aria_expanded_before"] = page.evaluate("() => document.activeElement.getAttribute('aria-expanded')")
        page.keyboard.press("Enter")
        page.wait_for_timeout(500)
        res["menu_open"] = page.evaluate("() => { const a = document.querySelector('aside.nextra-sidebar-container'); if (!a) return false; const r = a.getBoundingClientRect(); return r.width > 0 && r.left >= -1 && r.left < innerWidth; }")
        res["aria_expanded_after"] = page.evaluate("() => document.querySelector('.nextra-hamburger').getAttribute('aria-expanded')")
        page.keyboard.press("Tab")
        res["next_stop_region"] = (page.evaluate(PROBE) or {}).get("region")
    return res


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--base", required=True)
    ap.add_argument("--sample", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--shots")
    a = ap.parse_args()
    routes = json.load(open(a.sample))["manual"]
    out = {"routes": routes, "pages": {}}
    if a.shots:
        os.makedirs(os.path.dirname(a.shots) or ".", exist_ok=True)
    with sync_playwright() as p:
        b = p.chromium.launch()
        for cname in ("desktop-light", "desktop-dark"):
            ctx = audit.new_context(b, audit.CONFIGS[cname])
            page = ctx.new_page()
            for r in routes:
                shots = f"{a.shots}-{cname}" if (a.shots and r == "/") else None
                out["pages"].setdefault(r, {})[cname] = tab_walk(page, a.base, r, shots)
            ctx.close()
        ctx = audit.new_context(b, audit.CONFIGS["desktop-light"])
        page = ctx.new_page()
        for r in routes:
            out["pages"][r]["M4"] = search_check(page, a.base, r)
        ctx.close()
        ctx = audit.new_context(b, audit.CONFIGS["mobile-light"])
        page = ctx.new_page()
        for r in routes:
            out["pages"][r]["M5"] = mobile_menu_check(page, a.base, r)
        ctx.close()
        b.close()
    pg = out["pages"]
    cfgs = ("desktop-light", "desktop-dark")
    out["summary"] = {
        "M1_skip_link_first": sum(pg[r][c]["M1"]["skip_link_first"] for r in routes for c in cfgs),
        "M1_skip_works": sum(bool(pg[r][c]["M1"].get("skip_works")) for r in routes for c in cfgs),
        "M2_stops": sum(pg[r][c]["M2"]["stops"] for r in routes for c in cfgs),
        "M2_with_indicator": sum(pg[r][c]["M2"]["with_indicator"] for r in routes for c in cfgs),
        "M3_pages_with_reversal": sum(1 for r in routes for c in cfgs if pg[r][c]["M3"]["reversals"] > 0),
        "M4_search_reachable": sum(1 for r in routes if pg[r]["M4"]["tab_stops_to_search"]),
        "M4_search_results_and_navigates": sum(1 for r in routes if pg[r]["M4"].get("results") and pg[r]["M4"].get("navigated")),
        "M5_menu_reachable_named_opens": sum(1 for r in routes if pg[r]["M5"].get("name") and pg[r]["M5"].get("menu_open")),
        "pages_x_configs": len(routes) * len(cfgs), "pages": len(routes),
    }
    json.dump(out, open(a.out, "w"), indent=1, sort_keys=True)
    print(json.dumps(out["summary"], indent=1))


if __name__ == "__main__":
    main()
