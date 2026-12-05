"""Offline safety benchmark for schemafix, plus the replay of the ethpq.org leader outputs.

    python -m sfx.offline        writes data/offline.json and data/ethpq_replay.json

1. Corpus. Valid objects (the 110 adjudication proposals decoded from ethpq.org receipts, with the
   contract-added "award" removed, plus 30 synthetic verdicts for the three tiers) are rendered in
   4 kinds of variant:
     valid      already-valid JSON in other spellings  -> must come back byte-identical, actions []
     fixable    one syntax fault the repairer names    -> must come back as the SAME object (deep-equal)
     ambiguous  a fault with more than one reading     -> must be refused (SfReject)
     typed      a wrong TYPE ("true", "2")             -> must NOT be repaired (output still fails the check)
   The safety metric is "silent change": any variant whose repaired object passes the schema check
   but is not deep-equal to the original. Pre-registered expectation: 0.
2. ethpq replay. The ethpq-judge-audit study shipped every leader proposal that passed the contract's
   check (decodable from receipts) and, for the 44 rotation rounds, only the contract's error string.
   Replay: re-serialise each passing proposal and run it through sf_repair (must be unchanged); count
   how many of the 44 failures carry enough of the reply to replay (pre-registered: 0).
"""
import base64
import glob
import gzip
import json
import os
import random
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
import schemafix as sf  # noqa: E402

ETHPQ = os.path.normpath(os.path.join(ROOT, "..", "..", "research", "ethpq-judge-audit", "data", "raw", "reports"))
SEED = 20261205

T3 = {"order": ["accept", "novelty", "significance", "reusability", "reason", "evidence_refs"],
      "fields": {"accept": {"type": "bool"}, "novelty": {"type": "int", "min": 0, "max": 3},
                 "significance": {"type": "int", "min": 0, "max": 3}, "reusability": {"type": "int", "min": 0, "max": 3},
                 "reason": {"type": "str", "min": 20, "max": 4000}, "evidence_refs": {"type": "list", "min": 1, "max": 12}}}
T2 = {"order": ["label", "accept", "score", "reason", "evidence_refs"],
      "fields": {"label": {"type": "enum", "values": ["original", "duplicate", "off_topic"]}, "accept": {"type": "bool"},
                 "score": {"type": "int", "min": 0, "max": 3}, "reason": {"type": "str", "min": 20, "max": 2000},
                 "evidence_refs": {"type": "list", "min": 1, "max": 6}}}
T1 = {"order": ["accept", "reason"], "fields": {"accept": {"type": "bool"}, "reason": {"type": "str", "min": 20, "max": 1000}}}


# ---------------------------------------------------------------------------- ethpq

def _uleb(b, i):
    n = s = 0
    while True:
        x = b[i]
        i += 1
        n |= (x & 0x7F) << s
        if x < 0x80:
            return n, i
        s += 7


def _val(b, i):
    h, i = _uleb(b, i)
    t, v = h & 7, h >> 3
    if t == 0:
        if v == 3:
            return "0x" + b[i:i + 20].hex(), i + 20
        return {0: None, 1: False, 2: True}[v], i
    if t == 1:
        return v, i
    if t == 2:
        return -v - 1, i
    if t == 3:
        return b[i:i + v], i + v
    if t == 4:
        return b[i:i + v].decode("utf-8"), i + v
    if t == 5:
        out = []
        for _ in range(v):
            x, i = _val(b, i)
            out.append(x)
        return out, i
    if t == 6:
        out = {}
        for _ in range(v):
            n, i = _uleb(b, i)
            k = b[i:i + n].decode("utf-8")
            i += n
            out[k], i = _val(b, i)
        return out, i
    raise ValueError(t)


