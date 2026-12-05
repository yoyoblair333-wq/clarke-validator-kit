"""Compare one implementation's outputs with the pre-registered vectors.

`runner(list_of_(fn, input)) -> list_of_output_dicts` lets the same checker
drive the Python CLI and the HTML page's JavaScript (under node).
"""
import json
import os

HERE = os.path.dirname(os.path.abspath(__file__))
VECTORS = os.path.join(HERE, "..", "vectors", "vectors.json")


def load_vectors():
    with open(VECTORS) as fh:
        return json.load(fh)["vectors"]


def _num_ok(got, want, tol):
    if not isinstance(got, (int, float)) or isinstance(got, bool):
        return False
    if abs(got - want) <= tol.get("abs", 0.0):
        return True
    return abs(got - want) <= tol.get("rel", 0.0) * abs(want)


def _sig(x, n):
    return f"{x:.{n}g}"


def check_vector(vec, out):
    """Return a list of failure strings (empty = pass)."""
    fails = []
    exp = vec["expect"]
    tol = vec.get("tol", {"rel": 1e-9, "abs": 1e-12})
    if "error" in exp:
        if out.get("error") != exp["error"]:
            fails.append(f"error: want {exp['error']} got {out.get('error', out)}")
        return fails
    if "error" in out:
        return [f"unexpected error {out['error']}"]
    for k, want in exp.items():
        if k not in out:
            fails.append(f"{k}: missing")
            continue
        got = out[k]
        if isinstance(want, bool) or isinstance(want, str):
            if got != want:
                fails.append(f"{k}: want {want!r} got {got!r}")
        elif isinstance(want, list):
            if list(got) != want:
                fails.append(f"{k}: want {want} got {got}")
        else:
            if not _num_ok(got, want, tol):
                fails.append(f"{k}: want {want!r} got {got!r}")
            elif "sig" in tol and abs(want) > 1e-300 and _sig(got, tol["sig"]) != _sig(want, tol["sig"]):
                fails.append(f"{k}: {tol['sig']} s.f. differ {_sig(got, tol['sig'])} vs {_sig(want, tol['sig'])}")
    fr = vec.get("figure_read")
    if fr:
        fld = [k for k in exp][0]
        if abs(out[fld] - fr["value"]) > fr["abs"]:
            fails.append(f"figure read {fr['value']} ± {fr['abs']} missed by {out[fld]}")
    return fails


def check_all(runner, vectors=None):
    vectors = vectors or load_vectors()
    outs = runner([(v["fn"], v["input"]) for v in vectors])
    results = []
    for v, o in zip(vectors, outs):
        results.append((v["id"], v["kind"], check_vector(v, o)))
    return results
