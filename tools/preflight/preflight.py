#!/usr/bin/env python3
"""preflight: will validators agree on your Intelligent Contract's nondeterministic logic?

    preflight.py lint CONTRACT.py [--function NAME] [--json] [--fail-on high]
    preflight.py run SPEC.json [--out DIR] [--runs N] [--lanes K] [--rpm R] [--dry-run]
    preflight.py report SPEC.json --out DIR [--collect]
    preflight.py harness FILE.py:FUNCTION
    preflight.py replay-benchmark [--out DIR]

`lint` is offline (no network, nothing executed). `run` deploys to GenLayer studionet, sends
each input N times, waits for the transactions to finalize and writes REPORT.md, report.json
and chart.svg. `report` re-renders from saved data. `harness` prints the throw-away contract
that wraps a single function. `replay-benchmark` runs the verdict engine over the 408 shipped
transactions of research/equivalence-benchmark.

The rule base and every number quoted in findings come from research/equivalence-benchmark.
"""
import argparse
import collections
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

from preflight_core import analyze, harness, lint, receipts, report, runner  # noqa: E402

VERSION = "1.0.0"
BENCH_DIR = os.path.normpath(os.path.join(HERE, "..", "..", "research", "equivalence-benchmark"))
SDK_NAME = {"strict": "strict_eq", "strict_canonical": "strict_eq", "custom": "run_nondet",
            "comparative": "prompt_comparative", "noncomparative": "prompt_non_comparative"}
FAIL_LEVELS = {"high": ("high",), "medium": ("high", "medium"),
               "low": ("high", "medium", "low"), "never": ()}


def print_findings(findings, path):
    if not findings:
        print("%s: no risky equivalence pattern found." % path)
        return
    print("%s: %d finding(s)\n" % (path, len(findings)))
    for f in findings:
        print("  %s  %-6s line %d, %s() via %s" % (f.rule, f.severity.upper(), f.line, f.method,
                                                   f.principle))
        print("      %s" % f.title)
        print("      Why: %s." % f.why)
        if f.evidence:
            print("      Evidence: %s" % f.evidence)
        print("      Fix: %s\n" % f.fix)


def cmd_lint(a):
    src = open(a.file).read()
    findings = lint.lint_source(src, function=a.function)
    if a.json:
        print(json.dumps([f.as_dict() for f in findings], indent=1))
    else:
        print_findings(findings, a.file)
    return 1 if any(f.severity in FAIL_LEVELS[a.fail_on] for f in findings) else 0


def _load(a):
    return runner.load_spec(a.spec, {"runs": getattr(a, "runs", None)})


def cmd_run(a):
    spec = _load(a)
    out = a.out or os.path.join("preflight-runs", spec["name"])
    jobs = runner.plan(spec, a.limit)
    _, lint_src, _ = runner.contract_source(spec)
    findings = runner.lint_findings(spec, lint_src)
    print("preflight %s: %d input(s), %d transaction(s) + 1 deployment on studionet "
          "(%d run(s) per input unless a case sets its own), at most %d requests/min"
          % (spec["name"], len(spec["cases"]), len(jobs), spec["runs"], a.rpm))
    print_findings(findings, spec.get("contract") or spec["function"])
    if a.dry_run:
        return 0
    run = runner.Run(spec, out, rpm=a.rpm, lanes=a.lanes)
    run.send_all(limit=a.limit)
    print("waiting for finality …")
    run.collect()
    meta, cases, _ = runner.build_report(spec, out)
    print()
    print(report.overall_line(cases))
    for c in cases:
        print("  %s %-28s %s" % (report.SYMBOL[c["verdict"]], c["case"][:28], c["explanation"]))
    print("\nReport: %s  (%d requests sent, %d back-offs)" % (
        os.path.join(out, "REPORT.md"), run.pacer.requests, run.pacer.backoffs))
    return 0


def cmd_report(a):
    spec = _load(a)
    if a.collect:
        runner.Run(spec, a.out, rpm=a.rpm).collect()
    _, cases, _ = runner.build_report(spec, a.out)
    print(report.overall_line(cases))
    print("Report: %s" % os.path.join(a.out, "REPORT.md"))
    return 0


def cmd_harness(a):
    file_, _, fn = a.target.rpartition(":")
    try:
        print(harness.build(open(file_).read(), fn), end="")
    except harness.HarnessError as e:
        print("preflight harness: %s" % e, file=sys.stderr)
        return 2
    return 0


