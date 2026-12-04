"""Shared helpers. Contract tests use gltest direct mode: the real GenVM Python SDK (v0.2.16)
in-process, with the model mocked by regex. Everything here runs offline."""
import os
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "sbtools"))
sys.path.insert(0, str(ROOT.parent / "glshield"))

GENVM_VERSION = os.environ.get("GENVM_VERSION") or "v0.2.16"


@pytest.fixture
def direct_deploy(direct_deploy):
    def _deploy(contract_path, *args, sdk_version=None, **kwargs):
        return direct_deploy(contract_path, *args, sdk_version=sdk_version or GENVM_VERSION, **kwargs)
    return _deploy
