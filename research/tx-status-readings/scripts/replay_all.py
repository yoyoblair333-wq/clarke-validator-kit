"""Replay every recorded studionet record through all four SDKs, offline (PREREG.md section 5, NC4).

For each snapshot in data/live/raw/ (one eth_getTransactionByHash answer), a local replay server
serves exactly that record (plus the recorded sim_getConsensusContract answer that genlayer-py's
client asks for at start-up), and each SDK runs getTransaction / get_transaction and its default
wait-for-receipt check with zero retries. No network.

    /tmp/glsrc_venv/bin/python -I scripts/replay_all.py
Environment as for live_studionet.py (JS1_ROOT, JS2_ROOT, PY20_PATH).
"""
import glob
import json
import os
import socket
import subprocess
import sys
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
JS1 = os.environ.get("JS1_ROOT", "/tmp/txsr/js1")
JS2 = os.environ.get("JS2_ROOT", "/tmp/txsr/js2")
PY20 = os.environ.get("PY20_PATH", "/tmp/txsr/src/gpy020")
PYBIN = sys.executable
OUT = os.path.join(ROOT, "data/replay")


def free_port():
    s = socket.socket()
    s.bind(("127.0.0.1", 0))
    p = s.getsockname()[1]
    s.close()
    return p


def readers(endpoint, h):
    env = dict(os.environ, READ_KIND="replay")
    jobs = {
        "js1.2.0": ["node", os.path.join(ROOT, "scripts/read_js.mjs"), JS1, endpoint, "get+wait", h],
        "js2.2.0": ["node", os.path.join(ROOT, "scripts/read_js.mjs"), JS2, endpoint, "get+wait", h],
        "py0.19.2": [PYBIN, "-I", os.path.join(ROOT, "scripts/read_py.py"), endpoint, "get+wait", h],
        "py0.20": [PYBIN, os.path.join(ROOT, "scripts/read_py.py"), endpoint, "get+wait", h],
    }
    out = {}
    for k, cmd in jobs.items():
        e = dict(env, PYTHONPATH=PY20) if k == "py0.20" else env
        p = subprocess.run(cmd, capture_output=True, text=True, timeout=180, env=e)
        out[k] = json.loads(p.stdout.strip().splitlines()[-1]) if p.stdout.strip() else {"stderr": p.stderr[-400:]}
    return out


def main():
    os.makedirs(OUT, exist_ok=True)
    cc = json.load(open(os.path.join(ROOT, "data/live/consensus_contract.json")))
    run = json.load(open(os.path.join(ROOT, "data/live/run.json")))
    files = sorted(f for f in glob.glob(os.path.join(ROOT, "data/live/raw/*.json")) if ".sdk_" not in f)
    for f in files:
        name = os.path.basename(f)
        dst = os.path.join(OUT, name.replace(".json", ".replay.json"))
        if os.path.exists(dst):
            continue
        snap = json.load(open(f))
        raw = snap.get("raw")
        if not isinstance(raw, dict):
            continue
        fx = os.path.join(OUT, "_fixture.json")
        json.dump({"eth_chainId": hex(run["chain_id"]), "methods": {"sim_getConsensusContract": cc},
                   "transactions": {snap["hash"]: raw}}, open(fx, "w"))
        port = free_port()
        log = os.path.join(OUT, "_calls.log")
        if os.path.exists(log):
            os.remove(log)
        srv = subprocess.Popen([PYBIN, "-I", os.path.join(ROOT, "scripts/replay_server.py"), fx, str(port), log])
        time.sleep(0.6)
        try:
            res = readers(f"http://127.0.0.1:{port}", snap["hash"])
        finally:
            srv.terminate()
            srv.wait()
        calls = [json.loads(x)["method"] for x in open(log)] if os.path.exists(log) else []
        rec = {"snapshot": name, "hash": snap["hash"], "raw_status": raw.get("status"), "server_methods": sorted(set(calls)),
               "unrecorded_methods": sorted({m for m in calls if m not in ("eth_getTransactionByHash", "eth_chainId", "sim_getConsensusContract")}),
               "sdk": res}
        with open(dst, "w") as g:
            json.dump(rec, g, indent=1, sort_keys=True)
            g.write("\n")
        print(name, raw.get("status"), {k: ((v.get("reads") or {}).get(snap["hash"]) or {}).get("get", {}).get("ok") for k, v in res.items()}, flush=True)
    for x in ("_fixture.json", "_calls.log"):
        p = os.path.join(OUT, x)
        if os.path.exists(p):
            os.remove(p)


if __name__ == "__main__":
    main()
