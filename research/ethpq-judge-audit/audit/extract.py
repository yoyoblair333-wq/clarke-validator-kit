"""Raw pinned files -> analysis tables (data/submissions.json, data/rounds.csv, data/rpc_records.json).

Identity is pseudonymised: GitHub author IDs -> A01.., wallets -> W01.. (numbered by first
claim-comment time across all tracks). No login, wallet or author ID leaves this module.
"""
import csv
import gzip
import json
from datetime import datetime, timezone
from pathlib import Path

from audit.calldata import decode_result

HERE = Path(__file__).resolve().parent.parent
RAW = HERE / "data" / "raw"
OUT = HERE / "data"
TRACKS = ["post-quantum-signatures", "keccak-proving", "verified-ethereum", "pq-evm-blueprints"]
# Judge contract source deployed on each track (codeHash in .open-math/open-deployment.json).
COMPARATOR = {"post-quantum-signatures": "exact-bands", "keccak-proving": "audit-defensible",
              "verified-ethereum": "audit-defensible", "pq-evm-blueprints": "audit-defensible"}


def iso(s):
    if not s:
        return None
    return datetime.fromisoformat(str(s).replace("Z", "+00:00")).timestamp()


def load_report(track, rid):
    p = RAW / "reports" / track / (rid + ".json.gz")
    return json.loads(gzip.open(p).read()) if p.exists() else None


def seat_votes(cr):
    c = {"agree": 0, "disagree": 0, "idle": 0, "timeout": 0, "other": 0}
    for s in cr.get("validator_results") or []:
        v = s.get("vote")
        c[v if v in c else "other"] += 1
    return c


def proposal_of(cr):
    for s in cr.get("leader_result") or []:
        if s.get("mode") == "leader":
            if s.get("execution_result") == "SUCCESS":
                v = decode_result(s.get("result"))
                return "SUCCESS", v if isinstance(v, dict) else None, None
            import base64
            raw = base64.b64decode(s.get("result") or "") or b"\x01"
            return s.get("execution_result"), None, raw[1:200].decode("utf-8", "replace")
    return None, None, None


def tx_rounds(sub_id, track, name, tx):
    rc = tx.get("receipt") or {}
    rows = []
    for i, cr in enumerate((rc.get("consensus_history") or {}).get("consensus_results") or []):
        ex, prop, err = proposal_of(cr)
        mon = cr.get("monitoring") or {}
        v = seat_votes(cr)
        lead_self = [s.get("vote") for s in cr.get("leader_result") or [] if s.get("mode") == "validator"]
        row = {"track": track, "id": sub_id, "tx": name, "kind": name.split("-r")[0], "round_idx": i,
               "label": cr.get("consensus_round"), "leader_exec": ex, "leader_error": err,
               "leader_self_vote": lead_self[0] if lead_self else None,
               "agree": v["agree"], "disagree": v["disagree"], "idle": v["idle"], "timeout": v["timeout"],
               "pending_ts": mon.get("PENDING"), "end_ts": mon.get("ACCEPTED") or mon.get("LEADER_ROTATION") or max([x for x in mon.values() if isinstance(x, (int, float))] or [None]) if mon else None}
        if prop is not None and "accept" in prop:
            row.update({"p_accept": prop.get("accept"), "p_novelty": prop.get("novelty"),
                        "p_significance": prop.get("significance"), "p_reusability": prop.get("reusability"),
                        "p_award": prop.get("award")})
        rows.append(row)
    return rows


