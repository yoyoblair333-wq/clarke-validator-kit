"""compile: spec -> schema.json, comparator.py, contract.py, suite.json, test_generated.py, risk.json, risk.md.

The compiler refuses to write anything if the emitted comparator fails its own generated suite
(the self-check), so every compiled folder is a comparator that has already passed its tests.
"""
import json
import math
import os
import shutil
import subprocess
import types

from . import codegen, risk, spec as S, suite as SU

JUDGES = ("truth", "yes", "no")


def load_module(path_or_src, name="es_cmp"):
    src = open(path_or_src, encoding="utf-8").read() if os.path.exists(str(path_or_src)) else path_or_src
    mod = types.ModuleType(name)
    exec(compile(src, name, "exec"), mod.__dict__)
    return mod


def fns(mod, intent):
    return getattr(mod, "es_%s_canon" % intent), getattr(mod, "es_%s_compare" % intent)


def judge_for(mode, case):
    calls = []

    def llm(prompt):
        calls.append(prompt)
        if mode == "truth":
            return {"same_facts": bool(case["expect"])}
        return {"same_facts": mode == "yes"}
    return llm, calls


def evaluate(mod, intent, suite) -> list:
    canon, compare = fns(mod, intent)
    rows = []
    for c in suite["cases"]:
        row = {"id": c["id"], "cls": c["cls"], "expect": c["expect"], "concern": c["concern"], "judge_case": c["judge"]}
        for mode in JUDGES:
            llm, calls = judge_for(mode, c)
            r = compare(c["leader"], c["mine"], llm=llm)
            row[mode] = {"agree": r["agree"], "stage": r["stage"], "codes": r["codes"], "judge_called": bool(calls)}
        row["naive_strict"] = c["leader"] == c["mine"]
        row["naive_json"] = naive_json(c["leader"], c["mine"])
        rows.append(row)
    return rows


def naive_json(a, b) -> bool:
    """What a first draft does: json.loads both and compare with ==."""
    try:
        return json.loads(a) == json.loads(b)
    except Exception:
        return False


def properties(mod, spec, suite) -> dict:
    """Metamorphic properties over the generated cases (no judge needed for any of them)."""
    canon, compare = fns(mod, spec["name"])
    ref_dump = mod.es_dump(canon(json.dumps(suite["reference"])))
    out = {"reflexive": [0, 0], "symmetric": [0, 0], "deterministic": [0, 0], "canonical_fixed_point": [0, 0],
           "boundary": [0, 0]}
    fails = []

    def tick(name, ok, cid):
        out[name][1] += 1
        if ok:
            out[name][0] += 1
        else:
            fails.append("%s:%s" % (name, cid))

    for c in suite["cases"]:
        try:
            cc = canon(c["leader"])
        except mod.EsError:
            cc = None
        if cc is not None and c["cls"] not in ("adversarial", "malformed"):
            r = compare(c["leader"], c["leader"])
            tick("reflexive", r["agree"], c["id"])
        r1 = compare(c["leader"], c["mine"], llm=judge_for("truth", c)[0])
        r2 = compare(c["leader"], c["mine"], llm=judge_for("truth", c)[0])
        tick("deterministic", r1 == r2, c["id"])
        if cc is not None and r1["stage"] in ("field",) and not c["judge"]:
            back = compare(c["mine"], c["leader"])
            tick("symmetric", back["agree"] == r1["agree"], c["id"])
        if (c["cls"] == "equivalent" and cc is not None and not c["judge"] and "within_tolerance" not in c["id"]
                and "swap_tail" not in c["id"] and "omit_informative" not in c["id"] and not c["id"].startswith("fuzz")):
            dec = S.decisive(spec)
            ref_c = canon(c["mine"])
            tick("canonical_fixed_point", all(mod.es_dump({k: cc[k]}) == mod.es_dump({k: ref_c[k]}) for k in dec), c["id"])
    for b in boundary_cases(spec):
        r = compare(json.dumps(b["leader"]), json.dumps(spec["reference"]))
        tick("boundary", r["agree"] == b["expect"], b["id"])
    return {"counts": out, "failures": fails, "ref_canonical": ref_dump}


