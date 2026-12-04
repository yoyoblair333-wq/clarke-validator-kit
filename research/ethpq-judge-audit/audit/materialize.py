"""Turn the content-addressed fetch cache into the shipped raw-data folder.

* index.json, policy/deployment files, PR lists and contract sources are shipped byte-for-byte
  (their SHA-256 equals the fetch-log SHA-256).
* Evidence reports (up to 2 MB each, mostly duplicated calldata and fee bookkeeping) are
  shipped TRIMMED by trim_report(): a deterministic projection that keeps every field this
  audit reads. The fetch log keeps the SHA-256 of each full body; `verify.py --full-cache DIR`
  re-trims the full bodies and checks the shipped files byte-for-byte.
"""
import gzip
import json
import os
import shutil
import sys
from pathlib import Path
from urllib.parse import urlparse

HERE = Path(__file__).resolve().parent.parent
RAW = HERE / "data" / "raw"
CACHE = Path(os.environ.get("ETHPQ_FULL_CACHE", "/tmp/ethpqaudit/fullcache"))

KEEP_RECEIPT = ["hash", "statusName", "result_name", "txExecutionResultName", "appealed", "appeal_failed",
                "appeal_undetermined", "rotation_count", "num_of_rounds", "last_round", "leader_timeout_validators",
                "appeal_validators_timeout", "appeal_leader_timeout", "created_at", "created_timestamp",
                "timestamp_awaiting_finalization", "last_vote_timestamp", "num_of_initial_validators", "lifecycle",
                "leader_only", "config_rotation_rounds", "from_address", "to_address"]
KEEP_SEAT = ["mode", "vote", "execution_result", "processing_time", "nondet_disagree"]


def trim_receipt(rc):
    if not isinstance(rc, dict):
        return rc
    out = {k: rc.get(k) for k in KEEP_RECEIPT if k in rc}
    ch = rc.get("consensus_history")
    if isinstance(ch, dict):
        res = []
        for cr in ch.get("consensus_results") or []:
            leaders = []
            for s in cr.get("leader_result") or []:
                t = {k: s.get(k) for k in KEEP_SEAT if k in s}
                if s.get("mode") == "leader":
                    t["result"] = s.get("result")  # the leader's proposed verdict (genvm calldata, base64)
                leaders.append(t)
            res.append({"consensus_round": cr.get("consensus_round"), "monitoring": cr.get("monitoring"),
                         "status_changes": cr.get("status_changes"), "leader_result": leaders,
                         "validator_results": [{k: s.get(k) for k in KEEP_SEAT if k in s} for s in cr.get("validator_results") or []]})
        out["consensus_history"] = {"consensus_results": res}
    return out


def trim_report(d):
    out = {k: v for k, v in d.items() if k not in ("transactions", "evidenceJSON", "attestation")}
    out["transactions"] = {}
    for name, tx in (d.get("transactions") or {}).items():
        intent = tx.get("intent") or {}
        out["transactions"][name] = {"hash": tx.get("hash"), "method": intent.get("method"),
                                     "receipt": trim_receipt(tx.get("receipt"))}
    return out


def canon(obj):
    return (json.dumps(obj, sort_keys=True, separators=(",", ":"), ensure_ascii=False) + "\n").encode()


def gz_write(path, body):
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "wb") as f:
        with gzip.GzipFile(fileobj=f, mode="wb", mtime=0, compresslevel=9, filename="") as g:
            g.write(body)


def body_of(sha):
    for d in (RAW / "http", CACHE):
        p = d / (sha + ".gz")
        if p.exists():
            return gzip.open(p).read()
    raise FileNotFoundError(sha)


def target_for(url):
    u = urlparse(url)
    parts = u.path.strip("/").split("/")
    if u.netloc == "raw.githubusercontent.com":
        track, branch, rest = parts[1], parts[2], parts[3:]
        if branch == "evidence" and rest == ["index.json"]:
            return RAW / "index" / f"{track}.json", "copy"
        if branch == "evidence" and rest[0] == "reports":
            return RAW / "reports" / track / (rest[-1].replace(".json", "") + ".json.gz"), "trim"
        if branch == "main":
            return RAW / "policy" / track / rest[-1], "copy"
    if u.netloc == "api.github.com":
        page = u.query.split("page=")[-1]
        return RAW / "pulls" / f"{parts[2]}-page{page}.json", "copy"
    if u.netloc == "github.com" and "pnp.fun" in parts:
        commit = parts[3]
        return RAW / "src" / f"{commit[:12]}-{parts[-1]}", "copy"
    return None, None


def main():
    log = json.loads((RAW / "fetch_log.json").read_text())
    shipped = []
    for e in log.get("sources", []) + log.get("http", []):
        if e.get("status") != 200 or not e.get("sha256"):
            continue
        tgt, how = target_for(e["url"])
        if tgt is None:
            continue
        body = body_of(e["sha256"])
        if how == "copy":
            tgt.parent.mkdir(parents=True, exist_ok=True)
            tgt.write_bytes(body)
        else:
            gz_write(tgt, canon(trim_report(json.loads(body))))
        shipped.append({"url": e["url"], "full_sha256": e["sha256"], "file": str(tgt.relative_to(HERE)), "transform": how})
    (RAW / "shipped.json").write_text(json.dumps(shipped, indent=1, sort_keys=True) + "\n")
    # move the full-body cache out of the shipped folder
    if (RAW / "http").exists() and "--keep-cache" not in sys.argv:
        CACHE.mkdir(parents=True, exist_ok=True)
        for p in (RAW / "http").iterdir():
            shutil.move(str(p), CACHE / p.name)
        (RAW / "http").rmdir()
    print(len(shipped), "files")


if __name__ == "__main__":
    main()
