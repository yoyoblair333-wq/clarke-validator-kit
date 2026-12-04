"""The probe contract's measurement functions, run against a stub of the GenVM web API (offline)."""
import json
import os
import sys
import types

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


class Resp:
    def __init__(self, status, body, headers=None):
        self.status, self.body, self.headers = status, body, headers or {}


@pytest.fixture()
def probe(monkeypatch):
    calls = []
    web = types.SimpleNamespace()

    def request(url, method="GET", body=None, headers=None):
        calls.append((url, method, body))
        return web.next

    def render(url, mode="text"):
        calls.append((url, "RENDER", None))
        if isinstance(web.next, Exception):
            raise web.next
        return web.next

    web.request, web.render = request, render
    gl = types.SimpleNamespace(nondet=types.SimpleNamespace(web=web), Contract=object,
                               public=types.SimpleNamespace(write=lambda f: f, view=lambda f: f),
                               vm=types.SimpleNamespace(UserError=Exception))
    mod = types.ModuleType("genlayer")
    mod.gl, mod.DynArray = gl, list
    mod.__all__ = ["gl", "DynArray"]
    monkeypatch.setitem(sys.modules, "genlayer", mod)
    ns = {}
    exec(compile(open(os.path.join(ROOT, "contracts", "web_probe.py")).read(), "web_probe.py", "exec"), ns)
    ns["_web"], ns["_calls"] = web, calls
    return ns


def test_fingerprint_levels(probe):
    fp = probe["fingerprint"]
    a = fp(b'{"b": 1, "a": {"t": 1700000000}}')
    b = fp(b'{"a":{"t":1700000099},"b":1}')
    assert a["fmt"] == "json" and a["raw"] != b["raw"] and a["canon"] != b["canon"]
    assert a["mask"] == b["mask"]                                    # only digits differ
    c, d = fp(b"<p>Hello   world</p>\n"), fp(b"<p>Hello world</p>")
    assert c["fmt"] == "html" and c["raw"] != d["raw"] and c["canon"] == d["canon"]
    assert fp(b"<title>Just a moment...</title>")["bot"] == ["just a moment"]


def test_probe_one_get_headers(probe):
    probe["_web"].next = Resp(200, b'{"x":1}', {"Server": b"cloudflare", "CF-RAY": b"abc", "Set-Cookie": b"s=1",
                                                "X-Unlisted": b"zzz"})
    o = probe["probe_one"]({"u": "https://a.example/x", "m": "GET"})
    assert o["st"] == 200 and o["n"] == 7 and o["hv"] == {"server": "cloudflare"}
    assert o["hp"] == ["cf-ray", "set-cookie"]                       # presence only, never the value
    assert "zzz" not in json.dumps(o)


def test_probe_one_post_body_and_render_error(probe):
    probe["_web"].next = Resp(200, b"{}")
    probe["probe_one"]({"u": "https://rpc.example/", "m": "POST", "b": '{"id":1}'})
    assert probe["_calls"][-1] == ("https://rpc.example/", "POST", '{"id":1}')
    probe["_web"].next = RuntimeError("{'causes': ['WEBPAGE_LOAD_FAILED'], 'ctx': {'status': 403}}")
    o = probe["probe_one"]({"u": "https://x.example/", "m": "RENDER"})
    assert o["st"] == 403 and "WEBPAGE_LOAD_FAILED" in o["err"]


def test_signature_levels(probe):
    sig = probe["signature"]
    o = {"st": 200, "raw": "r", "canon": "c", "mask": "m"}
    assert [sig(o, lv) for lv in ("status", "raw", "canon", "mask")] == ["200", "200:r", "200:c", "200:m"]
    assert sig({"st": 403, "err": "x"}, "raw") == "error:403"       # a consistent block compares equal
