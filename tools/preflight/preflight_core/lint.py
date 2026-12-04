"""Offline lint: find equivalence-principle patterns that the benchmark showed cause
disagreement, extra rounds or accepted-but-unusable output.

Reads the contract with Python's `ast` module. Nothing is imported or executed and nothing is
sent anywhere. It complements `genvm-lint` (structure, storage types, nondet calls outside a
principle block): preflight only asks "will validators agree on this, and is what they agree
on usable?".

The analysis is a heuristic over source text. It follows calls to functions defined in the
same file (any depth) and recognises the SDK names `gl.eq_principle.strict_eq`,
`prompt_comparative`, `prompt_non_comparative`, `gl.vm.run_nondet` and `run_nondet_unsafe`.
"""
import ast
import re
from dataclasses import asdict, dataclass, field

from . import evidence

HIGH, MEDIUM, LOW = "high", "medium", "low"
SEVERITY_ORDER = {HIGH: 0, MEDIUM: 1, LOW: 2}

PRINCIPLES = ("strict_eq", "prompt_comparative", "prompt_non_comparative",
              "run_nondet", "run_nondet_unsafe")
LLM_CALLS = ("exec_prompt",)
WEB_CALLS = ("get", "post", "request", "render")          # gl.nondet.web.<x>
COARSEN_NAMES = re.compile(r"(round|sig|bucket|coarse|canon|normal|quantiz|tolerance|bps|floor)",
                           re.I)
FREE_TEXT_KEYS = re.compile(r"\b(quote|summary|reason|reasoning|explanation|text|answer|"
                            r"rationale|comment|description|sentence)\b", re.I)
LOOSE_CRITERIA = re.compile(r"\b(reasonable|plausible|appropriate|acceptable|sensible|any)\b",
                            re.I)
SHORT_ANSWER = re.compile(r"(\bone word\b|\bsingle word\b|\bexactly one\b|\bonly the (word|label|"
                          r"category|number|name)\b|\breply with (only|just)\b|\bone of:)", re.I)
NUMERIC_PRINCIPLE = re.compile(r"(\d+(\.\d+)?\s*%|\bnumbers?\b|\bprice|\bwithin\b|\btolerance\b)",
                               re.I)


@dataclass
class Finding:
    rule: str
    severity: str
    line: int
    method: str
    principle: str
    title: str
    why: str
    evidence: str
    fix: str
    measured: bool
    function: str = ""
    extra: dict = field(default_factory=dict)

    def as_dict(self):
        return asdict(self)


RULES = {
    "PF101": dict(severity=HIGH, fact="strict_free_text", measured=True,
                  title="strict_eq on free LLM text: validators will not agree",
                  fix="Return a canonical value instead (a label from a fixed list, a number, a "
                      "hash of normalised text), or keep the text and judge it with "
                      "gl.vm.run_nondet and a validator written in code (length, allowed words, "
                      "facts present in the source)."),
    "PF102": dict(severity=MEDIUM, fact="strict_raw_number", measured=True,
                  title="strict_eq on a raw web value: about 1 in 4 round-1 disagreements",
                  fix="Coarsen the value before comparing (round to the precision you need), or "
                      "use gl.vm.run_nondet with a validator that re-reads the value and accepts "
                      "a tolerance, e.g. abs(leader - mine) * 10000 <= mine * 50 for 0.5%."),
    "PF103": dict(severity=HIGH, fact=None, measured=False,
                  title="strict_eq on a whole web response: any changing byte splits the vote",
                  fix="Parse the response and return only the field you need, in canonical "
                      "form. A page or JSON body usually carries timestamps, request ids or "
                      "ordering that differ between validators."),
    "PF104": dict(severity=LOW, fact="llm_judge_numbers", measured=True,
                  title="LLM judge on a number: code is as reliable and faster",
                  fix="Compare the number in code with gl.vm.run_nondet and an explicit "
                      "tolerance; keep the LLM judge for what code cannot check."),
    "PF105": dict(severity=MEDIUM, fact="judge_passes_unparseable", measured=True,
                  title="Judge-accepted output is used without a check in code",
                  fix="Parse and validate the accepted output in deterministic code before you "
                      "return or store it (type, length, allowed values, strip any '<think>' "
                      "block). Consensus means the judges agreed on meaning, not on format."),
    "PF106": dict(severity=LOW, fact="noncomparative_drift", measured=True,
                  title="Loose non-comparative criteria: the accepted answer can drift",
                  fix="Make the criteria decide one answer ('the single best category; if two "
                      "fit, the first in this order: ...'), or return a label and use strict_eq."),
    "PF107": dict(severity=MEDIUM, fact="strict_quote", measured=True,
                  title="strict_eq on a structured LLM answer that carries free text",
                  fix="Compare only the fact (e.g. the number of days) with strict_eq, and check "
                      "the free-text field in code (e.g. the quote occurs verbatim in the source)."),
    "PF108": dict(severity=LOW, fact="comparative_rotations", measured=True,
                  title="Comparative LLM judge on free text: slowest option, occasional stall",
                  fix="Check what you can in code with gl.vm.run_nondet (median 8.6 s against "
                      "27.5 s in the benchmark); if you keep an LLM judge, non-comparative was "
                      "faster here."),
    "PF110": dict(severity=MEDIUM, fact=None, measured=False,
                  title="strict_eq on a short LLM answer that is not normalised",
                  fix="Map the reply onto a fixed list before strict_eq compares it: lowercase "
                      "it, strip punctuation and pick the allowed word it contains (return "
                      "'unknown' if none). Without that, 'Positive' and 'positive.' are different "
                      "answers. The benchmark's label task did this and agreed 24 of 24."),
    "PF109": dict(severity=LOW, fact=None, measured=False,
                  title="Custom validator does not check the leader's result type",
                  fix="Start the validator with `if not isinstance(res, gl.vm.Return): return "
                      "False` (or handle the error case on purpose) before reading res.calldata."),
}


