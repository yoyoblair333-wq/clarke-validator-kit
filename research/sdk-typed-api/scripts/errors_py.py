"""M6 error scenarios for genlayer-py. Run with the subject venv's python:
    <venv>/bin/python -I scripts/errors_py.py <label> <out.json>
Starts scripts/mockrpc.py on a free port; S07 uses a closed port.
"""
import json, os, socket, subprocess, sys, time, traceback
HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
label, out_path = sys.argv[1], sys.argv[2]
def free_port():
    s = socket.socket(); s.bind(("127.0.0.1", 0)); p = s.getsockname()[1]; s.close(); return p
port, closed = free_port(), free_port()
srv = subprocess.Popen(["python3", "-I", os.path.join(HERE, "scripts/mockrpc.py"), str(port)], stdout=subprocess.PIPE, text=True)
assert srv.stdout.readline().strip() == "ready"
import importlib.metadata as md
from genlayer_py import create_account, create_client
from genlayer_py.abi import calldata
from genlayer_py.chains import localnet
ADDR = "0xc04a9808F35014448a3a2Ac9FECD11C57d7B1D50"
TXH = json.load(open(os.path.join(HERE, "data/mock/tx_pending.json")))["hash"]
def url(s): return f"http://127.0.0.1:{port}/{s}"
def client(s, account=True):
    return create_client(chain=localnet, endpoint=url(s), account=create_account() if account else None)
SCEN = {
    "S01": lambda: client("S01", account=False).write_contract(address=ADDR, function_name="set", args=[1]),
    "S02": lambda: client("S02").read_contract(address="0x123", function_name="get", args=[]),
    "S03": lambda: calldata.encode(1.5),
    "S04": lambda: calldata.decode(bytes([0xFF])),
    "S05": lambda: client("S05").read_contract(address=ADDR, function_name="get", args=[]),
    "S06": lambda: client("S06").read_contract(address=ADDR, function_name="get", args=[]),
    "S07": lambda: create_client(chain=localnet, endpoint=f"http://127.0.0.1:{closed}/S07", account=create_account()).read_contract(address=ADDR, function_name="get", args=[]),
    "S08": lambda: client("S08").get_transaction(transaction_hash=TXH),
    "S09": lambda: client("S09").wait_for_transaction_receipt(transaction_hash=TXH, retries=2, interval=10),
    "S10": lambda: client("S10").get_transaction(transaction_hash=TXH),
    "S11": lambda: create_account("0x1234"),
    "S12": lambda: client("S12").get_transaction(transaction_hash="0xzz"),
}
TARGET_SETUP = {"S01", "S02", "S05", "S06", "S08", "S09", "S10", "S12"}
res = []
for sid, fn in SCEN.items():
    stage = "target"
    try:
        v = fn(); r = {"outcome": "NO_ERROR", "returned": repr(v)[:300]}
    except BaseException as e:
        tb = traceback.extract_tb(e.__traceback__)
        stage = "setup" if any(f.name in ("create_client", "initialize_consensus_smart_contract") for f in tb) else "target"
        r = {"outcome": "ERROR", "exc_type": f"{type(e).__module__}.{type(e).__qualname__}", "message": str(e)[:600], "stage": stage}
    r["scenario"] = sid; res.append(r)
srv.terminate()
json.dump({"sdk": "genlayer-py", "label": label, "version": md.version("genlayer-py"), "results": res}, open(out_path, "w"), indent=1)
for r in res: print(r["scenario"], r["outcome"], r.get("exc_type", ""), (r.get("message") or r.get("returned", ""))[:140].replace("\n", " "))
