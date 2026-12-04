"""Deploy storage.py with estimated fees on studionet and dump the receipt's key fields."""
import os, json, pathlib
from genlayer_py import create_account, create_client
from genlayer_py.chains import studionet
CODE = (pathlib.Path(os.environ.get("GLPY_REPO", ".")) / "tests/e2e/contracts/storage.py").read_text()
a = create_account(); c = create_client(chain=studionet, account=a)
fees = c.estimate_transaction_fees()
print("feeValue", fees["feeValue"])
tx = c.deploy_contract(code=CODE, account=a, args=["hello"], fees=fees)
r = c.wait_for_transaction_receipt(transaction_hash=tx, wait_until="finalized")
def short(v):
    s = json.dumps(v, default=str); return s if len(s) < 400 else s[:400] + "..."
lr = r["consensus_data"]["leader_receipt"][0]
print("LEADER_KEYS", sorted(lr.keys()))
print("LEADER_RESULT", json.dumps(lr.get("result"), default=str)[:800])
print("LEADER", json.dumps({k: lr.get(k) for k in ("execution_result","genvm_result","result","error")}, default=str)[:1500])
for k in sorted(r.keys()):
    print(k, "=", short(r[k]))
