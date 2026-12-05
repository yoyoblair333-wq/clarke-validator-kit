"""Local GLSim arm (PREREG.md G1, G2): run GLSim (genlayer-testing-suite aa8f27f) in-process, produce one
FINALIZED and one FAILED transaction with GLSim's own sim_deploy / sim_call, then read both with the
four SDKs. No studionet traffic.

    <venv with genlayer-test[sim] from aa8f27f>/bin/python scripts/glsim_arm.py
"""
import json
import os
import subprocess
import sys
import threading
import time
import urllib.request

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PORT = 18547
EP = f"http://127.0.0.1:{PORT}/api"
JS1 = os.environ.get("JS1_ROOT", "/tmp/txsr/js1")
JS2 = os.environ.get("JS2_ROOT", "/tmp/txsr/js2")
PY20 = os.environ.get("PY20_PATH", "/tmp/txsr/src/gpy020")
PYREAD = os.environ.get("PY_READER", "/tmp/glsrc_venv/bin/python")


def rpc(m, p):
    req = urllib.request.Request(EP, data=json.dumps({"jsonrpc": "2.0", "id": 1, "method": m, "params": p}).encode(),
                                 headers={"Content-Type": "application/json"})
    return json.load(urllib.request.urlopen(req, timeout=120))


def main():
    import glsim
    import uvicorn
    from glsim.server import create_app
    app = create_app(num_validators=5, seed="tx-status-readings")
    store = app.state.store
    th = threading.Thread(target=lambda: uvicorn.run(app, host="127.0.0.1", port=PORT, log_level="warning"), daemon=True)
    th.start()
    time.sleep(3)
    out = {"glsim_module": os.path.relpath(glsim.__file__, "/"), "steps": {}}
    code = os.path.join(ROOT, "contracts/glsim_probe.py")
    d = rpc("sim_deploy", {"code_path": code, "args": []})
    out["steps"]["deploy"] = d
    addr = (d.get("result") or {}).get("contract_address")
    out["steps"]["ok"] = rpc("sim_call", {"to": addr, "method": "ok", "args": []})
    out["steps"]["boom"] = rpc("sim_call", {"to": addr, "method": "boom", "args": []})
    txs = {h: t.status.value for h, t in store.transactions.items()}
    out["store_statuses"] = txs
    failed = [h for h, s in txs.items() if s == "FAILED"]
    finalized = [h for h, s in txs.items() if s == "FINALIZED" and h != (d.get("result") or {}).get("tx_hash")]
    picks = {"FAILED": failed[0] if failed else None, "FINALIZED": finalized[0] if finalized else None}
    out["picked"] = picks
    out["raw"] = {k: {"eth_getTransactionByHash": rpc("eth_getTransactionByHash", [h]),
                      "gen_getTransactionStatus": rpc("gen_getTransactionStatus", [h])} for k, h in picks.items() if h}
    env = dict(os.environ, READ_KIND="glsim")
    sdk = {}
    for k, h in picks.items():
        if not h:
            continue
        sdk[k] = {}
        for lab, cmd, e in (
                ("js1.2.0", ["node", os.path.join(ROOT, "scripts/read_js.mjs"), JS1, EP, "get+wait", h], env),
                ("js2.2.0", ["node", os.path.join(ROOT, "scripts/read_js.mjs"), JS2, EP, "get+wait", h], env),
                ("py0.19.2", [PYREAD, "-I", os.path.join(ROOT, "scripts/read_py.py"), EP, "get+wait", h], env),
                ("py0.20", [PYREAD, os.path.join(ROOT, "scripts/read_py.py"), EP, "get+wait", h], dict(env, PYTHONPATH=PY20))):
            p = subprocess.run(cmd, capture_output=True, text=True, timeout=300, env=e)
            sdk[k][lab] = json.loads(p.stdout.strip().splitlines()[-1]) if p.stdout.strip() else {"stderr": p.stderr[-400:]}
    out["sdk"] = sdk
    with open(os.path.join(ROOT, "data/glsim/glsim_arm.json"), "w") as f:
        json.dump(out, f, indent=1, sort_keys=True, default=str)
        f.write("\n")
    print(json.dumps({"picked": picks, "store": txs}, indent=1))


if __name__ == "__main__":
    main()
