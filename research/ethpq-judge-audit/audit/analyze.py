"""data/submissions.json + data/rounds.csv + data/rpc_records.json + pinned sources -> data/summary.json."""
import collections
import csv
import json
import math
import re
from pathlib import Path

from audit.stats import fisher_two_sided, gini, median, permutation_p, wilson

HERE = Path(__file__).resolve().parent.parent
D = HERE / "data"
TRACKS = ["post-quantum-signatures", "keccak-proving", "verified-ethereum", "pq-evm-blueprints"]
NEAR_DUP = 0.45  # TF-IDF cosine threshold for "near-duplicate claim"; chosen after viewing the similarity distribution (descriptive only)
KNOWN_WORDS = re.compile(r"\b(textbook|classical|well[- ]known|standard|known (?:result|mathematics|fact)|formaliz)", re.I)
REJECT_CATS = [("outside objective / irrelevant", re.compile(r"outside the (?:configured )?(?:research )?objective|irrelevant|not relevant|unrelated", re.I)),
               ("duplicate / repackaged", re.compile(r"duplicat|repackag|already credited|restat", re.I)),
               ("vacuous / trivial", re.compile(r"vacuous|trivial|tautolog", re.I)),
               ("known result only", re.compile(r"classical|textbook|well[- ]known", re.I)),
               ("claims exceed proof", re.compile(r"unproved|not prove|does not establish|unsupported|overstat|exceed", re.I))]


def num(x):
    return None if x in ("", None) else float(x)


def tokens(t):
    return re.findall(r"[a-z][a-z0-9]{2,}|\d+", (t or "").lower())


def tfidf(texts):
    docs = [collections.Counter(tokens(t)) for t in texts]
    df = collections.Counter(w for d in docs for w in d)
    n = len(docs)
    out = []
    for d in docs:
        v = {w: (1 + math.log(c)) * math.log((n + 1) / (df[w] + 1)) for w, c in d.items()}
        norm = math.sqrt(sum(x * x for x in v.values())) or 1.0
        out.append({w: x / norm for w, x in v.items()})
    return out


def cos(a, b):
    return sum(x * b.get(w, 0.0) for w, x in a.items())


def rate(k, n):
    return {"k": k, "n": n, "rate": round(k / n, 4) if n else None, "ci95": wilson(k, n)}


