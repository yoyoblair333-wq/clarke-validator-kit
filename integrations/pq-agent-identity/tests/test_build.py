"""The deployed file is exactly build.py's output, with glshield, cmpguard and the pqreg verifier
blocks inlined unchanged."""
import pathlib
import subprocess
import sys

import build

ROOT = pathlib.Path(__file__).resolve().parents[1]


def test_build_current():
    assert subprocess.run([sys.executable, str(ROOT / "build.py"), "--check"]).returncode == 0


def test_blocks_inlined_unchanged():
    text = (ROOT / "contracts" / "pq_agent_registry.py").read_text()
    for mark, body in build.parts().items():
        assert body in text, mark
        assert mark not in text


def test_header_and_class():
    text = (ROOT / "contracts" / "pq_agent_registry.py").read_text()
    assert text.splitlines()[0].startswith('# { "Depends": "py-genlayer:')
    assert "class PQAgentRegistry(gl.Contract):" in text


def test_core_has_no_genlayer_import():
    core = (ROOT / "src" / "pqagent_core.py").read_text()
    assert "import genlayer" not in core and "from genlayer" not in core and "gl." not in core
