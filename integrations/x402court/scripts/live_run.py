#!/usr/bin/env python3
"""End-to-end live run: x402 payments on a local anvil chain -> disputes -> RefundCourt verdicts on
GenLayer studionet -> Verdict Relay (its unchanged CLI, three relayers, 2 of 3) -> escrow settles.

    ANVIL_RPC=http://127.0.0.1:8548 GL_CONTRACT=0x... python scripts/live_run.py

Run by scripts/demo.sh. Python: a venv with the official `x402` 2.30.0 package (see README).
GenLayer writes go through scripts/glside.py under /tmp/glv/bin/python (genlayer-py 0.19.x).
Writes docs/live/run.json and raw evidence under data/outputs/.
"""
import base64
import hashlib
import json
import os
import pathlib
import subprocess
import sys
import tempfile
import time

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "src"))
import courtlib  # noqa: E402
from app import evm, stack  # noqa: E402
from app.buyer import Buyer  # noqa: E402
from app.seller import Seller, serve  # noqa: E402

RPC = os.environ.get("ANVIL_RPC", "http://127.0.0.1:8548")
GLC = os.environ["GL_CONTRACT"]
GLPY = os.environ.get("GL_PYTHON", "/tmp/glv/bin/python")
RELAYER = ROOT.parent / "verdict-relay" / "relayer"
OUT = ROOT / "data" / "outputs"
RUN = ROOT / "docs" / "live" / "run.json"
PORT = int(os.environ.get("SELLER_PORT", "8612"))
SPEC = (ROOT / "data" / "fixtures" / "summarize.spec.v1.json").read_bytes()
SCEN = json.loads((ROOT / "data" / "fixtures" / "scenarios.json").read_text())["scenarios"]

run = {"started": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), "network": "studionet (61999)",
       "evm": "anvil local (31337)", "gl_contract": GLC, "events": [], "scenarios": {}}
receipts = {}


def save():
    RUN.parent.mkdir(parents=True, exist_ok=True)
    RUN.write_text(json.dumps(run, indent=1, default=str) + "\n")


def log(ev, **kw):
    e = {"at": time.strftime("%H:%M:%SZ", time.gmtime()), "event": ev, **kw}
    run["events"].append(e)
    print(json.dumps(e, default=str)[:300], flush=True)
    save()


def keep(r, label):
    """Save the raw EVM receipt (with logs) for verify.py."""
    h = r["transactionHash"].hex()
    h = h if h.startswith("0x") else "0x" + h
    receipts[h] = {"label": label, "status": r["status"], "gasUsed": r["gasUsed"], "blockNumber": r["blockNumber"],
                   "to": r["to"], "logs": [{"address": l["address"], "topics": ["0x" + t.hex().removeprefix("0x") for t in l["topics"]],
                                            "data": "0x" + bytes(l["data"]).hex()} for l in r["logs"]]}
    (OUT / "evm").mkdir(parents=True, exist_ok=True)
    (OUT / "evm" / "receipts.json").write_text(json.dumps(receipts, indent=1, sort_keys=True) + "\n")
    return h


def hx(h) -> str:
    h = h if isinstance(h, str) else h.hex()
    return h if h.startswith("0x") else "0x" + h


def gl(*args):
    p = subprocess.run([GLPY, str(ROOT / "scripts" / "glside.py"), *args], capture_output=True, text=True, timeout=3600)
    if p.returncode:
        raise RuntimeError(p.stderr[-800:])
    return json.loads(p.stdout.strip().splitlines()[-1])


def relayer(cmd, keyfile, *extra):
    env = dict(os.environ, GLKIT_KEYS=keyfile)
    p = subprocess.run(["node", "--import", str(ROOT / "scripts" / "ua-preload.mjs"), "src/cli.ts", cmd, *extra],
                       cwd=RELAYER, capture_output=True, text=True, timeout=900, env=env)
    return p.returncode, p.stdout, p.stderr


