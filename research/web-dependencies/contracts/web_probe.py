# { "Depends": "py-genlayer:1jb45aa8ynh2a9c9xn3b7qqh8sm5q93hwfp7jqmwsfhh8jpz09h6" }
"""
WebProbe - measures, from inside GenVM, how the web endpoints that Intelligent Contracts read behave.

    observe(label, specs_json)      the leader fetches up to 12 endpoints once and the receipt keeps,
                                    per endpoint: HTTP status, body size, four fingerprints of the body,
                                    CDN/server headers and bot-wall markers. Validators accept the
                                    leader's observation without fetching (no extra traffic).
    agree(label, spec_json, level)  one endpoint; the leader and every validator fetch it themselves
                                    and vote on whether their fingerprints at `level` are equal. The
                                    votes are the measurement.

A spec is {"u": url, "m": "GET" | "POST" | "RENDER", "b": optional request body}.
Fingerprints (first 16 hex chars of sha256):
    raw    the bytes as received
    canon  JSON parsed and re-serialised with sorted keys; other text with whitespace collapsed
    mask   canon with every run of digits replaced by "0" (timestamps, prices, counters)
Only fingerprints are stored, never content. Research contract for the clarke-validator-kit
web-dependencies study; it holds no value.
"""
from genlayer import *

import hashlib
import json
import re

MAX_SPECS = 12
LEVELS = ("status", "raw", "canon", "mask")
VALUE_HEADERS = ("server", "via", "x-cache", "x-served-by", "cf-cache-status", "cf-mitigated", "age",
                 "cache-control", "content-type", "x-ratelimit-limit", "x-ratelimit-remaining", "retry-after",
                 "x-amz-cf-pop", "x-cdn", "x-powered-by")
PRESENCE_HEADERS = ("cf-ray", "x-amz-cf-id", "x-vercel-id", "x-github-request-id", "x-fastly-request-id",
                    "akamai-grn", "x-akamai-transformed", "x-nf-request-id", "fly-request-id", "x-goog-generation",
                    "x-guploader-uploadid", "x-datadome", "x-azure-ref", "x-ms-request-id", "x-amz-request-id",
                    "x-amz-id-2", "set-cookie", "etag", "last-modified", "x-timer", "strict-transport-security")
BOT_MARKERS = ("just a moment", "cf-chl", "attention required", "captcha", "access denied", "are you a robot",
               "enable javascript", "too many requests", "rate limit", "request blocked", "datadome", "perimeterx",
               "unusual traffic", "verify you are human", "sign in to")


def _h(b: bytes) -> str:
    return hashlib.sha256(b).hexdigest()[:16]


def fingerprint(body: bytes) -> dict:
    text = body.decode("utf-8", "replace")
    try:
        canon = json.dumps(json.loads(text), sort_keys=True, separators=(",", ":"), ensure_ascii=False)
        fmt = "json"
    except Exception:
        canon = " ".join(text.split())
        fmt = "html" if text.lstrip()[:1] == "<" else "text"
    low = text[:40000].lower()
    return {"n": len(body), "fmt": fmt, "raw": _h(body), "canon": _h(canon.encode("utf-8")),
            "mask": _h(re.sub(r"\d+", "0", canon).encode("utf-8")),
            "bot": [m for m in BOT_MARKERS if m in low]}


def probe_one(spec: dict) -> dict:
    url = str(spec.get("u", ""))
    method = str(spec.get("m", "GET")).upper()
    out = {"m": method}
    try:
        if method == "RENDER":
            text = gl.nondet.web.render(url, mode="text")
            out.update(fingerprint(str(text).encode("utf-8")))
            out["st"] = 200
        else:
            body = spec.get("b")
            headers = {"Content-Type": "application/json"} if body else {}
            r = gl.nondet.web.request(url, method=method, body=body, headers=headers)
            out["st"] = int(r.status)
            out.update(fingerprint(r.body or b""))
            hs = {str(k).lower(): v for k, v in (r.headers or {}).items()}
            out["hv"] = {k: (hs[k].decode("latin-1") if isinstance(hs[k], (bytes, bytearray)) else str(hs[k]))[:80]
                         for k in VALUE_HEADERS if k in hs}
            out["hp"] = [k for k in PRESENCE_HEADERS if k in hs]
    except Exception as e:
        out["err"] = str(e)[:300]
        m = re.search(r"'status': (\d{3})", out["err"])
        out["st"] = int(m.group(1)) if m else None
    return out


def signature(o: dict, level: str) -> str:
    """What one fetch is compared on. A fetch error compares as its status (or 'error')."""
    if o.get("err"):
        return "error:" + str(o.get("st"))
    if level == "status":
        return str(o.get("st"))
    return str(o.get("st")) + ":" + str(o.get(level))


class WebProbe(gl.Contract):
    runs: DynArray[str]
    agrees: DynArray[str]

    def __init__(self):
        pass

    @gl.public.write
    def observe(self, label: str, specs_json: str) -> None:
        specs = json.loads(specs_json)
        if not isinstance(specs, list) or not 0 < len(specs) <= MAX_SPECS:
            raise gl.vm.UserError("[EXPECTED] 1 to 12 specs")

        def leader() -> str:
            return json.dumps([probe_one(s) for s in specs], sort_keys=True)

        def validator(res) -> bool:
            return isinstance(res, gl.vm.Return)      # the leader's view is the measurement; no refetch

        obs = gl.vm.run_nondet_unsafe(leader, validator)
        self.runs.append(json.dumps({"label": label, "obs": json.loads(obs)}, sort_keys=True))

    @gl.public.write
    def agree(self, label: str, spec_json: str, level: str) -> None:
        if level not in LEVELS:
            raise gl.vm.UserError("[EXPECTED] level must be status, raw, canon or mask")
        spec = json.loads(spec_json)

        def leader() -> str:
            return signature(probe_one(spec), level)

        def validator(res) -> bool:
            if not isinstance(res, gl.vm.Return):
                return False
            return signature(probe_one(spec), level) == res.calldata

        sig = gl.vm.run_nondet_unsafe(leader, validator)
        self.agrees.append(json.dumps({"label": label, "level": level, "sig": sig}, sort_keys=True))

    @gl.public.view
    def get_runs(self) -> list[str]:
        return list(self.runs)

    @gl.public.view
    def get_agrees(self) -> list[str]:
        return list(self.agrees)
