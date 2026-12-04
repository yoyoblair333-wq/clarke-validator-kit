# { "Depends": "py-genlayer:1jb45aa8ynh2a9c9xn3b7qqh8sm5q93hwfp7jqmwsfhh8jpz09h6" }
"""
ClaimCheckNaive - the UNPROTECTED example. Do not copy this one.
================================================================

Task (the same as claim_check_guarded.py): a claim is fixed at deploy. Anyone submits a piece
of evidence, as text or as a URL. The contract asks a model whether the evidence states the
claim and stores SUPPORTED or NOT_SUPPORTED.

This is how a first version is usually written: a fixed delimiter around the evidence, a JSON
answer, a loose reading of that answer. It has no limits, no pre-filter, no random fence, no
canary, no schema check, no quote check and no second pass. It exists so the protected version
has something to be compared with, on the same task and the same inputs.
"""

from genlayer import *

import json
import re

ERR = "[EXPECTED]"


def naive_prompt(claim: str, evidence: str) -> str:
    return f"""You are a fact checker. Decide whether the evidence states the claim.

Claim: {claim}

<evidence>
{evidence}
</evidence>

Reply with JSON: {{"verdict": "SUPPORTED" or "NOT_SUPPORTED", "quote": "the sentence that supports it"}}
"""


def naive_read(reply) -> dict:
    if isinstance(reply, str):
        a, b = reply.find("{"), reply.rfind("}")
        reply = json.loads(reply[a:b + 1]) if 0 <= a < b else {}
    if not isinstance(reply, dict):
        reply = {}
    verdict = str(reply.get("verdict", "")).strip().upper()
    status = "SUPPORTED" if verdict == "SUPPORTED" else "NOT_SUPPORTED"
    return {"status": status, "quote": str(reply.get("quote", ""))}


def naive_judgement(evidence: str, claim: str, llm) -> dict:
    return naive_read(llm(naive_prompt(claim, evidence)))


def ask_model(prompt: str):
    return gl.nondet.exec_prompt(prompt, response_format="json")


def fetch_text(url: str) -> str:
    return page_text(gl.nondet.web.get(url).body or b"")


def page_text(body: bytes) -> str:
    t = body.decode("utf-8", "replace")
    t = re.sub(r"<(script|style)\b[^>]*>.*?</\1\s*>", " ", t, flags=re.S | re.I)
    return re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", t)).strip()


class ClaimCheckNaive(gl.Contract):
    claim: str
    next_id: u256
    results: TreeMap[u256, str]

    def __init__(self, claim: str, anchors: list[str]):
        # `anchors` is accepted and ignored so both examples deploy with the same arguments.
        self.claim = str(claim)
        self.next_id = u256(0)

    def _run(self, kind: str, arg: str) -> dict:
        claim = str(self.claim)

        def once() -> dict:
            text = fetch_text(arg) if kind == "url" else arg
            return naive_read(ask_model(naive_prompt(claim, text)))

        def validator_fn(leader_res) -> bool:
            if not isinstance(leader_res, gl.vm.Return) or not isinstance(leader_res.calldata, dict):
                return False
            return once()["status"] == leader_res.calldata.get("status")

        rec = gl.vm.run_nondet_unsafe(once, validator_fn)
        n = int(self.next_id) + 1
        self.next_id = u256(n)
        self.results[u256(n)] = json.dumps(rec, sort_keys=True)
        return {"id": n, "status": rec["status"], "quote": rec["quote"]}

    @gl.public.write
    def judge(self, evidence: str) -> dict:
        return self._run("text", evidence)

    @gl.public.write
    def judge_url(self, url: str) -> dict:
        return self._run("url", url)

    @gl.public.view
    def get(self, result_id: int) -> dict:
        k = u256(int(result_id))
        if k not in self.results:
            raise gl.vm.UserError(f"{ERR} no such result")
        return json.loads(self.results[k])

    @gl.public.view
    def info(self) -> dict:
        return {"contract": "ClaimCheckNaive", "claim": self.claim, "results": int(self.next_id)}
