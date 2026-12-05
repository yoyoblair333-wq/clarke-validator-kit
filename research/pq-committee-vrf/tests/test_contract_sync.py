"""The deployed contract carries the tested core byte for byte, passes genvm-lint, and equals the deployed source."""
import hashlib
import json
import os
import shutil
import subprocess

import pytest

from conftest import CONTRACT, ROOT

MARK0, MARK1 = "# --- BEGIN PQVRF CORE", "# --- END PQVRF CORE ---"


def block(s):
    return s[s.index(MARK0):s.index(MARK1) + len(MARK1)]


def test_core_block_identical():
    core = open(os.path.join(ROOT, "pqvrf", "core.py")).read()
    con = open(CONTRACT).read()
    assert block(core) == block(con)


def test_contract_built_from_template():
    tpl = open(os.path.join(ROOT, "scripts", "contract_template.py")).read()
    core = open(os.path.join(ROOT, "pqvrf", "core.py")).read()
    assert tpl.replace("@@CORE@@", block(core)) == open(CONTRACT).read()


def test_deployed_source_hash():
    p = os.path.join(ROOT, "data", "live", "deployment.json")
    if not os.path.exists(p):
        pytest.skip("no live run yet")
    assert hashlib.sha256(open(CONTRACT, "rb").read()).hexdigest() == json.load(open(p))["source_sha256"]


@pytest.mark.skipif(shutil.which("genvm-lint") is None, reason="genvm-lint not installed")
def test_genvm_lint():
    r = subprocess.run(["genvm-lint", "check", CONTRACT], capture_output=True, text=True)
    assert r.returncode == 0, r.stdout + r.stderr
    assert "Lint passed" in r.stdout and "Validation passed" in r.stdout
