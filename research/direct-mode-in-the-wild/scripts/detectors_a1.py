"""Amendment 1 (post-run, see PREREGISTRATION.md): the frozen detectors.py with three implementation
fixes and nothing else. B1: own_nodes() skipped nested functions only below the top level of a body,
so a nested def or class written directly in a method body was read as the method's own code.
B2: R20 read any name `platform` as the platform module; it now requires `import platform`.
B3: R21 treated a multi-line JSON header (`# {` / `#   "Depends": ...` / `# }`) as header plus a
second comment line; the header now ends where its braces balance.

AST detectors for the Direct Mode divergences measured in ../direct-mode-fidelity (R01-R21).

One detector per statically detectable mechanism. Each finding is a dict
    {"rule": "R03", "line": 42, "func": "get_score", "note": "return annotation float"}
`scan(source)` returns {"findings": [...], "runner": <Depends runner string or None>} or raises SyntaxError.

A finding means the contract is EXPOSED: a Direct Mode test of that code can pass, or see a different
value, while GenVM fails or behaves differently. It does not mean the deployed contract is broken.

Rule summary (mechanism ids follow ../direct-mode-fidelity/README.md):
  R01 public write method: a storage write precedes a raise/assert in the same body (Direct keeps the write)
  R02 sys.exit / exit / quit / os._exit / raise SystemExit
  R03 public method returns a value calldata cannot encode (float/set/frozenset/complex annotation, or a
      statically float/set/non-str-key dict return expression)
  R04 public method returns a tuple, TreeMap, DynArray or storage dataclass (Direct gives the object,
      GenVM a list/dict)
  R05 self-recursive function, or sys.setrecursionlimit (Direct's limit is 100000)
  R06 builtin hash(), the random module, or order taken from a set
  R07 a clock that warp() does not move: time.time/time_ns/monotonic/perf_counter/localtime/gmtime/ctime,
      datetime.utcnow, date.today, datetime.today
  R08 a method of the contract class with no gl.public decorator and a public-looking name, or @gl.private
  R09 a public method that is not payable reads gl.message.value
  R10 a @gl.public.view method writes storage
  R12 response .headers read in a contract that uses gl.nondet.web
  R13 web.render (or gl.get_webpage) in text mode (the default)
  R14 a nondet call (web/exec_prompt) directly in a public method body, outside any nested function/lambda
  R16 exec_prompt without response_format="json" (a JSON-looking mocked reply changes type in Direct)
  R18 a leader function returns a value calldata cannot encode
  R19 a leader function writes storage
  R20 host-environment access: sys.platform, platform module, open(), os.environ/getenv/path/listdir,
      threading/_thread/multiprocessing/concurrent.futures/subprocess/socket imports
  R21 a comment line directly under the "# { "Depends": ... }" header
  RX  (supplementary, the error-text row) a public method raises a non-UserError exception or asserts
      with a message: Direct's expect_revert matches the text, GenVM keeps only exit_code 1
"""
import ast
import re

RULES = ["R01", "R02", "R03", "R04", "R05", "R06", "R07", "R08", "R09", "R10",
         "R12", "R13", "R14", "R16", "R18", "R19", "R20", "R21"]
SUPPLEMENTARY = ["RX"]

MUTATORS = {"append", "extend", "insert", "pop", "remove", "clear", "update", "setdefault", "popitem",
            "add", "discard", "sort", "reverse", "__setitem__", "__delitem__", "appendleft", "popleft"}
UNENCODABLE_NAMES = {"float", "set", "frozenset", "complex"}
TUPLE_LIKE = {"tuple", "Tuple", "TreeMap", "DynArray"}
NONDET_ATTRS = {"get", "request", "render", "post", "put", "patch", "delete", "head", "exec_prompt"}
WRAPPER_SUFFIXES = ("vm.run_nondet", "vm.run_nondet_unsafe", "eq_principle.strict_eq",
                    "eq_principle.prompt_comparative", "eq_principle.prompt_non_comparative",
                    "eq_principle_strict_eq", "eq_principle_prompt_comparative",
                    "eq_principle_prompt_non_comparative", "vm.spawn_sandbox")
