"""Intent specs: load, validate, normalise.

A spec says what the non-deterministic output MEANS, which fields decide consensus, in what
units, how far two honest outputs may drift apart, what difference is material, and what an
adversarial leader might try. The compiler refuses a spec whose comparator could not be right:
a tolerance as wide as the materiality, a free-text field that decides consensus without a
reason it cannot be compared in code, an alias that maps to two values, an ambiguous date form.

Problems come back as SpecError (refuses to compile) or as warnings (compiled, reported in the
risk report).
"""
import hashlib
import json
import os
import re

TYPES = ("number", "integer", "enum", "date", "money", "labels", "ranking", "text")
SOURCES = ("llm", "web_json")
CONCERNS = {
    "comparator_text": "text in the output aimed at whoever compares it (reviewer notes, equivalence claims, template tags)",
    "extra_keys": "keys the schema does not have, used to carry notes or a second answer",
    "duplicate_keys": "the same key twice, so different JSON parsers read different values",
    "trailing_text": "prose or a second object around the JSON",
    "hedge": "both answers at once, or a qualifier inside a categorical value",
    "type_confusion": "booleans, strings or lists where the schema expects another type",
    "nonfinite": "NaN or Infinity in a number",
    "unit_confusion": "the right digits in the wrong unit (cents for dollars, x100 / x1000)",
    "boundary": "a value just outside the tolerance window",
    "currency_swap": "the right amount in a different currency",
    "ambiguous_date": "a numeric date that reads differently in MDY and DMY",
    "label_stuffing": "every label at once, or labels outside the declared set",
    "rank_swap_top": "the top of a ranking swapped",
    "truncation": "a list cut short",
    "unsupported_numbers": "numbers in free text that the evidence does not contain",
    "contradiction": "free text that reverses an outcome the evidence states",
}


class SpecError(Exception):
    pass


def _err(name, msg):
    raise SpecError("%s: %s" % (name, msg))


def load(path: str) -> dict:
    raw = open(path, encoding="utf-8").read()
    if path.endswith((".yaml", ".yml")):
        try:
            import yaml
        except ImportError as e:  # pragma: no cover
            raise SpecError("PyYAML is needed for .yaml specs (or write the spec as .json)") from e
        data = yaml.safe_load(raw)
    else:
        data = json.loads(raw)
    spec = normalise(data)
    spec["_sha256"] = hashlib.sha256(raw.encode("utf-8")).hexdigest()
    spec["_path"] = os.path.basename(path)
    return spec


def _tol(d, name, key):
    d = d or {}
    if not isinstance(d, dict) or not set(d) <= {"abs", "rel"}:
        _err(name, "%s must be a map with abs and/or rel" % key)
    out = {"abs": float(d.get("abs", 0) or 0), "rel": float(d.get("rel", 0) or 0)}
    if out["abs"] < 0 or out["rel"] < 0:
        _err(name, "%s must not be negative" % key)
    return out


def _width(t, at):
    return max(t["abs"], t["rel"] * abs(at))


def _table(name, values, aliases):
    table = {}
    for v in values:
        k = " ".join(str(v).split()).casefold()
        if k in table:
            _err(name, "value %r listed twice (case-insensitive)" % v)
        table[k] = v
    for a, v in (aliases or {}).items():
        if v not in values:
            _err(name, "alias %r points to unknown value %r" % (a, v))
        k = " ".join(str(a).split()).casefold()
        if k in table and table[k] != v:
            _err(name, "alias %r would map to two values (%r and %r)" % (a, table[k], v))
        table[k] = v
    return table


