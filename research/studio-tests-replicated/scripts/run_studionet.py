"""Integration arm on studionet (rule R6 in PREREG.md). Run ONLY when the studionet slot is free.

/tmp/w71/venv-integ/bin/python -I scripts/run_studionet.py [--dry-run]   (needs the integration venv: eth_account)

1. Starts scripts/txproxy.py (cap 40 transactions, admin methods blocked) in front of studionet.
2. Loads the study key (role "studio-tests" in ~/.config/glkit/keys.json; created if missing, never printed)
   and writes a gltest.config.yaml into the Studio checkout (outside this repository; deleted at the end).
3. Funds the study key once with sim_fundAccount through the proxy (counted as 1 transaction).
4. Runs each test of prereg/studionet_plan.A3.json (the frozen plan with class-qualified node ids, amendment A3) alone, in order, with the CI gltest flags, sequentially:
   gltest --contracts-dir . --network studionet --rpc-url PROXY --default-wait-retries 140 ID -svv --junitxml ...
   TEST_JSONRPC_URL=PROXY, TEST_WITH_MOCK_LLMS=false. A test is skipped (recorded "not_run_budget") when the
   transactions already sent plus its projected writes would exceed 40.
5. Writes data/integration/studionet/summary.json.
"""
import json
import os
import subprocess
import sys
import time
import urllib.request

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
W = os.environ.get("W71", "/tmp/w71")
STUDIO = os.environ.get("STUDIO", W + "/genlayer-studio")
VINTEG = os.environ.get("VINTEG", W + "/venv-integ")
KEYS = os.environ.get("GLKIT_KEYS") or os.path.expanduser("~/.config/glkit/keys.json")
ROLE = "studio-tests"
UPSTREAM = "https://studio.genlayer.com/api"
PORT = 4271
PROXY = f"http://127.0.0.1:{PORT}/api"
OUT = os.path.join(HERE, "data", "integration", os.environ.get("STUDIONET_OUT", "studionet"))
CAP = int(os.environ.get("STUDIONET_TX_CAP", "40"))          # A5 re-run: 40 minus the transactions already sent
ONLY = [int(x) for x in os.environ.get("STUDIONET_ONLY", "").split(",") if x]  # A5: plan positions to run
FUND = os.environ.get("STUDIONET_FUND", "1") == "1"


def load_key():
    from eth_account import Account
    keys = json.load(open(KEYS)) if os.path.exists(KEYS) else {}
    if ROLE not in keys:
        keys[ROLE] = Account.create().key.hex()
        tmp = KEYS + ".tmp"
        with open(tmp, "w") as f:
            json.dump(keys, f)
        os.chmod(tmp, 0o600)
        os.replace(tmp, KEYS)
    k = keys[ROLE]
    return k if k.startswith("0x") else "0x" + k


def post(path, obj):
    r = urllib.request.Request(f"http://127.0.0.1:{PORT}{path}", data=json.dumps(obj).encode(), method="POST",
                               headers={"Content-Type": "application/json"})
    return json.loads(urllib.request.urlopen(r, timeout=180).read())


def stats():
    return json.loads(urllib.request.urlopen(f"http://127.0.0.1:{PORT}/_stats", timeout=10).read())


def main():
    dry = "--dry-run" in sys.argv
    plan = json.load(open(os.path.join(HERE, "prereg", "studionet_plan.A3.json")))
    if dry:
        for t in plan["tests"]:
            print(t["projected_writes"], t["id"])
        return
    os.makedirs(OUT, exist_ok=True)
    proxy = subprocess.Popen([sys.executable, "-I", os.path.join(HERE, "scripts", "txproxy.py"), "--upstream", UPSTREAM,
                              "--port", str(PORT), "--log", os.path.join(OUT, "proxy.jsonl"), "--tx-cap", str(CAP)])
    cfg = os.path.join(STUDIO, "gltest.config.yaml")
    summary = {"started": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), "tests": []}
    try:
        time.sleep(1.5)
        key = load_key()
        from eth_account import Account
        addr = Account.from_key(key).address
        with open(cfg, "w") as f:
            f.write(f"networks:\n  default: studionet\n  studionet:\n    accounts:\n      - \"{key}\"\n    from: \"{key}\"\n")
        os.chmod(cfg, 0o600)
        if FUND:
            post("/_label", {"label": "setup:fund"})
            fund = post("/api", {"jsonrpc": "2.0", "id": 1, "method": "sim_fundAccount", "params": [addr, 10 ** 20]})
            summary["fund_ok"] = "result" in fund
            time.sleep(20)
        env = dict(os.environ, TEST_JSONRPC_URL=PROXY, TEST_WITH_MOCK_LLMS="false", PYTHONPATH=STUDIO,
                   PATH=os.path.join(VINTEG, "bin") + ":" + os.environ["PATH"])
        for i, t in enumerate(plan["tests"]):
            if ONLY and i + 1 not in ONLY:
                continue
            sent = stats()["tx"]
            row = {"n": i + 1, "id": t["id"], "projected_writes": t["projected_writes"], "tx_before": sent}
            if sent + t["projected_writes"] > CAP:
                row["status"] = "not_run_budget"
                summary["tests"].append(row)
                continue
            post("/_label", {"label": t["id"]})
            junit = os.path.join(OUT, f"t{i + 1:02d}.xml")
            t0 = time.time()
            with open(os.path.join(OUT, f"t{i + 1:02d}.log"), "w") as log:
                rc = subprocess.call(["gltest", "--contracts-dir", ".", "--network", "studionet", "--rpc-url", PROXY,
                                      "--default-wait-retries", "140", t["id"], "-svv", "-p", "no:cacheprovider",
                                      f"--junitxml={junit}"], cwd=STUDIO, env=env, stdout=log, stderr=subprocess.STDOUT,
                                     timeout=1800)
            row.update(status="ran", exit=rc, seconds=round(time.time() - t0), tx_after=stats()["tx"])
            summary["tests"].append(row)
            json.dump(summary, open(os.path.join(OUT, "summary.json"), "w"), indent=1)
    finally:
        summary["final_stats"] = stats() if proxy.poll() is None else None
        summary["finished"] = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
        json.dump(summary, open(os.path.join(OUT, "summary.json"), "w"), indent=1)
        proxy.terminate()
        if os.path.exists(cfg):
            os.remove(cfg)


if __name__ == "__main__":
    main()
