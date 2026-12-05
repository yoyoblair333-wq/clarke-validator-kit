"""Step 2: summarise the crawled on-chain record per (source, called method). No network access.

Reads data/raw/calls.jsonl.gz (crawl records of transactions to the 3,652 addresses) and writes
data/calls_by_method.csv: source label, method (decoded from calldata; "<deploy>" for deployments),
n (records), success / error / other (leader execution result SUCCESS / ERROR / none recorded).
"""
import base64
import collections
import csv
import gzip
import json
import os

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
RAW = os.path.join(ROOT, "data", "raw")


def decode(b):
    """Minimal GenVM calldata decoder (type tag in the low 3 bits of a ULEB128 header)."""
    mem, pos = b, [0]

    def take(n):
        if pos[0] + n > len(mem):
            raise ValueError("short")
        out = mem[pos[0]:pos[0] + n]
        pos[0] += n
        return out

    def uleb():
        r, off = 0, 0
        while True:
            m = take(1)[0]
            r |= (m & 0x7F) << off
            if not m & 0x80:
                return r
            off += 7

    def impl():
        code = uleb()
        t = code & 7
        if t == 0:
            if code == 24:
                take(20)
            return None
        n = code >> 3
        if t in (1, 2):
            return n
        if t == 3:
            return take(n)
        if t == 4:
            return take(n).decode("utf-8", "replace")
        if t == 5:
            return [impl() for _ in range(n)]
        if t == 6:
            d = {}
            for _ in range(n):
                k = take(uleb()).decode("utf-8", "replace")
                d[k] = impl()
            return d
        raise ValueError("type")
    return impl()


def method_of(t):
    if t.get("type") == 1:
        return "<deploy>"
    try:
        d = decode(base64.b64decode(t.get("calldata") or ""))
    except Exception:
        return "<undecodable>"
    if isinstance(d, dict):
        m = d.get("method", d.get(""))
        if isinstance(m, str):
            return m
    return "<undecodable>"


def main():
    contracts = json.load(open(os.path.join(RAW, "contracts.json")))
    keys = sorted({c["key"] for c in contracts.values()})
    label = {k: f"S{i + 1:04d}" for i, k in enumerate(keys)}
    src_of = {a: label[c["key"]] for a, c in contracts.items()}
    agg = collections.defaultdict(lambda: [0, 0, 0, 0])
    with gzip.open(os.path.join(RAW, "calls.jsonl.gz"), "rt") as f:
        for line in f:
            t = json.loads(line)
            s = src_of.get((t.get("to") or "").lower())
            if s is None:
                continue
            a = agg[(s, method_of(t))]
            a[0] += 1
            le = t.get("leader_exec")
            a[1 if le == "SUCCESS" else 2 if le == "ERROR" else 3] += 1
    with open(os.path.join(ROOT, "data", "calls_by_method.csv"), "w", newline="") as fh:
        w = csv.writer(fh)
        w.writerow(["source", "method", "n", "success", "error", "other"])
        for (s, m), v in sorted(agg.items()):
            w.writerow([s, m] + v)
    print("pairs", len(agg), "records", sum(v[0] for v in agg.values()))


if __name__ == "__main__":
    main()
