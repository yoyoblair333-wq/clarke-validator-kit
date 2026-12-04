"""Write MANIFEST.json: SHA-256, size, producer and inputs of every data, result, patch and contract file.

usage: python3 -I scripts/make_manifest.py [folder]
tests/test_manifest.py and verify.py recompute every hash.
"""
import hashlib
import json
import pathlib
import sys

PIN = "genlayerlabs/genlayer-js@87ddb682946f09e8824774d293e1c12796012ce7 (tag v2.2.0)"
RULES = [  # (path prefix or exact, producer, inputs)
    ("data/logs/01-unit.log", "run_all.sh step 1: CI=true npm test (vitest --typecheck)", [PIN]),
    ("data/results/01-unit.vitest.json", "run_all.sh step 1 (vitest JSON reporter)", [PIN]),
    ("data/logs/02-lint.log", "run_all.sh step 2: npx eslint . --ext .ts (no --fix)", [PIN]),
    ("data/logs/03-smoke.log", "run_all.sh step 3: npm run test:smoke", [PIN]),
    ("data/results/03-smoke.vitest.json", "run_all.sh step 3 (vitest JSON reporter)", [PIN]),
    ("data/logs/04-studionet", "run_all.sh step 4: scripts/studionet_e2e.mjs (console)", [PIN, "contracts/", "studionet"]),
    ("data/studionet/", "scripts/studionet_e2e.mjs + scripts/throttle_fetch.mjs", [PIN, "contracts/", "https://studio.genlayer.com/api"]),
    ("data/studionet-patched/", "scripts/studionet_e2e.mjs --only S02 on the patch-03 build", [PIN, "patches/03-*", "https://studio.genlayer.com/api"]),
    ("data/logs/05-smoke-patched.log", "run_all.sh step 5: test:smoke with patch 01", [PIN, "patches/01-*"]),
    ("data/results/05-smoke-patched.vitest.json", "run_all.sh step 5 (vitest JSON reporter)", [PIN, "patches/01-*"]),
    ("data/logs/06-unit-patched.log", "run_all.sh step 6: npm test with patch 03", [PIN, "patches/03-*"]),
    ("data/results/06-unit-patched.vitest.json", "run_all.sh step 6 (vitest JSON reporter)", [PIN, "patches/03-*"]),
    ("data/logs/07-readme", "scripts/readme_typecheck.py on the pinned README", [PIN, "data/inputs/README.87ddb68.md"]),
    ("data/results/07-readme", "scripts/readme_typecheck.py on the pinned README", [PIN, "data/inputs/README.87ddb68.md"]),
    ("data/logs/07b-", "scripts/readme_typecheck.py, README with only the missing comma fixed", [PIN, "data/inputs/README.comma-fixed.md"]),
    ("data/results/07b-", "scripts/readme_typecheck.py, README with only the missing comma fixed", [PIN, "data/inputs/README.comma-fixed.md"]),
    ("data/results/08-", "scripts/readme_runtime_probe.mjs (offline)", [PIN]),
    ("data/logs/09-", "scripts/readme_typecheck.py on README with patch 04", [PIN, "patches/04-*"]),
    ("data/results/09-", "scripts/readme_typecheck.py on README with patch 04", [PIN, "patches/04-*"]),
    ("data/logs/10-", "run_all.sh step 10: test:smoke, patches 01+02, SMOKE_CHAINS=Studionet, throttled", [PIN, "patches/01-*", "patches/02-*"]),
    ("data/results/10-", "run_all.sh step 10 (vitest JSON reporter)", [PIN, "patches/01-*", "patches/02-*"]),
    ("data/logs/11-", "run_all.sh step 11: scripts/studionet_e2e.mjs --only S02 on the patch-03 build (console)", [PIN, "patches/03-*"]),
    ("data/results/tests.csv", "scripts/build_results.py", ["data/results/*.vitest.json"]),
    ("data/results/studionet_steps.csv", "scripts/build_results.py", ["data/studionet/04-studionet-steps.jsonl"]),
    ("data/results/readme_diagnostics.csv", "scripts/build_results.py", ["data/results/0[79]*readme-typecheck*.json"]),
    ("data/logs/12-", "scripts/build_results.py (console)", ["data/results/", "data/studionet/"]),
    ("data/results/summary.json", "scripts/build_results.py", ["data/results/", "data/studionet/", "data/logs/10-smoke-studionet-requests.jsonl"]),
    ("data/inputs/repo-refs-and-toolchain.txt", "git log/merge-base on the clone, npm view dist-tags, tool --version", [PIN]),
    ("data/inputs/README.87ddb68.md", "copy of README.md at the pin", [PIN]),
    ("data/inputs/README.comma-fixed.md", "README.md at the pin with one comma added (line 79)", [PIN]),
    ("patches/", "hand-written against the pin; applied in run_all.sh", [PIN]),
    ("contracts/storage_fixture_py_test.py", "verbatim copy of genlayer-py tests/e2e/contracts/storage.py",
     ["genlayerlabs/genlayer-py@38dc2bec7d739f546f25a9b9d31959dc5c61b435"]),
    ("contracts/", "hand-written (current GenVM API)", ["runner pin from research/replicate-genlayer-py"]),
]


def rule_for(rel):
    for prefix, prod, inputs in RULES:
        if rel == prefix or rel.startswith(prefix):
            return prod, inputs
    return None, None


def build(root):
    root = pathlib.Path(root)
    files, unmapped = [], []
    for sub in ("data", "patches", "contracts"):
        for p in sorted((root / sub).rglob("*")):
            if not p.is_file():
                continue
            rel = p.relative_to(root).as_posix()
            prod, inputs = rule_for(rel)
            if prod is None:
                unmapped.append(rel)
                continue
            files.append({"path": rel, "sha256": hashlib.sha256(p.read_bytes()).hexdigest(), "bytes": p.stat().st_size,
                          "producer": prod, "inputs": inputs})
    if unmapped:
        raise SystemExit(f"no producer rule for: {unmapped}")
    return {"pinned_source": PIN, "network": "studionet (https://studio.genlayer.com/api, chain 61999)",
            "files": files}


if __name__ == "__main__":
    root = pathlib.Path(sys.argv[1]) if len(sys.argv) > 1 else pathlib.Path(__file__).resolve().parent.parent
    m = build(root)
    (root / "MANIFEST.json").write_text(json.dumps(m, indent=1) + "\n")
    print(f"MANIFEST.json: {len(m['files'])} files")
