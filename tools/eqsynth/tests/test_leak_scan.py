"""No key material in this folder (checked against the real key file when it exists). Never prints a key."""
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from eqsynth import leakscan  # noqa: E402


def test_no_key_material():
    r = leakscan.scan()
    assert r["result"] == "PASS", {k: len(v) for k, v in r["findings"].items()}


def test_scan_finds_a_planted_key(tmp_path, monkeypatch):
    fake = "ab" * 32
    (tmp_path / "k").mkdir()
    keys = tmp_path / "k" / "keys.json"
    keys.write_text('{"r": "0x%s"}' % fake)
    (tmp_path / "x.txt").write_text("hello " + fake)
    monkeypatch.setattr(leakscan, "KEYS", str(keys))
    (tmp_path / "scan").mkdir()
    (tmp_path / "x.txt").rename(tmp_path / "scan" / "x.txt")
    assert leakscan.scan(str(tmp_path / "scan"))["findings"]["known_key"] == ["x.txt"]


def test_private_notes_are_git_ignored():
    assert "PRIVATE-NOTES.md" in open(os.path.join(ROOT, ".gitignore")).read().split()
