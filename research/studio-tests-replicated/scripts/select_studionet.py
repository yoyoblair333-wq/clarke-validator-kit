"""Frozen selection of the integration tests allowed on studionet (rule R6 in PREREG.md).

python3 -I scripts/select_studionet.py prereg/integration_classification.json prereg/studionet_plan.json

- every R4 (read-only) test, first;
- then one test per R5 module: the one with the fewest static write sites (ties: file order),
  modules ordered by that count, then path; added while the projected total stays <= 38
  (40 minus 1 for funding the study key, minus 1 margin).
The proxy (scripts/txproxy.py) enforces the hard cap of 40 independently; the runner also skips a test when
sent + its projected writes would pass 40.
"""
import json
import sys

rows = json.load(open(sys.argv[1]))
plan, total = [], 0
for r in rows:
    if r["category"] == "R4_read_only":
        plan.append(dict(id=r["id"], projected_writes=0))
best = {}
for r in rows:
    if r["category"] != "R5_writes":
        continue
    cur = best.get(r["file"])
    if cur is None or r["static_write_sites"] < cur["static_write_sites"]:
        best[r["file"]] = r
skipped = []
for r in sorted(best.values(), key=lambda r: (r["static_write_sites"], r["file"])):
    if total + r["static_write_sites"] <= 38:
        plan.append(dict(id=r["id"], projected_writes=r["static_write_sites"]))
        total += r["static_write_sites"]
    else:
        skipped.append(r["id"])
json.dump(dict(budget=40, reserved_funding=1, projected_total=total, tests=plan, over_budget_not_run=skipped),
          open(sys.argv[2], "w"), indent=1)
print(len(plan), "tests, projected", total, "writes; over budget:", skipped)
