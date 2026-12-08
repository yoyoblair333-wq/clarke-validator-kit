#!/usr/bin/env python3
"""Harvest the warning/error messages a GenLayer validator actually logs, as templates.

Read-only. Reads the genlayer-node journal and the webdriver/alloy container logs,
keeps warning- and error-level lines, and reduces each to a template: numbers,
hex, addresses, hashes, URLs, IPs and anything key-like are replaced by
placeholders. Prints JSON: {source, level, template, count, first, last}.
No raw line leaves the server; only templates and counts.
"""
import collections
import json
import re
import subprocess
import sys

SINCE = sys.argv[1] if len(sys.argv) > 1 else "14 days ago"

SUBS = [
    (re.compile(r"https?://\S+"), "<url>"),
    (re.compile(r"\b0x[0-9a-fA-F]{40}\b"), "<addr>"),
    (re.compile(r"\b0x[0-9a-fA-F]{64}\b"), "<hash>"),
    (re.compile(r"\b0x[0-9a-fA-F]+\b"), "<hex>"),
    (re.compile(r"\b[0-9a-fA-F]{32,}\b"), "<hex>"),
    (re.compile(r"\b[A-Za-z0-9_\-]{24,}\b"), "<token>"),
    (re.compile(r"\b\d{1,3}(\.\d{1,3}){3}(:\d+)?\b"), "<ip>"),
    (re.compile(r"\b\d{4}-\d\d-\d\dT[\d:.]+Z?\b"), "<time>"),
    (re.compile(r"\b[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}\b"), "<uuid>"),
    (re.compile(r"(?<![A-Za-z_])-?\d+(\.\d+)?(ms|s|µs|ns|m|h|%|B|KB|MB|GB|KiB|MiB|GiB)?\b"), "<n>"),
]
LEVEL = re.compile(r"\b(level|lvl)[=:]\s*\"?(warn|warning|error|err|fatal|crit)", re.I)
JSONLEVELS = {"warn", "warning", "error", "err", "fatal", "critical", "crit"}


def template(msg):
    msg = msg.strip()
    for rx, rep in SUBS:
        msg = rx.sub(rep, msg)
    return re.sub(r"\s+", " ", msg)[:240]


def parse(line):
    line = line.strip()
    if not line:
        return None
    if line.startswith("{"):
        try:
            j = json.loads(line)
            lvl = str(j.get("level") or j.get("lvl") or j.get("severity") or "").lower()
            if lvl not in JSONLEVELS:
                return None
            msg = j.get("msg") or j.get("message") or j.get("event") or ""
            extra = j.get("error") or j.get("err") or ""
            if isinstance(extra, (dict, list)):
                extra = json.dumps(extra)[:120]
            return ("warn" if lvl.startswith("warn") else "error"), f"{msg} | {extra}" if extra else str(msg)
        except Exception:
            pass
    m = LEVEL.search(line)
    if not m:
        if re.search(r"\b(ERROR|ERRO|WARN|FATAL)\b", line):
            lvl = "warn" if "WARN" in line else "error"
            return lvl, re.sub(r"^.*?\b(ERROR|ERRO|WARN|FATAL)\b\s*", "", line)
        return None
    lvl = m.group(2).lower()
    msg = re.search(r"\bmsg=\"([^\"]*)\"|\bmsg=(\S+)", line)
    text = (msg.group(1) or msg.group(2)) if msg else line[m.end():]
    err = re.search(r"\berr(?:or)?=\"([^\"]*)\"", line)
    if err:
        text += " | " + err.group(1)
    return ("warn" if lvl.startswith("warn") else "error"), text


def collect(source, argv):
    try:
        out = subprocess.run(argv, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, timeout=600).stdout
    except Exception as e:
        return {}, str(e)
    agg = collections.OrderedDict()
    for line in out.splitlines():
        r = parse(line)
        if not r:
            continue
        key = (source, r[0], template(r[1]))
        agg[key] = agg.get(key, 0) + 1
    return agg, None


def main():
    agg = {}
    errors = {}
    jobs = [
        ("node-journal", ["journalctl", "-u", "genlayer-node", "--since", SINCE, "-o", "cat", "--no-pager"]),
        ("webdriver", ["docker", "logs", "--since", "336h", "genlayer-node-webdriver"]),
        ("alloy", ["docker", "logs", "--since", "336h", "genlayer-node-alloy"]),
    ]
    for src, argv in jobs:
        a, err = collect(src, argv)
        if err:
            errors[src] = err
        agg.update(a)
    rows = [{"source": s, "level": l, "template": t, "count": c} for (s, l, t), c in agg.items()]
    rows.sort(key=lambda r: -r["count"])
    print(json.dumps({"since": SINCE, "rows": rows, "errors": errors}, indent=1))


if __name__ == "__main__":
    main()
