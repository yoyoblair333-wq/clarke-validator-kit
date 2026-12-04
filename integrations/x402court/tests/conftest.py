"""Shared helpers. Contract tests use gltest direct mode (real GenVM Python SDK in-process, model
mocked by regex), as integrations/glshield does."""
import json
import os
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT.parent / "glshield"))

GENVM_VERSION = os.environ.get("GENVM_VERSION") or "v0.2.16"
SPEC = (ROOT / "data" / "fixtures" / "summarize.spec.v1.json").read_bytes()
SCENARIOS = json.loads((ROOT / "data" / "fixtures" / "scenarios.json").read_text())["scenarios"]


def req_bytes(s):
    return json.dumps({"text": s["request_text"]}).encode()


@pytest.fixture
def direct_deploy(direct_deploy):
    def _deploy(contract_path, *args, sdk_version=None, **kwargs):
        return direct_deploy(contract_path, *args, sdk_version=sdk_version or GENVM_VERSION, **kwargs)
    return _deploy
