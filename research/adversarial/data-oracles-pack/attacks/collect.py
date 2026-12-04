#!/usr/bin/env python3
"""results/raw/observations.jsonl + attacks/catalogue.py -> results/attacks.json and results/attacks.csv.
Outcomes come only from the observations; the catalogue adds titles, expectations and fix tags."""
import csv
import json
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "attacks"))
from catalogue import ATTACKS  # noqa: E402

RAW = ROOT / "results" / "raw" / "observations.jsonl"


def main():
    obs = {}
    for line in RAW.read_text().splitlines():
        d = json.loads(line)
        obs[(d["attack"], d["target"])] = d
    rows = []
    for aid, a in ATTACKS.items():
        o, p = obs[(aid, "original")], obs[(aid, "patched")]
        finding = o["attacker_wins"]
        if not finding:
            fixed = "n/a"
        elif not p["attacker_wins"]:
            fixed = "fixed"
        elif a["fixed"] == "partial":
            fixed = "partly fixed"
        else:
            fixed = "not patched"
        rows.append({"id": aid, "integration": a["integration"], "threat": a["threat"], "title": a["title"],
                     "expected_safe_behaviour": a["expected"], "result": "finding" if finding else "holds",
                     "finding_id": a["finding_id"] or "", "severity": a["severity"] or "", "fix": a["fix"] or "",
                     "after_fix": fixed, "overlap": a["overlap"] or "", "advice": a["advice"] or "",
                     "observed_original": o["observed"], "observed_patched": p["observed"]})
    fids = {}
    for r in rows:
        if r["result"] == "finding":
            fids.setdefault(r["finding_id"], []).append(r)
    summary = {
        "attacks": len(rows),
        "holds": sum(r["result"] == "holds" for r in rows),
        "attacks_that_found_a_weakness": sum(r["result"] == "finding" for r in rows),
        "findings": len(fids),
        "findings_by_severity": {s: sum(1 for v in fids.values() if v[0]["severity"] == s) for s in ("high", "medium", "low")},
        "fixed": sum(1 for v in fids.values() if all(r["after_fix"] == "fixed" for r in v)),
        "partly_fixed": sum(1 for v in fids.values() if any(r["after_fix"] == "partly fixed" for r in v)),
        "not_patched": sum(1 for v in fids.values() if all(r["after_fix"] == "not patched" for r in v)),
        "by_integration": {i: {"attacks": sum(r["integration"] == i for r in rows),
                               "findings": len({r["finding_id"] for r in rows if r["integration"] == i and r["result"] == "finding"})}
                           for i in ("glgov", "glrwa", "glsports", "glevidence")},
    }
    (ROOT / "results" / "attacks.json").write_text(json.dumps({"summary": summary, "attacks": rows}, indent=1,
                                                              sort_keys=True) + "\n")
    cols = ["id", "integration", "threat", "title", "expected_safe_behaviour", "result", "finding_id", "severity",
            "fix", "after_fix", "overlap"]
    with open(ROOT / "results" / "attacks.csv", "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=cols, extrasaction="ignore", lineterminator="\n")
        w.writeheader()
        w.writerows(rows)
    print(json.dumps(summary))


if __name__ == "__main__":
    main()
