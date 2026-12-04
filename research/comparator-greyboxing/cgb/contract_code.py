"""Load the pure (module-level) code of the built contract outside GenVM, so offline results
come from the exact code the contract runs. The class and the genlayer imports are left out."""
import os
import types

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CONTRACT = os.path.join(ROOT, "contracts", "comparator_probe.py")
_SKIP = ("from genlayer import *", "import genlayer.gl._internal.gl_call as gl_call",
         "from genlayer.gl.nondet import _decode_nondet")


def load():
    src = open(CONTRACT, encoding="utf-8").read()
    head = src.split("class ComparatorProbe(gl.Contract):")[0]
    head = "\n".join(l for l in head.split("\n") if l.strip() not in _SKIP)
    m = types.ModuleType("comparator_probe_pure")
    exec(compile(head, CONTRACT, "exec"), m.__dict__)
    return m
