"""Direct-mode helpers: real GenVM SDK in-process, web + LLM mocked by regex."""

import os
import sys

import pytest

GENVM_VERSION = os.environ.get("GENVM_VERSION") or "v0.2.16"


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
    """gltest 0.29 matches web mocks on URL and method only. BLS answers every year at the same
    URL (the year is in the POST body), so for tests a POST is matched as "<url> <body>"."""
    from gltest.direct import wasi_mock
    orig = wasi_mock._handle_web_request

    def handle(vm, data):
        if data.get("method") == "POST" and data.get("body"):
            b = data["body"]
            b = bytes(b).decode("utf-8", "replace") if isinstance(b, (bytes, bytearray)) else str(b)
            data = dict(data, url=data.get("url", "") + " " + b)
        return orig(vm, data)
    monkeypatch.setattr(wasi_mock, "_handle_web_request", handle)