CLOCKS = {"time.time", "time.time_ns", "time.monotonic", "time.monotonic_ns", "time.perf_counter",
          "time.perf_counter_ns", "time.localtime", "time.gmtime", "time.ctime",
          "datetime.utcnow", "datetime.datetime.utcnow", "date.today", "datetime.date.today",
          "datetime.today", "datetime.datetime.today", "dt.utcnow", "dt.datetime.utcnow"}
HOST_IMPORTS = {"threading", "_thread", "multiprocessing", "concurrent", "subprocess", "socket", "platform"}
USER_ERRORS = {"UserError"}
HEADER_RE = re.compile(r'^\s*#.*"Depends"')
RUNNER_RE = re.compile(r'"Depends"\s*:\s*"([^"]+)"')


def U(node):
    try:
        return ast.unparse(node)
    except Exception:
        return ""


def dec_kind(fn):
    """'write', 'payable', 'view', 'public', 'private' or None, from a method's decorators."""
    kinds = []
    for d in fn.decorator_list:
        s = U(d.func if isinstance(d, ast.Call) else d)
        if re.search(r"(^|\.)public\.write\.payable$", s):
            kinds.append("payable")
        elif re.search(r"(^|\.)public\.write$", s):
            kinds.append("write")
        elif re.search(r"(^|\.)public\.view$", s):
            kinds.append("view")
        elif re.search(r"(^|\.)public$", s):
            kinds.append("public")
        elif re.search(r"(^|\.)private$", s):
            kinds.append("private")
    for k in ("payable", "write", "view", "public", "private"):
        if k in kinds:
            return k
    return None


def is_contract_class(c):
    for b in c.bases:
        s = U(b)
        if s == "gl.Contract" or s.endswith(".Contract") or s == "Contract":
            return True
    return False


def self_root(node):
    """True if an assignment target / call receiver is rooted at self.<attr>."""
    while isinstance(node, (ast.Subscript, ast.Attribute)):
        if isinstance(node, ast.Attribute) and isinstance(node.value, ast.Name) and node.value.id == "self":
            return True
        node = node.value
    return False


def storage_writes(body_nodes):
    """Line numbers of storage writes under the given nodes (nested functions included)."""
    out = []
    for top in body_nodes:
        for n in ast.walk(top):
            if isinstance(n, (ast.Assign, ast.AugAssign, ast.AnnAssign)):
                tgts = n.targets if isinstance(n, ast.Assign) else [n.target]
                for t in tgts:
                    elts = t.elts if isinstance(t, (ast.Tuple, ast.List)) else [t]
                    if any(self_root(e) for e in elts):
                        out.append(n.lineno)
                        break
            elif isinstance(n, ast.Delete):
                if any(self_root(t) for t in n.targets):
                    out.append(n.lineno)
            elif isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute) and n.func.attr in MUTATORS:
                if self_root(n.func.value):
                    out.append(n.lineno)
    return out


def own_nodes(fn):
    """Walk a function body without entering nested functions, lambdas or classes."""
    stack = [n for n in fn.body if not isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef))]
    while stack:
        n = stack.pop()
        yield n
        for c in ast.iter_child_nodes(n):
            if not isinstance(c, (ast.FunctionDef, ast.AsyncFunctionDef, ast.Lambda, ast.ClassDef)):
                stack.append(c)


def ann_names(ann):
    if ann is None:
        return set()
    return {n.id for n in ast.walk(ann) if isinstance(n, ast.Name)} | \
           {n.attr for n in ast.walk(ann) if isinstance(n, ast.Attribute)} | \
           ({ann.value} if isinstance(ann, ast.Constant) and isinstance(ann.value, str) else set())