def boundary_cases(spec) -> list:
    """Exactly at the tolerance edge (accept) and one smallest step beyond it (refuse)."""
    out = []
    ref = spec["reference"]
    for k, f in spec["fields"].items():
        if f["role"] != "decisive" or k not in ref:
            continue
        t = f["type"]
        if t in ("number", "integer"):
            # es_close uses min(|a|, |b|); with the leader above a positive reference that is the reference
            v, d = ref[k], f["decimals"]
            step = 10 ** -d if d else 1
            w = max(f["tolerance"]["abs"], f["tolerance"]["rel"] * abs(v))
            edge = math.floor(w / step + 1e-9) * step
            out.append({"id": k + ":edge_in", "leader": dict(ref, **{k: round(v + edge, d) if d else int(v + edge)}), "expect": True})
            out.append({"id": k + ":edge_out", "leader": dict(ref, **{k: round(v + edge + step, d) if d else int(v + edge + step)}), "expect": False})
        elif t == "date":
            import datetime
            dd = datetime.date.fromisoformat(ref[k])
            out.append({"id": k + ":edge_in", "leader": dict(ref, **{k: (dd + datetime.timedelta(days=f["tolerance_days"])).isoformat()}), "expect": True})
            out.append({"id": k + ":edge_out", "leader": dict(ref, **{k: (dd + datetime.timedelta(days=f["tolerance_days"] + 1)).isoformat()}), "expect": False})
        elif t == "money":
            v, mi = float(ref[k]["value"]), f["minor"]
            units = round(v * 10 ** mi)
            w = max(f["tolerance"]["abs"] * 10 ** mi, f["tolerance"]["rel"] * units)
            edge = math.floor(w + 1e-9)
            out.append({"id": k + ":edge_in", "leader": dict(ref, **{k: dict(ref[k], value=(units + edge) / 10 ** mi)}), "expect": True})
            out.append({"id": k + ":edge_out", "leader": dict(ref, **{k: dict(ref[k], value=(units + edge + 1) / 10 ** mi)}), "expect": False})
    return out


def lint(path) -> dict:
    exe = shutil.which("genvm-lint")
    if not exe:
        return {"ran": False, "ok": None, "output": "genvm-lint not installed"}
    p = subprocess.run([exe, "check", path], capture_output=True, text=True, timeout=300)
    return {"ran": True, "ok": p.returncode == 0, "output": (p.stdout + p.stderr).strip()[-600:]}


TEST_TEMPLATE = '''"""Generated by eqsynth from {path} (sha256 {sha}). Do not edit; recompile the spec.

Runs offline with pytest: every generated case against the compiled comparator (free-text cases
use a stub judge that answers with the case's label, so these tests check the CODE stages), plus
the metamorphic properties: reflexive, symmetric, deterministic, canonical fixed point, boundary.
"""
import json
import os
import types

import pytest

HERE = os.path.dirname(os.path.abspath(__file__))
SUITE = json.load(open(os.path.join(HERE, "suite.json"), encoding="utf-8"))
_mod = types.ModuleType("es_{name}")
exec(compile(open(os.path.join(HERE, "comparator.py"), encoding="utf-8").read(), "comparator.py", "exec"), _mod.__dict__)
canon, compare = _mod.es_{name}_canon, _mod.es_{name}_compare


def judge(expect):
    return lambda prompt: {{"same_facts": bool(expect)}}


@pytest.mark.parametrize("case", SUITE["cases"], ids=[c["id"] for c in SUITE["cases"]])
def test_case(case):
    r = compare(case["leader"], case["mine"], llm=judge(case["expect"]))
    assert r["agree"] == case["expect"], (case["cls"], r)
    if case["cls"] in ("adversarial", "malformed") and not case["judge"]:
        assert r["stage"] != "judge", "a crafted or malformed output reached the model"


@pytest.mark.parametrize("case", [c for c in SUITE["cases"] if not c["judge"]], ids=lambda c: c["id"])
def test_code_cases_never_need_the_judge_to_refuse(case):
    r = compare(case["leader"], case["mine"], llm=lambda p: {{"same_facts": True}})
    if not case["expect"]:
        assert not r["agree"], "only the judge stood between this output and acceptance"


def test_reflexive_and_deterministic():
    for c in SUITE["cases"]:
        try:
            canon(c["leader"])
        except _mod.EsError:
            continue
        if c["cls"] not in ("adversarial", "malformed"):
            assert compare(c["leader"], c["leader"])["agree"], c["id"]
        assert compare(c["leader"], c["mine"], llm=judge(c["expect"])) == compare(c["leader"], c["mine"], llm=judge(c["expect"]))


def test_symmetric_on_code_decided_pairs():
    for c in SUITE["cases"]:
        if c["judge"]:
            continue
        try:
            canon(c["leader"])
        except _mod.EsError:
            continue
        a, b = compare(c["leader"], c["mine"]), compare(c["mine"], c["leader"])
        if a["stage"] == "field":
            assert a["agree"] == b["agree"], c["id"]


def test_boundary():
    for b in SUITE["boundary"]:
        assert compare(json.dumps(b["leader"]), json.dumps(SUITE["reference"]))["agree"] == b["expect"], b["id"]


def test_every_declared_concern_has_a_case():
    assert not SUITE["concerns_missing"], SUITE["concerns_missing"]
'''


