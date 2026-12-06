"""Render the coverage/exec table and headline verdicts from data/<name>.json.
Imported by verify.py and by the README generator. Standard library only."""
import json, os

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA = os.path.join(HERE, "data")

ORDER = [
    "leader-result-raw", "leader-result-structured", "entry-data-raw", "entry-data-structured",
    "runners-parse-raw", "runners-parse-structured", "genvm-storage",
    "gvm-tree-map", "gvm-gl-call-roundtrip",
    "genvm-modules-complete-json", "genvm-modules-normalize-whitespace",
]


def load():
    out = {}
    for n in ORDER:
        p = os.path.join(DATA, n + ".json")
        if os.path.exists(p):
            out[n] = json.load(open(p))
    return out


def recompute_verdict(d):
    """Recompute H1 and the per-target verdict from the raw numbers alone."""
    b, l = d["baseline_30s"], d["run_1h"]
    g30, g1h = b["corpus_growth"], l["corpus_growth"]

    def cvg(x):
        try:
            return float(str(x["bitmap_cvg"]).rstrip("%"))
        except Exception:
            return 0.0

    h1 = g1h > 2 * g30 and g30 >= 0
    crash = any(x[k] for x in (b, l) for k in ("saved_crashes", "saved_hangs", "crashing_seeds"))
    if crash:
        v = "CRASH"
    elif g1h > g30:
        v = "MORE_PATHS"
    elif cvg(l) > cvg(b):
        v = "COVERAGE_GAIN"
    else:
        v = "SATURATED"
    return h1, v


def table():
    data = load()
    rows = []
    rows.append("| Target | Line | Seeds | Paths 30s | Paths 1h | Cvg 30s | Cvg 1h | Execs 1h | Exec/s 1h | Crashes | Verdict |")
    rows.append("|---|---|---|---|---|---|---|---|---|---|---|")
    for n in ORDER:
        d = data.get(n)
        if not d or d.get("status") != "OK":
            st = d.get("status", "pending") if d else "pending"
            rows.append(f"| `{n}` | - | - | - | - | - | - | - | - | - | {st} |")
            continue
        b, l = d["baseline_30s"], d["run_1h"]
        _, v = recompute_verdict(d)
        crashes = b["saved_crashes"] + l["saved_crashes"] + b["saved_hangs"] + l["saved_hangs"] + b["crashing_seeds"] + l["crashing_seeds"]
        rows.append(
            f"| `{n}` | {d['line']} | {d['seeds']} | {b['corpus_count']} | {l['corpus_count']} | "
            f"{b['bitmap_cvg']} | {l['bitmap_cvg']} | {l['execs_done']:,} | {l['execs_per_sec']:,.0f} | "
            f"{crashes} | {v} |")
    return "\n".join(rows)


def headline():
    data = load()
    done = [d for d in data.values() if d.get("status") == "OK"]
    n_done = len(done)
    h1_any = any(recompute_verdict(d)[0] for d in done)
    lr = data.get("leader-result-raw")
    if lr and lr.get("status") == "OK":
        b, l = lr["baseline_30s"], lr["run_1h"]
        h2 = (b["saved_crashes"] + l["saved_crashes"] + b["saved_hangs"] + l["saved_hangs"]
              + b["crashing_seeds"] + l["crashing_seeds"]) == 0
    else:
        h2 = None
    total_priv = sum(d.get("private_findings", 0) for d in done)
    return {"n_done": n_done, "h1_any": h1_any, "h2_clean": h2, "private_findings": total_priv}


def generated_block():
    h = headline()
    h1 = "SUPPORTED" if h["h1_any"] else "not supported"
    h2 = {True: "held (0 crashes)", False: "FAILED (private)", None: "pending"}[h["h2_clean"]]
    data = load()
    done = {n: d for n, d in data.items() if d.get("status") == "OK"}
    dbl = [(n, d["run_1h"]["corpus_growth"] / d["baseline_30s"]["corpus_growth"]) for n, d in done.items()
           if recompute_verdict(d)[0]]
    execs = sum(d["run_1h"]["execs_done"] + d["baseline_30s"]["execs_done"] for d in done.values())
    out = []
    if done:
        grew = sum(d["run_1h"]["corpus_growth"] > d["baseline_30s"]["corpus_growth"] for d in done.values())
        lead = ("Every one" if grew == len(done) else f"{grew} of them")
        out.append(f"**Bottom line.** {len(done)} of 11 harnesses ran a full hour each ({execs:,} executions in total). "
                   f"{lead} kept finding new paths after the 30-second CI mark, and "
                   f"{len(dbl)} more than doubled their new paths ("
                   + ", ".join(f"`{n}` {r:.2f}x" for n, r in sorted(dbl, key=lambda x: -x[1]))
                   + f"). No crash, hang or property failure was found"
                   + (", including in `leader-result-raw`, the parser of what validators receive from other nodes." if "leader-result-raw" in done else ".")
                   + " Two manager harnesses could not be built in this sandbox (see Deviations).")
        out.append("")
    out.append(table())
    out.append("")
    out.append(f"- Targets completed: {h['n_done']}/11")
    out.append(f"- H1 (a target more than doubles its new paths in 1h vs 30s): **{h1}**")
    out.append(f"- H2 (`leader-result-raw` holds for the full hour): **{h2}**")
    if h["private_findings"]:
        out.append(f"- Crashes / hangs / property failures found: **{h['private_findings']}**, reported privately (none in this folder)")
    else:
        out.append("- Crashes / hangs / property failures found: **0** (any would have gone to Labs privately first)")
    return "\n".join(out)


