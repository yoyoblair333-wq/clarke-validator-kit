"""Carry-over: five research/direct-mode-fidelity cases through GLSim's JSON-RPC with genlayer-py (arm Gp).

venv/bin/python -I harness/run_carry.py --arm Gp --proxy http://127.0.0.1:PORT --out data/results/Gp_carry.json
The studionet side is the outcome recorded in research/direct-mode-fidelity/results/matrix.json (not re-sent).
"""
import argparse
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from run_py_lib import ROOT, Runner, load_key  # noqa: E402

CASES = {"ROLL01": ("run", 0), "FLT01": ("run", 0), "RET01": ("run", 0), "DISP01": ("helper", 0), "DISP02": ("run", 1)}


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--arm", required=True)
    p.add_argument("--proxy", required=True)
    p.add_argument("--out", required=True)
    a = p.parse_args()
    from genlayer_py import create_account, create_client
    from genlayer_py.chains import localnet
    R = Runner(a)
    client = create_client(chain=localnet, endpoint=a.proxy + "/", account=create_account(load_key()))
    fees = R.sdk("C:fee_estimate", lambda: client.estimate_transaction_fees())
    for cid, (method, value) in CASES.items():
        code = open(os.path.join(ROOT, "contracts/carryover", cid + ".py")).read()
        h = R.sdk(f"C_{cid}:deploy", lambda: client.deploy_contract(code=code, args=[], fees=fees))
        t = R.wait(f"C_{cid}:wait_deploy", h)
        addr = t.get("to_address")
        hw = R.sdk(f"C_{cid}:write", lambda: client.write_contract(address=addr, function_name=method, args=[], value=value, fees=fees))
        if hw:
            R.wait(f"C_{cid}:wait", hw)
            R.rpc(f"C_{cid}:tx", "eth_getTransactionByHash", [hw])
            R.sdk(f"C_{cid}:tx_sdk", lambda: client.get_transaction(transaction_hash=hw))
        R.sdk(f"C_{cid}:dump", lambda: client.read_contract(address=addr, function_name="dump"))
    R.save()


main()
