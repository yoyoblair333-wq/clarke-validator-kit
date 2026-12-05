"""Shared fixtures. Contract tests use gltest direct mode (GenVM's Python SDK in-process, v0.2.16)."""
import os
import sys

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
GENVM_VERSION = os.environ.get("GENVM_VERSION") or "v0.2.16"
CONTRACT = os.path.join(ROOT, "contracts", "pq_committee_vrf.py")


@pytest.fixture
def direct_deploy(direct_deploy):
    def _deploy(contract_path, *args, sdk_version=None, **kwargs):
        return direct_deploy(contract_path, *args, sdk_version=sdk_version or GENVM_VERSION, **kwargs)
    return _deploy
