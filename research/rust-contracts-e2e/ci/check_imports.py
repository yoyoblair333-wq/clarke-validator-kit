"""Fail if a module imports anything GenVM does not provide.

    wasm-tools print --skeleton hello-genlayer.wasm | python3 check_imports.py
GenVM links two import modules: genlayer_sdk (5 host functions, executor/src/wasi/witx/genlayer_sdk.witx)
and wasi_snapshot_preview1. Also reports whether a genvm.version custom section is present.
"""
import re
import sys

HOST = {"storage_read", "storage_write", "get_balance", "get_self_balance", "gl_call"}
wat = sys.stdin.read()
imports = re.findall(r'\(import "([^"]+)" "([^"]+)"', wat)
bad = [(m, f) for m, f in imports if not ((m == "genlayer_sdk" and f in HOST) or m == "wasi_snapshot_preview1")]
for m, f in imports:
    print(f"import {m}.{f}")
print("genvm.version section:", "present" if '"genvm.version"' in wat else "absent (GenVM uses its default version)")
if bad:
    sys.exit("imports GenVM does not provide: " + ", ".join(f"{m}.{f}" for m, f in bad))
print(f"OK: {len(imports)} imports, all provided by GenVM")