def _attr_chain(node):
    parts = []
    while isinstance(node, ast.Attribute):
        parts.append(node.attr)
        node = node.value
    if isinstance(node, ast.Name):
        parts.append(node.id)
    return list(reversed(parts))


def _call_name(call):
    return _attr_chain(call.func) if isinstance(call, ast.Call) else []


def _const_str(node):
    """Best-effort text of a string argument (plain, concatenated or f-string)."""
    if isinstance(node, ast.Constant) and isinstance(node.value, str):
        return node.value
    if isinstance(node, ast.BinOp) and isinstance(node.op, ast.Add):
        return _const_str(node.left) + _const_str(node.right)
    if isinstance(node, ast.JoinedStr):
        return "".join(v.value for v in node.values
                       if isinstance(v, ast.Constant) and isinstance(v.value, str))
    return ""


def _kw(call, name, pos=None):
    for k in call.keywords:
        if k.arg == name:
            return k.value
    if pos is not None and len(call.args) > pos:
        return call.args[pos]
    return None


class _Features:
    """What a function (and everything it calls in this file) does."""

    def __init__(self):
        self.llm = False
        self.llm_json = False
        self.web = False
        self.coarsened = False
        self.canonical = False
        self.parsed = False
        self.short_prompt = False

    def merge(self, o):
        for k in vars(self):
            setattr(self, k, getattr(self, k) or getattr(o, k))


