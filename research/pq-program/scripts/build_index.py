"""Build data/claims_index.json from scripts/claims_spec.py by reading every source value.

Each entry records: id, kind, study, file (path from the repository root), field (JSON path, quoted text or
component-map metric), value (as read from the source), render rule, shown (as printed in README.md) and context
(the README passage that contains it). verify.py then re-checks every entry independently of this script.
"""
import json
import os
import sys

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(HERE, "scripts"))
import verify  # noqa: E402  (render, follow and paths only)
from claims_spec import CLAIMS  # noqa: E402


def main():
    cm = json.load(open(os.path.join(HERE, "data", "component_map.json"), encoding="utf-8"))
    metrics = verify.map_metrics(cm)
    out = []
    bad = 0
    for c in CLAIMS:
        e = dict(c)
        if c["kind"] in ("json", "text", "map"):
            e["file"] = c["file"]
            e["file_from_repo_root"] = f"{verify.STUDIES[c['study']]}/{c['file']}"
        if c["kind"] == "json":
            v = verify.read_value(c)
            e["value"] = v
            if c["render"] != "contains":
                r = verify.render(c["render"], v, c["path"])
                if r != c["shown"]:
                    print(f"MISMATCH {c['id']}: source renders {r!r}, spec shows {c['shown']!r}")
                    bad += 1
            elif c["shown"] not in str(v):
                print(f"MISMATCH {c['id']}: {c['shown']!r} not in {v!r}")
                bad += 1
            e["field"] = c["path"]
        elif c["kind"] == "text":
            e["value"] = c.pop("source") if "source" in c else e.pop("source")
            e.pop("source", None)
            e["field"] = "verbatim text in the study's README.md"
            e["render"] = "contains"
        elif c["kind"] == "map":
            e["value"] = metrics.get(c["metric"], 0)
            e["field"] = c["metric"]
            e["render"] = "int"
        out.append(e)
    doc = {
        "schema": "pq-program.claims_index/1",
        "note": "Every number printed in README.md, with the sibling-study file and field it comes from. "
                "Checked by verify.py. Kinds: json (a field of a study's data file), text (a verbatim quote from a "
                "study's README, used for standards dates and names), map (computed from data/component_map.json), "
                "structural (dates of this document).",
        "studies": verify.STUDIES,
        "claims": out,
    }
    with open(os.path.join(HERE, "data", "claims_index.json"), "w", encoding="utf-8") as f:
        json.dump(doc, f, indent=1, ensure_ascii=False)
    print(f"claims_index.json: {len(out)} claims, {bad} mismatches")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
