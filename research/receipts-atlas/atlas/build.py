"""Build the receipts atlas: every studionet transaction this kit saved, de-duplicated, one row per
transaction, round and seat.  Reads other studies' folders read-only.

    python -m atlas.build            -> data/atlas.sqlite(.gz), data/atlas_{tx,rounds,seats,sources}.csv.gz,
                                        data/field_coverage.json, data/inputs.json
"""
import csv
import gzip
import hashlib
import io
import json
import os
import sqlite3
import sys
from collections import Counter, defaultdict

from . import decode as D

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
KIT = os.path.abspath(os.path.join(HERE, "..", ".."))
DATA = os.path.join(HERE, "data")
SCRATCH = os.environ.get("ATLAS_SCRATCH", "/tmp/atlas")

# Studies that re-read other studies' transactions (their copies are not where the transaction came from)
RE_READERS = ("research/ai-monoculture", "research/proof-of-model", "research/verdict-cost",
              "tools/preflight", "tools/ai-audit-trail", "tools/glv-llmcost", "research/consensus-verified-research")

TX_COLS = ["hash", "origin_study", "studies", "n_files", "kind", "contract", "sender", "tx_type", "created_at",
           "created_ts", "accepted_ts", "finalized_ts", "status", "result_name", "exec_result", "rotation_count",
           "n_rounds", "appealed", "leader_only", "n_initial_validators", "deposit", "execution_consumed",
           "leader_timeunits", "validator_timeunits", "n_seats", "llm_seats", "tokens_in", "tokens_out",
           "final_agree", "final_disagree", "final_timeout", "final_idle", "final_other", "seat_source_kind"]
ROUND_COLS = ["hash", "round_idx", "label", "n_seats", "agree", "disagree", "timeout", "idle", "other",
              "leader_address", "leader_family", "leader_billed_family", "pending_ts", "accepted_ts", "round_seconds"]
SEAT_COLS = ["hash", "round_idx", "seat_idx", "role", "address", "configured_model", "family", "maker", "provider",
             "billed_node", "billed_model", "billed_family", "borrowed", "tokens_in", "tokens_out", "vote",
             "execution_result", "processing_ms"]
SOURCE_COLS = ["hash", "path", "study", "kind"]


def sha256_file(p):
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for b in iter(lambda: f.read(1 << 20), b""):
            h.update(b)
    return h.hexdigest()


def rel(p):
    return os.path.relpath(p, KIT).replace("\\", "/")


# The kit changes while studies are written, so the atlas reads one pinned commit through git, never the
# working tree. Override with ATLAS_REF to rebuild from another commit.
REF = os.environ.get("ATLAS_REF", "8fded9a3951704950445eb0dfa40aa9c78d10746")
SELF = "research/receipts-atlas/"


def git_blobs(ref=REF, kit=KIT):
    """Yield (path, bytes) for every candidate file at `ref`, in path order, via one `git cat-file --batch`."""
    import subprocess
    ls = subprocess.run(["git", "-C", kit, "ls-tree", "-r", "-l", ref], check=True, capture_output=True).stdout.decode()
    want = []
    for line in ls.splitlines():
        meta, path = line.split("\t", 1)
        _, typ, sha, size = meta.split()
        if typ == "blob" and not path.startswith(SELF) and D.is_candidate(path, int(size) if size.isdigit() else 0):
            want.append((path, sha))
    want.sort()
    proc = subprocess.Popen(["git", "-C", kit, "cat-file", "--batch"], stdin=subprocess.PIPE, stdout=subprocess.PIPE)
    try:
        for path, sha in want:
            proc.stdin.write((sha + "\n").encode())
            proc.stdin.flush()
            header = proc.stdout.readline().decode().split()
            n = int(header[2])
            data = proc.stdout.read(n)
            proc.stdout.read(1)
            yield path, data
    finally:
        proc.stdin.close()
        proc.wait()


def collect(ref=REF, kit=KIT):
    """-> (records by hash: list of (path, normal form)), inputs [{path, sha256, bytes, records}]"""
    by_hash = defaultdict(list)
    seat_rows = defaultdict(lambda: defaultdict(list))
    inputs = []
    for rp, blob in git_blobs(ref, kit):
        if D.TESTNET_PATH.search(rp):
            continue
        n = 0
        for obj in D.objects_from_bytes(rp, blob):
            hint = D.network_hint(obj)
            if hint is False:
                continue
            for typ, h, rec in D.find_records(obj):
                if typ == "seat":
                    seat_rows[rp][h].append(rec)
                    n += 1
                    continue
                nt = D.normalize_tx(rec)
                nt["net_hint"] = hint
                if nt["hash"] and (nt["kind"] != "none" or nt["result_name"] or nt["status"]):
                    src = rec.get("source") if isinstance(rec.get("source"), str) else None
                    by_hash[h].append((rp, nt, src))
                    n += 1
        if n:
            inputs.append({"path": rp, "sha256": hashlib.sha256(blob).hexdigest(), "bytes": len(blob), "records": n})
    for rp, groups in seat_rows.items():
        for h, rows in groups.items():
            src = next((r.get("source") for r in rows if isinstance(r.get("source"), str)), None)
            by_hash[h].append((rp, D.seat_rows_to_tx(h, rows), src))
    inputs.sort(key=lambda x: x["path"])
    return by_hash, inputs