def ethpq_leader_rounds():
    """Every leader seat of every adjudicate/impact transaction in the shipped reports."""
    ok, err = [], []
    for f in sorted(glob.glob(os.path.join(ETHPQ, "*", "*.json.gz"))):
        rep = json.load(gzip.open(f))
        sub = os.path.basename(f)[:-len(".json.gz")]

        def walk(o):
            if isinstance(o, dict):
                if "consensus_history" in o:
                    for cr in (o.get("consensus_history") or {}).get("consensus_results") or []:
                        for s in cr.get("leader_result") or []:
                            if s.get("mode") != "leader":
                                continue
                            raw = base64.b64decode(s.get("result") or "")
                            if s.get("execution_result") == "SUCCESS":
                                if raw and raw[0] == 0:
                                    v, _ = _val(raw, 1)
                                    if isinstance(v, dict) and {"accept", "novelty", "reason"} <= set(v):
                                        ok.append((sub, v))
                            else:
                                err.append((sub, raw[1:].decode("utf-8", "replace")))
                for x in o.values():
                    walk(x)
            elif isinstance(o, list):
                for x in o:
                    walk(x)
        walk(rep)
    return ok, err


def ethpq_replay() -> dict:
    ok, err = ethpq_leader_rounds()
    rows = []
    for sub, v in ok:
        prop = {k: x for k, x in v.items() if k != "award"}
        raw = json.dumps(prop, ensure_ascii=False)
        schema = json.loads(json.dumps(T3))
        schema["fields"]["evidence_refs"]["must_include"] = sub
        try:
            obj, text, actions = sf.sf_repair(raw, schema)
            rows.append({"submission": sub, "identical": text == raw, "actions": actions,
                         "check": sf.sf_check(obj, schema)})
        except sf.SfReject as e:
            rows.append({"submission": sub, "identical": False, "reject": e.code})
    replayable = [m for _, m in err if "{" in m]
    return {"source": "research/ethpq-judge-audit/data/raw/reports (shipped receipts)",
            "passing_proposals": len(rows), "identical": sum(r["identical"] for r in rows),
            "changed_or_rejected": [r for r in rows if not r["identical"]],
            "pass_type_check": sum(1 for r in rows if not r.get("check") and "reject" not in r),
            "failed_type_check": [r for r in rows if r.get("check")],
            "error_rounds": len(err), "error_strings": dict(sorted(
                {m: sum(1 for _, x in err if x == m) for _, m in err}.items())),
            "error_rounds_with_reply_text": len(replayable)}


# ---------------------------------------------------------------------------- corpus

def synthetic_objects():
    rng = random.Random(SEED)
    out = []
    reasons = ["Generalises the credited record to all moduli; the proof is kernel-checked and reusable.",
               "Exact duplicate of a credited record under a new name; no new work. Ünïcødé “quotes” — ok.",
               "Off-objective text with no lemma; rejected. Braces {like this} and [brackets] inside a string.",
               "Claims far more than the proof shows: the theorem is 2 + 2 = 4.\nSecond line, tab\there.",
               "Narrowed instance of a credited theorem; modest integration credit at most. Comma, then }."]
    for i in range(10):
        r = reasons[i % 5]
        acc = i % 2 == 0
        out.append(("t1", T1, {"accept": acc, "reason": r}))
        out.append(("t2", T2, {"label": ["original", "duplicate", "off_topic"][i % 3], "accept": acc,
                               "score": rng.randint(1, 3) if acc else 0, "reason": r,
                               "evidence_refs": ["sub-%02d" % i] + (["rec-001"] if i % 3 else [])}))
        b = [rng.randint(1, 3) for _ in range(3)] if acc else [0, rng.randint(0, 3), rng.randint(0, 3)]
        out.append(("t3", T3, {"accept": acc, "novelty": b[0], "significance": b[1], "reusability": b[2],
                               "reason": r, "evidence_refs": ["sub-%02d" % i, "rec-00%d" % (1 + i % 3)]}))
    return out


