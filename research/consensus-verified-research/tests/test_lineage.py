"""Evidence lineage and key hygiene: recompute every hash in MANIFEST.json; scan for leaked keys."""
import hashlib
import json
import os

import pytest

import cvr

HERE = cvr.HERE
MAN = os.path.join(HERE, "MANIFEST.json")


def sha(p):
    return hashlib.sha256(open(p, "rb").read()).hexdigest()


@pytest.mark.skipif(not os.path.exists(MAN), reason="MANIFEST.json not built yet")
class TestManifestJson:
    def test_every_output_hash_and_size(self):
        m = json.load(open(MAN))
        assert m["files"]
        for e in m["files"]:
            p = os.path.join(HERE, e["path"])
            assert sha(p) == e["sha256"] and os.path.getsize(p) == e["size"], e["path"]
            assert e["produced_by"] and e["produced_by"] != "unknown", e["path"]

    def test_every_input_hash(self):
        for e in json.load(open(MAN))["files"]:
            for i in e["inputs"]:
                if i["sha256"] is None:
                    continue
                p = os.path.join(cvr.KIT, i["path"][4:]) if i["path"].startswith("kit/") else os.path.join(HERE, i["path"])
                assert sha(p) == i["sha256"], (e["path"], i["path"])

    def test_every_data_file_is_listed(self):
        listed = {e["path"] for e in json.load(open(MAN))["files"]}
        for root, _, names in os.walk(cvr.DATA):
            for n in names:
                assert os.path.relpath(os.path.join(root, n), HERE) in listed


class TestLeaks:
    def test_folder_is_clean(self):
        assert cvr.leak_scan() == []

    def test_a_planted_key_is_found(self, tmp_path):
        key = "ab" * 32
        (tmp_path / "keys.json").write_text(json.dumps({"cvr": "0x" + key}))
        (tmp_path / "f").mkdir()
        (tmp_path / "f" / "ok.txt").write_text("nothing here " + "cd" * 32)
        (tmp_path / "f" / "bad.log").write_text("sent with " + key.upper())
        (tmp_path / "f" / "bad2.py").write_text('PRIVATE_KEY = "0x' + "ef" * 32 + '"')
        assert sorted(cvr.leak_scan(str(tmp_path / "f"), str(tmp_path / "keys.json"))) == ["bad.log", "bad2.py"]

    def test_tx_hashes_are_not_flagged(self, tmp_path):
        (tmp_path / "keys.json").write_text("{}")
        (tmp_path / "f").mkdir()
        (tmp_path / "f" / "run.json").write_text('{"tx": "0x' + "12" * 32 + '"}')
        assert cvr.leak_scan(str(tmp_path / "f"), str(tmp_path / "keys.json")) == []
