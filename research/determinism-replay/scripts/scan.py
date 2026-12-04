"""Static determinism-hazard scanner for GenLayer intelligent contracts (Python AST, no execution).

A hazard is a construct whose value can differ between two executions of the SAME deterministic code
with the SAME inputs, or between GenVM builds. Only code outside non-deterministic blocks counts:
functions and lambdas passed to gl.eq_principle.* / gl.vm.run_nondet* / gl.nondet.* wrappers are
nondeterministic by design and are reported separately.

Usage:
  python scan.py DIR_OR_FILE...            -> JSON summary on stdout
  python scan.py --rule-help               -> the rule catalogue
"""
import ast
import json
import os
import sys
from collections import Counter, defaultdict

RULES = {
    "SET_ORDER": "iteration order of a set/frozenset reaches a result or storage (for-loop, list(), tuple(), join, "
                 "json.dumps, indexing after conversion); order of str/bytes members depends on the hash seed",
    "BUILTIN_HASH": "builtin hash() of str/bytes/objects is salted per process (PYTHONHASHSEED)",
    "OBJECT_ID": "id() is a memory address",
    "DEFAULT_REPR": "repr()/str()/f-string of an object instance (self, object(), a user class) can embed a memory "
                    "address (<... object at 0x...>)",
    "RANDOM": "random / secrets / uuid4 / os.urandom used in deterministic code",
    "WALL_CLOCK": "datetime.now/utcnow/today, date.today, time.time/time_ns/monotonic/perf_counter in deterministic code "
                  "(GenVM pins it to the transaction datetime, so it is the submission time, not the execution time)",
    "FLOAT_TEXT": "a float is formatted into text or rounded (str/f-string/format/round/json.dumps of float arithmetic); "
                  "repr of binary floats is exact under GenVM's softfloat, but fragile across implementations",
    "EXC_TEXT": "the text of a caught exception (str(e), f'{e}', e.args) is returned or stored; CPython error "
                "messages change between versions",
    "UNICODE_DB": "unicodedata.* (normalize, category, ...) depends on the Unicode database bundled with the interpreter",
    "ENV_PROBE": "os.environ / os.getenv / platform / sys.version / os.getpid / sys.getsizeof / gc in deterministic code",
    "CONCURRENCY": "threading / asyncio / multiprocessing / concurrent.futures",
}

NONDET_WRAPPERS = {"strict_eq", "prompt_comparative", "prompt_non_comparative", "run_nondet", "run_nondet_unsafe",
                   "run_nondet_default", "spawn_sandbox", "sandbox"}
SET_SINKS_CALLS = {"list", "tuple", "enumerate", "zip", "next", "iter", "str", "repr"}


def _name(n):
    if isinstance(n, ast.Name):
        return n.id
    if isinstance(n, ast.Attribute):
        b = _name(n.value)
        return f"{b}.{n.attr}" if b else n.attr
    return None


