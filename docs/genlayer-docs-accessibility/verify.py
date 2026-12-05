#!/usr/bin/env python3
"""Re-derive every headline number of this folder from the raw axe JSON.

Standard library only; run with `python3 -I verify.py`. It does not import the
folder's other scripts: the counting is written again here, from PREREG.md.

Checks:
  V1  MANIFEST.sha256 matches every listed file.
  V2  Each raw file covers exactly the 241 frozen routes, with no errors and axe 4.11.4.
  V3  Per phase and configuration: scored nodes, severity split, rule-page pairs,
      routes with blocking violations, clean routes; equal to results/summary.json.
  V4  Per-rule node counts equal results/per_rule.md.
  V5  Fixed / remaining / new node keys and success criteria S1, S2.
  V6  Negative controls C1-C3 recomputed from their recorded counts.
  V7  Alt text: every image without alt, and every poor alt, has a new alt,
      and each new alt string is in the patch.
  V8  The headline numbers quoted in README.md equal the recomputed ones.
"""
import gzip
import hashlib
import json
import os
import re
import sys
from collections import Counter

HERE = os.path.dirname(os.path.abspath(__file__))
WCAG = {"wcag2a", "wcag2aa", "wcag21a", "wcag21aa", "wcag22aa"}
CONFIGS = ["desktop-light", "mobile-light", "desktop-dark"]
results = []


def check(name, ok, detail=""):
    results.append((name, bool(ok), detail))


def P(*a):
    return os.path.join(HERE, *a)


def raw(phase, cfg):
    with gzip.open(P("raw", phase, f"axe-{cfg}.json.gz"), "rt", encoding="utf-8") as f:
        return json.load(f)["records"]


def count(phase):
    per = {}
    keys = set()
    pairs = set()
    rules = Counter()
    for cfg in CONFIGS:
        sev = Counter()
        rp = blocking_routes = clean = 0
        for r in raw(phase, cfg):
            rsev = Counter()
            for v in r["violations"]:
                if not (WCAG & set(v["tags"])):
                    continue
                rp += 1
                pairs.add((r["route"], cfg, v["id"]))
                for n in v["nodes"]:
                    rsev[n.get("impact") or v.get("impact")] += 1
                    keys.add((r["route"], cfg, v["id"], " ".join(n["target"])))
                    rules[(v["id"], cfg)] += 1
            sev.update(rsev)
            if rsev["critical"] or rsev["serious"]:
                blocking_routes += 1
            if not sum(rsev.values()) and not r["error"]:
                clean += 1
        per[cfg] = {"nodes": sum(sev.values()), "critical": sev["critical"], "serious": sev["serious"],
                    "moderate": sev["moderate"], "minor": sev["minor"], "rule_page_pairs": rp,
                    "routes_with_blocking": blocking_routes, "routes_clean": clean}
    return per, keys, pairs, rules


