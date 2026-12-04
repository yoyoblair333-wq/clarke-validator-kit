#!/usr/bin/env python3
"""Regenerate the SIMULATED example records in this folder from the test fixture.
Nothing real is touched: SimHost answers every command from tests/fixtures/healthy.json."""
import io
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
sys.path.insert(0, os.path.join(os.path.dirname(HERE), "tests"))
import glv_gameday as gd  # noqa: E402
from test_launch import INCIDENT_LLM, INSTALL, LLM  # noqa: E402


class Clock:
    def __init__(self, step):
        self.t, self.step = 1800000000.0, step

    def __call__(self):
        self.t += self.step
        return self.t


def fixture():
    with open(os.path.join(os.path.dirname(HERE), "tests", "fixtures", "healthy.json")) as fh:
        return json.load(fh)


def save(host, stem, out):
    for k, v in host.written.items():
        ext = ".json" if k.endswith(".json") else (".aar.md" if k.endswith(".aar.md") else ".md")
        with open(os.path.join(HERE, stem + ext), "w") as fh:
            fh.write(v)
    with open(os.path.join(HERE, stem + ".txt"), "w") as fh:
        fh.write(out)


# 1. The LLM key incident, caught at the launch gate
w = fixture()
w["files"][LLM] = INCIDENT_LLM
w["files"][INSTALL + "/node.env"] = "OPENROUTERKEY=sk-or-v1-PLANTEDSECRETVALUE0123456789abcdef\nANTHROPICKEY=\n"
w["commands"]["journalctl -u genlayer-node --since -2h --no-pager -o cat"] = [0, "ERROR no valid backend detected\n"]
h = gd.SimHost(w, clock=Clock(0.4))
conf = ",".join(c["id"] for c in gd.CHECKS if c["kind"] == "confirm")
out = io.StringIO()
gd.run_launch(h, gd.parse_args(["--record-dir", "/var/lib/glv-gameday", "launch", "--pin", "v0.6.1",
                                "--confirm", conf]), out=out)
save(h, "simulated-launch-incident", out.getvalue())

# 2. A tabletop drill with scripted answers
h = gd.SimHost(fixture(), clock=Clock(45))
out = io.StringIO()
args = gd.parse_args(["--record-dir", "/var/lib/glv-gameday", "drill", "run", "tt-llm-429-storm",
                      "--team", "primary on-call, backup"])
gd.cmd_drill_run(args, h, io.StringIO("\nd\nn checked try-order: image-json has no second host\n\nm\nq\n"
                                      "y\ny\ny\nn\ny\n"), out)
save(h, "simulated-tabletop", out.getvalue())
print("examples written")
