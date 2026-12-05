"""Fixtures shared by the 12 exercises.

Every test gets `lab`, which wraps genlayer-test's Direct Mode (`direct_vm`) and the six GenVM
rules in lab/genvm_rules.py. Tests load the learner's file from the exercise folder; with
FIL_TARGET=solution they load the reference fix from the exercise's solution/ folder instead.
Each test's outcome is appended to the file named by FIL_RESULTS, if set (the grader uses it).
"""
import json
import os
import sys

import pytest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

from lab import genvm_rules  # noqa: E402
from lab.fees import LabClient  # noqa: E402

TARGET = os.environ.get("FIL_TARGET", "workspace")

# The contracts pin runner py-genlayer:1jb45aa8..., which ships in the GenVM v0.2.16 release.
# genlayer-test picks the newest release in ~/.cache/gltest-direct/, which may be a later one
# that does not contain this runner, so the lab always asks for v0.2.16.
GENVM_RELEASE = "v0.2.16"
try:
    from gltest.direct import sdk_loader as _sdk_loader
    _sdk_loader.list_cached_versions = lambda: [GENVM_RELEASE]
except ImportError:  # pragma: no cover - the toolchain check in verify.py reports this
    pass


class Lab:
    def __init__(self, vm, folder, monkeypatch):
        self.vm = vm
        self.folder = folder
        self.model = genvm_rules.Model(vm)
        self.rules_on = genvm_rules.RULES_ON
        genvm_rules.install(vm, monkeypatch, self.model)

    def path(self, name):
        if TARGET == "solution":
            return os.path.join(self.folder, "solution", name)
        return os.path.join(self.folder, name)

    def deploy(self, name, *args, **kwargs):
        from gltest.direct.loader import deploy_contract
        c = deploy_contract(self.path(name), self.vm, *args, **kwargs)
        from genlayer.py.types import Address
        return c, Address(self.vm._contract_address)

    def load_module(self, name):
        import importlib.util
        spec = importlib.util.spec_from_file_location(
            "fil_" + os.path.basename(self.folder).replace("-", "_") + "_" + name[:-3], self.path(name))
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        return mod

    def call(self, contract, method, *args, value=0, **kwargs):
        return genvm_rules.call(self.vm, contract, method, *args, value=value, **kwargs)

    def run_validator(self):
        return genvm_rules.run_validator(self.vm)

    def client(self):
        return LabClient(self.vm)


@pytest.fixture
def lab(direct_vm, request, monkeypatch):
    return Lab(direct_vm, os.path.dirname(str(request.fspath)), monkeypatch)


def _crash(report):
    crash = getattr(report.longrepr, "reprcrash", None)
    msg = crash.message if crash is not None else str(report.longrepr)
    return " ".join(msg.split())[:300]


def pytest_runtest_logreport(report):
    out = os.environ.get("FIL_RESULTS")
    if not out:
        return
    if report.when == "call" or (report.when == "setup" and report.outcome != "passed"):
        rec = {"test": report.nodeid, "outcome": report.outcome,
               "error": _crash(report) if report.failed else None}
        with open(out, "a") as f:
            f.write(json.dumps(rec, sort_keys=True) + "\n")
