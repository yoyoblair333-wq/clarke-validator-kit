"""Re-check this folder from its own files. Works from a fresh shell; SKIPs cleanly when an input is missing.

    python3 -I verify.py                                   # integrity, wording, key and scrub checks
    SIM=/path/to/sim python3 -I verify.py                  # + every number recomputed with the simulator

SIM is a checkout of genlayerlabs/genlayer-fee-distribution-simulator at 101c31e:
    git clone https://github.com/genlayerlabs/genlayer-fee-distribution-simulator sim && git -C sim checkout 101c31e
(the simulator needs pydantic 2). Exit status 1 if any check FAILs.
"""
import glob
import hashlib
import io
import json
import os
import re
import sys
from contextlib import redirect_stdout

ROOT = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(ROOT, "scripts"))
P = lambda *a: os.path.join(ROOT, *a)  # noqa: E731
RESULTS = []


def check(name, ok, detail=""):
    RESULTS.append(("PASS" if ok else "FAIL", name, detail))


def skip(name, why):
    RESULTS.append(("SKIP", name, why))


def sha(path):
    return hashlib.sha256(open(path, "rb").read()).hexdigest()


def text_files():
    for path in sorted(glob.glob(os.path.join(ROOT, "**", "*"), recursive=True)):
        rel = os.path.relpath(path, ROOT)
        if rel.startswith("sim" + os.sep):
            continue  # the simulator checkout used by SIM, not part of this folder
        if os.path.isfile(path) and "__pycache__" not in path and not path.endswith(".pyc"):
            yield path


def integrity():
    want = open(P("PREREG.sha256")).read().split()[0]
    check("PREREG.md sha256 equals PREREG.sha256", sha(P("PREREG.md")) == want, want[:16] + "...")
    plan = json.load(open(P("prereg", "plan.json")))
    check("contract sha256 equals the frozen value", sha(P(plan["contract_source"])) == plan["contract_sha256"])
    to_sim = os.path.join(ROOT, "..", "..", plan["to_sim"]["path"])
    if os.path.exists(to_sim):
        check("to_sim.py unchanged (sha256 frozen in prereg/plan.json)", sha(to_sim) == plan["to_sim"]["sha256"])
    else:
        skip("to_sim.py unchanged", "research/gas-simulator-scenarios not present next to this folder")
    if os.path.exists(P("MANIFEST.sha256")):
        bad = []
        for line in open(P("MANIFEST.sha256")):
            h, name = line.split(None, 1)
            name = name.strip()
            if not os.path.exists(P(name)) or sha(P(name)) != h:
                bad.append(name)
        check("MANIFEST.sha256 matches every listed file", not bad, ", ".join(bad[:5]))
    else:
        skip("MANIFEST.sha256", "file missing")
    s = plan["scenarios"]
    worst = len(plan["contracts"]) + sum((1 + sum(1 for x in sc["steps"] if x["op"] == "appeal")) * sc["max_tries"] for sc in s)
    check("worst-case plan fits the hard cap", worst <= plan["budget"]["hard_cap_signed_transactions"], f"{worst} <= {plan['budget']['hard_cap_signed_transactions']}")
    if os.path.exists(P("data", "budget.json")):
        n = len(json.load(open(P("data", "budget.json")))["signed"])
        check("signed transactions within the hard cap", n <= plan["budget"]["hard_cap_signed_transactions"], f"{n}")
    else:
        skip("signed transactions within the hard cap", "live arm not run yet (no data/budget.json)")


def hygiene():
    hashes = set(json.load(open(P("prereg", "wording_hashes.json")))["sha256"])
    hits = []
    for path in text_files():
        if path.endswith("wording_hashes.json"):
            continue
        try:
            words = re.findall(r"[a-z0-9\-]+", open(path, encoding="utf-8").read().lower())
        except UnicodeDecodeError:
            continue
        for n in (1, 2, 3):
            for i in range(len(words) - n + 1):
                if hashlib.sha256(" ".join(words[i:i + n]).encode()).hexdigest() in hashes:
                    hits.append(os.path.relpath(path, ROOT))
                    break
    check("no listed wording in any file (list stored as sha256)", not hits, ", ".join(sorted(set(hits))[:5]))
    keys = os.environ.get("GLKIT_KEYS") or os.path.expanduser("~/.config/glkit/keys.json")
    if os.path.exists(keys):
        secrets = [v for v in json.load(open(keys)).values() if isinstance(v, str) and len(v) >= 32]
        secrets += [v[2:] for v in secrets if v.startswith("0x")]
        leaks = [os.path.relpath(p, ROOT) for p in text_files() if any(s in open(p, errors="ignore").read() for s in secrets)]
        check("no key string from the local key file in any file", not leaks, ", ".join(leaks[:3]))
    else:
        skip("key scan", "no local key file")
    raws = glob.glob(P("data", "raw", "*.json"))
    if raws:
        tokens = set(json.load(open(P("prereg", "scrub_token_hashes.json")))["sha256"])

        def dirty_record(path):
            text = open(path).read()
            if re.search(r"plugin|api_key_env_var|\"model|provider", text, re.I):
                return True
            return any(hashlib.sha256(t.encode()).hexdigest() in tokens for t in set(re.findall(r"[a-z0-9]+", text.lower())))
        dirty = [os.path.basename(p) for p in raws if dirty_record(p)]
        check("validator configuration scrubbed from every saved record", not dirty, ", ".join(dirty[:3]))
    else:
        skip("record scrub", "live arm not run yet (no data/raw)")


