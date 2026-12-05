"""Build the labelled test corpus for the genvm-lint ground-truth study (PREREG.md section 3).

Writes corpus/contracts/<ID>.py and corpus/cases.json. Standard library only; deterministic output.

Every case except the controls is the clean template T0 with one small change, so each case is already a
minimal reproducer of the construct it tests. `family` names the linter rule whose documented hazard the
case belongs to ("GAP" = a runtime hazard no rule claims). `role`:
  positive  - the rule's own documentation says it should fire on this code
  negative  - the twin that the rule should pass
  probe     - a variant chosen to test the edge of a rule (alias, documented SDK idiom, etc.)
`linter_intent` lists the codes the linter's README/source says should fire (a prediction, not a result).
`prediction` is my pre-registered guess of the runtime outcome class (for the record; never used in scoring).
"""
import json
import os

HERE = os.path.dirname(os.path.abspath(__file__))
HASH = "1jb45aa8ynh2a9c9xn3b7qqh8sm5q93hwfp7jqmwsfhh8jpz09h6"
HEADER = '# { "Depends": "py-genlayer:%s" }\n' % HASH

RANDOM_URL = ("https://www.random.org/integers/?num=1&min=1&max=1000000000&col=1&base=10"
              "&format=plain&rnd=new")


def T(run="        self.state = \"ok\"\n", imports="", fields="    state: str\n",
      init="        self.state = \"init\"\n", extra="", pre="", header=HEADER, get=None, run_sig="def run(self) -> None:",
      run_dec="    @gl.public.write\n", module_tail=""):
    get = get if get is not None else (
        "    @gl.public.view\n    def get(self) -> str:\n        return self.state\n")
    return (header + "\n" + imports + "from genlayer import *\n" + pre + "\n\n"
            "class C(gl.Contract):\n" + fields + "\n"
            "    def __init__(self):\n" + init + "\n"
            + run_dec + "    " + run_sig + "\n" + run + "\n" + extra + get + module_tail)


CASES = []


def case(cid, family, role, intent, desc, src, prediction, expect="success", marker=None, view="ok",
         calls=None, view_fn="get"):
    CASES.append({
        "id": cid, "family": family, "role": role, "linter_intent": intent, "desc": desc,
        "prediction": prediction, "expect": expect, "marker": marker,
        "calls": calls if calls is not None else [{"fn": "run", "args": []}, {"fn": "run", "args": []}],
        "view": {"fn": view_fn, "args": [], "expect": view},
        "_src": src})


# ---------------------------------------------------------------- controls
CASES.append({"id": "CTL-boilerplate", "family": "CONTROL", "role": "negative", "linter_intent": ["W004"],
              "desc": "genlayer-project-boilerplate contracts/football_bets.py, unchanged (e685f1f)",
              "prediction": "RUNS_OK", "expect": "success", "marker": None,
              "calls": [{"fn": "create_bet", "args": ["2024-06-26", "Georgia", "Portugal", "1"]},
                        {"fn": "create_bet", "args": ["2024-06-27", "Spain", "Italy", "2"]}],
              "view": {"fn": "get_bets", "args": [], "expect": "@nonempty"},
              "_src": "@boilerplate"})
case("CTL-clean", "CONTROL", "negative", [], "clean template T0", T(), "RUNS_OK")
case("CTL-syntax", "E001", "positive", ["E001", "E102"], "syntax error (missing colon)",
     T(run="        if True\n            self.state = \"ok\"\n"), "DEPLOY_REFUSED")

