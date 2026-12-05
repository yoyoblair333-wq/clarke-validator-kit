"""Snapshot the public API of the genlayer_py installed in the running interpreter.

Run it with each venv's python:
    v19/bin/python scripts/api_snapshot.py data/api_0.19.2.json
    v20/bin/python scripts/api_snapshot.py data/api_0.20.0rc1.json

Two independent views are recorded:
  * "inspect": import every module under genlayer_py and describe every public name
    (kind, signature with parameter kinds and defaults, class bases, public class members);
  * "ast": parse every .py file of the installed package and list module-level public
    def / class / assignment names (used to cross-check that the import view missed nothing).
"""
import ast
import enum
import importlib
import importlib.metadata
import inspect
import json
import os
import pkgutil
import re
import sys
import types

import genlayer_py

PKG = "genlayer_py"
ROOT = os.path.dirname(genlayer_py.__file__)


def public(n):
    return not n.startswith("_")


def stable_repr(v):
    """repr without memory addresses, so identical defaults compare equal across processes."""
    return re.sub(r" at 0x[0-9a-fA-F]+", "", repr(v))[:120]


def describe_param(p):
    d = {"name": p.name, "kind": p.kind.name}
    if p.default is not inspect.Parameter.empty:
        d["default"] = stable_repr(p.default)
    if p.annotation is not inspect.Parameter.empty:
        d["annotation"] = ann(p.annotation)
    return d


def ann(a):
    if isinstance(a, str):
        return a
    if isinstance(a, type):
        return f"{a.__module__}.{a.__qualname__}"
    return repr(a)


def sig(obj):
    try:
        s = inspect.signature(obj)
    except (TypeError, ValueError):
        return None
    out = {"params": [describe_param(p) for p in s.parameters.values()]}
    if s.return_annotation is not inspect.Signature.empty:
        out["returns"] = ann(s.return_annotation)
    return out


def kind_of(v):
    if inspect.ismodule(v):
        return "module"
    if inspect.isclass(v):
        if issubclass(v, BaseException):
            return "exception"
        if issubclass(v, enum.Enum):
            return "enum"
        return "class"
    if inspect.isfunction(v) or inspect.isbuiltin(v) or isinstance(v, (types.MethodType, )):
        return "function"
    if callable(v):
        return "callable"
    return "value"


def origin(v):
    m = getattr(v, "__module__", None)
    return m if isinstance(m, str) else None


def describe_class(c):
    members = {}
    own = set()
    for klass in c.__mro__:
        if klass.__module__.startswith(PKG):
            own |= set(vars(klass))
    for n in sorted(dir(c)):
        if not public(n):
            continue
        try:
            v = inspect.getattr_static(c, n)
        except AttributeError:
            continue
        defined_in = next((k for k in c.__mro__ if n in vars(k)), None)
        e = {"defined_in": f"{defined_in.__module__}.{defined_in.__qualname__}" if defined_in else None,
             "own": n in own}
        if isinstance(v, (staticmethod, classmethod)):
            e["kind"] = type(v).__name__
            e["sig"] = sig(v.__func__)
        elif isinstance(v, property):
            e["kind"] = "property"
        elif inspect.isfunction(v):
            e["kind"] = "method"
            e["sig"] = sig(v)
        elif isinstance(v, enum.Enum):
            e["kind"] = "enum_member"
            e["value"] = repr(v.value)[:120]
        else:
            e["kind"] = type(v).__name__
            if isinstance(v, (str, int, float, bool, bytes)) or v is None:
                e["value"] = repr(v)[:120]
        members[n] = e
    return {"bases": [f"{b.__module__}.{b.__qualname__}" for b in c.__bases__],
            "mro": [f"{b.__module__}.{b.__qualname__}" for b in c.__mro__],
            "init": sig(c), "members": members}


def inspect_view():
    modules, failed = {}, {}
    names = [PKG] + [m.name for m in pkgutil.walk_packages([ROOT], PKG + ".")]
    for mn in sorted(names):
        try:
            mod = importlib.import_module(mn)
        except Exception as e:  # recorded, never hidden
            failed[mn] = f"{type(e).__name__}: {e}"[:300]
            continue
        all_ = getattr(mod, "__all__", None)
        entries = {}
        for n in sorted(set(dir(mod)) | set(all_ or [])):
            if not public(n):
                continue
            try:
                v = getattr(mod, n)
            except AttributeError:
                entries[n] = {"kind": "missing-from-__all__"}
                continue
            k = kind_of(v)
            e = {"kind": k, "origin": origin(v) if k != "value" else None}
            if k == "module":
                e["target"] = v.__name__
                if not v.__name__.startswith(PKG):
                    continue  # stdlib / third-party module imported into namespace: not API
            elif k in ("class", "exception", "enum"):
                e["qualname"] = f"{v.__module__}.{v.__qualname__}"
                if v.__module__.startswith(PKG) and v.__module__ == mn:
                    e.update(describe_class(v))
            elif k in ("function", "callable"):
                e["qualname"] = f"{getattr(v, '__module__', '?')}.{getattr(v, '__qualname__', n)}"
                e["sig"] = sig(v)
            else:
                e["type"] = type(v).__name__
                if isinstance(v, (str, int, float, bool, bytes)) or v is None:
                    e["value"] = repr(v)[:120]
            # names re-exported from outside the package are noted but flagged
            e["external"] = bool(e.get("origin")) and not e["origin"].startswith(PKG)
            entries[n] = e
        modules[mn] = {"__all__": list(all_) if all_ is not None else None, "names": entries}
    return modules, failed


def ast_view():
    out = {}
    for dirpath, _, files in os.walk(ROOT):
        for f in files:
            if not f.endswith(".py"):
                continue
            path = os.path.join(dirpath, f)
            rel = os.path.relpath(path, os.path.dirname(ROOT))[:-3].replace(os.sep, ".")
            mn = rel[: -len(".__init__")] if rel.endswith(".__init__") else rel
            tree = ast.parse(open(path, encoding="utf-8").read())
            names = set()
            for node in tree.body:
                if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
                    names.add(node.name)
                elif isinstance(node, ast.Assign):
                    for t in node.targets:
                        if isinstance(t, ast.Name):
                            names.add(t.id)
                elif isinstance(node, ast.AnnAssign) and isinstance(node.target, ast.Name):
                    names.add(node.target.id)
            out[mn] = sorted(n for n in names if public(n))
    return out


def main(dest):
    modules, failed = inspect_view()
    snap = {
        "package": PKG,
        "version": importlib.metadata.version("genlayer-py"),
        "web3": importlib.metadata.version("web3"),
        "python": sys.version.split()[0],
        "inspect": modules,
        "import_failures": failed,
        "ast": ast_view(),
    }
    os.makedirs(os.path.dirname(os.path.abspath(dest)), exist_ok=True)
    with open(dest, "w") as fh:
        json.dump(snap, fh, indent=1, sort_keys=True)
    print(f"{snap['version']}: {len(modules)} modules, "
          f"{sum(len(m['names']) for m in modules.values())} public names, {len(failed)} import failures -> {dest}")


if __name__ == "__main__":
    main(sys.argv[1])
