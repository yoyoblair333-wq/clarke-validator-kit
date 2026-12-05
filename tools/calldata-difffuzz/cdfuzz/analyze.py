"""Turn the compact matrices into data/summary.json and the CSV tables. Offline, deterministic.

Root causes are assigned by explicit rules (below), never by hand. A divergence that no rule
explains is reported as "unexplained" and fails the run's own consistency test.
"""
import collections
import csv
import gzip
import json
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
from cdfuzz import ct, specref  # noqa: E402
from cdfuzz.pins import ENCODERS, DECODERS, LATEST, REFERENCE  # noqa: E402

DATA = os.path.join(ROOT, "data")
BROKEN_ENC = ["broken-utf16sort", "broken-negoff"]
BROKEN_DEC = ["broken-overlong"]


def rj(p):
    op = gzip.open if p.endswith(".gz") else open
    with op(p, "rt") as f:
        return [json.loads(x) for x in f]


def has_lone_surrogate(ct_s):
    if ct_s is None:
        return None
    v = ct.loads(ct_s)
    stack = [v]
    while stack:
        x = stack.pop()
        if isinstance(x, str):
            if any(0xD800 <= ord(c) <= 0xDFFF for c in x):
                return True
        elif isinstance(x, dict):
            for k, y in x.items():
                if any(0xD800 <= ord(c) <= 0xDFFF for c in k):
                    return True
                stack.append(y)
        elif isinstance(x, list):
            stack.extend(x)
    return False


def latest_only(codes, impls):
    return "".join(c for c, i in zip(codes, impls) if i in LATEST)


def c1_summary():
    m = rj(os.path.join(DATA, "c1", "matrix.jsonl.gz"))
    div = {r["id"]: r for r in rj(os.path.join(DATA, "c1", "divergent.jsonl.gz"))}
    vals = {r["id"]: r for r in rj(os.path.join(DATA, "c1", "values.jsonl.gz"))}
    causes = collections.Counter()
    js_canon = collections.Counter()
    rows = []
    for r in m:
        e, dd = r["e"], r["dd"]
        enc_div = len(set(e) - {"U"}) > 1
        dec_div = len(set(dd)) > 1
        if not (enc_div or dec_div):
            continue
        v = vals[r["id"]]
        lone = has_lone_surrogate(v["ct"])
        cause = None
        if enc_div and lone and e == "====XUU":
            cause = "RC1_js_encodes_lone_surrogate"
            o = div[r["id"]]["dec_of_other"].get("genlayer-js@2.2.0") or {}
            ref_ok = (o.get(REFERENCE) or {}).get("ok")
            h = div[r["id"]]["enc"]["genlayer-js@2.2.0"].get("h", "")
            viol = specref.analyse(bytes.fromhex(h))[1] if h and not h.startswith("sha:") else ["?"]
            js_canon["valid_calldata" if ref_ok == 1 else "invalid_calldata:" + "+".join(viol)] += 1
        elif enc_div and not lone and r["ref_ok"] == 0 and r["s"] == "deep":
            cause = "RC3_python_recursion_limit_on_encode"
        elif dec_div and r["s"] == "deep" and dd == "======RR":
            cause = "RC2_rust_rc7_depth_limit_128_on_decode"
        elif enc_div and lone and r["s"] == "deep":
            cause = "RC1_js_encodes_lone_surrogate"
        else:
            cause = "unexplained"
        causes[cause] += 1
        enc_latest = latest_only(e, ENCODERS)
        dec_latest = latest_only(dd, DECODERS)
        skew_only = not (len(set(enc_latest) - {"U"}) > 1 or len(set(dec_latest)) > 1)
        rows.append({"id": r["id"], "stratum": r["s"], "depth": r["d"], "cause": cause, "enc": e, "dec": dd,
                     "lone_surrogate": lone, "version_skew_only": skew_only})
    # power checks: broken encoders flagged on values the reference encodes
    p = collections.Counter()
    for r in m:
        if r["ref_ok"] != 1:
            continue
        for k, impl in enumerate(BROKEN_ENC):
            p[impl] += r["eb"][k] == "X"
    n_ok = sum(1 for r in m if r["ref_ok"] == 1)
    strata = collections.Counter(r["s"] for r in m)
    return {
        "n_values": len(m), "strata": dict(sorted(strata.items())),
        "reference_encodes": n_ok, "reference_refuses": len(m) - n_ok,
        "divergent_values": len(rows),
        "divergent_by_cause": dict(sorted(causes.items())),
        "divergent_version_skew_only": sum(1 for x in rows if x["version_skew_only"]),
        "rc1_genlayer_js_output": dict(sorted(js_canon.items())),
        "decoders_agree_on_reference_bytes": sum(1 for r in m if r["ref_ok"] == 1 and len(set(r["dd"])) == 1),
        "power": {impl: {"flagged": p[impl], "of": n_ok} for impl in BROKEN_ENC},
    }, rows


