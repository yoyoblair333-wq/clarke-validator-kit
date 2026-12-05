"""Render the README's generated tables from data/ (stdlib only). verify.py checks the README block equals this.

python3 -I scripts/render.py > /tmp/block.md
"""
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import analyze  # noqa: E402

ROOT = analyze.ROOT
S2_CASES = ["CTL-clean", "E013-dunder", "E013-mangled", "E013-probe-undefined-handler", "E017-zero",
            "E018-key-u64", "E018-key-bool", "E018-key-bigint", "E019-receive-undecorated",
            "E019-receive-payable", "E019-receive-write", "E021-varargs", "E021-kwargs",
            "E022-public-no-self", "E022-probe-staticmethod", "E022-probe-classmethod", "E106-set-param",
            "E107-bad-return-ref", "W106-float-param", "W020-view-no-return"]


def pct(x):
    return "–" if x is None else f"{x:.2f}"


def ci(x):
    return "–" if not x else f"[{x[0]:.2f}, {x[1]:.2f}]"


def s2_agreement():
    s2 = json.load(open(os.path.join(ROOT, "data", "runtime_supplementary", "S2.json")))
    lint = json.load(open(os.path.join(ROOT, "data", "lint_verdicts.json")))["cases"]
    agree = 0
    for c in S2_CASES:
        refused_by_validate = bool(set(lint[c]["codes"]) & {"E106", "E107"})
        refused_by_studionet = not s2["schema"][c]["ok"]
        agree += refused_by_validate == refused_by_studionet
    return agree, len(S2_CASES)


