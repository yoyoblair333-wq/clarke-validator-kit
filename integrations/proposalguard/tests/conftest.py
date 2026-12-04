"""Shared helpers. Contract tests use gltest direct mode: the real GenVM Python SDK (v0.2.16)
in-process, with the model and the web mocked by regex. Library tests import proposalguard.py
(and the kit's glshield.py) directly."""
import json
import os
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT.parent / "glshield")]

GENVM_VERSION = os.environ.get("GENVM_VERSION") or "v0.2.16"


@pytest.fixture
def direct_deploy(direct_deploy):
    def _deploy(contract_path, *args, sdk_version=None, **kwargs):
        return direct_deploy(contract_path, *args, sdk_version=sdk_version or GENVM_VERSION, **kwargs)
    return _deploy


@pytest.fixture(scope="session")
def data():
    d = ROOT / "data"
    return {"items": json.loads((d / "dataset.json").read_text())["items"],
            "registry": json.loads((d / "registry.json").read_text()),
            "sigs": json.loads((d / "signatures.json").read_text())}