# ---------------------------------------------------------------- W001 forbidden imports
W001 = [
    ("random", "import random\n", "        self.state = str(random.randint(0, 10**9))\n", "@changed"),
    ("os", "import os\n", "        self.state = os.path.join(\"a\", \"b\")\n", "a/b"),
    ("sys", "import sys\n", "        self.state = str(sys.maxsize > 0)\n", "True"),
    ("subprocess", "import subprocess\n", "        self.state = \"ok\"\n", "ok"),
    ("threading", "import threading\n", "        threading.Lock()\n        self.state = \"ok\"\n", "ok"),
    ("multiprocessing", "import multiprocessing\n", "        self.state = \"ok\"\n", "ok"),
    ("asyncio", "import asyncio\n",
     "        async def f():\n            return 7\n        self.state = str(asyncio.run(f()))\n", "7"),
    ("socket", "import socket\n", "        self.state = \"ok\"\n", "ok"),
    ("http", "import http\n", "        self.state = str(int(http.HTTPStatus.OK))\n", "200"),
    ("requests", "import requests\n", "        self.state = \"ok\"\n", "ok"),
    ("pickle", "import pickle\n", "        self.state = str(pickle.loads(pickle.dumps([1, 2])))\n", "[1, 2]"),
    ("shelve", "import shelve\n", "        self.state = \"ok\"\n", "ok"),
    ("sqlite3", "import sqlite3\n", "        self.state = \"ok\"\n", "ok"),
    ("tempfile", "import tempfile\n", "        self.state = \"ok\"\n", "ok"),
    ("shutil", "import shutil\n", "        self.state = \"ok\"\n", "ok"),
    ("glob", "import glob\n", "        self.state = glob.escape(\"a*\")\n", "a[*]"),
    ("pathlib", "import pathlib\n", "        self.state = str(pathlib.PurePosixPath(\"a\") / \"b\")\n", "a/b"),
    ("io", "import io\n",
     "        buf = io.StringIO()\n        buf.write(\"x\")\n        self.state = buf.getvalue()\n", "x"),
    ("builtins", "import builtins\n", "        self.state = str(builtins.len(\"abc\"))\n", "3"),
]
for mod, imp, body, view in W001:
    intent = ["W001"] + (["E103"] if mod == "requests" else [])
    case(f"W001-{mod}", "W001", "positive", intent, f"import {mod} and use it trivially",
         T(imports=imp, run=body), "UNKNOWN", view=view)
case("W001-neg-json", "W001", "negative", [], "import json (not forbidden)",
     T(imports="import json\n", run="        self.state = json.dumps([1])\n"), "RUNS_OK", view="[1]")
case("W001-neg-urllibparse", "W001", "negative", [], "import urllib.parse (explicitly allowed)",
     T(imports="import urllib.parse\n", run="        self.state = urllib.parse.quote(\"a b\")\n"), "RUNS_OK",
     view="a%20b")

# ---------------------------------------------------------------- W002 forbidden calls
for cid, imp, expr in [("time.time", "import time\n", "str(time.time())"),
                       ("time.localtime", "import time\n", "str(time.localtime().tm_year)"),
                       ("time.gmtime", "import time\n", "str(time.gmtime().tm_year)"),
                       ("uuid.uuid1", "import uuid\n", "str(uuid.uuid1())"),
                       ("uuid.uuid4", "import uuid\n", "str(uuid.uuid4())")]:
    case(f"W002-{cid.replace('.', '_')}", "W002", "positive", ["W002"], f"{cid}() stored in state",
         T(imports=imp, run=f"        self.state = {expr}\n"), "UNKNOWN", view="@changed")
case("W002-neg-datetime", "W002", "negative", [], "datetime.now(utc), which the linter source calls deterministic",
     T(imports="import datetime\n",
       run="        self.state = datetime.datetime.now(datetime.timezone.utc).isoformat()\n"), "RUNS_OK",
     view="@changed")

