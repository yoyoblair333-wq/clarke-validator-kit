"""Shared helpers. Library tests run the inlined glgit + glshield + bountyjudge code as plain
Python; contract tests use gltest direct mode: the real GenVM Python SDK (v0.2.16) in-process,
with the web and the model mocked by regex."""
import os
import sys
import types
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
GENVM_VERSION = os.environ.get("GENVM_VERSION") or "v0.2.16"
CONTRACT = ROOT / "contracts" / "bounty_judge.py"


def library():
    """Everything in the built contract above the class, executed with a stand-in `gl`."""
    src = CONTRACT.read_text()
    head = src.split("@gl.evm.contract_interface")[0].replace("from genlayer import *", "")
    m = types.ModuleType("bj")
    m.__dict__.update({"gl": types.SimpleNamespace(vm=types.SimpleNamespace(UserError=ValueError))})
    exec(compile(head, "bountyjudge", "exec"), m.__dict__)
    return m


@pytest.fixture
def direct_deploy(direct_deploy):
    def _deploy(contract_path, *args, sdk_version=None, **kwargs):
        return direct_deploy(contract_path, *args, sdk_version=sdk_version or GENVM_VERSION, **kwargs)
    return _deploy


def set_tx_time(vm, ts: str) -> None:
    # gltest 0.29 direct mode: warp() does not refresh gl.message_raw['datetime'].
    vm.warp(ts)
    sys.modules["genlayer.gl"].message_raw["datetime"] = ts
