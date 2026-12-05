"""Check every genlayer-py usage in the genlayer-docs pages against API snapshots (PREREG P6).

    python3 -I scripts/docs_audit.py <genlayer-docs dir> data/docs_audit.json \
        0.19.2=data/api_0.19.2.json 0.20.0rc1=data/api_0.20.0rc1.json main-38dc2be=data/api_main-38dc2be.json

What is checked, per snapshot:
  * SDK code blocks (```python blocks that mention genlayer_py or call `client.`; contract code that
    imports `genlayer` / uses `gl.` is skipped):
      - every `from genlayer_py... import name` resolves;
      - every `client.<method>(...)` call names an existing client member, passes only accepted keyword
        arguments and no more positional arguments than the method takes.
  * Generated reference signatures (`client.name(p: T = d, ...)` lines in the API reference page):
      - the method exists; the documented parameter names match; required/optional matches.
  * Enum listings (`Enum.MEMBER = "VALUE"`): the enum exists and the member has that value.
A "fail" means a reader who copies the snippet gets an ImportError / AttributeError / TypeError on that version.
A "drift" means the page describes the signature differently from the code but copied code still runs.
"""
import ast
import glob
import json
import os
import re
import sys

CLIENT = ("genlayer_py.client.genlayer_client", "GenLayerClient")
ENUM_HOME = "genlayer_py.types.transactions"


def blocks(docs):
    for f in sorted(glob.glob(os.path.join(docs, "pages", "**", "*.md*"), recursive=True)):
        s = open(f, encoding="utf-8").read()
        for m in re.finditer(r"```([^\n]*)\n(.*?)```", s, re.S):
            yield os.path.relpath(f, docs), s[: m.start()].count("\n") + 1, m.group(1).strip(), m.group(2)


def client_members(snap):
    mod, cls = CLIENT
    return snap["inspect"][mod]["names"][cls]["members"]


def resolve_import(snap, module, name):
    mods = snap["inspect"]
    if module not in mods:
        return f"ModuleNotFoundError: {module}"
    if name not in mods[module]["names"] and f"{module}.{name}" not in mods:
        return f"ImportError: cannot import name {name!r} from {module}"
    return None


def check_call(members, meth, n_pos, kws):
    if meth not in members:
        return f"AttributeError: client has no attribute {meth!r}"
    sig = members[meth].get("sig")
    if not sig:
        return None
    params = [p for p in sig["params"] if p["name"] != "self"]
    if any(p["kind"] == "VAR_KEYWORD" for p in params):
        accepted = None
    else:
        accepted = {p["name"] for p in params if p["kind"] in ("POSITIONAL_OR_KEYWORD", "KEYWORD_ONLY")}
    if accepted is not None:
        bad = [k for k in kws if k not in accepted]
        if bad:
            return f"TypeError: {meth}() got unexpected keyword argument(s) {bad}"
    if not any(p["kind"] == "VAR_POSITIONAL" for p in params):
        npos = sum(1 for p in params if p["kind"] in ("POSITIONAL_ONLY", "POSITIONAL_OR_KEYWORD"))
        if n_pos > npos:
            return f"TypeError: {meth}() takes {npos} positional arguments but {n_pos} were given"
    return None


def audit_code(snap, code):
    issues = []
    try:
        tree = ast.parse(code)
    except SyntaxError as e:
        return None, [f"unparsable: {e.msg}"]
    members = client_members(snap)
    n_checked = 0
    for node in ast.walk(tree):
        if isinstance(node, ast.ImportFrom) and (node.module or "").startswith("genlayer_py"):
            for a in node.names:
                n_checked += 1
                e = resolve_import(snap, node.module, a.name)
                if e:
                    issues.append(e)
        elif isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) and \
                isinstance(node.func.value, ast.Name) and node.func.value.id == "client":
            n_checked += 1
            e = check_call(members, node.func.attr, len(node.args), [k.arg for k in node.keywords if k.arg])
            if e:
                issues.append(e)
    return n_checked, issues


SIG_LINE = re.compile(r"^client\.(\w+)\((.*)\)\s*$")