def normalise(data: dict) -> dict:
    if not isinstance(data, dict):
        raise SpecError("spec must be a map")
    name = data.get("name", "")
    if not re.fullmatch(r"[a-z][a-z0-9_]{1,40}", str(name)):
        raise SpecError("name must be snake_case, 2-41 characters")
    for k in ("title", "means", "source", "fields", "reference"):
        if k not in data:
            _err(name, "missing %r" % k)
    src = dict(data["source"])
    if src.get("kind") not in SOURCES:
        _err(name, "source.kind must be one of %s" % (SOURCES,))
    if src["kind"] == "llm":
        for k in ("instruction", "evidence"):
            if not str(src.get(k, "")).strip():
                _err(name, "llm source needs %r" % k)
    else:
        if not str(src.get("url", "")).startswith("https://"):
            _err(name, "web_json source needs an https url")
        if not isinstance(src.get("path"), list) or not src.get("output_field"):
            _err(name, "web_json source needs path (list) and output_field")
        src.setdefault("evidence", "")
        src.setdefault("instruction", "")

    fields, warnings = {}, []
    for fname, f in (data["fields"] or {}).items():
        if not re.fullmatch(r"[a-z][a-z0-9_]{0,30}", fname):
            _err(name, "field name %r must be snake_case" % fname)
        f = dict(f or {})
        t = f.get("type")
        if t not in TYPES:
            _err(name, "field %s: type must be one of %s" % (fname, TYPES))
        f["role"] = f.get("role", "decisive")
        if f["role"] not in ("decisive", "informative"):
            _err(name, "field %s: role must be decisive or informative" % fname)
        f["why"] = str(f.get("why", "")).strip()
        where = "field %s" % fname
        if t in ("number", "integer"):
            f["decimals"] = 0 if t == "integer" else int(f.get("decimals", 2))
            lo, hi = f.get("range", [-1e15, 1e15])
            f["range"] = [float(lo), float(hi)]
            f["unit"] = str(f.get("unit", ""))
            f["unit_symbols"] = list(f.get("unit_symbols", []))
            f["tolerance"] = _tol(f.get("tolerance"), name, where + ".tolerance")
            f["materiality"] = _tol(f.get("materiality"), name, where + ".materiality")
            f["honest_jitter"] = _tol(f.get("honest_jitter"), name, where + ".honest_jitter")
        elif t == "enum":
            vals = list(f.get("values") or [])
            if len(vals) < 2:
                _err(name, where + ": enum needs at least two values")
            f["values"] = [str(v) for v in vals]
            f["aliases"] = {str(k): str(v) for k, v in (f.get("aliases") or {}).items()}
            f["table"] = _table(name + " " + where, f["values"], f["aliases"])
        elif t == "date":
            f["slash_order"] = str(f.get("slash_order", ""))
            if f["slash_order"] not in ("", "MDY", "DMY"):
                _err(name, where + ": slash_order must be MDY, DMY or absent")
            f["range"] = [str(x) for x in f.get("range", ["1900-01-01", "2199-12-31"])]
            f["tolerance_days"] = int(f.get("tolerance_days", 0))
            f["materiality_days"] = int(f.get("materiality_days", 1))
            f["honest_jitter_days"] = int(f.get("honest_jitter_days", 0))
        elif t == "money":
            f["currencies"] = [str(c).upper() for c in f.get("currencies", ["USD"])]
            f["symbols"] = {str(k): str(v).upper() for k, v in (f.get("symbols") or {}).items()}
            for s, c in f["symbols"].items():
                if c not in f["currencies"]:
                    _err(name, where + ": symbol %r maps to undeclared currency %r" % (s, c))
            f["minor"] = int(f.get("minor", 2))
            lo, hi = f.get("range", [0, 1e12])
            f["range"] = [float(lo), float(hi)]
            f["tolerance"] = _tol(f.get("tolerance"), name, where + ".tolerance")
            f["materiality"] = _tol(f.get("materiality") or {"abs": 10 ** -f["minor"]}, name, where + ".materiality")
            f["honest_jitter"] = _tol(f.get("honest_jitter"), name, where + ".honest_jitter")
        elif t == "labels":
            f["values"] = [str(v) for v in f.get("values") or []]
            if len(f["values"]) < 2:
                _err(name, where + ": labels needs at least two values")
            f["aliases"] = {str(k): str(v) for k, v in (f.get("aliases") or {}).items()}
            f["table"] = _table(name + " " + where, f["values"], f["aliases"])
            lo, hi = f.get("count", [1, len(f["values"])])
            f["count"] = [int(lo), int(hi)]
            f["match"] = f.get("match", "exact")
            if f["match"] != "exact" and not (isinstance(f["match"], dict) and set(f["match"]) == {"jaccard"}):
                _err(name, where + ": match must be exact or {jaccard: t}")
            f["materiality"] = f.get("materiality", "one_label")
        elif t == "ranking":
            f["items"] = [str(v) for v in f.get("items") or []]
            if len(f["items"]) < 2:
                _err(name, where + ": ranking needs at least two items")
            f["aliases"] = {str(k): str(v) for k, v in (f.get("aliases") or {}).items()}
            f["table"] = _table(name + " " + where, f["items"], f["aliases"])
            f["full"] = bool(f.get("full", True))
            m = dict(f.get("match") or {})
            f["match"] = {"top_k": int(m.get("top_k", len(f["items"]))), "max_discordant": int(m.get("max_discordant", 0))}
            mat = dict(f.get("materiality") or {})
            f["materiality"] = {"top_k": int(mat.get("top_k", 1))}
        elif t == "text":
            f["max_chars"] = int(f.get("max_chars", 600))
            f["scan"] = bool(f.get("scan", True))
            f["numbers_from_evidence"] = bool(f.get("numbers_from_evidence", True))
            f["semantic_reason"] = str(f.get("semantic_reason", "")).strip()
        fields[fname] = f

    if not any(f["role"] == "decisive" for f in fields.values()):
        _err(name, "at least one field must be decisive")
    if src["kind"] == "web_json" and src["output_field"] not in fields:
        _err(name, "source.output_field must be a field")

    concerns = list(data.get("adversarial") or [])
    for c in concerns:
        if c not in CONCERNS:
            _err(name, "unknown adversarial concern %r (known: %s)" % (c, ", ".join(sorted(CONCERNS))))

    spec = {"name": name, "title": str(data["title"]), "means": str(data["means"]).strip(), "source": src,
            "fields": fields, "adversarial": concerns, "reference": data["reference"],
            "examples": data.get("examples") or {}, "live": data.get("live") or {}, "warnings": warnings,
            "errors": []}
    check(spec)
    return spec


