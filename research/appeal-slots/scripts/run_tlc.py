#!/usr/bin/env python3
"""Generate one TLC configuration per pre-registered run and run TLC on it.

Usage: python3 scripts/run_tlc.py <tla2tools.jar> <states dir outside the repo> [run ids...]

For each run:
  1. a count-only run (no invariants, deadlock check on) -> data/tlc/<id>.count.log
  2. verdict runs: check every listed invariant; TLC stops at the first violation, so the
     violated invariant is recorded (log + JSON trace), removed, and TLC runs again until
     every invariant has a verdict -> data/tlc/<id>.v<n>.log, data/tlc/<id>.<inv>.trace.json
Writes data/tlc/runs.json with distinct-state counts and verdicts.
"""
import json, os, re, shutil, subprocess, sys, time

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
P = json.load(open(os.path.join(HERE, "prereg.json")))


def constants(run):
    c = {}
    if run["module"] == "SlotAppeal":
        c.update(P["slot_appeal_base"])
    c.update(run["config"])
    return c


def fmt(v):
    if v is True:
        return "TRUE"
    if v is False:
        return "FALSE"
    if isinstance(v, str):
        return '"' + v + '"'
    return str(v)


def cfg_text(run, invariants):
    lines = ["\\* written by scripts/run_tlc.py from prereg.json, run " + run["id"],
             "SPECIFICATION Spec", "CONSTANTS"]
    c = constants(run)
    lines += [f"  {k} = {fmt(c[k])}" for k in sorted(c)]
    if invariants:
        lines.append("INVARIANTS")
        lines += ["  " + i for i in invariants]
    return "\n".join(lines) + "\n"


def tlc(jar, states, run, tag, invariants, trace):
    cfg = os.path.join(HERE, "model", "cfg", f"{run['id']}.{tag}.cfg")
    open(cfg, "w").write(cfg_text(run, invariants))
    log = os.path.join(HERE, "data", "tlc", f"{run['id']}.{tag}.log")
    meta = os.path.join(states, f"{run['id']}.{tag}")
    cmd = ["java"] + P["tlc"]["jvm"] + ["-cp", jar, "tlc2.TLC"] + P["tlc"]["args"] + ["-noGenerateSpecTE",
        "-metadir", meta, "-config", cfg]
    if trace:
        cmd += ["-dumpTrace", "json", trace]
    cmd.append(os.path.join(HERE, "model", run["module"] + ".tla"))
    t0 = time.time()
    env = {k: v for k, v in os.environ.items() if k != "JAVA_TOOL_OPTIONS"}
    res = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, cwd=os.path.join(HERE, "model"),
                         env=env, text=True)
    shutil.rmtree(meta, ignore_errors=True)
    # keep logs machine-independent: drop JVM option echoes, replace local paths with placeholders
    text = "\n".join(l for l in res.stdout.splitlines() if not l.startswith("Picked up "))
    text = (text.replace(os.path.dirname(os.path.abspath(jar)), "<tla2tools dir>")
                .replace(os.path.abspath(states), "<states dir>").replace(HERE, "<study dir>")) + "\n"
    open(log, "w").write(text)
    m = re.search(r"(\d[\d,]*) states generated, (\d[\d,]*) distinct states found", text)
    viol = re.search(r"Error: Invariant (\w+) is violated", text)
    ok = "Model checking completed. No error has been found." in text
    other_error = (not ok) and (viol is None)
    return {"log": os.path.relpath(log, HERE), "seconds": round(time.time() - t0, 1),
            "generated": int(m.group(1).replace(",", "")) if m else None,
            "distinct": int(m.group(2).replace(",", "")) if m else None,
            "violated": viol.group(1) if viol else None, "completed": ok, "other_error": other_error}


def main():
    jar, states = sys.argv[1], sys.argv[2]
    want = set(sys.argv[3:])
    os.makedirs(os.path.join(HERE, "model", "cfg"), exist_ok=True)
    os.makedirs(os.path.join(HERE, "data", "tlc"), exist_ok=True)
    out_path = os.path.join(HERE, "data", "tlc", "runs.json")
    out = json.load(open(out_path)) if os.path.exists(out_path) else {}
    for run in P["runs"]:
        rid = run["id"]
        if want and rid not in want:
            continue
        invs = list(P["slot_appeal_invariants"] if run["module"] == "SlotAppeal" else P["slot_seed_invariants"])
        rec = {"module": run["module"], "constants": constants(run), "count": tlc(jar, states, run, "count", [], None),
               "verdict_runs": [], "verdicts": {}}
        n = 0
        remaining = list(invs)
        while remaining:
            n += 1
            trace = os.path.join(HERE, "data", "tlc", f"{rid}.v{n}.trace.json")
            r = tlc(jar, states, run, f"v{n}", remaining, trace)
            rec["verdict_runs"].append(r)
            if r["violated"]:
                os.replace(trace, os.path.join(HERE, "data", "tlc", f"{rid}.{r['violated']}.trace.json"))
                rec["verdicts"][r["violated"]] = "violated"
                remaining.remove(r["violated"])
            else:
                if os.path.exists(trace):
                    os.remove(trace)
                for i in remaining:
                    rec["verdicts"][i] = "holds" if r["completed"] else "error"
                remaining = []
        out[rid] = rec
        json.dump(out, open(out_path, "w"), indent=1, sort_keys=True)
        print(rid, "distinct", rec["count"]["distinct"], {k: v for k, v in rec["verdicts"].items() if v != "holds"},
              flush=True)


if __name__ == "__main__":
    main()