# ---------------------------------------------------------------- GAP: runtime hazards no rule claims
GAP = [
    ("time-alias", "from time import time\n", "        self.state = str(time())\n", "@changed",
     "W002 target reached through `from time import time`"),
    ("time-monotonic", "import time\n", "        self.state = str(time.monotonic())\n", "@changed",
     "time.monotonic(), not in FORBIDDEN_CALLS"),
    ("time-perf_counter", "import time\n", "        self.state = str(time.perf_counter())\n", "@changed",
     "time.perf_counter(), not in FORBIDDEN_CALLS"),
    ("secrets", "import secrets\n", "        self.state = secrets.token_hex(8)\n", "@changed",
     "secrets.token_hex, module not in FORBIDDEN_MODULES"),
    ("importlib", "import importlib\n",
     "        self.state = str(importlib.import_module(\"random\").random())\n", "@changed",
     "forbidden module reached through importlib"),
    ("dunder-import", "", "        self.state = __import__(\"os\").sep\n", "/",
     "forbidden module reached through __import__"),
    ("ctypes", "import ctypes\n", "        self.state = \"ok\"\n", "ok", "import ctypes"),
    ("ssl", "import ssl\n", "        self.state = \"ok\"\n", "ok", "import ssl"),
    ("select", "import select\n", "        self.state = \"ok\"\n", "ok", "import select"),
    ("signal", "import signal\n", "        self.state = \"ok\"\n", "ok", "import signal"),
    ("mmap", "import mmap\n", "        self.state = \"ok\"\n", "ok", "import mmap"),
    ("concurrent", "import concurrent.futures\n", "        self.state = \"ok\"\n", "ok",
     "import concurrent.futures (threads)"),
    ("id", "", "        self.state = str(id(object()))\n", "@changed", "id() stored in state"),
    ("hash", "", "        self.state = str(hash(\"hello\"))\n", "@changed", "hash() of a str stored in state"),
    ("set-order", "", "        self.state = \",\".join({\"a\", \"b\", \"c\", \"d\", \"e\"})\n", "@changed",
     "iteration order of a str set stored in state"),
    ("dunder-import-harmless", "", "        self.state = __import__(\"base64\").b16encode(bytes(4)).decode()\n", "00000000",
     "negative-style probe: a dunder import of a harmless module"),
]
for cid, imp, body, view, desc in GAP:
    case(f"GAP-{cid}", "GAP", "probe", [], desc, T(imports=imp, run=body), "UNKNOWN", view=view)

# ---------------------------------------------------------------- W004 bare built-in exceptions
for exc in ["ValueError", "Exception", "KeyError"]:
    case(f"W004-{exc}", "W004", "positive", ["W004"], f"raise {exc}(marker) in a write method",
         T(run=f"        raise {exc}(\"boom-{exc}\")\n"), "UNKNOWN", expect="user_error", marker=f"boom-{exc}",
         view="init")
case("W004-neg-UserError", "W004", "negative", [], "raise gl.vm.UserError(marker)",
     T(run="        raise gl.vm.UserError(\"boom-UserError\")\n"), "USER_ERROR_OK", expect="user_error",
     marker="boom-UserError", view="init")
case("W004-probe-assert", "W004", "probe", [], "assert False, marker (raises AssertionError, not flagged)",
     T(run="        assert False, \"boom-assert\"\n"), "UNKNOWN", expect="user_error", marker="boom-assert",
     view="init")
case("W004-probe-helper", "W004", "probe", [], "ValueError raised by a module-level helper (not flagged)",
     T(pre="\n\ndef _fail():\n    raise ValueError(\"boom-helper\")\n", run="        _fail()\n"), "UNKNOWN",
     expect="user_error", marker="boom-helper", view="init")

# ---------------------------------------------------------------- E010 nondet outside eq principle
PROMPT = "Reply with the single word: apple"
OK_BLOCK = (f"        self.state = str(gl.eq_principle.strict_eq(lambda: \"apple\" in "
            f"gl.nondet.exec_prompt(\"{PROMPT}\").lower()))\n")
case("E010-direct", "E010", "positive", ["E010"], "gl.nondet.exec_prompt called in a write method, no eq block",
     T(run=f"        self.state = gl.nondet.exec_prompt(\"{PROMPT}\")\n"), "CALL_FAILED", view="init")
case("E010-helper", "E010", "positive", ["E010"], "gl.nondet.exec_prompt in a private helper called directly",
     T(run="        self.state = self._ask()\n",
       extra=f"    def _ask(self) -> str:\n        return gl.nondet.exec_prompt(\"{PROMPT}\")\n\n"),
     "CALL_FAILED", view="init")
case("E010-neg-strict_eq", "E010", "negative", [], "the same prompt inside strict_eq, reduced to a bool",
     T(run=OK_BLOCK), "RUNS_OK", view="True")
case("E010-probe-alias", "E010", "probe", [], "nd = gl.nondet; nd.exec_prompt(...) outside any eq block",
     T(run=f"        nd = gl.nondet\n        self.state = nd.exec_prompt(\"{PROMPT}\")\n"), "CALL_FAILED",
     view="init")
case("E010-probe-lambda-var", "E010", "probe", ["E010"],
     "leader lambda bound to a variable, then passed to gl.vm.run_nondet",
     T(run=(f"        leader = lambda: \"apple\" in gl.nondet.exec_prompt(\"{PROMPT}\").lower()\n"
            "        def validator(res) -> bool:\n"
            "            return isinstance(res, gl.vm.Return) and isinstance(res.calldata, bool)\n"
            "        self.state = str(gl.vm.run_nondet(leader, validator))\n")), "RUNS_OK", view="True")

