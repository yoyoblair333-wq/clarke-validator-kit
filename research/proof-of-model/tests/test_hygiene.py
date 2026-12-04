"""Nothing in the study's outputs may carry a validator address or a key."""
import gzip
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
ADDR = re.compile(r"0x[0-9a-fA-F]{40}(?![0-9a-fA-F])")
KEY = re.compile(r"0x[0-9a-fA-F]{64}")


def _texts():
    for p in list((ROOT / "data").glob("*")) + [ROOT / "README.md"]:
        if not p.is_file():
            continue
        if p.suffix == ".gz":
            yield p, gzip.open(p, "rt").read()
        elif p.suffix in (".csv", ".json", ".jsonl", ".md"):
            yield p, p.read_text()


def test_no_validator_addresses_in_outputs():
    for p, t in _texts():
        if p.name in ("probe_deployment.json", "probe_runs.jsonl"):
            continue      # contract addresses of this study's own probe deployments only
        assert not ADDR.search(t), p.name


def test_private_files_are_ignored():
    gi = (ROOT / ".gitignore").read_text()
    assert "PRIVATE-NOTES.md" in gi and "PRIVATE-validator-map.json" in gi


def test_no_key_material_in_repo_files():
    import json, os
    keys = Path(os.environ.get("GLKIT_KEYS") or Path.home() / ".config/glkit/keys.json")
    if not keys.exists():
        return
    secrets = {v.lower().removeprefix("0x") for v in json.loads(keys.read_text()).values()}
    for p in ROOT.rglob("*"):
        if p.is_file() and p.suffix in (".py", ".md", ".csv", ".json", ".jsonl", ".txt"):
            t = p.read_text(errors="ignore").lower()
            assert not any(s in t for s in secrets), p.name
