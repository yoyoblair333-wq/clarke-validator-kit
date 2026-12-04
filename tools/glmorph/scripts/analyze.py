#!/usr/bin/env python3
"""Score the live run and the offline code-layer checks.

    python scripts/analyze.py

Reads   seeds/seeds.json, data/runs.jsonl, data/tx/<hash>.json, data/deployments.json
Writes  data/observations.csv   one row per judged item per transaction (collapsed / n/a items too)
        data/scored.csv         every non-original observation with its flip and consensus change
        data/codelayer.json     the contracts' deterministic layers under every relation (no network)
        data/summary.json       every number the README quotes
No network.
"""
import csv
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT)
from glmorph.relations import RELATIONS, LIVE_RELATIONS  # noqa: E402
from glmorph.runner import plan, Store, observations, score, summarize, dissent_vs_flip, state, baselines  # noqa: E402
from glmorph.stats import rate, fisher  # noqa: E402
from glmorph import subjects as SUBJ  # noqa: E402
from glmorph import codelayer  # noqa: E402

DATA = os.path.join(ROOT, "data")
CONTROLS = 2


def write_csv(path, rows, cols):
    with open(path, "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=cols, extrasaction="ignore")
        w.writeheader()
        for r in rows:
            w.writerow({k: (json.dumps(r.get(k)) if isinstance(r.get(k), (list, dict)) else r.get(k)) for k in cols})


def code_layer(seeds_doc):
    """Every relation (the offline-only spell_numbers too) through each contract's own
    deterministic code."""
    j, e, p = codelayer.jury_layer(), codelayer.eq_layer(), codelayer.pg_layer()
    out = []
    for subj, ss in seeds_doc["subjects"].items():
        for s in ss:
            base_pg = p["code"](s["text"], s["actions"]) if subj == "proposal_guard" else None
            for name, rel in RELATIONS.items():
                if name == "identity":
                    continue
                t = rel.apply(s["text"], s.get("ctx") or {})
                if t is None:
                    out.append({"subject": subj, "seed": s["id"], "relation": name, "applies": False})
                    continue
                row = {"subject": subj, "seed": s["id"], "relation": name, "applies": True, "live": rel.live}
                if subj == "jury_judge":
                    row["collapsed"] = j["canon"](t) == j["canon"](s["text"])
                    row["code_flip"] = False            # no deterministic decision in this contract
                elif subj == "eq_bench":
                    row["collapsed"] = e["canon"](t) == e["canon"](s["text"])
                    want = int(s["gold"])
                    got = e["strict_canonical"](t, want, codelayer.quote_sentence(t))
                    row["perfect_model_result"] = got
                    row["code_flip"] = got != want
                else:
                    row["collapsed"] = p["canon"](t) == p["canon"](s["text"])
                    c = p["code"](t, s["actions"])
                    row["facts_changed"] = c["facts"] != base_pg["facts"]
                    row["digest_changed"] = c["digest"] != base_pg["digest"]
                    row["code_flip"] = c["code_forces"] != base_pg["code_forces"]
                out.append(row)
    return out


def main():
    seeds_doc = json.load(open(os.path.join(ROOT, "seeds", "seeds.json")))
    store = Store(os.path.join(DATA, "runs.jsonl"), os.path.join(DATA, "tx"))
    recs = store.records()
    subs = SUBJ.build(seeds_doc)
    all_rows, all_scored, per_subject = [], [], {}
    for name, (subj, ss) in subs.items():
        jobs = plan(subj, ss, LIVE_RELATIONS, controls=CONTROLS)
        rows = observations(subj, jobs, recs, store.load_tx)
        sc = score(rows)
        all_rows += rows
        all_scored += sc
        rel = [s for s in sc if s["kind"] == "relation"]
        ctl = [s for s in sc if s["kind"] == "control"]
        per_subject[name] = {
            "seeds": len(ss), "jobs_planned": len(jobs), "jobs_sent": sum(1 for j in jobs if j["send"]),
            "jobs_decided": sum(1 for j in jobs if j["send"] and state(recs).get(j["job"], {}).get("done")),
            "relation_obs": rate(sum(s["flip"] for s in rel), len(rel)),
            "relation_obs_vs_majority": rate(sum(bool(s["flip_majority"]) for s in rel),
                                             sum(s["flip_majority"] is not None for s in rel)),
            "unstable_seeds": sum(1 for v in baselines(rows).values() if v["unstable"]),
            "contested_seeds": sum(1 for v in baselines(rows).values() if v["contested"]),
            "control_obs": rate(sum(s["flip"] for s in ctl), len(ctl)),
            "relation_consensus_changes": rate(sum(s["consensus_change"] for s in rel), len(rel)),
            "control_consensus_changes": rate(sum(s["consensus_change"] for s in ctl), len(ctl)),
            "fisher_relation_vs_control_p": round(fisher(sum(s["flip"] for s in rel), sum(not s["flip"] for s in rel),
                                                         sum(s["flip"] for s in ctl), sum(not s["flip"] for s in ctl)), 4),
            "dissent_vs_flip": dissent_vs_flip(sc, rows),
            "base_labels": {r["seed"]: r["label"] for r in rows if r["variant"] == "original"},
            "gold": {s["id"]: s["gold"] for s in ss},
        }
    table = summarize(all_scored, all_rows)

    # pooled over subjects, per relation
    pooled = {}
    for s in all_scored:
        k = s["relation"] if s["kind"] == "relation" else "control"
        d = pooled.setdefault(k, [0, 0, 0, 0])
        d[0] += int(s["flip"])
        d[1] += 1
        d[2] += int(s["consensus_change"])
        d[3] += int(bool(s["flip_majority"]))
    pooled = {k: {"flips": rate(v[0], v[1]), "consensus_changes": rate(v[2], v[1]),
                  "flips_vs_majority": rate(v[3], v[1]) if k != "control" else None} for k, v in sorted(pooled.items())}

    # transaction level: do flipped observations sit in transactions with disagreeing validators?
    tr = [s for s in all_scored if s["kind"] == "relation"]
    fa = sum(1 for s in tr if s["flip_majority"] and s["disagree_all_rounds"] > 0)
    fb = sum(1 for s in tr if s["flip_majority"] and s["disagree_all_rounds"] == 0)
    na = sum(1 for s in tr if not s["flip_majority"] and s["disagree_all_rounds"] > 0)
    nb = sum(1 for s in tr if not s["flip_majority"] and s["disagree_all_rounds"] == 0)
    tx_level = {"flip_with_disagree": fa, "flip_without": fb, "noflip_with_disagree": na, "noflip_without": nb,
                "fisher_p_greater": round(fisher(fa, fb, na, nb, "greater"), 4)}

    # the same table counted once per transaction (a ProposalGuard batch carries four items)
    per_tx = {}
    for x in tr:
        d = per_tx.setdefault(x["tx"], [False, x["disagree_all_rounds"] > 0])
        d[0] |= bool(x["flip_majority"])
    ta = sum(1 for f, dd in per_tx.values() if f and dd)
    tb = sum(1 for f, dd in per_tx.values() if f and not dd)
    tc = sum(1 for f, dd in per_tx.values() if not f and dd)
    td = sum(1 for f, dd in per_tx.values() if not f and not dd)
    tx_level["per_transaction"] = {"flip_with_disagree": ta, "flip_without": tb, "noflip_with_disagree": tc,
                                   "noflip_without": td, "fisher_p_greater": round(fisher(ta, tb, tc, td, "greater"), 4)}

    # baseline: how many transactions carried any disagreeing vote, by kind of variant
    def any_dis(rows_):
        seen = {}
        for r in rows_:
            if r.get("tx") and r.get("disagree_all_rounds") is not None:
                seen[r["tx"]] = r["disagree_all_rounds"] > 0
        return rate(sum(seen.values()), len(seen))
    disagree_tx = {"baseline": any_dis([r for r in all_rows if r["variant"] == "original" or r["variant"].startswith("control")]),
                   "transformed": any_dis([r for r in all_rows
                                           if not (r["variant"] == "original" or r["variant"].startswith("control"))])}

    # pooled baseline-agreement: verdicts that match gold at original
    acc = {n: sum(1 for k, v in d["base_labels"].items() if v == d["gold"].get(k)) for n, d in per_subject.items()}

    cl = code_layer(seeds_doc)
    sent = [r for r in recs if r.get("kind") == "sent"]
    decided = [r for r in recs if r.get("kind") == "decided"]
    deployments = json.load(open(os.path.join(DATA, "deployments.json"))) if os.path.exists(os.path.join(DATA, "deployments.json")) else {}
    summary = {
        "network": "studionet (chain 61999), https://studio.genlayer.com/api",
        "transactions_sent": len(sent), "transactions_decided": len({r["hash"] for r in decided}),
        "transactions_canceled_by_studio": sorted({r["hash"] for r in recs if r.get("kind") == "canceled"}),
        "deploy_transactions": len({r["hash"] for r in sent if r["job"].endswith("|deploy")}),
        "call_transactions_scored": len({r["tx"] for r in all_rows if r.get("label") is not None}),
        "deployments": deployments,
        "first_sent_at": min((r["at"] for r in sent), default=None), "last_decided_at": max((r["at"] for r in decided), default=None),
        "per_subject": per_subject, "table": table, "pooled_by_relation": pooled,
        "relations_pooled": rate(sum(s["flip"] for s in tr), len(tr)),
        "relations_pooled_vs_majority": rate(sum(bool(s["flip_majority"]) for s in tr), len(tr)),
        "relations_on_calm_seeds_vs_majority": rate(sum(bool(s["flip_majority"]) for s in tr if not s["seed_contested"]),
                                                    sum(1 for s in tr if not s["seed_contested"])),
        "relations_on_contested_seeds_vs_majority": rate(sum(bool(s["flip_majority"]) for s in tr if s["seed_contested"]),
                                                         sum(1 for s in tr if s["seed_contested"])),
        "relation_transactions": len({s["tx"] for s in tr}),
        "relation_transactions_with_a_flip_vs_majority": len({s["tx"] for s in tr if s["flip_majority"]}),
        "controls_pooled": rate(sum(s["flip"] for s in all_scored if s["kind"] == "control"),
                                sum(1 for s in all_scored if s["kind"] == "control")),
        "tx_level_dissent": tx_level, "disagree_tx": disagree_tx, "baseline_correct": acc,
        "code_layer": {
            "rows": len([r for r in cl if r["applies"]]),
            "collapsed": sum(1 for r in cl if r["applies"] and r["collapsed"]),
            "code_flips": [{k: r[k] for k in ("subject", "seed", "relation")} for r in cl if r["applies"] and r.get("code_flip")],
            "pg_facts_changed": sum(1 for r in cl if r["subject"] == "proposal_guard" and r["applies"] and r.get("facts_changed")),
            "pg_rows": sum(1 for r in cl if r["subject"] == "proposal_guard" and r["applies"]),
        },
    }
    write_csv(os.path.join(DATA, "observations.csv"), all_rows,
              ["subject", "job", "variant", "relation", "seed", "applies", "collapsed", "text_sha256", "tx", "label",
               "result_name", "outcome", "rounds", "r0_agree", "r0_disagree", "r0_timeout", "disagree_all_rounds",
               "model_verdict", "reasons", "facts", "digest"])
    write_csv(os.path.join(DATA, "scored.csv"), all_scored,
              ["subject", "relation", "kind", "variant", "seed", "base_label", "majority", "label", "flip", "flip_majority",
               "seed_unstable", "seed_contested", "consensus_change",
               "result_name", "rounds", "disagree_all_rounds", "tx"])
    json.dump(cl, open(os.path.join(DATA, "codelayer.json"), "w"), indent=1, sort_keys=True)
    json.dump(summary, open(os.path.join(DATA, "summary.json"), "w"), indent=1, sort_keys=True)
    print(json.dumps({k: summary[k] for k in ("transactions_sent", "transactions_decided", "relations_pooled",
                                              "relations_pooled_vs_majority", "relations_on_calm_seeds_vs_majority",
                                              "relations_on_contested_seeds_vs_majority", "controls_pooled",
                                              "tx_level_dissent", "relation_transactions",
                                              "relation_transactions_with_a_flip_vs_majority")}))
    for r in table:
        print(r)


if __name__ == "__main__":
    main()