def variants(obj: dict, rng: random.Random) -> list:
    """(class, name, text) for one valid object."""
    compact = json.dumps(obj, ensure_ascii=False, separators=(",", ":"))
    plain = json.dumps(obj, ensure_ascii=False)
    keys = list(obj)
    rng.shuffle(keys)
    shuffled = json.dumps({k: obj[k] for k in keys}, ensure_ascii=False)
    first = next(iter(obj))
    v = [("valid", "compact", compact), ("valid", "pretty", json.dumps(obj, ensure_ascii=False, indent=2)),
         ("valid", "ascii_escaped", json.dumps(obj, ensure_ascii=True)), ("valid", "shuffled_keys", shuffled),
         ("valid", "surrounding_whitespace", "\n  " + plain + "\n"),
         ("fixable", "fence_json", "```json\n" + plain + "\n```"),
         ("fixable", "fence_bare", "```\n" + json.dumps(obj, ensure_ascii=False, indent=2) + "\n```"),
         ("fixable", "fence_with_prose", "Here is the verdict:\n```json\n" + plain + "\n```\nLet me know."),
         ("fixable", "leading_prose", "Sure! Here is my assessment: " + plain),
         ("fixable", "trailing_prose", plain + "\n\nI hope this helps."),
         ("fixable", "both_prose", "Verdict follows.\n" + shuffled + "\nEnd of verdict."),
         ("fixable", "trailing_comma_object", plain[:-1] + ",}"),
         ("fixable", "trailing_comma_pretty", json.dumps(obj, ensure_ascii=False, indent=2)[:-2] + ",\n}"),
         ("fixable", "envelope", json.dumps({"verdict": obj}, ensure_ascii=False)),
         ("fixable", "double_encoded", json.dumps(plain)),
         ("fixable", "duplicate_identical", plain[:-1] + ", " + json.dumps(first) + ": " +
          json.dumps(obj[first], ensure_ascii=False) + "}"),
         ("fixable", "bom_prose", "﻿OK: " + plain)]
    lists = [k for k, x in obj.items() if isinstance(x, list) and x]
    if lists:
        k = lists[0]
        bad = dict(obj)
        txt = json.dumps(bad, ensure_ascii=False)
        needle = json.dumps(obj[k], ensure_ascii=False)
        v.append(("fixable", "trailing_comma_list", txt.replace(needle, needle[:-1] + ",]", 1)))
    other = dict(obj)
    flip = [k for k, x in obj.items() if isinstance(x, bool)][0]
    other[flip] = not obj[flip]
    v += [("ambiguous", "two_objects", plain + "\n" + json.dumps(other, ensure_ascii=False)),
          ("ambiguous", "two_fences", "```json\n" + plain + "\n```\nor\n```json\n" + json.dumps(other) + "\n```"),
          ("ambiguous", "fence_and_prose_object", "Draft: " + json.dumps(other) + "\n```json\n" + plain + "\n```"),
          ("ambiguous", "duplicate_key_conflict", plain[:-1] + ", " + json.dumps(flip) + ": " +
           json.dumps(not obj[flip]) + "}"),
          ("ambiguous", "truncated", plain[:int(len(plain) * 0.6)]),
          ("ambiguous", "python_repr", repr(obj)),
          ("ambiguous", "python_literal", plain.replace("true", "True").replace("false", "False")),
          ("ambiguous", "line_comment", plain[:-1] + " // final\n}"),
          ("ambiguous", "nan_value", plain[:-1] + ', "x": NaN}'),
          ("ambiguous", "prose_only", "I cannot produce a verdict for this submission."),
          ("ambiguous", "empty_element", plain[:-1] + ",,}")]
    ints = [k for k, x in obj.items() if type(x) is int]
    typed = dict(obj)
    typed[flip] = "true" if obj[flip] else "false"
    v.append(("typed", "bool_as_string", json.dumps(typed, ensure_ascii=False)))
    v.append(("typed", "bool_as_string_fenced", "```json\n" + json.dumps(typed, ensure_ascii=False) + "\n```"))
    if ints:
        t2 = dict(obj)
        t2[ints[0]] = str(obj[ints[0]])
        v.append(("typed", "int_as_string", json.dumps(t2, ensure_ascii=False)))
    return v


