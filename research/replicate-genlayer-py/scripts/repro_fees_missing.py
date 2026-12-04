"""Minimal reproduction: a default deploy on studionet reverts with FeesDistributionMissing.

Usage (from any genlayer-py environment):
    python repro_fees_missing.py            # default call, no fees argument
    python repro_fees_missing.py --with-fees  # same call with client.estimate_transaction_fees()
Uses a fresh throw-away account created in memory; no keys are read or printed.
"""
import sys
import genlayer_py
from genlayer_py import create_account, create_client
from genlayer_py.chains import studionet

import pathlib
# storage.py from genlayer-py tests/e2e/contracts (path given by GLPY_REPO or cwd)
import os
CODE = (pathlib.Path(os.environ.get("GLPY_REPO", ".")) / "tests/e2e/contracts/storage.py").read_text()

with_fees = "--with-fees" in sys.argv
print("genlayer-py", getattr(genlayer_py, "__version__", "?"), "| with_fees =", with_fees)
account = create_account()
client = create_client(chain=studionet, account=account)
kwargs = {}
if with_fees:
    kwargs["fees"] = client.estimate_transaction_fees()
try:
    tx = client.deploy_contract(code=CODE, account=account, args=["hello"], **kwargs)
    receipt = client.wait_for_transaction_receipt(transaction_hash=tx, wait_until="finalized")
    from genlayer_py.assertions import tx_execution_succeeded
    print("status", receipt.get("status_name"), "| execution_succeeded", tx_execution_succeeded(receipt))
    addr = receipt["data"]["contract_address"]
    print("deployed", addr, "->", client.read_contract(address=addr, function_name="get_storage"))
    print("RESULT: OK")
except Exception as e:
    print("RESULT:", type(e).__name__, str(e)[:300])
