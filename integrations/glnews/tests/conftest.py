"""Shared helpers. Library tests import glshield (from ../glshield, unchanged) and glnews into one
namespace, exactly as build.py inlines them. Contract tests use gltest direct mode: the real
GenVM Python SDK (v0.2.16) in-process, with the web and the model mocked by regex."""
import gzip
import os
import sys
import types
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
PAY = ROOT / "tests" / "payloads"
GENVM_VERSION = os.environ.get("GENVM_VERSION") or "v0.2.16"


def load_lib():
    ns = {}
    exec(compile((ROOT.parent / "glshield" / "glshield.py").read_text(), "glshield.py", "exec"), ns)
    exec(compile((ROOT / "glnews.py").read_text(), "glnews.py", "exec"), ns)
    return types.SimpleNamespace(**{k: v for k, v in ns.items() if not k.startswith("__")})


@pytest.fixture(scope="session")
def N():
    return load_lib()


def payload(name: str) -> bytes:
    return gzip.decompress((PAY / (name + ".gz")).read_bytes())


@pytest.fixture
def direct_deploy(direct_deploy):
    def _deploy(contract_path, *args, sdk_version=None, **kwargs):
        return direct_deploy(contract_path, *args, sdk_version=sdk_version or GENVM_VERSION, **kwargs)
    return _deploy
