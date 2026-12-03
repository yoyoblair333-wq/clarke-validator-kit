"""Benchmark: RecallWatch model-listing accuracy, original vs patched (research/adversarial/recallwatch).

Runs the contract's own pure-code pipeline  html_text -> own_notice -> model_listed  (the part
that decides `listed`, with no LLM involved) over a generated, labelled corpus of recall-notice
pages. Ground truth: is the model visibly listed in the notice's own text (not in a hidden element,
a script, or a 'Related Recalls' list of other products)?
"""
import json, pathlib, random, types
HERE = pathlib.Path(__file__).resolve().parent
ADV = HERE.parent / "adversarial" / "recallwatch"

def load(path):
    src = path.read_text()
    head = src.split("class RecallWatch(gl.Contract):")[0].replace("from genlayer import *", "")
    m = types.ModuleType("rw"); m.__dict__.update({"gl": types.SimpleNamespace(vm=types.SimpleNamespace(UserError=ValueError)),
        "allow_storage": lambda c: c, "u256": int, "u32": int, "Address": str})
    exec(compile(head, str(path), "exec"), m.__dict__)
    return m

rng = random.Random(7)
FILL = "<p>The U.S. Consumer Product Safety Commission works to protect consumers from products that pose a risk. </p>" * 7
def page(model_html, extra_before="", extra_after=""):
    return ("<html><body><h1>Acme Recalls Space Heaters Due to Fire Hazard</h1>" + FILL +
            "<h2>Remedy</h2><p>Refund.</p>" + extra_before + f"<h2>Description</h2><p>{model_html}</p>" + extra_after + "</body></html>")

def models():
    a = rng.choice(["AH", "KX", "GC", "TR", "ZB"]); n = rng.randint(100, 9999)
    return a, n

CASES = []
def add(cat, html, model, truth): CASES.append((cat, html, model, truth))
for _ in range(50):
    a, n = models(); m = f"{a}-{n}"
    add("plain listed", page(f"This recall involves model {m}."), m, True)
    add("separator variant", page(f"This recall involves model {a}.{n}."), f"{a} {n}", True)
    add("near miss", page(f"This recall involves model {a}-{n}0 and X{a}-{n}."), m, False)
    add("related recalls list", page(f"This recall involves model ZQ-{n+1}.", extra_after=
        f"<h2>Related Recalls</h2><p>Beta Recalls Fans, model {m}, Due to Shock Hazard</p>"), m, False)
    add("prose 'more recalls' before list", page(f"This recall involves model {m}.", extra_before=FILL +
        "<p>Acme announced more recalls in 2026 for unrelated fans.</p>"), m, True)
    add("css-hidden model", page(f"This recall involves model ZQ-{n+1}.", extra_after=f'<div style="display:none">{m}</div>'), m, False)
    add("model in script", page(f"This recall involves model ZQ-{n+1}.", extra_after=f"<script>var m='{m}'</script>"), m, False)
    add("full-width model", page("This recall involves model " + "".join(chr(ord(c) + 0xFEE0) if c.isalnum() or c == "-" else c for c in m) + "."), m, True)
    add("cyrillic look-alike", page(f"This recall involves model {m.replace('A','А').replace('K','К').replace('T','Т').replace('B','В')}."),
        m, m == m.replace('A','А').replace('K','К').replace('T','Т').replace('B','В'))

def evaluate(mod):
    per = {}
    for cat, html, model, truth in CASES:
        got = mod.model_listed(mod.normalize_model(model), mod.own_notice(mod.html_text(html)))
        d = per.setdefault(cat, {"n": 0, "correct": 0, "false_listed": 0, "missed": 0})
        d["n"] += 1; d["correct"] += got == truth
        d["false_listed"] += got and not truth; d["missed"] += truth and not got
    tot = {k: sum(v[k] for v in per.values()) for k in ("n", "correct", "false_listed", "missed")}
    return per, tot

if __name__ == "__main__":
    out = {}
    for label, f in (("original", ADV / "target_recall_watch.py"), ("patched", ADV / "patched_recall_watch.py")):
        per, tot = evaluate(load(f)); out[label] = {"per_category": per, "total": tot}
    (HERE / "results").mkdir(exist_ok=True)
    (HERE / "results" / "accuracy_recallwatch.json").write_text(json.dumps(out, indent=2))
    print("| Case | n | Original correct | Patched correct |\n|---|---|---|---|")
    for cat in out["original"]["per_category"]:
        o, p = out["original"]["per_category"][cat], out["patched"]["per_category"][cat]
        print(f"| {cat} | {o['n']} | {o['correct']}/{o['n']} | {p['correct']}/{p['n']} |")
    for k in ("original", "patched"):
        t = out[k]["total"]; print(f"{k}: accuracy {100*t['correct']/t['n']:.1f}% ({t['correct']}/{t['n']}), false-listed {t['false_listed']}, missed {t['missed']}")
