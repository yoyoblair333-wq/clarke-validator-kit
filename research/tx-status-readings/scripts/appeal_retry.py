"""Second try of the appeal arm (T6/A1 in PREREG.md section 5), within the same request budget.

The first try missed the 30 s appeal window: the tracker thread first saw T6 as ACCEPTED 31 s after
Studio recorded it, because live SDK reads for other transactions were running in the same polling
loop (README deviation D3). This try polls only the new transaction, every second, and appeals as
soon as it is seen decided. Uses the counting forwarder and the logs of live_studionet.py.

    /tmp/glsrc_venv/bin/python -I scripts/appeal_retry.py
"""
import json
import os
import sys
import threading
import time
from http.server import ThreadingHTTPServer

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import live_studionet as L  # noqa: E402


def main():
    if os.path.exists(L.RPCLOG):
        L.count["n"] = sum(1 for _ in open(L.RPCLOG))
    srv = ThreadingHTTPServer(("127.0.0.1", L.PORT), L.Fwd)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    from genlayer_py import create_account, create_client
    from genlayer_py.chains import studionet
    from web3 import Web3

    run = L.load()
    S = run["steps"]
    key = L.load_key()
    client = create_client(chain=studionet, endpoint=L.LOCAL, account=create_account(key))
    B = Web3.to_checksum_address(S["D2"]["address"])
    tr = L.Tracker(run)
    if "T7" not in S:
        fees = client.estimate_transaction_fees({"leaderTimeunitsAllocation": 100, "validatorTimeunitsAllocation": 200,
                                                 "rotations": [0, 0], "appealRounds": 1})
        h = client.write_contract(address=B, function_name="agree", args=[], fees=fees)
        h = h if isinstance(h, str) else "0x" + bytes(h).hex()
        S["T7"] = {"tx": h, "sent_at": L.now(), "note": "retry of T6 (appeal arm)"}
        L.save(run)
    h = S["T7"]["tx"]
    L.event(kind="sent", label="T7", hash=h)
    tr.add(h, "T7", sdk=False)
    rec = S.get("A2") or {}
    if not rec:
        t0 = time.time()
        st = None
        while time.time() - t0 < 600:
            so = L.rpc("gen_getTransactionStatus", [{"txId": h}], timeout=20)
            if so.get("status") != st:
                st = so.get("status")
                tr.tx[h]["last"] = st
                if st in L.DECIDED + L.END:
                    rec["decided_seen_as"], rec["decided_seen_at"] = st, L.now()
                    break
                tr.snapshot(h, st, so.get("statusCode"))
            time.sleep(1)
        if rec.get("decided_seen_as") in L.DECIDED:
            try:
                a = client.appeal_transaction(transaction_id=h, value=20000, expected_decision_id=1)
                rec.update({"submitted_at": L.now(), "value": 20000, "decision_id": 1,
                            "value_source": "fixed value above the quotes seen in research/gas-simulator-scenarios (Studio refunds surplus)",
                            "returned": a if isinstance(a, str) else "0x" + bytes(a).hex()})
            except Exception as e:
                rec.update({"error": str(e)[:300], "at": L.now()})
        S["A2"] = rec
        L.save(run)
        # record the decided snapshot after the appeal was sent (the appeal is time-critical)
        tr.tx[h]["last"] = None
    tr.start()
    t0 = time.time()
    while time.time() - t0 < 1500 and tr.tx[h]["last"] not in L.END:
        time.sleep(2)
    tr.stop = True
    run["requests_after_appeal_retry"] = L.count["n"]
    L.save(run)
    print("A2:", json.dumps(rec)[:300], "final:", tr.tx[h]["last"], "requests:", L.count["n"], flush=True)


if __name__ == "__main__":
    main()
