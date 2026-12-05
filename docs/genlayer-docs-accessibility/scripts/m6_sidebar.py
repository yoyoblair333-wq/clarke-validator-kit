#!/usr/bin/env python3
"""M6 follow-up: resolve the dark-mode color-contrast 'incomplete' nodes on the
seeded sample by hand. Most are sidebar links and buttons that axe could not
resolve because the sidebar's footer overlaps them (bgOverlap /
elmPartiallyObscured) or because they carry a pseudo-element. Here each
sidebar link/button is scrolled into view, its text colour is read, the
background is taken from the first ancestor with an opaque background, and the
ratio is computed. A screenshot of the sidebar is kept for the by-eye check.

Usage: m6_sidebar.py --base URL --sample data/sample.json --out results/m6_sidebar_dark.json --shot results/screens/sidebar-dark.png
"""
import argparse, json, os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from playwright.sync_api import sync_playwright
import audit

JS = """() => {
  const parse = c => { const m = c.match(/rgba?\\(([^)]+)\\)/); if (!m) return null; const p = m[1].split(',').map(Number); return {r:p[0],g:p[1],b:p[2],a:p.length>3?p[3]:1}; };
  const lum = ({r,g,b}) => { const f = x => { x/=255; return x<=0.03928? x/12.92 : Math.pow((x+0.055)/1.055,2.4); }; return 0.2126*f(r)+0.7152*f(g)+0.0722*f(b); };
  const bgOf = el => { let stack = []; for (let e = el; e; e = e.parentElement) { const c = parse(getComputedStyle(e).backgroundColor); if (c && c.a > 0) { stack.push(c); if (c.a >= 1) break; } }
    let base = {r:17,g:17,b:17,a:1}; if (stack.length && stack[stack.length-1].a >= 1) base = stack.pop();
    while (stack.length) { const c = stack.pop(); base = {r:c.r*c.a+base.r*(1-c.a), g:c.g*c.a+base.g*(1-c.a), b:c.b*c.a+base.b*(1-c.a), a:1}; } return base; };
  const out = [];
  document.querySelectorAll('aside.nextra-sidebar-container a, aside.nextra-sidebar-container button').forEach(el => {
    if (!el.textContent.trim() || el.getBoundingClientRect().width === 0) return;
    const cs = getComputedStyle(el); const fg = parse(cs.color); const bg = bgOf(el);
    const fgc = {r: fg.r*fg.a+bg.r*(1-fg.a), g: fg.g*fg.a+bg.g*(1-fg.a), b: fg.b*fg.a+bg.b*(1-fg.a)};
    const L1 = lum(fgc), L2 = lum(bg); const ratio = (Math.max(L1,L2)+0.05)/(Math.min(L1,L2)+0.05);
    out.push({text: el.textContent.trim().slice(0,40), color: cs.color, bg: `rgb(${Math.round(bg.r)}, ${Math.round(bg.g)}, ${Math.round(bg.b)})`, ratio: Math.round(ratio*100)/100, size: cs.fontSize});
  });
  return out;
}"""

def main():
    ap = argparse.ArgumentParser()
    for a in ("--base", "--sample", "--out", "--shot"):
        ap.add_argument(a, required=True)
    a = ap.parse_args()
    routes = json.load(open(a.sample))["manual"]
    res = {}
    with sync_playwright() as p:
        b = p.chromium.launch()
        ctx = audit.new_context(b, audit.CONFIGS["desktop-dark"])
        pg = ctx.new_page()
        for i, r in enumerate(routes):
            pg.goto(a.base + r, wait_until="networkidle")
            res[r] = pg.evaluate(JS)
            if i == 0:
                pg.screenshot(path=a.shot, clip={"x": 0, "y": 0, "width": 300, "height": 800})
        b.close()
    allr = [x["ratio"] for v in res.values() for x in v]
    summary = {"elements": len(allr), "min_ratio": min(allr), "below_4_5": sum(1 for x in allr if x < 4.5)}
    json.dump({"summary": summary, "pages": res}, open(a.out, "w"), indent=1)
    print(summary)

if __name__ == "__main__":
    main()
