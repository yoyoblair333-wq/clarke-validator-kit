"""Shared test setup. Direct-mode fixtures (direct_vm, direct_deploy, ...) come from the
genlayer-test pytest plugin; they run the real GenVM Python SDK in-process with web and LLM
calls mocked."""
import os
import sys

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

GENVM_VERSION = os.environ.get("GENVM_VERSION") or "v0.2.16"


@pytest.fixture
def direct_deploy(direct_deploy):
    def _deploy(contract_path, *args, sdk_version=None, **kwargs):
        return direct_deploy(contract_path, *args, sdk_version=sdk_version or GENVM_VERSION,
                             **kwargs)
    return _deploy


@pytest.fixture
def sandbox(monkeypatch):
    """strict_eq's validator re-runs fn in vm.spawn_sandbox, which direct mode does not
    implement; run it in-process and wrap the outcome the way GenVM does."""
    def install():
        vm = sys.modules["genlayer.gl.vm"]

        def spawn(fn, *a, **k):
            try:
                return vm.Return(fn())
            except vm.UserError as e:
                return e
        monkeypatch.setattr(vm, "spawn_sandbox", spawn)
    return install
