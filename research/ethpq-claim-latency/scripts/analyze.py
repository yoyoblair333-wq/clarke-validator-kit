"""Compute every pre-registered metric (M1-M8) and the dated amendments from data/raw.

Standard library only. Usage: python3 -I scripts/analyze.py   -> writes data/results.json
"""
import bisect
import collections
import datetime
import gzip
import json
import math
import os
import random
import re

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
REPOS = ["post-quantum-signatures", "pq-evm-blueprints", "verified-ethereum", "keccak-proving"]
CUTOFF = "2026-12-05T17:16:20Z"  # branch heads fetched (PREREGISTRATION.md section 2)
CRON = 15 * 60

# Frozen classes, PREREGISTRATION.md section 6 (first match wins).
FROZEN = [
    ("RATE_LIMIT", re.compile(r"-32029|(?i:rate limit)")),
    ("AMBIGUOUS", re.compile(r"^Ambiguous broadcast for journal stage")),
    ("AWAIT_WALLET", re.compile(r"Awaiting the contributor wallet")),
    ("BASE_MOVED", re.compile(r"PR changed|Canonical PR changed|Stale PR expired|rebase and sign")),
    ("VERIFIER", re.compile(r"Proof verifier rejected|Isolated verifier rejected|reached its limit tracing")),
    ("CONSENSUS", re.compile(r"UNDETERMINED|CANCELED|LEADER_TIMEOUT|VALIDATORS_TIMEOUT|Finalized execution failed|"
                             r"Finality timeout|Challenge blocks merge|awaits a resolved contract decision")),
    ("NETWORK", re.compile(r"fetch failed|Network unavailable|GitHub (408|429|5\d\d)|Studio history HTTP|ECONNRESET|"
                           r"ETIMEDOUT|(?i:timed? ?out)|aborted")),
]
# Amendment A1 (exploratory, AMENDMENTS.md): sub-classes of OTHER only.
OTHER_SUB = [
    ("OTHER/STORAGE_BUDGET", re.compile(r"daily snapshot storage budget")),
    ("OTHER/STUDIO_SERVER", re.compile(r"Cannot create a string longer|Unexpected token '<'|Details: terminated|"
                                       r"Missing or invalid parameters")),
    ("OTHER/RECEIPT_CHECK", re.compile(r"Invalid finalized consensus outcome")),
    ("OTHER/MERGE_GATE", re.compile(r"not mechanically mergeable")),
    ("OTHER/CONTRACT_LIMIT", re.compile(r"exceeds the contract limit|credited non-formal research note")),
]


def ts(s):
    if s is None:
        return None
    return datetime.datetime.fromisoformat(s.replace("Z", "+00:00")).timestamp()


def classify(row):
    err = row.get("error")
    if not err:
        return "REGISTRATION_REJECTED" if row.get("registrationRejection") else None
    for name, rx in FROZEN:
        if rx.search(err):
            return name
    return "OTHER"


def subclass(err):
    for name, rx in OTHER_SUB:
        if rx.search(err):
            return name
    return "OTHER/UNSPLIT"


def pct(xs, p):
    """Nearest-rank percentile."""
    xs = sorted(xs)
    if not xs:
        return None
    return xs[max(0, math.ceil(p * len(xs)) - 1)]


def dist(xs):
    xs = [x for x in xs if x is not None]
    if not xs:
        return {"n": 0}
    return {"n": len(xs), "median_s": pct(xs, 0.5), "p75_s": pct(xs, 0.75), "p90_s": pct(xs, 0.9), "max_s": max(xs)}


def load():
    rows = []
    for repo in REPOS:
        p = os.path.join(ROOT, "data", "raw", repo, "snapshots.jsonl.gz")
        with gzip.open(p, "rt") as fh:
            for i, line in enumerate(fh):
                r = json.loads(line)
                r["seq"] = i
                rows.append(r)
    moves = {}
    for repo in REPOS:
        with open(os.path.join(ROOT, "data", "raw", repo, "research_moves.tsv")) as fh:
            next(fh)
            moves[repo] = [int(l.split("\t")[0]) for l in fh if l.strip()]
    return rows, moves


