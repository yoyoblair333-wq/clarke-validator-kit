"""Generate Python and TypeScript status constants from status_enum.json (standard library only).

    python3 -I proposal/gen_constants.py          # (re)write proposal/generated/*
    python3 -I proposal/gen_constants.py --check  # exit 1 if the generated files are stale or the JSON is invalid

The JSON is validated against genlayer_status.schema.json with a small built-in validator (the
subset of JSON Schema the schema uses) plus the invariants listed under "x-invariants".
"""
import json
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
GEN = os.path.join(HERE, "generated")


def canon(x):
    return re.sub(r"[^A-Z0-9]", "", str(x).upper())


# ------------------------------------------------------------------ validation
def _type_ok(v, t):
    types = t if isinstance(t, list) else [t]
    m = {"object": dict, "array": list, "string": str, "boolean": bool, "null": type(None)}
    for x in types:
        if x == "integer" and isinstance(v, int) and not isinstance(v, bool):
            return True
        if x in m and isinstance(v, m[x]) and not (x != "boolean" and isinstance(v, bool)):
            return True
    return False


def validate(v, s, path="$"):
    errs = []
    if "type" in s and not _type_ok(v, s["type"]):
        return [f"{path}: expected {s['type']}"]
    if "enum" in s and v not in s["enum"]:
        errs.append(f"{path}: {v!r} not in {s['enum']}")
    if "pattern" in s and isinstance(v, str) and not re.search(s["pattern"], v):
        errs.append(f"{path}: {v!r} does not match {s['pattern']}")
    if "minimum" in s and isinstance(v, int) and v < s["minimum"]:
        errs.append(f"{path}: below minimum")
    if "maximum" in s and isinstance(v, int) and v > s["maximum"]:
        errs.append(f"{path}: above maximum")
    if isinstance(v, dict):
        for r in s.get("required", []):
            if r not in v:
                errs.append(f"{path}: missing {r}")
        props = s.get("properties", {})
        for k, x in v.items():
            if k in props:
                errs += validate(x, props[k], f"{path}.{k}")
            elif s.get("additionalProperties") is False:
                errs.append(f"{path}: unexpected {k}")
            elif isinstance(s.get("additionalProperties"), dict):
                errs += validate(x, s["additionalProperties"], f"{path}.{k}")
    if isinstance(v, list):
        if len(v) < s.get("minItems", 0):
            errs.append(f"{path}: too few items")
        if "items" in s:
            for i, x in enumerate(v):
                errs += validate(x, s["items"], f"{path}[{i}]")
    return errs


def invariants(d):
    errs = []
    st = d["statuses"]
    if [x["code"] for x in st] != list(range(len(st))):
        errs.append("codes are not 0..n-1 in order")
    if len({x["name"] for x in st}) != len(st) or len({x["protocol"] for x in st}) != len(st):
        errs.append("duplicate names")
    for x in st:
        if canon(x["name"]) != canon(x["protocol"]):
            errs.append(f"{x['code']}: name and protocol name differ")
        if (x["state"] == "processing") != ("phase" in x):
            errs.append(f"{x['code']}: phase iff processing")
        if (x["state"] == "decided") != ("outcome" in x):
            errs.append(f"{x['code']}: outcome iff decided")
        if x["may_change"] != (x["state"] not in ("finalized", "canceled")):
            errs.append(f"{x['code']}: may_change")
    for k, a in d["aliases"].items():
        if a["code"] not in range(len(st)):
            errs.append(f"alias {k}: unknown code")
    return errs


def load(dirpath=HERE):
    d = json.load(open(os.path.join(dirpath, "status_enum.json")))
    s = json.load(open(os.path.join(dirpath, "genlayer_status.schema.json")))
    return d, validate(d, s) + invariants(d)


# ------------------------------------------------------------------ generation
HEADER = "Generated from proposal/status_enum.json by proposal/gen_constants.py. Do not edit."


