#!/usr/bin/env python3
"""Offline timing inside GenVM's OWN Python interpreter (no network, no chain).

GenVM v0.2.16 runs a contract with the runner `py-genlayer:1jb45aa8...` (the contract's
Depends header), which depends on `cpython:1bk9g3zg...`; in deterministic mode that runner
starts `cpython.det.wasm` linked with `softfloat.wasm`. This script takes those exact files
from the GenVM universal release tarball that genvm-lint caches, links them with wasmtime
(the GenLayer host functions are stubbed: verification never calls them) and times every live
payload's verification inside that interpreter (scripts/wasm_inner.py).

    python scripts/wasm_bench.py [--tar ~/.cache/genvm-linter/genvm-universal-v0.2.16.tar.xz]

Needs the `wasmtime` Python package (tested 51.0.0). Writes data/wasm_bench.json.
Differences from a real node: wasmtime version and settings, no GenVM host around the guest,
this machine's CPU. It measures the interpreter, not the node.
"""
import argparse
import hashlib
import json
import os
import platform
import subprocess
import sys
import tarfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SCRATCH = os.path.join(os.environ.get("PQCOST_SCRATCH", "/tmp/pqcost"), "genvm")
CPY = "runners/cpython/1b/k9g3zgym0rrpd9lk584cxfaa4rg0cz36w6xhzkqdj1m2p4xa9n.tar"
SOFT = "runners/softfloat/08/g85lmbfjngvvjyx1gr1pyk61nqba0y42gba8wrb1qd3zkv2gmd.tar"
RUNNER = "runners/py-genlayer/1j/b45aa8ynh2a9c9xn3b7qqh8sm5q93hwfp7jqmwsfhh8jpz09h6.tar"


def sha(p):
    return hashlib.sha256(open(p, "rb").read()).hexdigest()


def extract(tarxz):
    os.makedirs(SCRATCH, exist_ok=True)
    need = [CPY, SOFT, RUNNER]
    if not all(os.path.exists(os.path.join(SCRATCH, n)) for n in need):
        with tarfile.open(tarxz, "r:xz") as t:
            for n in need:
                t.extract(n, SCRATCH, filter="data")
    for n in (CPY, SOFT):
        with tarfile.open(os.path.join(SCRATCH, n)) as t:
            for m in t.getmembers():
                if m.name.endswith(".wasm") or m.name.startswith("py/std/") or m.name == "runner.json":
                    if m.name == "runner.json":
                        m.name = os.path.basename(os.path.dirname(n)) + "-" + os.path.basename(os.path.dirname(os.path.dirname(n))) + "-runner.json"
                    t.extract(m, SCRATCH, filter="data")
    runner = json.loads(tarfile.open(os.path.join(SCRATCH, RUNNER)).extractfile("runner.json").read())
    return runner


def run_guest(code_path):
    import wasmtime
    eng = wasmtime.Engine()
    store = wasmtime.Store(eng)
    linker = wasmtime.Linker(eng)
    linker.define_wasi()
    soft = wasmtime.Module.from_file(eng, os.path.join(SCRATCH, "softfloat.wasm"))
    linker.define_instance(store, "softfloat", linker.instantiate(store, soft))
    mod = wasmtime.Module.from_file(eng, os.path.join(SCRATCH, "cpython.det.wasm"))
    for imp in mod.imports:
        if imp.module == "genlayer_sdk":
            def stub(*a, _n=imp.name):
                raise RuntimeError("host call " + _n)
            linker.define(store, "genlayer_sdk", imp.name, wasmtime.Func(store, imp.type, stub))
    w = wasmtime.WasiConfig()
    w.argv = ["py", "-u", "-B", "/work/scripts/wasm_inner.py"]
    w.env = [("PYTHONHOME", "/py/std"), ("PYTHONPATH", "/py/std:/work"), ("pwd", "/")]
    w.preopen_dir(os.path.join(SCRATCH, "py"), "/py")
    w.preopen_dir(ROOT, "/work")
    out = os.path.join(SCRATCH, "guest_stdout.txt")
    w.stdout_file = out
    w.inherit_stderr()
    store.set_wasi(w)
    inst = linker.instantiate(store, mod)
    try:
        inst.exports(store)["_start"](store)
    except wasmtime.ExitTrap as e:
        if e.code:
            raise
    line = [x for x in open(out).read().splitlines() if x.startswith("PQCOST-JSON ")][-1]
    return json.loads(line[len("PQCOST-JSON "):])


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--runs", type=int, default=3, help="separate interpreter runs")
    ap.add_argument("--tar", default=os.path.expanduser("~/.cache/genvm-linter/genvm-universal-v0.2.16.tar.xz"))
    a = ap.parse_args()
    import wasmtime
    runner = extract(a.tar)
    runs = [run_guest(None) for _ in range(a.runs)]
    res = runs[0]
    for pid, v in res["payloads"].items():
        meds = [r["payloads"][pid]["ms_median"] for r in runs]
        v["run_medians_ms"] = meds
        v["ms_median"] = sorted(meds)[len(meds) // 2]
        v["ms_min"] = min(r["payloads"][pid]["ms_min"] for r in runs)
        v["ms_max"] = max(r["payloads"][pid]["ms_max"] for r in runs)
        v["valid"] = all(r["payloads"][pid]["valid"] for r in runs)
        v["tampered"] = any(r["payloads"][pid]["tampered"] for r in runs)
    for k, v in res["hash"].items():
        us = [r["hash"][k]["us_per_call"] for r in runs]
        v["run_values"] = us
        v["us_per_call"] = sorted(us)[len(us) // 2]
    res["runs"] = a.runs
    res["meta"] = {
        "genvm_release": os.path.basename(a.tar),
        "contract_runner_json": runner,
        "cpython_det_wasm_sha256": sha(os.path.join(SCRATCH, "cpython.det.wasm")),
        "softfloat_wasm_sha256": sha(os.path.join(SCRATCH, "softfloat.wasm")),
        "wasmtime_py": getattr(wasmtime, "__version__", None) or subprocess.run(
            [sys.executable, "-m", "pip", "show", "wasmtime"], capture_output=True, text=True).stdout.split("Version: ")[-1].split()[0],
        "host_python": platform.python_version(), "machine": platform.machine(),
    }
    json.dump(res, open(os.path.join(ROOT, "data", "wasm_bench.json"), "w"), indent=1, sort_keys=True)
    for k, v in res["payloads"].items():
        print(f"{k:20} {v['ms_median']:8.1f} ms  valid={v['valid']} tampered={v['tampered']}")
    print("hash", res["hash"], "shake:", res["shake"])


if __name__ == "__main__":
    main()
