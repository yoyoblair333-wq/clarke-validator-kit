import json
import build


def test_numbers_rebuild_identically(here):
    saved = json.loads((here / "data/numbers.json").read_text())
    assert build.numbers() == saved


def test_no_upgrade_inside_activity(here):
    n = build.numbers()
    assert n["upgrades_on_bradbury_or_clarke"] == 0
    assert n["upgrades_inside_d3_activity"] == 0
    assert all(b > n["d3_last_block"] for b in n["upgrade_blocks"])
    assert all(n["weight_params_before_first_tx"].values())
    assert n["facetset_after_setup"] == 0 and n["staking_contracts_scanned"] == 17


def test_open_counts(here):
    n = build.numbers()
    assert n["d3_left_open"] == 1
    assert n["bradbury_open_at_scan_head"] == 5
    assert n["consensus_contracts_with_transactions"] == 8


def test_timeline_sorted_and_complete(here):
    tl = json.loads((here / "data/timeline.json").read_text())
    blocks = [e["block"] for e in tl]
    assert blocks == sorted(blocks)
    ev = " ".join(e["event"] for e in tl)
    assert ev.count("Upgraded") == 2 and "Bradbury first" in ev and "d3 last" in ev


def test_verify_passes(here):
    import subprocess, sys
    r = subprocess.run([sys.executable, str(here / "verify.py")], capture_output=True, text=True)
    assert r.returncode == 0, r.stdout
