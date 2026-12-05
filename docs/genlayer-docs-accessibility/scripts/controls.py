#!/usr/bin/env python3
"""Negative controls for the audit harness.

C1 standalone planted page (controls/planted.html): must report exactly the six
   planted WCAG rules, one node each, under every configuration.
C2 standalone known-clean page (controls/clean.html): must report 0 WCAG violations.
C3 in situ: on the seeded routes in data/sample.json ("insitu"), the same page is
   audited twice in the same configuration, once as served and once with five
   planted elements injected into <main>. For each planted rule the node count must
   rise by exactly 1, and the planted element must be among the flagged targets.

Usage: controls.py --docs http://127.0.0.1:3001 --static http://127.0.0.1:3002
                   --axe axe.min.js --sample data/sample.json --out results/controls.json
"""
import argparse
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from playwright.sync_api import sync_playwright  # noqa: E402
import audit  # noqa: E402

WCAG = {"wcag2a", "wcag2aa", "wcag21a", "wcag21aa", "wcag22aa"}
PLANTED_STANDALONE = {"html-has-lang": "html", "color-contrast": "#planted-contrast",
                      "image-alt": "#planted-img", "label": "#planted-input",
                      "button-name": "#planted-button", "link-name": "#planted-link"}
INJECT = """() => {
  const m = document.querySelector('main') || document.body;
  const d = document.createElement('div');
  d.id = 'a11y-planted';
  d.innerHTML = '<p id="pl-contrast" style="color:#aaaaaa !important;background:#ffffff !important">Planted low contrast text</p>' +
    '<img id="pl-img" src="data:image/gif;base64,R0lGODlhAQABAAAAACw=" width="1" height="1">' +
    '<input id="pl-input" type="text">' +
    '<button id="pl-button"></button>' +
    '<a id="pl-link" href="#x"></a>';
  m.appendChild(d);
}"""
PLANTED_INSITU = {"color-contrast": "#pl-contrast", "image-alt": "#pl-img", "label": "#pl-input",
                  "button-name": "#pl-button", "link-name": "#pl-link"}


def wcag_counts(rec):
    out = {}
    for v in rec["violations"]:
        if WCAG & set(v["tags"]):
            out[v["id"]] = out.get(v["id"], 0) + len(v["nodes"])
    return out


def targets(rec, rule):
    for v in rec["violations"]:
        if v["id"] == rule:
            return [t for n in v["nodes"] for t in n["target"]]
    return []


def run_axe_after_inject(page, base, route, axe_src, config):
    page.goto(base + route, wait_until="networkidle", timeout=60000)
    page.wait_for_timeout(300)
    page.evaluate(INJECT)
    page.add_script_tag(content=axe_src)
    res = page.evaluate("async (o) => { const r = await axe.run(document, o); return {v: r.violations}; }",
                        audit.AXE_OPTIONS)
    return {"violations": [audit.trim_rule(r) for r in res["v"]]}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--docs", required=True)
    ap.add_argument("--static", required=True)
    ap.add_argument("--axe", required=True)
    ap.add_argument("--sample", required=True)
    ap.add_argument("--out", required=True)
    a = ap.parse_args()
    axe_src = open(a.axe).read()
    sample = json.load(open(a.sample))
    report = {"C1": [], "C2": [], "C3": []}
    with sync_playwright() as p:
        browser = p.chromium.launch()
        for cname, cfg in audit.CONFIGS.items():
            ctx = audit.new_context(browser, cfg)
            page = ctx.new_page()
            r = audit.audit_one(page, a.static, "/planted.html", axe_src, cname)
            got = wcag_counts(r)
            ok = got == {k: 1 for k in PLANTED_STANDALONE} and all(
                PLANTED_STANDALONE[k] in targets(r, k) for k in PLANTED_STANDALONE)
            report["C1"].append({"config": cname, "wcag_counts": got, "pass": ok, "error": r["error"]})
            r = audit.audit_one(page, a.static, "/clean.html", axe_src, cname)
            got = wcag_counts(r)
            allv = {v["id"]: len(v["nodes"]) for v in r["violations"]}
            report["C2"].append({"config": cname, "wcag_counts": got, "all_counts": allv,
                                 "pass": got == {} and not r["error"], "error": r["error"]})
            ctx.close()
        cname = "desktop-light"
        ctx = audit.new_context(browser, audit.CONFIGS[cname])
        page = ctx.new_page()
        for route in sample["insitu"]:
            base_rec = audit.audit_one(page, a.docs, route, axe_src, cname)
            inj = run_axe_after_inject(page, a.docs, route, axe_src, cname)
            b, i = wcag_counts(base_rec), wcag_counts(inj)
            per = {}
            for rule, sel in PLANTED_INSITU.items():
                per[rule] = {"before": b.get(rule, 0), "after": i.get(rule, 0),
                             "planted_flagged": sel in targets(inj, rule)}
            others_same = all(i.get(k, 0) == v for k, v in b.items() if k not in PLANTED_INSITU)
            ok = all(v["after"] - v["before"] == 1 and v["planted_flagged"] for v in per.values())
            report["C3"].append({"route": route, "rules": per, "other_rules_unchanged": others_same,
                                 "pass": ok and others_same})
        browser.close()
    report["summary"] = {k: f"{sum(x['pass'] for x in report[k])}/{len(report[k])}" for k in ("C1", "C2", "C3")}
    json.dump(report, open(a.out, "w"), indent=1, sort_keys=True)
    print(json.dumps(report["summary"]))


if __name__ == "__main__":
    main()