def gen_python(d):
    st = d["statuses"]
    L = [f'"""GenLayer transaction status vocabulary. {HEADER}"""', "", "from typing import Optional", "",
         f"VERSION = {d['version']!r}", ""]
    for x in st:
        L.append(f"{x['name']} = {x['code']}")
    L += ["", "STATUSES = ("]
    for x in st:
        L.append("    " + json.dumps(x, sort_keys=True).replace("true", "True").replace("false", "False") + ",")
    L += [")", "",
          "BY_CODE = {s['code']: s for s in STATUSES}",
          f"ALIASES = {json.dumps({k: v['code'] for k, v in d['aliases'].items()}, sort_keys=True)}",
          f"RETIRED = {json.dumps(sorted(d['retired']))}",
          f"LEGACY_DECODERS = {json.dumps(d['legacy_decoders'], sort_keys=True)}",
          "FINALIZED_OUTCOME_FROM_RESULT = {"
          + ", ".join(f"{int(k)}: {json.dumps(v) if v is not None else 'None'}" for k, v in sorted(d['finalized_outcome_from_result'].items(), key=lambda kv: kv[0]) if not k.startswith("_")) + "}",
          "", "",
          "def _canon(x: str) -> str:",
          "    return ''.join(c for c in str(x).upper() if c.isalnum())",
          "", "",
          "_BY_CANON = {_canon(s['name']): s['code'] for s in STATUSES}",
          "", "",
          "def from_code(code: int) -> dict:",
          '    """Protocol ordinal -> status entry. Raises ValueError for unknown codes (never guesses)."""',
          "    if isinstance(code, bool) or int(code) not in BY_CODE:",
          "        raise ValueError(f'unknown GenLayer transaction status code: {code!r}')",
          "    return BY_CODE[int(code)]",
          "", "",
          "def from_name(name: str) -> dict:",
          '    """Any spelling (LEADER_TIMEOUT, LeaderTimeout) or a producer alias (ACTIVATED) -> status entry."""',
          "    if name in ALIASES:",
          "        return BY_CODE[ALIASES[name]]",
          "    c = _canon(name)",
          "    if c not in _BY_CANON:",
          "        raise ValueError(f'unknown GenLayer transaction status name: {name!r}')",
          "    return BY_CODE[_BY_CANON[c]]",
          "", "",
          "def decode_legacy(decoder: str, code: int) -> str:",
          '    """Decode an ordinal written by an old client with that client\'s own table (e.g. genlayer-js-1.2.0)."""',
          "    return LEGACY_DECODERS[decoder][str(int(code))]",
          "", "",
          "def finalized_outcome(result: int) -> Optional[str]:",
          '    """Outcome of a FINALIZED transaction from its result code, or None when the code cannot say."""',
          "    return FINALIZED_OUTCOME_FROM_RESULT.get(int(result))",
          ""]
    return "\n".join(L)


