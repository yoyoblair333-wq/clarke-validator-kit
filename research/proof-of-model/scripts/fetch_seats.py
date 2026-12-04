#!/usr/bin/env python3
"""Re-read saved studionet transactions and keep, per seat, the model label and what
that seat produced: the leader's output text, anything the seat printed, and the LLM
token counts Studio records for it.

    python scripts/fetch_seats.py                 # hashes from earlier studies
    python scripts/fetch_seats.py --probes        # hashes in data/probe_runs.jsonl

Inputs : hash lists of earlier studies in this repository (see HASH_SOURCES) and,
         with --probes, data/probe_runs.jsonl written by run_probes.py.
Outputs: data/seats.jsonl.gz (or data/probe_seats.jsonl.gz), one line per seat that ran.
         data/fetch_log.json (counts of found / not found / errors).

Validator addresses are replaced by stable pseudonyms (V01..V20, by order of first
appearance in the sorted hash list). The address -> pseudonym map is written to
PRIVATE-validator-map.json, which .gitignore excludes. Raw transactions are cached
outside the repository (POM_CACHE, default /tmp/pom/raw) and never committed.

Read-only JSON-RPC (eth_getTransactionByHash), paced to about 3 requests a second,
with exponential back-off on rate limiting (-32029 or HTTP 429).
"""
import argparse, csv, glob, gzip, json, os, re, sys, threading, time, urllib.error, urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

HERE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(HERE))
from pom.decode import decode_result, seat_tokens          # noqa: E402
from pom.labels import family_of, gateway_of               # noqa: E402

RPC = "https://studio.genlayer.com/api"
CACHE = Path(os.environ.get("POM_CACHE", "/tmp/pom/raw"))
PACE_S, WORKERS = 0.5, 4   # each read takes ~3 s server-side: ~1.5 requests/s in total
RESEARCH = HERE.parent
HEX64 = re.compile(r"0x[0-9a-fA-F]{64}")


def rpc(method, params, tries=7):
    body = json.dumps({"jsonrpc": "2.0", "id": 1, "method": method, "params": params}).encode()
    delay = 2.0
    for _ in range(tries):
        try:
            req = urllib.request.Request(RPC, body, {"content-type": "application/json",
                                                     "user-agent": "clarke-validator-kit-research/1.0"})
            with urllib.request.urlopen(req, timeout=40) as r:
                d = json.loads(r.read())
            if (d.get("error") or {}).get("code") == -32029:
                time.sleep(delay); delay *= 2; continue
            return d
        except urllib.error.HTTPError as e:
            if e.code == 429 or e.code >= 500:
                time.sleep(delay); delay *= 2; continue
            raise
        except (urllib.error.URLError, TimeoutError):
            time.sleep(delay); delay *= 2
    return {"error": {"code": "gave_up"}}


def study_hashes():
    """Transactions of earlier studies in which at least one seat called an LLM.

    ai-monoculture/data/seats.jsonl already re-read every hash those studies saved
    (906 transactions from 10 study folders) and kept, per seat, the LLM labels billed.
    Only transactions with an LLM call can carry a model fingerprint, so only those are
    fetched again (527 of 906), which keeps the load on the shared RPC small."""
    seen = {}
    for line in open(RESEARCH / "ai-monoculture" / "data" / "seats.jsonl"):
        t = json.loads(line)
        if any(s.get("llm_labels_used") for r in t["rounds"] for s in r["leader"] + r["validators"]):
            seen.setdefault(t["hash"].lower(), t["source"])
    return sorted(seen.items(), key=lambda kv: (kv[1], kv[0]))


def node_label(nc):
    nc = nc if isinstance(nc, dict) else {}
    if "primary_model" in nc:
        p = nc.get("primary_model") or {}
        return nc.get("address"), p.get("model"), p.get("provider"), (p.get("plugin_config") or {}).get("api_url")
    return nc.get("address"), nc.get("model"), nc.get("provider"), (nc.get("plugin_config") or {}).get("api_url")


ADDR40 = re.compile(r"0x[0-9a-fA-F]{40}(?![0-9a-fA-F])")


def redact(text):
    """Account addresses inside output text (e.g. a contract's stored 'creator') -> placeholder."""
    return ADDR40.sub("0x<address>", text) if isinstance(text, str) else text


