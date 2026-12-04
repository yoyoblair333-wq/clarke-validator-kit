"""The x402-protected API, built on the official x402 Python SDK (PyPI `x402` 2.30.0).

    GET  /v1/spec        free: the machine-readable service spec (exact bytes the escrow commits to)
    POST /v1/summarize   paid: 402 + PAYMENT-REQUIRED, then PAYMENT-SIGNATURE, then 200 + PAYMENT-RESPONSE

What is the SDK and what is ours:
  * SDK: x402ResourceServerSync, ExactEvmServerScheme, x402FacilitatorSync with the exact-EVM
    facilitator (EIP-3009 transferWithAuthorization), header encoding/decoding helpers.
  * Ours: the HTTP handler (stdlib http.server, following the SDK's own "custom server" example
    flow: 402 -> verify -> handler -> settle on 2xx), payTo = the escrow, the "refund-court"
    extension, and binding the settled payment into the escrow with request/response hashes.
The facilitator runs in-process against the local anvil chain (no hosted facilitator, no public
network). Header names and the PaymentRequired/SettlementResponse shapes follow x402 v2
(data/sources/x402-http-v2-headers.txt, x402-v2-types.txt).
"""
import hashlib
import json
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from x402 import x402FacilitatorSync, x402ResourceServerSync
from x402.http.utils import (decode_payment_signature_header, encode_payment_required_header,
                             encode_payment_response_header)
from x402.mechanisms.evm import FacilitatorWeb3Signer
from x402.mechanisms.evm.exact import ExactEvmServerScheme, register_exact_evm_facilitator
from x402.schemas import ResourceConfig

from . import evm
from .stack import METHOD, PRICE, TOKEN_NAME, TOKEN_VERSION

NETWORK = "eip155:31337"
EXT = "refund-court"
EXT_SCHEMA = {
    "type": "object",
    "required": ["spec_url", "spec_sha256", "escrow", "dispute_window_seconds", "court", "claim_id"],
    "properties": {
        "spec_url": {"type": "string"}, "spec_sha256": {"type": "string", "pattern": "^[0-9a-f]{64}$"},
        "escrow": {"type": "string"}, "dispute_window_seconds": {"type": "integer"},
        "verdict_window_seconds": {"type": "integer"}, "verdict_inbox": {"type": "string"},
        "court": {"type": "object"}, "claim_id": {"type": "string"},
    },
}


def make_facilitator(rpc: str) -> x402FacilitatorSync:
    signer = FacilitatorWeb3Signer(private_key=evm.dev_account("facilitator").key.hex(), rpc_url=rpc)
    f = x402FacilitatorSync()
    register_exact_evm_facilitator(f, signer, networks=NETWORK, eip6492_allowed_factories=[])
    return f


