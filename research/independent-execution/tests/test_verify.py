import os
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def test_verify_passes():
    r = subprocess.run([sys.executable, os.path.join(ROOT, "verify.py")], capture_output=True, text=True)
    assert r.returncode == 0 and "PASS" in r.stdout, r.stdout[-2000:]


def test_verify_shares_no_code():
    src = open(os.path.join(ROOT, "verify.py")).read()
    assert "import iex" not in src and "from iex" not in src and "genlayer" not in src.split('"""', 2)[2]
