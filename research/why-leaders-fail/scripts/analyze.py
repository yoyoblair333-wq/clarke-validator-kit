"""Producer: classify the sample, compute the taxonomy, write data/labels.csv and data/results.json.

python3 -I scripts/analyze.py
"""
import collections
import csv
import json
import math
import os
import sys

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(HERE, "classify"))
import primary  # noqa: E402
import secondary  # noqa: E402

GROUP_ORDER = ["INTENDED", "CALLER", "CONTRACT", "SENDER_FEES", "EXTERNAL", "TIMEOUT", "UNCLASSIFIABLE"]


def wilson(k, n, z=1.959963984540054):
    if n == 0:
        return [None, None]
    p = k / n
    d = 1 + z * z / n
    c = (p + z * z / (2 * n)) / d
    h = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / d
    return [round(c - h, 4), round(c + h, 4)]


def share(k, n):
    return {"k": k, "n": n, "p": round(k / n, 4) if n else None, "ci95": wilson(k, n)}


def kappa(pairs):
    n = len(pairs)
    if not n:
        return None
    labels = sorted({a for a, _ in pairs} | {b for _, b in pairs})
    po = sum(1 for a, b in pairs if a == b) / n
    ca = collections.Counter(a for a, _ in pairs)
    cb = collections.Counter(b for _, b in pairs)
    pe = sum(ca[x] * cb[x] for x in labels) / (n * n)
    return round((po - pe) / (1 - pe), 4) if pe < 1 else 1.0


def load(path):
    return [json.loads(l) for l in open(path) if l.strip()]


PREFIXES = ("[EXPECTED]", "[EXTERNAL]", "[TRANSIENT]", "[LLM_ERROR]")


def revert_prefix(message):
    """Post hoc: the error-message prefixes the docs recommend (crafting-prompts.mdx, equivalence-principle.mdx)."""
    for p in PREFIXES:
        if message.startswith(p) or message.startswith(p[1:-1] + ":"):
            return p
    return "none"


def posthoc(sample):
    """Exploratory tables added after the sample was read (README, Deviations D2). Not pre-registered."""
    import base64
    pref = collections.Counter()
    pref_senders = collections.defaultdict(set)
    vm_unknown = collections.Counter()
    not_exec_types = collections.Counter()
    leader_only_err = 0
    for r in sample:
        f, g, det = primary.classify(r)
        if f == "NOT_EXECUTED":
            not_exec_types[str(r.get("type"))] += 1
        if g in ("NO_ERROR", "NOT_EXECUTED"):
            continue
        leader_only_err += 1 if r.get("leader_only") else 0
        b = base64.b64decode(r["leader"]["result_b64"])
        msg = b[1:].decode("utf-8", "replace")
        if f == "DELIBERATE_REVERT":
            p = revert_prefix(msg)
            pref[p] += 1
            pref_senders[p].add(r["from"])
        if f == "UNCLASSIFIABLE":
            vm_unknown[(b[0], (b[1:] if b[0] in (1, 2) else b)[:40].decode("utf-8", "replace"))] += 1
    n_rev = sum(pref.values())
    return {
        "revert_prefixes": {p: {"k": pref[p], "n": n_rev, "p": round(pref[p] / n_rev, 4) if n_rev else None,
                                "ci95": wilson(pref[p], n_rev), "senders": len(pref_senders[p])}
                            for p in PREFIXES + ("none",)},
        "not_executed_by_type": dict(not_exec_types),
        "leader_only_errors": leader_only_err,
        "unclassifiable_results": {f"kind {k}: {m}": v for (k, m), v in vm_unknown.items()},
    }


