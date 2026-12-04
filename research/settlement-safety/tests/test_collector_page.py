"""Run the browser collector's own script under node against a fake chain, then parse its file (no network)."""
import json
import shutil
import subprocess
from pathlib import Path

import pytest

from settlement import collected

HARNESS = Path(__file__).with_name("collector_harness.mjs")


@pytest.mark.skipif(shutil.which("node") is None, reason="node not installed")
def test_collector_end_to_end(tmp_path):
    out = json.loads(subprocess.run(["node", str(HARNESS)], capture_output=True, text=True, check=True, timeout=60).stdout)
    assert set(out["methods"]) <= {"eth_blockNumber", "eth_getLogs", "eth_getBlockByNumber"}  # read-only
    saved = out["saved"]
    assert saved["complete"] and saved["blocksTimed"] == saved["blocksNeeded"]
    p = tmp_path / "bradbury.json"
    p.write_text(json.dumps(saved))
    c = collected.cohorts(collected.load_file(p))
    a = c["accepted"]
    assert a["n"] == 2
    assert a["appeal_times"] == [18]            # (705030 - 705021) blocks x 2 s in the fake chain
    assert a["change_times_vote_record"] == [20]
    assert a["earliest_finalization_s"] == 2 * (705900 - 705011)
