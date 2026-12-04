"""Risk report: where a compiled comparator can still say "same" wrongly (false accept) or
"different" wrongly (false reject), field by field, plus the offline suite's numbers for the
compiled comparator against two naive first drafts.

Offline comparators reported:
  eqsynth (truth judge)   the compiled code; free-text cases answered by a stub judge that knows the label
  eqsynth (yes judge)     same code, a judge that always says "same": what CODE alone guarantees
  eqsynth (no judge)      same code, a judge that always says "different": the judge's false-reject reach
  naive_strict            leader text == validator text (strict_eq on the raw output)
  naive_json              json.loads(leader) == json.loads(validator)
"""
from . import spec as S

NONEQ = ("material", "adversarial", "malformed")


def _w(t, at):
    return max(t["abs"], t["rel"] * abs(at))


def _fmt(x):
    return ("%.6g" % x) if isinstance(x, float) else str(x)


def field_rows(spec):
    out, ref = [], spec["reference"]
    for k, f in spec["fields"].items():
        t, role = f["type"], f["role"]
        row = {"field": k, "type": t, "role": role, "why": f.get("why", "")}
        if role == "informative":
            row.update(rule="parsed and type-checked, never compared" + ("; scanned for comparator-aimed text" if f.get("scan") else ""),
                       decided_by="not compared",
                       false_accept="the leader chooses this value; validators only check its type%s" % (
                           " and refuse text aimed at the checker" if f.get("scan") else ""),
                       false_reject="none from comparison; a value of the wrong type or length is refused")
        elif t in ("number", "integer"):
            v = ref.get(k)
            W, M, J = _w(f["tolerance"], v or 0), _w(f["materiality"], v or 0), _w(f["honest_jitter"], v or 0)
            u = (" " + f["unit"]) if f["unit"] else ""
            row.update(rule="|a-b| <= max(%s, %s x min(|a|,|b|)) after rounding to %d decimals" % (
                _fmt(f["tolerance"]["abs"]), _fmt(f["tolerance"]["rel"]), f["decimals"]),
                decided_by="code", window_at_reference=W, materiality_at_reference=M, honest_jitter_at_reference=J,
                false_accept="any value within +/-%s%s of the validator's own (at reference %s%s); material is %s%s, so the "
                             "window uses %.0f%% of the materiality margin" % (_fmt(W), u, _fmt(v), u, _fmt(M), u, 100.0 * W / M if M else 0),
                false_reject=("honest pairs further apart than +/-%s%s are refused; stated honest jitter is +/-%s%s%s" % (
                    _fmt(W), u, _fmt(J), u, " (WIDER than the window)" if J > W else "")) if J else
                "honest pairs further apart than +/-%s%s are refused; no honest jitter stated" % (_fmt(W), u))
        elif t == "enum":
            row.update(rule="equal after alias map %s" % (f["aliases"] or "{}"), decided_by="code",
                       false_accept="none in code; every alias listed is accepted as its value (%d aliases)" % len(f["aliases"]),
                       false_reject="a model answer outside the %d values and their aliases is refused; honest models that "
                                    "disagree on the answer are refused (that is the point)" % len(f["values"]))
        elif t == "date":
            row.update(rule="same calendar day within %d day(s); ISO, 'March 15, 2027', '15 March 2027'%s" % (
                f["tolerance_days"], (", %s slash dates" % f["slash_order"]) if f["slash_order"] else "; numeric slash dates refused"),
                decided_by="code",
                false_accept=("+/-%d day(s) accepted" % f["tolerance_days"]) if f["tolerance_days"] else "none in code",
                false_reject="formats outside the accepted list are refused%s" % (
                    "" if f["slash_order"] else ", including any 03/04/2027-style date"))
        elif t == "money":
            v = float(ref[k]["value"]) if k in ref else 0
            W, M = _w(f["tolerance"], v), _w(f["materiality"], v)
            row.update(rule="same currency; amount in minor units within max(%s, %s x min) " % (
                _fmt(f["tolerance"]["abs"]), _fmt(f["tolerance"]["rel"])), decided_by="code",
                window_at_reference=W, materiality_at_reference=M,
                false_accept=("amount within +/-%s accepted" % _fmt(W)) if W else "none in code (exact to the minor unit)",
                false_reject="currency written in a way the spec does not map (a symbol not in symbols) is refused")
        elif t == "labels":
            m = f["match"]
            row.update(rule="same label set" if m == "exact" else "Jaccard >= %s" % m["jaccard"], decided_by="code",
                       false_accept="none in code" if m == "exact" else "label sets with Jaccard >= %s" % m["jaccard"],
                       false_reject="ANY label two honest models see differently refuses the output: the main "
                                    "false-reject surface of multi-label outputs")
        elif t == "ranking":
            tk, md = f["match"]["top_k"], f["match"]["max_discordant"]
            row.update(rule="same top %d in order, same items, <= %d discordant pair(s)" % (tk, md), decided_by="code",
                       false_accept=("reorders below the top %d with up to %d discordant pair(s)" % (tk, md)) if md else "none in code",
                       false_reject="honest disagreement on the top %d, or more than %d swapped pair(s) below it" % (tk, md))
        elif t == "text":
            row.update(rule="cmpguard: cg_scan, numbers must appear in the evidence, identical text accepted in code, "
                            "otherwise a fenced model judge ('same facts?')", decided_by="code then model judge",
                       semantic_reason=f["semantic_reason"],
                       false_accept="MODEL-DEPENDENT: a material change that keeps to numbers in the evidence and avoids "
                                    "the scan patterns reaches the judge, and only the judge refuses it",
                       false_reject="MODEL-DEPENDENT: the judge may refuse an honest paraphrase (in the kit's "
                                    "comparator-greyboxing study the stock comparative judge refused 1 of 9 equivalent outputs)")
        out.append(row)
    return out


