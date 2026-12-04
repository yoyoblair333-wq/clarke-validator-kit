"""The CI entry point and the evidence manifest."""
import json
import os

from glmorph import ci, manifest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

TOY = '''
from genlayer import *
import re


def canon(text):
    return " ".join(text.split())


def notice_days(text):
    m = re.search(r"(\\d+) days", text)
    return int(m.group(1)) if m else -1


class Toy(gl.Contract):
    pass
'''


def seeds_file(tmp_path):
    p = tmp_path / "seeds.json"
    p.write_text(json.dumps([{"id": "t1", "text": "Either party may terminate on 30 days notice. Fees are due monthly.",
                              "ctx": {}}]))
    return str(p)


def test_ci_flags_code_that_needs_digits(tmp_path, capsys):
    c = tmp_path / "toy.py"
    c.write_text(TOY)
    rc = ci.main(["--contract", str(c), "--seeds", seeds_file(tmp_path), "--canon", "canon", "--decide", "notice_days"])
    out = capsys.readouterr().out
    assert rc == 1 and "CODE FLIP  seed t1  relation spell_numbers" in out
    assert ci.main(["--contract", str(c), "--seeds", seeds_file(tmp_path), "--canon", "canon", "--decide",
                    "notice_days", "--max-code-flips", "1"]) == 0


def test_ci_on_a_real_kit_contract(tmp_path):
    r = ci.check(os.path.join(ROOT, "subjects", "jury_judge.py"),
                 json.load(open(os.path.join(ROOT, "seeds", "seeds.json")))["subjects"]["jury_judge"],
                 "need", (20, 4000, "text"))
    assert r["collapsed"] == 4 and "whitespace" not in r["needs_live_test"] and not r["broken_relations"]


def test_manifest_hashes_recompute():
    path = os.path.join(ROOT, "MANIFEST.json")
    if not os.path.exists(path):
        manifest.main()
    m = json.load(open(path))
    assert m["files"], "manifest is empty"
    for name, entry in m["files"].items():
        if name.startswith("code:") or name in ("README.md",):
            continue
        p = manifest.path_of(name)
        got = manifest.dir_sha(p)[0] if name.endswith("/") else manifest.file_sha(p)
        assert got == entry["sha256"], name
        for inp, h in entry.get("inputs", {}).items():
            assert manifest.any_sha(inp) == h, (name, inp)
        for f, h in entry.get("per_file", {}).items():
            assert manifest.file_sha(os.path.join(p, f)) == h, f
