#!/usr/bin/env python3
"""sunset.py: flag the LLM models in a GenLayer validator config that a provider has retired or will retire soon.

Usage:
  python3 sunset.py CONFIG [CONFIG ...] [--days 180] [--today YYYY-MM-DD] [--json]

CONFIG can be genvm-module-llm.yaml, a greybox chain spec (text:/image: lists, as used by
tools/llm-chain), Studio's sim_getAllValidators JSON, or a plain text list of model ids.
Offline: it reads data/models.csv only. No keys, no network.

Exit code: 0 nothing to do, 1 warnings, 2 a model is retired or retires within --days.
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from sunsetkit import checker, configs  # noqa: E402
from sunsetkit.registry import Registry  # noqa: E402


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[1])
    ap.add_argument("configs", nargs="+")
    ap.add_argument("--days", type=int, default=180, help="look-ahead window in days (default 180)")
    ap.add_argument("--today", default=None, help="date to check against (default: today, UTC)")
    ap.add_argument("--json", action="store_true", help="machine-readable output")
    ap.add_argument("--registry", default=None, help="alternative models.csv")
    a = ap.parse_args(argv)
    today = dt.date.fromisoformat(a.today) if a.today else dt.datetime.now(dt.timezone.utc).date()
    from sunsetkit.registry import load
    reg = Registry(load(a.registry) if a.registry else None)
    all_rows = []
    for path in a.configs:
        fmt, entries = configs.read(path)
        rows = checker.check_entries(entries, reg, today, a.days)
        for r in rows:
            r["file"], r["format"] = path, fmt
        all_rows += rows
    code = checker.exit_code(all_rows)
    if a.json:
        print(json.dumps({"today": today.isoformat(), "days": a.days, "exit_code": code, "rows": all_rows}, indent=1))
        return code
    print(f"Model sunset check, {today}, look-ahead {a.days} days, registry read 2026-12-04")
    for r in sorted(all_rows, key=lambda r: (-checker.RANK[r["severity"]], r["file"], r["owner"], r["position"])):
        where = " ".join(x for x in (r["owner"][:10] if r["owner"] else "", r["backend"], r["position"],
                                     "" if r["enabled"] else "(disabled)") if x)
        print(f"{r['severity']:<4} {r['code']:<18} {r['model_id']}  [{where}]")
        print(f"     {r['message']}")
        if r["replacement"] and r["severity"] != "OK":
            print(f"     suggested replacement: {r['replacement']}")
        if r["source"] and r["severity"] != "OK":
            print(f"     source: {r['source']}")
    n = {s: sum(r["severity"] == s for r in all_rows) for s in ("FAIL", "WARN", "INFO", "OK")}
    print(f"\n{len(all_rows)} entries: {n['FAIL']} FAIL, {n['WARN']} WARN, {n['INFO']} INFO, {n['OK']} OK")
    return code


if __name__ == "__main__":
    sys.exit(main())
