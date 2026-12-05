"""Diff two API snapshots made by api_snapshot.py and classify every change.

    python3 scripts/api_diff.py data/api_0.19.2.json data/api_0.20.0rc1.json data/api_diff.json API_DIFF.md

Classes (fixed in PREREG.md before the diff was run):
  BREAKING   removed module / public name / class member / parameter, renamed parameter, parameter kind
             tightened (to positional-only or keyword-only), new required parameter, changed default,
             changed return annotation, changed kind, changed class bases, changed constant value.
  ADDITIVE   new module / name / member / optional parameter.
  TYPING     a change to a type annotation only (parameter or return). No runtime effect; matters to type
             checkers. Listed, not counted as breaking. (Runtime return-type changes are found by snippets.)
  INCIDENTAL a name that is only an import of something from outside genlayer_py, or an internal helper
             re-imported into a non-package module that has no __all__ (not public surface). Listed, not counted.
"""
import json
import sys

BREAK, ADD, TYP, INC = "BREAKING", "ADDITIVE", "TYPING", "INCIDENTAL"
LOOSER = {("POSITIONAL_ONLY", "POSITIONAL_OR_KEYWORD"), ("KEYWORD_ONLY", "POSITIONAL_OR_KEYWORD")}


def is_public_surface(mod_name, mod, name, entry, ast_names):
    """A name is public API if it is listed in __all__, defined in this module, or re-exported by a package."""
    if mod["__all__"] is not None and name in mod["__all__"]:
        return True
    if entry.get("external"):
        return False
    if entry["kind"] == "value":  # constants carry no __module__: the module's own source decides
        return name in ast_names.get(mod_name, ()) or mod.get("is_package", False)
    origin = entry.get("origin")
    qual = entry.get("qualname", "")
    if entry["kind"] == "module":
        return entry.get("target", "").startswith(mod_name + ".")  # submodule of this package
    if origin is None:  # constants: defined here unless proven otherwise
        return True
    if origin == mod_name or qual.startswith(mod_name + "."):
        return True
    return mod.get("is_package", False)


def diff_sig(where, a, b, out):
    if a is None or b is None:
        if (a is None) != (b is None):
            out.append((BREAK, where, "signature-unavailable", f"{a is not None} -> {b is not None}"))
        return
    pa = {p["name"]: (i, p) for i, p in enumerate(a["params"])}
    pb = {p["name"]: (i, p) for i, p in enumerate(b["params"])}
    removed = [n for n in pa if n not in pb]
    added = [n for n in pb if n not in pa]
    # a removed + added pair at the same position with the same kind is a rename
    for n in list(removed):
        i, p = pa[n]
        cand = [m for m in added if pb[m][0] == i and pb[m][1]["kind"] == p["kind"]]
        if cand and p["kind"] not in ("VAR_POSITIONAL", "VAR_KEYWORD"):
            m = cand[0]
            if p["kind"] != "POSITIONAL_ONLY":
                out.append((BREAK, where, "param-renamed", f"{n} -> {m}"))
            else:
                out.append((INC, where, "positional-only-param-renamed", f"{n} -> {m}"))
            removed.remove(n)
            added.remove(m)
    for n in removed:
        out.append((BREAK, where, "param-removed", f"{n} ({pa[n][1]['kind']})"))
    for n in added:
        p = pb[n][1]
        required = "default" not in p and p["kind"] not in ("VAR_POSITIONAL", "VAR_KEYWORD")
        out.append((BREAK if required else ADD, where, "param-added-required" if required else "param-added-optional",
                    f"{n} ({p['kind']}{'' if required else ', default ' + p['default']})"))
    for n in pa:
        if n not in pb:
            continue
        x, y = pa[n][1], pb[n][1]
        if x["kind"] != y["kind"]:
            cls = ADD if (x["kind"], y["kind"]) in LOOSER else BREAK
            out.append((cls, where, "param-kind-changed", f"{n}: {x['kind']} -> {y['kind']}"))
        if x.get("default") != y.get("default"):
            if "default" in x and "default" not in y:
                out.append((BREAK, where, "param-became-required", f"{n} (was default {x['default']})"))
            elif "default" not in x:
                out.append((ADD, where, "param-became-optional", f"{n} (default {y['default']})"))
            else:
                out.append((BREAK, where, "param-default-changed", f"{n}: {x['default']} -> {y['default']}"))
        if x.get("annotation") != y.get("annotation"):
            out.append((TYP, where, "param-annotation-changed", f"{n}: {x.get('annotation')} -> {y.get('annotation')}"))
    if a.get("returns") != b.get("returns"):
        out.append((TYP, where, "return-annotation-changed", f"{a.get('returns')} -> {b.get('returns')}"))


def diff_class(where, a, b, out):
    if a.get("bases") != b.get("bases"):
        out.append((BREAK, where, "bases-changed", f"{a.get('bases')} -> {b.get('bases')}"))
    if "init" in a or "init" in b:
        diff_sig(where + "()", a.get("init"), b.get("init"), out)
    ma, mb = a.get("members", {}), b.get("members", {})
    for n in sorted(set(ma) | set(mb)):
        w = f"{where}.{n}"
        if n not in mb:
            out.append((BREAK, w, "member-removed", ma[n]["kind"]))
        elif n not in ma:
            out.append((ADD, w, "member-added", mb[n]["kind"]))
        else:
            x, y = ma[n], mb[n]
            if x["kind"] != y["kind"]:
                out.append((BREAK, w, "member-kind-changed", f"{x['kind']} -> {y['kind']}"))
            elif "sig" in x or "sig" in y:
                diff_sig(w, x.get("sig"), y.get("sig"), out)
            if x.get("value") != y.get("value") and ("value" in x or "value" in y):
                out.append((BREAK, w, "member-value-changed", f"{x.get('value')} -> {y.get('value')}"))


