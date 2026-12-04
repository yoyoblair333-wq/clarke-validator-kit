#!/usr/bin/env python3
"""Run each integration's OWN test suite twice, unchanged: once on its own code (baseline) and once
with the patched library, source and built contract dropped in (a temporary copy of the
integration folder; nothing in integrations/ is touched). Writes results/raw/original_suites.json.

    python attacks/run_original_suites.py
"""
import json
import pathlib
import re
import shutil
import subprocess
import sys
import tempfile

ROOT = pathlib.Path(__file__).resolve().parents[1]
KIT = ROOT.parents[2]
P = ROOT / "patched"
SWAP = {
    "glgov": {"glgov.py": "src/glgov.py", "src/indexed_clauses.py": "src/src_indexed_clauses.py",
              "contracts/indexed_clauses.py": "glgov_indexed_clauses.py"},
    "glrwa": {"glrwa.py": "src/glrwa.py", "src/reserve_covenant.py": "src/src_reserve_covenant.py",
              "contracts/reserve_covenant.py": "glrwa_reserve_covenant.py"},
    "glsports": {"glsports.py": "src/glsports.py", "src/fan_pool.py": "src/src_fan_pool.py",
                 "contracts/fan_pool.py": "glsports_fan_pool.py"},
    "glevidence": {"glevidence.py": "src/glevidence.py", "src/evidence_court.py": "src/src_evidence_court.py",
                   "contracts/evidence_court.py": "glevidence_evidence_court.py"},
}


# Upstream tests whose expectation the fixes change ON PURPOSE (each is the finding itself):
EXPECTED_CHANGES = {
    "glrwa": {
        "tests/test_glrwa.py::TestHashnote::test_round_far_off_its_price_is_unknown":
            "F-R1: a round whose balance is far off supply x price is now an agreed fact flagged consistent=False "
            "(the covenant then reads 'inconsistent', never 'ok') instead of {} (which left the last 'ok' in place)",
        "tests/test_glrwa.py::TestSuperstate::test_aum_that_does_not_match_shares_times_nav_is_unknown":
            "F-R1: same for a Superstate row whose AUM does not match shares x NAV",
    },
}


def run(folder: pathlib.Path) -> dict:
    r = subprocess.run([sys.executable, "-m", "pytest", "-o", "addopts=", "-p", "no:cacheprovider", "-rf"],
                       cwd=folder, capture_output=True, text=True, timeout=1800)
    lines = [x for x in r.stdout.strip().splitlines() if re.match(r"^=+ .*(passed|failed).* =+$", x)]
    tail = re.sub(r" in [0-9.]+s.*", "", lines[-1].strip("= ")) if lines else ""
    counts = {k: int(v) for v, k in re.findall(r"(\d+) (passed|failed|errors?|skipped)", tail)}
    failed = sorted(set(re.findall(r"^FAILED (\S+)", r.stdout, re.M)))
    return {"summary_line": tail, "passed": counts.get("passed", 0), "failed": counts.get("failed", 0),
            "errors": counts.get("error", 0) + counts.get("errors", 0), "failed_tests": failed}


def main():
    out = {}
    for name, swap in SWAP.items():
        src = KIT / "integrations" / name
        with tempfile.TemporaryDirectory() as td:
            base = pathlib.Path(td) / "base" / name
            pat = pathlib.Path(td) / "patched" / name
            ign = shutil.ignore_patterns("__pycache__", ".pytest_cache")
            shutil.copytree(src, base, ignore=ign)
            shutil.copytree(src, pat, ignore=ign)
            for dst, mine in swap.items():
                shutil.copyfile(P / mine, pat / dst)
            out[name] = {"original_code": run(base), "patched_code": run(pat),
                         "expected_changes": EXPECTED_CHANGES.get(name, {})}
            out[name]["unexpected_failures"] = sorted(set(out[name]["patched_code"]["failed_tests"])
                                                      - set(out[name]["expected_changes"]))
            print(name, out[name]["original_code"]["summary_line"], "|", out[name]["patched_code"]["summary_line"],
                  out[name]["patched_code"]["failed_tests"], flush=True)
    (ROOT / "results" / "raw").mkdir(parents=True, exist_ok=True)
    (ROOT / "results" / "raw" / "original_suites.json").write_text(json.dumps(out, indent=1, sort_keys=True) + "\n")


if __name__ == "__main__":
    main()