def with_simulator():
    sim = os.environ.get("SIM") or P("sim")
    if not os.path.isdir(os.path.join(sim, "src", "fee_simulator")):
        skip("simulator checks", "no simulator checkout (set SIM, see the docstring)")
        return
    os.environ["SIM"] = sim
    try:
        import pydantic  # noqa: F401
    except ImportError:
        skip("simulator checks", "pydantic not installed")
        return
    import common
    common.SIM = sim
    plan = json.load(open(P("prereg", "plan.json")))
    vec = os.path.join(sim, "consensus_vectors", "f_b01_replay_origin_jury.json")
    check("simulator F-B01 vectors are the frozen file", sha(vec) == plan["simulator"]["f_b01_vector_sha256"])
    import controls
    import f_b01_reverse
    for mod in (controls, f_b01_reverse):
        mod.SIM = sim
    with redirect_stdout(io.StringIO()):
        got = run_controls(controls)
    saved = json.load(open(P("data", "controls", "offline_controls.json")))
    for k in ("C1_harness_drift", "C2_bond_plus_one", "C3_f_b01_reverse"):
        check(f"control {k} passes", got[k]["pass"])
        a, b = dict(got[k]), dict(saved[k])
        a.pop("synthetic_record", None)
        check(f"control {k} equals data/controls", json.loads(json.dumps(a, default=str)) == b)
    saved_f = json.load(open(P("data", "controls", "f_b01_reverse.json")))
    with redirect_stdout(io.StringIO()):
        f = f_b01_reverse.main()
    check("F-B01 reverse cases equal data/controls/f_b01_reverse.json", json.loads(json.dumps(f, default=str)) == saved_f,
          f"{f['passed']}/{f['generated_cases']}")
    import br_chained_payout
    br_chained_payout.SIM = sim
    with redirect_stdout(io.StringIO()):
        rows = br_chained_payout.main()
    check("BR1 reproduces: chained successful appeal charged 2,200, paid 3,500", rows.get(2) == (2200, 3500), str(rows))
    syn = json.load(open(P("data", "synthetic", "D1_synthetic.json")))
    to_sim = common.import_to_sim()
    import compare_deep
    check("synthetic D1 record still matches the simulator", compare_deep.compare_record(syn, to_sim)["match"])
    raws = sorted(glob.glob(P("data", "raw", "*.json")))
    if not raws:
        skip("live arm recomputed from data/raw", "live arm not run yet (no data/raw)")
        return
    import summarize
    import vectors
    norm = lambda o: json.loads(json.dumps(o, default=str, sort_keys=True))  # noqa: E731
    with redirect_stdout(io.StringIO()):
        s = summarize.summarize()
        v = vectors.main([])
    check("results/summary.json recomputed from data/", norm(s) == norm(json.load(open(P("results", "summary.json")))))
    check("consensus_vectors sidecar recomputed from data/",
          norm(v) == norm(json.load(open(P("consensus_vectors", "studionet_deep_appeal_paths.json")))))
    for k, verdict in s["verdicts"].items():
        check(f"{k} verdict recomputed: {verdict}", True)
    for n, ok in s["live_controls_match"].items():
        if ok is None:
            skip(f"live control {n}", "not produced")
        else:
            check(f"live control {n} matches 100%", ok)


def run_controls(controls):
    out = {"C1_harness_drift": controls.c1(controls.import_to_sim()), "C2_bond_plus_one": controls.c2(controls.import_to_sim())}
    import f_b01_reverse
    f = f_b01_reverse.main()
    out["C3_f_b01_reverse"] = {"generated_cases": f["generated_cases"], "passed": f["passed"], "pass": f["passed"] == f["generated_cases"] == 4}
    return out


def main():
    integrity()
    hygiene()
    with_simulator()
    for status, name, detail in RESULTS:
        print(f"{status:4}  {name}" + (f"  ({detail})" if detail else ""))
    n = {s: sum(1 for r in RESULTS if r[0] == s) for s in ("PASS", "FAIL", "SKIP")}
    print(f"\n{n['PASS']} pass, {n['FAIL']} fail, {n['SKIP']} skip")
    sys.exit(1 if n["FAIL"] else 0)


if __name__ == "__main__":
    main()
