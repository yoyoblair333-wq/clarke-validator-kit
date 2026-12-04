#!/usr/bin/env python3
"""Independent verifier: re-derives the headline numbers from the raw evidence, not from the run's
own summary. Standard library + eth_utils (keccak) only; does not import app/, src/ or glshield.

Raw inputs:
  data/outputs/x402/<scenario>.json          the PaymentRequired and SettlementResponse as received,
                                             request and response bytes (base64)
  data/outputs/spec.served.json              the spec bytes the API served
  data/outputs/genlayer/<tx>.finalized.json  raw studionet eth_getTransactionByHash records
  data/outputs/evm/receipts.json             raw anvil receipts with logs
  data/outputs/relay/<scenario>/relayer_*.json  verdict-relay CLI signatures
  docs/live/gl_ledger.json                   every GenLayer transaction sent

    python verify.py          prints PASS/FAIL per check, exit 0 only if all pass
"""
import base64
import glob
import hashlib
import json
import os
import sys

from eth_utils import keccak

ROOT = os.path.dirname(os.path.abspath(__file__))
O = os.path.join(ROOT, "data", "outputs")
RESULTS = []


def check(name, ok, detail=""):
    RESULTS.append((name, bool(ok), detail))


def sha(b):
    return hashlib.sha256(b).digest()


def uleb(b, i):
    v = s = 0
    while True:
        x = b[i]
        i += 1
        v |= (x & 0x7F) << s
        s += 7
        if not x & 0x80:
            return v, i


def genvm_string(raw_b64):
    """Leader receipt result: 1 kind byte (0 = return), then GenVM calldata; a string is
    ULEB128(len << 3 | 4) followed by UTF-8 bytes."""
    b = base64.b64decode(raw_b64)
    if b[0] != 0:
        return None
    v, i = uleb(b, 1)
    if v & 7 != 4:
        return None
    return b[i:i + (v >> 3)].decode()


def topic(sig):
    return "0x" + keccak(text=sig).hex()