def main():
    S = json.loads((D / "submissions.json").read_text())
    R = list(csv.DictReader(open(D / "rounds.csv")))
    RPC = json.loads((D / "rpc_records.json").read_text())
    out = {"snapshot": "evidence branches + Studio reads of 2026-12-04 (UTC)"}

    # ---------------- funnel
    funnel = {}
    for t in TRACKS + ["all"]:
        ss = [s for s in S if t == "all" or s["track"] == t]
        judged = [s for s in ss if s.get("accept") is not None]
        funnel[t] = {"index_entries": len(ss),
                     "verifier_invalid": sum(s["index_status"] == "invalid" for s in ss),
                     "registration_failed": sum(s["index_status"] == "rejected" and not s["registered"] for s in ss),
                     "expired_unregistered": sum(s["index_status"] == "expired" and not s["registered"] for s in ss),
                     "judged": len(judged), "judge_accepted": sum(bool(s["accept"]) for s in judged),
                     "judge_rejected": sum(not s["accept"] for s in judged),
                     "credited": sum(s["index_status"] == "credited" for s in ss),
                     "accepted_then_expired": sum(s["index_status"] == "expired" and bool(s.get("accept")) for s in ss),
                     "points": sum(s["points"] for s in ss)}
    out["funnel"] = funnel
    J = [s for s in S if s.get("accept") is not None]
    out["acceptance"] = {
        "all": rate(sum(bool(s["accept"]) for s in J), len(J)),
        "formal": rate(sum(bool(s["accept"]) for s in J if s["evidence_kind"] == "formal"), sum(s["evidence_kind"] == "formal" for s in J)),
        "research_note": rate(sum(bool(s["accept"]) for s in J if s["evidence_kind"] == "research-note"), sum(s["evidence_kind"] == "research-note" for s in J)),
        "by_track": {t: rate(sum(bool(s["accept"]) for s in J if s["track"] == t), sum(s["track"] == t for s in J)) for t in TRACKS}}

    fa_, fn_ = out["acceptance"]["formal"]["k"], out["acceptance"]["formal"]["n"]
    na_, nn_ = out["acceptance"]["research_note"]["k"], out["acceptance"]["research_note"]["n"]
    out["acceptance"]["fisher_p_note_vs_formal"] = round(fisher_two_sided(na_, nn_ - na_, fa_, fn_ - fa_), 4)

    # ---------------- points vs policy caps
    acc = [s for s in J if s["accept"]]
    notes = [s for s in acc if s["evidence_kind"] == "research-note"]
    formal = [s for s in acc if s["evidence_kind"] == "formal"]
    bsum = lambda s: s["novelty"] + s["significance"] + s["reusability"]
    out["points"] = {
        "total_points_index": sum(s["points"] for s in S),
        "formal_award_equals_100x_band_sum": sum(s["award"] == 100 * bsum(s) for s in formal), "formal_accepted": len(formal),
        "formal_award_distribution": dict(sorted(collections.Counter(s["award"] for s in formal).items())),
        "formal_over_900": sum(s["award"] > 900 for s in formal),
        "notes_accepted": len(notes), "notes_award_distribution": dict(collections.Counter(s["award"] for s in notes)),
        "notes_over_300": sum(s["award"] > 300 for s in notes),
        "notes_cap_binding": sum(bsum(s) > 3 for s in notes),
        "notes_band_sum_distribution": dict(sorted(collections.Counter(bsum(s) for s in notes).items())),
        "rejected_with_nonzero_award": sum(s["award"] != 0 for s in J if not s["accept"]),
        "formal_mean_award": round(sum(s["award"] for s in formal) / len(formal), 1) if formal else None,
    }

    # ---------------- cross-check: evidence-branch record vs live Studio read
    mism, compared = [], 0
    for s in J:
        r = RPC.get(s["track"], {}).get(s["id"])
        if not r:
            mism.append({"id": s["id"], "why": "missing in live read"})
            continue
        compared += 1
        if r.get("accept") != s["accept"] or r.get("bands") != [s["novelty"], s["significance"], s["reusability"]] or str(r.get("award")) != str(s["award"]):
            mism.append({"id": s["id"], "why": "verdict differs"})
    live_only = [i for t in TRACKS for i in RPC.get(t, {}) if i not in {s["id"] for s in S if s["track"] == t and s["registered"]}]
    out["cross_check_live_vs_evidence"] = {"judged_compared": compared, "mismatches": mism,
                                           "live_records": sum(len(v) for v in RPC.values()),
                                           "live_records_not_in_evidence_as_registered": live_only}

    # ---------------- consensus from receipts
    tx = collections.defaultdict(list)
    for r in R:
        tx[(r["track"], r["id"], r["tx"])].append(r)
    comp = {s["track"]: s["comparator"] for s in S}

    def tx_stats(kind_prefix, tracks=None):
        rows = [(k, v) for k, v in tx.items() if k[2].split("-r")[0] == kind_prefix and (tracks is None or k[0] in tracks)]
        rot = [k for k, v in rows if len(v) > 1 and any(x["label"] == "Leader Rotation" for x in v)]
        lerr = sum(1 for k, v in rows for x in v if x["leader_exec"] == "ERROR")
        vrot = [k for k, v in rows if any(x["label"] == "Leader Rotation" and x["leader_exec"] == "SUCCESS" for x in v)]
        fin = [x for k, v in rows for x in v if x["label"] == "Accepted"]
        ag = sum(int(x["agree"]) for x in fin)
        dis = sum(int(x["disagree"]) for x in fin)
        return {"transactions": len(rows), "with_rotation": len(rot), "rotation_rounds": sum(1 for k, v in rows for x in v if x["label"] == "Leader Rotation"),
                "leader_error_rounds": lerr, "tx_with_validator_rejected_proposal": len(vrot),
                "appeal_rounds": sum(1 for k, v in rows for x in v if x["label"] == "Validator Appeal Failed"),
                "final_round_agree_seats": ag, "final_round_disagree_seats": dis,
                "final_round_disagree_share": round(dis / (ag + dis), 4) if ag + dis else None}
    out["consensus"] = {k: tx_stats(k) for k in ["adjudicate", "impact", "register", "begin-adjudicate", "finalize", "merge", "settle-impact"]}
    leader_errs = collections.Counter((r["tx"].split("-r")[0], (r["leader_error"] or "")[:60]) for r in R if r["leader_exec"] == "ERROR")
    out["consensus"]["leader_error_messages"] = {f"{a}: {b}": n for (a, b), n in sorted(leader_errs.items())}
    undet = [s["id"] for s in S if (s.get("error") or "").startswith("Transaction UNDETERMINED")]
    out["consensus"]["undetermined_reported"] = len(undet)

    # comparator natural experiment (initial adjudications only)
    ex = {}
    for c in ["exact-bands", "audit-defensible"]:
        ts = [t for t in TRACKS if comp.get(t) == c]
        rows = [(k, v) for k, v in tx.items() if k[2] == "adjudicate-r0" and k[0] in ts]
        vr = sum(any(x["label"] == "Leader Rotation" and x["leader_exec"] == "SUCCESS" for x in v) for k, v in rows)
        er = sum(any(x["leader_exec"] == "ERROR" for x in v) for k, v in rows)
        ex[c] = {"tracks": ts, "adjudications": len(rows), "with_validator_rejection": vr, "with_leader_error": er,
                 "validator_rejection_rate": rate(vr, len(rows)), "leader_error_rate": rate(er, len(rows))}
    a, n1 = ex["exact-bands"]["with_validator_rejection"], ex["exact-bands"]["adjudications"]
    b, n2 = ex["audit-defensible"]["with_validator_rejection"], ex["audit-defensible"]["adjudications"]
    ex["fisher_p_validator_rejection"] = round(fisher_two_sided(a, n1 - a, b, n2 - b), 4)
    a, b = ex["exact-bands"]["with_leader_error"], ex["audit-defensible"]["with_leader_error"]
    ex["fisher_p_leader_error"] = round(fisher_two_sided(a, n1 - a, b, n2 - b), 4)
    # share of accepted formal results at the minimum award (all bands = 1)
    for c in ["exact-bands", "audit-defensible"]:
        f = [s for s in formal if s["comparator"] == c]
        ex[c]["formal_accepted_at_minimum_300"] = rate(sum(s["award"] == 300 for s in f), len(f))
        ex[c]["formal_mean_award"] = round(sum(s["award"] for s in f) / len(f), 1) if f else None
    fa = [s["award"] for s in formal if s["comparator"] == "audit-defensible"]
    fe = [s["award"] for s in formal if s["comparator"] == "exact-bands"]
    ex["perm_p_audit_mean_award_higher"] = round(permutation_p(fa, fe, lambda x: sum(x) / len(x)), 4)
    out["comparator_experiment"] = ex

    # same-input replicates: several leaders proposing on the same adjudication
    reps = []
    for k, v in tx.items():
        if k[2].split("-r")[0] != "adjudicate":
            continue
        props = [x for x in v if x["leader_exec"] == "SUCCESS" and x["p_accept"] not in ("", None)]
        if len(props) >= 2:
            awards = [int(float(x["p_award"])) for x in props]
            accs = [x["p_accept"] for x in props]
            final = [x for x in props if x["label"] == "Accepted"]
            rejected = [x for x in props if x["label"] != "Accepted"]
            reps.append({"track": k[0], "id": k[1], "tx": k[2], "awards": awards, "accepts": accs,
                         "accept_flip": len(set(accs)) > 1, "award_range": max(awards) - min(awards),
                         "final_award": int(float(final[0]["p_award"])) if final else None,
                         "max_rejected_award": max(int(float(x["p_award"])) for x in rejected) if rejected else None})
    out["leader_replicates"] = {
        "transactions": len(reps), "accept_flips": sum(r["accept_flip"] for r in reps),
        "award_range_median": median([r["award_range"] for r in reps]),
        "award_range_max": max([r["award_range"] for r in reps] or [0]),
        "final_below_a_rejected_proposal": sum(1 for r in reps if r["final_award"] is not None and r["max_rejected_award"] is not None and r["final_award"] < r["max_rejected_award"]),
        "final_above_a_rejected_proposal": sum(1 for r in reps if r["final_award"] is not None and r["max_rejected_award"] is not None and r["final_award"] > r["max_rejected_award"]),
        "items": reps}

    # latency
    def span(v):
        p = [num(x["pending_ts"]) for x in v if num(x["pending_ts"])]
        e = [num(x["end_ts"]) for x in v if num(x["end_ts"])]
        return (max(e) - min(p)) if p and e else None
    adj = [(k, v) for k, v in tx.items() if k[2] == "adjudicate-r0"]
    d0 = [span(v) for k, v in adj if len(v) == 1 and span(v) is not None]
    d1 = [span(v) for k, v in adj if len(v) > 1 and span(v) is not None]
    err_secs = []
    for k, v in tx.items():
        for x in v:
            if x["leader_exec"] == "ERROR" and num(x["pending_ts"]) and num(x["end_ts"]):
                err_secs.append(num(x["end_ts"]) - num(x["pending_ts"]))
    e2e = [s["completed_ts"] - s["comment_ts"] for s in S if s["completed_ts"] and s["comment_ts"] and s["index_status"] == "credited"]
    out["latency_seconds"] = {"adjudication_no_rotation_median": round(median(d0), 1) if d0 else None, "n_no_rotation": len(d0),
                              "adjudication_with_rotation_median": round(median(d1), 1) if d1 else None, "n_with_rotation": len(d1),
                              "comment_to_credited_median": round(median(e2e), 1) if e2e else None, "n_credited": len(e2e),
                              "leader_error_rounds_timed": len(err_secs), "leader_error_rounds_total_seconds": round(sum(err_secs), 1),
                              "leader_error_round_median_seconds": round(median(err_secs), 1) if err_secs else None}

    # impact / 20 percent split
    imp = [s for s in S if s.get("impact") and s["impact"]["status"] == "settled"]
    by_id = {(s["track"], s["id"]): s for s in S}
    self_pts = cross_pts = 0
    for s in imp:
        for a_ in s["impact"]["allocations"]:
            up = by_id.get((s["track"], a_["id"]))
            if up and up["author"] == s["author"]:
                self_pts += a_["points"]
            else:
                cross_pts += a_["points"]
    out["citation_split"] = {
        "settled_impact_reviews": len(imp),
        "reserve_budget_total": sum(s["impact"]["budget"] or 0 for s in imp),
        "paid_upstream_total": sum(s["impact"]["paid"] for s in imp),
        "returned_to_author_total": sum(s["impact"]["returned"] for s in imp),
        "with_verified_dependencies": sum(bool(s["verified_dependencies"]) for s in imp),
        "with_allocations": sum(bool(s["impact"]["allocations"]) for s in imp),
        "with_verified_deps_but_no_allocation": sum(bool(s["verified_dependencies"]) and not s["impact"]["allocations"] for s in imp),
        "upstream_points_same_author": self_pts, "upstream_points_other_author": cross_pts,
        "notes_reserve": sum(s["impact_reserve"] or 0 for s in S if s["evidence_kind"] == "research-note"),
    }
    out["citation_split"]["paid_share_of_reserve"] = round(out["citation_split"]["paid_upstream_total"] / out["citation_split"]["reserve_budget_total"], 4)

    # challenges and appeals
    ch = [s for s in S if s["challenges"]]
    out["challenges"] = {"records_challenged": len(ch), "upheld": sum(any(c["upheld"] for c in s["challenge_reviews"]) for s in ch),
                         "by_submitter": sum(s["challenges_by_submitter"] for s in ch),
                         "window_seconds": sorted({json.loads((D / "raw" / "policy" / t / "open-deployment.json").read_text())["windowSeconds"] for t in TRACKS})}

    # policy facts read from the pinned judge sources (data/raw/src)
    pol = {}
    for f in sorted((D / "raw" / "src").glob("*research_v5.py")):
        src = f.read_text()
        import hashlib
        pol[f.name] = {"sha256": hashlib.sha256(f.read_bytes()).hexdigest(),
                       "validator_reruns_and_requires_equal_bands": "return all(leader[k] == other[k] for k in fields)" in src,
                       "validator_audits_defensibility": "A different defensible score is compatible with approval" in src,
                       "note_cap_300": "min(amount, 300) if kind == \"research-note\"" in src or "min(amount, 300) if e[\"evidence_kind\"] == \"research-note\"" in src,
                       "prior_context_last_50_credited": "len(self.credited_order) - 50" in src,
                       "prior_claim_truncated_800": '["claim"][:800]' in src,
                       "positive_verdict_requires_each_band_ge1": "min(v[\"novelty\"], v[\"significance\"], v[\"reusability\"]) == 0" in src}
    out["policy_source"] = pol
    shas = {v["sha256"] for v in pol.values()}
    dep = {t: json.loads((D / "raw" / "policy" / t / "open-deployment.json").read_text()) for t in TRACKS}
    out["deployments"] = {t: {"contract": d["contract"], "codeHash": d["codeHash"], "code_matches_pinned_source": d["codeHash"] in shas,
                              "comparator": comp.get(t)} for t, d in dep.items()}
    out["in_flight_live_records"] = live_only

    # reasons
    rs = [s for s in J if s.get("reason")]
    known_hi = [s for s in acc if s["evidence_kind"] == "formal" and s["novelty"] >= 2 and KNOWN_WORDS.search(s["reason"])]
    cats = collections.Counter()
    for s in J:
        if not s["accept"]:
            for name, rx in REJECT_CATS:
                if rx.search(s["reason"] or ""):
                    cats[name] += 1
    out["reasons"] = {"n": len(rs), "median_chars": median([len(s["reason"]) for s in rs]),
                      "min_chars": min(len(s["reason"]) for s in rs), "max_chars": max(len(s["reason"]) for s in rs),
                      "cite_a_prior_record": sum(len(s["evidence_refs"]) > 1 for s in rs),
                      "formal_novelty_ge2_with_known_math_wording": len(known_hi),
                      "formal_novelty_ge2": sum(s["evidence_kind"] == "formal" and s["novelty"] >= 2 for s in acc),
                      "rejection_reason_categories": dict(cats), "rejections": sum(not s["accept"] for s in J)}

    # patterns (pseudonymous)
    authors = collections.Counter(s["author"] for s in S if s["author"])
    pts = collections.Counter()
    for s in S:
        if s["author"]:
            pts[s["author"]] += s["points"]
    total_pts = sum(pts.values())
    top = [a for a, _ in pts.most_common()]
    wal = collections.defaultdict(set)
    aw = collections.defaultdict(set)
    for s in S:
        if s["author"] and s["wallet"]:
            wal[s["author"]].add(s["wallet"])
            aw[s["wallet"]].add(s["author"])
    burst = 0
    for a_ in authors:
        ts = sorted(s["comment_ts"] for s in S if s["author"] == a_ and s["comment_ts"])
        for i in range(len(ts)):
            burst = max(burst, sum(1 for x in ts[i:] if x - ts[i] < 86400))
    ages = [s["account_age_days"] for s in S if s["account_age_days"] is not None]
    # near-duplicate claims
    items = [s for s in J if s.get("claim")]
    vec = tfidf([s["claim"] + " " + (s["title"] or "") for s in items])
    pairs = []
    for i in range(len(items)):
        for j in range(i + 1, len(items)):
            c = cos(vec[i], vec[j])
            if c >= NEAR_DUP:
                a_, b_ = items[i], items[j]
                linked = b_["id"] in a_["dependencies"] + a_["related"] or a_["id"] in b_["dependencies"] + b_["related"]
                pairs.append({"sim": round(c, 3), "a": a_["track"] + ":" + str(a_["pr"]), "b": b_["track"] + ":" + str(b_["pr"]),
                              "same_author": a_["author"] == b_["author"], "dependency_linked": linked,
                              "both_accepted": bool(a_["accept"]) and bool(b_["accept"])})
    out["patterns"] = {
        "authors": len(authors), "wallets": len({s["wallet"] for s in S if s["wallet"]}),
        "registered_by_top_author": rate(authors.most_common(1)[0][1], sum(authors.values())),
        "points_share_top1": round(pts[top[0]] / total_pts, 4), "points_share_top2": round((pts[top[0]] + pts[top[1]]) / total_pts, 4),
        "points_gini_over_authors": round(gini(list(pts.values())), 4),
        "max_wallets_per_author": max(len(v) for v in wal.values()), "wallets_shared_by_authors": sum(len(v) > 1 for v in aw.values()),
        "max_claims_one_author_24h": burst,
        "account_age_min_days": min(ages), "accounts_younger_than_60d_at_claim": sum(1 for a_ in authors if any(s["account_age_days"] is not None and s["account_age_days"] < 60 for s in S if s["author"] == a_)),
        "near_duplicate_threshold": NEAR_DUP, "near_duplicate_pairs": len(pairs),
        "near_duplicate_same_author": sum(p["same_author"] for p in pairs),
        "near_duplicate_dependency_linked": sum(p["dependency_linked"] for p in pairs),
        "near_duplicate_both_accepted": sum(p["both_accepted"] for p in pairs),
        "near_duplicate_pairs_list": pairs,
        "judged_pairs_compared": len(items) * (len(items) - 1) // 2}

    # null / control runs
    det = {k: out["consensus"][k] for k in ["register", "begin-adjudicate", "finalize", "merge", "settle-impact"]}
    out["controls"] = {
        "deterministic_tx_rotation_rounds": sum(v["rotation_rounds"] for v in det.values()),
        "deterministic_tx_final_disagree_seats": sum(v["final_round_disagree_seats"] for v in det.values()),
        "deterministic_tx_count": sum(v["transactions"] for v in det.values()),
        "deterministic_tx_leader_errors": sum(v["leader_error_rounds"] for v in det.values()),
    }
    # control: comparator effect on deterministic register txs (should be none)
    regs = {}
    for c in ["exact-bands", "audit-defensible"]:
        ts = [t for t in TRACKS if comp.get(t) == c]
        rows = [v for k, v in tx.items() if k[2] == "register" and k[0] in ts]
        regs[c] = {"n": len(rows), "with_rotation": sum(len(v) > 1 for v in rows)}
    out["controls"]["register_rotation_by_comparator"] = regs

    # offline demonstration: graded note awards from the judge's own recorded bands
    graded = [round(300 * bsum(s) / 9 / 50) * 50 for s in notes]   # 100x sum scaled to the 300 cap, 50-point steps
    out["demo_graded_notes"] = {"rule": "note award = round(300 * (novelty+significance+reusability) / 9, to 50)",
                                "historical_total": sum(s["award"] for s in notes), "graded_total": sum(graded),
                                "distinct_awards_historical": len({s["award"] for s in notes}),
                                "distinct_awards_graded": len(set(graded)),
                                "graded_distribution": dict(sorted(collections.Counter(graded).items()))}
    (D / "summary.json").write_text(json.dumps(out, indent=1, sort_keys=True) + "\n")
    return out


if __name__ == "__main__":
    o = main()
    print(json.dumps({k: o[k] for k in ["funnel", "acceptance", "points", "comparator_experiment", "controls"]}, indent=1)[:6000])
