import os
import socket
import sys

import pytest

HERE = os.path.dirname(os.path.abspath(__file__))
TOOL = os.path.dirname(HERE)
sys.path.insert(0, TOOL)
sys.path.insert(0, os.path.join(TOOL, "..", "glv-doctor"))
sys.path.insert(0, os.path.join(TOOL, "..", "glv-doctor", "tests"))   # glv-doctor's fakehost
sys.path.insert(0, HERE)

_real_connect = socket.socket.connect


def _loopback_only(self, addr):
    """No test may reach a real server: only 127.0.0.1 / ::1 and Unix sockets."""
    if self.family == socket.AF_UNIX:
        return _real_connect(self, addr)
    host = addr[0] if isinstance(addr, tuple) else addr
    if host not in ("127.0.0.1", "::1", "localhost"):
        raise ConnectionRefusedError("tests are offline: refused connection to %r" % (host,))
    return _real_connect(self, addr)


@pytest.fixture(autouse=True)
def offline(monkeypatch):
    monkeypatch.setattr(socket.socket, "connect", _loopback_only)
    for v in ("HTTPS_PROXY", "https_proxy", "HTTP_PROXY", "http_proxy", "ALL_PROXY", "all_proxy"):
        monkeypatch.delenv(v, raising=False)
    yield
