#!/usr/bin/env python3
"""Fetch attestation PDFs THROUGH GenVM (studionet) with docs/live/pdf_probe_contract.py and keep
what validators received: docs/live/pdf_probe.json (metadata) and tests/fixtures/<name>.pdf.gz (bytes).

    python scripts/pdf_probe.py <batch.json>     # {"keep": 3000000, "probes": {"name": "url"}}

Throw-away key role glrwa_pdf_probe in ~/.config/glkit/keys.json; never printed."""
import base64, gzip, hashlib, json, os, sys, time
from datetime import datetime, timezone

from eth_account import Account
from genlayer_py import create_account, create_client
from genlayer_py.chains import studionet

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(ROOT, "docs", "live", "pdf_probe.json")
KEYS = os.environ.get("GLKIT_KEYS") or os.path.expanduser("~/.config/glkit/keys.json")
ROLE = "glrwa_pdf_probe"


def retry(fn, tries=8):
    for i in range(tries):
        try:
            return fn()
        except Exception as e:
            if i == tries - 1:
                raise
            limited = "-32029" in str(e) or "rate" in str(e).lower()
            print("  retry:", str(e)[:120], flush=True)
            time.sleep(30 * (i + 1) if limited else 10)


def main():
    batch = json.load(open(sys.argv[1]))
    keys = json.load(open(KEYS))
    if ROLE not in keys:
        keys[ROLE] = Account.create().key.hex()
        json.dump(keys, open(KEYS, "w"))
        os.chmod(KEYS, 0o600)
    acct = create_account(keys[ROLE])
    c = create_client(chain=studionet, account=acct)
    pj = json.load(open(OUT)) if os.path.exists(OUT) else {"network": "studionet", "txs": [], "files": {}}
    if "contract" not in pj:
        try:
            c.fund_account(acct.address, 10 ** 20)
        except Exception as e:
            print("fund:", str(e)[:80])
        src = open(os.path.join(ROOT, "docs", "live", "pdf_probe_contract.py")).read()
        h = retry(lambda: c.deploy_contract(code=src, args=[], fees=c.estimate_transaction_fees()))
        h = h if isinstance(h, str) else h.hex()
        r = retry(lambda: c.wait_for_transaction_receipt(transaction_hash=h, wait_until="decided", interval=5000, retries=120))
        pj.update({"contract": r["data"]["contract_address"], "deploy_tx": h,
                   "source_sha256": hashlib.sha256(src.encode()).hexdigest()})
        json.dump(pj, open(OUT, "w"), indent=1)
    addr = pj["contract"]
    names, urls = list(batch["probes"]), list(batch["probes"].values())
    h = retry(lambda: c.write_contract(address=addr, function_name="probe_pdf",
                                       args=[json.dumps(names), json.dumps(urls), int(batch.get("keep", 3000000))],
                                       fees=c.estimate_transaction_fees()))
    h = h if isinstance(h, str) else h.hex()
    r = retry(lambda: c.wait_for_transaction_receipt(transaction_hash=h, wait_until="decided", interval=5000, retries=160))
    print("tx", h, r.get("result_name"))
    pj["txs"].append({"tx": h, "names": names, "at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")})
    for n in names:
        parts, start = [], 0
        while True:
            p = retry(lambda: c.read_contract(address=addr, function_name="get_part", args=[n, start, 200000]))
            if not p:
                break
            parts.append(p)
            start += 200000
            time.sleep(0.4)
        rec = json.loads("".join(parts)) if parts else {"missing": True}
        b64 = rec.pop("b64", "")
        if b64:
            raw = base64.b64decode(b64)
            with gzip.open(os.path.join(ROOT, "tests", "fixtures", n + ".pdf.gz"), "wb") as f:
                f.write(raw)
            rec["kept_bytes"] = len(raw)
        rec["probe_tx"] = h
        pj["files"][n] = rec
        print(n, {k: v for k, v in rec.items() if k not in ("url",)})
    json.dump(pj, open(OUT, "w"), indent=1)


if __name__ == "__main__":
    main()
