"""Scan this folder for secrets and for identities that must not be published in derived files.

Fails on: private-key material, API tokens, keystore content, and (in derived files and docs
only) raw GitHub author IDs or wallet addresses of contributors. Raw evidence under data/raw is
the public evidence branch and Studio state, and is exempt from the identity check only.
"""
import gzip
import json
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent.parent
SECRET = [re.compile(p) for p in [r"-----BEGIN [A-Z ]*PRIVATE KEY", r"\bghp_[A-Za-z0-9]{20,}", r"\bgho_[A-Za-z0-9]{20,}",
                                  r"\bsk-[A-Za-z0-9]{20,}", r"(?i)\"private_?key\"\s*:\s*\"0x[0-9a-f]{64}\"", r"(?i)mnemonic\s*[:=]"]]
DOCS = ["README.md", "data/summary.json", "data/submissions.json", "data/rounds.csv", "data/rpc_records.json", "data/verify_report.json"]


def text(p):
    b = p.read_bytes()
    if p.suffix == ".gz":
        b = gzip.decompress(b)
    return b.decode("utf-8", "replace")


def identities():
    ids, wallets = set(), set()
    for p in (HERE / "data" / "raw" / "reports").rglob("*.json.gz"):
        d = json.loads(text(p))
        ev = (d.get("record") or {}).get("evidence") or {}
        if ev.get("github_author_id"):
            ids.add(str(ev["github_author_id"]))
        for w in [ev.get("wallet"), (d.get("walletIntake") or {}).get("wallet")]:
            if w:
                wallets.add(w.lower())
    return ids, wallets


def main():
    bad = []
    for p in HERE.rglob("*"):
        if not p.is_file() or "__pycache__" in p.parts or p.name == "PRIVATE-NOTES.md":
            continue
        t = text(p)
        for rx in SECRET:
            if rx.search(t):
                bad.append({"file": str(p.relative_to(HERE)), "pattern": rx.pattern})
    ids, wallets = identities()
    for f in DOCS:
        p = HERE / f
        if not p.exists():
            continue
        t = text(p)
        low = t.lower()
        for w in wallets:
            if w in low:
                bad.append({"file": f, "pattern": "contributor wallet"})
                break
        for i in ids:
            if re.search(r"(?<!\d)" + re.escape(i) + r"(?!\d)", t):
                bad.append({"file": f, "pattern": "contributor GitHub id"})
                break
    res = {"clean": not bad, "findings": bad, "identities_checked": {"github_ids": len(ids), "wallets": len(wallets)}}
    (HERE / "data" / "leak_scan.json").write_text(json.dumps(res, indent=1) + "\n")
    print("leak scan", "CLEAN" if not bad else bad)
    return 0 if not bad else 1


if __name__ == "__main__":
    sys.exit(main())
