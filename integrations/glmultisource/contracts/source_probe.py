# { "Depends": "py-genlayer:1jb45aa8ynh2a9c9xn3b7qqh8sm5q93hwfp7jqmwsfhh8jpz09h6" }
"""
SourceProbe - which evidence channels can studionet's validators reach? (glmultisource, step 0)

    probe(urls_json, heads_json)
        The leader fetches each https URL once with gl.nondet.web.get and returns, per URL, the HTTP
        status (or GenVM's error class), the body size, the content type, the sha256 of the raw body
        and the first `head` characters of the body. Validators accept any well-formed result of the
        right length: a probe reports what one node saw, it is not a verdict.

Research contract for integrations/glmultisource. It holds no value.
"""
import hashlib
import json
import re

from genlayer import *

MAX_URLS = 14
MAX_HEAD = 24000


def probe_fetch(url: str) -> dict:
    try:
        r = gl.nondet.web.get(url)
        hs = {str(k).lower(): v for k, v in (r.headers or {}).items()}
        ct = hs.get("content-type", b"")
        ct = ct.decode("latin-1") if isinstance(ct, (bytes, bytearray)) else str(ct)
        body = bytes(r.body or b"")
        return {"code": int(r.status), "ctype": ct[:80], "body": body}
    except Exception as e:
        m = re.search(r"'status': (\d{3})", str(e))
        code = int(m.group(1)) if m else "ERR:" + re.sub(r"[^A-Za-z_]", "", str(e).split(" ")[0])[:40]
        return {"code": code, "ctype": "", "body": b""}


class SourceProbe(gl.Contract):
    count: u256

    def __init__(self):
        self.count = u256(0)

    @gl.public.write
    def probe(self, urls_json: str, heads_json: str) -> list:
        urls = json.loads(urls_json)
        heads = json.loads(heads_json)
        if not isinstance(urls, list) or not 1 <= len(urls) <= MAX_URLS or len(heads) != len(urls):
            raise gl.vm.UserError("[EXPECTED] 1-14 urls with one head length each")
        for u in urls:
            if not isinstance(u, str) or not u.startswith("https://") or len(u) > 4000:
                raise gl.vm.UserError("[EXPECTED] https urls only")

        def leader() -> list:
            out = []
            for u, h in zip(urls, heads):
                f = probe_fetch(u)
                b = f["body"]
                out.append({"url": u, "code": f["code"], "ctype": f["ctype"], "size": len(b),
                            "sha256": hashlib.sha256(b).hexdigest(),
                            "head": b[:max(0, min(int(h), MAX_HEAD))].decode("utf-8", "replace")})
            return out

        def validator(res) -> bool:
            if not isinstance(res, gl.vm.Return):
                return False
            v = res.calldata
            return isinstance(v, list) and len(v) == len(urls) and all(
                isinstance(x, dict) and x.get("url") == u for x, u in zip(v, urls))

        res = gl.vm.run_nondet_unsafe(leader, validator)
        self.count = u256(int(self.count) + 1)
        return res
