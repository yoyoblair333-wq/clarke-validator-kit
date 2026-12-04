"""Static map of the web requests in a GenLayer Intelligent Contract (Python AST, no execution).

For every call to the GenVM web API

    gl.nondet.web.get / post / request / delete / head / patch / render   (and their .lazy forms)
    gl.get_webpage                                                          (the older API)

the extractor works out which URL the call can receive. It follows the URL argument back through
local variables, loops over lists, dict lookups, f-strings, string concatenation and .format(),
module and class constants, `self.<field>` assignments, helper functions (through every call site
of the helper) and helper return values. Each URL it can reach becomes a *template*: the constant
text, with a marker where a value is not known statically:

    ARG    a parameter of a public method or constructor: the caller supplies it
    STATE  a storage field (set from a constructor or method argument)
    OTHER  computed at run time (a response body, an LLM answer, string slicing, ...)

The template is then classified by what is known about the host:

    literal       the whole URL is a constant
    template      the host is constant; the path or query is filled in at run time
    wildcard      only a host suffix is constant (f"https://{sub}.example.com/..."), reported as *.example.com
    dynamic_arg   the host comes from the caller
    dynamic_state the host comes from storage
    dynamic_other the host is computed

Only the host is ever reported. Paths and queries are not (they can carry API keys).
"""
import ast
import re

ARG, STATE, OTHER = "\x01", "\x02", "\x03"
MARKERS = ARG + STATE + OTHER
WEB_METHODS = {"get", "post", "request", "delete", "head", "patch", "render"}
WRAPPERS = {
    "strict_eq": "strict_eq", "eq_principle_strict_eq": "strict_eq",
    "prompt_comparative": "prompt_comparative", "eq_principle_prompt_comparative": "prompt_comparative",
    "prompt_non_comparative": "prompt_non_comparative", "eq_principle_prompt_non_comparative": "prompt_non_comparative",
    "run_nondet": "custom_validator", "run_nondet_unsafe": "custom_validator",
}
MAX_SET = 48
MAX_DEPTH = 10
URL_RE = re.compile(r"^https?://[^\s\"'<>]+$", re.I)
HOST_RE = re.compile(r"^[a-z0-9]([a-z0-9-]*[a-z0-9])?(\.[a-z0-9]([a-z0-9-]*[a-z0-9])?)+$", re.I)


def chain(n):
    """Dotted name of an expression (`gl.nondet.web.get`), or None."""
    if isinstance(n, ast.Name):
        return n.id
    if isinstance(n, ast.Attribute):
        b = chain(n.value)
        return f"{b}.{n.attr}" if b else None
    return None


def _cap(s):
    if len(s) > MAX_SET:
        return set(sorted(s)[:MAX_SET]) | {OTHER}
    return s


def _concat(a, b):
    return _cap({x + y for x in a for y in b})


def taint(templates):
    """The marker an unknown computation over these values carries: caller input beats storage beats other."""
    joined = "".join(templates)
    for m in (ARG, STATE):
        if m in joined:
            return {m}
    return {OTHER}


def _strip_lazy(c):
    return c[:-5] if c and c.endswith(".lazy") else c