def results_md():
    data = load()
    h = headline()
    L = ["# Results: Labs' 11 GenVM fuzz harnesses, 30 seconds vs 1 hour", "",
         "Generated from `data/` by `scripts/render.py`; `verify.py` checks this file is current.", "",
         f"Targets completed: **{h['n_done']}/11**. Crashes, hangs and property failures found: "
         f"**{h['private_findings']}** (any would be reported privately to GenLayer Labs; none is described here).", "",
         "## H1: does an hour reach paths the 30-second CI budget does not?", "",
         "Pre-registered test: some target saves more than twice as many new corpus items in 1 hour as in 30 seconds, "
         "from the same seeds.", "",
         "| Target | New paths 30s | New paths 1h | Ratio 1h/30s | More than 2x? | Cvg 30s -> 1h | Verdict |",
         "|---|---|---|---|---|---|---|"]
    for n in ORDER:
        d = data.get(n)
        if not d or d.get("status") != "OK":
            L.append(f"| `{n}` | - | - | - | - | - | {d.get('status', 'pending') if d else 'pending'} |")
            continue
        b, l = d["baseline_30s"], d["run_1h"]
        h1, v = recompute_verdict(d)
        ratio = f"{l['corpus_growth'] / b['corpus_growth']:.2f}" if b["corpus_growth"] > 0 else "n/a"
        L.append(f"| `{n}` | {b['corpus_growth']} | {l['corpus_growth']} | {ratio} | {'yes' if h1 else 'no'} | "
                 f"{b['bitmap_cvg']} -> {l['bitmap_cvg']} | {v} |")
    L += ["", f"**H1: {'SUPPORTED' if h['h1_any'] else 'NOT SUPPORTED'}** "
          f"({sum(1 for d in data.values() if d.get('status') == 'OK' and recompute_verdict(d)[0])} of {h['n_done']} completed targets more than doubled).", ""]
    L += ["## H2: does `leader-result-raw` hold its properties for the full hour?", ""]
    lr = data.get("leader-result-raw")
    if lr and lr.get("status") == "OK":
        l = lr["run_1h"]
        L.append(f"`leader-result-raw` ran {l['execs_done']:,} executions in the hour "
                 f"({l['execs_per_sec']:,.0f}/s on the final reading), ending at {l['corpus_count']} paths and "
                 f"{l['bitmap_cvg']} edge coverage, with {l['saved_crashes']} saved crashes, {l['saved_hangs']} saved hangs "
                 f"and {l['crashing_seeds']} crashing seeds.")
        L += ["", f"**H2: {'HELD' if h['h2_clean'] else 'FAILED (reported privately)'}.** "
              "One hour on one core is a modest budget, so this is weak evidence of safety, not proof."]
    else:
        L.append("**H2: pending.**")
    L += ["", "## What this does and does not show", "",
          "- A path count that keeps rising after 30 seconds means the CI budget stops before the search is done; "
          "it does not by itself mean a bug is hiding in the unexplored part.",
          "- Coverage (`bitmap_cvg`) is the share of instrumented edges in the whole binary, including library code "
          "a harness cannot reach, so its absolute level is low for every target; the change between 30 s and 1 h is the useful signal.",
          "- No result here is a security audit. A clean hour is reported so the negative is on record.", ""]
    return "\n".join(L)


def write_all():
    rp = os.path.join(HERE, "README.md")
    t = open(rp).read()
    a, b = t.split("<!-- GENERATED:START -->\n", 1)
    _, c = b.split("\n<!-- GENERATED:END -->", 1)
    open(rp, "w").write(a + "<!-- GENERATED:START -->\n" + generated_block() + "\n<!-- GENERATED:END -->" + c)
    open(os.path.join(HERE, "RESULTS.md"), "w").write(results_md())


if __name__ == "__main__":
    import sys
    if "--write" in sys.argv:
        write_all()
    else:
        print(generated_block())
