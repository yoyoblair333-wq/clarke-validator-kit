#!/usr/bin/env python3
"""Tell which of the pack's node metrics your node really exports.

Read-only. Feed it the node's metrics page:

    curl -s http://127.0.0.1:9153/metrics | python3 scripts/check_metric_names.py

It prints each GenLayer metric name the pack uses as FOUND or MISSING, and which
alerts depend on a missing one. Exit code 0 when all are found, 1 otherwise.
Only metric NAMES are read; the page holds no keys. Standard library only.
"""
import json
import os
import re
import sys

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def names_in_exposition(text):
    """Metric names on a Prometheus text page (histogram suffixes folded away)."""
    found = set()
    for line in text.splitlines():
        m = re.match(r"^([a-zA-Z_:][a-zA-Z0-9_:]*)(\{|\s)", line)
        if m:
            found.add(m.group(1))
    return found


def alerts_by_metric(rules_text, wanted):
    """{metric: [alert names]} using a plain text scan of the rules file."""
    out, alert = {}, None
    for line in rules_text.splitlines():
        m = re.match(r"^\s*- alert:\s*(\S+)", line)
        if m:
            alert = m.group(1)
        m = re.match(r"^\s*expr:\s*(.+)$", line)
        if m and alert:
            for name in wanted:
                if re.search(r"\b%s\b" % re.escape(name), m.group(1)):
                    out.setdefault(name, []).append(alert)
    return out


def check(metrics_text, registry, rules_text):
    wanted = sorted(n for n in registry["metrics"] if n.startswith("genlayer_"))
    present = names_in_exposition(metrics_text)
    users = alerts_by_metric(rules_text, wanted)
    rows = [(n, n in present, users.get(n, [])) for n in wanted]
    return rows


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    text = open(argv[0]).read() if argv else sys.stdin.read()
    registry = json.load(open(os.path.join(HERE, "metrics.json")))
    rules = open(os.path.join(HERE, "prometheus/rules/genlayer-node.rules.yml")).read()
    rows = check(text, registry, rules)
    if not names_in_exposition(text):
        print("No metrics found in the input. Is the node running, and is this its /metrics page?")
        return 2
    missing = 0
    for name, ok, alerts in rows:
        note = ("  (alerts: %s)" % ", ".join(alerts)) if alerts and not ok else ""
        print("%-8s %s%s" % ("FOUND" if ok else "MISSING", name, note))
        missing += 0 if ok else 1
    print("\n%d of %d GenLayer metric names used by this pack were found." % (len(rows) - missing, len(rows)))
    if missing:
        print("Alerts and panels that use a MISSING name will stay empty on this node version.")
    return 1 if missing else 0


if __name__ == "__main__":
    sys.exit(main())
