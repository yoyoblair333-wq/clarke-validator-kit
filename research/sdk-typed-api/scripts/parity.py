"""M5 parity map (stdlib only).

Usage: python3 -I scripts/parity.py <genlayer_client.py> <clients.ts> <staking.ts> <vesting.ts> [out.json]
Python side: public methods/properties of `class GenLayerClient` (AST). JS side: members of the GenLayer
object block of `GenLayerClient` in clients.ts (+ `advanced.*` leaves) and of the StakingActions /
VestingActions interfaces. Pass 1 match: camelCase -> snake_case, exact equality.
"""
import ast, json, re, sys

def snake(n):
    return re.sub(r"(?<=[a-z0-9])([A-Z])", r"_\1", n).lower()

def py_ops(path):
    tree = ast.parse(open(path).read())
    out = {}
    for node in ast.walk(tree):
        if isinstance(node, ast.ClassDef) and node.name == "GenLayerClient":
            for f in node.body:
                if isinstance(f, (ast.FunctionDef, ast.AsyncFunctionDef)) and not f.name.startswith("_"):
                    a = f.args
                    params = [x.arg for x in a.posonlyargs + a.args + a.kwonlyargs if x.arg not in ("self",)]
                    out[f.name] = {"line": f.lineno, "params": params,
                                   "property": any(isinstance(d, ast.Name) and d.id == "property" for d in f.decorator_list)}
    return out

MEMBER = re.compile(r"^(\s*)([A-Za-z_][A-Za-z0-9_]*)\??\s*:")

def block_members(lines, start, base_indent):
    """Members at exactly base_indent+? inside a brace block opened on line `start` (0-based)."""
    out, depth, member_indent = {}, 0, None
    for i in range(start, len(lines)):
        ln = lines[i]
        if i > start and depth == 1:
            m = MEMBER.match(ln)
            if m and not ln.strip().startswith(("//", "*", "/*")):
                ind = len(m.group(1))
                if member_indent is None: member_indent = ind
                if ind == member_indent:
                    out[m.group(2)] = i + 1
        depth += ln.count("{") - ln.count("}")
        if i > start and depth <= 0: break
    return out

def param_names(lines, line_no):
    """Names of the args-object fields (or positional names) in the member starting at line_no (1-based)."""
    text, depth, i = "", 0, line_no - 1
    while i < len(lines):
        text += lines[i] + "\n"; depth += lines[i].count("(") - lines[i].count(")")
        if depth <= 0 and ("=>" in text or text.rstrip().endswith(";")): break
        i += 1
    sig = text.split("=>")[0]
    sig = sig.split(":", 1)[1] if ":" in sig else ""          # drop the member name
    sig = re.sub(r"\(\s*args\??\s*:\s*\{", "({", sig, count=1)  # unwrap the single args object
    return re.findall(r"[{;,(]\s*([A-Za-z_][A-Za-z0-9_]*)\??\s*:", sig)

def js_ops(clients, staking, vesting):
    ops = {}
    L = open(clients).read().split("\n")
    for i, ln in enumerate(L):
        if re.match(r"export type GenLayerClient<", ln):
            j = i
            while not re.match(r"\s*>\s*&\s*\{\s*$", L[j]) and not re.match(r"^\s*\}\s*&\s*\{\s*$", L[j]) and not L[j].rstrip().endswith("& {"):
                j += 1
            for name, line in block_members(L, j, 0).items():
                if name == "advanced":
                    for n2, l2 in block_members(L, line - 1, 0).items():
                        ops[n2] = {"file": clients, "line": l2, "group": "advanced", "params": param_names(L, l2)}
                else:
                    ops[name] = {"file": clients, "line": line, "group": "GenLayerClient", "params": param_names(L, line)}
            break
    for path, iface in ((staking, "StakingActions"), (vesting, "VestingActions")):
        L2 = open(path).read().split("\n")
        for i, ln in enumerate(L2):
            if re.match(rf"export (interface|type) {iface}\b", ln):
                for name, line in block_members(L2, i, 0).items():
                    ops[name] = {"file": path, "line": line, "group": iface, "params": param_names(L2, line)}
                break
    return ops

def norm_params(ps):
    return sorted({snake(p) for p in ps} - {"account", "self"})

def main():
    pyf, cl, st, ve = sys.argv[1:5]
    py, js = py_ops(pyf), js_ops(cl, st, ve)
    js_by_snake = {snake(k): k for k in js}
    matches, py_only = [], []
    for name in sorted(py):
        if name in js_by_snake:
            jn = js_by_snake[name]; a, b = set(norm_params(py[name]["params"])), set(norm_params(js[jn]["params"]))
            cls = "same" if a == b else ("python-only params" if b < a else ("js-only params" if a < b else "both differ"))
            matches.append({"python": name, "js": jn, "py_line": py[name]["line"], "js_file": js[jn]["file"], "js_line": js[jn]["line"],
                            "py_params": sorted(a), "js_params": sorted(b), "signature": cls})
        else:
            py_only.append(name)
    matched_js = {m["js"] for m in matches}
    js_only = sorted(snake(k) for k in js if k not in matched_js)
    res = {"python_ops": len(py), "js_ops": len(js), "pass1_matches": [m["python"] for m in matches], "python_only": py_only,
           "js_only": js_only, "match_detail": matches, "python": py, "js": js}
    if len(sys.argv) > 5: json.dump(res, open(sys.argv[5], "w"), indent=1)
    print(f"python {len(py)} ops, js {len(js)} ops, pass-1 matches {len(matches)}, python-only {len(py_only)}, js-only {len(js_only)}")
    return res

if __name__ == "__main__":
    main()
