# { "Depends": "py-genlayer:1jb45aa8ynh2a9c9xn3b7qqh8sm5q93hwfp7jqmwsfhh8jpz09h6" }
"""
ControlProbe - the deterministic control for tools/schemafix. No model call, no web call.

run(raw) runs sf_repair on a fixed reply in deterministic contract code and stores the outcome.
Every validator computes the same thing, so a correct network shows 0 rotations and 0 disagree
votes on these transactions. It also shows that the vendored repairer gives on chain exactly the
result it gives offline (verify.py compares the two).
The block between the BEGIN/END markers is a verbatim copy of ../schemafix.py.
"""

from genlayer import *

# --- BEGIN schemafix ---
# schemafix v1.0 (MIT) - a deterministic, syntax-only repair step for a model's JSON reply,
# to run BEFORE an Intelligent Contract's own schema check. Standard library only (json, re).
# No `genlayer` import: paste this block into a contract, or import it, and unit-test it anywhere.
#
#   sf_repair(raw, schema)  -> (obj, text, actions)   or raises SfReject(code)
#   sf_check(obj, schema)   -> list of problem codes  ([] means the object fits the schema)
#   sf_schema_prompt(schema)-> a short JSON Schema text to paste into the prompt
#
# What it may change (each change is named in `actions`):
#   fence           the reply is wrapped in one Markdown code fence            -> take the inside
#   prose           text before/after exactly one parseable JSON object       -> take the object
#   trailing_comma  a comma right before } or ] (outside strings)             -> drop the comma
#   double_encoded  the reply is a JSON string that itself holds one object   -> decode it once
#   envelope        {"<one key>": {<exactly the schema's keys>}}               -> take the inner object
#   duplicate_identical  the same key twice with the SAME value               -> keep one
#   key_order       the re-emitted text lists keys in schema order (only when another fix ran)
#
# What it never does: add, drop or rename a key; change a value or a type ("2" stays a string,
# "true" stays a string); complete truncated JSON; convert single quotes, comments, NaN, Python
# literals. Anything ambiguous raises SfReject: two different objects, two fences, a key repeated
# with different values. A reply that already parses as one JSON object is returned UNCHANGED,
# byte for byte, with actions == [] - even if it then fails the schema (that is the check's job).
import json
import re

SF_VERSION = "1.0"


class SfReject(Exception):
    def __init__(self, code: str):
        super().__init__(code)
        self.code = code


def _sf_reject_constant(name):
    raise SfReject("nonstandard_number:" + name)


def _sf_pairs(pairs):
    out = {}
    for k, v in pairs:
        if k in out:
            if out[k] != v or type(out[k]) is not type(v):
                raise SfReject("ambiguous:duplicate_key")
            out["\x00dup"] = True
        out[k] = v
    return out


def _sf_strip_dup_marks(o):
    if isinstance(o, dict):
        had = o.pop("\x00dup", False)
        sub = False
        for k in list(o):
            o[k], s = _sf_strip_dup_marks(o[k])
            sub = sub or s
        return o, bool(had) or sub
    if isinstance(o, list):
        sub = False
        for i in range(len(o)):
            o[i], s = _sf_strip_dup_marks(o[i])
            sub = sub or s
        return o, sub
    return o, False


def _sf_loads(text: str):
    """Strict parse: no NaN/Infinity, a key repeated with a different value is ambiguous."""
    obj = json.loads(text, object_pairs_hook=_sf_pairs, parse_constant=_sf_reject_constant)
    return _sf_strip_dup_marks(obj)


def _sf_spans(s: str) -> list:
    """Top-level balanced {...} spans, string- and escape-aware. An unclosed '{' yields ('open', i)."""
    spans, depth, start, in_str, esc = [], 0, -1, False, False
    for i, ch in enumerate(s):
        if in_str:
            if esc:
                esc = False
            elif ch == "\\":
                esc = True
            elif ch == '"':
                in_str = False
            continue
        if ch == '"':
            if depth > 0:
                in_str = True
        elif ch == "{":
            if depth == 0:
                start = i
            depth += 1
        elif ch == "}" and depth > 0:
            depth -= 1
            if depth == 0:
                spans.append((start, i + 1))
    if depth > 0:
        spans.append(("open", start))
    return spans


