"""No private key in this folder. Checks every file against the real keys (when the key file
exists on this machine) and against generic secret patterns. Never prints a key."""
import gzip
import json
import os
import re

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
KEYS = os.environ.get("GLKIT_KEYS") or os.path.expanduser("~/.config/glkit/keys.json")
SKIP_DIRS = {"__pycache__", ".pytest_cache"}
GENERIC = re.compile(r"(?i)(private[_ -]?key|secret|api[_-]?key|mnemonic)\s*[\"']?\s*[:=]\s*[\"']?(0x)?[0-9a-f]{64}")


def _texts():
    for d, dirs, files in os.walk(ROOT):
        dirs[:] = [x for x in dirs if x not in SKIP_DIRS]
        for f in files:
            p = os.path.join(d, f)
            if f.endswith(".gz"):
                yield p, gzip.open(p, "rt", encoding="utf-8", errors="replace").read()
            else:
                yield p, open(p, "rb").read().decode("utf-8", "replace")


def _secrets():
    if not os.path.exists(KEYS):
        return []
    out = []
    for v in json.load(open(KEYS)).values():
        s = str(v).lower()
        out += [s, s[2:] if s.startswith("0x") else s]
    return [s for s in out if len(s) >= 64]


def test_no_real_key_in_any_file():
    secrets = _secrets()
    bad = [p for p, t in _texts() if any(s in t.lower() for s in secrets)]
    assert not bad, "key material found in %d file(s)" % len(bad)


def test_no_generic_secret_assignment():
    bad = [p for p, t in _texts() if GENERIC.search(t)]
    assert not bad, bad


def test_private_notes_are_git_ignored():
    assert "PRIVATE-NOTES.md" in open(os.path.join(ROOT, ".gitignore")).read().split()
