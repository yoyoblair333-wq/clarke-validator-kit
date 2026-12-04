"""Private stage: static scan of every source + per-transaction observations, kept in $WEBDEPS_RAW.

    python -m webdeps.pipeline          (after scripts/build_corpus.py)

Writes scan.json (per source), contracts.json (+ deployer and code per contract) and observed.jsonl.gz
(one record per transaction that reaches a web call). These name contracts and are not published;
analysis.py turns them into the anonymous tables in ../data.
"""
import gzip
import hashlib
import json
import os
import sys
import time
from concurrent.futures import ProcessPoolExecutor

from .extract import scan
from .observe import decode_call, call_hosts, observe

RAW = os.environ.get("WEBDEPS_RAW", "/tmp/webdeps-raw")
EXTRACT_VERSION = hashlib.sha256(open(os.path.join(os.path.dirname(__file__), "extract.py"), "rb").read()).hexdigest()[:12]


def _scan_one(item):
    k, src = item
    try:
        return k, scan(src)
    except SyntaxError:
        return k, {"parse_error": "syntax"}
    except RecursionError:
        return k, {"parse_error": "recursion"}


def load_corpus():
    with gzip.open(os.path.join(RAW, "corpus.json.gz"), "rt") as f:
        return json.load(f)


def iter_txs():
    with gzip.open(os.path.join(RAW, "txs.jsonl.gz"), "rt") as f:
        for line in f:
            yield json.loads(line)


def scan_all(workers=None):
    p = os.path.join(RAW, "scan.json")
    if os.path.exists(p):
        d = json.load(open(p))
        if d.get("version") == EXTRACT_VERSION:
            return d["sources"]
    corpus = load_corpus()
    t = time.time()
    with ProcessPoolExecutor(max_workers=workers or os.cpu_count()) as ex:
        out = dict(ex.map(_scan_one, sorted(corpus.items()), chunksize=16))
    json.dump({"version": EXTRACT_VERSION, "sources": out}, open(p, "w"))
    print(f"scanned {len(out)} sources in {time.time() - t:.0f}s", file=sys.stderr)
    return out


def main():
    scans = scan_all()
    graph = json.load(open(os.path.join(RAW, "contracts.json")))["contract_code"]
    contracts = {a.lower(): {"code": c, "deployer": None, "codes": {c} if c else set()} for a, c in graph.items()}
    txs = list(iter_txs())
    for t in txs:
        a = (t.get("to") or "").lower()
        if not a:
            continue
        rec = contracts.setdefault(a, {"code": None, "deployer": None, "codes": set()})
        if t.get("code_sha"):
            rec["codes"].add(t["code_sha"])
            rec["code"] = rec["code"] or t["code_sha"]
        if t.get("type") == 1:
            rec["deployer"] = (t.get("from") or "").lower()
    # hosts that callers handed each contract in any transaction's arguments (for storage-held URLs)
    contract_arg_hosts = {}
    for t in txs:
        if t.get("type") not in (1, 2) or not t.get("calldata"):
            continue
        sc = scans.get(t.get("code_sha") or contracts.get((t.get("to") or "").lower(), {}).get("code"))
        if not sc or not sc.get("sites"):
            continue
        _m, args, kw = decode_call(t)
        hs = call_hosts(args, kw)
        if hs:
            contract_arg_hosts.setdefault((t.get("to") or "").lower(), set()).update(hs)
    n = 0
    with gzip.open(os.path.join(RAW, "observed.jsonl.gz"), "wt") as f:
        for t in txs:
            if t.get("type") not in (1, 2) or t.get("triggered_by"):
                continue
            code = t.get("code_sha") or contracts.get((t.get("to") or "").lower(), {}).get("code")
            sc = scans.get(code)
            if not sc or not sc.get("sites"):
                continue
            r = observe(t, sc)
            if r is None:
                continue
            r["code"] = code
            f.write(json.dumps(r) + "\n")
            n += 1
    out = {a: {"code": v["code"], "codes": sorted(v["codes"]), "deployer": v["deployer"],
               "arg_hosts": sorted(contract_arg_hosts.get(a, ()))} for a, v in contracts.items()}
    json.dump(out, open(os.path.join(RAW, "contracts_full.json"), "w"))
    print(f"{n} web-reaching transactions observed; {sum(1 for v in out.values() if v['codes'])} contracts with known code",
          file=sys.stderr)


if __name__ == "__main__":
    main()
