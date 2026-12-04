#!/usr/bin/env python3
"""Independent verifier for research/ethpq-judge-audit.

Shares no code with audit/. Re-reads the pinned raw files (data/raw/), checks every SHA-256 in
MANIFEST.json, re-derives each headline number with its own parsing, and compares it with
data/summary.json. Where possible a number is derived two ways: from the evidence branch
(reports + receipts) and from the live Studio read (data/raw/rpc/snapshot.json.gz).
Writes data/verify_report.json; exit code 1 on any FAIL.

  python3 verify.py                 # offline, ~2 s
  python3 verify.py --full-cache D  # also check shipped trimmed reports against the full
                                    # fetched bodies in D (<sha256>.gz, from audit/collect.py)
"""
import base64
import gzip
import hashlib
import json
import math
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
RAW = HERE / "data" / "raw"
TR = ["post-quantum-signatures", "keccak-proving", "verified-ethereum", "pq-evm-blueprints"]
checks = []


def check(name, got, want, tol=0.0):
    ok = (abs(got - want) <= tol) if isinstance(got, (int, float)) and isinstance(want, (int, float)) and not isinstance(got, bool) else got == want
    checks.append({"check": name, "derived": got, "summary": want, "result": "PASS" if ok else "FAIL"})


def gzj(p):
    return json.loads(gzip.open(p).read())


def leb(b, i):
    n = s = 0
    while True:
        x = b[i]; i += 1; n |= (x & 127) << s
        if x < 128:
            return n, i
        s += 7


def val(b, i):
    h, i = leb(b, i)
    t, v = h & 7, h >> 3
    if t == 0:
        return ({0: None, 1: False, 2: True}.get(v), i) if v != 3 else (b[i:i + 20].hex(), i + 20)
    if t == 1: return v, i
    if t == 2: return -v - 1, i
    if t in (3, 4):
        x = b[i:i + v]
        return (x.decode() if t == 4 else x), i + v
    if t == 5:
        o = []
        for _ in range(v):
            y, i = val(b, i); o.append(y)
        return o, i
    o = {}
    for _ in range(v):
        n, i = leb(b, i); k = b[i:i + n].decode(); i += n
        o[k], i = val(b, i)
    return o, i


def wilson_lo_hi(k, n):
    z = 1.959964; p = k / n; d = 1 + z * z / n
    c = (p + z * z / (2 * n)) / d; h = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / d
    return [round(c - h, 4), round(c + h, 4)]


def fisher(a, b, c, d):
    r1, r2, c1, n = a + b, c + d, a + c, a + b + c + d
    pr = lambda x: math.comb(r1, x) * math.comb(r2, c1 - x) / math.comb(n, c1)
    o = pr(a)
    return min(1.0, sum(pr(x) for x in range(max(0, c1 - r2), min(r1, c1) + 1) if pr(x) <= o * (1 + 1e-9)))


