"""The offline re-execution of every recorded studionet transaction reproduces the chain's outcomes and state,
and every control pair behaves as a control (effect absent in the control, present in the treated step)."""
import json
import os
import subprocess
import sys

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def test_offline_reexecution_matches_chain():
    r = subprocess.run([sys.executable, os.path.join(HERE, "scripts", "crosscheck_offline.py")], capture_output=True, text=True)
    assert r.returncode == 0, r.stdout + r.stderr
    d = json.load(open(os.path.join(HERE, "data", "crosscheck_offline.json")))
    assert d["all_agree"] and d["outcomes_agree"] == d["outcomes_total"] == 26


def test_control_pairs():
    sys.path.insert(0, HERE)
    import reproduce
    d = json.load(open(os.path.join(HERE, "data", "crosscheck_offline.json")))
    live = {r["step"]: r["live"] for r in d["rows"]}
    for base, treated, _ in reproduce.CONTROLS:
        assert live[base] == "ok" and live[treated].startswith("E_"), (base, treated)
