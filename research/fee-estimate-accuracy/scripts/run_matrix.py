"""Send one transaction type N times on studionet, recording the SDK estimates made just before
each send and the full transaction (with fee_accounting) once it is FINALIZED.

usage: python run_matrix.py <type> <n> [--fee-mode targeted|sdk_default|sdk_rotations0|studio_default]
                                       [--budget-scale X]

types: deploy simple fetch llm_one llm_multi store_1k store_16k store_64k disagree
Writes go to the contract in data/contract.json (deployed by the first `deploy` run).
--budget-scale multiplies the chosen estimate's executionBudgetPerRound (and recomputes feeValue
with the SDK) to probe what happens when the deposit is too small.
"""
import argparse
import json
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import common as C  # noqa: E402

CALLS = {
    "simple": ("simple", []),
    "fetch": ("fetch", ["https://example.com/"]),
    "llm_one": ("llm_one", []),
    "llm_multi": ("llm_multi", [3]),
    "store_1k": ("store_big", [1024]),
    "store_16k": ("store_big", [16384]),
    "store_64k": ("store_big", [65536]),
    "disagree": ("disagree", []),
}
CONTRACT_FILE = os.path.join(C.DATA, "contract.json")


def contract_address():
    return json.load(open(CONTRACT_FILE))["address"]


def scaled(c, est, scale):
    d = dict(est["distribution"])
    d["executionBudgetPerRound"] = int(int(d["executionBudgetPerRound"]) * scale)
    opts = {k: d[k] for k in ("leaderTimeunitsAllocation", "validatorTimeunitsAllocation", "appealRounds",
                              "executionBudgetPerRound", "rotations")}
    e2 = c.estimate_transaction_fees(opts)
    return {"distribution": e2["distribution"], "feeValue": e2["feeValue"]}


def one(c, acct, kind, i, fee_mode, budget_scale, tag):
    rec = {"type": kind, "i": i, "tag": tag, "fee_mode": fee_mode, "budget_scale": budget_scale,
           "sender": acct.address, "started_at": C.now()}
    st = C.retry(lambda: C.static_estimates(c))
    rec["estimates"] = {k: v for k, v in st.items() if k != "policy"}
    rec["policy"] = st["policy"]
    code = open(C.CONTRACT).read()
    if kind == "deploy":
        rec["function"] = "__init__"
        chosen = c.estimate_transaction_fees() if fee_mode == "sdk_default" else None
    else:
        fn, args = CALLS[kind]
        rec["function"], rec["args"] = fn, args
        addr = contract_address()
        rec["contract"] = addr
        t0 = time.time()
        try:
            tgt = C.retry(lambda: c.estimate_transaction_fees_for_write(address=addr, function_name=fn, args=args), tries=3)
            rec["estimate_seconds"] = round(time.time() - t0, 1)
            rec["estimates"]["targeted"] = {
                "feeValue": tgt["feeValue"],
                "distribution": C.jsonable(tgt["distribution"]),
                "observed": C.jsonable(tgt.get("observed")),
                "simulation_fee_report": C.jsonable((tgt.get("simulation") or {}).get("feeReport")),
            }
        except Exception as e:
            rec["estimates"]["targeted_error"] = str(e)[:500]
            tgt = None
        chosen = {"targeted": tgt}.get(fee_mode)
    if fee_mode == "sdk_rotations0":
        chosen = c.estimate_transaction_fees({"rotations": [0], "appealRounds": 0})
    if fee_mode == "studio_default":
        d = st["studio_default"]
        chosen = {"distribution": {k: (v if k == "rotations" else int(v)) for k, v in d["distribution"].items()},
                  "feeValue": d["feeValue"]}
        chosen["distribution"]["rotations"] = [int(x) for x in d["distribution"]["rotations"]]
    if chosen is None:
        rec["error"] = "no estimate for fee mode"
        C.append_run(rec)
        return rec
    fees = C.fees_from_estimate(chosen)
    if budget_scale != 1.0:
        fees = scaled(c, chosen, budget_scale)
    rec["sent_fees"] = C.jsonable(fees)
    try:
        if kind == "deploy":
            h = C.retry(lambda: c.deploy_contract(code=code, args=[], fees=fees), tries=3)
        else:
            h = C.retry(lambda: c.write_contract(address=addr, function_name=fn, args=args, fees=fees), tries=3)
    except Exception as e:
        rec["send_error"] = str(e)[:800]
        print(kind, i, "SEND ERROR", rec["send_error"][:200], flush=True)
        C.append_run(rec)
        return rec
    h = h if isinstance(h, str) else "0x" + h.hex().removeprefix("0x")
    rec["tx"] = h
    rec["sent_at"] = C.now()
    print(kind, i, "sent", h, flush=True)
    try:
        tx = C.wait(h, ("FINALIZED", "CANCELED", "UNDETERMINED_FINALIZED"))
    except TimeoutError as e:
        rec["wait_error"] = str(e)
        C.append_run(rec)
        return rec
    rec["finalized_at"] = C.now()
    C.save_raw(f"{kind}_{tag}_{i:02d}_{h[2:12]}", tx)
    rec["status"] = tx.get("status")
    rec["result_name"] = tx.get("result_name")
    rec["rounds"] = [x.get("consensus_round") for x in (tx.get("consensus_history") or {}).get("consensus_results") or []]
    if kind == "deploy" and not os.path.exists(CONTRACT_FILE):
        addr = (tx.get("data") or {}).get("contract_address") or tx.get("to_address") or tx.get("recipient")
        json.dump({"address": addr, "deploy_tx": h}, open(CONTRACT_FILE, "w"), indent=1)
    fa = (tx.get("data") or {}).get("fee_accounting") or {}
    print(kind, i, rec["status"], rec["result_name"], rec["rounds"], "spent", fa.get("primary_fee_spent"), flush=True)
    C.append_run(rec)
    return rec


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("type")
    ap.add_argument("n", type=int)
    ap.add_argument("--fee-mode", default=None)
    ap.add_argument("--budget-scale", type=float, default=1.0)
    ap.add_argument("--tag", default="main")
    a = ap.parse_args()
    mode = a.fee_mode or ("sdk_default" if a.type == "deploy" else "targeted")
    c, acct = C.client("feeacc_" + a.type)
    for i in range(a.n):
        try:
            one(c, acct, a.type, i, mode, a.budget_scale, a.tag)
        except Exception as e:
            print(a.type, i, "ERROR", str(e)[:300], flush=True)
            C.append_run({"type": a.type, "i": i, "tag": a.tag, "fee_mode": mode, "fatal": str(e)[:500]})


if __name__ == "__main__":
    main()
