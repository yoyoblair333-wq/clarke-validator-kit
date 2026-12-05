"""Two-endpoint JSON-RPC conformance check (standard library only), for CI.

Sends the same protocol-layer requests to a reference node (a Studio localnet, or studionet) and to GLSim, normalises
both answers with the frozen rules in ../verify.py (PREREG.md N1-N8) and prints one line per scenario. Exit status 1
if any scenario differs at or above --fail-on (default HIGH).

python3 -I glconform.py --reference http://127.0.0.1:4000/api --candidate http://127.0.0.1:4100/api [--fail-on MEDIUM]
                        [--json report.json] [--known known_gaps.json]

--known lists scenario ids that are expected to differ (documented gaps); they are reported but do not fail the run.
No transactions are sent; only reads, error paths and method-coverage probes.
"""
import argparse
import importlib.util
import json
import os
import sys
import urllib.error
import urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
spec = importlib.util.spec_from_file_location("glconform_rules", os.path.join(HERE, "..", "verify.py"))
rules = importlib.util.module_from_spec(spec)
spec.loader.exec_module(rules)

FRESH = "0xC0dE360000000000000000000000000000000000"
NOBODY = "0xdEDEDEDEdEdEdEDedEDeDedEdEdeDedEdEDedEdE"
UNKNOWN = "0x" + "ab" * 32
SCENARIOS = [
    ("R01", "eth_chainId", []), ("R02", "eth_getBalance", [FRESH, "latest"]), ("R03", "net_version", []),
    ("R04", "eth_blockNumber", []), ("R05", "eth_gasPrice", []), ("R06", "eth_estimateGas", [{}]),
    ("R07", "eth_getTransactionCount", [FRESH, "latest"]), ("R08", "eth_getBlockByNumber", ["latest", False]),
    ("R09", "sim_getFeeConfig", []), ("R10", "glc_noSuchMethod", []), ("R11", None, "{"),
    ("R12", None, {"id": 1, "method": "eth_chainId", "params": []}),
    ("R13", None, [{"jsonrpc": "2.0", "id": 1, "method": "eth_chainId", "params": []},
                   {"jsonrpc": "2.0", "id": 2, "method": "eth_blockNumber", "params": []}]),
    ("R14", None, []), ("R15", "eth_getTransactionByHash", [UNKNOWN]), ("R16", "eth_getTransactionReceipt", [UNKNOWN]),
    ("R17", "gen_getTransactionStatus", [UNKNOWN]), ("R18", "gen_getContractSchema", [NOBODY]),
    ("R22", "gen_getContractCode", [NOBODY]), ("R23", "gen_getTransactionLifecycle", [{"txId": UNKNOWN}]),
    ("R24", "gen_estimateLatestAppealCharge", [{"txId": UNKNOWN}]), ("R25", "sim_getTransactionsForAddress", [FRESH]),
    ("R26", "sim_getConsensusContract", ["ConsensusMain"]), ("R28", "sim_cancelTransaction", [UNKNOWN, "0x" + "00" * 65]),
]


def send(url, body):
    data = body.encode() if isinstance(body, str) else json.dumps(body).encode()
    req = urllib.request.Request(url, data=data, method="POST",
                                 headers={"Content-Type": "application/json", "User-Agent": "glconform/1"})
    try:
        with urllib.request.urlopen(req, timeout=60) as r:
            status, txt = r.status, r.read()
    except urllib.error.HTTPError as e:
        status, txt = e.code, e.read()
    try:
        resp = json.loads(txt)
    except Exception:
        resp = {"_raw": txt.decode("utf-8", "replace")}
    return {"http_status": status, "response": resp}


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--reference", required=True)
    p.add_argument("--candidate", required=True)
    p.add_argument("--fail-on", default="HIGH", choices=["HIGH", "MEDIUM", "LOW"])
    p.add_argument("--json")
    p.add_argument("--known")
    a = p.parse_args()
    known = set(json.load(open(a.known))) if a.known else set()
    report, failing = [], 0
    for sid, method, params in SCENARIOS:
        body = params if method is None else {"jsonrpc": "2.0", "id": 1, "method": method, "params": params}
        ref, cand = send(a.reference, body), send(a.candidate, body)
        diffs = rules.compare_env(rules.norm_envelope(cand, method), rules.norm_envelope(ref, method))
        sev = rules.summarise(diffs)
        bad = sev is not None and rules.ORDER[sev] >= rules.ORDER[a.fail_on] and sid not in known
        failing += bad
        report.append({"id": sid, "method": method, "severity": sev, "known_gap": sid in known,
                       "diffs": [{"path": d[0], "kind": d[1], "candidate": d[2], "reference": d[3], "sev": rules.severity(d)}
                                 for d in diffs]})
        first = diffs[0] if diffs else None
        print(f"{'FAIL' if bad else 'ok  '} {sid} {method or 'raw'}: {sev or 'match'}"
              + (f"  {first[0]} {first[1]}" if first else "") + ("  (known gap)" if sid in known else ""))
    if a.json:
        json.dump(report, open(a.json, "w"), indent=1)
    print(f"{len(SCENARIOS) - failing}/{len(SCENARIOS)} within tolerance")
    sys.exit(1 if failing else 0)


if __name__ == "__main__":
    main()
