"""X01 (GLSim only) and X02 (both arms): server-state scenarios, each on its own fresh server for arm G.

venv/bin/python -I harness/run_x.py --arm G|S --proxy http://127.0.0.1:PORT --out data/results/ARM_x.json --which X01|X02
"""
import argparse
import json
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--arm", required=True)
    p.add_argument("--proxy", required=True)
    p.add_argument("--out", required=True)
    p.add_argument("--which", required=True)
    a = p.parse_args()
    import run_py_lib as L
    from genlayer_py import create_account, create_client
    from genlayer_py.chains import localnet, studionet

    R = L.Runner(a)
    if os.path.exists(a.out):
        R.out = json.load(open(a.out))
    chain = studionet if a.arm == "S" else localnet
    flavour = "v02" if a.arm == "S" else "v03"
    box = open(os.path.join(ROOT, f"contracts/box_{flavour}.py")).read()
    acct = create_account(L.load_key())
    client = create_client(chain=chain, endpoint=a.proxy + "/", account=acct)
    fees = R.out.get("x_fees")
    if fees is None:
        fees = R.sdk("X:fee_estimate", lambda: client.estimate_transaction_fees())
        R.out["x_fees"] = L.jsonable(fees)
    if a.which == "X01":
        # a runner hash that is not in the GenVM bundle, then the normal Box
        missing = box.replace("py-genlayer:latest", "py-genlayer:1zr6nqk597d97kg0dyxg0shhrykx5v02zjgnyrajapy4wlqvfvwh", 1)
        h1 = R.sdk("X01:deploy_missing_runner", lambda: client.deploy_contract(code=missing, args=["a"], fees=fees))
        R.wait("X01:wait1", h1)
        R.rpc("X01:tx1", "eth_getTransactionByHash", [h1])
        h2 = R.sdk("X01:deploy_valid", lambda: client.deploy_contract(code=box, args=["b"], fees=fees))
        R.wait("X01:wait2", h2)
        R.rpc("X01:tx2", "eth_getTransactionByHash", [h2])
    elif a.which == "X03":
        bad = open(os.path.join(ROOT, f"contracts/badctor_{flavour}.py")).read()
        for i, step in enumerate(("deploy", "schema", "deploy")):
            if step == "schema":
                R.rpc("X03:schema", "gen_getContractSchemaForCode", ["0x" + bad.encode().hex()])
                continue
            h = R.sdk(f"X03:deploy{i}", lambda: client.deploy_contract(code=box, args=["x03"], fees=fees))
            R.wait(f"X03:wait{i}", h)
            R.rpc(f"X03:tx{i}", "eth_getTransactionByHash", [h])
    else:
        code = box.replace('"""GLSim conformance probe: Box', '"""GLSim conformance probe X02: Box', 1)
        R.rpc("X02:schema", "gen_getContractSchemaForCode", ["0x" + code.encode().hex()])
        h = R.sdk("X02:deploy", lambda: client.deploy_contract(code=code, args=["x02"], fees=fees))
        if h:
            R.wait("X02:wait", h)
            R.rpc("X02:tx", "eth_getTransactionByHash", [h])
    R.out["finished_" + a.which] = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
    R.save()


main()
