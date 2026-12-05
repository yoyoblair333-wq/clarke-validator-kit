"""Producer: raw records -> data/seats.csv, data/pairs_summary.csv, data/per_model.csv,
data/atlas_same_model.csv, data/summary.json.

    python -m nf.analyze

Never sends anything. Reads data/live/* (this study), data/prereg.json, data/precheck.json and, if the
kit checkout is present, research/receipts-atlas/data/atlas_seats.csv.gz (only to write the slice
data/atlas_same_model.csv; afterwards the slice in data/ is what is analysed, so the study reproduces
from its own folder).
"""
import csv
import gzip
import hashlib
import json
import os
import statistics
from collections import Counter, defaultdict

from nf import prompts as PR
from nf import seats as S
from nf.stats import PairTable, bootstrap, wilson

ROOT = S.ROOT
DATA = os.path.join(ROOT, "data")
ATLAS = os.path.join(os.path.dirname(ROOT), "receipts-atlas", "data", "atlas_seats.csv.gz")
ATLAS_SLICE = os.path.join(DATA, "atlas_same_model.csv")
REPS = 4000
SEED = 20261204
SEAT_COLS = ["tx", "key", "arm", "pid", "class", "contract", "round", "round_label", "seat", "kind", "address",
             "model", "configured_model", "billed", "leader_model", "vote", "execution_result", "processing_ms",
             "tokens_in", "tokens_out", "has_output", "len", "truncated", "sha256", "text_prefix_200"]


def r6(x):
    return None if x is None else round(x, 6)


def main_sample(rows, run):
    """Pre-registered: main arm, plus the two unsalted pre-check transactions if no cache was found."""
    keep = []
    for r in rows:
        if r["arm"] == "main":
            keep.append(r)
        elif r["arm"] == "pre" and run.get("salt_main") is False and "|unsalted|" in r["key"]:
            keep.append(r)
    return keep


def build_tables(out_rows, normalized=False):
    """Pair tables per class: within-model and between-model, plus per-model long tables."""
    groups = defaultdict(list)
    for r in out_rows:
        if r["tx"] not in groups[r["pid"]]:
            groups[r["pid"]].append(r["tx"])
    groups = {k: sorted(v) for k, v in groups.items()}
    tabs = {}
    for cls in PR.CLASSES:
        sub = {p: g for p, g in groups.items() if PR.CLASS_OF[p] == cls}
        tabs[cls] = {"within": PairTable(sub), "between": PairTable(sub)}
    undetermined = Counter()
    per_model = defaultdict(lambda: [0, 0])
    by_pid = defaultdict(list)
    for r in out_rows:
        by_pid[r["pid"]].append(r)
    mism_long = []
    for pid, rs in by_pid.items():
        cls = PR.CLASS_OF[pid]
        for i in range(len(rs)):
            for j in range(i + 1, len(rs)):
                a, b = rs[i], rs[j]
                same = a["model"] == b["model"]
                hit = S.compare(a, b, normalized=normalized)
                if hit is None:
                    undetermined[(cls, "within" if same else "between")] += 1
                    continue
                tabs[cls]["within" if same else "between"].add(pid, a["tx"], b["tx"], hit)
                if same:
                    pm = per_model[(cls, a["model"])]
                    pm[0] += int(hit)
                    pm[1] += 1
                    if cls == "long" and not hit and not normalized:
                        mism_long.append((a, b))
    return tabs, undetermined, per_model, mism_long


def rate_block(tab, reps=REPS):
    h, n = tab.totals()
    return {"rate": r6(h / n) if n else None, "matches": int(h), "pairs": int(n),
            "ci95": [r6(x) for x in bootstrap([tab], lambda x: x, reps=reps, seed=SEED)] if n else [None, None]}


