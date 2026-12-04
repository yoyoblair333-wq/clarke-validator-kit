"""Leak scan finds planted keys, ignores transaction hashes, and the folder itself is clean."""
import json

import leak_scan
from conftest import ROOT

FAKE = "1f" * 32  # not a real key; never used on any network


def test_flags_known_key_with_and_without_prefix(tmp_path):
    (tmp_path / "a.log").write_text(f"line\nkey=0x{FAKE}\n")
    (tmp_path / "b.json").write_text(json.dumps({"k": FAKE.upper()}))
    hits = leak_scan.scan(tmp_path, {FAKE})
    assert {(h[0].split("/")[-1], h[1]) for h in hits} == {("a.log", 2), ("b.json", 1)}


def test_tx_hash_shape_alone_is_not_flagged(tmp_path):
    (tmp_path / "tx.json").write_text('{"hash": "0x' + "ab" * 32 + '"}')
    assert leak_scan.scan(tmp_path, {FAKE}) == []


def test_generic_private_key_assignment_flagged(tmp_path):
    (tmp_path / "c.ts").write_text('const privateKey = "0x' + "cd" * 32 + '";\n')
    assert len(leak_scan.scan(tmp_path, set())) == 1


def test_known_keys_reader_normalises(tmp_path):
    p = tmp_path / "keys.json"
    p.write_text(json.dumps({"r1": FAKE, "r2": "0x" + "AA" * 32, "note": "x"}))
    assert leak_scan.known_keys(str(p)) == {FAKE, "aa" * 32}


def test_this_folder_has_no_leaks():
    assert leak_scan.scan(ROOT) == []
