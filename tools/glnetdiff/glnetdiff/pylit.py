"""Static evaluation of genlayer-py preset modules with the stdlib ast module.

No genlayer-py import and no third-party package: module-level assignments are
evaluated for literals, names, imports, subscripts, list concatenation, the
package's JSON ABI loaders and constructor calls (kept as dicts of keywords).
"""
import ast
import json
import os


class Opaque:
    def __init__(self, what):
        self.what = what

    def __repr__(self):
        return "<opaque %s>" % self.what


class PyModules:
    def __init__(self, src, pkg_root="genlayer_py"):
        self.src, self.pkg_root, self.cache = src, pkg_root, {}

    def _file_for(self, dotted):
        rel = dotted.replace(".", "/")
        for cand in (rel + ".py", rel + "/__init__.py"):
            if self.src.exists(cand):
                return cand
        return None

    def module(self, dotted):
        if dotted in self.cache:
            return self.cache[dotted]
        rel = self._file_for(dotted)
        env = {}
        self.cache[dotted] = env
        if rel is None:
            return env
        text = self.src.read(rel)
        tree = ast.parse(text)
        env["__file__"] = rel
        env["__lines__"] = {}
        pkg = dotted if rel.endswith("__init__.py") else dotted.rsplit(".", 1)[0]
        for node in tree.body:
            self._stmt(node, env, dotted, pkg, rel)
        return env

    def _stmt(self, node, env, dotted, pkg, rel):
        if isinstance(node, ast.ImportFrom):
            if node.level:
                base = pkg.split(".")
                base = base[: len(base) - (node.level - 1)] if node.level > 1 else base
                target = ".".join(base + ([node.module] if node.module else []))
            else:
                target = node.module
            if not target or not target.startswith(self.pkg_root):
                return
            mod = self.module(target)
            for a in node.names:
                if a.name in mod:
                    env[a.asname or a.name] = mod[a.name]
                else:
                    sub = self.module(target + "." + a.name)
                    env[a.asname or a.name] = sub if sub else Opaque(target + "." + a.name)
        elif isinstance(node, (ast.Assign, ast.AnnAssign)):
            targets = node.targets if isinstance(node, ast.Assign) else [node.target]
            if node.value is None:
                return
            val = self._expr(node.value, env, pkg)
            for t in targets:
                if isinstance(t, ast.Name):
                    env[t.id] = val
                    env["__lines__"][t.id] = node.lineno
        elif isinstance(node, ast.With):
            fname = None
            for n in ast.walk(node):
                if isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute) and n.func.attr == "joinpath" \
                        and n.args and isinstance(n.args[0], ast.Constant):
                    fname = n.args[0].value
            for b in node.body:
                if isinstance(b, ast.Assign) and fname and isinstance(b.targets[0], ast.Name):
                    env[b.targets[0].id] = self._json_in_pkg(pkg, fname)
                    env["__lines__"][b.targets[0].id] = b.lineno

    def _json_in_pkg(self, pkg, fname):
        rel = pkg.replace(".", "/") + "/" + fname
        if not self.src.exists(rel):
            return Opaque(rel)
        return json.loads(self.src.read(rel))

    def _expr(self, e, env, pkg):
        if isinstance(e, ast.Constant):
            return e.value
        if isinstance(e, ast.Dict):
            out = {}
            for k, v in zip(e.keys, e.values):
                if k is None:
                    sub = self._expr(v, env, pkg)
                    if isinstance(sub, dict):
                        out.update(sub)
                else:
                    out[self._expr(k, env, pkg)] = self._expr(v, env, pkg)
            return out
        if isinstance(e, (ast.List, ast.Tuple)):
            return [self._expr(x, env, pkg) for x in e.elts]
        if isinstance(e, ast.Name):
            return env.get(e.id, Opaque(e.id))
        if isinstance(e, ast.Subscript):
            base = self._expr(e.value, env, pkg)
            idx = self._expr(e.slice, env, pkg)
            try:
                return base[idx]
            except Exception:
                return Opaque("subscript")
        if isinstance(e, ast.BinOp) and isinstance(e.op, ast.Add):
            l, r = self._expr(e.left, env, pkg), self._expr(e.right, env, pkg)
            try:
                return l + r
            except Exception:
                return Opaque("add")
        if isinstance(e, ast.Call):
            fn = e.func.id if isinstance(e.func, ast.Name) else (e.func.attr if isinstance(e.func, ast.Attribute) else "?")
            if fn == "_load_abi" and e.args and isinstance(e.args[0], ast.Constant):
                return self._json_in_pkg(pkg, e.args[0].value)
            kw = {k.arg: self._expr(k.value, env, pkg) for k in e.keywords if k.arg}
            kw["__call__"] = fn
            return kw
        return Opaque(type(e).__name__)
