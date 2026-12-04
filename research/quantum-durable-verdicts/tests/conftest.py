import json, os, sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)


def contract_ns():
    """Exec the contract's pure-Python verification block (between the BEGIN/END markers)
    without the GenLayer SDK, so offline tests run exactly the code GenVM runs."""
    src = open(os.path.join(ROOT, "contracts", "pq_verdict_registry.py")).read()
    blk = src.split("# --- BEGIN PQ VERIFY")[1].split("# --- END PQ VERIFY ---")[0].split("\n", 1)[1]
    ns = {}
    exec("import hashlib, json\n" + blk, ns)
    return ns


def load(rel):
    return json.load(open(os.path.join(ROOT, rel)))
