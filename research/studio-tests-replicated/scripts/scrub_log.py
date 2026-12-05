"""Apply scripts/txproxy.py's scrub() to an existing proxy log in place (used once on the first studionet log,
written before scrub() also covered provider/model/plugin strings and llm blocks; see PREREG_AMENDMENTS.md A5).

python3 -I scripts/scrub_log.py data/integration/studionet/proxy.jsonl
"""
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from txproxy import scrub  # noqa: E402

path = sys.argv[1]
rows = [json.loads(line) for line in open(path)]
with open(path + ".tmp", "w") as f:
    for r in rows:
        r["request"], r["response"] = scrub(r["request"]), scrub(r["response"])
        f.write(json.dumps(r, sort_keys=True) + "\n")
os.replace(path + ".tmp", path)
print(len(rows), "records scrubbed")
