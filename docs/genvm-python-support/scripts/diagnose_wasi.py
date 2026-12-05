#!/usr/bin/env python3
"""Deviation D2 diagnostic: find the step of behaviour() that stops the interpreter (offline WASI host).

    <venv with wasmtime==51.0.0>/bin/python scripts/diagnose_wasi.py <scratch-dir> data/diagnose

Uses the /py tree and the cached modules that scripts/run_wasi.py built in <scratch-dir>. Runs
behaviour() once with every _run step announced on stdout before it starts ("@@STEP@@ key"),
so the last announced step is the one that was running when the instance stopped. Then runs
behaviour() again with that step skipped, and repeats until a run finishes, so every step
that stops the interpreter is found. Writes data/diagnose/wasi_diagnose.json with the full trap
text. Nothing here changes the probe core.
"""
import json
import os
import sys

import wasmtime as W

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import run_wasi  # noqa: E402

DRIVER = r'''import sys
ns = {"__name__": "probe_core"}
exec(compile(open("/probe/core.py").read(), "/probe/core.py", "exec"), ns)
orig = ns["_run"]
skip = set(sys.argv[2].split(",")) if len(sys.argv) > 2 and sys.argv[2] else set()
only = sys.argv[1]
cur = [None]
def traced(fields, key, fn):
    q = cur[0] + "." + key
    if q in skip:
        fields[key] = "<skipped>"
        return
    sys.stdout.write("@@STEP@@" + q + "\n"); sys.stdout.flush()
    orig(fields, key, fn)
    sys.stdout.write("@@DONE@@" + q + "=" + fields[key][:120] + "\n"); sys.stdout.flush()
ns["_run"] = traced
for k, fn in ns["BEHAVIOUR"]:
    if only != "all" and k != only:
        continue
    cur[0] = k
    sys.stdout.write("@@GROUP@@" + k + "\n"); sys.stdout.flush()
    f = {}
    try:
        fn(f)
    except BaseException as e:
        sys.stdout.write("@@GROUPERR@@" + type(e).__name__ + "\n")
sys.stdout.write("@@FINISHED@@\n")
'''


PHASE2_HEAD = "import io, base64\nfrom PIL import Image\ntry:\n"
PHASE2_TAIL = "\nexcept BaseException as e:\n    r = '!' + type(e).__name__ + ': ' + str(e)[:150]\nprint('@@RESULT@@' + repr(r), flush=True)\n"
_ENC = "    b = io.BytesIO(); Image.new('RGB', (4, 4), (10, 20, 30)).save(b, '%s'); r = len(b.getvalue())"
_DEC = "    im = Image.open(io.BytesIO(base64.b64decode('%s'))); im.load(); r = [im.format, im.mode, list(im.size)]"
PHASE2 = {
    "gif_encode": _ENC % "GIF",
    "gif_decode": _DEC % "R0lGODdhBAAEAIEAAAoUHgAAAAAAAAAAACwAAAAABAAEAAAICQABCBxIsCCAgAA7",
    "webp_encode": _ENC % "WEBP",
    "webp_decode": _DEC % "UklGRi4AAABXRUJQVlA4ICIAAABwAQCdASoEAAQAAUAmJZQCdAFAAAD+/DeBV/fU6D4r4AAA",
    "png_encode_control": _ENC % "PNG",
}


