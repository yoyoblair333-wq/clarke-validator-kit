# { "Depends": "py-genlayer:1jb45aa8ynh2a9c9xn3b7qqh8sm5q93hwfp7jqmwsfhh8jpz09h6" }
"""
RenderRulesProbe - records what gl.nondet.web.render hands a contract, one rule at a time.

    probe(rule, specs_json)   the leader renders up to 6 specs once and the receipt and storage keep,
                              per spec: whether it returned or raised, the length and sha256 of what came
                              back, the full text when it is at most 6,000 characters (head and tail
                              otherwise), PNG width and height for screenshots, and the exception text.
                              Validators accept the leader's record without rendering (the record is the
                              measurement, and only one browser visit is made per spec).

A spec is {"u": url, "m": "text" | "html" | "screenshot", "w": optional wait_after_loaded string}.
Research contract for the clarke-validator-kit web-render-rules study; it holds no value.
"""
from genlayer import *

import hashlib
import json

MAX_SPECS = 6
FULL_TEXT_MAX = 6000
EDGE = 300
ERR_MAX = 3000


def summarise_text(text: str) -> dict:
    b = text.encode("utf-8")
    out = {"kind": "text", "chars": len(text), "bytes": len(b), "sha256": hashlib.sha256(b).hexdigest()}
    if len(text) <= FULL_TEXT_MAX:
        out["text"] = text
    else:
        out["head"] = text[:EDGE]
        out["tail"] = text[-EDGE:]
    return out


def summarise_png(raw: bytes) -> dict:
    out = {"kind": "image", "bytes": len(raw), "sha256": hashlib.sha256(raw).hexdigest()}
    if raw[:8] == b"\x89PNG\r\n\x1a\n" and len(raw) >= 24:
        out["png_w"] = int.from_bytes(raw[16:20], "big")
        out["png_h"] = int.from_bytes(raw[20:24], "big")
    return out


def render_one(spec: dict) -> dict:
    url = str(spec.get("u", ""))
    mode = str(spec.get("m", "text"))
    wait = spec.get("w")
    out = {"u": url, "m": mode, "w": wait}
    try:
        if wait:
            v = gl.nondet.web.render(url, mode=mode, wait_after_loaded=str(wait))
        else:
            v = gl.nondet.web.render(url, mode=mode)
        if mode == "screenshot":
            out.update(summarise_png(bytes(v.raw)))
        else:
            out.update(summarise_text(str(v)))
        out["ok"] = True
    except Exception as e:
        out["ok"] = False
        out["etype"] = type(e).__name__
        out["err"] = str(e)[:ERR_MAX]
    return out


class RenderRulesProbe(gl.Contract):
    runs: DynArray[str]

    def __init__(self):
        pass

    @gl.public.write
    def probe(self, rule: str, specs_json: str) -> None:
        specs = json.loads(specs_json)
        if not isinstance(specs, list) or not 0 < len(specs) <= MAX_SPECS:
            raise gl.vm.UserError("[EXPECTED] 1 to 6 specs")

        def leader() -> str:
            return json.dumps([render_one(s) for s in specs], sort_keys=True)

        def validator(res) -> bool:
            return isinstance(res, gl.vm.Return)

        obs = gl.vm.run_nondet_unsafe(leader, validator)
        self.runs.append(json.dumps({"rule": rule, "obs": json.loads(obs)}, sort_keys=True))

    @gl.public.view
    def get_runs(self) -> list[str]:
        return list(self.runs)

    @gl.public.view
    def count(self) -> int:
        return len(self.runs)
