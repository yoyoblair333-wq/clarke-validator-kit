# { "Depends": "py-genlayer:1jb45aa8ynh2a9c9xn3b7qqh8sm5q93hwfp7jqmwsfhh8jpz09h6" }
"""
SourceProbe - checks, from inside GenVM on studionet, whether a candidate news / status / feed
source is reachable WITHOUT an API key, and captures what GenVM actually received so that
glnews's parsers can be tested offline on the real bytes.

    capture(label, specs_json)   the leader fetches up to 6 URLs once with a plain GET and returns,
                                 per URL: HTTP status, body size, sha256 prefix, a fetch error if
                                 any, and the body itself (first 1.5 MB) as base64(zlib(body)).
                                 Validators accept the leader's capture without refetching, so
                                 every source is hit once per probe transaction.

Nothing is stored except a one-line summary per URL. Research contract; it holds no value.
"""
from genlayer import *

import base64
import hashlib
import json
import zlib

MAX_SPECS = 6
CAP = 1_500_000


def grab(url: str) -> dict:
    out = {"u": url}
    try:
        r = gl.nondet.web.request(url, method="GET", body=None, headers={})
        body = bytes(r.body or b"")
        out["st"] = int(r.status)
        out["n"] = len(body)
        out["sha"] = hashlib.sha256(body).hexdigest()[:16]
        hs = {str(k).lower(): v for k, v in (r.headers or {}).items()}
        ct = hs.get("content-type", "")
        out["ct"] = (ct.decode("latin-1") if isinstance(ct, (bytes, bytearray)) else str(ct))[:60]
        out["z"] = base64.b64encode(zlib.compress(body[:CAP], 9)).decode("ascii")
    except Exception as e:
        out["err"] = str(e)[:300]
    return out


class SourceProbe(gl.Contract):
    seen: DynArray[str]

    def __init__(self):
        pass

    @gl.public.write
    def capture(self, label: str, specs_json: str) -> str:
        urls = json.loads(specs_json)
        if not isinstance(urls, list) or not 0 < len(urls) <= MAX_SPECS:
            raise gl.vm.UserError("[EXPECTED] 1 to 6 URLs")

        def leader() -> str:
            return json.dumps([grab(str(u)) for u in urls], sort_keys=True)

        def validator(res) -> bool:
            return isinstance(res, gl.vm.Return)

        got = json.loads(gl.vm.run_nondet_unsafe(leader, validator))
        for g in got:
            self.seen.append(json.dumps({"label": label, "u": g.get("u"), "st": g.get("st"), "n": g.get("n"),
                                         "sha": g.get("sha"), "err": g.get("err")}, sort_keys=True))
        return json.dumps(got, sort_keys=True)

    @gl.public.view
    def get_seen(self) -> list[str]:
        return list(self.seen)