def run(engine, det, sf, root, args, log, script="/probe/diag.py"):
    store = W.Store(engine)
    linker = W.Linker(engine)
    linker.define_wasi()
    linker.define_instance(store, "softfloat", linker.instantiate(store, sf))
    for imp in det.imports:
        if imp.module == "genlayer_sdk":
            linker.define(store, "genlayer_sdk", imp.name,
                          W.Func(store, imp.type, lambda *a: (_ for _ in ()).throw(W.Trap("host call"))))
    cfg = W.WasiConfig()
    cfg.argv = ["py", "-B", script, *args]
    cfg.env = [["pwd", "/"], ["PYTHONHOME", "/py/std"], ["PYTHONPATH", "/py/std:/py/libs"]]
    cfg.stdout_file = log
    cfg.stderr_file = log + ".stderr"
    cfg.preopen_dir(os.path.join(root, "py"), "/py")
    cfg.preopen_dir(os.path.join(root, "probe"), "/probe")
    store.set_wasi(cfg)
    inst = linker.instantiate(store, det)
    exit_ = 0
    try:
        inst.exports(store)["_start"](store)
    except W.ExitTrap as e:
        exit_ = e.code
    except W.Trap as e:
        exit_ = "trap: " + str(e)
    out = open(log, encoding="utf-8", errors="replace").read()
    steps = [l[8:] for l in out.splitlines() if l.startswith("@@STEP@@")]
    done = [l[8:].split("=", 1)[0] for l in out.splitlines() if l.startswith("@@DONE@@")]
    return {"args": args, "exit": exit_, "finished": "@@FINISHED@@" in out,
            "last_step_started": steps[-1] if steps else None,
            "last_step_unfinished": steps[-1] if steps and (not done or done[-1] != steps[-1]) else None,
            "steps_started": len(steps), "steps_done": len(done),
            "stderr_tail": open(log + ".stderr", encoding="utf-8", errors="replace").read()[-1500:]}


def main():
    scratch, out_dir = sys.argv[1], sys.argv[2]
    os.makedirs(out_dir, exist_ok=True)
    root = os.path.join(scratch, "wasi_root")
    open(os.path.join(root, "probe", "diag.py"), "w").write(DRIVER)
    open(os.path.join(root, "probe", "core.py"), "w", encoding="utf-8").write(run_wasi.core_text())  # v1 core
    engine = W.Engine(W.Config())
    det, _ = run_wasi.load(engine, os.path.join(scratch, "cpython_1b", "cpython.det.wasm"), os.path.join(scratch, "cwasm"))
    sf, _ = run_wasi.load(engine, os.path.join(scratch, "softfloat_08", "softfloat.wasm"), os.path.join(scratch, "cwasm"))
    res = {"core_sha256": run_wasi.hashlib.sha256(run_wasi.core_text().encode()).hexdigest(), "runs": []}
    skip = []
    for i in range(6):  # find every step that stops the interpreter, one at a time
        r = run(engine, det, sf, root, ["all", ",".join(skip)], os.path.join(scratch, f"diag_{i}.log"))
        res["runs"].append(r)
        print(json.dumps({k: (v[:400] if isinstance(v, str) else v) for k, v in r.items()}), flush=True)
        if r["finished"] or not r["last_step_unfinished"]:
            break
        skip.append(r["last_step_unfinished"])
    res["steps_that_stop_the_interpreter"] = skip
    # Phase 2: split each failing round trip into encode and decode, one fresh instance each.
    # The decode inputs are 4x4 RGB images saved by Pillow 11.3.0 under CPython 3.13.18.
    res["phase2"] = {}
    for label, code in PHASE2.items():
        open(os.path.join(root, "probe", "p2.py"), "w").write(PHASE2_HEAD + code + PHASE2_TAIL)
        r = run(engine, det, sf, root, [], os.path.join(scratch, f"p2_{label}.log"), script="/probe/p2.py")
        out = open(os.path.join(scratch, f"p2_{label}.log"), encoding="utf-8", errors="replace").read()
        r["result_line"] = next((l for l in out.splitlines() if l.startswith("@@RESULT@@")), None)
        r["trap_cause"] = r["exit"].rsplit("Caused by:", 1)[-1].strip() if isinstance(r["exit"], str) else None
        res["phase2"][label] = {k: r[k] for k in ("exit", "result_line", "trap_cause")}
        res["phase2"][label]["exit"] = r["exit"] if not isinstance(r["exit"], str) else "trap"
        print(label, json.dumps(res["phase2"][label]), flush=True)
    json.dump(res, open(os.path.join(out_dir, "wasi_diagnose.json"), "w"), indent=1, sort_keys=True)


if __name__ == "__main__":
    main()
