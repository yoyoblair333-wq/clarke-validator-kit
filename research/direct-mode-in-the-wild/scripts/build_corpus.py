"""Step 0: copy the studionet corpus this study reads into data/raw/ and write its hash list.

Input (outside the repository, written by ../../web-dependencies/scripts/build_corpus.py from the
determinism-replay crawl of studionet, collected 2026-12-04):
    $WEBDEPS_RAW/corpus.json.gz   {sha256(source)[:16]: source}   5,219 distinct sources
    $WEBDEPS_RAW/contracts.json   {address: code key} for the 3,652 crawled contracts
    $WEBDEPS_RAW/contracts_full.json  {address: {code, deployer, ...}}
    $WEBDEPS_RAW/txs.jsonl.gz     one slim record per crawled transaction

Output:
    data/raw/sources/<key>.py     the 2,736 sources currently deployed at a crawled address (git-ignored)
    data/raw/contracts.json       address -> {key, deployer}                                 (git-ignored)
    data/raw/calls.jsonl.gz       crawled transactions to those addresses                    (git-ignored)
    data/corpus_sha256.txt        sha256 of every source file, one line each (committed)

The crawl hashed each source as fetched; 40 of those were served with CRLF line ends and are kept in
the corpus under the hash of their LF form. They are mapped back here (key = LF hash); the mapping is
written to data/corpus_crlf_keys.txt. No network access.
"""
import gzip
import hashlib
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
RAW_IN = os.environ.get("WEBDEPS_RAW", "/tmp/webdeps-raw")
RAW = os.path.join(ROOT, "data", "raw")


def k16(s):
    return hashlib.sha256(s.encode()).hexdigest()[:16]


def main():
    corpus = json.load(gzip.open(os.path.join(RAW_IN, "corpus.json.gz"), "rt"))
    full = json.load(open(os.path.join(RAW_IN, "contracts_full.json")))
    cc = json.load(open(os.path.join(RAW_IN, "contracts.json")))["contract_code"]
    crlf = {k16(v.replace("\n", "\r\n")): k for k, v in corpus.items()}
    remap = {}
    for a, key in cc.items():
        if key not in corpus:
            remap[key] = crlf[key]
    os.makedirs(os.path.join(RAW, "sources"), exist_ok=True)
    contracts = {}
    for a, key in sorted(cc.items()):
        k = remap.get(key, key)
        contracts[a] = {"key": k, "fetched_key": key, "deployer": (full.get(a) or {}).get("deployer")}
    keys = sorted({c["key"] for c in contracts.values()})
    lines = []
    for k in keys:
        b = corpus[k].encode()
        p = os.path.join(RAW, "sources", k + ".py")
        with open(p, "wb") as f:
            f.write(b)
        lines.append(f"{hashlib.sha256(b).hexdigest()}  {k}.py")
    json.dump(contracts, open(os.path.join(RAW, "contracts.json"), "w"), indent=0, sort_keys=True)
    want = set(contracts)
    n = 0
    with gzip.open(os.path.join(RAW_IN, "txs.jsonl.gz"), "rt") as fi, gzip.open(os.path.join(RAW, "calls.jsonl.gz"), "wt") as fo:
        for line in fi:
            t = json.loads(line)
            if (t.get("to") or "").lower() in want:
                fo.write(line)
                n += 1
    open(os.path.join(ROOT, "data", "corpus_sha256.txt"), "w").write("\n".join(lines) + "\n")
    open(os.path.join(ROOT, "data", "corpus_crlf_keys.txt"), "w").write(
        "".join(f"{a} {b}\n" for a, b in sorted(remap.items())))
    print(f"contracts {len(contracts)}  sources {len(keys)}  crlf-remapped {len(remap)}  calls {n}")


if __name__ == "__main__":
    sys.exit(main())