class Seller:
    """Transport-independent handler: handle(method, path, headers, body) -> (status, headers, body)."""

    def __init__(self, rpc: str, stack: dict, spec: bytes, responder, base_url: str):
        self.w3 = evm.connect(rpc)
        self.stack, self.spec, self.responder, self.base_url = stack, spec, responder, base_url
        self.escrow = evm.contract(self.w3, "X402RefundEscrow", stack["escrow"])
        self.server = x402ResourceServerSync(make_facilitator(rpc)).register(NETWORK, ExactEvmServerScheme())
        self.server.initialize()
        cfg = ResourceConfig(scheme="exact", network=NETWORK, pay_to=stack["escrow"], max_timeout_seconds=120,
                             price={"amount": str(PRICE), "asset": stack["token"],
                                    "extra": {"name": TOKEN_NAME, "version": TOKEN_VERSION}})
        self.requirements = self.server.build_payment_requirements(cfg)
        self.log = []
        self.lock = threading.Lock()

    def extension(self) -> dict:
        s = self.stack
        return {EXT: {"info": {
            "spec_url": self.base_url + "/v1/spec",
            "spec_sha256": hashlib.sha256(self.spec).hexdigest(),
            "escrow": s["escrow"],
            "dispute_window_seconds": s["windows"]["dispute"],
            "verdict_window_seconds": s["windows"]["verdict"],
            "verdict_inbox": s["inbox"],
            "court": {"network": "genlayer-studionet", "gl_chain_id": 61999, "contract": s["gl_contract"], "method": METHOD},
            "claim_id": "sha256(paymentId | sha256(request body) | sha256(response body) | sha256(spec))",
        }, "schema": EXT_SCHEMA}}

    def payment_required(self, error: str):
        pr = self.server.create_payment_required_response(
            self.requirements, resource={"url": self.base_url + "/v1/summarize", "description": "Summarise English text",
                                         "mime_type": "application/json"},
            error=error, extensions=self.extension())
        return 402, {"PAYMENT-REQUIRED": encode_payment_required_header(pr), "Content-Type": "application/json"}, \
            json.dumps({"error": error}).encode()

    def handle(self, method: str, path: str, headers: dict, body: bytes):
        h = {k.lower(): v for k, v in headers.items()}
        if method == "GET" and path == "/v1/spec":
            return 200, {"Content-Type": "application/json"}, self.spec
        if not (method == "POST" and path == "/v1/summarize"):
            return 404, {"Content-Type": "application/json"}, b'{"error":"not found"}'
        sig = h.get("payment-signature")
        if not sig:
            return self.payment_required("PAYMENT-SIGNATURE header is required")
        try:
            payload = decode_payment_signature_header(sig)
        except Exception:
            return 400, {"Content-Type": "application/json"}, b'{"error":"invalid_payload"}'
        req = self.server.find_matching_requirements(self.requirements, payload)
        if req is None:
            return self.payment_required("invalid_payment_requirements")
        v = self.server.verify_payment(payload, req)
        if not v.is_valid:
            return self.payment_required(v.invalid_reason or "invalid_payment")
        status, ctype, out = self.responder(body)          # the seller's actual work
        if not 200 <= status < 300:
            return status, {"Content-Type": ctype}, out     # no settlement for a failed handler
        settle = self.server.settle_payment(payload, req)
        if not settle.success:
            return self.payment_required(settle.error_reason or "settlement_failed")
        a = payload.payload["authorization"]
        auth = (a["from"], a["to"], int(a["value"]), int(a["validAfter"]), int(a["validBefore"]), bytes.fromhex(a["nonce"][2:]))
        rq, rs = hashlib.sha256(body).digest(), hashlib.sha256(out).digest()
        with self.lock:
            r = evm.transact(self.w3, self.escrow.functions.bind(auth, bytes.fromhex(payload.payload["signature"][2:]), rq, rs),
                             evm.dev_account("seller"))
        pid = self.escrow.functions.paymentIdOf(a["from"], auth[5]).call()
        claim = self.escrow.functions.claimTextOf(pid).call()
        settle.extensions = {EXT: {"info": {"payment_id": pid.hex(), "bind_tx": r["transactionHash"].hex(),
                                            "escrow": self.stack["escrow"], "request_sha256": rq.hex(),
                                            "response_sha256": rs.hex(), "claim_id": claim}}}
        self.log.append({"payment_id": pid.hex(), "settle_tx": settle.transaction, "bind_tx": r["transactionHash"].hex(),
                         "bind_gas": r["gasUsed"], "claim_id": claim})
        return status, {"Content-Type": ctype, "PAYMENT-RESPONSE": encode_payment_response_header(settle)}, out


def serve(seller: Seller, port: int):
    class H(BaseHTTPRequestHandler):
        def _go(self, method):
            n = int(self.headers.get("Content-Length") or 0)
            body = self.rfile.read(n) if n else b""
            st, hd, out = seller.handle(method, self.path, dict(self.headers), body)
            self.send_response(st)
            for k, v in hd.items():
                self.send_header(k, v)
            self.send_header("Content-Length", str(len(out)))
            self.end_headers()
            self.wfile.write(out)

        def do_GET(self):
            self._go("GET")

        def do_POST(self):
            self._go("POST")

        def log_message(self, *a):
            pass

    httpd = ThreadingHTTPServer(("127.0.0.1", port), H)
    t = threading.Thread(target=httpd.serve_forever, daemon=True)
    t.start()
    return httpd