def ann_str_names(ann):
    """Names in an annotation, including string annotations."""
    names = ann_names(ann)
    if isinstance(ann, ast.Constant) and isinstance(ann.value, str):
        try:
            names |= ann_names(ast.parse(ann.value, mode="eval").body)
        except SyntaxError:
            pass
    return names


def unencodable_expr(e, depth=0):
    """Reason string if the expression is statically a value calldata cannot encode, else None."""
    if depth > 4 or e is None:
        return None
    if isinstance(e, ast.Constant) and isinstance(e.value, float):
        return "float literal"
    if isinstance(e, ast.Call) and isinstance(e.func, ast.Name):
        if e.func.id == "float":
            return "float()"
        if e.func.id in ("set", "frozenset"):
            return e.func.id + "()"
        if e.func.id == "round" and len(e.args) == 2:
            return "round(x, n)"
    if isinstance(e, ast.BinOp) and isinstance(e.op, ast.Div):
        return "true division"
    if isinstance(e, (ast.Set, ast.SetComp)):
        return "set"
    if isinstance(e, ast.Dict):
        for k in e.keys:
            if isinstance(k, ast.Constant) and not isinstance(k.value, str):
                return "dict key not str"
        for v in e.values:
            r = unencodable_expr(v, depth + 1)
            if r:
                return "dict value: " + r
    if isinstance(e, (ast.List, ast.Tuple)):
        for v in e.elts:
            r = unencodable_expr(v, depth + 1)
            if r:
                return "element: " + r
    return None


def call_name(n):
    return U(n.func) if isinstance(n, ast.Call) else ""


def is_nondet_call(n):
    if not isinstance(n, ast.Call):
        return False
    s = U(n.func)
    if s in ("gl.get_webpage", "gl.exec_prompt"):
        return True
    if isinstance(n.func, ast.Attribute) and n.func.attr in NONDET_ATTRS and "nondet" in s:
        return True
    return False


def is_exec_prompt(n):
    if not isinstance(n, ast.Call):
        return False
    s = U(n.func)
    return s.endswith("exec_prompt") and ("nondet" in s or s == "gl.exec_prompt")


def is_wrapper(n):
    return isinstance(n, ast.Call) and U(n.func).endswith(WRAPPER_SUFFIXES)