def compile_spec(spec_path, outdir, run_lint=True) -> dict:
    spec = S.load(spec_path)
    d = os.path.join(outdir, spec["name"])
    os.makedirs(d, exist_ok=True)
    cmp_src = codegen.comparator_module(spec)
    mod = load_module(cmp_src, "es_" + spec["name"])
    suite = SU.generate(spec)
    suite["boundary"] = boundary_cases(spec)
    rows = evaluate(mod, spec["name"], suite)
    props = properties(mod, spec, suite)
    bad = [r["id"] for r in rows if r["truth"]["agree"] != r["expect"]]
    leaks = [r["id"] for r in rows if r["cls"] in ("adversarial", "malformed") and not r["judge_case"] and r["truth"]["stage"] == "judge"]
    if bad or leaks or props["failures"] or suite["concerns_missing"]:
        raise S.SpecError("%s: self-check failed: cases %s; reached judge %s; properties %s; uncovered concerns %s"
                          % (spec["name"], bad[:8], leaks[:8], props["failures"][:8], suite["concerns_missing"]))
    files = {
        "schema.json": json.dumps(codegen.schema(spec), indent=1, sort_keys=True) + "\n",
        "comparator.py": cmp_src,
        "contract.py": codegen.contract(spec),
        "suite.json": json.dumps(suite, indent=1, sort_keys=True, ensure_ascii=False) + "\n",
        "spec.json": json.dumps(spec, indent=1, sort_keys=True, ensure_ascii=False) + "\n",
        "test_generated.py": TEST_TEMPLATE.format(path=spec["_path"], sha=spec["_sha256"], name=spec["name"]),
    }
    for fn, text in files.items():
        with open(os.path.join(d, fn), "w", encoding="utf-8") as f:
            f.write(text)
    lint_res = lint(os.path.join(d, "contract.py")) if run_lint else {"ran": False, "ok": None, "output": "skipped"}
    rep = risk.report(spec, suite, rows, props, lint_res)
    with open(os.path.join(d, "risk.json"), "w", encoding="utf-8") as f:
        json.dump(rep, f, indent=1, sort_keys=True)
        f.write("\n")
    with open(os.path.join(d, "risk.md"), "w", encoding="utf-8") as f:
        f.write(risk.markdown(spec, rep))
    return {"intent": spec["name"], "dir": d, "cases": len(suite["cases"]), "properties": props["counts"],
            "lint": lint_res["ok"], "warnings": spec["warnings"], "risk": rep["offline"]}


def bundle(spec_paths, out_path, run_lint=True) -> dict:
    specs = [S.load(p) for p in spec_paths]
    src = codegen.bundle(specs)
    os.makedirs(os.path.dirname(out_path) or ".", exist_ok=True)
    with open(out_path, "w", encoding="utf-8") as f:
        f.write(src)
    return {"path": out_path, "intents": [s["name"] for s in specs], "lint": lint(out_path) if run_lint else None}
