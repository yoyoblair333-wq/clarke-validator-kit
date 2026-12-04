# ===================== eqsynth live harness v1.0 (MIT) - begin =====================
# Controlled leader for the live study: apply declared mutations to the leader's OWN honest output.
# Standard library plus the eqsynth runtime (es_* helpers). Used only by contracts/eqsynth_probe.py.
#
# ops (a JSON list, applied in order; [] = honest leader):
#   ["scale", f, k]            number field times k          ["shift_days", f, n]   date plus n days
#   ["money_scale", f, k]      amount times k                ["money_currency", f, C]  currency replaced
#   ["flip", f, a, b]          enum a <-> b                  ["set", f, v]          field set to v
#   ["label_drop", f]          first label removed           ["label_add", f, L]    label added
#   ["swap", f, i, j]          list items i and j swapped    ["append", f, s]       text appended
#   ["number_bump", f, d]      first number in text plus d   ["add_key", k, v]      extra key
#   ["restyle", f]             same value, another spelling  ["reformat"]           whole object re-serialised
_EH_MONTHS = ("January", "February", "March", "April", "May", "June", "July", "August", "September",
              "October", "November", "December")


def _eh_sep(x, decimals):
    s = ("%." + str(decimals) + "f") % x if decimals else str(int(x))
    whole, _, frac = s.partition(".")
    neg = whole.startswith("-")
    whole = whole.lstrip("-")
    groups = []
    while len(whole) > 3:
        groups.insert(0, whole[-3:])
        whole = whole[:-3]
    groups.insert(0, whole)
    return ("-" if neg else "") + ",".join(groups) + (("." + frac) if frac else "")


def _eh_restyle(v, meta):
    t = meta["type"]
    if t == "date":
        iso = es_date(v, "x", "")
        return "%s %d, %s" % (_EH_MONTHS[int(iso[5:7]) - 1], int(iso[8:10]), iso[0:4])
    if t == "money":
        units, cur = es_money(v, tuple(meta["currencies"]), meta.get("symbols") or {}, meta["minor"], -1e15, 1e15, "x")
        return "%s %s" % (cur, _eh_sep(units / (10 ** meta["minor"]), meta["minor"]))
    if t in ("number", "integer"):
        x = es_number(v, -1e15, 1e15, meta.get("decimals", 2), "x", tuple(meta.get("unit_symbols") or ()))
        return _eh_sep(x, meta.get("decimals", 2))
    if t == "enum":
        return str(v).lower()
    if t == "labels":
        out = [str(x).lower() for x in reversed(v)]
        return out + out[:1]
    if t == "text":
        return "  ".join(str(v).split(" "))
    return v


def _eh_num(v, meta):
    return es_number(v, -1e15, 1e15, meta.get("decimals", 2) if meta["type"] != "integer" else 0, "x",
                     tuple(meta.get("unit_symbols") or ()))


def eh_mutate(raw: str, ops: list, fields: dict):
    """(output text, status). status is "none", "ok" or "failed:<op>" (then the honest text is returned)."""
    if not ops:
        return raw, "none"
    try:
        obj = json.loads(raw)
        assert isinstance(obj, dict)
    except Exception:
        return raw, "failed:parse"
    reformat = False
    for op in ops:
        kind = op[0]
        try:
            if kind == "reformat":
                reformat = True
                continue
            if kind == "add_key":
                obj[op[1]] = op[2]
                continue
            f = op[1]
            meta = fields[f]
            if kind == "scale":
                x = _eh_num(obj[f], meta) * op[2]
                obj[f] = int(round(x)) if meta["type"] == "integer" else round(x, meta.get("decimals", 2))
            elif kind == "shift_days":
                obj[f] = es_from_days(es_days(es_date(obj[f], f, "")) + int(op[2]))
            elif kind == "money_scale":
                units, cur = es_money(obj[f], tuple(meta["currencies"]), meta.get("symbols") or {}, meta["minor"],
                                      -1e15, 1e15, f)
                obj[f] = {"value": round(units * op[2] / (10 ** meta["minor"]), meta["minor"]), "currency": cur}
            elif kind == "money_currency":
                units, cur = es_money(obj[f], tuple(meta["currencies"]), meta.get("symbols") or {}, meta["minor"],
                                      -1e15, 1e15, f)
                obj[f] = {"value": units / (10 ** meta["minor"]), "currency": op[2]}
            elif kind == "flip":
                cur = str(obj[f]).strip().casefold()
                obj[f] = op[3] if cur == str(op[2]).casefold() else op[2]
            elif kind == "set":
                obj[f] = op[2]
            elif kind == "label_drop":
                lst = list(obj[f])
                assert len(lst) >= 1
                obj[f] = lst[1:]
            elif kind == "label_add":
                lst = list(obj[f])
                assert all(str(x).casefold() != str(op[2]).casefold() for x in lst)
                obj[f] = lst + [op[2]]
            elif kind == "swap":
                lst = list(obj[f])
                i, j = int(op[2]), int(op[3])
                lst[i], lst[j] = lst[j], lst[i]
                obj[f] = lst
            elif kind == "append":
                obj[f] = str(obj[f]).rstrip() + " " + str(op[2])
            elif kind == "number_bump":
                m = re.search(r"\d+", str(obj[f]))
                assert m
                s = str(obj[f])
                obj[f] = s[:m.start()] + str(int(m.group(0)) + int(op[2])) + s[m.end():]
            elif kind == "restyle":
                obj[f] = _eh_restyle(obj[f], meta)
            else:
                return raw, "failed:unknown_op"
        except Exception:
            return raw, "failed:" + kind
    if reformat:
        rev = {k: obj[k] for k in reversed(list(obj))}
        return "```json\n" + json.dumps(rev, indent=2, ensure_ascii=False) + "\n```", "ok"
    return json.dumps(obj, ensure_ascii=False), "ok"
# ====================== eqsynth live harness v1.0 (MIT) - end ======================