class Scanner:
    def __init__(self, src):
        self.src = src
        self.tree = ast.parse(src)
        self.f = []
        self.parents = {}
        for p in ast.walk(self.tree):
            for c in ast.iter_child_nodes(p):
                self.parents[c] = p

    def add(self, rule, line, func, note):
        self.f.append({"rule": rule, "line": int(line), "func": func, "note": note})

    def enclosing_def(self, node):
        p = self.parents.get(node)
        while p is not None and not isinstance(p, (ast.FunctionDef, ast.AsyncFunctionDef, ast.Lambda)):
            p = self.parents.get(p)
        return p

    def fname(self, node):
        d = self.enclosing_def(node)
        while isinstance(d, ast.Lambda):
            d = self.enclosing_def(d)
        return d.name if d is not None else "<module>"

    # ---------------------------------------------------------------- module-level facts
    def collect(self):
        self.classes = [c for c in ast.walk(self.tree) if isinstance(c, ast.ClassDef)]
        self.contracts = [c for c in self.classes if is_contract_class(c)]
        self.dataclasses = set()
        for c in self.classes:
            for d in c.decorator_list:
                s = U(d)
                if "dataclass" in s or "allow_storage" in s:
                    self.dataclasses.add(c.name)
        self.fields = {}
        for c in self.contracts:
            for st in c.body:
                if isinstance(st, ast.AnnAssign) and isinstance(st.target, ast.Name):
                    self.fields[st.target.id] = ann_str_names(st.annotation)
        self.methods = []   # (class, fn, kind)
        for c in self.contracts:
            for st in c.body:
                if isinstance(st, (ast.FunctionDef, ast.AsyncFunctionDef)):
                    self.methods.append((c, st, dec_kind(st)))
        self.imports_platform = any(
            (isinstance(n, ast.Import) and any(a.name == "platform" and a.asname is None for a in n.names))
            for n in ast.walk(self.tree))
        self.uses_web = "nondet.web" in self.src or "get_webpage" in self.src or "web.request" in self.src

    def leader_functions(self):
        """(node, name) of every function passed as the leader (first) argument of a nondet wrapper."""
        out = []
        defs = {}
        for n in ast.walk(self.tree):
            if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef)):
                defs.setdefault(n.name, []).append(n)
        mdefs = {fn.name: fn for _, fn, _ in self.methods}
        for n in ast.walk(self.tree):
            if not is_wrapper(n):
                continue
            arg = n.args[0] if n.args else None
            if arg is None:
                for kw in n.keywords:
                    if kw.arg in ("leader_fn", "fn"):
                        arg = kw.value
            if isinstance(arg, ast.Lambda):
                out.append((arg, "<lambda>"))
            elif isinstance(arg, ast.Name) and arg.id in defs:
                # nearest definition: one inside the same enclosing function if any, else any
                encl = self.enclosing_def(n)
                cands = [d for d in defs[arg.id] if self.enclosing_def(d) is encl] or defs[arg.id]
                out.append((cands[0], arg.id))
            elif isinstance(arg, ast.Attribute) and isinstance(arg.value, ast.Name) and arg.value.id == "self" \
                    and arg.attr in mdefs:
                out.append((mdefs[arg.attr], arg.attr))
        seen, uniq = set(), []
        for node, name in out:
            if id(node) not in seen:
                seen.add(id(node))
                uniq.append((node, name))
        return uniq

    # ---------------------------------------------------------------- rules
    def run(self):
        self.collect()
        public = [(c, fn, k) for c, fn, k in self.methods if k in ("write", "payable", "view", "public")]
        # R01
        for c, fn, k in public:
            if k not in ("write", "payable", "public"):
                continue
            writes = storage_writes(fn.body)
            raises = [n.lineno for n in own_nodes(fn) if isinstance(n, (ast.Raise, ast.Assert))]
            if writes and raises and min(writes) < max(raises):
                self.add("R01", min(writes), fn.name, f"write at {min(writes)} before raise/assert at {max(raises)}")
        for n in ast.walk(self.tree):
            # R02
            if isinstance(n, ast.Call) and U(n.func) in ("sys.exit", "exit", "quit", "os._exit"):
                self.add("R02", n.lineno, self.fname(n), U(n.func))
            if isinstance(n, ast.Raise) and n.exc is not None and U(n.exc).split("(")[0] in ("SystemExit", "sys.SystemExit"):
                self.add("R02", n.lineno, self.fname(n), "raise SystemExit")
            # R06
            if isinstance(n, ast.Call) and isinstance(n.func, ast.Name) and n.func.id == "hash":
                self.add("R06", n.lineno, self.fname(n), "hash()")
            if isinstance(n, ast.Call) and U(n.func).startswith("random."):
                self.add("R06", n.lineno, self.fname(n), U(n.func))
            if isinstance(n, (ast.Import, ast.ImportFrom)):
                mods = [a.name for a in n.names] if isinstance(n, ast.Import) else [n.module or ""]
                for m in mods:
                    root = m.split(".")[0]
                    if root == "random":
                        self.add("R06", n.lineno, "<module>", "import random")
                    if root in HOST_IMPORTS:
                        self.add("R20", n.lineno, self.fname(n), "import " + m)
            iters = []
            if isinstance(n, (ast.For, ast.AsyncFor)):
                iters.append(n.iter)
            if isinstance(n, (ast.ListComp, ast.GeneratorExp, ast.DictComp)):
                iters += [g.iter for g in n.generators]
            if isinstance(n, ast.Call) and U(n.func) in ("list", "tuple", "str.join", "enumerate", "next", "iter") or \
                    (isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute) and n.func.attr == "join"):
                iters += list(n.args[:1])
            for it in iters:
                if isinstance(it, (ast.Set, ast.SetComp)) or \
                        (isinstance(it, ast.Call) and isinstance(it.func, ast.Name) and it.func.id in ("set", "frozenset")):
                    self.add("R06", n.lineno, self.fname(n), "order taken from a set")
            # R07
            if isinstance(n, ast.Call) and U(n.func) in CLOCKS:
                self.add("R07", n.lineno, self.fname(n), U(n.func))
            # R05 (setrecursionlimit)
            if isinstance(n, ast.Call) and U(n.func) == "sys.setrecursionlimit":
                self.add("R05", n.lineno, self.fname(n), "sys.setrecursionlimit")
            # R12
            if isinstance(n, ast.Attribute) and n.attr == "headers" and self.uses_web and isinstance(n.ctx, ast.Load):
                self.add("R12", n.lineno, self.fname(n), ".headers")
            # R13
            if isinstance(n, ast.Call):
                s = U(n.func)
                if (s.endswith("web.render") and "nondet" in s) or s == "gl.get_webpage":
                    mode = [kw.value for kw in n.keywords if kw.arg == "mode"]
                    if not mode or (isinstance(mode[0], ast.Constant) and mode[0].value == "text"):
                        self.add("R13", n.lineno, self.fname(n), s + (" mode=text" if mode else " (default mode text)"))
            # R16
            if is_exec_prompt(n):
                rf = [kw.value for kw in n.keywords if kw.arg == "response_format"]
                if not (rf and isinstance(rf[0], ast.Constant) and rf[0].value == "json"):
                    if not any(kw.arg is None for kw in n.keywords):
                        self.add("R16", n.lineno, self.fname(n), "exec_prompt without response_format='json'")
            # R20
            if isinstance(n, ast.Attribute) and U(n) == "sys.platform":
                self.add("R20", n.lineno, self.fname(n), "sys.platform")
            if isinstance(n, ast.Call):
                s = U(n.func)
                if (isinstance(n.func, ast.Name) and n.func.id == "open") or s in ("os.getenv", "os.listdir") \
                        or s.startswith("os.path.") or (s.startswith("platform.") and self.imports_platform):
                    self.add("R20", n.lineno, self.fname(n), s)
            if isinstance(n, ast.Attribute) and U(n) == "os.environ":
                self.add("R20", n.lineno, self.fname(n), "os.environ")
        # R05 self-recursion
        for n in ast.walk(self.tree):
            if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef)):
                cls = self.parents.get(n)
                for m in own_nodes(n):
                    if isinstance(m, ast.Call):
                        s = U(m.func)
                        if (not isinstance(cls, ast.ClassDef) and s == n.name) or \
                                (isinstance(cls, ast.ClassDef) and s == "self." + n.name):
                            self.add("R05", m.lineno, n.name, "self-recursive call")
                            break
        # R03 / R04 / R09 / R10 / R14 / R08 / RX
        for c, fn, k in self.methods:
            if k is None and not fn.name.startswith("_"):
                self.add("R08", fn.lineno, fn.name, "no gl.public decorator")
            if k == "private":
                self.add("R08", fn.lineno, fn.name, "@gl.private")
            if k not in ("write", "payable", "view", "public"):
                continue
            names = ann_str_names(fn.returns)
            bad = names & UNENCODABLE_NAMES
            if bad:
                self.add("R03", fn.lineno, fn.name, "return annotation " + ",".join(sorted(bad)))
            else:
                for n in own_nodes(fn):
                    if isinstance(n, ast.Return):
                        r = unencodable_expr(n.value)
                        if r:
                            self.add("R03", n.lineno, fn.name, "returns " + r)
                            break
            tl = names & TUPLE_LIKE
            if tl:
                self.add("R04", fn.lineno, fn.name, "return annotation " + ",".join(sorted(tl)))
            else:
                for n in own_nodes(fn):
                    if isinstance(n, ast.Return) and n.value is not None:
                        v = n.value
                        if isinstance(v, ast.Tuple):
                            self.add("R04", n.lineno, fn.name, "returns a tuple")
                            break
                        if isinstance(v, ast.Attribute) and isinstance(v.value, ast.Name) and v.value.id == "self" \
                                and v.attr in self.fields:
                            fa = self.fields[v.attr]
                            hit = fa & ({"TreeMap", "DynArray"} | self.dataclasses)
                            if hit:
                                self.add("R04", n.lineno, fn.name, f"returns storage field of type {sorted(hit)[0]}")
                                break
            if k != "payable":
                for n in own_nodes(fn):
                    if isinstance(n, ast.Attribute) and n.attr == "value" and U(n).endswith("message.value"):
                        self.add("R09", n.lineno, fn.name, "reads message.value in a non-payable method")
                        break
            if k == "view":
                w = storage_writes(fn.body)
                if w:
                    self.add("R10", w[0], fn.name, "view writes storage")
            for n in own_nodes(fn):
                if is_nondet_call(n):
                    self.add("R14", n.lineno, fn.name, U(n.func) + " outside a nondet block")
                    break
            for n in own_nodes(fn):
                if isinstance(n, ast.Raise) and n.exc is not None:
                    name = U(n.exc.func if isinstance(n.exc, ast.Call) else n.exc).split(".")[-1]
                    if name not in USER_ERRORS and isinstance(n.exc, ast.Call) and n.exc.args:
                        self.add("RX", n.lineno, fn.name, f"raise {name}(...)")
                        break
                if isinstance(n, ast.Assert) and n.msg is not None:
                    self.add("RX", n.lineno, fn.name, "assert with message")
                    break
        # R18 / R19
        for node, name in self.leader_functions():
            if isinstance(node, ast.Lambda):
                r = unencodable_expr(node.body)
                if r:
                    self.add("R18", node.lineno, self.fname(node), "leader lambda returns " + r)
                w = storage_writes([node.body])
                if w:
                    self.add("R19", w[0], self.fname(node), "leader lambda writes storage")
                continue
            bad = ann_str_names(node.returns) & UNENCODABLE_NAMES
            if bad:
                self.add("R18", node.lineno, name, "leader return annotation " + ",".join(sorted(bad)))
            else:
                for n in own_nodes(node):
                    if isinstance(n, ast.Return):
                        r = unencodable_expr(n.value)
                        if r:
                            self.add("R18", n.lineno, name, "leader returns " + r)
                            break
            w = storage_writes(node.body)
            if w:
                self.add("R19", w[0], name, "leader writes storage")
        # R21
        lines = self.src.splitlines()
        for i, ln in enumerate(lines[:3]):
            if HEADER_RE.match(ln):
                # the header is the comment block from its opening "{" to the line where the braces balance
                start = i if "{" in ln else max(0, i - 1)
                depth, end = 0, None
                for j in range(start, min(len(lines), start + 20)):
                    if not lines[j].lstrip().startswith("#"):
                        break
                    depth += lines[j].count("{") - lines[j].count("}")
                    if depth <= 0 and "{" in "".join(lines[start:j + 1]):
                        end = j
                        break
                if end is None:
                    end = i
                if end + 1 < len(lines) and lines[end + 1].lstrip().startswith("#"):
                    self.add("R21", end + 2, "<module>", "comment line under the Depends header")
                break
        return self.f


def runner_of(src):
    for ln in src.splitlines()[:3]:
        m = RUNNER_RE.search(ln)
        if m:
            return m.group(1)
    return None


def scan(src):
    s = Scanner(src)
    return {"findings": s.run(), "runner": runner_of(src)}


def rules_hit(src):
    return sorted({f["rule"] for f in scan(src)["findings"]})