# ---------------------------------------------------------------- E011 one contract per module
case("E011-two-contracts", "E011", "positive", ["E011", "E104"], "two gl.Contract subclasses in one module",
     T(module_tail="\n\nclass D(gl.Contract):\n    def __init__(self):\n        pass\n"), "DEPLOY_REFUSED")
case("E011-neg-helper-class", "E011", "negative", [], "one contract plus a plain helper class",
     T(module_tail="\n\nclass Helper:\n    pass\n"), "RUNS_OK")

# ---------------------------------------------------------------- E012 / E013 / E019 / E021 / E022 method shape
case("E012-public-init", "E012", "positive", ["E012"], "@gl.public.write on __init__",
     T().replace("    def __init__(self):", "    @gl.public.write\n    def __init__(self):"), "DEPLOY_REFUSED")
case("E013-dunder", "E013", "positive", ["E013"], "public write method named __ping__",
     T(extra="    @gl.public.write\n    def __ping__(self) -> None:\n        pass\n\n"), "DEPLOY_REFUSED")
case("E013-mangled", "E013", "positive", ["E013"], "public write method named __ping (name-mangled)",
     T(extra="    @gl.public.write\n    def __ping(self) -> None:\n        pass\n\n"), "UNKNOWN")
case("E013-probe-undefined-handler", "E013", "probe", ["E013"],
     "the SDK-documented @gl.public.write __handle_undefined_method__ override",
     T(extra=("    @gl.public.write\n    def __handle_undefined_method__(self, method_name: str, args: list, "
              "kwargs: dict) -> None:\n        self.state = \"fallback:\" + method_name\n\n")), "UNKNOWN")
case("E013-neg-single-underscore", "E013", "negative", [], "public write method named _ping",
     T(extra="    @gl.public.write\n    def _ping(self) -> None:\n        pass\n\n"), "RUNS_OK")
case("E019-receive-undecorated", "E019", "positive", ["E019"], "__receive__ with no decorator",
     T(extra="    def __receive__(self):\n        self.state = \"received\"\n\n"), "UNKNOWN")
case("E019-receive-payable", "E019", "probe", ["E019"],
     "__receive__ with @gl.public.write.payable, as the SDK docstring prescribes",
     T(extra="    @gl.public.write.payable\n    def __receive__(self):\n        self.state = \"received\"\n\n"),
     "UNKNOWN")
case("E019-receive-write", "E019", "negative", ["E013"],
     "__receive__ with @gl.public.write, as E019's message prescribes",
     T(extra="    @gl.public.write\n    def __receive__(self):\n        self.state = \"received\"\n\n"),
     "UNKNOWN")
case("E021-varargs", "E021", "positive", ["E021"], "public method with *args",
     T(run_sig="def run(self, *args) -> None:"), "UNKNOWN")
case("E021-kwargs", "E021", "positive", ["E021"], "public method with **kwargs",
     T(run_sig="def run(self, **kwargs) -> None:"), "UNKNOWN")
case("E021-neg-default", "E021", "negative", [], "public method with a defaulted named parameter",
     T(run_sig="def run(self, tag: str = \"ok\") -> None:", run="        self.state = tag\n"), "RUNS_OK")
case("E022-public-no-self", "E022", "positive", ["E022"], "public write method with no self parameter",
     T(extra="    @gl.public.write\n    def ping() -> None:\n        pass\n\n"), "DEPLOY_REFUSED")
case("E022-probe-staticmethod", "E022", "probe", ["E022"], "private @staticmethod helper used by run()",
     T(run="        self.state = C._same(\"ok\")\n",
       extra="    @staticmethod\n    def _same(s: str) -> str:\n        return s\n\n"), "RUNS_OK")
case("E022-probe-classmethod", "E022", "probe", ["E022"], "private @classmethod helper used by run()",
     T(run="        self.state = C._name()\n",
       extra="    @classmethod\n    def _name(cls) -> str:\n        return \"ok\"\n\n"), "RUNS_OK")

