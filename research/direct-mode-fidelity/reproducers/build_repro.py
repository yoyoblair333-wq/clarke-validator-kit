#!/usr/bin/env python3
"""Smallest reproducer for each distinct divergence mechanism found in the main run.

    python3 reproducers/build_repro.py      # writes reproducers/contracts/{v02,v03}/R*.py and reproducers/repro.json

Each reproducer was cut down from its case contract by deleting lines while the
divergence persisted (the template's extra fields, the second assertion, helper code).
What is left is the shortest contract that still shows the difference.
repro.json uses the same schema as prereg.json, so the same runners execute it:

    python3 harness/run_direct.py A --prereg reproducers/repro.json --contracts-root reproducers/contracts --out data/repro_direct_A.jsonl
    python3 harness/run_direct.py B --prereg reproducers/repro.json --contracts-root reproducers/contracts --out data/repro_direct_B.jsonl
    python harness/run_studionet.py --prereg reproducers/repro.json --contracts-root reproducers/contracts --tag repro --out data/repro_studionet.jsonl
"""
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, os.path.join(ROOT, "cases"))
from build import RUNNER_V02, RUNNER_V03, to_v03  # noqa: E402
from cases import LIC_URL, WARP  # noqa: E402

H = '# { "Depends": "py-genlayer:' + RUNNER_V02 + '" }\n'
BASE = "from genlayer import *\n{pre}\nclass R(gl.Contract):\n    n: u256\n\n    def __init__(self):\n        pass\n{body}\n    @gl.public.view\n    def dump(self) -> str:\n        return str(self.n)\n"


def src(body, pre=""):
    return H + BASE.format(pre=pre, body=body)


URL = f"URL = {LIC_URL!r}\n"
NONDET = "\n    @gl.public.write\n    def f(self) -> {t}:\n        return gl.vm.run_nondet(lambda: {expr}, lambda _r: True)\n"

