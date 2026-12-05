#!/usr/bin/env python3
"""Generate the case contracts and the machine-readable pre-registration.

    python3 cases/build.py

Writes
  contracts/v02/<ID>.py   runner py-genlayer:1jb45aa8... (the hash studionet accepts)
  contracts/v03/<ID>.py   runner py-genlayer:1zr6nqk5... (GenVM v0.3 SDK layout, for genlayer-test 0.30.x)
  prereg.json             cases, predictions, contract sha256s, comparison rules version
Stdlib only. Deterministic: running it twice gives byte-identical files.
"""
import hashlib
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)
from cases import CASES, LIC_URL, REPEAT_ON_STUDIONET, WARP  # noqa: E402

RUNNER_V02 = "1jb45aa8ynh2a9c9xn3b7qqh8sm5q93hwfp7jqmwsfhh8jpz09h6"
RUNNER_V03 = "1zr6nqk597d97kg0dyxg0shhrykx5v02zjgnyrajapy4wlqvfvwh"

TEMPLATE = '''# {{ "Depends": "py-genlayer:{runner}" }}
"""Direct Mode fidelity suite, case {id}: {title}"""
from genlayer import *
{imports}

class Case(gl.Contract):
    n: u256
    log: str
{fields}
    def __init__(self):
        self.n = u256(0)
        self.log = ""
{methods}
    @gl.public.view
    def dump(self) -> str:
        return {dump}
'''

# Mechanical v0.2 -> v0.3 SDK translation (only the names these cases use).
V03_RULES = [
    ("from genlayer import *\n", "import genlayer as gl\nfrom genlayer import *\n"),
    ("(gl.Contract)", "(gl.contract.Contract)"),
    ("gl.get_contract_at(", "gl.contract.get_at("),
    ('gl.message_raw["datetime"]', 'gl.message.raw["datetime"]'),
    ("@allow_storage", "@gl.storage.allow"),
]


def source(case, runner):
    imports = case.get("imports", "")
    if "URL" in case.get("methods", ""):
        imports = f"URL = {LIC_URL!r}\n" + imports
    return TEMPLATE.format(
        runner=runner, id=case["id"], title=case["title"], imports=imports,
        fields=case.get("fields", ""), methods=case.get("methods", ""),
        dump=case.get("dump", 'str(self.n) + "|" + self.log'))


def to_v03(src):
    src = src.replace(RUNNER_V02, RUNNER_V03)
    for a, b in V03_RULES:
        src = src.replace(a, b)
    return src


def sha(b):
    return hashlib.sha256(b).hexdigest()


def main():
    out = {"rules_version": 1, "warp": WARP, "web_url": LIC_URL,
           "runner_v02": RUNNER_V02, "runner_v03": RUNNER_V03,
           "repeat_on_studionet": REPEAT_ON_STUDIONET, "cases": []}
    ids = set()
    for c in CASES:
        assert c["id"] not in ids, c["id"]
        ids.add(c["id"])
        s2 = source(c, RUNNER_V02)
        s3 = to_v03(s2) if c.get("v03", True) else None
        for ver, s in (("v02", s2), ("v03", s3)):
            if s is None:
                continue
            d = os.path.join(ROOT, "contracts", ver)
            os.makedirs(d, exist_ok=True)
            p = os.path.join(d, c["id"] + ".py")
            with open(p, "w") as f:
                f.write(s)
            compile(s, p, "exec")
        call = c.get("call")
        out["cases"].append({
            "id": c["id"], "cat": c["cat"], "title": c["title"],
            "call": call and {"method": call["method"], "args": call.get("args", []),
                              "value": call.get("value", 0), "mode": call.get("mode", "write"),
                              "leader_only": call.get("leader_only", False)},
            "direct": c.get("direct", {}),
            "predict": c["predict"], "expect": c.get("expect", []),
            "why": c["why"],
            "contract_v02_sha256": sha(s2.encode()),
            "contract_v03_sha256": sha(s3.encode()) if s3 else None,
        })
    for row in out["cases"]:
        assert (row["predict"] == "diverge") == bool(row["expect"]), row["id"]
    with open(os.path.join(ROOT, "prereg.json"), "w") as f:
        json.dump(out, f, indent=1, sort_keys=True)
        f.write("\n")
    n = len(out["cases"])
    nc = sum(1 for x in out["cases"] if x["cat"] == "control")
    nd = sum(1 for x in out["cases"] if x["predict"] == "diverge")
    print(f"{n} cases ({nc} controls), {nd} predicted to diverge in arm A")


if __name__ == "__main__":
    main()
