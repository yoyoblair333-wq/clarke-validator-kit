# { "Depends": "py-genlayer:1jb45aa8ynh2a9c9xn3b7qqh8sm5q93hwfp7jqmwsfhh8jpz09h6" }
"""PDF feasibility probe for glrwa. For each URL it records what GenVM's gl.nondet.web.get returned
(status, size, SHA-256, content type, PDF header), whether zlib is importable inside GenVM, how many
FlateDecode / ToUnicode / image / encryption markers the file has, and how many of its streams inflate.
It also keeps the raw bytes (base64) so the file can be inspected offline. Capture tool only: the
validator function accepts anything."""
from genlayer import *
import json, hashlib, base64, re

UA = "glrwa/1 clarke-validator-kit info@foreignriches.com"


class PdfProbe(gl.Contract):
    out: TreeMap[str, str]

    def __init__(self):
        pass

    @gl.public.write
    def probe_pdf(self, keys_json: str, urls_json: str, keep: int) -> None:
        keys, urls = json.loads(keys_json), json.loads(urls_json)

        def run() -> str:
            res = {}
            try:
                import zlib
                zl = True
            except Exception:
                zl = False
            for k, url in zip(keys, urls):
                try:
                    r = gl.nondet.web.get(url, headers={"User-Agent": UA, "Accept": "application/pdf"})
                    b = r.body or b""
                    ct = ""
                    for hk, hv in dict(r.headers or {}).items():
                        if str(hk).lower() == "content-type":
                            ct = hv.decode("utf-8", "replace") if isinstance(hv, (bytes, bytearray)) else str(hv)
                    inflated, failed = 0, 0
                    if zl:
                        for m in re.finditer(rb"stream\r?\n", b):
                            end = b.find(b"endstream", m.end())
                            if end < 0:
                                continue
                            try:
                                zlib.decompress(b[m.end():end])
                                inflated += 1
                            except Exception:
                                failed += 1
                    res[k] = {"url": url, "status": int(r.status), "len": len(b), "content_type": ct,
                              "sha256": hashlib.sha256(b).hexdigest(), "header": b[:8].decode("latin-1"),
                              "zlib_in_genvm": zl, "flate": b.count(b"/FlateDecode"),
                              "tounicode": b.count(b"/ToUnicode"), "images": b.count(b"/Subtype/Image") + b.count(b"/Subtype /Image"),
                              "encrypt": b.count(b"/Encrypt"), "streams_inflated": inflated, "streams_failed": failed,
                              "b64": base64.b64encode(b[:keep]).decode(), "tx_datetime": str(gl.message_raw["datetime"])}
                except Exception as e:
                    res[k] = {"url": url, "exception": str(e)[:2000]}
            return json.dumps(res)
        got = json.loads(gl.vm.run_nondet_unsafe(run, lambda res: True))
        for k, v in got.items():
            self.out[k] = json.dumps(v)

    @gl.public.view
    def get_part(self, key: str, start: int, n: int) -> str:
        return self.out[key][start:start + n] if key in self.out else ""