def first_div(mism):
    words, chars, censored = [], [], 0
    for a, b in mism:
        ta, tb = a["text"] or "", b["text"] or ""
        w, c = S.first_divergence(ta, tb)
        if c is None:
            censored += 1                          # visible prefixes equal, full outputs differ
            continue
        # a difference only at the visible-prefix cut is not a real divergence
        if c >= min(len(ta), len(tb)) and (a["truncated"] or b["truncated"]):
            censored += 1
            continue
        words.append(w)
        chars.append(c)
    def q(xs, p):
        xs = sorted(xs)
        return xs[int(round((len(xs) - 1) * p))] if xs else None
    return {"pairs": len(mism), "measured": len(words), "censored": censored,
            "word_index_median": statistics.median(words) if words else None,
            "word_index_q1": q(words, 0.25), "word_index_q3": q(words, 0.75),
            "word_index_min": min(words) if words else None,
            "char_index_median": statistics.median(chars) if chars else None,
            "char_index_min": min(chars) if chars else None,
            "share_diverging_by_word_10": r6(sum(1 for w in words if w < 10) / len(words)) if words else None,
            "note": "word = whitespace-delimited word; no shared tokenizer exists across models"}


def consensus_same_model(out_rows, classes, reps=REPS):
    """Validator seats (not the leader's re-check) whose model equals the round leader's model:
    share whose output differs from the leader's (by hash) and share that voted disagree (by vote)."""
    lead = {(r["tx"], r["round"]): r for r in out_rows if r["kind"] == "leader"}
    groups = defaultdict(list)
    for r in out_rows:
        if PR.CLASS_OF[r["pid"]] in classes and r["tx"] not in groups[r["pid"]]:
            groups[r["pid"]].append(r["tx"])
    groups = {k: sorted(v) for k, v in groups.items()}
    t_hash, t_vote = PairTable(groups), PairTable(groups)
    t_hash_x, t_vote_x = PairTable(groups), PairTable(groups)     # different-model validators, for context
    agree_check = [0, 0]
    for r in out_rows:
        if r["kind"] != "validator" or PR.CLASS_OF[r["pid"]] not in classes:
            continue
        L = lead.get((r["tx"], r["round"]))
        if not L or not L["has_output"] or r["vote"] not in ("agree", "disagree"):
            continue
        equal = S.compare(r, L)
        if equal is None:
            continue
        same = r["model"] == L["model"]
        (t_hash if same else t_hash_x).add(r["pid"], r["tx"], r["tx"], equal)       # flipped below
        (t_vote if same else t_vote_x).add(r["pid"], r["tx"], r["tx"], r["vote"] == "disagree")
        agree_check[1] += 1
        agree_check[0] += int((r["vote"] == "agree") == equal)
    def blk(t, flip):
        h, n = t.totals()
        if not n:
            return {"rate": None, "count": 0, "n": 0, "ci95": [None, None]}
        k = (n - h) if flip else h
        ci = bootstrap([t], (lambda x: 1 - x) if flip else (lambda x: x), reps=reps, seed=SEED)
        return {"rate": r6(k / n), "count": int(k), "n": int(n), "ci95": sorted(r6(x) for x in ci)}
    return {"same_model_by_hash": blk(t_hash, True), "same_model_by_vote": blk(t_vote, False),
            "different_model_by_hash": blk(t_hash_x, True), "different_model_by_vote": blk(t_vote_x, False),
            "vote_consistent_with_hash": {"consistent": agree_check[0], "n": agree_check[1]}}


# ------------------------------------------------------------------------------------------ atlas

