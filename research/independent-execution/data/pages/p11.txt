"""pytest plugin: profile LLM and web calls made by a contract's own direct-mode test suite.

Load with:  BENCH_OUT=out.json python -m pytest -p bench_plugin <tests>
Wraps genlayer-test's mock handlers, so every prompt the contract builds and every
page it fetches is counted (chars, approx tokens = chars/4), plus wall time per test.
"""
import json, os, time
import pytest
from gltest.direct import wasi_mock

_rec = {"tests": {}}
_cur = {"name": None, "t0": 0}

def _bucket():
    return _rec["tests"].setdefault(_cur["name"] or "_setup", {"prompts": [], "web": 0, "render": 0, "seconds": 0})

_orig_llm, _orig_web, _orig_render = wasi_mock._handle_llm_request, wasi_mock._handle_web_request, wasi_mock._handle_web_render

def _llm(vm, data):
    _bucket()["prompts"].append(len(data.get("prompt", "") or ""))
    return _orig_llm(vm, data)

def _web(vm, data):
    _bucket()["web"] += 1
    return _orig_web(vm, data)

def _render(vm, data):
    _bucket()["render"] += 1
    return _orig_render(vm, data)

wasi_mock._handle_llm_request, wasi_mock._handle_web_request, wasi_mock._handle_web_render = _llm, _web, _render

@pytest.hookimpl(hookwrapper=True)
def pytest_runtest_call(item):
    _cur["name"] = item.nodeid
    t0 = time.perf_counter()
    outcome = yield
    _bucket()["seconds"] = round(time.perf_counter() - t0, 4)
    _bucket()["passed"] = outcome.excinfo is None

def pytest_sessionfinish(session):
    out = os.environ.get("BENCH_OUT")
    if out:
        with open(out, "w") as f:
            json.dump(_rec, f)