def main():
    index = {t: json.loads((RAW / "index" / f"{t}.json").read_text()) for t in TRACKS}
    subs, rounds = [], []
    for t in TRACKS:
        for e in index[t]["entries"]:
            rep = load_report(t, e["id"]) or {}
            rec = rep.get("record") or {}
            ev = rec.get("evidence") or {}
            verdict = rec.get("verdict") or {}
            txs = rep.get("transactions") or {}
            s = {"track": t, "comparator": COMPARATOR[t], "id": e["id"], "pr": e["pr"], "index_status": e["status"],
                 "evidence_kind": e.get("evidenceKind") or ev.get("evidence_kind"), "research_kind": ev.get("kind"),
                 "title": e.get("title"), "points": int(e.get("points") or 0),
                 "award_budget": int(e["awardBudget"]) if e.get("awardBudget") else None,
                 "initial_paid": int(e["initialPaid"]) if e.get("initialPaid") else None,
                 "impact_reserve": int(e["impactReserve"]) if e.get("impactReserve") else None,
                 "reserve_returned": int(e["reserveReturned"]) if e.get("reserveReturned") else None,
                 "dependencies": e.get("dependencies") or [],
                 "verified_dependencies": [u.get("id") for u in (ev.get("verified_dependencies") or [])],
                 "related": ev.get("related_contributions") or [],
                 "registered": bool(rec), "error": rep.get("error") or e.get("reason"),
                 "comment_ts": iso(rep.get("commentCreatedAt")), "completed_ts": iso(rep.get("completedAt")),
                 "merged": bool((rep.get("outcome") or {}).get("mergeCommit") or "merge" in txs),
                 "claim": ev.get("claim"), "formal_statement_len": len(ev.get("formal_statement") or ""),
                 "proof_bytes": len((ev.get("proof") or "").encode()), "research_direction": ev.get("research_direction"),
                 "provenance_mode": (ev.get("provenance") or {}).get("mode") if isinstance(ev.get("provenance"), dict) else None,
                 "_author": str(ev.get("github_author_id")) if ev.get("github_author_id") else None,
                 "_wallet": (e.get("wallet") or "").lower() or None,
                 "account_age_days": None, "rec_round": rec.get("round"), "challenges": len(rec.get("challenges") or []),
                 "challenges_by_submitter": sum(1 for c in rec.get("challenges") or [] if str(c.get("wallet", "")).lower() == str(ev.get("wallet", "")).lower()),
                 "challenge_reviews": [{"round": c.get("round"), "upheld": c.get("challenge_upheld")} for c in rec.get("challenge_reviews") or []]}
            if ev.get("github_account_created_at") and ev.get("claim_comment_created_at"):
                s["account_age_days"] = round((iso(ev["claim_comment_created_at"]) - int(ev["github_account_created_at"])) / 86400, 2)
            if verdict:
                s.update({"accept": verdict.get("accept"), "novelty": verdict.get("novelty"),
                          "significance": verdict.get("significance"), "reusability": verdict.get("reusability"),
                          "award": int(verdict.get("award") or 0), "reason": verdict.get("reason"),
                          "evidence_refs": verdict.get("evidence_refs") or []})
            imp = rep.get("impact") or e.get("impact") or {}
            if isinstance(imp, dict) and imp.get("status"):
                s["impact"] = {"status": imp.get("status"), "budget": imp.get("budget"),
                               "paid": int(imp.get("paid_points") or 0), "returned": int(imp.get("returned_points") or 0),
                               "eligible": [x.get("id") if isinstance(x, dict) else x for x in imp.get("eligible") or []],
                               "allocations": [{"id": a.get("id"), "band": a.get("band"), "points": int(a.get("points") or 0)} for a in imp.get("allocations") or []],
                               "reason": imp.get("reason")}
            txsum = {}
            for name, tx in txs.items():
                rc = tx.get("receipt") or {}
                txsum[name] = {"result": rc.get("result_name"), "status": rc.get("statusName"),
                               "rotations": rc.get("rotation_count"), "appealed": rc.get("appealed"),
                               "created_ts": iso(rc.get("created_at")),
                               "final_ts": float(rc["timestamp_awaiting_finalization"]) if rc.get("timestamp_awaiting_finalization") else None,
                               "created_epoch": float(rc["created_timestamp"]) if rc.get("created_timestamp") else None}
                rounds.extend(tx_rounds(e["id"], t, name, tx))
            s["tx"] = txsum
            subs.append(s)
    # pseudonyms by first comment time
    order = sorted(subs, key=lambda s: (s["comment_ts"] or 0, s["track"], s["pr"]))
    amap, wmap = {}, {}
    for s in order:
        if s["_author"] and s["_author"] not in amap:
            amap[s["_author"]] = "A%02d" % (len(amap) + 1)
        if s["_wallet"] and s["_wallet"] not in wmap:
            wmap[s["_wallet"]] = "W%02d" % (len(wmap) + 1)
    for s in subs:
        s["author"] = amap.get(s.pop("_author"))
        s["wallet"] = wmap.get(s.pop("_wallet"))
    (OUT / "submissions.json").write_text(json.dumps(subs, indent=1, sort_keys=True) + "\n")
    cols = ["track", "id", "tx", "kind", "round_idx", "label", "leader_exec", "leader_error", "leader_self_vote",
            "agree", "disagree", "idle", "timeout", "p_accept", "p_novelty", "p_significance", "p_reusability",
            "p_award", "pending_ts", "end_ts"]
    with open(OUT / "rounds.csv", "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=cols, extrasaction="ignore")
        w.writeheader()
        for r in rounds:
            w.writerow(r)
    # RPC snapshot (live chain read) -> compact per-record view for the cross-check
    snap = json.loads(gzip.open(RAW / "rpc" / "snapshot.json.gz").read())
    rpc = {}
    for t, v in snap["tracks"].items():
        recs = {}
        for c in v["calls"]:
            if c["method"] == "get" and c["ok"]:
                r = c["value"]
                vd = r.get("verdict") or {}
                recs[c["args"][0]] = {"status": r.get("status"), "accept": vd.get("accept"),
                                      "bands": [vd.get("novelty"), vd.get("significance"), vd.get("reusability")] if vd else None,
                                      "award": vd.get("award"), "credited_points": r.get("credited_points"),
                                      "challenges": len(r.get("challenges") or []), "round": r.get("round"),
                                      "kind": (r.get("evidence") or {}).get("evidence_kind")}
            if c["method"] == "get_impact" and c["ok"]:
                recs.setdefault(c["args"][0], {})["impact_paid"] = c["value"].get("paid_points")
        rpc[t] = recs
    (OUT / "rpc_records.json").write_text(json.dumps(rpc, indent=1, sort_keys=True) + "\n")
    print(len(subs), "submissions", len(rounds), "rounds")


if __name__ == "__main__":
    main()