def _sf_drop_trailing_commas(s: str):
    out, in_str, esc, changed, i = [], False, False, False, 0
    while i < len(s):
        ch = s[i]
        if in_str:
            out.append(ch)
            if esc:
                esc = False
            elif ch == "\\":
                esc = True
            elif ch == '"':
                in_str = False
            i += 1
            continue
        if ch == '"':
            in_str = True
        elif ch == ",":
            j = i + 1
            while j < len(s) and s[j] in " \t\r\n":
                j += 1
            if j < len(s) and s[j] in "}]":
                k = len(out) - 1
                while k >= 0 and out[k] in " \t\r\n":
                    k -= 1
                if k >= 0 and out[k] in ",[{":
                    raise SfReject("ambiguous:empty_element")
                changed = True
                i += 1
                continue
        out.append(ch)
        i += 1
    return "".join(out), changed


_SF_FENCE = re.compile(r"```[ \t]*([A-Za-z0-9_+-]*)[ \t]*\r?\n(.*?)\r?\n?[ \t]*```", re.S)
_SF_PY_LITERAL = re.compile(r"(?<![\"\w])(True|False|None)(?![\"\w])")


def _sf_outside_strings(s: str) -> str:
    out, in_str, esc = [], False, False
    for ch in s:
        if in_str:
            if esc:
                esc = False
            elif ch == "\\":
                esc = True
            elif ch == '"':
                in_str = False
            out.append(" ")
            continue
        if ch == '"':
            in_str = True
            out.append(" ")
        else:
            out.append(ch)
    return "".join(out)


def _sf_candidate(text: str, actions: list):
    """One JSON object out of text that did not parse as-is. Raises SfReject when not unique."""
    spans = _sf_spans(text)
    if any(sp[0] == "open" for sp in spans):
        raise SfReject("truncated")
    found = []
    for a, b in spans:
        chunk = text[a:b]
        bare = _sf_outside_strings(chunk)
        if "'" in bare and '"' not in chunk:
            raise SfReject("single_quotes")
        if "//" in bare or "/*" in bare:
            raise SfReject("comment")
        if _SF_PY_LITERAL.search(bare):
            raise SfReject("python_literal")
        try:
            fixed, tc = _sf_drop_trailing_commas(chunk)
            obj, dup = _sf_loads(fixed)
        except SfReject:
            raise
        except ValueError:
            continue
        if isinstance(obj, dict):
            found.append((a, b, obj, tc, dup))
    if not found:
        raise SfReject("no_object")
    if len(found) > 1:
        raise SfReject("ambiguous:multiple_objects")
    a, b, obj, tc, dup = found[0]
    if text[:a].strip() or text[b:].strip():
        actions.append("prose")
    if tc:
        actions.append("trailing_comma")
    if dup:
        actions.append("duplicate_identical")
    return obj


def _sf_keys(schema: dict) -> list:
    return list(schema.get("order") or sorted(schema["fields"]))


def sf_repair(raw, schema: dict):
    """raw: the model's reply (str), or an already-parsed dict (response_format="json").
    Returns (obj, text, actions). `text` is `raw` itself when nothing was changed."""
    keys = set(schema["fields"])
    actions = []
    if isinstance(raw, dict):
        obj = raw
        text = None
    elif isinstance(raw, str):
        text = raw
        obj = None
        try:
            obj, dup = _sf_loads(raw)
            if dup:
                actions.append("duplicate_identical")
        except SfReject:
            raise
        except ValueError:
            obj = None
        if isinstance(obj, str):
            try:
                inner, dup = _sf_loads(obj)
            except ValueError:
                inner = None
            if isinstance(inner, dict):
                obj = inner
                actions.append("double_encoded")
        if not isinstance(obj, dict):
            if obj is not None:
                raise SfReject("not_an_object")
            body = raw.lstrip("﻿")
            fences = _SF_FENCE.findall(body)
            if len(fences) > 1:
                raise SfReject("ambiguous:multiple_fences")
            if len(fences) == 1:
                if fences[0][0] and fences[0][0].lower() not in ("json", "json5", "javascript", "js"):
                    raise SfReject("fence_language:" + fences[0][0][:12])
                inner_text = fences[0][1]
                actions.append("fence")
                m = _SF_FENCE.search(body)
                outside = body[:m.start()] + " " + body[m.end():]
                if outside.strip():
                    actions.append("prose")
                    try:
                        _sf_candidate(outside, [])
                        raise SfReject("ambiguous:multiple_objects")
                    except SfReject as e:
                        if e.code.startswith("ambiguous") or e.code in ("single_quotes", "comment", "python_literal"):
                            raise SfReject("ambiguous:multiple_objects")
                try:
                    obj, dup = _sf_loads(inner_text)
                    if dup:
                        actions.append("duplicate_identical")
                except SfReject:
                    raise
                except ValueError:
                    obj = _sf_candidate(inner_text, actions)
                if not isinstance(obj, dict):
                    raise SfReject("not_an_object")
            else:
                obj = _sf_candidate(body, actions)
            if body != raw:
                actions.append("bom")
    else:
        raise SfReject("not_text")
    if set(obj) != keys and len(obj) == 1:
        inner = next(iter(obj.values()))
        if isinstance(inner, dict) and set(inner) == keys:
            obj = inner
            actions.append("envelope")
    if not actions:
        return obj, (text if text is not None else json.dumps(obj, ensure_ascii=False)), []
    order = [k for k in _sf_keys(schema) if k in obj] + sorted(k for k in obj if k not in keys)
    if list(obj) != order:
        actions.append("key_order")
    obj = {k: obj[k] for k in order}
    return obj, json.dumps(obj, ensure_ascii=False), sorted(set(actions))


