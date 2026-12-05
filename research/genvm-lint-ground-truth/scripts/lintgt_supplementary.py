"""Supplementary run S1 (not pre-registered; README "Deviations"): re-run one case with fees estimated by
simulation of the actual write call (estimate_transaction_fees_for_write), which budgets emitted messages.
The pre-registered run used the generic estimate, whose fee policy allowed 0 messages per transaction.
Writes data/runtime_supplementary/<case>.json; the pre-registered record is not touched.

python -I scripts/lintgt_supplementary.py E023-neg-emit-outside
"""
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import lintgt_live as L  # noqa: E402

OUT = os.path.join(L.ROOT, "data", "runtime_supplementary")


def main():
    from genlayer_py import create_account, create_client
    from genlayer_py.chains import studionet
    from web3 import Web3
    cid = sys.argv[1]
    case = {c["id"]: c for c in json.load(open(os.path.join(L.ROOT, "corpus", "cases.json")))["cases"]}[cid]
    acct = create_account(L.load_key("glint-gt-0"))
    client = create_client(chain=studionet, account=acct)
    code = open(os.path.join(L.ROOT, "corpus", case["file"]), encoding="utf-8").read()
    rec = {"id": cid, "variant": "fees=estimate_transaction_fees_for_write", "started": L.now(), "calls": []}
    h = client.deploy_contract(code=code, args=[], fees=client.estimate_transaction_fees())
    rec["deploy"] = L.wait(h if isinstance(h, str) else "0x" + bytes(h).hex())
    addr = Web3.to_checksum_address(rec["deploy"].get("to") or rec["deploy"].get("contract_address"))
    rec["address"] = addr
    for call in case["calls"]:
        fees = client.estimate_transaction_fees_for_write(address=addr, function_name=call["fn"], args=call["args"])
        h = client.write_contract(address=addr, function_name=call["fn"], args=call["args"], fees=fees)
        rec["calls"].append(dict(L.wait(h if isinstance(h, str) else "0x" + bytes(h).hex()), fn=call["fn"]))
    rec["view"] = L.read_view(client, addr, case)
    rec["finished"] = L.now()
    os.makedirs(OUT, exist_ok=True)
    with open(os.path.join(OUT, cid + ".json"), "w") as f:
        json.dump(rec, f, indent=1, sort_keys=True, default=str)
        f.write("\n")
    print(cid, rec["deploy"].get("status"), [c.get("status") for c in rec["calls"]], rec["view"])


if __name__ == "__main__":
    main()