def run(old_path, new_path):
    A, B = json.load(open(old_path)), json.load(open(new_path))
    out = []
    ma, mb = A["inspect"], B["inspect"]
    pkgs = {m.rsplit(".", 1)[0] for m in list(ma) + list(mb) if "." in m}
    for snap in (ma, mb):
        for m in snap:
            snap[m]["is_package"] = m in pkgs
    for m in sorted(set(ma) | set(mb)):
        if m not in mb:
            out.append((BREAK, m, "module-removed", f"{len(ma[m]['names'])} names"))
            continue
        if m not in ma:
            out.append((ADD, m, "module-added", f"{len(mb[m]['names'])} names"))
            continue
        na, nb = ma[m]["names"], mb[m]["names"]
        if ma[m]["__all__"] != mb[m]["__all__"]:
            out.append((ADD if ma[m]["__all__"] is None else BREAK if set(ma[m]["__all__"]) - set(mb[m]["__all__"] or [])
                        else ADD, m, "__all__-changed",
                        f"{'none' if ma[m]['__all__'] is None else len(ma[m]['__all__'])} -> "
                        f"{'none' if mb[m]['__all__'] is None else len(mb[m]['__all__'])} names"))
        for n in sorted(set(na) | set(nb)):
            w = f"{m}.{n}"
            if n not in nb:
                pub = is_public_surface(m, ma[m], n, na[n], A["ast"])
                out.append((BREAK if pub else INC, w, "name-removed", na[n]["kind"]))
                continue
            if n not in na:
                pub = is_public_surface(m, mb[m], n, nb[n], B["ast"])
                out.append((ADD if pub else INC, w, "name-added", nb[n]["kind"]))
                continue
            x, y = na[n], nb[n]
            pub = is_public_surface(m, ma[m], n, x, A["ast"])
            sub = []
            if x["kind"] != y["kind"]:
                sub.append((BREAK, w, "kind-changed", f"{x['kind']} -> {y['kind']}"))
            elif x["kind"] in ("function", "callable"):
                diff_sig(w, x.get("sig"), y.get("sig"), sub)
            elif x["kind"] in ("class", "exception", "enum") and ("members" in x or "members" in y):
                diff_class(w, x, y, sub)
            elif x["kind"] == "value" and x.get("value") != y.get("value"):
                sub.append((BREAK, w, "value-changed", f"{x.get('value')} -> {y.get('value')}"))
            if x.get("qualname") and y.get("qualname") and x["qualname"] != y["qualname"]:
                sub.append((INC, w, "moved-definition", f"{x['qualname']} -> {y['qualname']}"))
            for c, *rest in sub:
                out.append((c if pub or c != BREAK else INC, *rest))
    # AST cross-check (PREREG P5)
    ast_missing = {}
    for label, S in (("old", A), ("new", B)):
        miss = []
        for m, names in S["ast"].items():
            have = S["inspect"].get(m, {}).get("names", {})
            miss += [f"{m}.{n}" for n in names if n not in have]
        ast_missing[label] = miss
    rows = [{"class": c, "where": w, "change": k, "detail": d} for c, w, k, d in out]
    return {"old": {k: A[k] for k in ("version", "web3", "python")},
            "new": {k: B[k] for k in ("version", "web3", "python")},
            "counts": {c: sum(1 for r in rows if r["class"] == c) for c in (BREAK, ADD, TYP, INC)},
            "import_failures": {"old": A["import_failures"], "new": B["import_failures"]},
            "ast_names_missing_from_inspect": ast_missing,
            "changes": rows}


def markdown(d):
    L = [f"# Public API diff: genlayer-py {d['old']['version']} -> {d['new']['version']}", "",
         f"Generated by `scripts/api_diff.py` from `inspect` snapshots (web3 {d['new']['web3']}, "
         f"Python {d['new']['python']}). Do not edit by hand.", "",
         "| Class | Count |", "|---|---|"]
    L += [f"| {c} | {n} |" for c, n in d["counts"].items()]
    L += ["", f"Import failures: old {len(d['import_failures']['old'])}, new {len(d['import_failures']['new'])}. "
          f"AST public names missing from the inspect view: old {len(d['ast_names_missing_from_inspect']['old'])}, "
          f"new {len(d['ast_names_missing_from_inspect']['new'])}.", ""]
    for c in ("BREAKING", "ADDITIVE", "TYPING", "INCIDENTAL"):
        rows = [r for r in d["changes"] if r["class"] == c]
        L += [f"## {c} ({len(rows)})", "", "| Where | Change | Detail |", "|---|---|---|"]
        L += [f"| `{r['where']}` | {r['change']} | {r['detail'].replace('|', '/')} |" for r in rows]
        L.append("")
    return "\n".join(L)


if __name__ == "__main__":
    d = run(sys.argv[1], sys.argv[2])
    json.dump(d, open(sys.argv[3], "w"), indent=1)
    open(sys.argv[4], "w").write(markdown(d))
    print(d["counts"], "ast-missing:", {k: len(v) for k, v in d["ast_names_missing_from_inspect"].items()})