def write_atlas_slice():
    """Validator seats of research/receipts-atlas with their model and their round leader's model."""
    if not os.path.exists(ATLAS):
        return None
    src_sha = hashlib.sha256(open(ATLAS, "rb").read()).hexdigest()
    rows = list(csv.DictReader(gzip.open(ATLAS, "rt", encoding="utf-8")))
    lead = {}
    for r in rows:
        if r["role"] == "leader" and r["configured_model"]:
            lead[(r["hash"], r["round_idx"])] = S.norm_model(r["configured_model"])
    out = []
    for r in rows:
        if r["role"] != "validator" or not r["configured_model"]:
            continue
        lm = lead.get((r["hash"], r["round_idx"]))
        if not lm:
            continue
        out.append({"hash": r["hash"], "round_idx": r["round_idx"], "model": S.norm_model(r["configured_model"]),
                    "leader_model": lm, "vote": r["vote"]})
    with open(ATLAS_SLICE, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=["hash", "round_idx", "model", "leader_model", "vote"])
        w.writeheader()
        w.writerows(out)
    with open(ATLAS_SLICE + ".source.json", "w", encoding="utf-8") as f:
        json.dump({"source": "research/receipts-atlas/data/atlas_seats.csv.gz", "source_sha256": src_sha,
                   "rows": len(out)}, f, indent=1)
        f.write("\n")
    return src_sha


def atlas_block():
    rows = list(csv.DictReader(open(ATLAS_SLICE, encoding="utf-8")))
    voted = [r for r in rows if r["vote"] in ("agree", "disagree")]
    same = [r for r in voted if r["model"] == r["leader_model"]]
    diff = [r for r in voted if r["model"] != r["leader_model"]]
    ks = sum(r["vote"] == "disagree" for r in same)
    kd = sum(r["vote"] == "disagree" for r in diff)
    per = defaultdict(lambda: [0, 0])
    for r in same:
        per[r["model"]][0] += r["vote"] == "disagree"
        per[r["model"]][1] += 1
    return {"validator_seats_with_models": len(rows), "voted": len(voted),
            "same_model": {"disagree": ks, "n": len(same), "rate": r6(ks / len(same)) if same else None,
                           "ci95": [r6(x) for x in wilson(ks, len(same))]},
            "different_model": {"disagree": kd, "n": len(diff), "rate": r6(kd / len(diff)) if diff else None,
                                "ci95": [r6(x) for x in wilson(kd, len(diff))]},
            "same_over_different": r6((ks / len(same)) / (kd / len(diff))) if same and diff and kd else None,
            "same_model_by_model": {m: {"disagree": a, "n": b} for m, (a, b) in sorted(per.items())},
            "note": "Wilson intervals treat seats as independent; atlas seats within a round are correlated, so "
                    "the interval is optimistic."}


# ------------------------------------------------------------------------------------------ main

