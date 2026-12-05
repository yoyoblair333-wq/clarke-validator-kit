"""The repair module on its own: what it may change, what it must refuse, and that it is pasteable."""
import ast
import json
import os
import random
import sys

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
import schemafix as sf  # noqa: E402

S = {"order": ["accept", "novelty", "reason", "evidence_refs"],
     "fields": {"accept": {"type": "bool"}, "novelty": {"type": "int", "min": 0, "max": 3},
                "reason": {"type": "str", "min": 5, "max": 400},
                "evidence_refs": {"type": "list", "min": 1, "max": 4, "values": ["sub-1", "rec-1"], "must_include": "sub-1"}}}
OBJ = {"accept": True, "novelty": 2, "reason": "Braces {x}, commas, and \"quotes\" inside.", "evidence_refs": ["sub-1", "rec-1"]}
TXT = json.dumps(OBJ)


def rep(raw):
    return sf.sf_repair(raw, S)


def test_stdlib_only_and_no_genlayer_import():
    tree = ast.parse(open(os.path.join(ROOT, "schemafix.py"), encoding="utf-8").read())
    mods = {a.name for n in ast.walk(tree) if isinstance(n, ast.Import) for a in n.names}
    mods |= {n.module for n in ast.walk(tree) if isinstance(n, ast.ImportFrom)}
    assert mods == {"json", "re"}


def test_whole_file_is_one_pasteable_block():
    src = open(os.path.join(ROOT, "schemafix.py"), encoding="utf-8").read()
    assert src.startswith("# --- BEGIN schemafix ---\n") and src.endswith("# --- END schemafix ---\n")


@pytest.mark.parametrize("raw", [TXT, json.dumps(OBJ, indent=2), json.dumps(OBJ, ensure_ascii=True),
                                 json.dumps(dict(reversed(list(OBJ.items())))), "  " + TXT + "\n"])
def test_valid_input_is_returned_byte_identical(raw):
    obj, text, actions = rep(raw)
    assert text is raw and actions == [] and obj == json.loads(raw)


def test_valid_but_wrong_schema_is_still_untouched():
    raw = json.dumps(dict(OBJ, extra=1))
    obj, text, actions = rep(raw)
    assert text == raw and actions == [] and sf.sf_check(obj, S) == ["extra:extra"]


@pytest.mark.parametrize("raw,action", [
    ("```json\n" + TXT + "\n```", "fence"), ("```\n" + TXT + "\n```", "fence"),
    ("Here it is: " + TXT, "prose"), (TXT + " Hope that helps!", "prose"),
    (TXT[:-1] + ",}", "trailing_comma"), (TXT.replace('"rec-1"]', '"rec-1",]'), "trailing_comma"),
    (json.dumps({"verdict": OBJ}), "envelope"), (json.dumps(TXT), "double_encoded"),
    (TXT[:-1] + ', "accept": true}', "duplicate_identical"), ("﻿OK " + TXT, "bom")])
def test_syntax_faults_are_fixed_without_changing_values(raw, action):
    obj, text, actions = rep(raw)
    assert obj == OBJ and action in actions and json.loads(text) == OBJ and not sf.sf_check(obj, S)


def test_key_order_is_restored_only_when_re_emitting():
    raw = "```json\n" + json.dumps(dict(reversed(list(OBJ.items())))) + "\n```"
    obj, text, actions = rep(raw)
    assert list(json.loads(text)) == S["order"] and "key_order" in actions


@pytest.mark.parametrize("raw,code", [
    (TXT + json.dumps(dict(OBJ, accept=False)), "ambiguous:multiple_objects"),
    ("```json\n" + TXT + "\n```\n```json\n" + TXT + "\n```", "ambiguous:multiple_fences"),
    ("Draft " + json.dumps(dict(OBJ, accept=False)) + "\n```json\n" + TXT + "\n```", "ambiguous:multiple_objects"),
    (TXT[:-1] + ', "accept": false}', "ambiguous:duplicate_key"),
    (TXT[:40], "truncated"), (repr(OBJ), "python_literal"), (TXT[:-1] + " // c\n}", "comment"),
    (TXT[:-1] + ', "x": NaN}', "nonstandard_number:NaN"), ("no json here", "no_object"),
    (TXT[:-1] + ",,}", "ambiguous:empty_element"), ("```python\n" + TXT + "\n```", "fence_language:python"),
    ("[1, 2]", "not_an_object")])
def test_ambiguous_or_unsafe_input_is_refused(raw, code):
    with pytest.raises(sf.SfReject) as e:
        rep(raw)
    assert e.value.code == code


@pytest.mark.parametrize("bad", [dict(OBJ, accept="true"), dict(OBJ, novelty="2"), dict(OBJ, novelty=2.0),
                                 dict(OBJ, novelty=True)])
def test_types_are_never_coerced(bad):
    for raw in (json.dumps(bad), "```json\n" + json.dumps(bad) + "\n```"):
        obj, _, _ = rep(raw)
        assert obj == bad and sf.sf_check(obj, S)


def test_envelope_needs_exact_inner_key_set():
    obj, _, actions = rep(json.dumps({"verdict": dict(OBJ, extra=1)}))
    assert "envelope" not in actions and list(obj) == ["verdict"]
    obj, _, actions = rep(json.dumps({"a": OBJ, "b": 1}))
    assert actions == [] and set(obj) == {"a", "b"}


def test_dict_input_from_json_mode():
    assert rep(dict(OBJ)) == (OBJ, json.dumps(OBJ), [])
    assert rep({"result": dict(OBJ)})[2] == ["envelope"]


@pytest.mark.parametrize("probs,obj", [
    (["missing:reason"], {k: v for k, v in OBJ.items() if k != "reason"}),
    (["type:evidence_refs"], dict(OBJ, evidence_refs=["sub-1", "Fermat"])),
    (["required:evidence_refs"], dict(OBJ, evidence_refs=["rec-1"])),
    (["type:evidence_refs"], dict(OBJ, evidence_refs=["sub-1", "sub-1"])),
    (["type:novelty"], dict(OBJ, novelty=4)), (["not_object"], [OBJ])])
def test_check_codes(probs, obj):
    assert sf.sf_check(obj, S) == probs


def test_schema_prompt_is_valid_json_schema_text():
    s = json.loads(sf.sf_schema_prompt(S))
    assert s["required"] == S["order"] and s["additionalProperties"] is False
    assert s["properties"]["evidence_refs"]["contains"] == {"const": "sub-1"}


def test_deterministic_on_random_garbage():
    rng = random.Random(7)
    alphabet = '{}[]",: \n`abc123truefalsenul\\'
    for _ in range(3000):
        raw = "".join(rng.choice(alphabet) for _ in range(rng.randint(0, 60)))
        outs = []
        for _ in range(2):
            try:
                outs.append(rep(raw))
            except sf.SfReject as e:
                outs.append(("reject", e.code))
        assert outs[0] == outs[1]


def test_offline_corpus_has_no_silent_changes():
    off = json.load(open(os.path.join(ROOT, "data", "offline.json"), encoding="utf-8"))["summary"]
    assert off["silent_changes"] == 0
    assert all(v["ok"] == v["n"] for v in off["by_variant"].values()), \
        [k for k, v in off["by_variant"].items() if v["ok"] != v["n"]]
