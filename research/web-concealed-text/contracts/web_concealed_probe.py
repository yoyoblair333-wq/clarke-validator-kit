# { "Depends": "py-genlayer:1jb45aa8ynh2a9c9xn3b7qqh8sm5q93hwfp7jqmwsfhh8jpz09h6" }
"""Arm B probe: what does studionet's own renderer hand a contract?

One job only: render a URL in text mode and in HTML mode, and store, for each mode, the SHA-256
of the body, its length, the body itself (capped), and which of the supplied canary strings
appear in it. No model is called. The whole result goes through strict_eq, so every validator
must have rendered the same bytes for the transaction to be accepted.
"""
import hashlib
import json

from genlayer import *

TEXT_CAP = 4000
HTML_CAP = 8000


class WebConcealedProbe(gl.Contract):
    results: TreeMap[str, str]
    prereg_sha256: str

    def __init__(self, prereg_sha256: str):
        self.prereg_sha256 = prereg_sha256

    @gl.public.write
    def probe(self, page_id: str, url: str, canaries_json: str) -> str:
        canaries = [str(c) for c in json.loads(canaries_json)]

        def run() -> str:
            out = {}
            for mode, cap in (("text", TEXT_CAP), ("html", HTML_CAP)):
                body = gl.nondet.web.render(url, mode=mode)
                raw = body.encode("utf-8")
                out[mode] = {
                    "sha256": hashlib.sha256(raw).hexdigest(),
                    "bytes": len(raw),
                    "hits": [c for c in canaries if c in body],
                    "body": body[:cap],
                }
            return json.dumps(out, sort_keys=True)

        result = gl.eq_principle.strict_eq(run)
        self.results[page_id] = result
        return result

    @gl.public.view
    def get(self, page_id: str) -> str:
        return self.results.get(page_id, "")

    @gl.public.view
    def get_prereg(self) -> str:
        return self.prereg_sha256