def main():
    w3 = evm.connect(RPC)
    st = stack.deploy(w3, GLC, SPEC)
    run["stack"] = st
    log("evm.deployed", escrow=st["escrow"], inbox=st["inbox"], token=st["token"])
    esc = evm.contract(w3, "X402RefundEscrow", st["escrow"])
    inbox = evm.contract(w3, "VerdictInbox", st["inbox"])
    tok = evm.contract(w3, "MockStable3009", st["token"])
    by_req = {json.dumps({"text": s["request_text"]}).encode(): s for s in SCEN}
    seller = Seller(RPC, st, SPEC, lambda body: (200, by_req[body]["content_type"], by_req[body]["response"].encode()),
                    f"http://127.0.0.1:{PORT}")
    httpd = serve(seller, PORT)
    buyer = Buyer(RPC, f"http://127.0.0.1:{PORT}")
    bal0 = {"buyer": tok.functions.balanceOf(st["buyer"]).call(), "seller": tok.functions.balanceOf(st["seller"]).call()}

    # ---------------------------------------------------------------- 1. x402 calls (all before any clock warp)
    recs = {}
    for s in SCEN:
        r = buyer.call(s["request_text"])
        recs[s["id"]] = r
        sl = seller.log[-1]
        keep(w3.eth.get_transaction_receipt(hx(r["settle_tx"])), f"{s['id']}:x402_settle")
        keep(w3.eth.get_transaction_receipt(hx(sl["bind_tx"])), f"{s['id']}:bind")
        cl = courtlib.cl_claim_id(r["payment_id"], r["request"], r["response"], r["spec"])
        sc = run["scenarios"][s["id"]] = {
            "title": s["title"], "expect": s["expect"], "payment_id": r["payment_id"],
            "first_status": r["first_status"], "paid_status": r["status"], "x402_settle_tx": r["settle_tx"],
            "bind_tx": hx(sl["bind_tx"]), "escrow_commits_to_received_bytes": r["escrow_commits_to_received_bytes"],
            "local_code_checks": r["local_code_checks"], "claim_id_escrow": r["claim_id"], "claim_id_python": cl,
            "claim_parity": cl == r["claim_id"],
            "sha256": {"request": hashlib.sha256(r["request"]).hexdigest(), "response": hashlib.sha256(r["response"]).hexdigest(),
                       "spec": hashlib.sha256(r["spec"]).hexdigest()},
        }
        (OUT / "x402").mkdir(parents=True, exist_ok=True)
        (OUT / "x402" / f"{s['id']}.json").write_text(json.dumps({
            "payment_required": r["payment_required"], "settlement_response": r["settle"],
            "request_b64": base64.b64encode(r["request"]).decode(), "response_b64": base64.b64encode(r["response"]).decode()},
            indent=1) + "\n")
        log("x402.paid", scenario=s["id"], status=r["status"], parity=sc["claim_parity"], code=r["local_code_checks"])
        if s["buyer"]["dispute"]:
            d = buyer.dispute(r)
            sc["dispute_tx"] = keep(w3.eth.get_transaction_receipt(hx(d["tx"])), f"{s['id']}:dispute")
            log("evm.disputed", scenario=s["id"])
    httpd.shutdown()
    (OUT / "spec.served.json").write_bytes(SPEC)

    # ---------------------------------------------------------------- 2. file the cases at RefundCourt
    for s in SCEN:
        if not s["buyer"]["dispute"]:
            continue
        r, sc = recs[s["id"]], run["scenarios"][s["id"]]
        with tempfile.NamedTemporaryFile("w", suffix=".json", delete=False) as f:
            json.dump({"payment_id": r["payment_id"], "request_hex": r["request"].hex(), "response_hex": r["response"].hex(),
                       "spec_hex": r["spec"].hex(), "note": s["buyer"]["note"]}, f)
        # Tag includes the payment id: a re-run with new payments files new claims, never resends old ones.
        out = gl("judge", f"judge:{s['id']}:{r['payment_id'][:16]}", GLC, f.name)
        os.unlink(f.name)
        sc["gl_tx"] = out["tx"]
        log("genlayer.filed", scenario=s["id"], tx=out["tx"], reused=out["reused"])

    # ---------------------------------------------------------------- 3. relay each verdict and settle
    owner = evm.dev_account("owner")
    keyfile = tempfile.NamedTemporaryFile("w", suffix=".json", delete=False)
    json.dump({r: evm.dev_account(r).key.hex() for r in ("relayer_1", "relayer_2", "relayer_3")} | {"submitter": owner.key.hex()}, keyfile)
    keyfile.close()
    os.chmod(keyfile.name, 0o600)
    common = ["--network", "studionet", "--contract", GLC, "--method", "judge"]
    try:
        disputed = [s for s in SCEN if s["buyer"]["dispute"]]
        for k, s in enumerate(disputed):
            sc = run["scenarios"][s["id"]]
            h = sc["gl_tx"]
            pid = bytes.fromhex(sc["payment_id"])
            w = gl("wait", h, "accepted")
            if w["status"] == "ACCEPTED":
                rc, o, e = relayer("check", keyfile.name, *common, "--tx", h)
                sc["relayer_check_while_accepted"] = {"exit": rc, "state": (json.loads(o) if o.strip() else {}).get("state"),
                                                      "reason": (json.loads(o) if o.strip() else {}).get("reason")}
                sc["settle_while_accepted"] = evm.call_reverts(esc.functions.settle(pid, bytes.fromhex(h[2:])), owner)
                log("probe.while_accepted", scenario=s["id"], relayer=sc["relayer_check_while_accepted"], settle=sc["settle_while_accepted"])
            w = gl("wait", h, "finalized")
            sc["gl_status_seen"] = w["seen"]
            sc["gl_result_name"] = w["result_name"]
            time.sleep(6)  # the relayer's own 5 s safety margin after finalizedAt
            sigdir = OUT / "relay" / s["id"]
            sigdir.mkdir(parents=True, exist_ok=True)
            sigs = []
            for i in (1, 2, 3):
                rc, o, e = relayer("sign", keyfile.name, *common, "--tx", h, "--inbox", st["inbox"], "--evm-chain-id", "31337",
                                   "--key-role", f"relayer_{i}")
                (sigdir / f"relayer_{i}.json").write_text(o)
                if rc == 0:
                    sigs.append(str(sigdir / f"relayer_{i}.json"))
                else:
                    log("relay.sign_refused", scenario=s["id"], relayer=i, out=o[-300:], err=e[-300:])
            if len(sigs) < 2:
                sc["outcome"] = "not relayed"
                continue
            att = json.loads(open(sigs[0]).read())
            sc["verdict"] = att["resultText"]
            sc["verdict_claim_matches_escrow"] = att["resultText"].split(":")[0] == sc["claim_id_escrow"]
            rc, o, e = relayer("submit", keyfile.name, "--inbox", st["inbox"], "--rpc", RPC, "--evm-chain-id", "31337",
                               "--key-role", "submitter", "--threshold", "2", "--relayers", ",".join(st["relayers"]), *sigs[:2])
            if rc:
                raise RuntimeError("submit failed: " + e[-400:])
            sub = json.loads(o)
            sc["inbox_submit_tx"] = keep(w3.eth.get_transaction_receipt(hx(sub["submitted"])), f"{s['id']}:inbox_submit")
            log("relay.recorded", scenario=s["id"], verdict=sc["verdict"], signers=len(sub["signers"]))
            # replay of the same attestation must be refused
            rc2, o2, e2 = relayer("submit", keyfile.name, "--inbox", st["inbox"], "--rpc", RPC, "--evm-chain-id", "31337",
                                  "--key-role", "submitter", "--threshold", "2", "--relayers", ",".join(st["relayers"]),
                                  *(sigs[1:3] if len(sigs) == 3 else sigs[:2]))
            sc["replay_refused"] = rc2 != 0
            sc["replay_error"] = (e2.strip().splitlines() or [""])[-1][:200]
            sc["settle_inside_delay"] = evm.call_reverts(esc.functions.settle(pid, bytes.fromhex(h[2:])), owner)
            # a verdict about another claim cannot settle a different payment
            others = [x for x in disputed[k + 1:]]
            if others:
                o_pid = bytes.fromhex(run["scenarios"][others[0]["id"]]["payment_id"])
                left = inbox.functions.secondsUntilFinal(bytes.fromhex(h[2:])).call()
                w3.provider.make_request("evm_increaseTime", [int(left)])
                w3.provider.make_request("evm_mine", [])
                sc["cross_settle_other_payment"] = evm.call_reverts(esc.functions.settle(o_pid, bytes.fromhex(h[2:])), owner)
            else:
                left = inbox.functions.secondsUntilFinal(bytes.fromhex(h[2:])).call()
                w3.provider.make_request("evm_increaseTime", [int(left)])
                w3.provider.make_request("evm_mine", [])
            b0 = {"buyer": tok.functions.balanceOf(st["buyer"]).call(), "seller": tok.functions.balanceOf(st["seller"]).call()}
            r = evm.transact(w3, esc.functions.settle(pid, bytes.fromhex(h[2:])), owner)
            sc["settle_tx"] = keep(r, f"{s['id']}:settle")
            b1 = {"buyer": tok.functions.balanceOf(st["buyer"]).call(), "seller": tok.functions.balanceOf(st["seller"]).call()}
            state = ["None", "Held", "Disputed", "Released", "Refunded", "Reclaimed"][esc.functions.paymentOf(pid).call()[0]]
            sc["outcome"] = state
            sc["delta_units"] = {k2: b1[k2] - b0[k2] for k2 in b1}
            gl("raw", h)
            log("evm.settled", scenario=s["id"], outcome=state, expect=s["expect"], delta=sc["delta_units"])
    finally:
        os.unlink(keyfile.name)

    # ---------------------------------------------------------------- 4. the undisputed payment
    for s in SCEN:
        if s["buyer"]["dispute"]:
            continue
        sc = run["scenarios"][s["id"]]
        pid = bytes.fromhex(sc["payment_id"])
        sc["release_inside_window"] = evm.call_reverts(esc.functions.release(pid), owner)
        dl = esc.functions.paymentOf(pid).call()[3]
        now = w3.eth.get_block("latest")["timestamp"]
        if dl > now:
            w3.provider.make_request("evm_increaseTime", [int(dl - now)])
            w3.provider.make_request("evm_mine", [])
        b0 = tok.functions.balanceOf(st["seller"]).call()
        r = evm.transact(w3, esc.functions.release(pid), owner)
        sc["release_tx"] = keep(r, f"{s['id']}:release")
        sc["outcome"] = "Released"
        sc["delta_units"] = {"buyer": 0, "seller": tok.functions.balanceOf(st["seller"]).call() - b0}
        log("evm.released_after_window", scenario=s["id"])

    bal1 = {"buyer": tok.functions.balanceOf(st["buyer"]).call(), "seller": tok.functions.balanceOf(st["seller"]).call(),
            "escrow": tok.functions.balanceOf(st["escrow"]).call()}
    run["balances"] = {"start": bal0, "end": bal1, "escrow_total_held_end": esc.functions.totalHeld().call()}
    run["finished"] = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
    save()
    print("done:", RUN)


if __name__ == "__main__":
    main()