def studio_addresses(by_hash):
    """Validator addresses seen in full studionet consensus histories: the studionet validator set."""
    s = set()
    for recs in by_hash.values():
        for _, nt, _ in recs:
            if nt["kind"] == "raw_history":
                for r in nt["rounds"]:
                    for seat in r["seats"]:
                        if seat["address"]:
                            s.add(seat["address"])
    return s


def is_studionet(recs, studio):
    """Keep a transaction if any copy carries Studio-only fields, or every seat address is a studionet validator."""
    for _, nt, _ in recs:
        if nt["has_history"] or nt["kind"] in ("raw_history", "final_round_only") or nt.get("net_hint"):
            return True
    addrs = {s["address"] for _, nt, _ in recs for r in nt["rounds"] for s in r["seats"] if s["address"]}
    if addrs:
        return addrs <= studio
    # no seat addresses at all: keep only if a copy has Studio's ISO timestamp with an explicit offset
    return any(isinstance(nt["created_at"], str) and nt["created_at"].endswith("+00:00") for _, nt, _ in recs)


def merge(h, recs):
    """Several copies of one transaction -> one record: the richest seats, the first non-null of every field."""
    recs = sorted(recs, key=lambda x: (-x[1]["richness"], -sum(len(r["seats"]) for r in x[1]["rounds"]), x[0]))
    best = recs[0][1]
    out = {k: None for k in TX_COLS}
    for k in TX_COLS:
        if k in best:
            out[k] = best[k]
        if out[k] is None:
            for _, nt, _ in recs[1:]:
                if nt.get(k) is not None:
                    out[k] = nt[k]
                    break
    out["hash"] = h
    studies = sorted({D.study_of(p) for p, _, _ in recs})
    origins = [s for _, _, s in recs if s and "/" in s and s.split("/")[0] in ("research", "tools", "integrations", "contracts")]
    non_reader = [s for s in studies if s not in RE_READERS]
    if non_reader:
        origin = non_reader[0] if len(non_reader) == 1 else sorted(non_reader, key=lambda s: (
            -sum(1 for p, _, _ in recs if D.study_of(p) == s), s))[0]
    elif origins:
        origin = D.study_of(sorted(origins)[0])
    else:
        origin = studies[0]
    out.update({"origin_study": origin, "studies": "|".join(studies), "n_files": len({p for p, _, _ in recs}),
                "kind": best["kind"], "seat_source_kind": best["kind"]})
    # timestamps: take them from any copy (round monitoring may live in a poorer copy)
    for k in ("created_ts", "accepted_ts", "finalized_ts", "created_at"):
        if out.get(k) is None:
            for _, nt, _ in recs:
                if nt.get(k) is not None:
                    out[k] = nt[k]
                    break
    rounds = best["rounds"]
    # a compact copy without seat addresses: borrow addresses from a richer-in-addresses copy of the same round shape
    if rounds and not any(s["address"] for r in rounds for s in r["seats"]):
        for _, nt, _ in recs[1:]:
            if len(nt["rounds"]) == len(rounds) and all(
                    len(a["seats"]) == len(b["seats"]) for a, b in zip(nt["rounds"], rounds)) and any(
                    s["address"] for r in nt["rounds"] for s in r["seats"]):
                for a, b in zip(rounds, nt["rounds"]):
                    for sa, sb in zip(a["seats"], b["seats"]):
                        if sa["role"] == sb["role"] or {sa["role"], sb["role"]} <= {"leader", "leader_check"}:
                            sa["address"] = sa["address"] or sb["address"]
                            sa["configured_model"] = sa["configured_model"] or sb["configured_model"]
                            sa["provider"] = sa["provider"] or sb["provider"]
                break
    # monitoring: if the best copy lacks it, borrow round monitoring from a copy with the same number of rounds
    if rounds and not any(r["monitoring"] for r in rounds):
        for _, nt, _ in recs[1:]:
            if len(nt["rounds"]) == len(rounds) and any(r["monitoring"] for r in nt["rounds"]):
                for a, b in zip(rounds, nt["rounds"]):
                    a["monitoring"] = a["monitoring"] or b["monitoring"]
                break
    return out, rounds, [(p, nt["kind"]) for p, nt, _ in recs]


