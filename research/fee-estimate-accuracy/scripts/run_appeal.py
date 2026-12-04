"""Appeal case: send simple() with the targeted estimate, wait for ACCEPTED, record the SDK's
appeal quote and the static estimate with one appeal round funded, appeal, and record the
FINALIZED transaction.

usage: python run_appeal.py <n> [--method simple|llm_one]
"""
import argparse
import json
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import common as C  # noqa: E402
from run_matrix import contract_address  # noqa: E402


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("n", type=int)
    ap.add_argument("--method", default="simple")
    a = ap.parse_args()
    c, acct = C.client("feeacc_appeal")
    addr = contract_address()
    for i in range(a.n):
        rec = {"type": "appeal_" + a.method, "i": i, "tag": "main", "fee_mode": "targeted", "budget_scale": 1.0,
               "sender": acct.address, "contract": addr, "function": a.method, "args": [], "started_at": C.now()}
        try:
            st = C.retry(lambda: C.static_estimates(c))
            rec["estimates"] = {k: v for k, v in st.items() if k != "policy"}
            rec["policy"] = st["policy"]
            ap1 = C.retry(lambda: c.estimate_transaction_fees({"rotations": [0, 0], "appealRounds": 1}))
            rec["estimates"]["sdk_appeal1"] = {"feeValue": ap1["feeValue"], "distribution": C.jsonable(ap1["distribution"])}
            tgt = C.retry(lambda: c.estimate_transaction_fees_for_write(address=addr, function_name=a.method, args=[]))
            rec["estimates"]["targeted"] = {"feeValue": tgt["feeValue"], "distribution": C.jsonable(tgt["distribution"]),
                                            "observed": C.jsonable(tgt.get("observed"))}
            fees = C.fees_from_estimate(tgt)
            rec["sent_fees"] = C.jsonable(fees)
            h = C.retry(lambda: c.write_contract(address=addr, function_name=a.method, args=[], fees=fees), tries=3)
            h = h if isinstance(h, str) else "0x" + h.hex().removeprefix("0x")
            rec["tx"] = h
            print("appeal", i, "sent", h, flush=True)
            # poll the appeal quote directly: studionet's finality window is 30 s
            t0, q = time.time(), None
            while time.time() - t0 < 1800 and q is None:
                try:
                    q = c.get_appeal_quote(h)
                except Exception as e:
                    rec["last_quote_error"] = str(e)[:300]
                    st = C.rpc("eth_getTransactionByHash", [h]).get("status")
                    if st in ("FINALIZED", "CANCELED", "UNDETERMINED_FINALIZED"):
                        break
                    time.sleep(1)
            if q is None:
                rec["appeal_error"] = "no appeal quote before finalization"
            else:
                rec["appeal_quote"] = C.jsonable(q)
                try:
                    c.appeal_transaction(h, value=q["total"], expected_decision_id=q["decision_id"])
                    rec["appealed_at"] = C.now()
                    print("appeal", i, "appealed", json.dumps(rec["appeal_quote"])[:300], flush=True)
                except Exception as e:
                    rec["appeal_error"] = str(e)[:800]
                    print("appeal", i, "APPEAL ERROR", rec["appeal_error"][:300], flush=True)
            tx = C.wait(h, ("FINALIZED", "CANCELED", "UNDETERMINED_FINALIZED"))
            C.save_raw(f"appeal_{a.method}_main_{i:02d}_{h[2:12]}", tx)
            rec["status"] = tx.get("status")
            rec["result_name"] = tx.get("result_name")
            rec["rounds"] = [x.get("consensus_round") for x in (tx.get("consensus_history") or {}).get("consensus_results") or []]
            fa = (tx.get("data") or {}).get("fee_accounting") or {}
            print("appeal", i, rec["status"], rec["rounds"], "spent", fa.get("primary_fee_spent"),
                  "bonds", fa.get("appeal_bonds_total"), flush=True)
        except Exception as e:
            rec["fatal"] = str(e)[:800]
            print("appeal", i, "ERROR", rec["fatal"][:300], flush=True)
        C.append_run(rec)


if __name__ == "__main__":
    main()
