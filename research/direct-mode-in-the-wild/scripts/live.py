"""Step 3: read-only confirmation on studionet (PREREGISTRATION.md section 6.2). Zero transactions.

For each rule with at least one flagged source (frozen detectors, data/findings.csv), up to 4 flagged
sources are drawn with random.Random(4403) from the sorted labels; the alphabetically first address
carrying each is read with gen_getContractCode (hash and rule re-checked). For R03, R04, R08, R09 and R10
the same addresses are also read with gen_getContractSchema. Raw replies go to data/raw/live/; the
committed summary is data/live.csv (address labels only). Needs eth_utils for EIP-55 addresses; the
first two requests of the run were sent in lower case and returned "not found" (logged, counted).
"""
import base64
import csv
import hashlib
import json
import os
import random
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)
import detectors  # noqa: E402
import detectors_a1  # noqa: E402
import net  # noqa: E402
from eth_utils import to_checksum_address  # studionet address lookups are case-sensitive (EIP-55)

RAW = os.path.join(ROOT, "data", "raw")
SCHEMA_RULES = {"R03", "R04", "R08", "R09", "R10"}


def plan():
    F = list(csv.DictReader(open(os.path.join(ROOT, "data", "findings.csv"))))
    S = {r["label"]: r for r in csv.DictReader(open(os.path.join(ROOT, "data", "sources.csv")))}
    A = list(csv.DictReader(open(os.path.join(ROOT, "data", "addresses.csv"))))
    contracts = json.load(open(os.path.join(RAW, "contracts.json")))
    addr_of_label = {f"A{i + 1:04d}": a for i, a in enumerate(sorted(contracts))}
    first_addr = {}
    for r in A:
        first_addr.setdefault(r["source"], r["address"])
    rnd = random.Random(4403)
    jobs = []
    for rule in detectors.RULES:
        labels = sorted({f["label"] for f in F if f["rule"] == rule})
        if not labels:
            continue
        pick = rnd.sample(labels, min(4, len(labels)))
        for lab in pick:
            funcs = sorted({f["func"] for f in F if f["rule"] == rule and f["label"] == lab})
            al = first_addr[lab]
            jobs.append({"rule": rule, "source": lab, "key": S[lab]["key"], "alabel": al,
                         "address": to_checksum_address(addr_of_label[al]), "funcs": funcs})
    return jobs


def main():
    jobs = plan()
    os.makedirs(os.path.join(RAW, "live"), exist_ok=True)
    out = []
    n_req = sum(1 + (j["rule"] in SCHEMA_RULES) for j in jobs)
    print(f"{len(jobs)} sampled sources, {n_req} requests planned, {net.used()} already used", flush=True)
    for j in jobs:
        row = {"rule": j["rule"], "source": j["source"], "address": j["alabel"], "funcs": " ".join(j["funcs"])}
        cache = os.path.join(RAW, "live", f"{j['alabel']}_code.json")
        if os.path.exists(cache):
            r = json.load(open(cache))
        else:
            try:
                r = net.rpc("gen_getContractCode", [j["address"]], tag=j["alabel"])
            except Exception as e:
                r = {"transport_error": str(e)[:200]}
            json.dump(r, open(cache, "w"))
        code = base64.b64decode(r["result"]).decode("utf-8", "replace") if r.get("result") else None
        if code is not None:
            key16 = hashlib.sha256(code.encode()).hexdigest()[:16]
            lf = code.replace("\r\n", "\n")
            row["code_fetched"] = 1
            row["same_hash"] = int(key16 == j["key"] or hashlib.sha256(lf.encode()).hexdigest()[:16] == j["key"])
            row["fires_frozen"] = int(j["rule"] in detectors.rules_hit(lf))
            row["fires_a1"] = int(j["rule"] in detectors_a1.rules_hit(lf))
        else:
            row.update({"code_fetched": 0, "same_hash": "", "fires_frozen": "", "fires_a1": ""})
        row["schema"] = ""
        if j["rule"] in SCHEMA_RULES:
            cache = os.path.join(RAW, "live", f"{j['alabel']}_schema.json")
            if os.path.exists(cache):
                s = json.load(open(cache))
            else:
                try:
                    s = net.rpc("gen_getContractSchema", [j["address"]], tag=j["alabel"])
                except Exception as e:
                    s = {"transport_error": str(e)[:200]}
                json.dump(s, open(cache, "w"))
            res = s.get("result")
            if isinstance(res, dict):
                methods = res.get("methods", {})
                parts = []
                for fn in j["funcs"]:
                    m = methods.get(fn)
                    if m is None:
                        parts.append(f"{fn}:absent")
                    else:
                        parts.append(f"{fn}:present,readonly={m.get('readonly')},payable={m.get('payable')},ret={json.dumps(m.get('ret'), sort_keys=True)}")
                row["schema"] = "; ".join(parts)
            else:
                msg = json.dumps(s.get("error") or s.get("transport_error"))
                m = re.search(r"'(:(?:latest|test) runner used in non-debug mode, this is not allowed)'", msg)
                t = re.search(r"type is not supported.{0,40}?<class \\+'(\w+)\\+'>", msg)
                cls = m.group(1) if m else (f"schema: type {t.group(1)} is not supported" if t else "other")
                v = re.search(r"'version': '([^']+)'", msg)
                row["schema"] = "error: " + cls + (f" [genvm {v.group(1)}]" if v else "")
        out.append(row)
        print(row, flush=True)
    cols = ["rule", "source", "address", "funcs", "code_fetched", "same_hash", "fires_frozen", "fires_a1", "schema"]
    with open(os.path.join(ROOT, "data", "live.csv"), "w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=cols)
        w.writeheader()
        w.writerows(out)
    print("requests used in total:", net.used())


if __name__ == "__main__":
    main()