def seat_rows_for(h, rounds):
    rows = []
    for r in rounds:
        for j, s in enumerate(r["seats"]):
            fam = D.short_model(s["configured_model"])
            bfam = D.short_model(s["billed_model"])
            borrowed = None
            if s["billed_node"] and s["address"]:
                borrowed = int(s["billed_node"] != s["address"])
            rows.append({"hash": h, "round_idx": r["round_idx"], "seat_idx": j, "role": s["role"],
                         "address": s["address"], "configured_model": s["configured_model"], "family": fam,
                         "maker": D.maker_of(fam), "provider": s["provider"], "billed_node": s["billed_node"],
                         "billed_model": s["billed_model"], "billed_family": bfam, "borrowed": borrowed,
                         "tokens_in": s["tokens_in"], "tokens_out": s["tokens_out"], "vote": s["vote"],
                         "execution_result": s["execution_result"], "processing_ms": s["processing_ms"]})
    return rows


def round_rows_for(h, rounds):
    rows = []
    for r in rounds:
        votes = Counter(s["vote"] for s in r["seats"] if s["role"] in ("validator", "leader_check"))
        lead = next((s for s in r["seats"] if s["role"] == "leader"), None)
        mon = r["monitoring"] or {}
        pend, acc = D.to_float(mon.get("PENDING")), None
        for k in ("ACCEPTED", "UNDETERMINED", "LEADER_TIMEOUT", "VALIDATORS_TIMEOUT"):
            if D.to_float(mon.get(k)) is not None:
                acc = D.to_float(mon.get(k))
                break
        rows.append({"hash": h, "round_idx": r["round_idx"], "label": r["label"], "n_seats": len(r["seats"]),
                     "agree": votes.get("agree", 0), "disagree": votes.get("disagree", 0),
                     "timeout": votes.get("timeout", 0), "idle": votes.get("idle", 0),
                     "other": sum(v for k, v in votes.items() if k not in ("agree", "disagree", "timeout", "idle")),
                     "leader_address": lead["address"] if lead else None,
                     "leader_family": D.short_model(lead["configured_model"]) if lead else None,
                     "leader_billed_family": D.short_model(lead["billed_model"]) if lead else None,
                     "pending_ts": pend, "accepted_ts": acc,
                     "round_seconds": round(acc - pend, 3) if (acc is not None and pend is not None) else None})
    return rows


def finish_tx(out, seats):
    final_round = max((s["round_idx"] for s in seats if s["round_idx"] is not None), default=None)
    fin = [s for s in seats if s["role"] in ("validator", "leader_check") and (s["round_idx"] == final_round)]
    c = Counter(s["vote"] for s in fin)
    out["n_seats"] = len(seats)
    out["llm_seats"] = sum(1 for s in seats if (s["tokens_in"] or 0) + (s["tokens_out"] or 0) > 0)
    ti = [s["tokens_in"] for s in seats if s["tokens_in"] is not None]
    to = [s["tokens_out"] for s in seats if s["tokens_out"] is not None]
    out["tokens_in"] = sum(ti) if ti else None
    out["tokens_out"] = sum(to) if to else None
    out["final_agree"], out["final_disagree"] = c.get("agree", 0), c.get("disagree", 0)
    out["final_timeout"], out["final_idle"] = c.get("timeout", 0), c.get("idle", 0)
    out["final_other"] = sum(v for k, v in c.items() if k not in ("agree", "disagree", "timeout", "idle"))
    return out


def build(ref=REF, kit=KIT):
    by_hash, inputs = collect(ref, kit)
    studio = studio_addresses(by_hash)
    txs, rounds_all, seats_all, sources = [], [], [], []
    dropped = Counter()
    for h in sorted(by_hash):
        recs = by_hash[h]
        if not is_studionet(recs, studio):
            dropped["not_studionet_or_no_evidence"] += 1
            continue
        out, rounds, srcs = merge(h, recs)
        srows = seat_rows_for(h, rounds)
        rounds_all += round_rows_for(h, rounds)
        seats_all += srows
        txs.append(finish_tx(out, srows))
        sources += [{"hash": h, "path": p, "study": D.study_of(p), "kind": k} for p, k in sorted(set(srcs))]
    return {"tx": txs, "rounds": rounds_all, "seats": seats_all, "sources": sources, "inputs": inputs,
            "studio_validators": sorted(studio), "dropped": dict(dropped),
            "hashes_seen": len(by_hash)}