def analyze():
    run = json.load(open(S.RUN, encoding="utf-8"))
    prereg = json.load(open(os.path.join(DATA, "prereg.json"), encoding="utf-8"))
    rows = S.seat_rows()
    for r in rows:
        r["class"] = PR.CLASS_OF[r["pid"]]
    with open(os.path.join(DATA, "seats.csv"), "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=SEAT_COLS)
        w.writeheader()
        for r in rows:
            w.writerow({**{k: r.get(k) for k in SEAT_COLS if k != "text_prefix_200"},
                        "text_prefix_200": (r["text"] or "")[:200]})
    sample = main_sample(rows, run)
    out_rows = [r for r in sample if r["has_output"]]
    tabs, und, per_model, mism_long = build_tables(out_rows)
    tabs_n, und_n, _, _ = build_tables(out_rows, normalized=True)

    within = {c: {"exact": rate_block(tabs[c]["within"]), "normalized": rate_block(tabs_n[c]["within"])}
              for c in PR.CLASSES}
    between = {c: {"exact": rate_block(tabs[c]["between"]), "normalized": rate_block(tabs_n[c]["between"])}
               for c in PR.CLASSES}
    noise_ratio = {}
    for c in PR.CLASSES:
        wr, br = within[c]["exact"]["rate"], between[c]["exact"]["rate"]
        if wr is None or br is None or br == 1:
            noise_ratio[c] = {"ratio": None, "ci95": [None, None]}
            continue
        f = (lambda a, b: (1 - a) / (1 - b) if (a is not None and b is not None and b < 1) else None)
        noise_ratio[c] = {"ratio": r6((1 - wr) / (1 - br)),
                          "ci95": [r6(x) for x in bootstrap([tabs[c]["within"], tabs[c]["between"]], f,
                                                            reps=REPS, seed=SEED)]}

    pm_rows = []
    for (cls, m), (h, n) in sorted(per_model.items()):
        pm_rows.append({"class": cls, "model": m, "matches": h, "pairs": n, "rate": r6(h / n) if n else None,
                        "ci95_wilson_lo": r6(wilson(h, n)[0]), "ci95_wilson_hi": r6(wilson(h, n)[1])})
    with open(os.path.join(DATA, "per_model.csv"), "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(pm_rows[0]))
        w.writeheader()
        w.writerows(pm_rows)
    long_eligible = [r for r in pm_rows if r["class"] == "long" and r["pairs"] >= 10]

    # leader re-checking its own proposal: same node, same model, seconds apart
    recheck = {}
    lead = {(r["tx"], r["round"]): r for r in out_rows if r["kind"] == "leader"}
    for c in PR.CLASSES:
        k = n = 0
        for r in out_rows:
            if r["kind"] == "leader_recheck" and r["class"] == c and (r["tx"], r["round"]) in lead:
                v = S.compare(r, lead[(r["tx"], r["round"])])
                if v is None:
                    continue
                k += int(v)
                n += 1
        recheck[c] = {"matches": k, "n": n, "rate": r6(k / n) if n else None, "ci95": [r6(x) for x in wilson(k, n)]}

    cons_short = consensus_same_model(out_rows, ("copy", "short"))
    cons_long = consensus_same_model(out_rows, ("long",))
    write_atlas_slice()
    atlas = atlas_block()
    atlas.update(json.load(open(ATLAS_SLICE + ".source.json", encoding="utf-8")))

    # dissent attribution in this study: disagree votes by validators, same model as leader or not
    dis = Counter()
    for r in sample:
        if r["kind"] == "validator" and r["vote"] == "disagree":
            dis[(r["class"], "same" if r["model"] == r["leader_model"] else "different")] += 1

    # exploratory (not pre-registered): empty outputs, leading blank lines, long pairs without empties
    empty = Counter("%s|%s" % (r["model"], r["pid"]) for r in out_rows if r["len"] == 0)
    lead_nl = Counter(r["model"] for r in out_rows if (r["text"] or "").startswith("\n"))
    nonempty = [r for r in out_rows if r["len"] != 0]
    tabs_ne, _, _, _ = build_tables(nonempty)
    exploratory = {
        "empty_outputs_by_model_prompt": dict(sorted(empty.items())),
        "outputs_starting_with_blank_line_by_model": dict(sorted(lead_nl.items())),
        "long_without_empty_outputs": {"within_model": rate_block(tabs_ne["long"]["within"], reps=1000),
                                       "between_model": rate_block(tabs_ne["long"]["between"], reps=1000)},
        "note": "Added after the data were seen; not part of the pre-registered claims."}

    # claims
    a_ci, s_ci = atlas["same_model"]["ci95"], cons_short["same_model_by_hash"]["ci95"]
    overlap = None
    if None not in a_ci and None not in s_ci:
        overlap = not (a_ci[1] < s_ci[0] or s_ci[1] < a_ci[0])
    c4 = noise_ratio["long"]
    claims = {
        "C1": {"observed": within["copy"]["exact"]["rate"], "ci95": within["copy"]["exact"]["ci95"],
               "n_pairs": within["copy"]["exact"]["pairs"], "threshold": ">= 0.99"},
        "C2": {"observed": within["short"]["exact"]["rate"], "ci95": within["short"]["exact"]["ci95"],
               "n_pairs": within["short"]["exact"]["pairs"], "threshold": ">= 0.95"},
        "C3": {"observed": min((r["rate"] for r in long_eligible), default=None),
               "model": min(long_eligible, key=lambda r: r["rate"])["model"] if long_eligible else None,
               "eligible_models": len(long_eligible),
               "models_below_0_50": sum(1 for r in long_eligible if r["rate"] < 0.5), "threshold": "< 0.50"},
        "C4": {"observed": c4["ratio"], "ci95": c4["ci95"], "threshold": ">= 0.5",
               "within_mismatch": r6(1 - within["long"]["exact"]["rate"]) if within["long"]["exact"]["rate"] is not None else None,
               "between_mismatch": r6(1 - between["long"]["exact"]["rate"]) if between["long"]["exact"]["rate"] is not None else None},
        "C5": {"observed": overlap, "atlas_ci95": a_ci, "atlas_rate": atlas["same_model"]["rate"],
               "this_study_ci95": s_ci, "this_study_rate": cons_short["same_model_by_hash"]["rate"],
               "threshold": "intervals overlap"},
    }
    for cid, c in claims.items():
        o = c["observed"]
        if o is None:
            c["verdict"] = "not testable"
        elif cid in ("C1",):
            c["verdict"] = "supported" if o >= 0.99 else "not supported"
        elif cid == "C2":
            c["verdict"] = "supported" if o >= 0.95 else "not supported"
        elif cid == "C3":
            c["verdict"] = "supported" if o < 0.50 else "not supported"
        elif cid == "C4":
            c["verdict"] = "supported" if o >= 0.5 else "not supported"
        else:
            c["verdict"] = "supported" if o else "not supported"

    sent_tx = [r for r in list(run.get("txs", {}).values()) + list(run.get("precheck", {}).values()) if r.get("tx")]
    summary = {
        "schema": "consensus-noise-floor.summary.v1",
        "prereg_sha256": prereg["sha256"], "prereg_registered_at_utc": prereg["registered_at_utc"],
        "transactions": {"sent_total": run["sent"], "deployments": 2, "precheck": len(run.get("precheck", {})),
                         "main": len(run.get("txs", {})),
                         "finalized": sum(1 for r in sent_tx if r.get("status") == "FINALIZED"),
                         "result_names": dict(Counter(str(r.get("result_name")) for r in sent_tx)),
                         "in_main_sample": len({r["tx"] for r in sample}), "salted": run.get("salt_main")},
        "seats": {"all": len(rows), "in_main_sample": len(sample), "with_output": len(out_rows),
                  "idle_or_no_output": len(sample) - len(out_rows),
                  "truncated_v1": sum(1 for r in out_rows if r["truncated"] and r["contract"] == "v1"),
                  "prefix_only_v2": sum(1 for r in out_rows if r["truncated"] and r["contract"] == "v2"),
                  "billed": sum(1 for r in out_rows if r["billed"]),
                  "by_class": dict(Counter(r["class"] for r in out_rows))},
        "models_seen": sorted({r["model"] for r in out_rows if r["model"]}),
        "undetermined_pairs": {"%s.%s" % k: v for k, v in sorted(und.items())},
        "within_model": within, "between_model": between, "noise_ratio_within_over_between_mismatch": noise_ratio,
        "per_model_long_eligible": long_eligible,
        "first_divergence": {"long": first_div(mism_long)},
        "leader_recheck_match": recheck,
        "consensus_same_model_disagree": {"short": cons_short, "long": cons_long},
        "validator_disagree_votes_by_leader_model": {"%s.%s" % k: v for k, v in sorted(dis.items())},
        "atlas": atlas,
        "precheck": json.load(open(os.path.join(DATA, "precheck.json"), encoding="utf-8")),
        "claims": claims,
        "exploratory": exploratory,
        "bootstrap": {"reps": REPS, "seed": SEED, "unit": "transaction, resampled within prompt id"},
    }
    summary["precheck"].pop("rule", None)
    with open(os.path.join(DATA, "summary.json"), "w", encoding="utf-8") as f:
        json.dump(summary, f, indent=1, sort_keys=True, ensure_ascii=False)
        f.write("\n")
    return summary


def main():
    s = analyze()
    for cid, c in s["claims"].items():
        print(cid, c["verdict"], c["observed"], c.get("ci95", ""))


if __name__ == "__main__":
    main()