def _sf_type_ok(v, spec: dict) -> bool:
    t = spec["type"]
    if t == "bool":
        return type(v) is bool
    if t == "int":
        return type(v) is int and spec.get("min", v) <= v <= spec.get("max", v)
    if t == "str":
        return isinstance(v, str) and spec.get("min", 0) <= len(v) <= spec.get("max", len(v))
    if t == "enum":
        return isinstance(v, str) and v in spec["values"]
    if t == "list":
        if not isinstance(v, list) or not spec.get("min", 0) <= len(v) <= spec.get("max", len(v)):
            return False
        allowed = spec.get("values")
        return all(isinstance(x, str) and (allowed is None or x in allowed) for x in v) and len(set(v)) == len(v)
    return False


def sf_check(obj, schema: dict) -> list:
    """Problems with obj against schema: 'not_object', 'missing:<k>', 'extra:<k>', 'type:<k>',
    'required:<k>' (a list field lacks its required member). Empty list = fits."""
    if not isinstance(obj, dict):
        return ["not_object"]
    probs = []
    for k in _sf_keys(schema):
        if k not in obj:
            probs.append("missing:" + k)
    for k in sorted(obj):
        if k not in schema["fields"]:
            probs.append("extra:" + k)
    for k in _sf_keys(schema):
        if k in obj:
            spec = schema["fields"][k]
            if not _sf_type_ok(obj[k], spec):
                probs.append("type:" + k)
            elif spec.get("must_include") and spec["must_include"] not in obj[k]:
                probs.append("required:" + k)
    return probs


def sf_schema_prompt(schema: dict) -> str:
    """Compact JSON Schema for the prompt (draft 2020-12 vocabulary, additionalProperties false)."""
    props = {}
    for k in _sf_keys(schema):
        s = schema["fields"][k]
        t = s["type"]
        if t == "bool":
            p = {"type": "boolean"}
        elif t == "int":
            p = {"type": "integer", "minimum": s.get("min"), "maximum": s.get("max")}
        elif t == "str":
            p = {"type": "string", "minLength": s.get("min", 0), "maxLength": s.get("max")}
        elif t == "enum":
            p = {"type": "string", "enum": list(s["values"])}
        else:
            p = {"type": "array", "items": {"type": "string"}, "minItems": s.get("min", 0), "maxItems": s.get("max"),
                 "uniqueItems": True}
            if s.get("values") is not None:
                p["items"]["enum"] = list(s["values"])
            if s.get("must_include"):
                p["contains"] = {"const": s["must_include"]}
        props[k] = {a: b for a, b in p.items() if b is not None}
    return json.dumps({"type": "object", "properties": props, "required": _sf_keys(schema),
                       "additionalProperties": False}, separators=(",", ":"), ensure_ascii=False)
# --- END schemafix ---

SCHEMA = {"order": ["accept", "reason"],
          "fields": {"accept": {"type": "bool"}, "reason": {"type": "str", "min": 5, "max": 1000}}}


class ControlProbe(gl.Contract):
    runs: u256
    last: str

    def __init__(self):
        self.runs = u256(0)
        self.last = ""

    @gl.public.view
    def get_last(self) -> str:
        return self.last

    @gl.public.write
    def run(self, raw: str) -> str:
        if len(raw) > 4000:
            raise gl.vm.UserError("too long")
        try:
            v, text, actions = sf_repair(raw, SCHEMA)
            out = {"ok": True, "text": text, "actions": actions, "identical": text == raw,
                   "problems": sf_check(v, SCHEMA)}
        except SfReject as e:
            out = {"ok": False, "reject": e.code}
        self.last = json.dumps(out, ensure_ascii=False, sort_keys=True)
        self.runs = u256(int(self.runs) + 1)
        return self.last