def fmt(v):
    if v is None:
        return ""
    if isinstance(v, bool):
        return "1" if v else "0"
    if isinstance(v, float):
        return repr(round(v, 6))
    return str(v)


def write_csv_gz(path, cols, rows):
    """Deterministic gzip (mtime 0) so the SHA-256 is reproducible."""
    buf = io.StringIO()
    w = csv.writer(buf, lineterminator="\n")
    w.writerow(cols)
    for r in rows:
        w.writerow([fmt(r.get(c)) for c in cols])
    with open(path, "wb") as f:
        with gzip.GzipFile(filename="", mode="wb", fileobj=f, mtime=0, compresslevel=9) as g:
            g.write(buf.getvalue().encode())


def coverage(txs, seats):
    """Share of rows with each field present, overall and per origin study: what the receipts did not hold."""
    def cov(rows, cols):
        n = len(rows)
        return {c: round(sum(1 for r in rows if r.get(c) not in (None, "")) / n, 4) if n else None for c in cols}
    per = {}
    by_s = defaultdict(list)
    for t in txs:
        by_s[t["origin_study"]].append(t)
    hs = defaultdict(list)
    for s in seats:
        hs[s["hash"]].append(s)
    for st, rows in sorted(by_s.items()):
        srows = [s for t in rows for s in hs[t["hash"]]]
        per[st] = {"transactions": len(rows), "seats": len(srows), "tx": cov(rows, TX_COLS),
                   "seat": cov(srows, SEAT_COLS)}
    unavailable = {}
    for st, d in per.items():
        miss = [f"tx.{k}" for k, v in d["tx"].items() if v == 0] + [f"seat.{k}" for k, v in d["seat"].items() if v == 0]
        unavailable[st] = miss
    return {"overall": {"tx": cov(txs, TX_COLS), "seat": cov(seats, SEAT_COLS)}, "per_study": per,
            "unavailable_by_study": unavailable}


def write(res, data=DATA):
    os.makedirs(data, exist_ok=True)
    write_csv_gz(os.path.join(data, "atlas_tx.csv.gz"), TX_COLS, res["tx"])
    write_csv_gz(os.path.join(data, "atlas_rounds.csv.gz"), ROUND_COLS, res["rounds"])
    write_csv_gz(os.path.join(data, "atlas_seats.csv.gz"), SEAT_COLS, res["seats"])
    write_csv_gz(os.path.join(data, "atlas_sources.csv.gz"), SOURCE_COLS, res["sources"])
    os.makedirs(SCRATCH, exist_ok=True)
    tmp = os.path.join(SCRATCH, "atlas.sqlite")
    if os.path.exists(tmp):
        os.remove(tmp)
    con = sqlite3.connect(tmp)
    for name, cols, rows in (("tx", TX_COLS, res["tx"]), ("rounds", ROUND_COLS, res["rounds"]),
                             ("seats", SEAT_COLS, res["seats"]), ("sources", SOURCE_COLS, res["sources"])):
        con.execute(f"CREATE TABLE {name} ({', '.join(c + ' TEXT' for c in cols)})")
        con.executemany(f"INSERT INTO {name} VALUES ({', '.join('?' for _ in cols)})",
                        [[fmt(r.get(c)) or None for c in cols] for r in rows])
    con.execute("CREATE INDEX seats_hash ON seats(hash)")
    con.execute("CREATE INDEX rounds_hash ON rounds(hash)")
    con.commit()
    con.execute("VACUUM")
    con.close()
    raw = open(tmp, "rb").read()
    out = os.path.join(data, "atlas.sqlite.gz")
    with open(out, "wb") as f:
        with gzip.GzipFile(filename="", mode="wb", fileobj=f, mtime=0, compresslevel=9) as g:
            g.write(raw)
    cov = coverage(res["tx"], res["seats"])
    with open(os.path.join(data, "field_coverage.json"), "w") as f:
        json.dump(cov, f, indent=1, sort_keys=True)
    meta = {"kit_commit": REF, "inputs": res["inputs"], "hashes_seen": res["hashes_seen"], "dropped": res["dropped"],
            "studio_validators": res["studio_validators"], "transactions": len(res["tx"]),
            "rounds": len(res["rounds"]), "seats": len(res["seats"])}
    with open(os.path.join(data, "inputs.json"), "w") as f:
        json.dump(meta, f, indent=1, sort_keys=True)
    return meta


def main():
    res = build()
    meta = write(res)
    print(f"atlas: {meta['transactions']} transactions, {meta['rounds']} rounds, {meta['seats']} seats "
          f"from {len(meta['inputs'])} files; {meta['hashes_seen']} hashes seen, dropped {meta['dropped']}")


if __name__ == "__main__":
    sys.exit(main())
