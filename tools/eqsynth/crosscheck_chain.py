#!/usr/bin/env python3
"""Second, independent derivation of the live headline numbers: re-read every transaction from
studionet itself (read-only eth_getTransactionByHash, no transaction is sent) and recount.

Shares no code with eqsynth/ or verify.py. Inputs: the hash list in data/live/run.json and the
expected outcome of each mutation from specs/*.yaml. Output: data/chain_reread.json with the counts
and, for each, whether it equals data/summary.json.

    python3 crosscheck_chain.py            network: at most 20 requests a minute, custom User-Agent
    python3 crosscheck_chain.py --offline  only compare the saved data/chain_reread.json with summary.json
"""
import json
import os
import sys
import time
import urllib.request

ROOT = os.path.dirname(os.path.abspath(__file__))
RPC = "https://studio.genlayer.com/api"
UA = "clarke-validator-kit/eqsynth-1.0 (chain re-read; read-only)"
OUT = os.path.join(ROOT, "data", "chain_reread.json")


def get(h):
    body = json.dumps({"jsonrpc": "2.0", "id": 1, "method": "eth_getTransactionByHash", "params": [h]}).encode()
    for i in range(6):
        try:
            req = urllib.request.Request(RPC, data=body, headers={"Content-Type": "application/json", "User-Agent": UA})
            with urllib.request.urlopen(req, timeout=60) as r:
                j = json.loads(r.read())
            if "result" in j:
                return j["result"]
        except Exception:  # noqa: BLE001
            pass
        time.sleep(10 * (i + 1))
    raise RuntimeError("could not read " + h)


def leader_mut(b64):
    """The leader returns one string (calldata: uleb128(len << 3 | 4) + UTF-8), a JSON object with "mut"."""
    import base64
    if not b64:
        return None
    b = base64.b64decode(b64)
    if b[0] != 0:
        return "leader_error"
    pos, code, shift = 1, 0, 0
    while True:
        x = b[pos]
        pos += 1
        code |= (x & 0x7F) << shift
        shift += 7
        if not x & 0x80:
            break
    if code & 7 != 4:
        return None
    return json.loads(b[pos:pos + (code >> 3)].decode("utf-8")).get("mut")


def fetch():
    run = json.load(open(os.path.join(ROOT, "data", "live", "run.json"), encoding="utf-8"))
    rows = []
    for key, rec in sorted(run["txs"].items()):
        t = get(rec["tx"])
        time.sleep(3.1)                              # <= 20 requests a minute
        lr = (t.get("consensus_data") or {}).get("leader_receipt")
        lr = lr[0] if isinstance(lr, list) and lr else lr
        rows.append({"key": key, "tx": rec["tx"], "status": t.get("status"), "result_name": t.get("result_name"),
                     "to": (t.get("to_address") or "").lower(), "leader_mut": leader_mut((lr or {}).get("result"))})
    dep = get(run["contract"]["tx"])
    return {"read_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), "rpc": RPC,
            "deploy": {"tx": run["contract"]["tx"], "result_name": dep.get("result_name")}, "rows": rows}


def count(data):
    import yaml
    expect = {}
    for fn in os.listdir(os.path.join(ROOT, "specs")):
        s = yaml.safe_load(open(os.path.join(ROOT, "specs", fn), encoding="utf-8"))
        for m in s["live"]["mutations"]:
            expect[(s["name"], m["id"])] = m["expect"]
    c = {}
    for r in data["rows"]:
        intent, comp, mid = r["key"].split("|")
        acc = r["result_name"] == "MAJORITY_AGREE"
        if mid.startswith("H"):
            k = "honest_accepted"
        else:
            if r["leader_mut"] != "ok":
                continue
            k = "reject_expected_accepted" if expect[(intent, mid)] == "reject" else "accept_expected_accepted"
        a = c.setdefault(comp, {}).setdefault(k, [0, 0])
        a[0] += acc
        a[1] += 1
    return c


def compare(c):
    S = json.load(open(os.path.join(ROOT, "data", "summary.json"), encoding="utf-8"))["live"]
    out = []
    for comp in ("eqsynth", "naive"):
        for k, src in (("honest_accepted", S["honest"][comp]["accepted"]),
                       ("reject_expected_accepted", S["mutations"][comp]["reject_expected_accepted"]),
                       ("accept_expected_accepted", S["mutations"][comp]["accept_expected_accepted"])):
            chain = c.get(comp, {}).get(k, [0, 0])
            out.append({"comparator": comp, "metric": k, "chain_reread": chain, "summary": [src["k"], src["n"]],
                        "agree": chain == [src["k"], src["n"]]})
    return out


def main():
    if "--offline" in sys.argv and os.path.exists(OUT):
        data = json.load(open(OUT, encoding="utf-8"))
    else:
        data = fetch()
    data["counts"] = count(data)
    data["comparison"] = compare(data["counts"])
    data["all_agree"] = all(x["agree"] for x in data["comparison"])
    with open(OUT, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=1, sort_keys=True)
        f.write("\n")
    for x in data["comparison"]:
        print("%-8s %-26s chain %-8s summary %-8s %s" % (x["comparator"], x["metric"], x["chain_reread"], x["summary"],
                                                           "agree" if x["agree"] else "DIFFER"))
    return 0 if data["all_agree"] else 1


if __name__ == "__main__":
    sys.exit(main())