def seats_of(tx, source, pseud):
    """One record per seat that actually ran (idle / cancelled seats are dropped)."""
    out = []
    calldata = tx.get("data") or {}
    group = json.dumps(calldata, sort_keys=True)[:4000]
    import hashlib
    gid = hashlib.sha256((str(tx.get("to_address")) + group).encode()).hexdigest()[:16]
    for ri, cr in enumerate((tx.get("consensus_history") or {}).get("consensus_results") or []):
        leaders = cr.get("leader_result") or []
        leaders = [leaders] if isinstance(leaders, dict) else leaders
        for rec in list(leaders) + list(cr.get("validator_results") or []):
            if rec.get("vote") in ("idle",):
                continue
            addr, label, provider, url = node_label(rec.get("node_config"))
            if not addr or not label:
                continue
            g = rec.get("genvm_result") or {}
            tin, tout, billed = seat_tokens(rec)
            text = decode_result(rec.get("result")) if rec.get("mode") == "leader" else None
            out.append({
                "tx": tx.get("hash"), "source": source, "round": ri, "mode": rec.get("mode"),
                "vid": pseud(addr), "label": label, "family": family_of(label),
                "gateway": gateway_of(provider, url), "vote": rec.get("vote"),
                "execution_result": rec.get("execution_result"),
                "tokens_in": tin, "tokens_out": tout, "billed_label": billed,
                "text": redact(text), "stdout": redact((g.get("stdout") or "")[:20000] or None),
                "prompt_group": gid, "processing_ms": rec.get("processing_time"),
                "created_at": tx.get("created_at"),
            })
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--probes", action="store_true")
    ap.add_argument("--cache-only", action="store_true",
                    help="use only transactions already in POM_CACHE (no RPC); counts the rest as not fetched")
    a = ap.parse_args()
    CACHE.mkdir(parents=True, exist_ok=True)
    if a.probes:
        runs = [json.loads(l) for l in open(HERE / "data" / "probe_runs.jsonl") if l.strip()]
        items = [(r["tx"].lower(), "proof-of-model/probes:" + r["battery"]) for r in runs if r.get("tx")]
        out_p = HERE / "data" / "probe_seats.jsonl.gz"
    else:
        items = study_hashes()
        out_p = HERE / "data" / "seats.jsonl.gz"
    mapp = HERE / "PRIVATE-validator-map.json"
    amap = json.loads(mapp.read_text()) if mapp.exists() else {}
    lock = threading.Lock()

    def pseud(addr):
        k = addr.lower()
        with lock:
            if k not in amap:
                amap[k] = f"V{len(amap) + 1:02d}"
            return amap[k]

    log = {"requested": len(items), "found": 0, "not_found": 0, "errors": 0}
    print(len(items), "hashes", flush=True)

    def fetch(item):
        h, src = item
        cp = CACHE / f"{h}.json"
        if cp.exists():
            return h, src, json.loads(cp.read_text())
        if a.cache_only:
            return h, src, "SKIP"
        d = rpc("eth_getTransactionByHash", [h])
        time.sleep(PACE_S)
        r = d.get("result")
        if r is not None:
            cp.write_text(json.dumps(r))
        elif not d.get("error"):
            cp.write_text("null")
        return h, src, (r if r is not None else ("ERR" if d.get("error") else None))

    with ThreadPoolExecutor(WORKERS) as ex:
        results = list(ex.map(fetch, items))
    rows = []
    for h, src, r in results:            # pseudonyms assigned in hash-list order: reproducible
        if r == "SKIP":
            log["not_fetched"] = log.get("not_fetched", 0) + 1
        elif r == "ERR":
            log["errors"] += 1
        elif not r or not r.get("consensus_history"):
            log["not_found"] += 1
        else:
            log["found"] += 1
            rows += seats_of(r, src, pseud)
    with gzip.open(out_p, "wt") as f:
        for s in rows:
            f.write(json.dumps(s, separators=(",", ":")) + "\n")
    mapp.write_text(json.dumps(amap, indent=1))
    log["seats"] = len(rows)
    (HERE / "data" / ("probe_fetch_log.json" if a.probes else "fetch_log.json")).write_text(json.dumps(log, indent=1))
    print(log)


if __name__ == "__main__":
    main()