def replay_cases(bench_dir=BENCH_DIR):
    """The benchmark's 17 cells as preflight cases, from its shipped data only."""
    rows = [json.loads(x) for x in open(os.path.join(bench_dir, "data", "metrics.jsonl"))]
    groups = collections.OrderedDict()
    for r in sorted(rows, key=lambda r: (r["task"], r["principle"])):
        groups.setdefault((r["task"], r["principle"]), []).append(r)
    cases = []
    for (task, principle), rs in groups.items():
        runs = [receipts.tx_metrics(json.load(open(os.path.join(bench_dir, "data", "tx",
                                                                r["tx"] + ".json"))))
                for r in rs]
        cases.append(analyze.summarise_case("%s / %s" % (task, principle), task,
                                            [principle], runs, principles=[SDK_NAME[principle]],
                                            pooled=True))
    return cases


def cmd_replay(a):
    cases = replay_cases(a.bench)
    os.makedirs(a.out, exist_ok=True)
    meta = {"name": "equivalence-benchmark replay", "network": "studionet (shipped data)",
            "source_sha256": "a3c91d1e", "runs": 24,
            "first_sent": "2026-12-04T02:34Z", "last_sent": "2026-12-04T03:57Z",
            "unit": "cells",
            "note": "Replay of the benchmark's shipped transactions (`%s/data/tx/`) through "
                    "preflight's verdict engine; nothing was sent. Each row is one task x "
                    "principle cell of 24 runs, pooled over that task's inputs (1 to 4), so "
                    "\"distinct accepted outputs\" counts across inputs. The six deployments "
                    "are in `data/deployments.json` there." % "research/equivalence-benchmark"}
    with open(os.path.join(a.out, "REPORT.md"), "w") as fh:
        fh.write(report.markdown(meta, cases, []))
    with open(os.path.join(a.out, "chart.svg"), "w") as fh:
        fh.write(report.svg_chart(cases, "Benchmark replay: 17 cells x 24 runs"))
    with open(os.path.join(a.out, "report.json"), "w") as fh:
        json.dump({"meta": meta, "cases": cases}, fh, indent=1, default=str)
    print(report.overall_line(cases, "cells"))
    for c in cases:
        print("  %s %-34s %s" % (report.SYMBOL[c["verdict"]], c["case"], c["verdict"]))
    print("Report: %s" % os.path.join(a.out, "REPORT.md"))
    return 0


def main(argv=None):
    ap = argparse.ArgumentParser(prog="preflight", description=__doc__.split("\n")[0])
    ap.add_argument("--version", action="version", version="preflight " + VERSION)
    sub = ap.add_subparsers(dest="cmd", required=True)

    p = sub.add_parser("lint", help="offline check for risky equivalence patterns")
    p.add_argument("file")
    p.add_argument("--function", help="only principle calls inside this method or function")
    p.add_argument("--json", action="store_true")
    p.add_argument("--fail-on", choices=sorted(FAIL_LEVELS), default="high",
                   help="exit 1 if a finding at this severity or worse exists (default: high)")
    p.set_defaults(fn=cmd_lint)

    p = sub.add_parser("run", help="deploy to studionet, run every input N times, report")
    p.add_argument("spec")
    p.add_argument("--out", help="output folder (default preflight-runs/<name>)")
    p.add_argument("--runs", type=int, help="runs per input (overrides the spec; default 3)")
    p.add_argument("--lanes", type=int, default=2, help="parallel sender accounts (default 2)")
    p.add_argument("--rpm", type=int, default=60, help="max requests per minute (default 60)")
    p.add_argument("--limit", type=int, help="send at most this many transactions")
    p.add_argument("--dry-run", action="store_true", help="show the plan and lint, send nothing")
    p.set_defaults(fn=cmd_run)

    p = sub.add_parser("report", help="re-render a report from a run folder")
    p.add_argument("spec")
    p.add_argument("--out", required=True)
    p.add_argument("--runs", type=int, help="runs per input the run was made with, if overridden")
    p.add_argument("--collect", action="store_true", help="first fetch unfinished transactions")
    p.add_argument("--rpm", type=int, default=60)
    p.set_defaults(fn=cmd_report)

    p = sub.add_parser("harness", help="print the contract that wraps FILE.py:FUNCTION")
    p.add_argument("target")
    p.set_defaults(fn=cmd_harness)

    p = sub.add_parser("replay-benchmark", help="verdicts for the benchmark's 408 transactions")
    p.add_argument("--bench", default=BENCH_DIR)
    p.add_argument("--out", default=os.path.join(HERE, "docs", "benchmark-replay"))
    p.set_defaults(fn=cmd_replay)

    a = ap.parse_args(argv)
    try:
        return a.fn(a)
    except runner.SpecError as e:
        print("preflight: spec error: %s" % e, file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
