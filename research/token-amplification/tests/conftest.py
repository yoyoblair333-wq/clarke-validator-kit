"""Direct-mode helpers: the real GenVM v0.2.16 Python SDK in-process, web + LLM mocked."""
import os as _os, sys as _sys
_sys.path.insert(0, _os.path.dirname(_os.path.dirname(_os.path.abspath(__file__))))
import os
import sys

import pytest

GENVM_VERSION = os.environ.get("GENVM_VERSION") or "v0.2.16"


@pytest.fixture
def direct_deploy(direct_deploy):
    def _deploy(contract_path, *args, sdk_version=None, **kwargs):
        return direct_deploy(contract_path, *args, sdk_version=sdk_version or GENVM_VERSION, **kwargs)
    return _deploy


@pytest.fixture
def sandbox(monkeypatch):
    """strict_eq's validator re-runs fn in vm.spawn_sandbox, which direct mode does not
    implement; run it in-process and wrap the outcome the way GenVM does."""
    def install():
        vm = sys.modules["genlayer.gl.vm"]

        def run(fn, *a, **k):
            try:
                return vm.Return(fn())
            except vm.UserError as e:
                return e
        monkeypatch.setattr(vm, "spawn_sandbox", run)
    return install
