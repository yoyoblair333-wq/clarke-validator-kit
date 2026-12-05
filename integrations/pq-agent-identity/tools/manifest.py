#!/usr/bin/env python3
"""MANIFEST.json: SHA-256 of every file in this folder (raw data, derived data, code), plus lineage.
    python3 tools/manifest.py           write
    python3 tools/manifest.py --check   fail if any file differs from the manifest"""
import hashlib
import json
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parents[1]
SKIP = {"__pycache__", ".pytest_cache"}
LINEAGE = {
    "raw (from studionet, never edited)": ["data/live/ledger.json", "data/live/plan.json", "data/outputs/genlayer/*.json"],
    "frozen before the run": ["data/scenario.json  (sha256 in ledger.hand_labels_sha256)"],
    "derived": {"data/erc8004/records.json": "adapter/erc8004_adapter.py <- reads.json",
                "data/replay_offline.json": "scripts/replay_offline.py <- ledger, plan, reads",
                "data/summary.json": "scripts/evaluate.py <- scenario, ledger, reads, plan, records, replay_offline",
                "data/verify_report.json": "verify.py <- all of the above (independent code)"},
    "inlined into contracts/pq_agent_registry.py by build.py": [
        "../glshield/glshield.py", "../../research/comparator-greyboxing/cmpguard.py",
        "../../research/pq-key-registry/pqreg/lms.py (verify block)", "../../research/pq-key-registry/pqreg/secp.py",
        "src/pqagent_core.py"],
}


def files():
    out = {}
    for p in sorted(ROOT.rglob("*")):
        rel = p.relative_to(ROOT)
        if p.is_file() and not set(rel.parts) & SKIP and str(rel) != "MANIFEST.json":
            out[str(rel)] = hashlib.sha256(p.read_bytes()).hexdigest()
    return out


def external():
    kit = ROOT.parent.parent
    return {str(p.relative_to(kit)): hashlib.sha256(p.read_bytes()).hexdigest() for p in (
        kit / "integrations/glshield/glshield.py", kit / "research/comparator-greyboxing/cmpguard.py",
        kit / "research/pq-key-registry/pqreg/lms.py", kit / "research/pq-key-registry/pqreg/secp.py",
        kit / "research/pq-key-registry/pqreg/keys.py", kit / "research/pq-key-registry/pqreg/state.py",
        kit / "integrations/erc8004-validator/relayer/abienc.py")}


def doc():
    return {"schema": "pq-agent-identity.manifest/1", "lineage": LINEAGE, "external_inputs_sha256": external(), "files_sha256": files()}


if __name__ == "__main__":
    path = ROOT / "MANIFEST.json"
    if "--check" in sys.argv:
        old = json.loads(path.read_text())
        new = doc()
        bad = [k for k in set(old["files_sha256"]) | set(new["files_sha256"]) if old["files_sha256"].get(k) != new["files_sha256"].get(k)]
        bad += ["external:" + k for k in new["external_inputs_sha256"] if old["external_inputs_sha256"].get(k) != new["external_inputs_sha256"][k]]
        for b in sorted(bad):
            print("differs:", b)
        sys.exit(1 if bad else 0)
    path.write_text(json.dumps(doc(), indent=1, sort_keys=True) + "\n")
    print("wrote MANIFEST.json,", len(files()), "files")
