"""The three kit contracts glmorph was measured on (unchanged copies in ../subjects/).

    jury_judge      research/jury-vs-single        judge(question, text) -> "yes" | "no" | "invalid"
                    strict_eq on a canonical label
    eq_bench        research/equivalence-benchmark extract(text, "strict_canonical") -> {"days": n}
                    strict_eq on the day count, kept only if the quoted sentence passes quote_ok
    proposal_guard  integrations/proposalguard     bench("guard", up to 4 proposals) -> per item
                    {"x": MATCH | MISMATCH | UNCLEAR, ...}; run_nondet with a code-checked agreement
"""
import json
import os

from .codelayer import SUBJECTS, jury_layer, eq_layer, pg_layer
from .runner import Subject


def _jury(seeds_by_id):
    layer = jury_layer()

    def args(items):
        (sid, text), = items
        return [seeds_by_id[sid]["question"], text]

    def labels(value, n):
        return [value if value in ("yes", "no", "invalid") else "OTHER:%s" % str(value)[:40]]
    return Subject("jury_judge", os.path.join(SUBJECTS, "jury_judge.py"), "judge", args, labels, layer["canon"])


def _eq(seeds_by_id):
    layer = eq_layer()

    def args(items):
        (sid, text), = items
        return [text, "strict_canonical"]

    def labels(value, n):
        if isinstance(value, dict) and isinstance(value.get("days"), int):
            return [str(value["days"])]
        return ["OTHER:%s" % str(value)[:40]]
    return Subject("eq_bench", os.path.join(SUBJECTS, "eq_bench.py"), "extract", args, labels, layer["canon"])


def _pg(seeds_by_id):
    layer = pg_layer()

    def args(items):
        return ["guard", json.dumps([{"description": text, "actions": seeds_by_id[sid]["actions"]}
                                     for sid, text in items])]

    def labels(value, n):
        if isinstance(value, list) and len(value) == n:
            return [str(v.get("x")) if isinstance(v, dict) else "OTHER" for v in value]
        return ["OTHER"] * n

    def extra(value, i):
        v = value[i] if isinstance(value, list) and len(value) > i and isinstance(value[i], dict) else {}
        return {"model_verdict": v.get("v"), "reasons": v.get("r"), "facts": v.get("f"), "digest": v.get("d")}

    def deploy_args():
        return [open(os.path.join(SUBJECTS, "registry.json")).read(),
                open(os.path.join(SUBJECTS, "signatures.json")).read()]
    return Subject("proposal_guard", os.path.join(SUBJECTS, "proposal_guard.py"), "bench", args, labels,
                   layer["canon"], batch=4, deploy_args=deploy_args, extra=extra)


def build(seeds_doc):
    out = {}
    for name, make in (("jury_judge", _jury), ("eq_bench", _eq), ("proposal_guard", _pg)):
        ss = seeds_doc["subjects"][name]
        out[name] = (make({s["id"]: s for s in ss}), ss)
    return out
