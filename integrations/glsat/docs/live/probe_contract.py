# { "Depends": "py-genlayer:1jb45aa8ynh2a9c9xn3b7qqh8sm5q93hwfp7jqmwsfhh8jpz09h6" }
"""Probe used to check which Earth-observation and weather endpoints GenVM can reach, and to
capture their real answers for the tests. Each call fetches a list of URLs with
gl.nondet.web.get and stores status, size, SHA-256 and the body (up to `keep` bytes)."""
from genlayer import *
import json, hashlib

UA = "glsat/1"


class Probe(gl.Contract):
    out: TreeMap[str, str]

    def __init__(self):
        pass

    @gl.public.write
    def probe_many(self, keys_json: str, urls_json: str, keep: int) -> None:
        keys, urls = json.loads(keys_json), json.loads(urls_json)

        def run() -> str:
            res = {}
            for k, url in zip(keys, urls):
                try:
                    r = gl.nondet.web.get(url, headers={"User-Agent": UA, "Accept": "application/json"})
                    b = r.body or b""
                    res[k] = {"url": url, "status": int(r.status), "len": len(b),
                              "sha256": hashlib.sha256(b).hexdigest(),
                              "body": b[:keep].decode("utf-8", "replace"),
                              "tx_datetime": str(gl.message_raw["datetime"])}
                except Exception as e:
                    res[k] = {"url": url, "exception": str(e)[:2000]}
            return json.dumps(res)
        got = json.loads(gl.vm.run_nondet_unsafe(run, lambda res: True))
        for k, v in got.items():
            self.out[k] = json.dumps(v)

    @gl.public.view
    def get(self, key: str) -> str:
        return self.out[key] if key in self.out else ""

    @gl.public.view
    def get_part(self, key: str, start: int, n: int) -> str:
        return self.out[key][start:start + n] if key in self.out else ""
