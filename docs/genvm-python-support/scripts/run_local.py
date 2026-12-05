#!/usr/bin/env python3
"""Run the probe in CPython (reference) or in genlayer-test Direct Mode, each mode in a fresh process, twice.

    python3 scripts/run_local.py cpython <python-with-numpy-2.2.0-and-pillow-11.3.0> data/cpython
    python3 scripts/run_local.py direct  <python-of-a-genlayer-test-0.29.2-venv>       data/direct

cpython: the probe core (the text between the markers in contracts/py_support_probe.py) is
         exec'd unchanged by `<python> -I -B` in a fresh process. No genlayer package is on the
         path, so "genlayer" and "cloudpickle" are expected to fail there.
direct:  what a test author writes: VMContext(), deploy_contract(contract), c.imports() /
         c.behaviour(). genlayer-test 0.29.2 resolves the contract's runner hash
         (py-genlayer:1jb45aa8...) from the GenVM v0.3.0-rc7 runners bundle, which this script
         expects at $HOME/.cache/gltest-direct/genvm-universal-v0.3.0-rc7.tar.xz (set
         PSUP_DIRECT_HOME to choose $HOME). No network access is needed.

Each child runs in a fresh empty working directory, gets stdin from /dev/null, BROWSER=true (so `import antigravity` cannot open a
browser), LC_ALL/LANG unset, and a 600 s timeout. Output: <out>/{imports,behaviour}_run{1,2}.json
plus <out>/run_meta.json (interpreter, versions, exit codes, payload sha256).
"""
import hashlib
import json
import os
import shutil
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
CONTRACT = os.path.join(ROOT, "contracts", "py_support_probe.py")

CPY_CHILD = r"""
import sys
src = open(sys.argv[1], encoding="utf-8").read()
core = src[src.index("# --- probe core begin ---"):src.index("# --- probe core end ---")]
ns = {"__name__": "probe_core"}
exec(compile(core, "probe_core", "exec"), ns)
out = ns["probe_imports"]() if sys.argv[2] == "imports" else ns["probe_behaviour"]()
sys.stdout.write("\n@@PROBE58@@" + out + "@@END@@\n")
"""

DIRECT_CHILD = r"""
import sys
from gltest.direct.vm import VMContext
from gltest.direct.loader import deploy_contract, create_address
vm = VMContext()
with vm.activate():
    vm.sender = create_address("psup-sender")
    c = deploy_contract(sys.argv[1], vm)
    out = c.imports() if sys.argv[2] == "imports" else c.behaviour()
sys.stdout.write("\n@@PROBE58@@" + out + "@@END@@\n")
"""


def main():
    kind, py, out_dir = sys.argv[1], sys.argv[2], sys.argv[3]
    os.makedirs(out_dir, exist_ok=True)
    env = {k: v for k, v in os.environ.items() if k not in ("LC_ALL", "LANG", "LANGUAGE", "PYTHONPATH",
                                                           "PYTHONHASHSEED", "GENVM_PREBUILT_DIR")}
    env["BROWSER"] = "true"
    if kind == "direct" and os.environ.get("PSUP_DIRECT_HOME"):
        env["HOME"] = os.environ["PSUP_DIRECT_HOME"]
    child = CPY_CHILD if kind == "cpython" else DIRECT_CHILD
    flags = ["-I", "-B"] if kind == "cpython" else ["-B"]
    vers = subprocess.run([py, "-c", "import sys,importlib.metadata as m\n"
                           "def v(n):\n try: return m.version(n)\n except Exception: return None\n"
                           "print(__import__('json').dumps({'python': sys.version, 'numpy': v('numpy'), "
                           "'pillow': v('pillow'), 'genlayer-test': v('genlayer-test'), 'genlayer-py': v('genlayer-py')}))"],
                          capture_output=True, text=True, env=env).stdout
    meta = {"kind": kind, "interpreter": json.loads(vers), "contract_sha256":
            hashlib.sha256(open(CONTRACT, "rb").read()).hexdigest(), "runs": []}
    cwd = tempfile.mkdtemp(prefix="psup58_cwd_")  # empty working directory: nothing on '' can shadow a module
    for rep in (1, 2):
        for mode in ("imports", "behaviour"):
            p = subprocess.run([py, *flags, "-c", child, CONTRACT, mode], capture_output=True, text=True,
                               env=env, stdin=subprocess.DEVNULL, timeout=600, cwd=cwd)
            rec = {"mode": mode, "run": rep, "exit": p.returncode, "stderr_tail": p.stderr[-2000:]}
            if "@@PROBE58@@" in p.stdout:
                payload = p.stdout.split("@@PROBE58@@", 1)[1].split("@@END@@", 1)[0]
                open(os.path.join(out_dir, f"{mode}_run{rep}.json"), "w", encoding="utf-8").write(payload)
                rec["payload_sha256"] = hashlib.sha256(payload.encode()).hexdigest()
            else:
                rec["payload_sha256"] = None
                rec["stdout_tail"] = p.stdout[-2000:]
            meta["runs"].append(rec)
            print(json.dumps(rec)[:300], flush=True)
    shutil.rmtree(cwd, ignore_errors=True)
    json.dump(meta, open(os.path.join(out_dir, "run_meta.json"), "w"), indent=1, sort_keys=True)


if __name__ == "__main__":
    main()
