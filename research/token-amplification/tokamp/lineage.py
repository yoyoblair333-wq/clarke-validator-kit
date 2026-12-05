"""MANIFEST.json (SHA-256 of every file) and the leak / public-wording scans.

    python -m tokamp.lineage leaks       # data/leak_scan.json; exit 1 on any hit
    python -m tokamp.lineage manifest    # MANIFEST.json
"""
import gzip
import hashlib
import json
import os
import re
import sys

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA = os.path.join(HERE, "data")
KEYS = os.environ.get("GLKIT_KEYS") or os.path.expanduser("~/.config/glkit/keys.json")
PREREG_SHA256 = "dbcb2e2ce52c4cc43c94654701c757d4bc99a4f39c2b53b6410004555a1fdcd2"
PRODUCERS = {
    "prereg.json": "written before the first transaction (2026-12-05T00:41:06Z)",
    "prereg_amendments.json": "appended before the first transaction",
    "token_counts.json": "tokamp/tokens.py + scripts/count_tokens.js",
    "runs.jsonl": "tokamp/live.py send (studionet)", "run_log.txt": "tokamp/live.py send (console log)",
    "deployment.json": "tokamp/live.py send (studionet)",
    "raw_transactions.jsonl.gz": "tokamp/live.py collect (studionet, eth_getTransactionByHash)",
    "prices.json": "copy of ../verdict-cost/data/prices.json",
    "metrics.jsonl": "tokamp/analyze.py", "seats.csv": "tokamp/analyze.py", "summary.json": "tokamp/analyze.py",
    "verify_report.json": "verify.py", "genvm_lint.txt": "genvm-lint check", "leak_scan.json": "tokamp/lineage.py leaks",
}
SECRET_PATTERNS = [re.compile(r"(?<![A-Za-z0-9])sk-[A-Za-z0-9_-]{20,}"), re.compile(r"AIza[0-9A-Za-z_-]{30,}"),
                   re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----"),
                   re.compile(r"(?i)(private[_ ]?key|secret|api[_-]?key)\W{0,4}[:=]\W{0,4}(0x)?[0-9a-f]{64}")]
# words that describe how a write-up was produced rather than what it measured; model ids that are the
# study's subject (validator models in receipts) are allowed and are excluded by the word boundaries below
PROCESS_WORDS = re.compile(r"(?i)\b(chatgpt|gemini(?![-.]3)|claude(?![-_.]sonnet)|copilot|session|subagent|sub-agent|"
                           r"coordinator|brief|workflow|assistant)\b")


def sha256_file(p):
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for b in iter(lambda: f.read(1 << 20), b""):
            h.update(b)
    return h.hexdigest()


def _texts(folder):
    for root, dirs, fs in os.walk(folder):
        dirs[:] = [d for d in dirs if d not in ("__pycache__", ".pytest_cache")]
        for f in fs:
            p = os.path.join(root, f)
            try:
                raw = open(p, "rb").read()
                if f.endswith(".gz"):
                    raw = gzip.decompress(raw)
            except OSError:
                continue
            yield os.path.relpath(p, folder), raw.decode("utf-8", "replace")


def leak_scan(folder=HERE, keys_path=KEYS):
    keys = []
    if os.path.exists(keys_path):
        for v in json.load(open(keys_path)).values():
            if isinstance(v, str):
                k = v.lower().removeprefix("0x")
                if len(k) >= 32:
                    keys.append(k)
    n, key_hits, pat_hits, word_hits = 0, [], [], []
    for rp, txt in _texts(folder):
        n += 1
        low = txt.lower()
        if any(k in low for k in keys):
            key_hits.append(rp)
        if any(p.search(txt) for p in SECRET_PATTERNS):
            pat_hits.append(rp)
        if not rp.startswith("data/raw_") and rp not in ("tokamp/lineage.py", "data/prices.json", "data/leak_scan.json"):
            # prices.json lists the validator models' price pages (subject of the study, not process)
            for m in PROCESS_WORDS.finditer(txt.replace("requests.sessions.Session", "")):
                word_hits.append(f"{rp}: {m.group(0)}")
    return {"files": n, "keys_checked": len(keys), "key_hits": key_hits, "pattern_hits": pat_hits,
            "process_word_hits": word_hits}


def manifest():
    files = []
    for root, dirs, fs in os.walk(HERE):
        dirs[:] = [d for d in dirs if d not in ("__pycache__", ".pytest_cache")]
        for f in sorted(fs):
            p = os.path.join(root, f)
            rp = os.path.relpath(p, HERE)
            if rp == "MANIFEST.json":
                continue
            files.append({"path": rp, "sha256": sha256_file(p), "bytes": os.path.getsize(p),
                          "producer": PRODUCERS.get(f, "source" if not rp.startswith("data/") else "")})
    files.sort(key=lambda x: x["path"])
    m = {"study": "research/token-amplification", "prereg_sha256": PREREG_SHA256,
         "inputs_outside_folder": [
             {"path": "../receipts-atlas/data/" + f, "sha256": sha256_file(os.path.join(HERE, "..", "receipts-atlas", "data", f))}
             for f in ("atlas_tx.csv.gz", "atlas_seats.csv.gz")],
         "files": files}
    with open(os.path.join(HERE, "MANIFEST.json"), "w") as f:
        json.dump(m, f, indent=1)
    print(f"MANIFEST.json: {len(files)} files")


def main(argv):
    if argv[:1] == ["manifest"]:
        manifest()
        return 0
    r = leak_scan()
    with open(os.path.join(DATA, "leak_scan.json"), "w") as f:
        json.dump(r, f, indent=1)
    print(f"leak scan: {r['files']} files, {r['keys_checked']} keys checked, {len(r['key_hits'])} key hits, "
          f"{len(r['pattern_hits'])} secret-pattern hits, {len(r['process_word_hits'])} process-word hits")
    for h in r["key_hits"] + r["pattern_hits"] + r["process_word_hits"]:
        print("  ", h)
    return 1 if (r["key_hits"] or r["pattern_hits"] or r["process_word_hits"]) else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
