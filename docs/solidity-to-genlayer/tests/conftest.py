"""Shared helpers for the Direct Mode suite.

Every test can call `observe(name, value)`; at the end of the session the outcome of
each test and everything it observed is written to data/direct_results.json, which
verify.py re-checks. Contracts are loaded from ../contracts by absolute path.
"""
import hashlib
import json
import os
import sys
import time

import pytest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
CONTRACTS = os.path.join(ROOT, "contracts")
OUT = os.environ.get("S2G_DIRECT_OUT", os.path.join(ROOT, "data", "direct_results.json"))

_RESULTS = {}
_OBS = {}


def contract(name):
    return os.path.join(CONTRACTS, name)


def _norm(v):
    """JSON-safe form that keeps the Python type visible."""
    if isinstance(v, bool) or v is None or isinstance(v, str):
        return v
    if isinstance(v, int):
        return {"$int": str(v)} if abs(v) >= 2 ** 53 else v
    if isinstance(v, float):
        return {"$float": repr(v)}
    if isinstance(v, bytes):
        return {"$bytes": v.hex()}
    if isinstance(v, (list, tuple)):
        return {"$" + type(v).__name__: [_norm(x) for x in v]}
    if isinstance(v, dict):
        return {"$dict": {str(k): _norm(x) for k, x in v.items()}}
    if type(v).__name__ == "Address":
        return {"$address": v.as_hex}
    return {"$repr": type(v).__name__ + ":" + repr(v)[:200]}


@pytest.fixture
def observe(request):
    def _observe(name, value):
        _OBS.setdefault(request.node.name, {})[name] = _norm(value)
        return value
    return _observe


def raised(fn, *args, **kwargs):
    """Call fn; return (exception type name, message) or (None, return value)."""
    try:
        return None, fn(*args, **kwargs)
    except BaseException as e:  # noqa: BLE001 - contract code may raise anything
        msg = getattr(e, "message", None)
        return type(e).__name__, (msg if isinstance(msg, str) else str(e))


def pytest_runtest_logreport(report):
    if report.when == "call" or (report.when == "setup" and report.outcome != "passed"):
        name = report.nodeid.split("::")[-1]
        _RESULTS[name] = {"outcome": report.outcome, "xfail": hasattr(report, "wasxfail"),
                          "duration_s": round(report.duration, 3)}


def pytest_sessionfinish(session, exitstatus):
    import gltest
    sdk = sys.modules.get("genlayer")
    sdk_dir = os.path.dirname(os.path.dirname(sdk.__file__)) if sdk else None
    files = {}
    if sdk_dir:
        for dp, _, fns in os.walk(sdk_dir):
            for fn in sorted(fns):
                if fn.endswith(".py"):
                    p = os.path.join(dp, fn)
                    files[os.path.relpath(p, sdk_dir)] = hashlib.sha256(open(p, "rb").read()).hexdigest()
    out = {
        "written_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "python": sys.version.split()[0],
        "gltest_version": getattr(gltest, "__version__", None) or _dist_version("genlayer-test"),
        "sdk_files_sha256": files,
        "tests": {k: dict(v, observed=_OBS.get(k, {})) for k, v in sorted(_RESULTS.items())},
    }
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    with open(OUT, "w") as f:
        json.dump(out, f, indent=1, sort_keys=True)
        f.write("\n")


def _dist_version(name):
    try:
        from importlib.metadata import version
        return version(name)
    except Exception:  # noqa: BLE001
        return None