class _Module:
    def __init__(self, tree):
        self.tree = tree
        self.defs = {}                      # name -> [FunctionDef]
        self.parent = {}
        for node in ast.walk(tree):
            for child in ast.iter_child_nodes(node):
                self.parent[child] = node
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                self.defs.setdefault(node.name, []).append(node)
        self._cache = {}

    def scopes(self, node):
        """Enclosing function nodes of node, innermost first, then None for module level."""
        out = []
        n = self.parent.get(node)
        while n is not None:
            if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef, ast.Lambda)):
                out.append(n)
            n = self.parent.get(n)
        return out + [None]

    def lookup(self, name, from_node):
        """Defs called `name` visible from from_node: the nearest enclosing scope wins, as in
        Python. Class bodies count as module level here (methods are not called by bare name)."""
        cands = self.defs.get(name, [])
        if not cands:
            return []
        start = [from_node] if isinstance(from_node, (ast.FunctionDef, ast.AsyncFunctionDef,
                                                       ast.Lambda)) else []
        for scope in start + self.scopes(from_node):
            hit = [d for d in cands if self._scope_of(d) is scope]
            if hit:
                return hit
        return cands

    def _scope_of(self, d):
        s = self.scopes(d)
        return s[0]

    def own_nodes(self, fn):
        """Nodes of fn's body, not descending into nested defs or lambdas."""
        body = fn.body if isinstance(fn.body, list) else [fn.body]
        stack = list(body)
        while stack:
            n = stack.pop()
            yield n
            for c in ast.iter_child_nodes(n):
                if not isinstance(c, (ast.FunctionDef, ast.AsyncFunctionDef, ast.Lambda)):
                    stack.append(c)

    def features(self, fn, seen=None):
        if fn in self._cache:
            return self._cache[fn]
        seen = set() if seen is None else seen
        if fn in seen:
            return _Features()
        seen.add(fn)
        f = _Features()
        for n in self.own_nodes(fn):
            if isinstance(n, ast.Call):
                chain = _call_name(n)
                last = chain[-1] if chain else ""
                if last in LLM_CALLS and "nondet" in chain:
                    f.llm = True
                    rf = _kw(n, "response_format")
                    if _const_str(rf) == "json":
                        f.llm_json = True
                elif "web" in chain and "nondet" in chain and last in WEB_CALLS:
                    f.web = True
                elif last in ("round",) or (last and COARSEN_NAMES.search(last)):
                    f.coarsened = True
                elif chain and chain[0] == "hashlib":
                    f.canonical = True
                if (chain[:1] == ["json"] and last == "loads") or chain[:1] == ["re"] \
                        or last in ("json", "split", "partition", "find") \
                        or chain in (["int"], ["float"]):
                    f.parsed = True
                if len(chain) == 1:
                    for d in self.lookup(chain[0], fn):
                        f.merge(self.features(d, seen))
            elif isinstance(n, ast.BinOp) and isinstance(n.op, ast.FloorDiv):
                f.coarsened = True
            elif isinstance(n, ast.Compare) and any(isinstance(o, (ast.In, ast.NotIn)) for o in n.ops):
                comp = n.comparators[0]
                if isinstance(comp, (ast.Tuple, ast.List, ast.Set, ast.Dict)) or (
                        isinstance(comp, ast.Name) and comp.id.isupper()):
                    f.canonical = True
            elif isinstance(n, ast.Subscript):
                f.parsed = True
            elif isinstance(n, ast.Constant) and isinstance(n.value, str) \
                    and SHORT_ANSWER.search(n.value):
                f.short_prompt = True
        self._cache[fn] = f
        return f

    def resolve(self, node):
        """The function(s) an argument names: a def in this file, or a lambda."""
        if isinstance(node, ast.Lambda):
            return [node]
        if isinstance(node, ast.Name):
            return self.lookup(node.id, node)
        return []

    def enclosing(self, node):
        """Names of the enclosing defs, innermost first."""
        names = []
        n = self.parent.get(node)
        while n is not None:
            if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef)):
                names.append(n.name)
            n = self.parent.get(n)
        return names

    def returns_annotation(self, fns):
        for fn in fns:
            ann = getattr(fn, "returns", None)
            if isinstance(ann, ast.Name):
                return ann.id
            if isinstance(ann, ast.Subscript) and isinstance(ann.value, ast.Name):
                return ann.value.id
        return ""


def _make(rule, call, mod, principle, fn_name="", **extra):
    spec = RULES[rule]
    names = mod.enclosing(call)
    method = names[-1] if names else "<module>"
    why = evidence.fact(spec["fact"]) if spec["fact"] else "Not measured in the benchmark; " \
        "follows from how strict equality works."
    cite = evidence.cite(spec["fact"]) if spec["fact"] else ""
    return Finding(rule=rule, severity=spec["severity"], line=call.lineno, method=method,
                   principle=principle, title=spec["title"], why=why, evidence=cite,
                   fix=spec["fix"], measured=spec["measured"], function=fn_name, extra=extra)


def _returned_keys(fns, mod, seen=None):
    """String keys of the dict literals the function(s) return, following returned calls to
    functions in the same file."""
    seen = set() if seen is None else seen
    keys = []
    for fn in fns:
        if fn in seen:
            continue
        seen.add(fn)
        body = [fn.body] if isinstance(fn, ast.Lambda) else \
            [n.value for n in mod.own_nodes(fn) if isinstance(n, ast.Return) and n.value]
        for v in body:
            if isinstance(v, ast.Dict):
                keys += [k.value for k in v.keys if isinstance(k, ast.Constant)
                         and isinstance(k.value, str)]
            elif isinstance(v, ast.Call):
                chain = _call_name(v)
                if len(chain) == 1:
                    keys += _returned_keys(mod.lookup(chain[0], fn), mod, seen)
    return keys


def _judge_output_unchecked(call, mod):
    """True if a judge principle's result is returned or stored without passing through code."""
    parent = mod.parent.get(call)
    if isinstance(parent, ast.Return):
        return True
    if isinstance(parent, ast.Assign):
        tgt = parent.targets[0]
        if isinstance(tgt, (ast.Attribute, ast.Subscript)):
            return True
        if isinstance(tgt, ast.Name):
            fn = mod.parent.get(parent)
            while fn is not None and not isinstance(fn, (ast.FunctionDef, ast.AsyncFunctionDef)):
                fn = mod.parent.get(fn)
            if fn is None:
                return False
            for n in mod.own_nodes(fn):
                if isinstance(n, ast.Return) and isinstance(n.value, ast.Name) \
                        and n.value.id == tgt.id:
                    return True
                if isinstance(n, ast.Assign) and isinstance(n.value, ast.Name) \
                        and n.value.id == tgt.id \
                        and isinstance(n.targets[0], (ast.Attribute, ast.Subscript)):
                    return True
    return False