def gen_ts(d):
    st = d["statuses"]
    out = {k: v["code"] for k, v in d["aliases"].items()}
    res = {k: v for k, v in d["finalized_outcome_from_result"].items() if not k.startswith("_")}
    L = [f"// GenLayer transaction status vocabulary. {HEADER}",
         "// Plain `as const` objects (no TypeScript enums), so the file also runs under Node's type stripping.", "",
         f"export const VERSION = {json.dumps(d['version'])};", "",
         "export const TransactionStatusCode = {"]
    for x in st:
        L.append(f"  {x['name']}: {x['code']},")
    L += ["} as const;", "export type TransactionStatusName = keyof typeof TransactionStatusCode;", "",
          "export const STATUSES = ["]
    for x in st:
        L.append("  " + json.dumps(x, sort_keys=True) + ",")
    L += ["] as const;", "",
          f"export const ALIASES: Record<string, number> = {json.dumps(out, sort_keys=True)};",
          f"export const RETIRED: readonly string[] = {json.dumps(sorted(d['retired']))};",
          f"export const LEGACY_DECODERS: Record<string, Record<string, string>> = {json.dumps(d['legacy_decoders'], sort_keys=True)};",
          f"export const FINALIZED_OUTCOME_FROM_RESULT: Record<string, string | null> = {json.dumps(res, sort_keys=True)};", "",
          "const canon = (x: string): string => String(x).toUpperCase().replace(/[^A-Z0-9]/g, \"\");",
          "const BY_CANON: Record<string, number> = Object.fromEntries(STATUSES.map(s => [canon(s.name), s.code]));", "",
          "/** Protocol ordinal -> status entry. Throws for unknown codes (never guesses). */",
          "export function fromCode(code: number) {",
          "  const s = STATUSES.find(x => x.code === Number(code));",
          "  if (!s || typeof code === \"boolean\") throw new Error(`unknown GenLayer transaction status code: ${String(code)}`);",
          "  return s;", "}", "",
          "/** Any spelling (LEADER_TIMEOUT, LeaderTimeout) or a producer alias (ACTIVATED) -> status entry. */",
          "export function fromName(name: string) {",
          "  if (Object.prototype.hasOwnProperty.call(ALIASES, name)) return fromCode(ALIASES[name]);",
          "  const c = canon(name);",
          "  if (!Object.prototype.hasOwnProperty.call(BY_CANON, c)) throw new Error(`unknown GenLayer transaction status name: ${name}`);",
          "  return fromCode(BY_CANON[c]);", "}", "",
          "/** Decode an ordinal written by an old client with that client's own table (e.g. \"genlayer-js-1.2.0\"). */",
          "export function decodeLegacy(decoder: string, code: number): string {",
          "  return LEGACY_DECODERS[decoder][String(code)];", "}", "",
          "/** Outcome of a FINALIZED transaction from its result code, or null when the code cannot say. */",
          "export function finalizedOutcome(result: number): string | null {",
          "  const v = FINALIZED_OUTCOME_FROM_RESULT[String(result)];",
          "  return v === undefined ? null : v;", "}", ""]
    return "\n".join(L)


def outputs(d):
    return {"genlayer_status.py": gen_python(d), "genlayer_status.ts": gen_ts(d)}


def check(dirpath=HERE, crosswalk_artifacts=None):
    d, errs = load(dirpath)
    if errs:
        return False, "; ".join(errs[:5])
    for fn, text in outputs(d).items():
        p = os.path.join(dirpath, "generated", fn)
        if not os.path.exists(p) or open(p).read() != text:
            return False, f"generated/{fn} is stale"
    if crosswalk_artifacts is not None:
        mine = {x["code"]: canon(x["name"]) for x in d["statuses"]}
        for a in crosswalk_artifacts:
            if a["artifact"] in ("js2.2.0/transactionsStatusNumberToName", "js2.2.0/transactionProtocolStatusNumberToName",
                                 "py0.19.2/PROTOCOL_TRANSACTION_STATUS_NUMBER_TO_NAME", "py0.20/PROTOCOL_TRANSACTION_STATUS_NUMBER_TO_NAME",
                                 "studio/_PROTOCOL_TRANSACTION_STATUS_NAMES"):
                t = {e["ordinal"]: canon(e["name"]) for e in a["entries"]}
                if t != mine:
                    return False, f"differs from {a['artifact']}"
            if a["artifact"] == "studio/TRANSACTION_STATUS_CODES":
                t = {canon(e["name"]): e["ordinal"] for e in a["entries"]}
                for code, nm in mine.items():
                    if t.get(nm) != code:
                        return False, "differs from studio/TRANSACTION_STATUS_CODES"
                for al, v in d["aliases"].items():
                    if t.get(canon(al)) != v["code"]:
                        return False, f"alias {al} differs from Studio's code"
            if a["artifact"] == "js1.2.0/transactionsStatusNumberToName":
                t = {str(e["ordinal"]): e["name"] for e in a["entries"]}
                if t != d["legacy_decoders"]["genlayer-js-1.2.0"]:
                    return False, "legacy decoder differs from genlayer-js 1.2.0"
    return True, f"{len(d['statuses'])} statuses"


def main():
    d, errs = load()
    if errs:
        print("\n".join(errs))
        sys.exit(1)
    if "--check" in sys.argv:
        ok, why = check()
        print(("OK " if ok else "STALE ") + why)
        sys.exit(0 if ok else 1)
    os.makedirs(GEN, exist_ok=True)
    for fn, text in outputs(d).items():
        with open(os.path.join(GEN, fn), "w") as f:
            f.write(text)
    print("wrote", ", ".join(outputs(d)))


if __name__ == "__main__":
    main()