class Module:
    def __init__(self, src):
        self.src = src
        self.tree = ast.parse(src)
        self.parent = {}
        for p in ast.walk(self.tree):
            for c in ast.iter_child_nodes(p):
                self.parent[c] = p
        self.funcs = {}          # name -> [FunctionDef]
        self.module_assign = {}  # name -> [expr]
        self.class_assign = {}   # name -> [expr]  (class bodies)
        self.self_assign = {}    # attr -> [(expr, func)]
        self.self_fields = set()  # annotated class fields (storage)
        self.calls = {}          # function name -> [(Call, enclosing func)]
        self.web_alias = set()   # names bound to gl.nondet.web (module) -> alias.get(...)
        self.fn_alias = {}       # name -> web method, for `fetch = gl.nondet.web.get`
        self._index()

    # ------------------------------------------------------------------ indexing
    def enclosing(self, node):
        p = self.parent.get(node)
        while p is not None and not isinstance(p, (ast.FunctionDef, ast.AsyncFunctionDef, ast.Lambda)):
            p = self.parent.get(p)
        return p

    def enclosing_class(self, node):
        p = self.parent.get(node)
        while p is not None and not isinstance(p, ast.ClassDef):
            p = self.parent.get(p)
        return p

    def _index(self):
        for n in ast.walk(self.tree):
            if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef)):
                self.funcs.setdefault(n.name, []).append(n)
            elif isinstance(n, (ast.Assign, ast.AnnAssign)):
                targets = n.targets if isinstance(n, ast.Assign) else [n.target]
                val = n.value
                encl = self.enclosing(n)
                for t in targets:
                    if isinstance(t, ast.Name) and encl is None and val is not None:
                        par = self.parent.get(n)
                        (self.class_assign if isinstance(par, ast.ClassDef) else self.module_assign
                         ).setdefault(t.id, []).append(val)
                        c = chain(val)
                        if c in ("gl.nondet.web", "genlayer.gl.nondet.web", "nondet.web"):
                            self.web_alias.add(t.id)
                        cs = _strip_lazy(c)
                        if cs and (cs.endswith(".get_webpage") or (".web." in "." + cs and cs.rsplit(".", 1)[-1] in WEB_METHODS)):
                            self.fn_alias[t.id] = cs.rsplit(".", 1)[-1]
                    elif isinstance(t, ast.Attribute) and isinstance(t.value, ast.Name) and t.value.id == "self" and val is not None:
                        self.self_assign.setdefault(t.attr, []).append((val, encl))
                    elif isinstance(t, ast.Name) and isinstance(self.parent.get(n), ast.ClassDef) and val is None:
                        self.self_fields.add(t.id)
            elif isinstance(n, ast.ImportFrom) and n.module and n.module.endswith("nondet"):
                for a in n.names:
                    if a.name == "web":
                        self.web_alias.add(a.asname or a.name)
            elif isinstance(n, ast.ImportFrom) and n.module and n.module.endswith("nondet.web"):
                for a in n.names:
                    if a.name in WEB_METHODS:
                        self.fn_alias[a.asname or a.name] = a.name
            elif isinstance(n, ast.Call):
                c = chain(n.func)
                if c:
                    name = c.split(".")[-1]
                    if c == name or c.startswith(("self.", "cls.")) and c.count(".") == 1:
                        self.calls.setdefault(name, []).append((n, self.enclosing(n)))

    def lookup_func(self, name, at, attr=False):
        """Function definitions a reference to `name` at node `at` can mean, by Python's scoping:
        a def nested in an enclosing function first, then module-level functions and class methods.
        `self.name` / `cls.name` (attr=True) means a method."""
        cands = self.funcs.get(name, [])
        if not cands:
            return []
        if not attr:
            f = self.enclosing(at)
            while f is not None:
                local = [c for c in cands if self.enclosing(c) is f]
                if local:
                    return local
                f = self.enclosing(f)
        top = [c for c in cands if self.enclosing(c) is None]
        if attr:
            top = [c for c in top if self.enclosing_class(c) is not None] or top
        return top

    # ------------------------------------------------------------------ web call detection
    def web_method(self, call):
        """'get' | 'post' | ... | 'render' | 'get_webpage' for a web call, else None."""
        c = _strip_lazy(chain(call.func))
        if not c:
            return None
        parts = c.split(".")
        last = parts[-1]
        if last == "get_webpage" and (c.startswith("gl.") or "nondet" in c or c == "get_webpage"):
            return "get_webpage"
        if last in WEB_METHODS and len(parts) >= 2:
            head = ".".join(parts[:-1])
            if head.endswith("nondet.web") or head in self.web_alias:
                return last
        if len(parts) == 1 and last in self.fn_alias:
            return self.fn_alias[last]
        return None

    def url_arg(self, call):
        for k in call.keywords:
            if k.arg == "url":
                return k.value
        return call.args[0] if call.args else None

    def kwarg_const(self, call, name, pos=None):
        for k in call.keywords:
            if k.arg == name and isinstance(k.value, ast.Constant):
                return k.value.value
        if pos is not None and len(call.args) > pos and isinstance(call.args[pos], ast.Constant):
            return call.args[pos].value
        return None

    # ------------------------------------------------------------------ resolution
    def is_public(self, f):
        if isinstance(f, ast.Lambda) or f is None:
            return False
        if f.name == "__init__" and self.enclosing_class(f) is not None:
            return True
        for d in f.decorator_list:
            c = chain(d.func if isinstance(d, ast.Call) else d) or ""
            if "public" in c:
                return True
        return False

    def params(self, f):
        a = f.args
        return [x.arg for x in a.posonlyargs + a.args + a.kwonlyargs] + \
            ([a.vararg.arg] if a.vararg else []) + ([a.kwarg.arg] if a.kwarg else [])

    def param_default(self, f, name):
        a = f.args
        pos = a.posonlyargs + a.args
        for p, d in zip(pos[len(pos) - len(a.defaults):], a.defaults):
            if p.arg == name:
                return d
        for p, d in zip(a.kwonlyargs, a.kw_defaults):
            if p.arg == name and d is not None:
                return d
        return None

    def resolve(self, e, func, depth=0, seen=None):
        """Set of URL templates (strings with markers) that expression e can evaluate to."""
        seen = seen if seen is not None else set()
        if depth > MAX_DEPTH or e is None:
            return {OTHER}
        r = self._resolve(e, func, depth, seen)
        return _cap(r) if r else {OTHER}

    def _resolve(self, e, func, depth, seen):
        R = lambda x, f=func: self.resolve(x, f, depth + 1, seen)  # noqa: E731
        if isinstance(e, ast.Constant):
            return {e.value} if isinstance(e.value, str) else ({e.value.decode("utf-8", "replace")} if isinstance(e.value, bytes) else {OTHER})
        if isinstance(e, ast.JoinedStr):
            out = {""}
            for v in e.values:
                out = _concat(out, R(v.value) if isinstance(v, ast.FormattedValue) else R(v))
            return out
        if isinstance(e, ast.FormattedValue):
            return R(e.value)
        if isinstance(e, ast.BinOp) and isinstance(e.op, ast.Add):
            return _concat(R(e.left), R(e.right))
        if isinstance(e, ast.BinOp) and isinstance(e.op, ast.Mod):
            return {re.sub(r"%[-#0 +]*\d*(?:\.\d+)?[sdifr]", OTHER, s) for s in R(e.left)}
        if isinstance(e, ast.IfExp):
            return R(e.body) | R(e.orelse)
        if isinstance(e, ast.BoolOp):
            out = set()
            for v in e.values:
                out |= R(v)
            return out
        if isinstance(e, ast.NamedExpr):
            return R(e.value)
        if isinstance(e, ast.Name):
            return self._resolve_name(e.id, e, func, depth, seen)
        if isinstance(e, ast.Attribute):
            if isinstance(e.value, ast.Name) and e.value.id in ("self", "cls"):
                return self._resolve_self(e.attr, depth, seen)
            return taint(R(e.value))
        if isinstance(e, ast.Subscript):
            out = set()
            for el in self.elements(e.value, func, depth, seen, want="values"):
                out |= R(el[0], el[1])
            if isinstance(e.value, ast.Attribute) and isinstance(e.value.value, ast.Name) and e.value.value.id == "self" \
                    and e.value.attr not in self.class_assign and not out:
                return {STATE}
            return out or taint(R(e.value))
        if isinstance(e, ast.Call):
            return self._resolve_call(e, func, depth, seen)
        return {OTHER}

    def _resolve_call(self, e, func, depth, seen):
        R = lambda x, f=func: self.resolve(x, f, depth + 1, seen)  # noqa: E731
        f = e.func
        if isinstance(f, ast.Attribute):
            if f.attr == "format":
                out = set()
                for tmpl in R(f.value):
                    out |= self._format(tmpl, e, func, depth, seen)
                return out
            if f.attr in ("strip", "rstrip", "lstrip", "lower", "upper", "replace", "encode", "decode") and f.attr != "replace":
                return R(f.value)
            if f.attr == "replace":
                return R(f.value)
            if f.attr == "join" and isinstance(f.value, ast.Constant) and isinstance(f.value.value, str) and e.args \
                    and isinstance(e.args[0], (ast.List, ast.Tuple)):
                sep = f.value.value
                out = {""}
                for i, el in enumerate(e.args[0].elts):
                    out = _concat(out, ({sep} if i else {""}))
                    out = _concat(out, R(el))
                return out
            if f.attr == "get" and e.args:
                out = set()
                for el in self.elements(f.value, func, depth, seen, want="values"):
                    out |= R(el[0], el[1])
                if len(e.args) > 1:
                    out |= R(e.args[1])
                return out or {OTHER}
            if f.attr == "urljoin" and e.args:
                return R(e.args[0])
        if self.web_method(e) or (chain(f) or "").endswith(("exec_prompt", "llm.call", "ai_call")):
            return {OTHER}
        c = chain(f)
        if c in ("str",) and e.args:
            return R(e.args[0])
        if c and c.split(".")[-1] == "urljoin" and e.args:
            return R(e.args[0])
        # a helper defined in this module: its return values
        name = c.split(".")[-1] if c and (c.count(".") == 0 or c.startswith(("self.", "cls."))) else None
        targets = self.lookup_func(name, e, attr="." in c) if name else []
        if targets:
            key = ("ret", name, id(targets[0]))
            if key in seen:
                return {OTHER}
            seen = seen | {key}
            out = set()
            for fd in targets:
                for r in ast.walk(fd):
                    if isinstance(r, ast.Return) and r.value is not None and self.enclosing(r) is fd:
                        out |= self.resolve(r.value, fd, depth + 1, seen)
            return out or {OTHER}
        parts = [R(a) for a in list(e.args) + [k.value for k in e.keywords]]
        if isinstance(f, ast.Attribute):
            parts.append(R(f.value))
        return taint(set().union(*parts)) if parts else {OTHER}

    def _format(self, tmpl, call, func, depth, seen):
        pos = iter(call.args)
        kw = {k.arg: k.value for k in call.keywords if k.arg}
        parts = re.split(r"(\{[^{}]*\})", tmpl)
        out = {""}
        for p in parts:
            if p.startswith("{") and p.endswith("}"):
                key = p[1:-1].split(":")[0].split("!")[0]
                if key == "":
                    v = next(pos, None)
                elif key.isdigit():
                    v = call.args[int(key)] if int(key) < len(call.args) else None
                else:
                    v = kw.get(key)
                out = _concat(out, self.resolve(v, func, depth + 1, seen) if v is not None else {OTHER})
            else:
                out = _concat(out, {p})
        return out

    def _resolve_self(self, attr, depth, seen):
        key = ("self", attr)
        if key in seen:
            return {OTHER}
        seen = seen | {key}
        out = set()
        if attr in self.class_assign:
            for v in self.class_assign[attr]:
                out |= self.resolve(v, None, depth + 1, seen)
        for v, f in self.self_assign.get(attr, []):
            out |= {s.replace(ARG, STATE) for s in self.resolve(v, f, depth + 1, seen)}
        if not out:
            return {STATE} if attr in self.self_fields else {OTHER}
        return out

    def _assignments_in(self, name, f):
        """Value expressions assigned to `name` directly inside function f (not nested functions)."""
        vals, loops = [], []
        body_nodes = ast.walk(f) if f is not None else []
        for n in body_nodes:
            if self.enclosing(n) is not f and not (isinstance(n, (ast.comprehension,)) and self._comp_encl(n) is f):
                continue
            if isinstance(n, ast.Assign):
                for t in n.targets:
                    for el, idx in self._target_names(t):
                        if el == name:
                            vals.append((n.value, idx))
            elif isinstance(n, ast.AnnAssign) and isinstance(n.target, ast.Name) and n.target.id == name and n.value is not None:
                vals.append((n.value, None))
            elif isinstance(n, ast.NamedExpr) and n.target.id == name:
                vals.append((n.value, None))
            elif isinstance(n, (ast.For, ast.AsyncFor, ast.comprehension)):
                for el, idx in self._target_names(n.target):
                    if el == name:
                        loops.append((n.iter, idx))
        return vals, loops

    def _comp_encl(self, comp):
        p = self.parent.get(comp)
        return self.enclosing(p) if p is not None else None

    def _target_names(self, t, idx=None):
        if isinstance(t, ast.Name):
            yield t.id, idx
        elif isinstance(t, (ast.Tuple, ast.List)):
            for i, el in enumerate(t.elts):
                yield from self._target_names(el, i if idx is None else idx)

    def elements(self, container, func, depth, seen, want="values", index=None):
        """(expr, func) pairs a container (list/tuple/set/dict/name/.items()...) can yield."""
        if depth > MAX_DEPTH:
            return []
        c = container
        if isinstance(c, ast.Call) and isinstance(c.func, ast.Attribute) and c.func.attr in ("items", "values", "keys"):
            mode = c.func.attr
            inner = self.elements(c.func.value, func, depth + 1, seen, want="pairs")
            out = []
            for k, v, f in inner:
                if mode == "keys":
                    out.append((k, f))
                elif mode == "values":
                    out.append((v, f))
                else:
                    out.append((v if index == 1 else k, f) if index is not None else (v, f))
            return [(e, f) for e, f in out if e is not None]
        if isinstance(c, ast.Call) and chain(c.func) in ("list", "tuple", "sorted", "reversed", "set", "enumerate") and c.args:
            return self.elements(c.args[0], func, depth + 1, seen, want, index=None if chain(c.func) != "enumerate" else None)
        if isinstance(c, (ast.List, ast.Tuple, ast.Set)):
            out = []
            for el in c.elts:
                if isinstance(el, (ast.Tuple, ast.List)) and index is not None and index < len(el.elts):
                    out.append((el.elts[index], func))
                elif isinstance(el, ast.Starred):
                    out += self.elements(el.value, func, depth + 1, seen, want)
                else:
                    out.append((el, func))
            return out
        if isinstance(c, ast.Dict):
            if want == "pairs":
                return [(k, v, func) for k, v in zip(c.keys, c.values) if k is not None]
            return [(v, func) for v in c.values]
        if isinstance(c, ast.ListComp) or isinstance(c, ast.GeneratorExp):
            return [(c.elt, func)]
        if isinstance(c, ast.DictComp):
            return [(c.key, None, func)] if want == "pairs" else [(c.value, func)]
        if isinstance(c, ast.BinOp) and isinstance(c.op, ast.Add):
            return self.elements(c.left, func, depth + 1, seen, want) + self.elements(c.right, func, depth + 1, seen, want)
        if isinstance(c, ast.Name):
            key = ("cont", c.id, id(func))
            if key in seen:
                return []
            seen = seen | {key}
            f = func
            while True:
                vals, _ = self._assignments_in(c.id, f) if f is not None else ([], [])
                if vals:
                    out = []
                    for v, _i in vals:
                        out += self.elements(v, f, depth + 1, seen, want)
                    return out
                if f is None:
                    break
                f = self.enclosing(f)
            for src in (self.module_assign, self.class_assign):
                if c.id in src:
                    out = []
                    for v in src[c.id]:
                        out += self.elements(v, None, depth + 1, seen, want)
                    return out
            return []
        if isinstance(c, ast.Attribute) and isinstance(c.value, ast.Name) and c.value.id in ("self", "cls"):
            out = []
            for v in self.class_assign.get(c.attr, []):
                out += self.elements(v, None, depth + 1, seen, want)
            for v, f in self.self_assign.get(c.attr, []):
                out += self.elements(v, f, depth + 1, seen, want)
            return out
        return []

    def _resolve_name(self, name, node, func, depth, seen):
        key = ("name", name, id(func))
        if key in seen:
            return {OTHER}
        seen = seen | {key}
        f = func
        while f is not None:
            vals, loops = self._assignments_in(name, f)
            if vals or loops:
                out = set()
                for v, idx in vals:
                    if idx is not None and isinstance(v, (ast.Tuple, ast.List)) and idx < len(v.elts):
                        out |= self.resolve(v.elts[idx], f, depth + 1, seen)
                    elif idx is not None:
                        out |= {OTHER}
                    else:
                        out |= self.resolve(v, f, depth + 1, seen)
                for it, idx in loops:
                    if isinstance(it, ast.Call) and chain(it.func) == "enumerate" and it.args:
                        it, idx = it.args[0], (None if idx == 1 else idx)
                    els = self.elements(it, f, depth + 1, seen, index=idx)
                    if not els:
                        out |= taint(self.resolve(it, f, depth + 1, seen))
                    for el, ef in els:
                        out |= self.resolve(el, ef, depth + 1, seen)
                return out
            if not isinstance(f, ast.Lambda) and name in self.params(f) or isinstance(f, ast.Lambda) and name in [a.arg for a in f.args.args]:
                return self._resolve_param(name, f, depth, seen)
            f = self.enclosing(f)
        if name in self.module_assign:
            out = set()
            for v in self.module_assign[name]:
                out |= self.resolve(v, None, depth + 1, seen)
            return out
        return {OTHER}

    def _resolve_param(self, name, f, depth, seen):
        if isinstance(f, ast.Lambda):
            return {OTHER}
        out = set()
        d = self.param_default(f, name)
        if d is not None:
            out |= self.resolve(d, self.enclosing(f), depth + 1, seen)
        if self.is_public(f):
            return out | {ARG}
        ps = self.params(f)
        offset = 1 if ps and ps[0] in ("self", "cls") else 0
        try:
            pidx = ps.index(name) - offset
        except ValueError:
            return out | {OTHER}
        sites = [(call, caller) for call, caller in self.calls.get(f.name, [])
                 if f in self.lookup_func(f.name, call, attr=isinstance(call.func, ast.Attribute))]
        if not sites:
            return out | {OTHER}
        for call, caller in sites:
            arg = None
            for k in call.keywords:
                if k.arg == name:
                    arg = k.value
            if arg is None and 0 <= pidx < len(call.args) and not any(isinstance(a, ast.Starred) for a in call.args[:pidx + 1]):
                arg = call.args[pidx]
            if arg is not None:
                out |= self.resolve(arg, caller, depth + 1, seen)
        return out or {OTHER}

    # ------------------------------------------------------------------ wrappers and reachability
    def wrapper_of_functions(self):
        """Function node -> set of equivalence wrappers it runs under (transitively through helpers)."""
        seeds = {}
        for n in ast.walk(self.tree):
            if not isinstance(n, ast.Call):
                continue
            c = chain(n.func) or ""
            last = c.split(".")[-1]
            if last not in WRAPPERS or not ("eq_principle" in c or ".vm." in c or c.startswith("gl.") or c == last):
                continue
            kind = WRAPPERS[last]
            if kind == "custom_validator" and len(n.args) < 2 and not any(k.arg == "validator_fn" for k in n.keywords) \
                    and last == "run_nondet":
                kind = "run_nondet_default"
            targets = list(n.args[:1]) + [k.value for k in n.keywords if k.arg in ("leader_fn", "fn")]
            for a in targets:
                for fn in self._callables(a, n):
                    seeds.setdefault(fn, set()).add(kind)
        # propagate down the call graph
        out = {k: set(v) for k, v in seeds.items()}
        changed = True
        while changed:
            changed = False
            for fn, kinds in list(out.items()):
                for callee in self.callees(fn):
                    cur = out.setdefault(callee, set())
                    if not kinds <= cur:
                        cur |= kinds
                        changed = True
        return out

    def _callables(self, a, at):
        if isinstance(a, ast.Lambda):
            return [a]
        c = chain(a)
        if c:
            return self.lookup_func(c.split(".")[-1], at, attr="." in c)
        if isinstance(a, ast.Call):   # functools.partial(fn, ...) and similar
            out = []
            for x in a.args[:1]:
                out += self._callables(x, at)
            return out
        return []

    def callees(self, fn):
        out = []
        for n in ast.walk(fn):
            if isinstance(n, ast.Call):
                c = chain(n.func)
                if c and (c.count(".") == 0 or c.startswith(("self.", "cls.")) and c.count(".") == 1):
                    out += self.lookup_func(c.split(".")[-1], n, attr="." in c)
                for a in list(n.args) + [k.value for k in n.keywords]:   # functions passed as values (callbacks)
                    if isinstance(a, ast.Name) and a.id in self.funcs:
                        out += self.lookup_func(a.id, n)
            elif isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef, ast.Lambda)) and n is not fn:
                out.append(n)
        return out

    def public_methods(self):
        out = {}
        for name, fds in self.funcs.items():
            for fd in fds:
                if self.is_public(fd) and self.enclosing_class(fd) is not None and self.enclosing(fd) is None:
                    out[name] = fd
        return out

    def reachable(self, fn):
        todo, seen = [fn], set()
        while todo:
            f = todo.pop()
            if id(f) in seen:
                continue
            seen.add(id(f))
            todo += self.callees(f)
        return seen


