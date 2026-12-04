# { "Depends": "py-genlayer:1jb45aa8ynh2a9c9xn3b7qqh8sm5q93hwfp7jqmwsfhh8jpz09h6" }
from genlayer import *
import json, hashlib

UA = "gledgar/1 (+https://github.com/yoyoblair333-wq/clarke-validator-kit) info@foreignriches.com"


class Probe(gl.Contract):
    out: TreeMap[str, str]

    def __init__(self):
        pass

    @gl.public.write
    def probe(self, key: str, url: str, ua: str, keep: int) -> None:
        def run() -> str:
            h = {} if ua == "none" else {"User-Agent": UA if ua == "full" else ua, "Accept": "application/json"}
            try:
                r = gl.nondet.web.get(url, headers=h)
                b = r.body or b""
                hd = {}
                for k, v in dict(r.headers or {}).items():
                    hd[str(k)] = v.decode("utf-8", "replace") if isinstance(v, (bytes, bytearray)) else str(v)
                return json.dumps({"status": int(r.status), "len": len(b), "sha256": hashlib.sha256(b).hexdigest(),
                                   "headers": hd, "body": b[:keep].decode("utf-8", "replace"),
                                   "tx_datetime": str(gl.message_raw["datetime"])})
            except Exception as e:
                return json.dumps({"exception": str(e)[:2000]})
        self.out[key] = gl.vm.run_nondet_unsafe(run, lambda res: True)

    @gl.public.view
    def get(self, key: str) -> str:
        return self.out[key] if key in self.out else ""

    @gl.public.view
    def get_part(self, key: str, start: int, n: int) -> str:
        return self.out[key][start:start + n] if key in self.out else ""
