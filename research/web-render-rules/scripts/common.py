"""Shared helpers: the plan, URL expansion, and the contract's own summarise functions (taken from the
contract source with ast, so the local arm and the contract summarise text with the same code)."""
import ast
import hashlib
import json
import os
import re

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CONTRACT = os.path.join(ROOT, "contracts", "render_rules_probe.py")


def load_plan():
    return json.load(open(os.path.join(ROOT, "prereg", "plan.json")))


def expand(spec, base, http_base):
    s = dict(spec)
    s["u"] = s["u"].replace("{B}", base).replace("{HTTP}", http_base)
    return s


def specs_for(rule, plan, base=None, http_base=None):
    base = base or plan["base"]
    http_base = http_base or plan["http_base"]
    return [expand(s, base, http_base) for s in plan["controls"] + plan["rules"][rule]]


def contract_helpers():
    src = open(CONTRACT, encoding="utf-8").read()
    tree = ast.parse(src)
    keep = [n for n in tree.body if (isinstance(n, ast.FunctionDef) and n.name in ("summarise_text", "summarise_png"))
            or (isinstance(n, ast.Assign) and any(getattr(t, "id", "") in ("FULL_TEXT_MAX", "EDGE") for t in n.targets))]
    mod = ast.Module(body=keep, type_ignores=[])
    ns = {"hashlib": hashlib}
    exec(compile(mod, CONTRACT, "exec"), ns)
    return ns["summarise_text"], ns["summarise_png"]


def parse_wait(w):
    """GenVM's duration strings as used here: '<n>ms' or '<n>s'."""
    if not w:
        return 0.0
    m = re.fullmatch(r"(\d+(?:\.\d+)?)(ms|s)", w)
    if not m:
        raise ValueError(w)
    v = float(m.group(1))
    return v / 1000 if m.group(2) == "ms" else v