R = [
    ("R01", "rollback", "storage written before a UserError is kept", ["ROLL01", "ROLL02", "ROLL03", "ROLL04"],
     src("\n    @gl.public.write\n    def f(self) -> None:\n        self.n = u256(1)\n        raise gl.vm.UserError(\"no\")\n"),
     dict(method="f")),
    ("R02", "usererror-vmerror", "sys.exit(0) is a clean return in GenVM, an exception in Direct", ["UERR03"],
     src("\n    @gl.public.write\n    def f(self) -> None:\n        sys.exit(0)\n", "import sys\n"), dict(method="f")),
    ("R03", "return-encoding", "a float return succeeds in Direct", ["FLT01", "FLT04", "RET02", "RET03", "RET05"],
     src("\n    @gl.public.write\n    def f(self) -> float:\n        return 0.5\n"), dict(method="f")),
    ("R04", "return-encoding", "a tuple return stays a tuple in Direct", ["RET01", "STO02", "STO03", "STO04"],
     src("\n    @gl.public.write\n    def f(self) -> tuple:\n        return (1, 2)\n"), dict(method="f")),
    ("R05", "recursion", "default recursion limit is 100000 in Direct", ["REC01"],
     src("\n    @gl.public.write\n    def f(self) -> int:\n        return d(5000)\n",
         "def d(k):\n    return 0 if k == 0 else 1 + d(k - 1)\n"), dict(method="f")),
    ("R06", "hash-set-order", "hash() of a str differs per process", ["HASH01", "HASH02", "HASH03"],
     src("\n    @gl.public.write\n    def f(self) -> int:\n        return hash(\"a\")\n"), dict(method="f")),
    ("R07", "datetime-warp", "time.time() ignores warp", ["TIME02", "TIME03", "TIME04"],
     src("\n    @gl.public.write\n    def f(self) -> bool:\n        return abs(time.time() - datetime.datetime.now().timestamp()) < 5\n",
         "import datetime\nimport time\n"),
     dict(method="f"), dict(warp=WARP)),
    ("R08", "dispatch", "an undecorated method can be called", ["DISP01", "DISP04"],
     src("\n    def f(self) -> int:\n        return 1\n"), dict(method="f")),
    ("R09", "dispatch", "value sent to a non-payable method is accepted", ["DISP02"],
     src("\n    @gl.public.write\n    def f(self) -> None:\n        pass\n"), dict(method="f", value=1)),
    ("R10", "dispatch", "a view's storage write is kept", ["DISP03"],
     src("\n    @gl.public.view\n    def f(self) -> None:\n        self.n = u256(1)\n"), dict(method="f", mode="read")),
    ("R11", "message-emission", "emit_transfer beyond the balance succeeds in Direct", ["MSG01"],
     src("\n    @gl.public.write\n    def f(self) -> None:\n        gl.get_contract_at(Address(\"0x\" + \"de\" * 20)).emit_transfer(value=u256(1))\n"),
     dict(method="f")),
    ("R12", "mock-web", "mocked responses have no headers", ["NDW02"],
     src(NONDET.format(t="int", expr="len(gl.nondet.web.get(URL).headers)"), URL),
     dict(method="f", leader_only=True), dict(mock_web="LICENSE")),
    ("R13", "mock-web", "render() returns the mock body verbatim", ["NDW03"],
     src(NONDET.format(t="str", expr="hashlib.sha256(gl.nondet.web.render(URL, mode='text').encode()).hexdigest()"),
         URL + "import hashlib\n"),
     dict(method="f", leader_only=True), dict(mock_web="LICENSE")),
    ("R14", "mock-web", "nondet calls work outside a nondet block", ["NDW04", "NDL03"],
     src("\n    @gl.public.write\n    def f(self) -> int:\n        return gl.nondet.web.get(URL).status\n", URL),
     dict(method="f", leader_only=True), dict(mock_web="LICENSE")),
    ("R15", "mock-web", "an unmocked request raises in Direct (documented)", ["NDW05"],
     src(NONDET.format(t="int", expr="gl.nondet.web.get(URL).status"), URL), dict(method="f", leader_only=True)),
    ("R16", "mock-llm", "a mocked reply that looks like JSON is parsed", ["NDL01", "NDL02"],
     src(NONDET.format(t="str", expr="type(gl.nondet.exec_prompt('Reply with exactly the number 7 and nothing else.')).__name__")),
     dict(method="f", leader_only=True), dict(mock_llm=[[".*", "7"]])),
    ("R17", "nondet-semantics", "validators never run (documented)", ["NDV01"],
     src("\n    @gl.public.write\n    def f(self) -> None:\n        gl.vm.run_nondet(lambda: 1, lambda _r: False)\n"), dict(method="f")),
    ("R18", "nondet-semantics", "a leader result that calldata cannot encode is accepted", ["NDV02"],
     src(NONDET.format(t="None", expr="0.5") .replace("return gl.vm", "gl.vm")), dict(method="f", leader_only=True)),
    ("R19", "nondet-semantics", "storage can be written inside a nondet block", ["NDV03"],
     src("\n    @gl.public.write\n    def f(self) -> None:\n        def leader():\n            self.n = u256(1)\n        gl.vm.run_nondet(leader, lambda _r: True)\n"),
     dict(method="f", leader_only=True)),
    ("R20", "sandbox-env", "the host interpreter, not wasm", ["SBX01", "SBX02", "SBX03"],
     src("\n    @gl.public.write\n    def f(self) -> str:\n        return sys.platform\n", "import sys\n"), dict(method="f")),
    ("R21", "deploy-header", "a second comment line under the runner header (incidental)", [],
     H + "# second line\nfrom genlayer import *\n\nclass R(gl.Contract):\n    n: u256\n\n    def __init__(self):\n        pass\n\n    @gl.public.view\n    def dump(self) -> str:\n        return str(self.n)\n",
     None),
]


def main():
    out = {"runner_v02": RUNNER_V02, "runner_v03": RUNNER_V03, "web_url": LIC_URL, "warp": WARP,
           "repeat_on_studionet": [], "cases": []}
    for item in R:
        rid, cat, title, covers, s, call = item[:6]
        direct = item[6] if len(item) > 6 else {}
        for ver, text in (("v02", s), ("v03", to_v03(s))):
            d = os.path.join(HERE, "contracts", ver)
            os.makedirs(d, exist_ok=True)
            compile(text, rid, "exec")
            open(os.path.join(d, rid + ".py"), "w").write(text)
        out["cases"].append({
            "id": rid, "cat": cat, "title": title, "covers": covers, "direct": direct,
            "call": call and {"method": call["method"], "args": call.get("args", []), "value": call.get("value", 0),
                              "mode": call.get("mode", "write"), "leader_only": call.get("leader_only", False)},
            "predict": "diverge", "expect": ["see covers"], "why": title})
    json.dump(out, open(os.path.join(HERE, "repro.json"), "w"), indent=1, sort_keys=True)
    print(len(out["cases"]), "reproducers")


if __name__ == "__main__":
    main()
