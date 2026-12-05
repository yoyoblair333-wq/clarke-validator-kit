"""Part B (PREREG.md section 7): genvm-lint's AST layer over the studionet sources collected by
research/determinism-replay, cross-tabulated against that study's own static scan.

Sources are untrusted: both scanners only ast.parse them; no source is imported or executed, and the SDK
validate layer (which imports the module) is deliberately NOT run. Only aggregate counts are written.

<venv-with-genvm-linter>/bin/python -I scripts/replay_scan.py /tmp/determinism-raw/sources
"""
import importlib.util
import json
import os
import sys
from collections import Counter

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SCAN = os.path.join(ROOT, "..", "determinism-replay", "scripts", "scan.py")
BUILD_DEP = ("BUILTIN_HASH", "CONCURRENCY", "DEFAULT_REPR", "ENV_PROBE", "OBJECT_ID", "RANDOM", "SET_ORDER")


def main():
    src_dir = sys.argv[1]
    spec = importlib.util.spec_from_file_location("dr_scan", SCAN)
    dr = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(dr)
    from genvm_linter.lint.safety import check_safety
    from genvm_linter.lint.structure import check_structure
    files = sorted(f for f in os.listdir(src_dir) if f.endswith(".py"))
    tot = Counter()
    code_sources = Counter()
    cat_caught = {c: Counter() for c in BUILD_DEP}
    for f in files:
        src = open(os.path.join(src_dir, f), errors="replace").read()
        r = dr.scan_source(src)
        if "parse_error" in r:
            tot["parse_errors"] += 1
            continue
        tot["parsed"] += 1
        cats = {h["rule"] for h in r["hits"]}
        bd = cats & set(BUILD_DEP)
        codes = {w.code for w in check_safety(src)} | {w.code for w in check_structure(src)}
        for c in codes:
            code_sources[c] += 1
        det = codes & {"W001", "W002"}
        if codes:
            tot["lint_any"] += 1
        if any(c.startswith("E") or c == "GL-S03" for c in codes):
            tot["lint_blocking"] += 1
        if bd:
            tot["build_dependent"] += 1
            if det:
                tot["build_dependent_and_W001_or_W002"] += 1
            if codes:
                tot["build_dependent_and_any_finding"] += 1
            for c in bd:
                cat_caught[c]["sources"] += 1
                if det:
                    cat_caught[c]["W001_or_W002"] += 1
        if "WALL_CLOCK" in cats:
            tot["wall_clock"] += 1
            if "W002" in codes:
                tot["wall_clock_and_W002"] += 1
        if det and not bd:
            tot["W001_or_W002_without_build_dependent_construct"] += 1
    out = {"sources_on_disk": len(files), "totals": dict(tot), "sources_per_code": dict(sorted(code_sources.items())),
           "build_dependent_by_category": {k: dict(v) for k, v in cat_caught.items()}}
    os.makedirs(os.path.join(ROOT, "data"), exist_ok=True)
    with open(os.path.join(ROOT, "data", "replay_scan.json"), "w") as fo:
        json.dump(out, fo, indent=1, sort_keys=True)
        fo.write("\n")
    print(json.dumps(out, indent=1))


if __name__ == "__main__":
    main()
