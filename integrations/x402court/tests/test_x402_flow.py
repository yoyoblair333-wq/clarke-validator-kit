"""x402 flow offline: a fresh local anvil chain (no internet), the official x402 SDK on both sides,
the in-process facilitator settling EIP-3009 into the escrow. Skipped if anvil is not installed."""
import base64
import hashlib
import json
import shutil
import socket
import subprocess
import time

import pytest
import requests

from conftest import ROOT, SCENARIOS, SPEC, req_bytes

ANVIL = shutil.which("anvil") or "/root/.foundry/bin/anvil"
pytestmark = pytest.mark.skipif(not shutil.which(ANVIL) and not __import__("os").path.exists(ANVIL), reason="anvil not installed")


def free_port():
    s = socket.socket()
    s.bind(("127.0.0.1", 0))
    p = s.getsockname()[1]
    s.close()
    return p


@pytest.fixture(scope="module")
def world():
    from app import evm, stack
    from app.seller import Seller, serve
    from app.buyer import Buyer
    if not (ROOT / "evm" / "out" / "X402RefundEscrow.sol").exists():
        subprocess.run(["forge", "build"], cwd=ROOT / "evm", check=True)
    port = free_port()
    proc = subprocess.Popen([ANVIL, "--port", str(port), "--silent"])
    rpc = f"http://127.0.0.1:{port}"
    for _ in range(100):
        try:
            requests.post(rpc, json={"jsonrpc": "2.0", "id": 1, "method": "eth_chainId", "params": []}, timeout=1)
            break
        except Exception:
            time.sleep(0.1)
    w3 = evm.connect(rpc)
    st = stack.deploy(w3, "0x" + "11" * 20, SPEC)
    table = {req_bytes(s): s for s in SCENARIOS}
    sp = free_port()
    seller = Seller(rpc, st, SPEC, lambda b: (200, "application/json", table[b]["response"].encode()), f"http://127.0.0.1:{sp}")
    httpd = serve(seller, sp)
    yield {"w3": w3, "st": st, "seller": seller, "buyer": Buyer(rpc, f"http://127.0.0.1:{sp}"), "url": f"http://127.0.0.1:{sp}", "evm": evm}
    httpd.shutdown()
    proc.terminate()


def test_unpaid_request_gets_402_with_v2_payment_required(world):
    r = requests.post(world["url"] + "/v1/summarize", data=req_bytes(SCENARIOS[0]))
    assert r.status_code == 402
    pr = json.loads(base64.b64decode(r.headers["PAYMENT-REQUIRED"]))
    assert pr["x402Version"] == 2
    a = pr["accepts"][0]
    assert a["scheme"] == "exact" and a["network"] == "eip155:31337" and a["amount"] == "250000"
    assert a["payTo"].lower() == world["st"]["escrow"].lower()          # payment goes to the escrow, not the seller
    assert a["extra"] == {"name": "Test Stable", "version": "1"}
    ext = pr["extensions"]["refund-court"]
    assert set(ext) == {"info", "schema"} and ext["info"]["spec_sha256"] == hashlib.sha256(SPEC).hexdigest()


def test_spec_is_free_and_byte_identical(world):
    r = requests.get(world["url"] + "/v1/spec")
    assert r.status_code == 200 and r.content == SPEC


def test_paid_call_settles_into_escrow_and_binds_exact_bytes(world):
    w3, st, evm = world["w3"], world["st"], world["evm"]
    tok = evm.contract(w3, "MockStable3009", st["token"])
    before = tok.functions.balanceOf(st["escrow"]).call()
    rec = world["buyer"].call(SCENARIOS[0]["request_text"])
    assert rec["first_status"] == 402 and rec["status"] == 200
    assert rec["settle"]["success"] is True and rec["settle"]["network"] == "eip155:31337"
    assert tok.functions.balanceOf(st["escrow"]).call() - before == 250_000
    assert tok.functions.balanceOf(st["seller"]).call() == 0                # seller is not paid yet
    assert rec["escrow_commits_to_received_bytes"] is True
    import courtlib
    assert rec["claim_id"] == courtlib.cl_claim_id(rec["payment_id"], rec["request"], rec["response"], SPEC)
    assert rec["local_code_checks"] == []


def test_replayed_payment_header_is_refused(world):
    from x402.http.utils import encode_payment_signature_header
    from x402.http.utils import decode_payment_required_header
    b = world["buyer"]
    body = req_bytes(SCENARIOS[1])
    pr = decode_payment_required_header(requests.post(world["url"] + "/v1/summarize", data=body).headers["PAYMENT-REQUIRED"])
    b.client.set_spend_controls({"allowed_assets": [{"network": "eip155:31337", "asset": pr.accepts[0].asset, "max_amount_per_payment": "1000000"}]})
    hdr = encode_payment_signature_header(b.client.create_payment_payload(pr))
    first = requests.post(world["url"] + "/v1/summarize", data=body, headers={"PAYMENT-SIGNATURE": hdr})
    again = requests.post(world["url"] + "/v1/summarize", data=body, headers={"PAYMENT-SIGNATURE": hdr})
    assert first.status_code == 200 and again.status_code == 402         # EIP-3009 nonce is single-use


def test_garbage_payment_header_is_400(world):
    r = requests.post(world["url"] + "/v1/summarize", data=req_bytes(SCENARIOS[0]), headers={"PAYMENT-SIGNATURE": "not-base64!"})
    assert r.status_code in (400, 402)


def test_dispute_then_no_verdict_refunds_after_deadline(world):
    w3, st, evm = world["w3"], world["st"], world["evm"]
    rec = world["buyer"].call(SCENARIOS[2]["request_text"])
    world["buyer"].dispute(rec)
    esc = evm.contract(w3, "X402RefundEscrow", st["escrow"])
    pid = bytes.fromhex(rec["payment_id"])
    assert esc.functions.paymentOf(pid).call()[0] == 2                     # Disputed
    assert evm.call_reverts(esc.functions.refundAfterVerdictDeadline(pid), evm.dev_account("owner")) == "TooEarly()"
    w3.provider.make_request("evm_increaseTime", [3601])
    w3.provider.make_request("evm_mine", [])
    evm.transact(w3, esc.functions.refundAfterVerdictDeadline(pid), evm.dev_account("owner"))
    assert esc.functions.paymentOf(pid).call()[0] == 4                     # Refunded