def classify(tmpl):
    """(kind, host) for one URL template; host is None for fully dynamic hosts."""
    t = tmpl.strip()
    if not t or t[0] in MARKERS:
        m = t[0] if t else OTHER
        return ({ARG: "dynamic_arg", STATE: "dynamic_state"}.get(m, "dynamic_other"), None)
    m = re.match(r"^(https?)://", t, re.I)
    if not m:
        return ("not_a_url", None)
    rest = t[m.end():]
    host = re.split(r"[/?#]", rest, maxsplit=1)[0]
    if "@" in host:
        host = host.rsplit("@", 1)[1]
    hl = host.lower()
    if any(x in hl for x in MARKERS):
        # a constant suffix after the last marker, e.g. "\x01.example.com"
        last = max(hl.rfind(x) for x in MARKERS)
        suffix = hl[last + 1:].split(":")[0]
        if suffix.startswith(".") and "." in suffix[1:] and HOST_RE.match(suffix[1:]):
            return ("wildcard", "*" + suffix)
        mk = next(ch for ch in hl if ch in MARKERS)
        return ({ARG: "dynamic_arg", STATE: "dynamic_state"}.get(mk, "dynamic_other"), None)
    hl = hl.split(":")[0].rstrip(".")
    if not hl or not (HOST_RE.match(hl) or re.match(r"^\d+\.\d+\.\d+\.\d+$", hl)):
        return ("not_a_url", None)
    full = not any(x in t for x in MARKERS)
    return ("literal" if full else "template", hl)