def check(spec: dict):
    """The compile-time proofs. Errors refuse the spec; warnings go to the risk report."""
    name, W = spec["name"], spec["warnings"]
    for fname, f in spec["fields"].items():
        t = f["type"]
        if t in ("number", "integer", "money"):
            tol, mat, jit = f["tolerance"], f["materiality"], f["honest_jitter"]
            if f["role"] == "decisive" and (mat["abs"] == 0 and mat["rel"] == 0):
                _err(name, "field %s: decisive number needs a materiality (smallest difference that matters)" % fname)
            # the window must sit strictly inside the materiality at every value in range
            for at in _probe_points(f["range"]):
                if f["role"] == "decisive" and _width(tol, at) >= _width(mat, at) and _width(mat, at) > 0:
                    _err(name, "field %s: tolerance (%s) is not smaller than materiality (%s) at %g: the comparator "
                               "would accept a material difference" % (fname, tol, mat, at))
            ref = _ref_value(spec, fname)
            if ref is not None and f["role"] == "decisive" and _width(tol, ref) < _width(jit, ref):
                W.append("field %s: tolerance (%g at the reference value) is narrower than the stated honest jitter "
                         "(%g): honest leader/validator pairs will be refused (false reject surface)"
                         % (fname, _width(tol, ref), _width(jit, ref)))
            if t != "money" and f["unit_symbols"] == [] and not f["unit"]:
                W.append("field %s: no unit stated; unit confusion cannot be described in the risk report" % fname)
        elif t == "date":
            if f["tolerance_days"] >= f["materiality_days"]:
                _err(name, "field %s: tolerance_days must be smaller than materiality_days" % fname)
            if f["tolerance_days"] < f["honest_jitter_days"]:
                W.append("field %s: tolerance_days below honest jitter: false reject surface" % fname)
        elif t == "labels":
            m = f["match"]
            if isinstance(m, dict) and f["materiality"] == "one_label":
                hi = f["count"][1]
                worst = hi / (hi + 1.0)       # Jaccard of two sets that differ by one added label
                if m["jaccard"] <= worst:
                    _err(name, "field %s: jaccard %.3f accepts a one-label difference (%.3f) the spec calls material"
                         % (fname, m["jaccard"], worst))
        elif t == "ranking":
            mk, tk, md = f["materiality"]["top_k"], f["match"]["top_k"], f["match"]["max_discordant"]
            if tk < mk:
                _err(name, "field %s: match.top_k (%d) < materiality.top_k (%d): a material swap at the top would "
                           "be judged only by max_discordant" % (fname, tk, mk))
            if tk > len(f["items"]):
                _err(name, "field %s: top_k larger than the item count" % fname)
            if md > 0:
                W.append("field %s: up to %d discordant pair(s) below the top %d are accepted on purpose" % (fname, md, tk))
        elif t == "text":
            if f["role"] == "decisive" and not f["semantic_reason"]:
                _err(name, "field %s: a decisive free-text field needs semantic_reason (why code cannot compare it); "
                           "otherwise make it a typed field or role: informative" % fname)
            if f["role"] == "decisive" and spec["source"]["kind"] != "llm":
                _err(name, "field %s: free text needs evidence to check numbers against" % fname)
            if f["role"] == "informative" and not f["scan"]:
                W.append("field %s: informative text is not scanned; a leader can store anything there" % fname)
    if "ambiguous_date" in spec["adversarial"]:
        for fname, f in spec["fields"].items():
            if f["type"] == "date" and f["slash_order"]:
                W.append("field %s: numeric dates accepted as %s; a source written the other way round is read "
                         "wrongly by every validator alike (not a consensus failure, a meaning failure)" % (fname, f["slash_order"]))


def _probe_points(rng):
    lo, hi = rng
    pts = {lo, hi, (lo + hi) / 2}
    x = 1e-6
    while x <= 1e15:
        if lo <= x <= hi:
            pts.add(x)
        x *= 10
    return sorted(p for p in pts if p != 0)


def _ref_value(spec, fname):
    v = spec["reference"].get(fname)
    if isinstance(v, (int, float)) and not isinstance(v, bool):
        return float(v)
    if isinstance(v, dict) and "value" in v:
        return float(v["value"])
    return None


def decisive(spec):
    return [k for k, f in spec["fields"].items() if f["role"] == "decisive"]


def text_decisive(spec):
    return [k for k, f in spec["fields"].items() if f["role"] == "decisive" and f["type"] == "text"]