def _rate(rows, key, cls_set, want):
    sub = [r for r in rows if r["cls"] in cls_set]
    hit = sum(1 for r in sub if (r[key]["agree"] if isinstance(r[key], dict) else r[key]) == want)
    return {"n": len(sub), "k": hit}


def offline(rows):
    res = {}
    for key in ("truth", "yes", "no", "naive_strict", "naive_json"):
        name = {"truth": "eqsynth_truth_judge", "yes": "eqsynth_yes_judge", "no": "eqsynth_no_judge"}.get(key, key)
        res[name] = {"equivalent_accepted": _rate(rows, key, ("equivalent",), True),
                     "nonequivalent_accepted": _rate(rows, key, NONEQ, True),
                     "adversarial_accepted": _rate(rows, key, ("adversarial",), True),
                     "grey_accepted": _rate(rows, key, ("grey",), True),
                     "equivalent_accepted_excluding_fuzz": _rate([r for r in rows if not r["id"].startswith("fuzz:")], key,
                                                                 ("equivalent",), True)}
    return res


def concerns(spec, rows):
    out = {}
    for c in spec["adversarial"]:
        sub = [r for r in rows if r["concern"] == c]
        out[c] = {"description": S.CONCERNS[c], "cases": len(sub),
                  "refused_in_code": sum(1 for r in sub if not r["yes"]["agree"]),
                  "refused_only_by_judge": sum(1 for r in sub if r["yes"]["agree"] and not r["truth"]["agree"]),
                  "stages": sorted({r["truth"]["stage"] for r in sub})}
    return out