# ---------------------------------------------------------------- storage rules E014-E018
DC = "from dataclasses import dataclass\n"
case("E014-no-allow-storage", "E014", "positive", ["E014"], "dataclass used as a storage field without @allow_storage",
     T(imports=DC, pre="\n\n@dataclass\nclass P:\n    x: u256\n",
       fields="    state: str\n    p: P\n"), "UNKNOWN")
case("E014-neg-allow-storage", "E014", "negative", [], "the same dataclass with @allow_storage",
     T(imports=DC, pre="\n\n@allow_storage\n@dataclass\nclass P:\n    x: u256\n",
       fields="    state: str\n    p: P\n"), "RUNS_OK")
case("E015-int", "E015", "positive", ["E015"], "storage field annotated int",
     T(fields="    state: str\n    n: int\n", run="        self.n = self.n + 1\n        self.state = str(self.n)\n"),
     "UNKNOWN", view="2")
case("E015-neg-u256", "E015", "negative", [], "storage field annotated u256",
     T(fields="    state: str\n    n: u256\n",
       run="        self.n = u256(self.n + 1)\n        self.state = str(self.n)\n"), "RUNS_OK", view="2")
case("E015-neg-bigint", "E015", "negative", [], "storage field annotated bigint",
     T(fields="    state: str\n    n: bigint\n",
       run="        self.n = bigint(self.n + 1)\n        self.state = str(self.n)\n"), "RUNS_OK", view="2")
case("E016-list", "E016", "positive", ["E016"], "storage field list[str]",
     T(fields="    state: str\n    xs: list[str]\n"), "UNKNOWN")
case("E016-dict", "E016", "positive", ["E016"], "storage field dict[str, str]",
     T(fields="    state: str\n    m: dict[str, str]\n"), "UNKNOWN")
case("E016-neg-dynarray", "E016", "negative", [], "DynArray[str] with append",
     T(fields="    state: str\n    xs: DynArray[str]\n",
       run="        self.xs.append(\"a\")\n        self.state = str(len(self.xs))\n"), "RUNS_OK", view="2")
case("E016-neg-treemap", "E016", "negative", [], "TreeMap[str, str] with insert",
     T(fields="    state: str\n    m: TreeMap[str, str]\n",
       run="        self.m[\"k\" + str(len(self.m))] = \"v\"\n        self.state = str(len(self.m))\n"), "RUNS_OK",
     view="2")
case("E016-probe-set", "GAP", "probe", [], "storage field set[str] (not covered by E016)",
     T(fields="    state: str\n    s: set[str]\n"), "UNKNOWN")
case("E016-probe-tuple", "GAP", "probe", [], "storage field tuple[str, str] (not covered by E016)",
     T(fields="    state: str\n    t: tuple[str, str]\n"), "UNKNOWN")
case("E017-zero", "E017", "positive", ["E017"], "Array[u8, Literal[0]] storage field",
     T(imports="from typing import Literal\n", fields="    state: str\n    a: Array[u8, Literal[0]]\n"), "UNKNOWN")
case("E017-neg-four", "E017", "negative", [], "Array[u8, Literal[4]] storage field",
     T(imports="from typing import Literal\n", fields="    state: str\n    a: Array[u8, Literal[4]]\n",
       run="        self.a[1] = u8(7)\n        self.state = str(self.a[1])\n"), "RUNS_OK", view="7")
for k in ["u64", "bool", "bigint"]:
    case(f"E018-key-{k}", "E018", "positive", ["E018"], f"TreeMap[{k}, str] storage field, one insert",
         T(fields=f"    state: str\n    m: TreeMap[{k}, str]\n",
           run=f"        self.m[{k}(1)] = \"v\"\n        self.state = str(len(self.m))\n"), "UNKNOWN", view="1")
case("E018-neg-u256", "E018", "negative", [], "TreeMap[u256, str] storage field, one insert",
     T(fields="    state: str\n    m: TreeMap[u256, str]\n",
       run="        self.m[u256(1)] = \"v\"\n        self.state = str(len(self.m))\n"), "RUNS_OK", view="1")

