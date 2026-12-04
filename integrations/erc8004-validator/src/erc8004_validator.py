# { "Depends": "py-genlayer:1jb45aa8ynh2a9c9xn3b7qqh8sm5q93hwfp7jqmwsfhh8jpz09h6" }
"""
ERC8004Validator - GenLayer as a Validation Registry provider for ERC-8004 Trustless Agents
==========================================================================================

ERC-8004 (Draft) lets an agent ask a validator to check its work: the agent's owner calls
validationRequest(validatorAddress, agentId, requestURI, requestHash) on an EVM Validation
Registry, where requestHash is keccak256 of the request payload behind requestURI; the validator
later calls validationResponse(requestHash, response 0..100, responseURI, responseHash, tag).
This contract is the judging engine behind such a validator address:

    validate(request_json, request_hash)   anyone: checks keccak256(request_json bytes) == request_hash,
                                           parses the request strictly, runs the code checks, and (if
                                           they pass) has validators label the deliverable against a
                                           canonical rubric (cmpguard scan + glshield fence, labels
                                           compared in code). Code turns labels into the 0..100 score
                                           and stores the evidence record; responseHash = keccak256 of
                                           its canonical bytes. Returns the ERC-8004 response payload
                                           as a JSON string.
    get_response(request_hash)             view: {requestHash, response, responseURI, responseHash, tag, ...}
    get_evidence(request_hash)             view: the canonical evidence JSON (the bytes responseHash commits to)
    rubrics(), info()                      views

A relayer (relayer/relay.py) turns a FINALIZED response into validationResponse calldata.
SDK target: GenVM v0.2.16 Python SDK. Caller errors start with [EXPECTED].
"""

from genlayer import *

import json

# @@GLSHIELD@@

# @@CMPGUARD@@

# @@ERCVAL@@


def ev_fail(msg: str):
    raise gl.vm.UserError("[EXPECTED] " + msg)


class ERC8004Validator(gl.Contract):
    records: TreeMap[str, str]        # requestHash -> json {"response": payload, "evidence": canonical text}
    order: DynArray[str]              # requestHashes in the order they were first answered
    network: str

    def __init__(self, network: str):
        if not isinstance(network, str) or not 1 <= len(network) <= 32 or not network.replace("-", "").isalnum():
            ev_fail("network must be a short name such as studionet")
        self.network = network

    @gl.public.write
    def validate(self, request_json: str, request_hash: str) -> str:
        try:
            rh = ev_hex32(request_hash)
        except EvError as e:
            ev_fail("bad request_hash: " + e.code)
        if not isinstance(request_json, str):
            ev_fail("request_json must be text")
        if "0x" + ev_keccak(request_json.encode("utf-8")).hex() != rh:
            ev_fail("request_hash is not keccak256 of the request bytes")
        if rh in self.records and json.loads(self.records[rh])["response"]["response"] is not None:
            ev_fail("already validated: " + rh)
        try:
            req = ev_parse_request(request_json)
        except EvError as e:
            ev_fail("bad request: " + e.code)
        prep = ev_prepare(req)
        judged = None
        if prep["code_ok"]:
            def run() -> dict:
                return ev_judge(prep)

            def validator(leader_res) -> bool:
                if not isinstance(leader_res, gl.vm.Return):
                    return False
                return ev_agree(leader_res.calldata, run(), prep)

            judged = gl.vm.run_nondet_unsafe(run, validator)
        scored = ev_score(prep, judged)
        evidence = ev_canon(ev_evidence(req, rh, prep, judged, scored))
        payload = {
            "requestHash": rh,
            "agentId": str(req["agentId"]),
            "validatorAddress": req["validatorAddress"].lower(),
            "response": scored["response"],
            "responseURI": ev_response_uri(self.network, gl.message.contract_address.as_hex, rh),
            "responseHash": "0x" + ev_keccak(evidence.encode("utf-8")).hex(),
            "tag": ev_tag(prep["type"]),
            "verdict": scored["verdict"],
        }
        if rh not in self.records:
            self.order.append(rh)
        self.records[rh] = json.dumps({"response": payload, "evidence": evidence}, sort_keys=True)
        return json.dumps({"response": payload, "evidence": evidence}, sort_keys=True)

    @gl.public.view
    def get_response(self, request_hash: str) -> dict:
        rh = ev_hex32(request_hash)
        if rh not in self.records:
            ev_fail("unknown request_hash")
        return json.loads(self.records[rh])["response"]

    @gl.public.view
    def get_evidence(self, request_hash: str) -> str:
        rh = ev_hex32(request_hash)
        if rh not in self.records:
            ev_fail("unknown request_hash")
        return json.loads(self.records[rh])["evidence"]

    @gl.public.view
    def rubrics(self) -> str:
        return ev_canon({t: {"rubric": EV_RUBRICS[t], "hash": ev_rubric_hash(t)} for t in EV_TYPES})

    @gl.public.view
    def info(self) -> dict:
        return {"network": self.network, "answered": len(self.order), "ercval": EV_VERSION,
                "glshield": GLS_VERSION, "cmpguard": CG_VERSION, "request_schema": EV_REQ_SCHEMA,
                "evidence_schema": EV_EVID_SCHEMA, "pass_at": EV_PASS_AT}