def split_params(s):
    out, depth, cur = [], 0, ""
    for ch in s:
        if ch in "([{":
            depth += 1
        elif ch in ")]}":
            depth -= 1
        if ch == "," and depth == 0:
            out.append(cur.strip())
            cur = ""
        else:
            cur += ch
    if cur.strip():
        out.append(cur.strip())
    return out


def audit_signature(snap, meth, params_src):
    members = client_members(snap)
    if meth not in members:
        return "fail", f"AttributeError: client has no attribute {meth!r}"
    doc = {}
    for p in split_params(params_src):
        if p in ("*", "/"):
            continue
        name = p.split(":")[0].split("=")[0].strip().lstrip("*")
        doc[name] = "=" in p
    sig = members[meth].get("sig") or {"params": []}
    code = {p["name"]: "default" in p for p in sig["params"]
            if p["name"] != "self" and p["kind"] not in ("VAR_POSITIONAL", "VAR_KEYWORD")}
    if doc == code:
        return "ok", None
    missing = sorted(set(doc) - set(code))
    if missing:
        return "fail", f"documented parameter(s) {missing} not accepted"
    return "drift", (f"documented {sorted(doc)} (optional {sorted(k for k, v in doc.items() if v)}) vs code "
                     f"{sorted(code)} (optional {sorted(k for k, v in code.items() if v)})")


def audit_enum(snap, enum, member, value):
    e = snap["inspect"][ENUM_HOME]["names"].get(enum)
    if not e:
        return "fail", f"ImportError: {enum} not in {ENUM_HOME}"
    m = e.get("members", {}).get(member)
    if not m:
        return "fail", f"AttributeError: {enum}.{member}"
    if m.get("value") != repr(value):
        return "drift", f"{enum}.{member} value {m.get('value')} != documented {value!r}"
    return "ok", None


def main(docs, dest, specs):
    snaps = {}
    for spec in specs:
        label, path = spec.split("=", 1)
        snaps[label] = json.load(open(path))
    items = []
    for f, line, lang, code in blocks(docs):
        is_contract = "from genlayer import" in code or re.search(r"\bgl\.", code)
        if lang.startswith("py") and not is_contract and ("genlayer_py" in code or "client." in code):
            sig_lines = [SIG_LINE.match(l.strip()) for l in code.strip().splitlines()]
            if all(sig_lines) and sig_lines:
                for m in sig_lines:
                    item = {"file": f, "line": line, "kind": "signature", "what": f"client.{m.group(1)}(...)"}
                    for lab, s in snaps.items():
                        st, msg = audit_signature(s, m.group(1), m.group(2))
                        item[lab] = {"status": st, "detail": msg}
                    items.append(item)
                continue
            enum_lines = [re.match(r'^(\w+)\.(\w+)\s*=\s*"([^"]*)"$', l.strip()) for l in code.strip().splitlines()]
            if all(enum_lines) and enum_lines:
                continue  # handled below
            item = {"file": f, "line": line, "kind": "code", "what": code.strip().splitlines()[0][:80]}
            for lab, s in snaps.items():
                n, issues = audit_code(s, code)
                item[lab] = {"status": "fail" if issues else "ok", "checked": n, "detail": issues or None}
            items.append(item)
        elif lang.startswith("py") and not is_contract:
            lines = [re.match(r'^(\w+)\.(\w+)\s*=\s*"([^"]*)"$', l.strip()) for l in code.strip().splitlines()]
            if lines and all(lines) and "api-references/genlayer-py" in f:
                for m in lines:
                    item = {"file": f, "line": line, "kind": "enum", "what": f"{m.group(1)}.{m.group(2)}"}
                    for lab, s in snaps.items():
                        st, msg = audit_enum(s, m.group(1), m.group(2), m.group(3))
                        item[lab] = {"status": st, "detail": msg}
                    items.append(item)
    summary = {lab: {st: sum(1 for i in items if i[lab]["status"] == st) for st in ("ok", "drift", "fail")}
               for lab in snaps}
    json.dump({"docs": os.path.abspath(docs), "summary": summary, "items": items}, open(dest, "w"), indent=1)
    print(json.dumps(summary))


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2], sys.argv[3:])
