"""Run TLC on the smallest check, if Java and tla2tools.jar are available."""
import os
import shutil
import subprocess

import pytest

from conftest import ROOT

JAR = os.environ.get("TLA2TOOLS", os.path.expanduser("~/tla/tla2tools.jar"))


@pytest.mark.skipif(not (shutil.which("java") and os.path.exists(JAR)), reason="needs java + tla2tools.jar")
def test_leader_is_a_voter_counterexample(tmp_path):
    p = subprocess.run(["java", "-cp", JAR, "tlc2.TLC", "-workers", "1", "-noGenerateSpecTE", "-metadir", str(tmp_path),
                        "-config", "MC_P03.cfg", "MC.tla"], cwd=ROOT / "spec",
                       capture_output=True, text=True, timeout=300)
    assert "Invariant P03_LeaderNotAlsoVoter is violated" in p.stdout
