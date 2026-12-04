"""Direct-mode fixtures (same conventions as the integrations' own conftest files)."""
import os
import sys
import pathlib

import pytest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
from harness import RAW  # noqa: E402

GENVM_VERSION = os.environ.get("GENVM_VERSION") or "v0.2.16"


def pytest_sessionstart(session):
    if os.environ.get("ADVPACK_RECORD") == "1" and RAW.exists():
        RAW.unlink()


@pytest.fixture
def direct_deploy(direct_deploy):
    def _deploy(contract_path, *args, sdk_version=None, **kwargs):
        return direct_deploy(contract_path, *args, sdk_version=sdk_version or GENVM_VERSION, **kwargs)
    return _deploy


def set_tx_time(vm, ts: str) -> None:
    # gltest 0.29 direct mode: warp() does not refresh gl.message_raw['datetime'].
    vm.warp(ts)
    sys.modules["genlayer.gl"].message_raw["datetime"] = ts


@pytest.fixture(autouse=True)
def post_body_in_mock_url(monkeypatch):
    """gltest 0.29 matches web mocks on URL and method only; BLS answers every year at one URL (the
    year is in the POST body), so a POST is matched as "<url> <body>" (as glgov's own tests do)."""
    from gltest.direct import wasi_mock
    orig = wasi_mock._handle_web_request

    def handle(vm, data):
        if data.get("method") == "POST" and data.get("body"):
            b = data["body"]
            b = bytes(b).decode("utf-8", "replace") if isinstance(b, (bytes, bytearray)) else str(b)
            data = dict(data, url=data.get("url", "") + " " + b)
        return orig(vm, data)
    monkeypatch.setattr(wasi_mock, "_handle_web_request", handle)
