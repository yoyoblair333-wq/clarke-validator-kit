#!/usr/bin/env python3
"""Deviation D3: run the behaviour probe of contracts/py_support_probe_v2.py in the offline columns.

    python3 scripts/run_v2.py cpython <python> data/v2/cpython
    python3 scripts/run_v2.py direct  <python> data/v2/direct     (PSUP_DIRECT_HOME as in run_local.py)
    <wasmtime venv>/bin/python scripts/run_v2.py wasi <runners-tarball> <scratch> data/v2/wasi

The frozen runners (run_local.py, run_wasi.py) are used unchanged; only their CONTRACT path is
pointed at the v2 contract. They run imports() too; v2 imports() is the same code as v1, so
those outputs double as one more repeat of the import matrix.
"""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
V2 = os.path.join(os.path.dirname(HERE), "contracts", "py_support_probe_v2.py")

kind = sys.argv[1]
if kind == "wasi":
    import run_wasi as m
    sys.argv = [sys.argv[0]] + sys.argv[2:]
else:
    import run_local as m
    sys.argv = [sys.argv[0]] + sys.argv[1:]
m.CONTRACT = V2
m.main()
