import copy
import json
import os
import socket
import subprocess
import sys

import pytest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))

import glv_gameday as gd  # noqa: E402

PLANTED = ["PLANTEDSECRETVALUE", "PLANTEDSECRET2", "planted-node-password", "PLANTEDRPCKEY",
           "sk-or-v1-", "sk-ant-"]


@pytest.fixture(autouse=True)
def no_network_no_processes(monkeypatch):
    """The tests never contact a real server and never run a real command."""
    def no_connect(*a, **k):
        raise AssertionError("a test tried to open a network connection")

    def no_proc(*a, **k):
        raise AssertionError("a test tried to run a real process: %r" % (a[:1],))
    monkeypatch.setattr(socket.socket, "connect", no_connect)
    monkeypatch.setattr(socket, "create_connection", no_connect)
    monkeypatch.setattr(subprocess, "run", no_proc)
    monkeypatch.setattr(subprocess, "call", no_proc)
    monkeypatch.setattr(subprocess, "Popen", no_proc)


@pytest.fixture
def world():
    with open(os.path.join(HERE, "fixtures", "healthy.json")) as fh:
        return json.load(fh)


ALL_CONFIRMS = ",".join(c["id"] for c in gd.CHECKS if c["kind"] == "confirm")


class Clock:
    def __init__(self, t=1800000000.0, step=0.5):
        self.t, self.step = t, step

    def __call__(self):
        self.t += self.step
        return self.t


def launch(world, *extra, confirm=ALL_CONFIRMS, inp=None):
    import io
    host = gd.SimHost(copy.deepcopy(world), clock=Clock())
    out = io.StringIO()
    argv = ["--record-dir", "/var/lib/glv-gameday", "launch", "--pin", "v0.6.1"]
    if confirm:
        argv += ["--confirm", confirm]
    argv += list(extra)
    args = gd.parse_args(argv)
    rec, code = gd.run_launch(host, args, inp=inp or io.StringIO(), out=out)
    return rec, code, out.getvalue(), host


def by_id(rec):
    return {c["id"]: c for c in rec["checks"]}


def assert_no_secrets(text):
    for p in PLANTED:
        assert p not in text, "planted secret %r leaked" % p
