"""Offline rehearsal of the exact live plan (scripts/live_demo.py) against the shimmed contract.

Every step is built by the live runner's own builder; only the transport is replaced. Each step must
end the way the plan says (ok, or rejected with the named error code)."""
import json
import os
import sys

import gl_shim

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(HERE, "scripts"))


def test_live_plan_rehearsal(tmp_path, monkeypatch):
    import live_demo as L
    monkeypatch.setattr(L.K, "demo_master", lambda: b"\x44" * 32)
    monkeypatch.setattr(L, "STATE_DIR", str(tmp_path / "state"))
    monkeypatch.setattr(L, "RUN", str(tmp_path / "run.json"))
    ns = gl_shim.load_contract(L.CONTRACT)
    reg = "0x" + "ee" * 20

    r = L.Runner.__new__(L.Runner)
    r.d = {"steps": {}, "contract": reg, "sent": 0}
    r.demo = L.Demo()
    r.save = lambda: None
    box = {}
    r.read = lambda fn, args=None: box["h"].view(fn, *(args or []))

    outcomes = {}
    for name, kind, _, expect, _ in L.PLAN:
        s = r.build(name)
        r.d["steps"][name] = s
        sender = r.demo.addr[s["sender"]].lower()
        if s.get("deploy"):
            box["h"] = gl_shim.Harness(ns, sender, s["args"][0], registry=reg, chain_id=L.CHAIN_ID)
            got = "ok"
        else:
            try:
                box["h"].call(sender, s["method"], *s["args"])
                got = "ok"
            except gl_shim.UserError as e:
                got = str(e).split(":")[0].split()[-1]
        outcomes[name] = got
        assert got == expect, (name, got, expect)

    st = box["h"].view("status")
    assert st["phase"] == "locked" and st["by_status"] == {"active": 4}
    assert sum(1 for v in outcomes.values() if v != "ok") == 13
    json.dumps(box["h"].view("storage_report"))