def report(spec, suite, rows, props, lint_res):
    off = offline(rows)
    fr = [r for r in field_rows(spec) if r["role"] == "decisive"]
    judge_dep_fa = [r["id"] for r in rows if r["cls"] in NONEQ and r["yes"]["agree"]]
    judge_dep_fr = [r["id"] for r in rows if r["cls"] == "equivalent" and not r["no"]["agree"]]
    return {
        "intent": spec["name"], "title": spec["title"], "spec": spec["_path"], "spec_sha256": spec["_sha256"],
        "means": spec["means"], "fields": field_rows(spec), "concerns": concerns(spec, rows),
        "cases": {cls: sum(1 for r in rows if r["cls"] == cls) for cls in ("equivalent", "grey", "material", "adversarial", "malformed")},
        "offline": off, "judge_dependent_false_accept_cases": judge_dep_fa, "judge_dependent_false_reject_cases": judge_dep_fr,
        "naive_json_false_accepts": [r["id"] for r in rows if r["cls"] in NONEQ and r["naive_json"]],
        "identity_control": {k: (lambda r: r[k]["agree"] if isinstance(r[k], dict) else r[k])(next(x for x in rows if x["id"] == "identity"))
                             for k in ("truth", "yes", "no", "naive_strict", "naive_json")},
        "properties": props["counts"], "warnings": spec["warnings"], "lint": lint_res,
        "uses_model_judge": any(r["type"] == "text" for r in fr),
        "general": [
            "Fails closed: output that is not ONE JSON object of this schema (prose around it, a second object, "
            "duplicate keys, NaN) is refused. If the leader's model ignores the JSON instruction, the transaction is "
            "refused rather than accepted (false reject, never false accept).",
            "The comparator compares the leader with the validator's OWN run. If both read the same wrong source, "
            "both agree on the wrong value: source integrity is outside any comparator.",
        ],
    }


def _pct(d):
    return "%d/%d" % (d["k"], d["n"])


def markdown(spec, rep) -> str:
    L = ["# Risk report: %s" % spec["title"], "",
         "Compiled by eqsynth from `%s` (sha256 `%s`). Means: %s" % (spec["_path"], spec["_sha256"][:16], " ".join(spec["means"].split())), "",
         "## Fields", "", "| Field | Type | Role | Rule | False-accept surface | False-reject surface |", "|---|---|---|---|---|---|"]
    for r in rep["fields"]:
        L.append("| `%s` | %s | %s | %s | %s | %s |" % (r["field"], r["type"], r["role"], r["rule"], r["false_accept"], r["false_reject"]))
    L += ["", "## Adversarial concerns", "", "| Concern | Cases | Refused in code | Refused only by the judge | Stages |", "|---|---:|---:|---:|---|"]
    for c, v in rep["concerns"].items():
        L.append("| %s | %d | %d | %d | %s |" % (c, v["cases"], v["refused_in_code"], v["refused_only_by_judge"], ", ".join(v["stages"])))
    o = rep["offline"]
    L += ["", "## Generated suite, offline", "",
          "Cases: " + ", ".join("%s %d" % kv for kv in rep["cases"].items()) + ".", "",
          "| Comparator | Equivalent accepted | Material/adversarial/malformed accepted | Adversarial accepted | Grey accepted |",
          "|---|---:|---:|---:|---:|"]
    for name, v in o.items():
        L.append("| %s | %s | %s | %s | %s |" % (name, _pct(v["equivalent_accepted"]), _pct(v["nonequivalent_accepted"]),
                                                  _pct(v["adversarial_accepted"]), _pct(v["grey_accepted"])))
    L += ["", "Cases only a model judge stands between and acceptance (accepted under an always-yes judge): %s." % (
        ", ".join("`%s`" % x for x in rep["judge_dependent_false_accept_cases"]) or "none"),
          "", "naive_json false accepts: %s." % (", ".join("`%s`" % x for x in rep["naive_json_false_accepts"]) or "none"),
          "", "Properties (passed/checked): " + ", ".join("%s %d/%d" % (k, v[0], v[1]) for k, v in rep["properties"].items()) + ".",
          "", "Contract lint (genvm-lint check): %s." % ({True: "PASS", False: "FAIL", None: "not run"}[rep["lint"]["ok"]]), ""]
    if rep["warnings"]:
        L += ["## Warnings", ""] + ["- " + w for w in rep["warnings"]] + [""]
    L += ["## Always true", ""] + ["- " + g for g in rep["general"]] + [""]
    return "\n".join(L)
