"""Probe which contract header / API form studionet accepts today.

Deploys the genlayer-py e2e Storage contract (tests/e2e/contracts/storage.py) in four variants, each with
client.estimate_transaction_fees(), from fresh in-memory accounts, and prints the leader's result per variant.
Run from the genlayer-py repo root:  uv run python -I /path/probe_runner_api.py
"""
import pathlib, time
from genlayer_py import create_account, create_client
from genlayer_py.chains import studionet

orig = pathlib.Path("tests/e2e/contracts/storage.py").read_text()
modern_body = (orig.replace("import genlayer as gl\nfrom genlayer.types import *", "from genlayer import *")
                   .replace("gl.contract.Contract", "gl.Contract"))
PIN = "py-genlayer:1jb45aa8ynh2a9c9xn3b7qqh8sm5q93hwfp7jqmwsfhh8jpz09h6"  # pin used by genlayer-project-boilerplate
variants = {
    "A suite as-is (py-genlayer:test, old API)": orig,
    "B :latest header, old API": orig.replace("py-genlayer:test", "py-genlayer:latest"),
    "C :latest header, current API": modern_body.replace("py-genlayer:test", "py-genlayer:latest"),
    "D boilerplate pin, current API": modern_body.replace("py-genlayer:test", PIN),
    "E boilerplate pin, old API": orig.replace("py-genlayer:test", PIN),
}
import sys
if len(sys.argv) > 1:  # run only the variants whose letter is given, e.g. "E"
    variants = {k: v for k, v in variants.items() if k[0] in sys.argv[1]}
for name, code in variants.items():
    a = create_account(); c = create_client(chain=studionet, account=a)
    t0 = time.time()
    try:
        tx = c.deploy_contract(code=code, account=a, args=["hello"], fees=c.estimate_transaction_fees())
        r = c.wait_for_transaction_receipt(transaction_hash=tx, wait_until="finalized")
        lr = r["consensus_data"]["leader_receipt"]; lr = lr[0] if isinstance(lr, list) else lr
        res = lr.get("result") or {}
        out = f"{lr.get('execution_result')} | {res.get('status')} | {str(res.get('payload'))[:160]}"
        if lr.get("execution_result") == "SUCCESS":
            addr = r["data"]["contract_address"]
            out += f" | get_storage -> {c.read_contract(address=addr, function_name='get_storage')!r}"
    except Exception as e:
        out = f"{type(e).__name__}: {str(e)[:200]}"
    print(f"{name:45} {time.time()-t0:6.1f}s  {out}", flush=True)
