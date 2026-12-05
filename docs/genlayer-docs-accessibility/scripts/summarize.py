#!/usr/bin/env python3
"""Turn the raw axe JSON (raw/before, raw/after) into the result tables.

Standard library only. Writes results/summary.json, results/per_rule.md,
results/per_page.csv and results/sitewide.json. Rules follow PREREG.md section 3.
"""
import csv
import gzip
import json
import os
from collections import Counter, defaultdict

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
WCAG = {"wcag2a", "wcag2aa", "wcag21a", "wcag21aa", "wcag22aa"}
CONFIGS = ["desktop-light", "mobile-light", "desktop-dark"]
SEV = ["critical", "serious", "moderate", "minor"]


def load(phase, cfg):
    p = os.path.join(HERE, "raw", phase, f"axe-{cfg}.json.gz")
    if not os.path.exists(p):
        return None
    with gzip.open(p, "rt", encoding="utf-8") as f:
        return json.load(f)["records"]


def scored(v):
    return bool(WCAG & set(v["tags"]))


def node_impact(n, v):
    return n.get("impact") or v.get("impact")


def sc_of(tags):
    return sorted(t for t in tags if t.startswith("wcag") and t[4:].isdigit())


def phase_stats(phase, routes, cats):
    out = {"configs": {}}
    nodes_by_key = set()
    pairs = set()
    per_rule = defaultdict(lambda: {"impact": None, "sc": [], "scored": True, "nodes": Counter(), "pages": Counter()})
    per_page = {}
    distinct = defaultdict(set)  # (cfg, rule, target) -> routes
    for cfg in CONFIGS:
        recs = load(phase, cfg)
        if recs is None:
            continue
        c = {"routes": len(recs), "errors": sum(1 for r in recs if r["error"]),
             "nodes": 0, "by_severity": Counter(), "rule_page_pairs": 0,
             "routes_with_blocking": 0, "routes_clean": 0, "supplementary_nodes": 0,
             "incomplete_nodes": 0, "incomplete_by_rule": Counter()}
        for r in recs:
            sev = Counter()
            for v in r["violations"]:
                pr = per_rule[v["id"]]
                pr["impact"], pr["sc"], pr["scored"] = v["impact"], sc_of(v["tags"]), scored(v)
                pr["nodes"][cfg] += len(v["nodes"])
                pr["pages"][cfg] += 1
                if not scored(v):
                    c["supplementary_nodes"] += len(v["nodes"])
                    continue
                c["rule_page_pairs"] += 1
                pairs.add((r["route"], cfg, v["id"]))
                for n in v["nodes"]:
                    imp = node_impact(n, v)
                    sev[imp] += 1
                    nodes_by_key.add((r["route"], cfg, v["id"], " ".join(n["target"])))
                    distinct[(cfg, v["id"], " ".join(n["target"]))].add(r["route"])
            for v in r["incomplete"]:
                c["incomplete_nodes"] += len(v["nodes"])
                c["incomplete_by_rule"][v["id"]] += len(v["nodes"])
            tot = sum(sev.values())
            c["nodes"] += tot
            c["by_severity"].update(sev)
            if sev["critical"] + sev["serious"]:
                c["routes_with_blocking"] += 1
            if tot == 0 and not r["error"]:
                c["routes_clean"] += 1
            per_page[(r["route"], cfg)] = {s: sev[s] for s in SEV}
        c["by_severity"] = {s: c["by_severity"][s] for s in SEV}
        c["blocking_nodes"] = c["by_severity"]["critical"] + c["by_severity"]["serious"]
        c["incomplete_by_rule"] = dict(c["incomplete_by_rule"])
        out["configs"][cfg] = c
    nav = [r for r in routes if cats[r] == "nav"]
    sitewide = {}
    for (cfg, rule, tgt), rs in distinct.items():
        share = len([r for r in rs if r in nav]) / len(nav)
        sitewide[f"{cfg}|{rule}|{tgt}"] = {"routes": len(rs), "nav_share": round(share, 4),
                                           "class": "site-wide" if share >= 0.5 else "page-level"}
    out["totals"] = {k: sum(out["configs"][c][k] for c in out["configs"])
                     for k in ("nodes", "blocking_nodes", "rule_page_pairs", "routes_with_blocking", "routes_clean")}
    out["totals"]["route_configs"] = sum(out["configs"][c]["routes"] for c in out["configs"])
    sw_nodes = Counter()
    for (route, cfg, rule, tgt) in nodes_by_key:
        sw_nodes[sitewide[f"{cfg}|{rule}|{tgt}"]["class"]] += 1
    out["totals"]["nodes_sitewide"] = sw_nodes["site-wide"]
    out["totals"]["nodes_page_level"] = sw_nodes["page-level"]
    # A few nodes share one CSS target on the same page (axe can emit the same
    # selector twice); fixed/new comparisons use these distinct keys.
    out["totals"]["distinct_node_keys"] = len(nodes_by_key)
    return out, nodes_by_key, pairs, per_rule, per_page, sitewide