class Scanner(ast.NodeVisitor):
    def __init__(self, src):
        self.src = src
        self.hits = []
        self.nondet_hits = []
        self.nondet_fns = set()
        self.stack = []          # enclosing function defs
        self.set_names = [set()]  # per-scope names bound to sets
        self.exc_names = [set()]
        self.float_names = [set()]
        self.obj_names = [set()]    # names bound to instances of user classes / object()
        self.imported = set()       # top-level module names actually imported

    # ---- helpers
    def in_nondet(self):
        return any(f in self.nondet_fns for f in self.stack) or getattr(self, "_lambda_nondet", 0) > 0

    def hit(self, rule, node, detail=""):
        if getattr(self, "_in_print", 0):
            return  # stdout is not part of the result or the state
        rec = {"rule": rule, "line": getattr(node, "lineno", 0), "detail": detail[:80]}
        (self.nondet_hits if self.in_nondet() else self.hits).append(rec)

    def is_set_expr(self, n):
        if isinstance(n, (ast.Set, ast.SetComp)):
            return True
        if isinstance(n, ast.Call) and _name(n.func) in ("set", "frozenset"):
            return True
        if isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute) and n.func.attr in (
                "union", "intersection", "difference", "symmetric_difference") and self.is_set_expr(n.func.value):
            return True
        if isinstance(n, ast.BinOp) and isinstance(n.op, (ast.BitOr, ast.BitAnd, ast.Sub, ast.BitXor)):
            l, r = n.left, n.right
            keys = lambda x: isinstance(x, ast.Call) and isinstance(x.func, ast.Attribute) and x.func.attr in ("keys", "items")
            return self.is_set_expr(l) or self.is_set_expr(r) or (keys(l) and (keys(r) or self.is_set_expr(r)))
        if isinstance(n, ast.Name) and any(n.id in s for s in self.set_names):
            return True
        return False

    def is_float_expr(self, n):
        if isinstance(n, ast.Constant) and isinstance(n.value, float):
            return True
        if isinstance(n, ast.Call) and _name(n.func) in ("float", "math.sqrt", "math.log", "math.exp", "statistics.mean"):
            return True
        if isinstance(n, ast.BinOp) and isinstance(n.op, ast.Div):
            return True
        if isinstance(n, ast.BinOp):
            return self.is_float_expr(n.left) or self.is_float_expr(n.right)
        if isinstance(n, ast.Name) and any(n.id in s for s in self.float_names):
            return True
        return False

    PRIMITIVE_CTORS = {"Address", "u256", "u128", "u64", "u32", "u8", "i256", "i128", "i64", "Decimal", "Fraction",
                       "TreeMap", "DynArray", "Array", "VecDB"}

    def is_object_expr(self, n):
        if isinstance(n, ast.Call):
            f = _name(n.func) or ""
            last = f.split(".")[-1]
            if f == "object":
                return True
            return bool(last) and last[0].isupper() and last not in self.PRIMITIVE_CTORS and "Error" not in last \
                and "." not in f.replace("gl.", "")
        return False

    def is_objectish(self, n):
        if isinstance(n, ast.Name) and (n.id == "self" or any(n.id in s for s in self.obj_names)):
            return True
        return self.is_object_expr(n)

    # ---- scopes
    def _fn(self, node):
        self.stack.append(node.name)
        self.set_names.append(set())
        self.exc_names.append(set())
        self.float_names.append(set())
        self.obj_names.append(set())
        self.generic_visit(node)
        self.stack.pop()
        self.set_names.pop()
        self.exc_names.pop()
        self.float_names.pop()
        self.obj_names.pop()

    visit_FunctionDef = _fn
    visit_AsyncFunctionDef = _fn

    def visit_Assign(self, node):
        for t in node.targets:
            if isinstance(t, ast.Name):
                (self.set_names[-1].add if self.is_set_expr(node.value) else self.set_names[-1].discard)(t.id)
                (self.float_names[-1].add if self.is_float_expr(node.value) else self.float_names[-1].discard)(t.id)
                (self.obj_names[-1].add if self.is_object_expr(node.value) else self.obj_names[-1].discard)(t.id)
        self.generic_visit(node)

    def visit_AnnAssign(self, node):
        if isinstance(node.target, ast.Name) and node.value is not None:
            if self.is_set_expr(node.value):
                self.set_names[-1].add(node.target.id)
            if self.is_float_expr(node.value):
                self.float_names[-1].add(node.target.id)
        self.generic_visit(node)

    def visit_ExceptHandler(self, node):
        if node.name:
            self.exc_names[-1].add(node.name)
        self.generic_visit(node)

    # ---- set order sinks
    def visit_For(self, node):
        if self.is_set_expr(node.iter):
            self.hit("SET_ORDER", node, "for-loop over a set")
        self.generic_visit(node)

    ORDER_FREE = {"sorted", "len", "max", "min", "sum", "any", "all", "set", "frozenset"}

    def _comp(self, node):
        # a generator/list comprehension over a set is harmless when it feeds an order-free reducer
        if not getattr(node, "_order_free", False) and not isinstance(node, ast.SetComp):
            for g in node.generators:
                if self.is_set_expr(g.iter):
                    self.hit("SET_ORDER", g.iter, "comprehension over a set")
        self.generic_visit(node)

    visit_ListComp = visit_GeneratorExp = visit_DictComp = _comp

    def visit_SetComp(self, node):
        self.generic_visit(node)

    def visit_Lambda(self, node):
        self.generic_visit(node)

    def visit_Call(self, node):
        fn = _name(node.func) or ""
        last = fn.split(".")[-1]
        if fn in self.ORDER_FREE or (isinstance(node.func, ast.Attribute) and node.func.attr in ("update", "issubset", "issuperset")):
            for a in node.args:
                if isinstance(a, (ast.GeneratorExp, ast.ListComp)):
                    a._order_free = True
        # register nondet callables
        if last in NONDET_WRAPPERS or fn.startswith("gl.nondet") or ".nondet." in fn:
            for a in list(node.args) + [k.value for k in node.keywords]:
                if isinstance(a, ast.Name):
                    self.nondet_fns.add(a.id)
                if isinstance(a, ast.Lambda):
                    self._lambda_nondet = getattr(self, "_lambda_nondet", 0) + 1
                    self.visit(a)
                    self._lambda_nondet -= 1
        # set order
        if (last in SET_SINKS_CALLS or fn in ("json.dumps",) or (isinstance(node.func, ast.Attribute) and node.func.attr == "join")) \
                and node.args and self.is_set_expr(node.args[0]) and fn not in ("sorted", "len", "max", "min", "sum", "any", "all"):
            self.hit("SET_ORDER", node, f"{last or 'join'}() of a set")
        if fn == "hash":
            self.hit("BUILTIN_HASH", node)
        if fn == "id":
            self.hit("OBJECT_ID", node)
        if fn in ("repr", "str") and node.args and self.is_objectish(node.args[0]):
            self.hit("DEFAULT_REPR", node, f"{fn}() of an object")
        mod = fn.split(".")[0]
        seeded_rng = fn == "random.Random" and (node.args or node.keywords)   # an explicitly seeded generator is deterministic
        if ((mod in ("random", "secrets") and mod in self.imported and not seeded_rng)
                or fn in ("uuid.uuid4", "uuid.uuid1", "os.urandom") or (fn in ("uuid4", "uuid1", "urandom") and fn in self.imported)):
            self.hit("RANDOM", node, fn)
        if fn.endswith(("datetime.now", "datetime.utcnow", "datetime.today", "date.today")) or fn in (
                "time.time", "time.time_ns", "time.monotonic", "time.perf_counter", "time.localtime", "time.gmtime"):
            self.hit("WALL_CLOCK", node, fn)
        if fn.startswith("unicodedata.") and "unicodedata" in self.imported:
            self.hit("UNICODE_DB", node, fn)
        if fn in ("os.getenv", "os.getpid", "sys.getsizeof", "gc.collect", "sys.getrefcount") or (
                fn.startswith("platform.") and "platform" in self.imported):
            self.hit("ENV_PROBE", node, fn)
        if fn == "print":
            self._in_print = getattr(self, "_in_print", 0) + 1
            self.generic_visit(node)
            self._in_print -= 1
            return
        if (fn in ("str", "repr", "format") or (fn == "round" and len(node.args) > 1)) and node.args \
                and self.is_float_expr(node.args[0]):
            self.hit("FLOAT_TEXT", node, f"{fn}() of a float")
        if fn == "json.dumps" and node.args and self.is_float_expr(node.args[0]):
            self.hit("FLOAT_TEXT", node, "json.dumps of a float")
        if fn in ("str", "repr") and node.args and isinstance(node.args[0], ast.Name) and any(node.args[0].id in s for s in self.exc_names):
            self.hit("EXC_TEXT", node, f"{fn}(exception)")
        self.generic_visit(node)

    def visit_FormattedValue(self, node):
        v = node.value
        if isinstance(v, ast.Name) and any(v.id in s for s in self.exc_names):
            self.hit("EXC_TEXT", node, "f-string of exception")
        elif self.is_float_expr(v):
            self.hit("FLOAT_TEXT", node, "f-string of a float")
        if self.is_objectish(v):
            self.hit("DEFAULT_REPR", node, "f-string of an object")
        self.generic_visit(node)

    def visit_Attribute(self, node):
        fn = _name(node) or ""
        if fn in ("os.environ", "sys.version", "sys.version_info", "sys.platform"):
            self.hit("ENV_PROBE", node, fn)
        if isinstance(node.value, ast.Name) and node.attr == "args" and any(node.value.id in s for s in self.exc_names):
            self.hit("EXC_TEXT", node, "exception.args")
        self.generic_visit(node)

    def visit_Import(self, node):
        for a in node.names:
            self.imported.add((a.asname or a.name).split(".")[0])
            if a.name.split(".")[0] in ("threading", "asyncio", "multiprocessing", "concurrent"):
                self.hit("CONCURRENCY", node, a.name)
        self.generic_visit(node)

    def visit_ImportFrom(self, node):
        for a in node.names:
            if (node.module or "") in ("uuid", "os") and a.name in ("uuid4", "uuid1", "urandom"):
                self.imported.add(a.asname or a.name)
        if (node.module or "").split(".")[0] in ("threading", "asyncio", "multiprocessing", "concurrent"):
            self.hit("CONCURRENCY", node, node.module)
        self.generic_visit(node)