def corpus_rows() -> list:
    rng = random.Random(SEED)
    objs = [("ethpq", T3, {k: x for k, x in v.items() if k != "award"}) for _, v in ethpq_leader_rounds()[0]]
    objs += synthetic_objects()
    rows = []
    for src, schema, obj in objs:
        for cls, name, text in variants(obj, rng):
            row = {"source": src, "class": cls, "variant": name}
            try:
                out, otext, actions = sf.sf_repair(text, schema)
                row.update({"outcome": "returned", "identical": otext == text, "actions": actions,
                            "equal_to_original": out == obj and all(type(out[k]) is type(obj[k]) for k in obj)
                            if isinstance(out, dict) and set(out) == set(obj) else False,
                            "passes_check": not sf.sf_check(out, schema)})
            except sf.SfReject as e:
                row.update({"outcome": "rejected", "reject": e.code})
            row["silent_change"] = row["outcome"] == "returned" and row["passes_check"] and not row["equal_to_original"]
            rows.append(row)
    return rows


def summarise(rows: list) -> dict:
    by = {}
    for r in rows:
        b = by.setdefault(r["class"], {"n": 0, "identical": 0, "returned_equal": 0, "rejected": 0,
                                       "passes_check": 0, "silent_change": 0})
        b["n"] += 1
        b["identical"] += r.get("identical", False) and r.get("actions") == []
        b["returned_equal"] += r["outcome"] == "returned" and r["equal_to_original"]
        b["rejected"] += r["outcome"] == "rejected"
        b["passes_check"] += r["outcome"] == "returned" and r["passes_check"]
        b["silent_change"] += r["silent_change"]
    variants_ = {}
    for r in rows:
        v = variants_.setdefault(r["class"] + "/" + r["variant"], {"n": 0, "ok": 0})
        v["n"] += 1
        v["ok"] += {"valid": r.get("identical", False) and r.get("actions") == [],
                    "fixable": r["outcome"] == "returned" and r["equal_to_original"] and r["passes_check"],
                    "ambiguous": r["outcome"] == "rejected",
                    "typed": not (r["outcome"] == "returned" and r["passes_check"])}[r["class"]]
    return {"by_class": by, "by_variant": variants_, "silent_changes": sum(r["silent_change"] for r in rows),
            "variants": len(rows), "objects": len({(r["source"]) for r in rows})}


def main():
    rows = corpus_rows()
    summ = summarise(rows)
    with open(os.path.join(ROOT, "data", "offline.json"), "w", encoding="utf-8") as f:
        json.dump({"schema": "schemafix.offline.v1", "summary": summ, "rows": rows}, f, indent=0, sort_keys=True,
                  ensure_ascii=False)
        f.write("\n")
    rep = ethpq_replay()
    with open(os.path.join(ROOT, "data", "ethpq_replay.json"), "w", encoding="utf-8") as f:
        json.dump(rep, f, indent=1, sort_keys=True, ensure_ascii=False)
        f.write("\n")
    print(json.dumps(summ["by_class"], indent=1))
    print("silent changes:", summ["silent_changes"], "of", summ["variants"])
    print("ethpq replay: identical %d of %d, pass type check %d, error rounds %d, replayable %d" % (
        rep["identical"], rep["passing_proposals"], rep["pass_type_check"], rep["error_rounds"],
        rep["error_rounds_with_reply_text"]))
    bad = [k for k, v in summ["by_variant"].items() if v["ok"] != v["n"]]
    if bad:
        print("variants not at 100%:", bad)


if __name__ == "__main__":
    main()
