"""The deployed contract is exactly build.py's output, follows the GenVM header convention, and lints."""
import os
import re
import shutil
import subprocess
import sys

import pytest

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, HERE)
import build  # noqa: E402

CONTRACT = os.path.join(HERE, "contracts", "pq_key_registry.py")


def test_contract_is_build_output():
    assert open(CONTRACT, encoding="utf-8").read() == build.build()


def test_vendored_blocks_verbatim():
    text = open(CONTRACT, encoding="utf-8").read()
    for mod in build.MODULES:
        assert build.block(mod) in text, mod


def test_genvm_header():
    first = open(CONTRACT, encoding="utf-8").readline().strip()
    assert re.fullmatch(r'# \{ "Depends": "py-genlayer:[0-9a-z]{52}" \}', first)


def test_contract_has_no_float_or_randomness():
    text = open(CONTRACT, encoding="utf-8").read()
    assert "import random" not in text and "float(" not in text and "time.time" not in text


@pytest.mark.skipif(shutil.which("genvm-lint") is None, reason="genvm-lint not installed")
def test_genvm_lint():
    r = subprocess.run(["genvm-lint", "check", CONTRACT], capture_output=True, text=True)
    assert r.returncode == 0, r.stdout + r.stderr
    assert "Lint passed" in r.stdout and "Validation passed" in r.stdout
