"""The buyer agent. Pays with the official x402 client (x402ClientSync + exact-EVM client scheme,
signing EIP-3009 with anvil's public buyer account), checks the advertised spec hash before paying,
runs the spec's code checks on what it received, confirms the escrow committed to the bytes it
actually got, and disputes on chain when told to."""
import hashlib
import json
import sys

import requests
from x402 import x402ClientSync
from x402.http.utils import (decode_payment_required_header, decode_payment_response_header,
                             encode_payment_signature_header)
from x402.mechanisms.evm import EthAccountSigner
from x402.mechanisms.evm.exact import register_exact_evm_client

from . import evm
from .seller import EXT

sys.path.insert(0, str(evm.ROOT / "src"))
import courtlib  # noqa: E402

UA = {"User-Agent": "x402court-buyer/0.1 (clarke-validator-kit test)"}


class Buyer:
    def __init__(self, rpc: str, base_url: str):
        self.w3 = evm.connect(rpc)
        self.acct = evm.dev_account("buyer")
        self.base = base_url
        self.client = x402ClientSync()
        register_exact_evm_client(self.client, EthAccountSigner(self.acct), networks="eip155:31337")

    def call(self, text: str) -> dict:
        body = json.dumps({"text": text}).encode()
        r1 = requests.post(self.base + "/v1/summarize", data=body, headers=UA | {"Content-Type": "application/json"}, timeout=30)
        rec = {"first_status": r1.status_code, "request": body}
        if r1.status_code != 402:
            raise RuntimeError(f"expected 402, got {r1.status_code}")
        pr = decode_payment_required_header(r1.headers["PAYMENT-REQUIRED"])
        ext = (pr.extensions or {})[EXT]["info"]
        spec = requests.get(ext["spec_url"], headers=UA, timeout=30).content
        if hashlib.sha256(spec).hexdigest() != ext["spec_sha256"]:
            raise RuntimeError("published spec does not match the advertised hash; not paying")
        esc = evm.contract(self.w3, "X402RefundEscrow", ext["escrow"])
        if esc.functions.specHash().call().hex() != ext["spec_sha256"] or pr.accepts[0].pay_to.lower() != ext["escrow"].lower():
            raise RuntimeError("escrow does not commit to the advertised spec; not paying")
        # The SDK's spend controls only allow its default assets; opt in to this one test token,
        # capped at 1 tUSD (1,000,000 atomic units) per request.
        self.client.set_spend_controls({"allowed_assets": [{"network": "eip155:31337", "asset": pr.accepts[0].asset,
                                                            "max_amount_per_payment": "1000000"}]})
        payload = self.client.create_payment_payload(pr)
        r2 = requests.post(self.base + "/v1/summarize", data=body, timeout=60,
                           headers=UA | {"Content-Type": "application/json", "PAYMENT-SIGNATURE": encode_payment_signature_header(payload)})
        settle = decode_payment_response_header(r2.headers["PAYMENT-RESPONSE"])
        info = settle.extensions[EXT]["info"]
        pid = bytes.fromhex(info["payment_id"])
        p = esc.functions.paymentOf(pid).call()
        got = r2.content
        rec.update({
            "payment_required": json.loads(pr.model_dump_json(by_alias=True, exclude_none=True)),
            "spec": spec, "response": got, "status": r2.status_code, "settle_tx": settle.transaction,
            "settle": json.loads(settle.model_dump_json(by_alias=True, exclude_none=True)),
            "payment_id": info["payment_id"], "claim_id": info["claim_id"], "escrow": esc,
            "escrow_commits_to_received_bytes": p[7] == hashlib.sha256(got).digest() and p[6] == hashlib.sha256(body).digest(),
            "local_code_checks": courtlib.cl_code_checks(courtlib.cl_parse_spec(spec), body, got),
        })
        return rec

    def dispute(self, rec: dict) -> dict:
        r = evm.transact(self.w3, rec["escrow"].functions.dispute(bytes.fromhex(rec["payment_id"])), self.acct)
        return {"tx": r["transactionHash"].hex(), "gas": r["gasUsed"]}
