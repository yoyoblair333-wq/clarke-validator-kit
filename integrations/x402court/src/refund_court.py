# { "Depends": "py-genlayer:1jb45aa8ynh2a9c9xn3b7qqh8sm5q93hwfp7jqmwsfhh8jpz09h6" }
"""
RefundCourt - "does this paid API response meet the seller's published spec?"
=============================================================================

An x402 buyer paid an API into X402RefundEscrow and disputed the response. Either party files the
case here with the exact bytes: the request, the response and the published spec. The contract
hashes them into the same claim id the escrow computes, so a verdict about any other bytes cannot
settle the escrow.

Judging follows the spec and the kit's rule "the model labels, code decides":
  1. code checks (courtlib): JSON shape, required fields, types, word and item limits, and an
     exact word count of the request. Any failure -> refund, and no model is asked;
  2. model checks: only the questions the spec marks "model", asked through glshield (sanitised,
     fenced, strict PASS/FAIL output, validators agree on the same labels and input digest);
  3. cl_decide: any FAIL -> refund, all PASS -> release, no usable model answer -> unclear (which
     moves no money and may be filed again).

Returns "<claim id>:release" | "<claim id>:refund" | "<claim id>:unclear". Verdict Relay carries
the FINALIZED value to the EVM escrow. glshield.py and courtlib.py are pasted in by build.py.
"""
from genlayer import *

# @@GLSHIELD@@

# @@COURTLIB@@

MAX_NOTE = 500


class RefundCourt(gl.Contract):
    verdicts: TreeMap[str, str]
    details: TreeMap[str, str]
    cases: u256

    def __init__(self):
        self.cases = u256(0)

    @gl.public.write
    def judge(self, payment_id: str, request: bytes, response: bytes, spec: bytes, filer_note: str) -> str:
        for name, b in (("request", request), ("response", response), ("spec", spec)):
            if not isinstance(b, (bytes, bytearray)) or len(b) > CL_MAX_BYTES:
                raise gl.vm.UserError("[EXPECTED] " + name + " must be bytes of at most 8000")
        if not isinstance(filer_note, str) or len(filer_note) > MAX_NOTE:
            raise gl.vm.UserError("[EXPECTED] filer_note must be at most 500 characters")
        request, response, spec = bytes(request), bytes(response), bytes(spec)
        try:
            claim = cl_claim_id(payment_id, request, response, spec)
        except ValueError:
            raise gl.vm.UserError("[EXPECTED] payment_id must be 64 lowercase hex characters")
        prev = self.verdicts.get(claim, "")
        if prev and not prev.endswith(":unclear"):
            raise gl.vm.UserError("[EXPECTED] claim already judged")

        gls = None
        code = []
        judge_removed = 0
        try:
            s = cl_parse_spec(spec)
        except ValueError:
            s = None
        if s is None:
            decision, reasons = "refund", ["SPEC_INVALID"]
        else:
            code = cl_code_checks(s, request, response)
            schema = cl_model_schema(s)
            if not code:
                if schema:
                    data, judge_removed = cl_model_data(s, request, response)
                    gls = gls_run(cl_model_task(s), data, schema)
                else:
                    gls = {"status": "OK", "answer": {}, "digest": "", "removed": 0, "flags": []}
            decision, reasons = cl_decide(code, gls, s["response"].get("instructions_in_response", "redact"), judge_removed)

        verdict = claim + ":" + decision
        self.verdicts[claim] = verdict
        self.details[claim] = json.dumps({
            "claim": claim, "payment_id": payment_id, "decision": decision, "reasons": reasons,
            "code_failures": code, "glshield": gls, "judge_address_removed": judge_removed,
            "sha256": {"request": cl_sha256(request).hex(), "response": cl_sha256(response).hex(), "spec": cl_sha256(spec).hex()},
            "filer_note": filer_note,
        }, sort_keys=True)
        self.cases += u256(1)
        return verdict

    @gl.public.view
    def get_verdict(self, claim: str) -> str:
        return self.verdicts.get(claim, "")

    @gl.public.view
    def get_details(self, claim: str) -> str:
        return self.details.get(claim, "")

    @gl.public.view
    def info(self) -> dict:
        return {"contract": "RefundCourt", "courtlib": CL_VERSION, "glshield": GLS_VERSION, "cases": int(self.cases)}
