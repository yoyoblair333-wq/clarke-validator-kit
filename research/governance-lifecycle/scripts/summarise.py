#!/usr/bin/env python3
"""Summarise every TLC log in data/tlc/ into data/results.json (standard library only)."""
import glob, json, os, re

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def parse(log):
    text = open(log).read()
    m = re.search(r"Error: Invariant (\w+) is violated", text)
    st = re.findall(r"([\d,]+) states generated, ([\d,]+) distinct states found, ([\d,]+) states left on queue", text)
    depth = re.findall(r"The depth of the complete state graph search is (\d+)", text)
    out = {
        "outcome": "violation" if m else ("hold" if "No error has been found" in text else "incomplete"),
        "violated": m.group(1) if m else None,
        "generated": int(st[-1][0].replace(",", "")) if st else None,
        "distinct": int(st[-1][1].replace(",", "")) if st else None,
        "left_on_queue": int(st[-1][2].replace(",", "")) if st else None,
        "depth": int(depth[-1]) if depth else None,
        "watchdog": "WATCHDOG" in text,
    }
    return out


def plans():
    rows = {}
    for name in ("prereg.json", "posthoc.json"):
        for r in json.load(open(os.path.join(HERE, name)))["runs"]:
            rows[r["id"]] = dict(r, plan=name)
    return rows


def main():
    P = plans()
    res = {}
    for log in sorted(glob.glob(os.path.join(HERE, "data/tlc/*.log"))):
        rid = os.path.basename(log)[:-4]
        base = rid.split(".h")[0]
        r = parse(log)
        plan = P.get(base, {})
        r["plan"] = plan.get("plan")
        r["expect"] = plan.get("expect")
        r["invariants"] = plan.get("invariants")
        r["as_predicted"] = (r["outcome"] == plan.get("expect")) if r["outcome"] != "incomplete" else None
        res[rid] = r
    json.dump(res, open(os.path.join(HERE, "data/results.json"), "w"), indent=1, sort_keys=True)
    for k, v in res.items():
        print(f"{k:8s} {v['outcome']:10s} {str(v['violated']):12s} distinct={v['distinct']} depth={v['depth']} predicted={v['as_predicted']}")


if __name__ == "__main__":
    main()