def main():
    S = json.loads((HERE / "data" / "summary.json").read_text())
    # 1. manifest
    man = json.loads((HERE / "MANIFEST.json").read_text())
    bad = [f for f, h in man["files"].items() if not (HERE / f).exists() or hashlib.sha256((HERE / f).read_bytes()).hexdigest() != h]
    check("MANIFEST: every listed file present with its SHA-256", bad, [])
    raw_files = sorted(str(p.relative_to(HERE)) for p in RAW.rglob("*") if p.is_file())
    check("MANIFEST: every raw-data file is listed", [f for f in raw_files if f not in man["files"]], [])

    # 2. evidence-branch path
    idx = {t: json.loads((RAW / "index" / f"{t}.json").read_text())["entries"] for t in TR}
    reps = {}
    for t in TR:
        for e in idx[t]:
            p = RAW / "reports" / t / (e["id"] + ".json.gz")
            reps[(t, e["id"])] = gzj(p) if p.exists() else {}
    ents = [(t, e) for t in TR for e in idx[t]]
    check("index entries", len(ents), S["funnel"]["all"]["index_entries"])
    judged = [(t, e, reps[(t, e["id"])]["record"]) for t, e in ents if (reps[(t, e["id"])].get("record") or {}).get("verdict")]
    check("judged (record with verdict)", len(judged), S["funnel"]["all"]["judged"])
    acc = [x for x in judged if x[2]["verdict"]["accept"] is True]
    check("judge accepted", len(acc), S["acceptance"]["all"]["k"])
    check("acceptance CI", wilson_lo_hi(len(acc), len(judged)), S["acceptance"]["all"]["ci95"], 0)
    kind = lambda x: x[2]["evidence"]["evidence_kind"]
    for k, key in [("formal", "formal"), ("research-note", "research_note")]:
        check(f"accepted/judged {k}", [sum(1 for x in acc if kind(x) == k), sum(1 for x in judged if kind(x) == k)],
              [S["acceptance"][key]["k"], S["acceptance"][key]["n"]])
    for t in TR:
        check(f"judged/accepted {t}", [sum(1 for x in judged if x[0] == t), sum(1 for x in acc if x[0] == t)],
              [S["funnel"][t]["judged"], S["funnel"][t]["judge_accepted"]])
    check("verifier-invalid entries", sum(1 for t, e in ents if e["status"] == "invalid"), S["funnel"]["all"]["verifier_invalid"])
    check("registration-failed entries", sum(1 for t, e in ents if e["status"] == "rejected" and not reps[(t, e["id"])].get("record")), S["funnel"]["all"]["registration_failed"])
    pts_index = sum(int(e.get("points") or 0) for t, e in ents)
    check("total points (index)", pts_index, S["points"]["total_points_index"])
    bs = lambda v: v["novelty"] + v["significance"] + v["reusability"]
    notes = [x for x in acc if kind(x) == "research-note"]
    form = [x for x in acc if kind(x) == "formal"]
    check("accepted notes all awarded exactly 300", sorted({int(x[2]["verdict"]["award"]) for x in notes}), [300])
    check("notes where band sum > 3 (cap binding)", sum(1 for x in notes if bs(x[2]["verdict"]) > 3), S["points"]["notes_cap_binding"])
    check("formal award == 100 x band sum", sum(1 for x in form if int(x[2]["verdict"]["award"]) == 100 * bs(x[2]["verdict"])), S["points"]["formal_award_equals_100x_band_sum"])
    check("formal awards above 900", sum(1 for x in form if int(x[2]["verdict"]["award"]) > 900), 0)

    # 3. live-read path (second derivation)
    snap = gzj(RAW / "rpc" / "snapshot.json.gz")
    live = {}
    for t, v in snap["tracks"].items():
        for c in v["calls"]:
            if c["method"] == "get" and c["ok"]:
                live[(t, c["args"][0])] = c["value"]
    lj = {k: r for k, r in live.items() if r.get("verdict")}
    check("LIVE: judged records", len(lj), S["funnel"]["all"]["judged"])
    check("LIVE: accepted", sum(1 for r in lj.values() if r["verdict"]["accept"] is True), S["acceptance"]["all"]["k"])
    check("LIVE: credited points == index points", sum(int(r.get("credited_points") or 0) for r in live.values()), pts_index)
    diff = [k for t, e, r in judged for k in [(t, e["id"])] if live.get(k, {}).get("verdict", {}).get("award") != r["verdict"]["award"] or live.get(k, {}).get("verdict", {}).get("accept") != r["verdict"]["accept"]]
    check("LIVE vs evidence: verdict mismatches", len(diff), len(S["cross_check_live_vs_evidence"]["mismatches"]))
    check("LIVE: records not yet judged (in flight)", sorted(k[1] for k, r in live.items() if not r.get("verdict")), sorted(S["in_flight_live_records"]))

    # 4. receipts
    def rounds(name_prefix):
        out = []
        for (t, i), d in reps.items():
            for n, tx in (d.get("transactions") or {}).items():
                if n.split("-r")[0] == name_prefix and tx.get("receipt"):
                    out.append((t, i, n, tx["receipt"]["consensus_history"]["consensus_results"]))
        return out
    adj = rounds("adjudicate")
    check("adjudicate transactions", len(adj), S["consensus"]["adjudicate"]["transactions"])
    check("adjudicate rotation rounds", sum(1 for *_, c in adj for r in c if r["consensus_round"] == "Leader Rotation"), S["consensus"]["adjudicate"]["rotation_rounds"])
    check("adjudicate tx with rotation", sum(1 for *_, c in adj if any(r["consensus_round"] == "Leader Rotation" for r in c)), S["consensus"]["adjudicate"]["with_rotation"])
    lerr = lambda c: sum(1 for r in c for s in r["leader_result"] if s.get("mode") == "leader" and s.get("execution_result") == "ERROR")
    check("adjudicate leader-error rounds", sum(lerr(c) for *_, c in adj), S["consensus"]["adjudicate"]["leader_error_rounds"])
    imp = rounds("impact")
    check("impact rotation rounds", sum(1 for *_, c in imp for r in c if r["consensus_round"] == "Leader Rotation"), S["consensus"]["impact"]["rotation_rounds"])
    check("impact leader-error rounds", sum(lerr(c) for *_, c in imp), S["consensus"]["impact"]["leader_error_rounds"])
    check("validator appeal rounds", sum(1 for *_, c in adj for r in c if r["consensus_round"] == "Validator Appeal Failed"), S["consensus"]["adjudicate"]["appeal_rounds"])
    check("undetermined (reported by worker)", sum(1 for d in reps.values() if str(d.get("error", "")).startswith("Transaction UNDETERMINED")), S["consensus"]["undetermined_reported"])
    # control: deterministic transactions
    det = [x for n in ["register", "begin-adjudicate", "finalize", "merge", "settle-impact"] for x in rounds(n)]
    check("CONTROL deterministic tx count", len(det), S["controls"]["deterministic_tx_count"])
    check("CONTROL deterministic tx rotation rounds", sum(1 for *_, c in det for r in c if r["consensus_round"] != "Accepted"), 0)
    check("CONTROL deterministic tx disagree votes (all rounds)", sum(1 for *_, c in det for r in c for s in r["validator_results"] if s.get("vote") == "disagree"), 0)

    # comparator assignment derived from the deployed source, not from audit/
    src = {hashlib.sha256(p.read_bytes()).hexdigest(): p.read_text() for p in (RAW / "src").glob("*research_v5.py")}
    dep = {t: json.loads((RAW / "policy" / t / "open-deployment.json").read_text()) for t in TR}
    check("deployed codeHash found among pinned sources", sum(dep[t]["codeHash"] in src for t in TR), 4)
    exact = {t for t in TR if "return all(leader[k] == other[k] for k in fields)" in src[dep[t]["codeHash"]]}
    r0 = [(t, c) for t, i, n, c in adj if n == "adjudicate-r0"]
    vr = lambda c: any(r["consensus_round"] == "Leader Rotation" and any(s.get("mode") == "leader" and s.get("execution_result") == "SUCCESS" for s in r["leader_result"]) for r in c)
    a = sum(1 for t, c in r0 if t in exact and vr(c)); n1 = sum(1 for t, c in r0 if t in exact)
    b = sum(1 for t, c in r0 if t not in exact and vr(c)); n2 = sum(1 for t, c in r0 if t not in exact)
    check("comparator: exact-bands validator rejections / adjudications", [a, n1],
          [S["comparator_experiment"]["exact-bands"]["with_validator_rejection"], S["comparator_experiment"]["exact-bands"]["adjudications"]])
    check("comparator: audit validator rejections / adjudications", [b, n2],
          [S["comparator_experiment"]["audit-defensible"]["with_validator_rejection"], S["comparator_experiment"]["audit-defensible"]["adjudications"]])
    check("comparator Fisher p", round(fisher(a, n1 - a, b, n2 - b), 4), S["comparator_experiment"]["fisher_p_validator_rejection"], 1e-4)

    # same-input leader replicates
    nrep = flips = below = 0
    for t, i, n, c in adj:
        props = []
        for r in c:
            for s in r["leader_result"]:
                if s.get("mode") == "leader" and s.get("execution_result") == "SUCCESS":
                    raw = base64.b64decode(s["result"])
                    v = val(raw, 1)[0] if raw[:1] == b"\x00" else None
                    if isinstance(v, dict) and "accept" in v:
                        props.append((r["consensus_round"], v["accept"], int(v["award"])))
        if len(props) >= 2:
            nrep += 1
            flips += len({p[1] for p in props}) > 1
            fin = [p[2] for p in props if p[0] == "Accepted"]
            rej = [p[2] for p in props if p[0] != "Accepted"]
            below += bool(fin and rej and fin[0] < max(rej))
    check("leader replicates (tx with >=2 proposals)", nrep, S["leader_replicates"]["transactions"])
    check("leader replicates: accept flips", flips, S["leader_replicates"]["accept_flips"])
    check("leader replicates: final below a rejected proposal", below, S["leader_replicates"]["final_below_a_rejected_proposal"])

    # citation split
    settled = [(t, e, d) for (t, _), d in reps.items() for e in [None] if (d.get("impact") or {}).get("status") == "settled"]
    check("settled impact reviews", len(settled), S["citation_split"]["settled_impact_reviews"])
    check("reserve budget total", sum(d["impact"]["budget"] for *_, d in settled), S["citation_split"]["reserve_budget_total"])
    check("paid upstream total", sum(int(d["impact"]["paid_points"]) for *_, d in settled), S["citation_split"]["paid_upstream_total"])
    author = {(t, i): str(d["record"]["evidence"]["github_author_id"]) for (t, i), d in reps.items() if d.get("record")}
    same = sum(int(a_["points"]) for (t, i), d in reps.items() if (d.get("impact") or {}).get("status") == "settled"
               for a_ in d["impact"]["allocations"] if author.get((t, a_["id"])) == author.get((t, i)))
    check("upstream points to the same GitHub account", same, S["citation_split"]["upstream_points_same_author"])

    # challenges
    ch = [(d["record"]) for d in reps.values() if (d.get("record") or {}).get("challenges")]
    check("challenged records / upheld", [len(ch), sum(1 for r in ch for c in r["challenge_reviews"] if c["challenge_upheld"])],
          [S["challenges"]["records_challenged"], S["challenges"]["upheld"]])
    check("challenges filed by the submitter's own wallet", sum(1 for r in ch for c in r["challenges"] if c["wallet"].lower() == r["evidence"]["wallet"].lower()), S["challenges"]["by_submitter"])
    check("challenge window seconds (all tracks)", sorted({dep[t]["windowSeconds"] for t in TR}), S["challenges"]["window_seconds"])

    # concentration (identities never printed)
    reg = [(t, i, d) for (t, i), d in reps.items() if d.get("record")]
    cnt = {}
    for t, i, d in reg:
        a_ = str(d["record"]["evidence"]["github_author_id"]); cnt[a_] = cnt.get(a_, 0) + 1
    check("distinct GitHub accounts", len(cnt), S["patterns"]["authors"])
    check("registered by the most active account", [max(cnt.values()), sum(cnt.values())],
          [S["patterns"]["registered_by_top_author"]["k"], S["patterns"]["registered_by_top_author"]["n"]])
    pts = {}
    for t, e in ents:
        d = reps[(t, e["id"])]
        if d.get("record"):
            a_ = str(d["record"]["evidence"]["github_author_id"]); pts[a_] = pts.get(a_, 0) + int(e.get("points") or 0)
    top = sorted(pts.values(), reverse=True)
    check("points share, top account", round(top[0] / sum(top), 4), S["patterns"]["points_share_top1"], 1e-4)
    check("points share, top two accounts", round((top[0] + top[1]) / sum(top), 4), S["patterns"]["points_share_top2"], 1e-4)

    # demo
    graded = [round(300 * bs(x[2]["verdict"]) / 9 / 50) * 50 for x in notes]
    check("demo: graded note total", sum(graded), S["demo_graded_notes"]["graded_total"])
    check("demo: historical note total", 300 * len(notes), S["demo_graded_notes"]["historical_total"])

    # optional: shipped trimmed reports vs full fetched bodies
    if "--full-cache" in sys.argv:
        cache = Path(sys.argv[sys.argv.index("--full-cache") + 1])
        log = json.loads((RAW / "fetch_log.json").read_text())
        n_ok = n = 0
        for e in log["http"]:
            if "/evidence/reports/" in e["url"] and e["status"] == 200:
                n += 1
                full = gzip.open(cache / (e["sha256"] + ".gz")).read()
                if hashlib.sha256(full).hexdigest() != e["sha256"]:
                    continue
                f = json.loads(full)
                t = e["url"].split("/")[4]
                s = gzj(RAW / "reports" / t / (f["id"] + ".json.gz"))
                same_tx = all((f["transactions"][k].get("receipt") or {}).get("result_name") == (s["transactions"][k].get("receipt") or {}).get("result_name") for k in f["transactions"])
                n_ok += f.get("record") == s.get("record") and f.get("impact") == s.get("impact") and same_tx and f.get("status") == s.get("status")
        check("FULL CACHE: trimmed reports keep record, impact, status, tx outcomes", n_ok, n)

    fails = [c for c in checks if c["result"] != "PASS"]
    (HERE / "data" / "verify_report.json").write_text(json.dumps({"passed": len(checks) - len(fails), "total": len(checks), "checks": checks}, indent=1) + "\n")
    print(f"{len(checks) - len(fails)}/{len(checks)} PASS")
    for c in fails:
        print("FAIL", c)
    return 1 if fails else 0


if __name__ == "__main__":
    sys.exit(main())
