#!/usr/bin/env python3
"""Rebuild data/metrics.jsonl from data/raw/ without any network access (same rows as
collect.py writes after fetching)."""
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import collect  # noqa: E402
import receipts as R  # noqa: E402


def main():
    store = collect.load_store()
    rs = collect.runs()
    rows = []
    for r in rs:
        row = R.metrics(r, store[r["tx"].lower()])
        for k in ("payload", "reps", "tampered", "arg_bytes", "method", "decided_wall_s"):
            if k in r:
                row[k] = r[k]
        rows.append(row)
    with open(os.path.join(collect.DATA, "metrics.jsonl"), "w") as f:
        for row in rows:
            f.write(json.dumps(row, sort_keys=True) + "\n")
    print(len(rows), "metrics rows from data/raw")


if __name__ == "__main__":
    main()