def main():
    sample = load(os.path.join(HERE, "data", "sample.jsonl"))
    flags = json.load(open(os.path.join(HERE, "data", "kit_sender_flags.json")))
    rows = []
    for r in sample:
        if r.get("empty_page"):
            rows.append({"frame_index": r["frame_index"], "hash": "", "fine": "EMPTY_PAGE", "group": "EMPTY_PAGE"})
            continue
        f, g, det = primary.classify(r)
        sf, sg = secondary.classify(r)
        lead = r.get("leader") or {}
        rows.append({
            "frame_index": r["frame_index"], "draw": r["draw"], "hash": r["hash"], "created_at": r["created_at"],
            "type": r["type"], "status": r["status"], "sender": r["from"], "contract": r["to"],
            "leader_only": r.get("leader_only"), "kit_sender": bool(flags.get(r["hash"], False)),
            "fine": f, "group": g, "detail": det, "second_fine": sf, "second_group": sg,
            "studio_error_code": lead.get("error_code") or "",
            "rounds_with_leader_error": sum(1 for x in r.get("rounds") or []
                                            if (x.get("leader") or {}).get("execution_result") == "ERROR"),
            "rounds": len(r.get("rounds") or []),
        })
    with open(os.path.join(HERE, "data", "labels.csv"), "w", newline="") as fh:
        cols = ["draw", "frame_index", "hash", "created_at", "type", "status", "sender", "contract", "leader_only",
                "kit_sender", "fine", "group", "detail", "second_fine", "second_group", "studio_error_code",
                "rounds", "rounds_with_leader_error"]
        w = csv.DictWriter(fh, fieldnames=cols, extrasaction="ignore")
        w.writeheader()
        for row in sorted(rows, key=lambda x: x.get("draw", 10 ** 9)):
            w.writerow(row)

    executed = [x for x in rows if x["group"] not in ("NOT_EXECUTED", "EMPTY_PAGE")]
    errors = [x for x in executed if x["group"] != "NO_ERROR"]
    n_err = len(errors)
    fine = collections.Counter(x["fine"] for x in errors)
    groups = collections.Counter(x["group"] for x in errors)
    builder = sum(groups[g] for g in primary.BUILDER_GROUPS)
    infra = sum(groups[g] for g in primary.INFRA_GROUPS)

    # sender-weighted shares
    by_sender = collections.defaultdict(list)
    for x in errors:
        by_sender[x["sender"]].append(x)
    sw_group = collections.Counter()
    sw_fine = collections.Counter()
    for s, xs in by_sender.items():
        for x in xs:
            sw_group[x["group"]] += 1 / len(xs)
            sw_fine[x["fine"]] += 1 / len(xs)
    n_send = len(by_sender)
    sw_builder = sum(sw_group[g] for g in primary.BUILDER_GROUPS)

    # coverage for H2
    cum, cover = 0, []
    for k, v in fine.most_common():
        cum += v
        cover.append(k)
        if cum / n_err >= 0.8:
            break

    nonkit = [x for x in errors if not x["kit_sender"]]
    nonkit_builder = sum(1 for x in nonkit if x["group"] in primary.BUILDER_GROUPS)
    null_code = sum(1 for x in errors if not x["studio_error_code"])
    contract_error_code = sum(1 for x in errors if x["studio_error_code"] == "CONTRACT_ERROR")
    crosstab = collections.Counter((x["studio_error_code"] or "null", x["fine"]) for x in errors)

    lb, ub = wilson(builder, n_err)
    h1 = "supported" if lb > 0.5 else ("rejected" if ub < 0.5 else "inconclusive")
    strong = builder + groups["INTENDED"]
    slb, _ = wilson(strong, n_err)
    sw_lb = wilson(round(sw_builder), n_send)[0]  # sender-weighted, Wilson on the effective sender count
    sw_ub = wilson(round(sw_builder), n_send)[1]
    h5_verdict = "supported" if sw_lb > 0.5 else ("rejected" if sw_ub < 0.5 else "inconclusive")
    er = share(n_err, len(executed))

    res = {
        "frame": json.load(open(os.path.join(HERE, "data", "frame.json"))),
        "drawn": len(sample),
        "empty_pages": sum(1 for x in rows if x["group"] == "EMPTY_PAGE"),
        "not_executed": sum(1 for x in rows if x["group"] == "NOT_EXECUTED"),
        "executed": len(executed),
        "leader_errors": n_err,
        "error_rate": er,
        "error_rate_by_type": {str(t): share(sum(1 for x in errors if x["type"] == t),
                                             sum(1 for x in executed if x["type"] == t))
                               for t in sorted({x["type"] for x in executed}, key=str)},
        "groups": {g: share(groups[g], n_err) for g in GROUP_ORDER},
        "fine": {k: share(v, n_err) for k, v in fine.most_common()},
        "builder_preventable": share(builder, n_err),
        "builder_plus_intended": share(strong, n_err),
        "infrastructure": share(infra, n_err),
        "senders_with_errors": n_send,
        "sender_weighted_groups": {g: round(sw_group[g] / n_send, 4) for g in GROUP_ORDER},
        "sender_weighted_fine": {k: round(v / n_send, 4) for k, v in sw_fine.most_common()},
        "sender_weighted_builder": round(sw_builder / n_send, 4),
        "top_sender_error_share": share(max(len(v) for v in by_sender.values()), n_err),
        "non_kit_errors": len(nonkit),
        "non_kit_builder_preventable": share(nonkit_builder, len(nonkit)),
        "coverage_80": cover,
        "studio_code_null": share(null_code, n_err),
        "studio_code_CONTRACT_ERROR": contract_error_code,
        "studio_code_vs_class": {f"{a} -> {b}": c for (a, b), c in sorted(crosstab.items())},
        "kappa_groups": kappa([(x["group"], x["second_group"]) for x in errors]),
        "agreement_groups": share(sum(1 for x in errors if x["group"] == x["second_group"]), n_err),
        "kappa_fine_common": kappa([(x["fine"], x["second_fine"]) for x in errors
                                    if x["second_fine"] in primary.GROUPS]),
        "unclassifiable": share(groups["UNCLASSIFIABLE"], n_err),
        "in_nondet_block": sum(1 for x in errors if x["detail"].startswith("in nondet block")),
        "exception_types_uncaught": dict(collections.Counter(
            x["detail"] for x in errors if x["fine"] == "UNCAUGHT_EXCEPTION").most_common()),
        "rounds_total": sum(x.get("rounds", 0) for x in executed),
        "rounds_with_leader_error": sum(x.get("rounds_with_leader_error", 0) for x in executed),
        "posthoc": posthoc(sample),
        "hypotheses": {
            "H1": h1,
            "H1s": "supported" if strong / n_err >= 0.8 and slb >= 0.7 else "not supported",
            "H2": "supported" if len(cover) <= 4 else "not supported",
            "H3": "supported" if null_code / n_err >= 0.9 and contract_error_code == 0 else "not supported",
            "H4": "supported" if 0.15 <= er["p"] <= 0.40 else "not supported",
            "H5": "supported" if h5_verdict == h1 else f"not supported (sender-weighted verdict {h5_verdict})",
        },
    }
    with open(os.path.join(HERE, "data", "results.json"), "w") as fh:
        json.dump(res, fh, indent=1, sort_keys=True)
        fh.write("\n")
    print(json.dumps({k: res[k] for k in ("executed", "leader_errors", "error_rate", "groups", "hypotheses",
                                          "kappa_groups", "coverage_80")}, indent=1))


if __name__ == "__main__":
    main()
