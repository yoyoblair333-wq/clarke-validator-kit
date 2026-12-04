"""List studionet transaction hashes already saved by other studies in this repo.

Walks research/*/ and integrations/*/docs/live (JSON, JSONL, CSV) and keeps
64-hex values stored under a key or column that names a transaction hash.
Output: data/source_tx_hashes.csv (hash, first source file). No network access.
"""
import csv, json, re, sys
from pathlib import Path

HERE = Path(__file__).resolve().parent.parent
REPO = HERE.parent.parent
TX_KEYS = {"hash", "tx", "tx_hash", "txhash", "transaction_hash", "txid", "deploy_tx", "deploy_hash"}
HEX = re.compile(r"^0x[0-9a-fA-F]{64}$")
SKIP_PARTS = {"ai-monoculture", "quantum-exposure", "staking-events", "upgrade-keys", "node_modules"}
# quantum-exposure, staking-events and upgrade-keys read chain 4221, not studionet.


def walk_json(obj, out):
    if isinstance(obj, dict):
        for k, v in obj.items():
            kl = k.lower()
            if isinstance(v, str) and HEX.match(v) and (kl in TX_KEYS or kl.endswith("_tx") or kl.endswith("tx_hash")):
                out.append(v.lower())
            else:
                walk_json(v, out)
    elif isinstance(obj, list):
        for v in obj:
            walk_json(v, out)


def scan_file(p):
    out = []
    try:
        if p.suffix == ".csv":
            with p.open(newline="") as f:
                for row in csv.DictReader(f):
                    for k, v in row.items():
                        if k and v and HEX.match(v.strip()) and (k.lower() in TX_KEYS or k.lower().endswith("tx_hash")):
                            out.append(v.strip().lower())
        elif p.suffix == ".jsonl":
            for line in p.read_text().splitlines():
                if line.strip():
                    walk_json(json.loads(line), out)
        else:
            walk_json(json.loads(p.read_text()), out)
    except (ValueError, UnicodeDecodeError):
        pass
    return out


def main():
    roots = [REPO / "research"] + sorted((REPO / "integrations").glob("*/docs/live"))
    seen = {}
    for root in roots:
        for p in sorted(root.rglob("*")):
            if p.suffix not in (".json", ".jsonl", ".csv") or SKIP_PARTS & set(p.parts):
                continue
            for h in scan_file(p):
                seen.setdefault(h, str(p.relative_to(REPO)))
    dst = HERE / "data" / "source_tx_hashes.csv"
    with dst.open("w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["hash", "first_seen_in"])
        for h, src in sorted(seen.items(), key=lambda kv: (kv[1], kv[0])):
            w.writerow([h, src])
    by = {}
    for src in seen.values():
        top = "/".join(src.split("/")[:2])
        by[top] = by.get(top, 0) + 1
    for k, v in sorted(by.items(), key=lambda kv: -kv[1]):
        print(v, k)
    print("total", len(seen))


if __name__ == "__main__":
    sys.exit(main())