def terminal(r):
    return bool(r.get("completedAt")) or r["status"] in ("invalid", "expired") or (
        r["status"] == "rejected" and bool(r.get("registrationRejection")))


def claims_from(rows):
    by = collections.defaultdict(list)
    for r in rows:
        by[(r["repo"], r["id"])].append(r)
    for v in by.values():
        v.sort(key=lambda r: (r["ct"], r["seq"]))
    return by


def milestones(snaps, cutoff):
    first = snaps[0]
    m = {"t_comment": ts(first["commentCreatedAt"]), "t_start": ts(first["startedAt"]), "t_first_commit": first["ct"]}
    m["t_registered"] = next((s["ct"] for s in snaps if (s["tx"].get("register") or {}).get("receipt")), None)
    m["t_indexed"] = next((s["ct"] for s in snaps if s["record_status"]), None)
    m["t_terminal"] = next((s["ct"] for s in snaps if terminal(s)), None)
    m["final_status"] = snaps[-1]["status"]
    m["awaiting_contributor"] = bool(snaps[-1].get("blockedConsensus")) and m["t_terminal"] is None
    m["t_end"] = m["t_terminal"] if m["t_terminal"] is not None else cutoff
    return m


def run_windows(snaps, t_end=None):
    w = collections.OrderedDict()
    for s in snaps:
        if s["run"] is None or (t_end is not None and s["ct"] > t_end):
            continue
        a = w.setdefault(s["run"], [s["ct"], s["ct"]])
        a[1] = max(a[1], s["ct"])
        a[0] = min(a[0], s["ct"])
    return w


def episodes(snaps, cutoff):
    """Maximal runs of consecutive snapshots with the same class (None breaks)."""
    out = []
    i = 0
    while i < len(snaps):
        c = classify(snaps[i])
        if c is None:
            i += 1
            continue
        j = i
        while j + 1 < len(snaps) and classify(snaps[j + 1]) == c:
            j += 1
        nxt = snaps[j + 1] if j + 1 < len(snaps) else None
        start = snaps[i]
        # Pre-registered end: next snapshot with a different class or no error.
        end_prereg = nxt["ct"] if nxt else cutoff
        # Amendment A2: the first snapshot written by a later run (a resume).
        later = next((s for s in snaps[i + 1:] if s["run"] != start["run"]), None)
        same_run_progress = next((s for s in snaps[i + 1:j + 2] if s["run"] == start["run"]
                                  and classify(s) != c), None)
        m = re.search(r"Retry after (\d+) seconds", start.get("error") or "")
        out.append({
            "class": c, "sub": subclass(start["error"]) if c == "OTHER" else None,
            "start": start["ct"], "end_prereg": end_prereg, "censored": nxt is None and not terminal(snaps[j]),
            "n": j - i + 1, "run": start["run"], "runs_in_episode": len({s["run"] for s in snaps[i:j + 1]}),
            "resolved_same_run": nxt is not None and nxt["run"] == start["run"],
            "resume_gap": (later["ct"] - start["ct"]) if later else None,
            "next_same_run_gap": (snaps[i + 1]["ct"] - start["ct"]) if i + 1 < len(snaps) and snaps[i + 1]["run"] == start["run"] else None,
            "retry_after": int(m.group(1)) if m else None,
            "stage": (re.search(r"journal stage ([a-z0-9-]+)", start.get("error") or "") or [None, None])[1],
            "temporary": start.get("temporaryFailure"), "status": start["status"],
            # Amendment A2: an episode that ends in a terminal snapshot is not "stuck" after that snapshot.
            "end_open": snaps[j]["ct"] if terminal(snaps[j]) else end_prereg,
            "signedAt_age": None,
        })
        if c == "AMBIGUOUS":
            st = out[-1]["stage"]
            tx = start["tx"].get(st) or {}
            if tx.get("signedAt"):
                out[-1]["signedAt_age"] = start["ct"] - ts(tx["signedAt"])
            # the episode ends when a snapshot no longer has this class
            out[-1]["duration"] = end_prereg - start["ct"]
        i = j + 1
    return out


