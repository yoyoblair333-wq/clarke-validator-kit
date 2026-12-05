"""Spot-check every real adapter (skipped when work/ has not been built: run reproduce.py --full)."""
import json
import os
import subprocess

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
pytestmark = pytest.mark.skipif(not os.path.exists(os.path.join(ROOT, "work", "rs-target")), reason="work/ not built")


def run(impl, reqs):
    from cdfuzz.run import cmd
    c, cwd = cmd(impl)
    p = subprocess.run(c, input="".join(json.dumps(r) + "\n" for r in reqs), capture_output=True, text=True,
                       cwd=cwd, check=True)
    return {json.loads(x)["id"]: json.loads(x) for x in p.stdout.splitlines()}


@pytest.mark.parametrize("impl", ["genlayer-py@0.19.2", "genvm-py-std@v0.2.16", "genvm-py-std@v0.3.0-rc7",
                                  "studio-backend@v0.123.6", "genlayer-js@2.2.0", "genvm-rs@v0.2.16",
                                  "genvm-rs@v0.3.0-rc7"])
def test_encoders_agree_on_simple_value(impl):
    r = run(impl, [{"id": 1, "op": "e", "ct": "m2:62;i-1;61;l2:y00;s61;"}])
    assert r[1]["h"] == "160161150b000c61016202"


@pytest.mark.parametrize("impl,accepts", [("genlayer-js@2.2.0", True), ("genlayer-py@0.19.2", True),
                                          ("genvm-py-std@v0.3.0-rc7", False), ("genvm-rs@v0.3.0-rc7", False)])
def test_overlong_decision(impl, accepts):
    assert (run(impl, [{"id": 1, "op": "d", "h": "8900"}])[1]["ok"] == 1) is accepts
