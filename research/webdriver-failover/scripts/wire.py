"""One render through the real GenVM web module, over the module's own wire protocol.

The executor talks to the web module with length-prefixed calldata frames
(implementation/src/common/mod.rs:195-229 at genvm-manager 81ffbf0): a GenVMHello,
then one message per call, each answered by a Result (Ok / UserError / FatalError).
This file speaks that protocol with the manager's own Python calldata codec
(tests/runner/origin/calldata.py), so the Lua script, the HTTP client, the retry
and the error classification are exactly the release binary's.
"""
import socket
import struct
import sys
import time

_calldata = None


def load_codec(manager_src):
    """Import tests/runner/origin/calldata.py from a genvm-manager checkout."""
    global _calldata
    sys.path.insert(0, manager_src.rstrip("/") + "/tests/runner")
    from origin import calldata  # noqa: E402
    _calldata = calldata
    return calldata


def _frame(data):
    return struct.pack(">I", len(data)) + data


def _read_exact(sock, n):
    buf = b""
    while len(buf) < n:
        chunk = sock.recv(n - len(buf))
        if not chunk:
            return None
        buf += chunk
    return buf


def render(port, genvm_id, url, mode="text", wait="0ms", size_limit=4 * 1024 * 1024, deadline_s=900.0):
    """Returns (outcome, seconds, detail). outcome: ok | abstain | user_error | fatal_other | closed."""
    cd = _calldata
    hello = {
        "genvm_id": genvm_id,
        "role": "Leader",
        "host_data": {"node_address": "failover-harness", "tx_id": "tx-%d" % genvm_id},
        "gas_data": {},
        "initial_time_units_allocation": 0,
    }
    msg = {"Render": [{"mode": mode, "url": url, "wait_after_loaded": wait}, size_limit]}
    t0 = time.monotonic()
    s = socket.create_connection(("127.0.0.1", port), timeout=deadline_s)
    try:
        s.sendall(_frame(cd.encode(hello)) + _frame(cd.encode(msg)))
        head = _read_exact(s, 4)
        if head is None:
            return "closed", time.monotonic() - t0, "module closed the connection"
        body = _read_exact(s, struct.unpack(">I", head)[0])
    finally:
        s.close()
    secs = time.monotonic() - t0
    res = cd.decode(body)
    if "Ok" in res:
        v = res["Ok"]
        text = v.get("text") if isinstance(v, dict) else None
        return "ok", secs, text if isinstance(text, str) else repr(v)[:200]
    if "FatalError" in res:
        e = res["FatalError"]
        return ("abstain" if "WEBDRIVER_UNAVAILABLE" in e else "fatal_other"), secs, e
    if "UserError" in res:
        return "user_error", secs, repr(res["UserError"])[:400]
    return "unknown", secs, repr(res)[:400]