def analyse(rows, moves):
    cutoff = ts(CUTOFF)
    by = claims_from(rows)
    res = {"cutoff": CUTOFF, "snapshots": len(rows), "claims": len(by),
           "claims_by_repo": dict(collections.Counter(k[0] for k in by))}
    ms = {k: milestones(v, cutoff) for k, v in by.items()}

    # M1
    def lat(keys):
        out = {}
        for scope in ["pooled"] + REPOS:
            ks = [k for k in keys if scope == "pooled" or k[0] == scope]
            a = [ms[k]["t_start"] - ms[k]["t_comment"] for k in ks]
            b = [ms[k]["t_indexed"] - ms[k]["t_start"] for k in ks if ms[k]["t_indexed"] is not None]
            c = [ms[k]["t_terminal"] - ms[k]["t_comment"] for k in ks if ms[k]["t_terminal"] is not None]
            out[scope] = {"comment_to_start": dist(a), "start_to_indexed": dist(b), "comment_to_terminal": dist(c),
                          "censored_indexed": sum(1 for k in ks if ms[k]["t_indexed"] is None),
                          "censored_terminal": sum(1 for k in ks if ms[k]["t_terminal"] is None),
                          "awaiting_contributor": sum(1 for k in ks if ms[k]["awaiting_contributor"])}
        return out
    res["M1"] = lat(list(by))
    res["final_status"] = dict(collections.Counter(ms[k]["final_status"] for k in by))

    # M2 work vs wait
    def ww(keys, setup=0):
        work = wait = 0.0
        for k in keys:
            m = ms[k]
            w = run_windows(by[k], m["t_end"])
            active = sum(b - a + setup for a, b in w.values())
            span = m["t_end"] - m["t_start"]
            active = min(active, span)
            work += active
            wait += span - active
        return {"claims": len(keys), "work_s": work, "wait_s": wait,
                "wait_share": wait / (work + wait) if work + wait else None}
    with_err = [k for k in by if any(classify(s) for s in by[k])]
    no_err = [k for k in by if k not in set(with_err)]
    res["M2"] = {"with_error": ww(with_err), "no_error": ww(no_err), "all": ww(list(by)),
                 "sensitivity_setup_300s": {"with_error": ww(with_err, 300), "no_error": ww(no_err, 300)}}

    # M3 taxonomy
    eps = {k: episodes(v, cutoff) for k, v in by.items()}
    allep = [e for v in eps.values() for e in v]
    tax = {}
    for c in [n for n, _ in FROZEN] + ["REGISTRATION_REJECTED", "OTHER"]:
        sel_s = [s for s in rows if classify(s) == c]
        sel_e = [e for e in allep if e["class"] == c]
        tax[c] = {"snapshots": len(sel_s), "claims": len({(s["repo"], s["id"]) for s in sel_s}),
                  "episodes": len(sel_e), "stuck_s_prereg": sum(e["end_prereg"] - e["start"] for e in sel_e),
                  "median_episode_s_prereg": pct([e["end_prereg"] - e["start"] for e in sel_e], 0.5),
                  "stuck_s_open": sum(e["end_open"] - e["start"] for e in sel_e),
                  "median_episode_s_open": pct([e["end_open"] - e["start"] for e in sel_e], 0.5),
                  "ended_terminal": sum(1 for e in sel_e if e["end_open"] != e["end_prereg"]),
                  "median_resume_gap_s": pct([e["resume_gap"] for e in sel_e if e["resume_gap"] is not None], 0.5),
                  "temporary_true_snapshots": sum(1 for s in sel_s if s.get("temporaryFailure") is True)}
    res["M3"] = tax
    other_strings = collections.Counter()
    for s in rows:
        if classify(s) == "OTHER":
            other_strings[re.sub(r"0x[0-9a-fA-F]{6,}", "0x…", s["error"])[:160]] += 1
    res["M3_other_verbatim"] = other_strings.most_common()
    sub = collections.Counter()
    subc = collections.defaultdict(set)
    for s in rows:
        if classify(s) == "OTHER":
            sub[subclass(s["error"])] += 1
            subc[subclass(s["error"])].add((s["repo"], s["id"]))
    res["A1_other_subclasses"] = {k: {"snapshots": v, "claims": len(subc[k])} for k, v in sorted(sub.items())}

    # M4 runs per claim and resume spacing
    rpc = [len(run_windows(v)) for v in by.values()]
    gaps = []
    for k, v in by.items():
        w = list(run_windows(v).values())
        for (a0, a1), (b0, b1) in zip(w, w[1:]):
            gaps.append(b0 - a1)
    res["M4"] = {"runs_per_claim": dist(rpc), "runs_total_distinct": len({(s["repo"], s["run"]) for s in rows if s["run"]}),
                 "resume_gaps": dist(gaps), "resume_gap_le_cron": sum(1 for g in gaps if g <= CRON),
                 "resume_gaps_n": len(gaps), "claims_ge_5_runs": sum(1 for x in rpc if x >= 5)}

    # M5 retry-after
    rl = [e for e in allep if e["retry_after"] is not None]
    res["M5"] = {"episodes_with_retry_after": len(rl),
                 "retry_after_values": dist([e["retry_after"] for e in rl]),
                 "next_same_run_gap": dist([e["next_same_run_gap"] for e in rl if e["next_same_run_gap"] is not None]),
                 "same_run_next_n": sum(1 for e in rl if e["next_same_run_gap"] is not None),
                 "resume_gap_any_run": dist([e["resume_gap"] for e in rl if e["resume_gap"] is not None]),
                 "resolved_same_run": sum(1 for e in rl if e["resolved_same_run"]),
                 "ended_in_later_run": sum(1 for e in rl if e["runs_in_episode"] > 1 or not e["resolved_same_run"]),
                 "rate_limit_episodes": sum(1 for e in allep if e["class"] == "RATE_LIMIT"),
                 "rate_limit_resolved_same_run": sum(1 for e in allep if e["class"] == "RATE_LIMIT" and e["resolved_same_run"]),
                 "rate_limit_statuses": dict(collections.Counter(e["status"] for e in allep if e["class"] == "RATE_LIMIT")),
                 "rate_limit_snapshots": sum(1 for s in rows if classify(s) == "RATE_LIMIT"),
                 "rate_limit_snapshots_unattested_no_tx": sum(1 for s in rows if classify(s) == "RATE_LIMIT" and not s["attested"] and not s["tx"]),
                 "rate_limit_claims_verifying_now": sum(1 for k, v in by.items() if classify(v[-1]) == "RATE_LIMIT" and v[-1]["status"] == "verifying"),
                 "rate_limit_first_ct": min((e["start"] for e in allep if e["class"] == "RATE_LIMIT"), default=None)}

    # M6 ambiguous broadcast
    amb = [e for e in allep if e["class"] == "AMBIGUOUS"]
    res["M6"] = {"episodes": len(amb), "by_stage": dict(collections.Counter(e["stage"] for e in amb)),
                 "resolved_same_run": sum(1 for e in amb if e["resolved_same_run"]),
                 "spanning_runs": sum(1 for e in amb if e["runs_in_episode"] > 1),
                 "censored": sum(1 for e in amb if e["censored"]),
                 "duration": dist([e["duration"] for e in amb]),
                 "intent_age_at_first_error": dist([e["signedAt_age"] for e in amb if e["signedAt_age"] is not None]),
                 "intent_age_lt_120_at_first_error": sum(1 for e in amb if e["signedAt_age"] is not None and e["signedAt_age"] < 120),
                 "preceding_class": dict(collections.Counter(prev_class(by[k], e) for k, v in eps.items() for e in v if e["class"] == "AMBIGUOUS"))}

    # M7 base moves
    def moved(repo, a, b, mv):
        i = bisect.bisect_right(mv[repo], a)
        return i < len(mv[repo]) and mv[repo][i] <= b
    def m7(mv):
        exp_keys = [k for k in by if ms[k]["final_status"] == "expired"]
        bm_points = []
        for k, v in by.items():
            for s in v:
                if classify(s) == "BASE_MOVED":
                    bm_points.append((k, s["ct"]))
                    break
        pre_exp = sum(1 for k in exp_keys if moved(k[0], ms[k]["t_comment"], ms[k]["t_terminal"] or cutoff, mv))
        pre_bm = sum(1 for k, t in bm_points if moved(k[0], ms[k]["t_comment"], t, mv))
        open_move = [k for k in by if moved(k[0], ms[k]["t_comment"], ms[k]["t_end"], mv)]
        not_open = [k for k in by if k not in set(open_move)]
        def rate(ks):
            return sum(1 for k in ks if ms[k]["final_status"] == "expired" or any(classify(s) == "BASE_MOVED" for s in by[k]))
        return {"expired": len(exp_keys), "expired_preceded": pre_exp, "base_moved_claims": len(bm_points),
                "base_moved_preceded": pre_bm, "share_preceded": (pre_exp + pre_bm) / (len(exp_keys) + len(bm_points)) if exp_keys or bm_points else None,
                "open_during_move": len(open_move), "open_during_move_expired_or_bm": rate(open_move),
                "not_open_during_move": len(not_open), "not_open_expired_or_bm": rate(not_open)}
    t0 = min(ms[k]["t_comment"] for k in by)
    mv_window = {r: [t for t in moves[r] if t >= t0 - 86400] for r in REPOS}
    res["M7"] = m7(mv_window)
    res["M7"]["research_moves_in_window"] = {r: sum(1 for t in mv_window[r] if t >= t0) for r in REPOS}
    gaps_mv = []
    for r in REPOS:
        xs = [t for t in mv_window[r] if t >= t0]
        gaps_mv += [b - a for a, b in zip(xs, xs[1:])]
    res["M7"]["move_interval"] = dist(gaps_mv)
    rng = random.Random(20261205)
    obs = res["M7"]["share_preceded"]
    sims = []
    for _ in range(1000):
        sh = {}
        for r in REPOS:
            sh[r] = sorted(t + rng.choice((-1, 1)) * rng.uniform(6 * 3600, 24 * 3600) for t in mv_window[r])
        sims.append(m7(sh)["share_preceded"])
    sims = [x for x in sims if x is not None]
    res["NC2"] = {"observed": obs, "placebo_mean": sum(sims) / len(sims) if sims else None,
                  "placebo_ge_observed": sum(1 for x in sims if obs is not None and x >= obs), "n": len(sims)}

    # M8 executor occupancy
    occ = {}
    allwin = []
    for repo in REPOS:
        w = collections.defaultdict(lambda: [math.inf, -math.inf])
        for s in rows:
            if s["repo"] == repo and s["run"]:
                a = w[s["run"]]
                a[0] = min(a[0], s["ct"])
                a[1] = max(a[1], s["ct"])
        wins = sorted((a, b, run) for run, (a, b) in w.items())
        allwin += [(a, b, repo) for a, b, _ in wins]
        overlap = sum(1 for (a0, a1, _), (b0, b1, _) in zip(wins, wins[1:]) if b0 < a1)
        occ[repo] = {"runs": len(wins), "within_repo_overlaps": overlap,
                     "busy_s": sum(b - a for a, b, _ in wins), "run_length": dist([b - a for a, b, _ in wins])}
    cross = 0
    allwin.sort()
    for i, (a, b, r) in enumerate(allwin):
        for a2, b2, r2 in allwin[i + 1:]:
            if a2 >= b:
                break
            if r2 != r:
                cross += 1
    prov_runs = []
    for k, v in by.items():
        for run, (a, b) in run_windows(v).items():
            sts = [s["status"] for s in v if s["run"] == run]
            if "provisional" in sts and any(x in sts for x in ("approved", "credited")):
                prov_runs.append(b - a)
    res["M8"] = {"per_repo": occ, "cross_repo_overlapping_pairs": cross,
                 "runs_through_provisional": dist(prov_runs),
                 "runs_through_provisional_ge_300s": sum(1 for x in prov_runs if x >= 300)}
    res["NC4"] = {"within_repo_overlaps_total": sum(o["within_repo_overlaps"] for o in occ.values())}

    # NC1
    res["NC1"] = {"wait_share_with_error": res["M2"]["with_error"]["wait_share"],
                  "wait_share_no_error": res["M2"]["no_error"]["wait_share"]}
    # NC3
    res["NC3"] = {"no_error_but_class": sum(1 for s in rows if not s.get("error") and classify(s) not in (None, "REGISTRATION_REJECTED")),
                  "error_without_class": sum(1 for s in rows if s.get("error") and classify(s) is None)}

    # Amendment A4: attribute every wait interval (between run windows, and after the last run until the
    # terminal snapshot or the cutoff) to the error class of the last snapshot before it.
    attr = collections.Counter()
    attr_claims = collections.defaultdict(set)
    for k, v in by.items():
        m = ms[k]
        wins = list(run_windows(v, m["t_end"]).items())
        marks = [(b, run) for run, (a, b) in wins]
        starts = [a for run, (a, b) in wins][1:] + [m["t_end"]]
        for (b, run), nxt in zip(marks, starts):
            gap = nxt - b
            if gap <= 0:
                continue
            last = [s for s in v if s["ct"] <= b][-1]
            c = classify(last)
            if c == "OTHER":
                c = subclass(last["error"])
            if c is None:
                c = "NO_ERROR:" + (last["status"] or "?")
            attr[c] += gap
            attr_claims[c].add(k)
    res["A4_wait_by_class"] = {c: {"wait_s": attr[c], "claims": len(attr_claims[c])} for c in sorted(attr)}
    res["A4_wait_total_s"] = sum(attr.values())
    openc = []
    for k, v in by.items():
        if ms[k]["t_terminal"] is None:
            last = v[-1]
            c = classify(last)
            if c == "OTHER":
                c = subclass(last["error"])
            openc.append({"repo": k[0], "pr": last["pr"], "status": last["status"], "class": c,
                          "age_h": round((cutoff - ms[k]["t_comment"]) / 3600, 2),
                          "since_last_write_h": round((cutoff - last["ct"]) / 3600, 2),
                          "awaiting_contributor": ms[k]["awaiting_contributor"]})
    res["A4_open_at_cutoff"] = sorted(openc, key=lambda x: (x["repo"], x["pr"]))

    # Amendment A5: the Studio per-contract daily snapshot storage budget, read from the error text.
    rxb = re.compile(r"exceeded the daily snapshot storage budget \((\d+) of (\d+) bytes used; this write costs (\d+)\)")
    budget = {}
    for repo in REPOS:
        obs = [(s["ct"], int(m.group(1)), int(m.group(2)), int(m.group(3))) for s in rows
               if s["repo"] == repo and s.get("error") and (m := rxb.search(s["error"]))]
        if not obs:
            continue
        obs.sort()
        first = obs[0][0]
        writes = {}
        for s in sorted((x for x in rows if x["repo"] == repo), key=lambda x: (x["ct"], x["seq"])):
            for st, x in s["tx"].items():
                if x and x.get("hash") and (s["id"], st) not in writes:
                    writes[(s["id"], st)] = s["ct"]
        w24 = sum(1 for t in writes.values() if first - 86400 <= t < first)
        cap = obs[0][2]
        budget[repo] = {"observations": len(obs), "claims": len({s["id"] for s in rows if s["repo"] == repo and s.get("error") and rxb.search(s["error"])}),
                        "first_utc": datetime.datetime.fromtimestamp(first, datetime.timezone.utc).isoformat()[:19],
                        "budget_bytes": cap, "used_bytes_first": obs[0][1], "write_cost_bytes_first": obs[0][3],
                        "write_cost_bytes_max": max(o[3] for o in obs),
                        "writes_per_day_at_first_cost": cap / obs[0][3],
                        "contract_writes_in_24h_before_first": w24,
                        "implied_mean_cost_if_all_counted": obs[0][1] / w24 if w24 else None}
    per_claim = []
    for k, v in by.items():
        if ms[k]["final_status"] == "credited":
            per_claim.append(sum(1 for st, x in v[-1]["tx"].items() if x and x.get("hash")))
    res["A5_storage_budget"] = {"per_contract": budget, "writes_per_credited_claim": dist(per_claim)}

    # Operator history size (exploratory A3): hashed stages per sender in the latest report versions.
    last = {k: v[-1] for k, v in by.items()}
    hist = collections.Counter()
    for (repo, _), r in last.items():
        for st, x in r["tx"].items():
            if x and x.get("hash"):
                hist[repo + " " + (x.get("sender") or "?")] += 1
    res["A3_operator_calls"] = dict(sorted(hist.items()))
    res["A3_history_pages_at_limit4"] = {k: math.ceil(v / 4) for k, v in sorted(hist.items())}

    # Hypothesis verdicts
    h = {}
    h["H1"] = (res["M2"]["with_error"]["wait_share"] >= 0.5) and (res["M2"]["no_error"]["wait_share"] < 0.5)
    rlep = res["M5"]["rate_limit_episodes"]
    h["H2"] = rlep > 0 and (rlep - res["M5"]["rate_limit_resolved_same_run"]) / rlep > 0.5
    h["H3"] = res["M6"]["resolved_same_run"] == 0 and (res["M6"]["duration"].get("median_s") or 0) >= 120
    sp = res["M7"]["share_preceded"]
    a = res["M7"]
    r_open = a["open_during_move_expired_or_bm"] / a["open_during_move"] if a["open_during_move"] else 0
    r_not = a["not_open_expired_or_bm"] / a["not_open_during_move"] if a["not_open_during_move"] else 0
    h["H4"] = sp is not None and sp >= 0.8 and r_open > r_not
    h["H5"] = res["NC4"]["within_repo_overlaps_total"] == 0 and cross > 0
    h["H6"] = res["M8"]["runs_through_provisional"]["n"] > 0 and res["M8"]["runs_through_provisional_ge_300s"] == res["M8"]["runs_through_provisional"]["n"]
    res["hypotheses"] = h
    res["episodes_total"] = len(allep)
    return res, by, ms, eps


def prev_class(snaps, ep):
    prev = [s for s in snaps if s["ct"] < ep["start"] and classify(s)]
    return classify(prev[-1]) if prev else None


if __name__ == "__main__":
    rows, moves = load()
    res, *_ = analyse(rows, moves)
    with open(os.path.join(ROOT, "data", "results.json"), "w") as fh:
        json.dump(res, fh, indent=1, sort_keys=True)
    print(json.dumps({k: res[k] for k in ("claims", "snapshots", "hypotheses")}, indent=1))