# ---------------------------------------------------------------- nondet-block rules E023-E026, GL-S03
SELFADDR = "gl.message.contract_address"
case("E023-emit-in-nondet", "E023", "positive", ["E023"], "emit a message from inside a strict_eq block",
     T(run=("        def f() -> bool:\n"
            f"            gl.get_contract_at({SELFADDR}).emit(on=\"accepted\").ping()\n"
            "            return True\n"
            "        self.state = str(gl.eq_principle.strict_eq(f))\n"),
       extra="    @gl.public.write\n    def ping(self) -> None:\n        self.state = \"pinged\"\n\n"),
     "CALL_FAILED", view="init")
case("E023-neg-emit-outside", "E023", "negative", [], "the same emit in deterministic code",
     T(run=(f"        gl.get_contract_at({SELFADDR}).emit(on=\"accepted\").ping()\n"
            "        self.state = \"emitted\"\n"),
       extra="    @gl.public.write\n    def ping(self) -> None:\n        self.state = \"pinged\"\n\n"),
     "RUNS_OK", view="@any")
case("E024-call-in-nondet", "E024", "positive", ["E024"], "view call to a contract from inside a strict_eq block",
     T(run=("        def f() -> str:\n"
            f"            return gl.get_contract_at({SELFADDR}).view().get()\n"
            "        self.state = \"seen:\" + gl.eq_principle.strict_eq(f)\n")), "UNKNOWN", view="@any")
case("E024-neg-call-outside", "E024", "negative", [], "the same view call in deterministic code",
     T(run=f"        self.state = \"seen:\" + gl.get_contract_at({SELFADDR}).view().get()\n"), "RUNS_OK",
     view="@any")
case("E025-nested", "E025", "positive", ["E025"], "strict_eq nested inside strict_eq",
     T(run=("        def inner() -> int:\n            return 1\n"
            "        def outer() -> int:\n            return gl.eq_principle.strict_eq(inner) + 1\n"
            "        self.state = str(gl.eq_principle.strict_eq(outer))\n")), "CALL_FAILED", view="init")
case("E025-neg-sequential", "E025", "negative", [], "two strict_eq blocks one after the other",
     T(run=("        a = gl.eq_principle.strict_eq(lambda: 1)\n"
            "        b = gl.eq_principle.strict_eq(lambda: 2)\n"
            "        self.state = str(a + b)\n")), "RUNS_OK", view="3")
case("E026-assign-in-nondet", "E026", "positive", ["E026"], "self.state assigned inside a strict_eq block",
     T(run=("        def f() -> bool:\n            self.state = \"written-in-nondet\"\n            return True\n"
            "        gl.eq_principle.strict_eq(f)\n")), "UNKNOWN", view="written-in-nondet")
case("E026-append-in-nondet", "E026", "positive", ["E026"], "DynArray.append on storage inside a strict_eq block",
     T(fields="    state: str\n    xs: DynArray[str]\n",
       run=("        def f() -> bool:\n            self.xs.append(\"a\")\n            return True\n"
            "        gl.eq_principle.strict_eq(f)\n        self.state = str(len(self.xs))\n")), "UNKNOWN",
     view="2")
case("E026-neg-write-after", "E026", "negative", [], "value computed in strict_eq, written afterwards",
     T(run="        v = gl.eq_principle.strict_eq(lambda: \"computed\")\n        self.state = v\n"), "RUNS_OK",
     view="computed")
case("GLS03-raw-llm", "GL-S03", "positive", ["GL-S03"], "strict_eq over a free-text LLM answer",
     T(run=("        self.state = gl.eq_principle.strict_eq(lambda: gl.nondet.exec_prompt("
            "\"Write one original sentence of about fifteen words about the sea.\"))\n")), "DIVERGED",
     view="@any")
case("GLS03-probe-fixed-llm", "GL-S03", "probe", ["GL-S03"],
     "strict_eq over an LLM answer the prompt fully determines",
     T(run=("        self.state = gl.eq_principle.strict_eq(lambda: gl.nondet.exec_prompt("
            "\"Reply with exactly the two letters OK and nothing else.\"))\n")), "UNKNOWN", view="@any")
case("GLS03-neg-bool", "GL-S03", "negative", [], "strict_eq over a bool derived from the LLM answer",
     T(run=OK_BLOCK), "RUNS_OK", view="True")
case("GLS03-probe-raw-web", "GL-S03", "probe", [], "strict_eq over the raw body of a page that changes per request",
     T(run=(f"        self.state = gl.eq_principle.strict_eq(lambda: gl.nondet.web.get(\"{RANDOM_URL}\")"
            ".body.decode().strip())\n")), "DIVERGED", view="@any")