def main():
    # V1
    bad = []
    n = 0
    for line in open(P("MANIFEST.sha256")):
        h, f = line.rstrip("\n").split("  ", 1)
        n += 1
        if hashlib.sha256(open(P(f), "rb").read()).hexdigest() != h:
            bad.append(f)
    check("V1 manifest", not bad and n > 0, f"{n} files, mismatches: {bad}")

    routes = json.load(open(P("data", "routes.json")))["routes"]
    phases = ["before", "after"]
    for ph in phases + ["after-v1"]:
        for cfg in CONFIGS:
            recs = raw(ph, cfg)
            ok = (sorted(r["route"] for r in recs) == sorted(routes) and len(recs) == 241
                  and all(not r["error"] for r in recs) and {r["axe_version"] for r in recs} == {"4.11.4"})
            check(f"V2 coverage {ph}/{cfg}", ok, f"{len(recs)} records")

    summary = json.load(open(P("results", "summary.json")))
    got = {}
    for ph in phases:
        per, keys, pairs, rules = count(ph)
        got[ph] = (per, keys, pairs, rules)
        s = summary[ph]
        for cfg in CONFIGS:
            c = s["configs"][cfg]
            mine = per[cfg]
            theirs = {"nodes": c["nodes"], "critical": c["by_severity"]["critical"], "serious": c["by_severity"]["serious"],
                      "moderate": c["by_severity"]["moderate"], "minor": c["by_severity"]["minor"],
                      "rule_page_pairs": c["rule_page_pairs"], "routes_with_blocking": c["routes_with_blocking"],
                      "routes_clean": c["routes_clean"]}
            check(f"V3 {ph}/{cfg}", mine == theirs, json.dumps(mine))
        tot = sum(per[c]["nodes"] for c in CONFIGS)
        check(f"V3 {ph} total nodes", tot == s["totals"]["nodes"], f"{tot}")
        check(f"V3 {ph} distinct keys", len(keys) == s["totals"]["distinct_node_keys"], f"{len(keys)}")

    # V4 per-rule table
    table = open(P("results", "per_rule.md")).read()
    bad = []
    for (rule, cfg), c in got["before"][3].items():
        row = [l for l in table.splitlines() if l.startswith(f"| `{rule}` |")]
        cells = row[0].split("|")[5:8] if row else []
        val = cells[CONFIGS.index(cfg)].strip().split(" ")[0] if cells else None
        if val != str(c):
            bad.append((rule, cfg, c, val))
    check("V4 per-rule table (before)", not bad, f"mismatches: {bad[:5]}")

    # V5
    bk, ak = got["before"][1], got["after"][1]
    fixed, remaining, new = len(bk - ak), len(bk & ak), len(ak - bk)
    check("V5 fixed/remaining/new", (fixed, remaining, new) == (summary["fixed_nodes"], summary["remaining_nodes"], summary["new_nodes"]),
          f"fixed {fixed}, remaining {remaining}, new {new}")
    blocking_after = sum(got["after"][0][c]["critical"] + got["after"][0][c]["serious"] for c in CONFIGS)
    new_pairs = got["after"][2] - got["before"][2]
    check("V5 S1 zero blocking after (patch v2)", blocking_after == 0, f"{blocking_after}")
    check("V5 S2 no new rule-page pairs (patch v2)", not new_pairs, f"{sorted(new_pairs)}")
    v1 = count("after-v1")
    v1_blocking = sum(v1[0][c]["critical"] + v1[0][c]["serious"] for c in CONFIGS)
    check("V5 patch v1 recorded result (1 blocking node, /404 dark)",
          v1_blocking == 1 and sorted(v1[2] - got["before"][2]) == [("/404", "desktop-dark", "color-contrast")],
          f"{v1_blocking} {sorted(v1[2] - got['before'][2])}")

    # V6 controls
    for name in ("controls_before.json", "controls_after.json"):
        c = json.load(open(P("results", name)))
        planted = {"html-has-lang", "color-contrast", "image-alt", "label", "button-name", "link-name"}
        c1 = all(x["wcag_counts"] == {k: 1 for k in planted} for x in c["C1"]) and len(c["C1"]) == 3
        c2 = all(x["wcag_counts"] == {} for x in c["C2"]) and len(c["C2"]) == 3
        c3 = len(c["C3"]) == 3 and all(x["other_rules_unchanged"] and all(
            v["after"] - v["before"] == 1 and v["planted_flagged"] for v in x["rules"].values()) for x in c["C3"])
        check(f"V6 {name}", c1 and c2 and c3, f"C1 {c1} C2 {c2} C3 {c3}")

    # V7 alt text
    alt = json.load(open(P("data", "alt_text_review.json")))["images"]
    patch = open(P("patch", "genlayer-docs-a11y.patch"), encoding="utf-8").read()
    need = [r for r in alt if r["class"] in ("informative-missing", "informative-poor")]
    ok = all(r["alt_after"] and r["alt_after"] != r["alt_before"] and f'alt="{r["alt_after"]}"' in patch for r in need)
    cls = Counter(r["class"] for r in alt)
    check("V7 alt text", ok and cls["informative-missing"] == 20, f"{dict(cls)}")

    # V8 README numbers
    readme = open(P("README.md"), encoding="utf-8").read()
    b, a = got["before"][0], got["after"][0]
    btot = sum(b[c]["nodes"] for c in CONFIGS)
    expect = [f"{btot:,}", f"{fixed:,}", str(blocking_after)]
    for cfg in CONFIGS:
        expect.append(f"{b[cfg]['nodes']:,}")
    missing = [e for e in expect if e not in readme]
    check("V8 README headline numbers", not missing, f"expected {expect}, missing {missing}")

    w = max(len(r[0]) for r in results)
    for name, ok, detail in results:
        print(f"{'PASS' if ok else 'FAIL'}  {name.ljust(w)}  {detail}")
    fails = sum(1 for r in results if not r[1])
    print(f"\n{len(results) - fails}/{len(results)} checks pass")
    return 1 if fails else 0


if __name__ == "__main__":
    sys.exit(main())
