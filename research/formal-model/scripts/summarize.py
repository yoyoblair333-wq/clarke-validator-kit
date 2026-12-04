"""Turn TLC logs and conformance results into results/model_checking.json and
results/conformance_summary.json (the numbers the README quotes)."""
import glob
import json
import os
import re

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
RES = os.path.join(ROOT, "results")


def parse_log(path):
    out = open(path).read()
    r = {"config": "MC_" + os.path.basename(path)[4:-4] + ".cfg"}
    m = re.search(r"Error: (Invariant|Action property|Temporal property|Temporal properties) ?(\S*) ?(is|was|were) violated", out)
    if m:
        r["verdict"] = "violated"
        r["property"] = m.group(2) or "temporal"
        r["counterexample_states"] = len(re.findall(r"^State \d+:", out, re.M))
        r["lasso"] = "Back to state" in out or "Stuttering" in out
    elif "No error has been found" in out:
        r["verdict"] = "holds"
    else:
        r["verdict"] = "incomplete"
    s = re.findall(r"([\d,]+) states generated, ([\d,]+) distinct states found", out)
    if s:
        r["states_generated"] = int(s[-1][0].replace(",", ""))
        r["distinct_states"] = int(s[-1][1].replace(",", ""))
    d = re.search(r"The depth of the complete state graph search is (\d+)", out)
    if d:
        r["depth"] = int(d.group(1))
    t = re.search(r"Finished in (\S+)", out)
    if t:
        r["wall_time"] = t.group(1)
    cfg = os.path.join(ROOT, "spec", r["config"])
    if os.path.exists(cfg):
        c = open(cfg).read()
        r["comment"] = c.splitlines()[0].lstrip("\\* ").strip()
        r["checked"] = re.findall(r"^(?:INVARIANTS|PROPERTIES) (.*)$", c, re.M)
    return r


def main():
    logs = sorted(glob.glob(os.path.join(RES, "tlc_*.log")))
    mc = [parse_log(p) for p in logs]
    json.dump({"runs": mc}, open(os.path.join(RES, "model_checking.json"), "w"), indent=1)
    conf_path = os.path.join(RES, "conformance.json")
    if os.path.exists(conf_path):
        rows = json.load(open(conf_path))["results"]
        summ = {}
        for src in ("studionet", "bradbury", "d3"):
            groups = {}
            for r in rows:
                if r["source"] == src:
                    groups.setdefault(r.get("group") or r["id"], []).append(r)
            acc, rej = [], []
            for gid, rs in groups.items():
                ok = [r["id"] for r in rs if r["variants"]["docs"]["verdict"] == "accepted"]
                g = {"group": gid, "count": rs[0]["count"], "readings": [r["id"] for r in rs],
                     "accepted_readings": ok,
                     "accepted_by_variant": sorted({k for r in rs for k, v in r["variants"].items()
                                                    if v["verdict"] == "accepted" and k != "docs"})}
                (acc if ok else rej).append(g)
            summ[src] = {
                "path_classes": len(groups),
                "classes_accepted": len(acc),
                "classes_rejected": len(rej),
                "transactions": sum(g["count"] for g in acc + rej),
                "transactions_accepted": sum(g["count"] for g in acc),
                "transactions_rejected": sum(g["count"] for g in rej),
                "accepted": acc,
                "rejected": rej,
            }
        json.dump(summ, open(os.path.join(RES, "conformance_summary.json"), "w"), indent=1)
    for r in mc:
        print(r["config"], r["verdict"], r.get("property", ""), r.get("distinct_states"))


if __name__ == "__main__":
    main()
