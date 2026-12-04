"""MANIFEST hashes, the independent verifier, and a leak scan."""
import glob
import json
import os
import re
import subprocess
import sys

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
from mlc import manifest  # noqa: E402

MAN = json.load(open(os.path.join(ROOT, "MANIFEST.json")))


@pytest.mark.parametrize("e", MAN["files"], ids=[e["path"] for e in MAN["files"]])
def test_manifest_hash_matches_file(e):
    assert manifest.sha(e["path"]) == e["sha256"]
    for p, h in (e.get("producer_sha256") or {}).items():
        assert manifest.sha(p) == h, p
    for p, h in e["inputs"].items():
        assert (manifest.tx_dir_hash()[0] if p == "data/tx/" else manifest.sha(p)) == h, p


def test_manifest_covers_every_data_and_chart_file():
    listed = {e["path"] for e in MAN["files"]}
    on_disk = {os.path.relpath(p, ROOT) for pat in ("data/*.*", "data/cases/*.json", "data/tx/*.json", "charts/*.png")
               for p in glob.glob(os.path.join(ROOT, pat))}
    assert on_disk - {"data/verify.json"} <= listed | {"data/verify.json"}
    assert MAN["tx_dir"]["sha256"] == manifest.tx_dir_hash()[0]


def test_independent_verifier_passes():
    r = subprocess.run([sys.executable, "-I", os.path.join(ROOT, "verify.py")], capture_output=True, text=True)
    assert r.returncode == 0, r.stdout + r.stderr
    assert json.load(open(os.path.join(ROOT, "data", "verify.json")))["overall"] == "PASS"


def _keys():
    p = os.environ.get("GLKIT_KEYS") or os.path.expanduser("~/.config/glkit/keys.json")
    if not os.path.exists(p):
        return []
    return [str(v).lower().removeprefix("0x") for v in json.load(open(p)).values()]


def test_no_private_key_in_folder():
    keys = _keys()
    hexrun = re.compile(r"(?i)(private[_ ]?key|secret|mnemonic)\s*[:=]\s*['\"]?(0x)?[0-9a-f]{64}")
    for p in glob.glob(os.path.join(ROOT, "**", "*"), recursive=True):
        if os.path.isdir(p) or "__pycache__" in p or p.endswith(".png"):
            continue
        s = open(p, encoding="utf-8", errors="replace").read().lower()
        assert not hexrun.search(s), p
        for k in keys:
            assert k not in s, f"a key from the keys file appears in {os.path.relpath(p, ROOT)}"
