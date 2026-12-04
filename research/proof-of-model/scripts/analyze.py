#!/usr/bin/env python3
"""All numbers in the README: classifier, held-out evaluation, pooling, attestation.

    python scripts/analyze.py          # reads data/probe_seats.jsonl.gz and data/seats.jsonl.gz

Writes data/summary.json and the CSV tables listed in the README, then charts.
Deterministic: every random draw is seeded (pom.model.SEED).
"""
import csv, gzip, json, math, sys
from collections import Counter, defaultdict
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(HERE))
from pom.attest import attestation_rates, network_false_flags        # noqa: E402
from pom.batteries import BATTERIES, battery_of                      # noqa: E402
from pom.features import FEATURES, featurize, parse_stdout, vector   # noqa: E402
from pom.labels import maker_of                                      # noqa: E402
from pom import model as M                                           # noqa: E402
from pom import tokens as T                                          # noqa: E402

DATA = HERE / "data"
KS = [1, 2, 3, 4, 5, 6, 8]
TAU = 0.05


def load(name):
    p = DATA / name
    if not p.exists():
        return []
    with gzip.open(p, "rt") as f:
        return [json.loads(l) for l in f if l.strip()]


def write_csv(name, rows, header):
    with open(DATA / name, "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(header)
        w.writerows(rows)


def probe_table(seats):
    rows = []
    for s in seats:
        b = battery_of(s["source"])
        text = parse_stdout(s.get("stdout"))
        if not b or not text or not s.get("tokens_in"):
            continue
        billed_ok = (s.get("billed_label") or "") == s["label"]
        f = featurize(text, b, len(BATTERIES[b]), s["tokens_in"], s["tokens_out"])
        rows.append({**s, "battery": b, "answer": text, "feat": f, "billed_ok": billed_ok})
    return rows


def evaluate(rows, feats, folds, classes, C=0.5):
    X = np.array([[r["feat"][k] for k in feats] for r in rows])
    y = np.array([r["family"] for r in rows])
    P = M.cross_val_proba(X, y, folds, classes, C=C)
    pred = np.array([classes[i] for i in P.argmax(1)])
    return P, pred, y


def main():
    probe = probe_table(load("probe_seats.jsonl.gz"))
    wild = load("seats.jsonl.gz")
    out = {"generated_by": "scripts/analyze.py", "seed": M.SEED}

    # ------------------------------------------------------------------ data
    fam_n = Counter(r["family"] for r in probe)
    keep = {f for f, n in fam_n.items() if n >= 4}          # need >= 4 answers to cross-validate a family
    rows = [r for r in probe if r["family"] in keep]
    classes = sorted(keep)
    txs = sorted({r["tx"] for r in rows})
    out["probe"] = {
        "seats_with_answer": len(probe), "answers_used": len(rows), "transactions": len(txs),
        "validators": len({r["vid"] for r in rows}), "families": len(classes),
        "families_dropped_too_few": sorted(set(fam_n) - keep),
        "answers_per_family": dict(sorted(Counter(r["family"] for r in rows).items())),
        "answers_per_battery": dict(sorted(Counter(r["battery"] for r in rows).items())),
        "billed_label_differs": sum(not r["billed_ok"] for r in rows),
        "by_mode": dict(Counter(r["mode"] for r in rows)),
    }
    groups = [r["tx"] for r in rows]
    folds = M.grouped_folds(groups, k=5)
    allf = list(FEATURES)

    # ------------------------------------------------------------------ E1 main
    P, pred, y = evaluate(rows, allf, folds, classes)
    correct = (pred == y).astype(int)
    acc = float(correct.mean())
    lo, hi = M.cluster_bootstrap_acc(correct, groups)
    maj = Counter(y).most_common(1)[0][1] / len(y)
    mk_true = [maker_of(f) for f in y]
    mk_pred = [maker_of(f) for f in pred]
    out["main"] = {"accuracy": acc, "ci95_cluster_bootstrap": [lo, hi], "n": int(len(y)),
                   "majority_baseline": maj, "chance": 1 / len(classes),
                   "maker_accuracy": float(np.mean([a == b for a, b in zip(mk_true, mk_pred)])),
                   "macro_recall": float(np.mean([np.mean(pred[y == c] == c) for c in classes]))}
    cm = M.confusion(y, pred, classes)
    write_csv("confusion_matrix.csv", [[c] + list(map(int, cm[i])) for i, c in enumerate(classes)],
              ["true \\ predicted"] + classes)
    per = []
    for i, c in enumerate(classes):
        n = int(cm[i].sum()); k = int(cm[i, i])
        wl, wh = M.wilson(k, n)
        conf_with = [classes[j] for j in np.argsort(-cm[i]) if j != i and cm[i, j] > 0][:2]
        per.append([c, maker_of(c), n, k, round(k / n, 3), round(wl, 3), round(wh, 3), ";".join(conf_with)])
    write_csv("per_family.csv", per, ["family", "maker", "answers", "correct", "recall", "ci_lo", "ci_hi",
                                      "most_confused_with"])
    out["per_family_recall"] = {r[0]: r[4] for r in per}

    # ------------------------------------------------------------------ E2 feature groups (ablation)
    tok = ["tok_in_per_char", "log_tok_out_per_char"]
    selfid = [k for k in allf if k.startswith("self_")]
    sets = {"all features": allf, "token counts only (2)": tok,
            "self-identification only": selfid,
            "text only (no token counts)": [k for k in allf if k not in tok],
            "text, no self-identification, no token counts": [k for k in allf if k not in tok + selfid]}
    abl = []
    for name, fs in sets.items():
        _, pr, yy = evaluate(rows, fs, folds, classes)
        cc = (pr == yy).astype(int)
        l2, h2 = M.cluster_bootstrap_acc(cc, groups)
        abl.append([name, len(fs), round(cc.mean(), 4), round(l2, 4), round(h2, 4)])
    write_csv("ablation.csv", abl, ["feature set", "features", "accuracy", "ci_lo", "ci_hi"])
    out["ablation"] = {a[0]: {"accuracy": a[2], "ci95": [a[3], a[4]]} for a in abl}

    # ------------------------------------------------------------------ E3 leave one battery out
    bf = np.array(["ABCD".index(r["battery"]) for r in rows])
    _, prb, yb = evaluate(rows, allf, bf, classes)
    ccb = (prb == yb).astype(int)
    out["leave_one_battery_out"] = {"accuracy": float(ccb.mean()),
                                    "ci95": list(M.cluster_bootstrap_acc(ccb, groups)),
                                    "by_battery": {b: float(ccb[bf == i].mean()) for i, b in enumerate("ABCD") if (bf == i).any()}}

    # ------------------------------------------------------------------ E4 leave one validator out
    fam_vids = defaultdict(set)
    for r in rows:
        fam_vids[r["family"]].add(r["vid"])
    lovo = []
    X = np.array([[r["feat"][k] for k in allf] for r in rows]); Y = np.array([r["family"] for r in rows])
    V = np.array([r["vid"] for r in rows])
    for fam, vids in sorted(fam_vids.items()):
        if len(vids) < 2:
            continue
        for v in sorted(vids):
            te = V == v
            clf = M.make_clf().fit(X[~te], Y[~te])
            pr = clf.predict(X[te])
            lovo.append([fam, v, int(te.sum()), round(float(np.mean(pr == fam)), 3),
                         Counter(pr).most_common(1)[0][0]])
    write_csv("leave_one_validator_out.csv", lovo, ["family", "validator", "answers", "attributed_to_family",
                                                     "most_common_prediction"])
    if lovo:
        tot = sum(r[2] for r in lovo)
        out["leave_one_validator_out"] = {"validators": len(lovo), "answers": tot,
                                          "accuracy": sum(r[2] * r[3] for r in lovo) / tot}

    # ------------------------------------------------------------------ E5 pooling k answers
    units = [r["vid"] for r in rows]
    akk = M.accuracy_vs_k(P, y, units, classes, KS)
    write_csv("accuracy_vs_k.csv", [[k, round(a, 4), n, u] for k, (a, n, u) in akk.items()],
              ["answers_pooled", "accuracy", "draws", "validators"])
    out["accuracy_vs_k"] = {str(k): {"accuracy": a, "validators": u} for k, (a, n, u) in akk.items()}

    # ------------------------------------------------------------------ E6 attestation check
    att = []
    for k in KS:
        for tau in (0.01, 0.02, 0.05, 0.1, 0.2):
            r = attestation_rates(P, y, units, classes, k, tau)
            att.append([k, tau, round(r["fpr"], 4), r["fpr_n"], round(r["detect"], 4), r["detect_n"], r["pairs"]])
    write_csv("attestation.csv", att, ["k", "tau", "false_positive_rate", "fpr_draws", "detection_rate",
                                       "detect_draws", "substitution_pairs"])
    out["attestation"] = {f"k{a[0]}_tau{a[1]}": {"fpr": a[2], "detect": a[4]} for a in att}
    # cross-maker substitutions only (e.g. claims Anthropic, runs Google)
    cm_rows = []
    for k in KS:
        r = attestation_rates(P, y, units, classes, k, TAU, claim_filter=lambda a, c: maker_of(a) != maker_of(c))
        s = attestation_rates(P, y, units, classes, k, TAU, claim_filter=lambda a, c: maker_of(a) == maker_of(c))
        cm_rows.append([k, round(r["detect"], 4), round(s["detect"], 4) if s["detect_n"] else ""])
    write_csv("attestation_by_substitution.csv", cm_rows, ["k", "detect_cross_maker", "detect_same_maker"])
    out["attestation_tau"] = TAU

    # ------------------------------------------------------------------ E7 open set: unseen family
    oset = []
    for fam in classes:
        te = Y == fam
        cls2 = [c for c in classes if c != fam]
        clf = M.make_clf().fit(X[~te], Y[~te])
        p = clf.predict_proba(X[te])
        L = np.log(np.clip(p, 1e-4, 1))
        vids = V[te]
        for k in (1, 3, 5):
            flags = n = 0
            rng = np.random.default_rng(M.SEED)
            for v in set(vids):
                idx = np.where(vids == v)[0]
                if len(idx) < k:
                    continue
                for _ in range(200):
                    pick = rng.choice(idx, k, replace=False)
                    post = M.pooled_posterior(L[pick])
                    # the validator claims each reference family in turn; count claims flagged
                    flags += int(np.sum(post < TAU)); n += len(post)
            if n:
                oset.append([fam, k, round(flags / n, 4), n])
    write_csv("open_set.csv", oset, ["unseen_family", "k", "share_of_claims_flagged", "claim_draws"])

    # ------------------------------------------------------------------ E8 coefficients
    clf = M.make_clf().fit(X, Y)
    lr = clf[-1]
    coef = []
    for i, c in enumerate(lr.classes_):
        top = np.argsort(-lr.coef_[i])[:3]
        coef.append([c] + [f"{allf[j]} ({lr.coef_[i][j]:+.2f})" for j in top])
    write_csv("top_features_per_family.csv", coef, ["family", "1st", "2nd", "3rd"])
    imp = np.abs(lr.coef_).mean(0)
    write_csv("feature_importance.csv", [[allf[j], round(float(imp[j]), 4), FEATURES[allf[j]]]
                                         for j in np.argsort(-imp)], ["feature", "mean_abs_weight", "meaning"])

    # ------------------------------------------------------------------ descriptive: tokenizer and self-ID
    desc = []
    for fam in classes:
        rr = [r for r in rows if r["family"] == fam]
        tpc = [r["feat"]["tok_in_per_char"] for r in rr]
        hid = [r["tokens_out"] / max(len(r["answer"]) / 4, 1) for r in rr]
        sid = Counter(next((k[5:] for k in selfid if r["feat"][k] == 1 and k != "self_none"), "none") for r in rr)
        desc.append([fam, maker_of(fam), len(rr), round(float(np.median(tpc)), 4), round(float(np.min(tpc)), 4),
                     round(float(np.max(tpc)), 4), round(float(np.median(hid)), 2),
                     sid.most_common(1)[0][0], round(sid.most_common(1)[0][1] / len(rr), 2)])
    write_csv("family_signatures.csv", desc, ["family", "maker", "answers", "tok_in_per_char_median", "min", "max",
                                              "output_tokens_per_visible_token_median", "self_id_most_common",
                                              "self_id_share"])
    out["family_signatures"] = {d[0]: {"tok_in_per_char": d[3], "out_per_visible": d[6], "self_id": d[7],
                                       "self_id_share": d[8]} for d in desc}
    mism = sum(1 for r in rows
               if maker_of(r["family"]).lower() not in ("other",)
               and r["feat"]["self_none"] == 0
               and r["feat"].get("self_" + {"OpenAI": "openai", "Google": "google", "Anthropic": "anthropic",
                                            "DeepSeek": "deepseek", "xAI": "xai", "Mistral": "mistral",
                                            "Moonshot": "moonshot", "Alibaba": "alibaba", "Zhipu": "zhipu",
                                            "MiniMax": "minimax", "Meta": "meta"}.get(maker_of(r["family"]), "x"), 0) == 0)
    out["self_id_names_other_maker"] = mism

    out["token_exact"] = token_exact(rows, folds)

    # ------------------------------------------------------------------ wild receipts: tokenizer only
    out["wild"] = wild_tokens_both(wild)

    # ------------------------------------------------------------------ protocol costs
    out["protocol"] = protocol_numbers(out)
    (DATA / "summary.json").write_text(json.dumps(out, indent=1, default=float))
    # per-answer table (no addresses; answers are model text on fixed questions)
    with gzip.open(DATA / "probe_answers.csv.gz", "wt", newline="") as f:
        w = csv.writer(f)
        w.writerow(["tx", "validator", "family", "gateway", "mode", "battery", "tokens_in", "tokens_out",
                    "fold", "predicted", "answer"] + allf)
        for r, fo, pr in zip(rows, folds, pred):
            w.writerow([r["tx"], r["vid"], r["family"], r["gateway"], r["mode"], r["battery"], r["tokens_in"],
                        r["tokens_out"], int(fo), pr, r["answer"]] + [round(r["feat"][k], 5) for k in allf])
    print(json.dumps({k: out[k] for k in ("probe", "main", "ablation", "leave_one_battery_out")}, indent=1,
                     default=float))
    from pom import charts
    charts.render(HERE)


SELF_KEY = {"OpenAI": "openai", "Google": "google", "Anthropic": "anthropic", "DeepSeek": "deepseek", "xAI": "xai",
            "Mistral": "mistral", "Moonshot": "moonshot", "Alibaba": "alibaba", "Zhipu": "zhipu", "MiniMax": "minimax",
            "Meta": "meta"}


def clean(r):
    """Reference seat for a signature: its answer names its configured maker, or names no
    other maker. Families that call themselves ChatGPT (several do) stay in as long as no
    *other* family's maker is named... except OpenAI, which is then indistinguishable; so a
    seat is excluded only when it names Google/Anthropic/etc. while configured otherwise."""
    own = SELF_KEY.get(maker_of(r["family"]))
    named = [k[5:] for k, v in r["feat"].items() if k.startswith("self_") and k != "self_none" and v == 1]
    return (own in named) or not [n for n in named if n not in (own, "openai")]


def token_exact(rows, folds):
    """Exact input-token count for a fixed battery prompt, as a tokenizer signature.

    For each (battery, family) the modal count in the training folds is the family's
    signature; a held-out seat is matched to every family whose signature equals its count.
    Also: seats whose count matches another family's signature and not their own label's,
    i.e. the answer came through a different tokenizer than the configured model's."""
    sig_all = defaultdict(Counter)
    for r in rows:
        if clean(r):
            sig_all[(r["battery"], r["family"])][r["tokens_in"]] += 1
    table = []
    for (b, f), c in sorted(sig_all.items()):
        mode, n = c.most_common(1)[0]
        table.append([b, f, mode, n, sum(c.values()), round(n / sum(c.values()), 3)])
    write_csv("token_signatures.csv", table, ["battery", "family", "modal_input_tokens", "seats_at_mode", "seats",
                                              "share_at_mode"])
    hit = amb = n = 0
    sizes = []
    for f in sorted(set(folds)):
        sig = defaultdict(Counter)
        for r, fo in zip(rows, folds):
            if fo != f and clean(r):
                sig[(r["battery"], r["family"])][r["tokens_in"]] += 1
        mode = {k: c.most_common(1)[0][0] for k, c in sig.items()}
        for r, fo in zip(rows, folds):
            if fo != f:
                continue
            match = {fam for (b, fam), m in mode.items() if b == r["battery"] and m == r["tokens_in"]}
            n += 1
            sizes.append(len(match))
            hit += int(match == {r["family"]})
            amb += int(r["family"] in match and len(match) > 1)
    modal = {(b, f): m for b, f, m, *_ in table}
    mism = []
    for r in rows:
        own = modal.get((r["battery"], r["family"]))
        others = sorted(f for (b, f), m in modal.items() if b == r["battery"] and m == r["tokens_in"] and f != r["family"])
        if r["tokens_in"] != own and others:
            mism.append([r["tx"], r["vid"], r["family"], r["gateway"], r["battery"], r["tokens_in"], own,
                         ";".join(others), int(r["tokens_out"]),
                         next((k[5:] for k in r["feat"] if k.startswith("self_") and k != "self_none"
                               and r["feat"][k] == 1), "none")])
    write_csv("tokenizer_mismatch.csv", mism, ["tx", "validator", "configured_family", "gateway", "battery",
                                               "input_tokens", "configured_family_signature",
                                               "families_with_this_signature", "output_tokens", "self_id"])
    return {"seats": n, "unique_correct": hit / n if n else None, "correct_but_shared": amb / n if n else None,
            "no_match": sum(1 for x in sizes if x == 0) / n if n else None,
            "mismatch_seats": len(mism), "mismatch_validators": len({m[1] for m in mism}),
            "mismatch_by_configured_family": dict(Counter(m[2] for m in mism)),
            "mismatch_signature_families": dict(Counter(m[7] for m in mism))}


def strict_eq_txs():
    """Equivalence-benchmark LLM transactions run under strict_eq: every seat re-runs the
    same function, so every seat sends the same prompt (equivalence-benchmark/data/runs.jsonl)."""
    p = HERE.parent / "equivalence-benchmark" / "data" / "runs.jsonl"
    out = set()
    if p.exists():
        for l in open(p):
            r = json.loads(l)
            if r.get("tx") and r.get("principle") == "strict" and r.get("task") in ("classify", "summarize", "extract"):
                out.add(r["tx"].lower())
    return out


def wild_tokens_both(wild):
    allg = wild_tokens(wild)
    st = strict_eq_txs()
    strict = wild_tokens([s for s in wild if s["tx"].lower() in st], csv_name="wild_tokenizer_offsets_strict.csv")
    return {"all_llm_transactions": allg, "strict_eq_same_prompt": strict}


def wild_tokens(wild, csv_name="wild_tokenizer_offsets.csv"):
    """Tokenizer attribution on the earlier studies' receipts: seats of one transaction round
    in the same mode are grouped as if they sent the same prompt (true only under strict_eq).
    Held out by transaction (5 folds)."""
    groups = defaultdict(list)
    for s in wild:
        if s.get("tokens_in") and s.get("family") and (s.get("billed_label") or "") == s["label"]:
            groups[(s["tx"], s["round"], s["mode"])].append(s)
    groups = {k: v for k, v in groups.items() if len(v) >= 2 and len({s["family"] for s in v}) >= 2}
    if not groups:
        return {"groups": 0}
    keys = sorted(groups)
    folds = M.grouped_folds([k[0] for k in keys], k=5)
    hits = tot = mk = 0
    per = defaultdict(lambda: [0, 0])
    rows_out = []
    for f in range(5):
        tr = [(k, s["family"], math.log(s["tokens_in"])) for k, fo in zip(keys, folds) if fo != f
              for s in groups[k]]
        m, sd, _ = T.fit_offsets(tr)
        for k, fo in zip(keys, folds):
            if fo != f:
                continue
            gr = [(s["family"], math.log(s["tokens_in"])) for s in groups[k]]
            for i, (fam, lt) in enumerate(gr):
                if fam not in m:
                    continue
                p, res = T.attribute(gr, i, m, sd)
                if p is None:
                    continue
                tot += 1; hits += int(p == fam); mk += int(maker_of(p) == maker_of(fam))
                per[fam][0] += int(p == fam); per[fam][1] += 1
    m_all, sd_all, _ = T.fit_offsets([(k, s["family"], math.log(s["tokens_in"])) for k in keys for s in groups[k]])
    write_csv(csv_name,
              [[f, round(math.exp(v), 4), round(sd_all[f], 4), per[f][1], round(per[f][0] / per[f][1], 3) if per[f][1] else ""]
               for f, v in sorted(m_all.items(), key=lambda kv: kv[1])],
              ["family", "relative_tokens_for_same_prompt", "residual_sd_log", "held_out_seats", "held_out_recall"])
    return {"groups": len(groups), "transactions": len({k[0] for k in keys}), "seats": tot,
            "accuracy": hits / tot if tot else None, "ci95": list(M.wilson(hits, tot)),
            "maker_accuracy": mk / tot if tot else None, "families": len(m_all),
            "chance": 1 / max(len(m_all), 1)}


def protocol_numbers(out):
    """False flags a year for a 100-validator network checking each validator weekly, at the
    chosen (k, tau); and the probe's on-chain footprint."""
    res = {}
    for k in (3, 5, 8):
        a = out["attestation"].get(f"k{k}_tau{TAU}")
        if a:
            res[f"k{k}"] = {"fpr": a["fpr"], "detect": a["detect"],
                            "expected_false_flags_per_year_100_validators_weekly": network_false_flags(a["fpr"], 100, 52)}
    return res


if __name__ == "__main__":
    main()