def c2_summary():
    m = rj(os.path.join(DATA, "c2", "matrix.jsonl.gz"))
    inputs = {x["id"]: x for x in rj(os.path.join(DATA, "c2", "inputs.jsonl.gz"))}
    by_fam = collections.defaultdict(collections.Counter)
    accept_invalid = collections.Counter()
    timeouts = collections.Counter()
    rule_dis = collections.Counter()
    dis_rows = []
    for r in m:
        codes = dict(zip(DECODERS, r["c"]))
        acc = {d for d, c in codes.items() if c in "=XA"}
        by_fam[r["f"]]["n"] += 1
        if r["ref_ok"] != 1:
            for d in acc:
                accept_invalid[d] += 1
        for d, c in codes.items():
            if c in "TW":
                timeouts[d] += 1
        disagree = 0 < len(acc) < len(DECODERS) or "X" in r["c"] or "T" in r["c"]
        if disagree:
            by_fam[r["f"]]["disagree"] += 1
            viol = specref.analyse(bytes.fromhex(inputs[r["id"]]["h"]))[1]
            key = "+".join(viol) or "none"
            rule_dis[key] += 1
            dis_rows.append({"id": r["id"], "family": r["f"], "rules": key, "codes": r["c"],
                             "latest_only_disagree": len({codes[d] in "=XA" for d in LATEST}) > 1 or any(
                                 codes[d] in "XT" for d in LATEST)})
    # P3: the broken overlong decoder must accept at least one input the reference rejects
    p3 = sum(1 for r in m if r["ref_ok"] != 1 and r["cb"][0] == "A")
    W = json.load(open(os.path.join(DATA, "withheld.json")))
    return {
        "n_inputs": len(m), "n_family": sum(1 for r in m if r["f"] != "M_mutant"),
        "n_mutants": sum(1 for r in m if r["f"] == "M_mutant"),
        "withheld_inputs": W["c2_inputs"], "withheld_mutants": W.get("c2_mutants", 0),
        "withheld_inputs_by_decoder": W["c2_by_decoder"],
        "n_inputs_total": len(m) + W["c2_inputs"],
        "n_mutants_total": sum(1 for r in m if r["f"] == "M_mutant") + W.get("c2_mutants", 0),
        "reference_rejects": sum(1 for r in m if r["ref_ok"] != 1),
        "inputs_with_disagreement": len(dis_rows),
        "disagreement_version_skew_only": sum(1 for x in dis_rows if not x["latest_only_disagree"]),
        "by_family": {f: dict(c) for f, c in sorted(by_fam.items())},
        "disagreements_by_rule": dict(sorted(rule_dis.items(), key=lambda x: -x[1])),
        "accepts_input_reference_rejects": {d: accept_invalid[d] for d in DECODERS},
        "no_answer_in_public_subset": {d: timeouts[d] for d in DECODERS},
        "power_P3_broken_overlong_flagged": p3,
    }, dis_rows


def controls_summary():
    k1 = rj(os.path.join(DATA, "controls", "k1_corpus_decode.jsonl"))
    k2 = rj(os.path.join(DATA, "controls", "k2_corpus_encode.jsonl"))
    out = {"K1": {}, "K2": {}}
    for corpus in sorted({x["corpus"] for x in k1}):
        xs = [x for x in k1 if x["corpus"] == corpus]
        acc = [x for x in xs if x["ref_ok"] == 1]
        out["K1"][corpus] = {
            "files": len(xs), "reference_accepts": len(acc),
            "accepted_all_identical": sum(1 for x in acc if set(x["c"]) == {"="}),
            "reference_rejects": len(xs) - len(acc),
            "rejected_inputs_accepted_by": {d: sum(1 for x in xs if x["ref_ok"] != 1 and x["c"][i] == "A")
                                            for i, d in enumerate(DECODERS)},
            "withheld_rows_by": {d: sum(1 for x in xs if x["c"][i] in "TW") for i, d in enumerate(DECODERS)},
        }
    out["K2"] = {"files_materialised": len(k2), "all_encoders_identical": sum(1 for x in k2 if set(x["c"]) == {"="}),
                 "reference_refuses": sum(1 for x in k2 if x["ref_ok"] != 1)}
    return out


def write_csv(path, rows, cols):
    with open(path, "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=cols, extrasaction="ignore")
        w.writeheader()
        for r in rows:
            w.writerow(r)


def main():
    c1, c1rows = c1_summary()
    c2, c2rows = c2_summary()
    k = controls_summary()
    e1 = rj(os.path.join(DATA, "e1_flavors.jsonl"))
    live_p = os.path.join(DATA, "live", "run.json")
    live = json.load(open(live_p)) if os.path.exists(live_p) else None
    summary = {
        "schema": "calldata-difffuzz.summary.v1",
        "prereg_sha256": open(os.path.join(DATA, "prereg.sha256")).read().split()[0],
        "encoders": ENCODERS, "decoders": DECODERS, "reference": REFERENCE, "latest": LATEST,
        "C1": c1, "C2": c2, "controls": k,
        "withheld_for_private_disclosure": json.load(open(os.path.join(DATA, "withheld.json"))),
        "E1_flavors": [{k2: v for k2, v in x.items() if k2 != "example"} for x in e1],
        "C3_live": None if live is None else {
            "transactions_sent": live["sent"], "max_tx": live["max_tx"], "requests": live.get("requests"),
            "probes": {key: {kk: p.get(kk) for kk in ("candidate", "kind", "ok", "status", "result_name", "result_hex",
                                                      "error", "last_after", "prediction")}
                       for key, p in sorted(live["probes"].items())}},
    }
    with open(os.path.join(DATA, "summary.json"), "w") as f:
        json.dump(summary, f, indent=1, sort_keys=True)
    write_csv(os.path.join(DATA, "c1_divergences.csv"), c1rows,
              ["id", "stratum", "depth", "cause", "enc", "dec", "lone_surrogate", "version_skew_only"])
    write_csv(os.path.join(DATA, "c2_disagreements.csv"), c2rows,
              ["id", "family", "rules", "codes", "latest_only_disagree"])
    print(json.dumps({"C1": {k2: c1[k2] for k2 in ("divergent_values", "divergent_by_cause", "rc1_genlayer_js_output",
                                                   "power")},
                      "C2": {k2: c2[k2] for k2 in ("inputs_with_disagreement", "disagreements_by_rule",
                                                   "accepts_input_reference_rejects", "withheld_inputs",
                                                   "power_P3_broken_overlong_flagged")},
                      "controls": k}, indent=1))


if __name__ == "__main__":
    main()