def lint_source(src, function=None):
    """Findings for one contract source, sorted by severity then line."""
    tree = ast.parse(src)
    mod = _Module(tree)
    out = []
    for call in ast.walk(tree):
        if not isinstance(call, ast.Call):
            continue
        chain = _call_name(call)
        if not chain or chain[-1] not in PRINCIPLES:
            continue
        if not {"eq_principle", "vm"} & set(chain):
            continue
        principle = chain[-1]
        if function and function not in mod.enclosing(call):
            continue
        fn_arg = call.args[0] if call.args else _kw(call, "fn") or _kw(call, "leader_fn")
        fns = mod.resolve(fn_arg) if fn_arg is not None else []
        fn_name = fn_arg.id if isinstance(fn_arg, ast.Name) else (
            "<lambda>" if isinstance(fn_arg, ast.Lambda) else "")
        feats = _Features()
        for fn in fns:
            feats.merge(mod.features(fn))
        ann = mod.returns_annotation(fns)
        if ann in ("int", "bool", "float"):
            feats.canonical = True          # a scalar is already a canonical form

        if principle == "strict_eq":
            if feats.llm and not feats.canonical:
                if ann == "dict" or (feats.llm_json and ann not in ("str", "")):
                    keys = _returned_keys(fns, mod)
                    free = sorted({k for k in keys if FREE_TEXT_KEYS.search(k)})
                    if free:
                        out.append(_make("PF107", call, mod, principle, fn_name, fields=free))
                elif ann in ("str", "") and not feats.coarsened:
                    rule = "PF110" if feats.short_prompt else "PF101"
                    out.append(_make(rule, call, mod, principle, fn_name))
            elif feats.web and not feats.llm and not feats.coarsened:
                if not feats.parsed and ann not in ("int", "float", "bool"):
                    out.append(_make("PF103", call, mod, principle, fn_name))
                elif ann != "str" and ann != "bool":
                    out.append(_make("PF102", call, mod, principle, fn_name))
        elif principle in ("prompt_comparative", "prompt_non_comparative"):
            judged_text = principle == "prompt_non_comparative" or (feats.llm and not feats.canonical)
            if judged_text and _judge_output_unchecked(call, mod):
                out.append(_make("PF105", call, mod, principle, fn_name))
            if principle == "prompt_comparative":
                text = _const_str(_kw(call, "principle", 1))
            else:
                text = _const_str(_kw(call, "task", 1)) + " " + _const_str(_kw(call, "criteria", 2))
            if not feats.llm and (NUMERIC_PRINCIPLE.search(text) or ann in ("int", "float")):
                out.append(_make("PF104", call, mod, principle, fn_name))
            elif principle == "prompt_comparative" and feats.llm and ann in ("str", "") \
                    and not feats.canonical:
                out.append(_make("PF108", call, mod, principle, fn_name))
            if principle == "prompt_non_comparative":
                m = LOOSE_CRITERIA.search(_const_str(_kw(call, "criteria", 2)))
                if m:
                    out.append(_make("PF106", call, mod, principle, fn_name, word=m.group(1)))
        elif principle in ("run_nondet", "run_nondet_unsafe"):
            vnode = call.args[1] if len(call.args) > 1 else _kw(call, "validator_fn")
            for v in mod.resolve(vnode) if vnode is not None else []:
                text = ast.unparse(v)
                if "Return" not in text and "isinstance" not in text:
                    out.append(_make("PF109", call, mod, principle,
                                     getattr(v, "name", "<lambda>")))
    out.sort(key=lambda f: (SEVERITY_ORDER[f.severity], f.line))
    return out


def principle_sites(src):
    """Every equivalence-principle call: (line, enclosing method, principle)."""
    tree = ast.parse(src)
    mod = _Module(tree)
    sites = []
    for call in ast.walk(tree):
        chain = _call_name(call) if isinstance(call, ast.Call) else []
        if chain and chain[-1] in PRINCIPLES and ({"eq_principle", "vm"} & set(chain)):
            names = mod.enclosing(call)
            sites.append((call.lineno, names[-1] if names else "<module>", chain[-1]))
    return sorted(sites)