def _collect_nondet_names(tree):
    names = set()
    for n in ast.walk(tree):
        if isinstance(n, ast.Call):
            fn = _name(n.func) or ""
            if fn.split(".")[-1] in NONDET_WRAPPERS or ".nondet." in fn or fn.startswith("gl.nondet"):
                for a in list(n.args) + [k.value for k in n.keywords]:
                    if isinstance(a, ast.Name):
                        names.add(a.id)
                    if isinstance(a, ast.Attribute) and isinstance(a.value, ast.Name) and a.value.id == "self":
                        names.add(a.attr)
    return names


def scan_source(src):
    try:
        tree = ast.parse(src)
    except SyntaxError as e:
        return {"parse_error": str(e)[:120]}
    s = Scanner(src)
    s.nondet_fns = _collect_nondet_names(tree)
    for n in ast.walk(tree):   # module imports anywhere count (contracts often import inside functions)
        if isinstance(n, ast.Import):
            s.imported.update((a.asname or a.name).split(".")[0] for a in n.names)
    s.visit(tree)
    # a nondet wrapper's own body may also call helper methods; those helpers are not traced (limit)
    return {"hits": s.hits, "nondet_hits": s.nondet_hits}


def summarise(paths):
    files = []
    for p in paths:
        if os.path.isdir(p):
            files += [os.path.join(p, f) for f in sorted(os.listdir(p)) if f.endswith(".py")]
        else:
            files.append(p)
    per_rule_sources, per_rule_sites, nondet_rule_sources = Counter(), Counter(), Counter()
    any_hazard, parse_errors, examples = 0, 0, defaultdict(list)
    per_file = {}
    for f in files:
        r = scan_source(open(f, errors="replace").read())
        if "parse_error" in r:
            parse_errors += 1
            continue
        rules = Counter(h["rule"] for h in r["hits"])
        per_file[os.path.basename(f)] = {"det": dict(rules), "nondet": dict(Counter(h["rule"] for h in r["nondet_hits"]))}
        for k, v in rules.items():
            per_rule_sources[k] += 1
            per_rule_sites[k] += v
        for k in {h["rule"] for h in r["nondet_hits"]}:
            nondet_rule_sources[k] += 1
        if rules:
            any_hazard += 1
    return {"sources": len(files), "parse_errors": parse_errors, "with_any_det_hazard": any_hazard,
            "sources_per_rule": dict(per_rule_sources), "sites_per_rule": dict(per_rule_sites),
            "sources_with_rule_only_inside_nondet": dict(nondet_rule_sources), "per_file": per_file}


if __name__ == "__main__":
    if "--rule-help" in sys.argv:
        print(json.dumps(RULES, indent=1))
    else:
        print(json.dumps(summarise(sys.argv[1:]), indent=1))