def render():
    outcomes, rules, summary = analyze.compute()
    _, rules_p, summary_p = analyze.compute(lint_name="lint_verdicts_patched.json")
    _, _, summary_s1 = analyze.compute(supplementary=True)
    rs = json.load(open(os.path.join(ROOT, "data", "replay_scan.json")))
    rd = json.load(open(os.path.join(ROOT, "data", "replay_patch_delta.json")))
    L = []
    cc = summary["class_counts"]
    L.append(f"Cases: {summary['cases']} ({summary['scored']} scored, {cc['INCONCLUSIVE']} inconclusive, "
             f"{cc['NOT_RUN']} not run). Runtime-bad: {summary['runtime_bad']} "
             f"(DEPLOY_REFUSED {cc['DEPLOY_REFUSED']}, CALL_FAILED {cc['CALL_FAILED']}, DIVERGED {cc['DIVERGED']}, "
             f"WRONG_ERROR {cc['WRONG_ERROR']}, EFFECT_MISSING {cc['EFFECT_MISSING']}). "
             f"Runtime-good: RUNS_OK {cc['RUNS_OK']}, USER_ERROR_OK {cc['USER_ERROR_OK']}.")
    L.append("")
    L.append("| Linter verdict vs Studionet | flagged | TP | FP | FN | TN | precision (95% CI) | recall (95% CI) |")
    L.append("|---|---:|---:|---:|---:|---:|---|---|")
    for name, s in [("Blocking (any E-code or GL-S03), pinned 0.11.1-rc.2", summary["overall_blocking"]),
                    ("Any finding, pinned", summary["overall_any_finding"]),
                    ("Blocking, patched (post-hoc)", summary_p["overall_blocking"]),
                    ("Any finding, patched (post-hoc)", summary_p["overall_any_finding"]),
                    ("Blocking, pinned, with supplementary run S1", summary_s1["overall_blocking"])]:
        L.append(f"| {name} | {s['flagged']} | {s['tp']} | {s['fp']} | {s['fn']} | {s['tn']} | "
                 f"{pct(s['precision'])} {ci(s['precision_ci95'])} | {pct(s['recall'])} {ci(s['recall_ci95'])} |")
    L.append("")
    L.append("| Rule | Verdict (pinned) | fires | TP | FP | FN | precision (95% CI) | recall (95% CI) | "
             "false positives / false negatives | Verdict (patched) |")
    L.append("|---|---|---:|---:|---:|---:|---|---|---|---|")
    for r in analyze.RULES:
        x = rules[r]
        if x["verdict"] == "NOT_TESTABLE":
            L.append(f"| {r} | NOT_TESTABLE | | | | | | | {x['why']} | NOT_TESTABLE |")
            continue
        ids = ", ".join([f"FP `{i}`" for i in x["fp"]] + [f"FN `{i}`" for i in x["fn"]]) or ""
        L.append(f"| {r} | {x['verdict']} | {x['flagged']} | {len(x['tp'])} | {len(x['fp'])} | {len(x['fn'])} | "
                 f"{pct(x['precision'])} {ci(x['precision_ci95'])} | {pct(x['recall'])} {ci(x['recall_ci95'])} | "
                 f"{ids} | {rules_p[r]['verdict']} |")
    vc = summary["verdict_counts"]
    vp = summary_p["verdict_counts"]
    L.append("")
    L.append("Verdict counts, pinned: " + ", ".join(f"{k} {v}" for k, v in vc.items()) + ".")
    L.append("Verdict counts, patched: " + ", ".join(f"{k} {v}" for k, v in vp.items()) + ".")
    L.append("Runtime failures no rule claims (GAP family): " +
             ", ".join(f"`{i}`" for i in summary["gap_runtime_bad"]) + ".")
    a, n = s2_agreement()
    L.append(f"Supplementary S2: the validate layer's schema verdict (E106/E107 or not) equals Studionet's "
             f"`gen_getContractSchema` answer for {a} of {n} deployed contracts.")
    t = rs["totals"]
    L.append("")
    L.append(f"Part B (determinism-replay sources on disk: {rs['sources_on_disk']} of 5,134; parsed {t['parsed']}): "
             f"build-dependent sources {t['build_dependent']}, of which W001/W002 flag "
             f"{t.get('build_dependent_and_W001_or_W002', 0)} and any rule flags "
             f"{t.get('build_dependent_and_any_finding', 0)}; clock-reading sources {t['wall_clock']}, of which W002 "
             f"flags {t.get('wall_clock_and_W002', 0)}. Blocking findings on these sources: pinned "
             f"{rd['blocking_pinned']}, patched {rd['blocking_patched']} (E025 {rd['per_code']['E025']['pinned']}→"
             f"{rd['per_code']['E025']['patched']}, E026 {rd['per_code']['E026']['pinned']}→"
             f"{rd['per_code']['E026']['patched']}, E022 {rd['per_code']['E022']['pinned']}→"
             f"{rd['per_code']['E022']['patched']}, E018 {rd['per_code']['E018']['pinned']}→"
             f"{rd['per_code']['E018']['patched']}, E010 {rd['per_code']['E010']['pinned']}→"
             f"{rd['per_code']['E010']['patched']}).")
    # Evidence: every false positive and false negative of the pinned linter, with its transactions.
    L.append("")
    L.append("| Case (minimal reproducer in corpus/contracts/) | Rule(s) wrong about it | Studionet outcome | "
             "deploy tx | first call tx |")
    L.append("|---|---|---|---|---|")
    wrong = {}
    for r, x in rules.items():
        for i in x["fp"]:
            wrong.setdefault(i, []).append(f"{r} FP")
        for i in x["fn"]:
            wrong.setdefault(i, []).append(f"{r} FN")
    for i in sorted(wrong):
        rt = json.load(open(os.path.join(ROOT, "data", "runtime",
                                         ("W001-requests" if i == "E103-import-missing" else i) + ".json")))
        d = rt["deploy"].get("hash") or "–"
        c = rt["calls"][0].get("hash") if rt["calls"] else "–"
        L.append(f"| `{i}` | {', '.join(wrong[i])} | {outcomes[i]['class']} | `{d}` | `{c}` |")
    s2 = json.load(open(os.path.join(ROOT, "data", "runtime_supplementary", "S2.json")))
    L.append("")
    L.append("| S2 direct call (post-hoc) | Studionet | tx | GenVM said |")
    L.append("|---|---|---|---|")
    for k in sorted(s2["calls"]):
        t = s2["calls"][k]
        led = [x for x in t.get("leader", []) if x.get("mode") == "leader"]
        said = (led[0].get("stderr") or "").strip().splitlines()[-1][:90] if led and led[0].get("stderr") else \
            (t.get("rpc_error") or "")[:90]
        L.append(f"| `{k}` | {t.get('status') or 'refused by client'} {t.get('exec') or ''} | "
                 f"`{t.get('hash') or '–'}` | {said or 'ok'} |")
    return "\n".join(L) + "\n"


if __name__ == "__main__":
    sys.stdout.write(render())
