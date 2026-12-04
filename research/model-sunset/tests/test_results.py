import hashlib
import json
import os
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def load(p):
    return json.load(open(os.path.join(ROOT, p)))


def test_manifest_hashes_match_and_cover_every_file():
    man = load("MANIFEST.json")
    listed = set(man["files"])
    on_disk = set()
    for top in ("data", "out", "examples"):
        for d, _, names in os.walk(os.path.join(ROOT, top)):
            for n in names:
                on_disk.add(os.path.relpath(os.path.join(d, n), ROOT).replace(os.sep, "/"))
    assert listed == on_disk
    for f, e in man["files"].items():
        assert hashlib.sha256(open(os.path.join(ROOT, f), "rb").read()).hexdigest() == e["sha256"], f
        assert e["produced_by"]
    for f, h in man["external_inputs"].items():
        assert hashlib.sha256(open(os.path.join(ROOT, f), "rb").read()).hexdigest() == h, f


def test_headline_numbers():
    s = load("out/summary.json")
    sn = s["studionet"]
    assert sn["validators"] == 20 and sn["families_configured"] == 14
    for w in ("6m", "12m", "18m"):
        a = sn["windows"][w]["announced"]
        assert a["families"] == ["mistral-large-2512"] and a["validators_first_choice"] == 1
        assert a["answering_seats"] == 116 and a["answering_seats_share"] == 0.0569
    assert sn["windows"]["6m"]["earliest_possible"]["families"] == []
    assert sn["windows"]["12m"]["earliest_possible"]["families"] == ["claude-sonnet-5-5"]
    sc = sn["scenarios"]["announced_plus_earliest_possible_18m"]["largest_first_choice_after"]
    assert sc == {"model": "gpt-6.1-sol", "validators": 8, "share": 0.4}
    assert s["calendar_events"] == {"ALREADY_RETIRED": 1, "WINDOW_OPEN": 1, "SHUTDOWN": 5, "EARLIEST_RETIREMENT": 2}
    assert s["behaviours"]["redirected"] == ["grok-3"]


def test_verifier_passes():
    p = subprocess.run([sys.executable, os.path.join(ROOT, "verify.py")], capture_output=True, text=True, cwd=ROOT)
    assert p.returncode == 0, p.stdout
    assert "OVERALL: PASS" in p.stdout


def test_no_dollar_values_in_outputs():
    for f in ("out/summary.json", "out/calendar.csv", "out/calendar.ics", "data/models.csv"):
        assert "$" not in open(os.path.join(ROOT, f), encoding="utf-8").read(), f
