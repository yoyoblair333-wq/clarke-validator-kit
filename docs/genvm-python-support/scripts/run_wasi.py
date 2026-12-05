#!/usr/bin/env python3
"""Second method: run the probe core inside the runner's own CPython, offline, under a stock WASI host.

    <venv with wasmtime==51.0.0>/bin/python scripts/run_wasi.py <runners-tarball> <scratch-dir> <out-dir>

What it does:
  1. Unpacks genvm-runners-all.tar.xz (v0.3.0-rc7) into <scratch-dir> and builds the /py tree
     the way the runner.json files of py-genlayer:1jb45aa8... describe it:
       cpython:1bk9g3zg...                 py/            -> /py/
       py-lib-genlayer-std:11rhn002...     /              -> /py/libs/
       py-lib-cloudpickle:1dlk6mnf...      /              -> /py/libs/
     with PYTHONHOME=/py/std, PYTHONPATH=/py/std:/py/libs, pwd=/ (from cpython runner.json).
  2. Instantiates softfloat:08g85lmb... (softfloat.wasm) and links its exports into
     cpython.det.wasm, the deterministic interpreter GenVM starts for "det" execution.
  3. Stubs the five genlayer_sdk host imports with functions that trap. Nothing in the probe
     core calls them; a trap would show up as a failed run, not as a silent value.
  4. Copies the probe core (the text between the markers in contracts/py_support_probe.py,
     unchanged) to /probe/core.py and runs `py -B /probe/driver.py <imports|behaviour>`
     in a fresh instance, twice for each mode.

This is not GenVM: the host is wasmtime's WASI implementation, not GenVM's. It answers
"what does this interpreter binary plus this file tree do", independent of studionet.
"""
import hashlib
import json
import os
import shutil
import sys
import tarfile
import time

import wasmtime as W

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
CONTRACT = os.path.join(ROOT, "contracts", "py_support_probe.py")

CPY = "runners/cpython/1b/k9g3zgym0rrpd9lk584cxfaa4rg0cz36w6xhzkqdj1m2p4xa9n.tar"
STD = "runners/py-lib-genlayer-std/11/rhn002yfajawsz7fai6mykznbxkxs6l91iskj5cm82c92qhy3v.tar"
CLP = "runners/py-lib-cloudpickle/1d/lk6mnfabi0z7r39635amyfzw8xb6rm8bv4pmgv6ji1bfx9hghd.tar"
SFT = "runners/softfloat/08/g85lmbfjngvvjyx1gr1pyk61nqba0y42gba8wrb1qd3zkv2gmd.tar"

DRIVER = """import sys
sys.setrecursionlimit(sys.getrecursionlimit())
ns = {"__name__": "probe_core"}
exec(compile(open("/probe/core.py").read(), "/probe/core.py", "exec"), ns)
mode = sys.argv[1]
out = ns["probe_imports"]() if mode == "imports" else ns["probe_behaviour"]()
sys.stdout.write("\\n@@PROBE58@@" + out + "@@END@@\\n")
sys.stdout.flush()
"""


def core_text():
    s = open(CONTRACT, encoding="utf-8").read()
    a = s.index("# --- probe core begin ---")
    b = s.index("# --- probe core end ---")
    return s[a:b]


def unpack(tarball, scratch):
    rel = os.path.join(scratch, "rel")
    if not os.path.isdir(os.path.join(rel, "runners")):
        os.makedirs(rel, exist_ok=True)
        with tarfile.open(tarball) as t:
            t.extractall(rel, filter="data")
    root = os.path.join(scratch, "wasi_root")
    if os.path.isdir(root):
        shutil.rmtree(root)
    os.makedirs(root)
    cp = os.path.join(scratch, "cpython_1b")
    if not os.path.isdir(cp):
        os.makedirs(cp)
        with tarfile.open(os.path.join(rel, CPY)) as t:
            t.extractall(cp, filter="data")
    shutil.copytree(os.path.join(cp, "py"), os.path.join(root, "py"))
    for lib in (STD, CLP):  # D4: honour each library's runner.json MapFile ("/" for std, "src/" for cloudpickle)
        with tarfile.open(os.path.join(rel, lib)) as t:
            src = json.loads(t.extractfile("runner.json").read())["MapFile"]["file"].strip("/")
            tmp = os.path.join(scratch, "lib_tmp")
            shutil.rmtree(tmp, ignore_errors=True)
            t.extractall(tmp, filter="data")
            shutil.copytree(os.path.join(tmp, src) if src else tmp, os.path.join(root, "py", "libs"), dirs_exist_ok=True)
            shutil.rmtree(tmp, ignore_errors=True)
    sf = os.path.join(scratch, "softfloat_08")
    if not os.path.isdir(sf):
        os.makedirs(sf)
        with tarfile.open(os.path.join(rel, SFT)) as t:
            t.extractall(sf, filter="data")
    probe = os.path.join(root, "probe")
    os.makedirs(probe)
    open(os.path.join(probe, "core.py"), "w", encoding="utf-8").write(core_text())
    open(os.path.join(probe, "driver.py"), "w", encoding="utf-8").write(DRIVER)
    return root, os.path.join(cp, "cpython.det.wasm"), os.path.join(sf, "softfloat.wasm")