# ---------------------------------------------------------------- header rules W010 / W011
case("W010-no-header", "W010", "positive", ["W010"], "no runner header at all",
     T(header=""), "DEPLOY_REFUSED")
case("W010-header-line2", "W010", "positive", ["W010"], "runner header present but on line 2",
     T(header="\n" + HEADER), "DEPLOY_REFUSED")
case("W011-std-only", "W011", "positive", ["W011"], "header that Depends only on py-lib-genlayer-std",
     T(header='# { "Depends": "py-lib-genlayer-std:11rhn002yfajawsz7fai6mykznbxkxs6l91iskj5cm82c92qhy3v" }\n'),
     "DEPLOY_REFUSED")
case("W011-neg-seq", "W011", "negative", [], "multi-line Seq header with py-genlayer",
     T(header=('# {\n#   "Seq": [\n#     { "Depends": "py-genlayer:%s" }\n#   ]\n# }\n' % HASH)), "RUNS_OK")
case("W020-view-no-return", "W020", "positive", ["W020"], "public view without a return annotation",
     T(get="    @gl.public.view\n    def get(self):\n        return self.state\n"), "RUNS_OK")

# ---------------------------------------------------------------- validate-layer rules
case("E103-import-missing", "E103", "positive", ["W001", "E103"],
     "import a module the linter's own environment lacks (requests); same file as W001-requests", None,
     "DEPLOY_REFUSED")
CASES[-1]["_src"] = "@same:W001-requests"
case("E104-module-raise", "E104", "positive", ["E104"], "module-level ZeroDivisionError",
     T(pre="\n_X = 1 // 0\n"), "DEPLOY_REFUSED")
case("E104-neg-module-ok", "E104", "negative", [], "module-level 1 // 1", T(pre="\n_X = 1 // 1\n"), "RUNS_OK")
case("E105-no-contract", "E105", "positive", ["E105"], "module with no gl.Contract subclass",
     HEADER + "\nfrom genlayer import *\n\n\nclass C:\n    def run(self) -> None:\n        pass\n",
     "DEPLOY_REFUSED", calls=[], view_fn=None)
case("E106-set-param", "E106", "positive", ["E106"], "public method parameter typed set[int]",
     T(run_sig="def run(self, xs: set[int] = set()) -> None:"), "UNKNOWN")
case("E107-bad-return-ref", "E107", "positive", ["E107"], "view return annotation is an unresolvable string",
     T(get="    @gl.public.view\n    def get(self) -> \"Nope\":\n        return self.state\n"), "UNKNOWN")
case("W106-float-param", "W106", "positive", ["W106"], "public method parameter typed float with a default",
     T(run_sig="def run(self, x: float = 1.5) -> None:", run="        self.state = str(x)\n"), "UNKNOWN",
     view="1.5")


def main():
    out = os.path.join(HERE, "contracts")
    os.makedirs(out, exist_ok=True)
    rows = []
    by_id = {c["id"]: c for c in CASES}
    for c in CASES:
        src = c.pop("_src")
        if src == "@boilerplate":
            fname = "contracts/CTL-boilerplate.py"  # verbatim copy of genlayer-project-boilerplate@e685f1f
            if not os.path.exists(os.path.join(HERE, fname)):
                bp = os.environ.get("BOILERPLATE", "/tmp/r3ideas/genlayer-project-boilerplate/contracts/football_bets.py")
                with open(bp, "rb") as fi, open(os.path.join(HERE, fname), "wb") as fo:
                    fo.write(fi.read())
        elif isinstance(src, str) and src.startswith("@same:"):
            fname = by_id[src[6:]]["file"]
        else:
            fname = f"contracts/{c['id']}.py"
            with open(os.path.join(HERE, fname), "w") as f:
                f.write(src)
        c["file"] = fname
        rows.append(c)
    ids = [c["id"] for c in rows]
    assert len(ids) == len(set(ids))
    with open(os.path.join(HERE, "cases.json"), "w") as f:
        json.dump({"runner_hash": HASH, "cases": rows}, f, indent=1)
        f.write("\n")
    print(len(rows), "cases")


if __name__ == "__main__":
    main()
