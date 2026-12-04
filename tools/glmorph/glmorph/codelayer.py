"""Run a contract's own deterministic code on original and transformed inputs, offline.

Every GenLayer contract here does some work in plain code before or after the model: it
canonicalises the text, checks a quote, computes facts it tells the model, overrides the model
where code is sure. That part is deterministic, so glmorph can test it for free (no transaction)
and find two kinds of result before anything is sent:

  * collapsed   the contract's canonicaliser turns the transformed input back into the original,
                so the model can never see the difference (the relation needs no live test);
  * code flip   the deterministic layer itself gives a different answer for a meaning-preserving
                change (for example a quote check that needs digits, fed "thirty days").

Functions are taken from the contract source by name with `ast` and executed with a stub `gl`,
so what runs here is the contract's code, not a re-implementation.
"""
import ast
import hashlib
import json
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SUBJECTS = os.path.join(ROOT, "subjects")


class _UserError(Exception):
    pass


class _StubGl:
    class vm:
        UserError = _UserError


def load_functions(path, names, extra=None):
    """Execute the module-level constants and the named functions of a contract file, without its
    `from genlayer import *` line or its contract class. Returns a namespace dict."""
    src = open(path, encoding="utf-8").read()
    tree = ast.parse(src)
    keep = []
    for node in tree.body:
        if isinstance(node, ast.FunctionDef) and node.name in names:
            keep.append(node)
        elif isinstance(node, ast.Assign) and all(isinstance(t, ast.Name) and t.id.isupper() for t in node.targets):
            keep.append(node)
    mod = ast.Module(body=keep, type_ignores=[])
    ns = {"re": re, "json": json, "hashlib": hashlib, "gl": _StubGl}
    ns.update(extra or {})
    exec(compile(mod, path, "exec"), ns)
    missing = [n for n in names if n not in ns]
    if missing:
        raise KeyError("functions not found in %s: %s" % (path, missing))
    return ns


def jury_layer():
    ns = load_functions(os.path.join(SUBJECTS, "jury_judge.py"), ["fail", "need", "judge_prompt"])

    def canon(text):
        return ns["need"](text, 20, ns["MAX_TEXT"], "text")
    return {"canon": canon, "prompt": lambda q, t: ns["judge_prompt"](ns["need"](q, 10, ns["MAX_QUESTION"], "q"), canon(t))}


def eq_layer():
    ns = load_functions(os.path.join(SUBJECTS, "eq_bench.py"), ["fail", "need_text", "norm", "first_int", "quote_ok"])

    def canon(text):
        return ns["need_text"](text)

    def strict_canonical(text, days, quote):
        """What extract(text, "strict_canonical") returns if the model answers {days, quote}:
        the contract keeps the day count only when quote_ok passes, else -1."""
        t = canon(text)
        r = {"days": days, "quote": " ".join(str(quote).split())}
        return r["days"] if ns["quote_ok"](r, t) else -1
    return {"canon": canon, "strict_canonical": strict_canonical, "norm": ns["norm"]}


def pg_layer():
    lib = os.path.join(SUBJECTS, "lib")
    if lib not in sys.path:
        sys.path.insert(0, lib)
    import glshield  # noqa: F401  (proposalguard does `from glshield import *`)
    import proposalguard as pg
    reg = pg.pg_registry(json.load(open(os.path.join(SUBJECTS, "registry.json"))))
    sigs = json.load(open(os.path.join(SUBJECTS, "signatures.json")))

    def canon(text):
        return pg.gls_canon(text)

    def code(description, actions):
        """The deterministic half of ProposalGuard.bench("guard"): facts shown to the model, the
        digest validators must agree on, and the label code would force whatever the model says."""
        canon_actions = pg.pg_canonical(actions, reg, sigs)
        facts = pg.pg_facts(description, canon_actions, reg)
        forced = pg.pg_decide({"facts": facts, "status": "OK", "verdict": ""})
        hard = sorted({f.split("@")[0] for f in facts} & set(pg.PG_HARD))
        return {"facts": facts, "digest": pg.pg_digest(description, canon_actions, reg),
                "hard": hard, "code_forces": forced if hard else None}
    return {"canon": canon, "code": code}


def quote_sentence(text):
    """The sentence of an extraction seed that states the notice period (contains 'notice' and a
    day count), as the model would be asked to copy it. Used to simulate a perfect model answer."""
    for s in re.split(r"(?<=[.])\s+(?=[A-Z0-9])", " ".join(text.split())):
        if "notice" in s.lower() and re.search(r"day", s):
            return s
    return ""