def _docstring_nodes(tree):
    out = set()
    for n in ast.walk(tree):
        if isinstance(n, (ast.Module, ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)) and n.body:
            b = n.body[0]
            if isinstance(b, ast.Expr) and isinstance(b.value, ast.Constant) and isinstance(b.value.value, str):
                out.add(id(b.value))
    return out


def scan(src):
    """Everything the study needs from one source. Raises SyntaxError on unparsable code."""
    m = Module(src)
    wrappers = m.wrapper_of_functions()
    sites = []
    for n in ast.walk(m.tree):
        if not isinstance(n, ast.Call):
            continue
        meth = m.web_method(n)
        if not meth:
            continue
        fn = m.enclosing(n)
        tmpls = m.resolve(m.url_arg(n), fn)
        kinds = {}
        for t in tmpls:
            k, h = classify(t)
            kinds.setdefault(k, set())
            if h:
                kinds[k].add(h)
        mode = None
        if meth in ("render", "get_webpage"):
            mode = m.kwarg_const(n, "mode", 1 if meth == "get_webpage" else None) or ("text" if meth == "render" else None)
        verb = meth.upper() if meth in ("get", "post", "delete", "head", "patch") else None
        if meth == "request":
            verb = m.kwarg_const(n, "method") or "GET"
        w = set()
        f = fn
        while f is not None:            # the innermost function under a wrapper decides
            if f in wrappers:
                w = wrappers[f]
                break
            f = m.enclosing(f)
        sites.append({"line": n.lineno, "api": meth, "verb": verb, "mode": mode,
                      "kinds": {k: sorted(v) for k, v in kinds.items()},
                      "wrappers": sorted(w) or ["none_found"], "_fn": fn})
    # URL literals elsewhere in the module: evidence when a site's host could not be traced
    doc = _docstring_nodes(m.tree)
    module_urls = set()
    for n in ast.walk(m.tree):
        if isinstance(n, ast.Constant) and isinstance(n.value, str) and id(n) not in doc and URL_RE.match(n.value.strip()):
            k, h = classify(n.value.strip())
            if h:
                module_urls.add(h)
    # which sites each public method reaches
    site_by_fn = {}
    for i, s in enumerate(sites):
        f = s.pop("_fn")
        while f is not None:
            site_by_fn.setdefault(id(f), []).append(i)
            f = m.enclosing(f)
    methods = {}
    for name, fd in m.public_methods().items():
        reach = m.reachable(fd)
        idx = sorted({i for fid in reach for i in site_by_fn.get(fid, [])})
        methods[name] = idx
    llm = len(re.findall(r"exec_prompt\(|\.llm\.call\(|ai_call\(", src))
    return {"sites": sites, "methods": methods, "module_url_hosts": sorted(module_urls), "llm_calls": llm}
