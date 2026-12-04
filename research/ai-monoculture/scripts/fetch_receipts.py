"""Re-read saved studionet transactions and keep, per seat, who voted, how,
and with which model label.

Input:  data/source_tx_hashes.csv (from find_tx_hashes.py).
Output: data/seats.jsonl, one line per transaction (see README, "Data").
        data/fetch_log.json, counts of found / not found / errors.

Read-only JSON-RPC (eth_getTransactionByHash) against studionet, paced to
at most about 3 requests a second (3 workers), with exponential back-off on rate limiting
(-32029 or HTTP 429). Already-fetched hashes are skipped, so it resumes.
"""
import csv, json, sys, threading, time, urllib.request, urllib.error
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

HERE = Path(__file__).resolve().parent.parent
RPC = "https://studio.genlayer.com/api"
PACE_S = 0.65   # per worker; 3 workers keep the total well under 100 requests a minute
WORKERS = 3


def rpc(method, params, tries=6):
    body = json.dumps({"jsonrpc": "2.0", "id": 1, "method": method, "params": params}).encode()
    delay = 2.0
    for _ in range(tries):
        try:
            req = urllib.request.Request(RPC, body, {"content-type": "application/json", "user-agent": "clarke-validator-kit-research/1.0"})
            with urllib.request.urlopen(req, timeout=40) as r:
                d = json.loads(r.read())
            err = d.get("error")
            if err and err.get("code") == -32029:
                time.sleep(delay); delay *= 2; continue
            return d
        except urllib.error.HTTPError as e:
            if e.code == 429 or e.code >= 500:
                time.sleep(delay); delay *= 2; continue
            raise
        except (urllib.error.URLError, TimeoutError):
            time.sleep(delay); delay *= 2
    return {"error": {"code": "gave_up"}}


def label_of(nc):
    """Model label, provider and fallback of a seat's node_config.

    Two shapes occur: a flat validator record (seats that were cancelled), and
    one with primary_model / secondary_model (seats that ran)."""
    if not isinstance(nc, dict):
        return {}
    if "primary_model" in nc:
        p = nc.get("primary_model") or {}
        s = nc.get("secondary_model") or {}
        return {"address": nc.get("address"), "label": p.get("model"), "provider": p.get("provider"),
                "secondary_label": s.get("model"), "fallback_validator": p.get("fallback_validator")}
    return {"address": nc.get("address"), "label": nc.get("model"), "provider": nc.get("provider"),
            "secondary_label": None, "fallback_validator": nc.get("fallback_validator")}


def seat(rec):
    nc = label_of(rec.get("node_config"))
    llm = ((rec.get("execution_stats") or {}).get("llm") or {}).get("tokens") or {}
    used = sorted({k.split("/", 1)[1] if "/" in k else k for k in llm})
    g = rec.get("genvm_result") or {}
    err = g.get("error_code") or None
    desc = (g.get("error_description") or g.get("raw_error") or "")
    desc = desc if isinstance(desc, str) else json.dumps(desc)
    return {**nc, "mode": rec.get("mode"), "vote": rec.get("vote"),
            "genvm_error_code": err, "genvm_error": desc[:160] or None,
            "execution_result": rec.get("execution_result"),
            "processing_time_ms": rec.get("processing_time"), "llm_labels_used": used}


def trim(tx, source):
    rounds = []
    for cr in ((tx.get("consensus_history") or {}).get("consensus_results") or []):
        leaders = cr.get("leader_result") or []
        if isinstance(leaders, dict):
            leaders = [leaders]
        rounds.append({"consensus_round": cr.get("consensus_round"),
                       "leader": [seat(x) for x in leaders],
                       "validators": [seat(x) for x in (cr.get("validator_results") or [])]})
    return {"hash": tx.get("hash"), "source": source, "created_at": tx.get("created_at"),
            "status": tx.get("status"), "result_name": tx.get("result_name"),
            "execution_mode": tx.get("execution_mode"), "leader_only": tx.get("leader_only"),
            "num_of_initial_validators": tx.get("num_of_initial_validators"),
            "appealed": tx.get("appealed"), "rounds": rounds}


def main():
    hashes = []
    for name in ("source_tx_hashes.csv",):
        p = HERE / "data" / name
        if p.exists():
            with p.open() as f:
                for row in csv.DictReader(f):
                    hashes.append((row["hash"], row.get("first_seen_in") or row.get("source") or name))
    out = HERE / "data" / "seats.jsonl"
    done = set()
    if out.exists():
        done = {json.loads(l)["hash"].lower() for l in out.read_text().splitlines() if l.strip()}
    logp = HERE / "data" / "fetch_log.json"
    log = json.loads(logp.read_text()) if logp.exists() else {"found": 0, "not_found": [], "errors": []}
    pending = [(h, s) for h, s in hashes if h.lower() not in done and h not in log["not_found"]]
    print(f"{len(hashes)} hashes, {len(done)} already fetched, {len(pending)} to read", flush=True)
    lock = threading.Lock()
    counter = [0]

    def work(item):
        h, src = item
        d = rpc("eth_getTransactionByHash", [h])
        time.sleep(PACE_S)
        r = d.get("result")
        with lock:
            if r and r.get("consensus_history"):
                f.write(json.dumps(trim(r, src), separators=(",", ":")) + "\n"); f.flush()
                log["found"] += 1
            elif d.get("error"):
                log["errors"].append({"hash": h, "error": d.get("error")})
            else:
                log["not_found"].append(h)  # unknown hash, or a tx with no consensus history
            counter[0] += 1
            if counter[0] % 50 == 0:
                print(counter[0], log["found"], len(log["not_found"]), len(log["errors"]), flush=True)
                logp.write_text(json.dumps(log, indent=1))

    with out.open("a") as f, ThreadPoolExecutor(WORKERS) as ex:
        list(ex.map(work, pending))
    logp.write_text(json.dumps(log, indent=1))
    print("done", log["found"], len(log["not_found"]), len(log["errors"]))


if __name__ == "__main__":
    sys.exit(main())
