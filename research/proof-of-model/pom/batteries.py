"""The fixed battery prompts, read from the contract source (the single source of truth)."""
import re
from pathlib import Path

CONTRACT = Path(__file__).resolve().parent.parent / "contracts" / "fingerprint_probe.py"


def load(path=CONTRACT):
    src = Path(path).read_text()
    chunk = src[src.index("HEAD = "):src.index("\n\n\nclass ")]
    ns = {}
    exec(compile(chunk, str(path), "exec"), {}, ns)     # string literals only
    return ns["BATTERIES"]


BATTERIES = load()


def battery_of(source):
    """'proof-of-model/probes:B' -> 'B'."""
    m = re.search(r"probes:([A-Z])$", str(source or ""))
    return m.group(1) if m else None
