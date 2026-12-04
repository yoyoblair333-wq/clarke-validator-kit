"""Lineage and hygiene: generated files are current, reused code is unchanged, the registry matches
the reference and the EIP text, every pinned source and manifest hash holds, no key leaks."""
import hashlib
import json
import re
import subprocess
import sys

import pytest

from conftest import KIT, ROOT


def run(*args):
    return subprocess.run([sys.executable, *args], cwd=ROOT, capture_output=True, text=True)


def test_cases_and_requests_are_current():
    assert run("scripts/make_cases.py", "--check").returncode == 0


def test_reused_code_is_inlined_unchanged():
    c = (ROOT / "contracts" / "erc8004_validator.py").read_text()
    assert (ROOT.parent / "glshield" / "glshield.py").read_text().strip() in c
    assert (KIT / "research" / "comparator-greyboxing" / "cmpguard.py").read_text().strip() in c
    assert (ROOT / "src" / "ercval.py").read_text().strip() in c
    assert c.startswith('# { "Depends": "py-genlayer:')


def test_pinned_sources_have_their_hashes():
    m = json.loads((ROOT / "data" / "sources" / "SOURCES.json").read_text())
    for name, f in m["files"].items():
        assert hashlib.sha256((ROOT / "data" / "sources" / name).read_bytes()).hexdigest() == f["sha256"], name


def sigs(text):
    fn = re.findall(r"function\s+(\w+)\s*\(([^)]*)\)\s*(?:external|public)", text, re.S)
    ev = re.findall(r"event\s+(\w+)\s*\(([^)]*)\)", text, re.S)
    norm = lambda args: ",".join(a.split()[0] for a in args.replace("\n", " ").split(",") if a.strip())
    return {n + "(" + norm(a) + ")" for n, a in fn}, {n + "(" + norm(a) + ")" for n, a in ev}


def test_local_registry_has_the_reference_and_eip_interface():
    ref_f, ref_e = sigs((ROOT / "data" / "sources" / "ValidationRegistryUpgradeable.sol").read_text())
    loc_f, loc_e = sigs((ROOT / "evm" / "src" / "ValidationRegistry.sol").read_text())
    want = {"validationRequest(address,uint256,string,bytes32)",
            "validationResponse(bytes32,uint8,string,bytes32,string)",
            "getValidationStatus(bytes32)", "getSummary(uint256,address[],string)",
            "getAgentValidations(uint256)", "getValidatorRequests(address)", "getIdentityRegistry()"}
    assert want <= ref_f and want <= loc_f
    assert ref_e == loc_e
    eip = (ROOT / "data" / "sources" / "erc-8004.md").read_text()
    eip_f, eip_e = sigs(eip)
    assert want <= eip_f and loc_e <= eip_e and len(loc_e) == 2
    for msg in ('"unknown"', '"not validator"', '"resp>100"', '"exists"', '"Not authorized"', '"bad validator"'):
        assert msg in (ROOT / "evm" / "src" / "ValidationRegistry.sol").read_text()


def test_manifest_hashes_hold():
    m = json.loads((ROOT / "MANIFEST.json").read_text())
    for f in m["files"]:
        p = ROOT / f["path"]
        assert p.exists() and hashlib.sha256(p.read_bytes()).hexdigest() == f["sha256"], f["path"]
        for i in f["inputs"]:
            assert hashlib.sha256((ROOT / i["path"]).resolve().read_bytes()).hexdigest() == i["sha256"], i["path"]
    assert run("tools/manifest.py", "--check").returncode == 0


def test_no_key_leaks():
    r = run("tools/leak_scan.py")
    assert r.returncode == 0, r.stdout


def test_live_ledger_never_names_a_key():
    led = (ROOT / "docs" / "live" / "ledger.json")
    if not led.exists():
        pytest.skip("no live run yet")
    assert not re.search(r"(?i)private|secret", led.read_text())


def test_independent_verifier_passes():
    if not (ROOT / "docs" / "live" / "ledger.json").exists():
        pytest.skip("no live run yet")
    r = run("verify.py")
    assert r.returncode == 0, r.stdout[-2000:]