def load(engine, path, cache_dir):
    digest = hashlib.sha256(open(path, "rb").read()).hexdigest()
    cached = os.path.join(cache_dir, digest + ".cwasm")
    if os.path.exists(cached):
        return W.Module.deserialize_file(engine, cached), digest
    m = W.Module.from_file(engine, path)
    open(cached, "wb").write(m.serialize())
    return m, digest


def run_once(engine, det_mod, sf_mod, root, mode, log_path):
    store = W.Store(engine)
    linker = W.Linker(engine)
    linker.define_wasi()
    sf_inst = linker.instantiate(store, sf_mod)
    linker.define_instance(store, "softfloat", sf_inst)
    trapped = []
    for imp in det_mod.imports:
        if imp.module == "genlayer_sdk":
            def mk(name):
                def f(*a):
                    trapped.append(name)
                    raise W.Trap("genlayer_sdk." + name + " is not available offline")
                return f
            linker.define(store, "genlayer_sdk", imp.name, W.Func(store, imp.type, mk(imp.name)))
    cfg = W.WasiConfig()
    cfg.argv = ["py", "-B", "/probe/driver.py", mode]
    cfg.env = [["pwd", "/"], ["PYTHONHOME", "/py/std"], ["PYTHONPATH", "/py/std:/py/libs"]]
    cfg.stdout_file = log_path
    cfg.stderr_file = log_path + ".stderr"
    cfg.preopen_dir(os.path.join(root, "py"), "/py")
    cfg.preopen_dir(os.path.join(root, "probe"), "/probe")
    store.set_wasi(cfg)
    inst = linker.instantiate(store, det_mod)
    t0 = time.time()
    code = 0
    try:
        inst.exports(store)["_start"](store)
    except W.ExitTrap as e:
        code = e.code
    except W.Trap as e:
        code = "trap: " + str(e)[:300]
    return code, round(time.time() - t0, 2), trapped


def main():
    tarball, scratch, out_dir = sys.argv[1], sys.argv[2], sys.argv[3]
    os.makedirs(out_dir, exist_ok=True)
    root, det_path, sf_path = unpack(tarball, scratch)
    cfg = W.Config()
    engine = W.Engine(cfg)
    cache = os.path.join(scratch, "cwasm")
    os.makedirs(cache, exist_ok=True)
    det_mod, det_sha = load(engine, det_path, cache)
    sf_mod, sf_sha = load(engine, sf_path, cache)
    meta = {"wasmtime": W.__version__ if hasattr(W, "__version__") else "51.0.0",
            "cpython_det_wasm_sha256": det_sha, "softfloat_wasm_sha256": sf_sha,
            "runners_tarball_sha256": hashlib.sha256(open(tarball, "rb").read()).hexdigest(),
            "core_sha256": hashlib.sha256(core_text().encode()).hexdigest(), "runs": []}
    for rep in (1, 2):
        for mode in ("imports", "behaviour"):
            log = os.path.join(scratch, f"wasi_{mode}_run{rep}.log")
            code, secs, trapped = run_once(engine, det_mod, sf_mod, root, mode, log)
            text = open(log, encoding="utf-8", errors="replace").read()
            err = open(log + ".stderr", encoding="utf-8", errors="replace").read()
            rec = {"mode": mode, "run": rep, "exit": code, "seconds": secs, "host_calls": trapped,
                   "stderr_tail": err[-2000:]}
            if "@@PROBE58@@" in text:
                payload = text.split("@@PROBE58@@", 1)[1].split("@@END@@", 1)[0]
                open(os.path.join(out_dir, f"{mode}_run{rep}.json"), "w", encoding="utf-8").write(payload)
                rec["payload_sha256"] = hashlib.sha256(payload.encode()).hexdigest()
                rec["stdout_other_chars"] = len(text) - len(payload) - len("@@PROBE58@@@@END@@")
            else:
                rec["payload_sha256"] = None
            meta["runs"].append(rec)
            print(json.dumps(rec)[:300], flush=True)
    json.dump(meta, open(os.path.join(out_dir, "run_meta.json"), "w"), indent=1, sort_keys=True)


if __name__ == "__main__":
    main()
