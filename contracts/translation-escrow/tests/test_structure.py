"""Stage one: H1 (ten planted structural faults) and the controls NC2, NC3, NC4.

No LLM mock is registered in this file: a model call would raise, and `te.model_calls` counts
every prompt that reached Direct Mode's model lookup."""
import difflib
import json
import os

import pytest

from conftest import DATA, ESCROW, read

import importlib.util
_spec = importlib.util.spec_from_file_location("make_cases", os.path.join(os.path.dirname(DATA), "scripts", "make_cases.py"))
make_cases = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(make_cases)

H1 = [(name, rule) for name, _, _, rule in make_cases.FAULTS]
NAMES = {"S1": "FRONT_MATTER_KEYS", "S2": "CODE_BLOCKS", "S3": "CODE_CONTENT", "S4": "HEADINGS",
         "S5": "TABLES", "S6": "OUTLINE", "S7": "INLINE_CODE", "S8": "URLS", "S9": "NUMBERS", "S10": "TAGS"}


def record(case, **fields):
    out = os.environ.get("TE_RESULTS")
    if out:
        with open(out, "a", encoding="utf-8") as fh:
            fh.write(json.dumps({"case": case, **fields}, sort_keys=True) + "\n")


@pytest.mark.parametrize("name,rule", H1, ids=[n.split("-")[0] for n, _ in H1])
def test_h1_fault_rejected_with_its_reason_and_no_model_call(te, name, rule):
    jid = te.create()
    r = te.submit(jid, read(f"faults/{name}"), name)
    job = te.c.get_job(jid)
    record(name.split("-")[0], expected=rule, status=r["status"], reason=r["reason"], model_calls=te.model_calls)
    assert r["status"] == "REJECTED"
    assert r["reason"].startswith(f"{rule} {NAMES[rule]}:"), r["reason"]
    assert te.model_calls == 0
    assert job["paid"] == 0 and job["refunded"] == ESCROW
    assert te.payments == [(bytes(te.funder), ESCROW)]


@pytest.mark.parametrize("lang", ["es", "ja"])
def test_nc3_faithful_translation_passes_stage_one(te, lang):
    jid = te.create(lang=lang)
    r = te.submit(jid, read(f"faithful/direct-mode.{lang}.md"))
    record(f"NC3-{lang}", status=r["status"], model_calls=te.model_calls)
    assert r["status"] == "SUBMITTED" and te.model_calls == 0 and te.payments == []


def test_nc2_whitespace_only_changes_in_code_pass_stage_one(te):
    jid = te.create()
    text = read("controls/NC2-code-whitespace.es.md")
    assert text != read("faithful/direct-mode.es.md")
    r = te.submit(jid, text)
    record("NC2", status=r["status"], model_calls=te.model_calls)
    assert r["status"] == "SUBMITTED"


def test_nc1_english_copy_passes_stage_one(te):
    jid = te.create()
    r = te.submit(jid, read("controls/NC1-english-copy.es.md"))
    record("NC1-stage-one", status=r["status"])
    assert r["status"] == "SUBMITTED"


@pytest.mark.parametrize("name,base", [(n, l) for n, l, _, _ in make_cases.FAULTS] +
                         [(n, l) for n, l, _, _, _ in make_cases.MEANING])
def test_nc4_each_case_file_is_one_local_edit(name, base):
    folder = "faults" if name.startswith("F") else "meaning"
    a = read(f"faithful/direct-mode.{base}.md").splitlines()
    b = read(f"{folder}/{name}").splitlines()
    hunks = [g for g in difflib.SequenceMatcher(None, a, b).get_opcodes() if g[0] != "equal"]
    if name.startswith("F05"):   # a column is removed from every row of one table: one table, 5 rows
        assert len(hunks) == 1 and hunks[0][2] - hunks[0][1] == 5
    elif name.startswith("F02"):  # one fenced block (7 lines) and the blank line after it
        assert len(hunks) == 1 and hunks[0][0] == "delete" and hunks[0][2] - hunks[0][1] == 8
    else:
        assert len(hunks) == 1 and max(hunks[0][2] - hunks[0][1], hunks[0][4] - hunks[0][3]) <= 2, hunks


def test_case_files_are_what_the_generator_writes():
    assert all(open(os.path.join(DATA, rel), encoding="utf-8").read() == text
               for rel, text in make_cases.outputs().items())


def test_meaning_cases_pass_stage_one(te):
    for name, lang, _, _, _ in make_cases.MEANING:
        jid = te.create(lang=lang)
        assert te.submit(jid, read(f"meaning/{name}"), name)["status"] == "SUBMITTED", name
    assert te.model_calls == 0


# ---- the rules one by one, on small texts (through the public view, as a translator would)

SRC = """---
title: T
---

# Title

Run `make` with 3 workers, see [docs](https://example.org/a) and <https://example.org/b>.

| a | b |
|---|---|
| 1 | 2 |

<Note kind="tip">Keep it.</Note>

```sh
make   -j3
```
"""


@pytest.mark.parametrize("edit,rule", [
    (("title: T", "titulo: T"), "S1"),
    (("```sh", "```bash"), "S2"),
    (("make   -j3", "make -j4"), "S3"),
    (("# Title", "## Title"), "S4"),
    (("| 1 | 2 |", "| 1 | 2 | x |"), ""),          # a longer body row does not change the header shape
    (("|---|---|\n| 1 | 2 |\n", "|---|---|\n| 1 | 2 |\n| 3 | 4 |\n"), "S5"),
    (("Keep it.</Note>\n", "Keep it.</Note>\nMore.\n\nExtra paragraph.\n"), "S6"),
    (("`make`", "`hacer`"), "S7"),
    (("(https://example.org/a)", "(https://example.org/es/a)"), "S8"),
    (("<https://example.org/b>", "https://example.org/b"), ""),   # autolink and bare URL count the same
    (("3 workers", "three workers"), "S9"),
    (('kind="tip"', 'kind="consejo"'), "S10"),
    (("Run `make` with 3 workers", "Con 3 workers ejecuta `make`"), ""),  # reordering inside a block is allowed
    (("make   -j3", "make -j3   "), ""),
])
def test_rule_unit(te, edit, rule):
    out = te.c.check_structure(SRC, SRC.replace(*edit))
    assert out["rule"] == rule, out
    assert out["ok"] is (rule == "")


def test_full_width_digits_count_as_ascii(te):
    assert te.c.check_structure(SRC, SRC.replace("3 workers", "３ workers"))["ok"] is True


def test_crlf_and_bom_are_ignored(te):
    assert te.c.check_structure(SRC, "﻿" + SRC.replace("\n", "\r\n"))["ok"] is True