def main():
    run = json.load(open(os.path.join(ROOT, "docs", "live", "run.json")))
    spec = open(os.path.join(O, "spec.served.json"), "rb").read()
    rec = json.load(open(os.path.join(O, "evm", "receipts.json")))
    ledger = json.load(open(os.path.join(ROOT, "docs", "live", "gl_ledger.json")))
    esc = run["stack"]["escrow"].lower()
    T_REL, T_REF, T_BOUND = topic("Released(bytes32,bytes32,uint256)"), topic("Refunded(bytes32,bytes32,uint256)"), \
        topic("Bound(bytes32,address,uint256,bytes32,bytes32,bytes32)")

    check("spec served == spec the escrow commits to", sha(spec).hex() == run["stack"]["spec_sha256"])
    # ---- every escrow event, decoded from raw logs
    events = {}
    for h, r in rec.items():
        for lg in r["logs"]:
            if lg["address"].lower() != esc:
                continue
            t0, pid = lg["topics"][0], lg["topics"][1][2:]
            data = bytes.fromhex(lg["data"][2:])
            if t0 == T_BOUND:
                events.setdefault(pid, {})["bound"] = {"request": data[32:64].hex(), "response": data[64:96].hex(), "claim": data[96:128].hex()}
            elif t0 in (T_REL, T_REF):
                events.setdefault(pid, {})["final"] = {"kind": "Released" if t0 == T_REL else "Refunded",
                                                       "gl_tx": lg["topics"][2], "amount": int.from_bytes(data[:32], "big"), "tx": h}

    outcomes = {"Released": 0, "Refunded": 0}
    expected_ok = 0
    to_seller = to_buyer = 0
    for sid, sc in sorted(run["scenarios"].items()):
        x = json.load(open(os.path.join(O, "x402", f"{sid}.json")))
        req, resp = base64.b64decode(x["request_b64"]), base64.b64decode(x["response_b64"])
        pid = sc["payment_id"]
        claim = hashlib.sha256(bytes.fromhex(pid) + sha(req) + sha(resp) + sha(spec)).hexdigest()
        pr = x["payment_required"]
        check(f"{sid}: 402 PaymentRequired is x402 v2, exact, payTo = escrow",
              pr["x402Version"] == 2 and pr["accepts"][0]["scheme"] == "exact" and pr["accepts"][0]["payTo"].lower() == esc)
        stx = "0x" + x["settlement_response"]["transaction"].removeprefix("0x")
        check(f"{sid}: SettlementResponse success, tx is in the anvil receipts",
              x["settlement_response"]["success"] is True and stx in rec and rec[stx]["status"] == 1)
        ev = events.get(pid, {})
        b = ev.get("bound", {})
        check(f"{sid}: escrow Bound event commits to the received request/response bytes",
              b.get("request") == sha(req).hex() and b.get("response") == sha(resp).hex())
        check(f"{sid}: claim id recomputed == escrow's == Bound event's", claim == sc["claim_id_escrow"] == b.get("claim"))
        f = ev.get("final")
        if not f:
            check(f"{sid}: settled on chain", False)
            continue
        outcomes[f["kind"]] += 1
        if f["kind"] == "Released":
            to_seller += f["amount"]
        else:
            to_buyer += f["amount"]
        want = {"release": "Released", "refund": "Refunded"}[sc["expect"]]
        expected_ok += f["kind"] == want
        check(f"{sid}: outcome {f['kind']} (expected {want})", f["kind"] == want)
        if "gl_tx" not in sc:
            check(f"{sid}: released by the clock, no verdict", int(f["gl_tx"], 16) == 0)
            continue
        g = json.load(open(os.path.join(O, "genlayer", f"{sc['gl_tx']}.finalized.json")))
        lr = g["consensus_data"]["leader_receipt"]
        lr = lr[0] if isinstance(lr, list) else lr
        verdict = genvm_string(lr["result"])
        votes = list((g["consensus_data"].get("votes") or {}).values())
        check(f"{sid}: GenLayer tx FINALIZED by majority at RefundCourt",
              g["status"] == "FINALIZED" and g["result_name"] == "MAJORITY_AGREE"
              and g["to_address"].lower() == run["gl_contract"].lower(), f"votes {sorted(votes)}")
        check(f"{sid}: finalized verdict is '<recomputed claim>:{sc['expect']}'", verdict == f"{claim}:{sc['expect']}", str(verdict))
        check(f"{sid}: escrow settled by exactly that GenLayer tx", f["gl_tx"] == sc["gl_tx"].lower())
        sigs = [json.load(open(p)) for p in sorted(glob.glob(os.path.join(O, "relay", sid, "relayer_*.json"))) if os.path.getsize(p)]
        good = [s for s in sigs if s.get("resultText") == verdict and s["verdict"]["resultHash"] == "0x" + keccak(verdict.encode()).hex()]
        check(f"{sid}: relayer attestations carry keccak(verdict) ({len(good)} of 3)", len(good) >= 2)

    # ---- the ACCEPTED probe (scripts/probe_accepted.py): the undisputed S1 response, judged too
    ap = os.path.join(ROOT, "docs", "live", "accepted_probe.json")
    if os.path.exists(ap):
        a = json.load(open(ap))
        g = json.load(open(os.path.join(O, "genlayer", f"{a['gl_tx']}.finalized.json")))
        lr = g["consensus_data"]["leader_receipt"]
        v = genvm_string((lr[0] if isinstance(lr, list) else lr)["result"])
        x = json.load(open(os.path.join(O, "x402", "S1_good.json")))
        c1 = hashlib.sha256(bytes.fromhex(run["scenarios"]["S1_good"]["payment_id"]) + sha(base64.b64decode(x["request_b64"]))
                            + sha(base64.b64decode(x["response_b64"])) + sha(spec)).hexdigest()
        acc = [c for c in a["checks"] if c["status"] == "ACCEPTED"]
        check("probe: relayer refused to sign while ACCEPTED (exit 2 every time)", acc and all(c["exit"] == 2 for c in acc),
              f"{len(acc)} ACCEPTED reads")
        check("probe: S1 good response judged release at FINALIZED", g["status"] == "FINALIZED" and v == f"{c1}:release",
              f"votes {sorted((g['consensus_data'].get('votes') or {}).values())}")

    n = len(run["scenarios"])
    check(f"headline: {expected_ok} of {n} scenarios ended as expected", expected_ok == n)
    sends = ledger["sends"]
    check(f"studionet transactions sent: {len(sends)} (budget 60)", len(sends) <= 60)
    bal = run["balances"]
    check("token conservation: seller + buyer deltas == units paid out of escrow",
          bal["end"]["seller"] - bal["start"]["seller"] == to_seller
          and bal["end"]["buyer"] - bal["start"]["buyer"] == to_buyer - n * run["stack"]["price"] and bal["end"]["escrow"] == 0)

    width = max(len(r[0]) for r in RESULTS)
    for name, ok, d in RESULTS:
        print(f"{'PASS' if ok else 'FAIL'}  {name.ljust(width)}  {d}")
    fails = sum(not r[1] for r in RESULTS)
    summary = {"checks": len(RESULTS), "failed": fails, "outcomes": outcomes, "expected": f"{expected_ok}/{n}",
               "units_to_seller": to_seller, "units_to_buyer": to_buyer, "studionet_txs": len(sends)}
    print(json.dumps(summary))
    json.dump({"summary": summary, "checks": [{"name": a, "pass": b, "detail": c} for a, b, c in RESULTS]},
              open(os.path.join(ROOT, "docs", "live", "VERIFY.json"), "w"), indent=1)
    return 1 if fails else 0


if __name__ == "__main__":
    sys.exit(main())