def main():
    rj = json.load(open(os.path.join(HERE, "data", "routes.json")))
    routes, cats = rj["routes"], rj["category"]
    res = {}
    b = phase_stats("before", routes, cats)
    res["before"] = b[0]
    have_after = os.path.exists(os.path.join(HERE, "raw", "after"))
    if have_after:
        a = phase_stats("after", routes, cats)
        res["after"] = a[0]
        fixed = b[1] - a[1]
        res["fixed_nodes"] = len(fixed)
        res["remaining_nodes"] = len(b[1] & a[1])
        res["new_nodes"] = len(a[1] - b[1])
        new_pairs = sorted(a[2] - b[2])
        res["criteria"] = {
            "S1_zero_blocking_after": a[0]["totals"]["blocking_nodes"] == 0,
            "S1_blocking_after": a[0]["totals"]["blocking_nodes"],
            "S2_no_new_rule_page_pairs": len(new_pairs) == 0,
            "S2_new_rule_page_pairs": [list(p) for p in new_pairs],
        }
    json.dump(res, open(os.path.join(HERE, "results", "summary.json"), "w"), indent=1, sort_keys=True)
    json.dump(b[5], open(os.path.join(HERE, "results", "sitewide_before.json"), "w"), indent=0, sort_keys=True)

    # per-rule table
    rules = b[3]
    after_rules = a[3] if have_after else {}
    lines = ["| Rule | Scored | WCAG tags | axe impact | " + " | ".join(f"{c} nodes (pages) before" for c in CONFIGS)
             + (" | " + " | ".join(f"{c} after" for c in CONFIGS) if have_after else "") + " |",
             "|:--|:--|:--|:--|" + "--:|" * (len(CONFIGS) * (2 if have_after else 1))]
    allr = sorted(set(rules) | set(after_rules), key=lambda k: (not (rules.get(k) or after_rules[k])["scored"],
                                                                 -sum((rules.get(k) or {"nodes": Counter()})["nodes"].values())))
    for k in allr:
        r = rules.get(k) or after_rules[k]
        row = f"| `{k}` | {'yes' if r['scored'] else 'no (best-practice)'} | {', '.join(r['sc'])} | {r['impact']} | "
        rb = rules.get(k)
        row += " | ".join(f"{rb['nodes'][c]} ({rb['pages'][c]})" if rb else "0 (0)" for c in CONFIGS)
        if have_after:
            ra = after_rules.get(k)
            row += " | " + " | ".join(f"{ra['nodes'][c]} ({ra['pages'][c]})" if ra else "0 (0)" for c in CONFIGS)
        lines.append(row + " |")
    open(os.path.join(HERE, "results", "per_rule.md"), "w").write("\n".join(lines) + "\n")

    with open(os.path.join(HERE, "results", "per_page.csv"), "w", newline="") as f:
        w = csv.writer(f)
        hdr = ["route", "category", "config"] + [f"before_{s}" for s in SEV]
        if have_after:
            hdr += [f"after_{s}" for s in SEV]
        w.writerow(hdr)
        for r in routes:
            for c in CONFIGS:
                bb = b[4].get((r, c), {})
                row = [r, cats[r], c] + [bb.get(s, "") for s in SEV]
                if have_after:
                    aa = a[4].get((r, c), {})
                    row += [aa.get(s, "") for s in SEV]
                w.writerow(row)
    print(json.dumps({k: v["totals"] for k, v in res.items() if isinstance(v, dict) and "totals" in v}, indent=1))
    if have_after:
        print(json.dumps(res["criteria"], indent=1)[:2000], res["fixed_nodes"], res["new_nodes"])


if __name__ == "__main__":
    main()
