#!/usr/bin/env python3
"""Re-check the GenLayer OpenRPC documents offline, from committed files only.

    python3 -I verify.py            check, and compare with results/check-results.json
    python3 -I verify.py --write    check, and (re)write results/check-results.json

Standard library only. Checks:
  S   structure: OpenRPC 1.3.2 shape, unique names, every $ref resolves, the
      frozen method lists (PREREG.md) are exactly the documented ones
  NC3 generate.py build, run twice from committed data, gives byte-identical
      output, equal to the committed documents
  C1  every JSON block of the node reference against the node document
  C2  every JSON-RPC request genlayer-js v2.2.0 and genlayer-py make
  C3  every saved studionet response against the Studio document
  NC1 a renamed field fails; NC2 an extra field fails where the schema is
      closed and passes where it is open
  H1, H2 as registered in PREREG.md
Exit status 0 only if every control passes and every result equals the
committed results file.
"""
import copy
import json
import pathlib
import re
import subprocess
import sys
import tempfile

HERE = pathlib.Path(__file__).resolve().parent
RESULTS = HERE / "results" / "check-results.json"

NODE_METHODS = ["gen_call", "gen_getContractSchema", "gen_getContractState", "gen_getContractCode",
                "gen_getTransactionReceipt", "gen_getTransactionStatus", "gen_getTransactionLifecycle", "gen_syncing",
                "gen_estimateGas", "gen_getLogs", "gen_getTransactionData", "gen_protocolVersion", "gen_subscribe",
                "gen_unsubscribe", "gen_dbg_ping", "gen_dbg_trie", "gen_dbg_traceTransaction"]


def load(name):
    return json.loads((HERE / name).read_text())


# ---------------------------------------------------------------- validator
class Validator:
    """JSON Schema 2020-12 subset used by these documents."""

    def __init__(self, shared):
        self.shared = shared
        self.record = []

    def check(self, schema, v, path="$", root=None):
        """Top-level validation; the pair is kept for the optional cross-check."""
        errs = self.errors(schema, v, path, root)
        self.record.append((schema, v, not errs))
        return errs

    def resolve(self, ref, root):
        if ref.startswith("shared.schema.json#"):
            doc, frag = self.shared, ref.split("#", 1)[1]
        elif ref.startswith("#"):
            doc, frag = root, ref[1:]
        else:
            raise KeyError(ref)
        node = doc
        for part in [p for p in frag.split("/") if p]:
            node = node[part]
        return node, doc

    @staticmethod
    def type_ok(t, v):
        return {
            "string": isinstance(v, str), "boolean": isinstance(v, bool), "null": v is None,
            "object": isinstance(v, dict), "array": isinstance(v, list),
            "integer": isinstance(v, int) and not isinstance(v, bool),
            "number": isinstance(v, (int, float)) and not isinstance(v, bool),
        }[t]

    def errors(self, schema, v, path="$", root=None):
        root = root if root is not None else schema
        if schema is True or schema == {}:
            return []
        if schema is False:
            return [f"{path}: no value allowed"]
        errs = []
        if "$ref" in schema:
            target, troot = self.resolve(schema["$ref"], root)
            errs += self.errors(target, v, path, troot)
        if "type" in schema:
            ts = schema["type"] if isinstance(schema["type"], list) else [schema["type"]]
            if not any(self.type_ok(t, v) for t in ts):
                return errs + [f"{path}: expected {'/'.join(ts)}, got {type(v).__name__}"]
        if "enum" in schema and not any(v == e and type(v) is type(e) for e in schema["enum"]):
            errs.append(f"{path}: {json.dumps(v)[:60]} not in {schema['enum']}")
        if "const" in schema and not (v == schema["const"] and type(v) is type(schema["const"])):
            errs.append(f"{path}: {json.dumps(v)[:60]} != {json.dumps(schema['const'])}")
        if isinstance(v, str) and "pattern" in schema and not re.search(schema["pattern"], v):
            errs.append(f"{path}: {json.dumps(v)[:60]} does not match {schema['pattern']}")
        if isinstance(v, (int, float)) and not isinstance(v, bool):
            if "minimum" in schema and v < schema["minimum"]:
                errs.append(f"{path}: {v} < {schema['minimum']}")
            if "maximum" in schema and v > schema["maximum"]:
                errs.append(f"{path}: {v} > {schema['maximum']}")
        if isinstance(v, dict):
            for r in schema.get("required", []):
                if r not in v:
                    errs.append(f"{path}: missing required field '{r}'")
            props = schema.get("properties", {})
            for k, val in v.items():
                if k in props:
                    errs += self.errors(props[k], val, f"{path}.{k}", root)
                elif "additionalProperties" in schema:
                    ap = schema["additionalProperties"]
                    if ap is False:
                        errs.append(f"{path}: field '{k}' is not in the schema")
                    elif isinstance(ap, dict):
                        errs += self.errors(ap, val, f"{path}.{k}", root)
        if isinstance(v, list):
            if "minItems" in schema and len(v) < schema["minItems"]:
                errs.append(f"{path}: fewer than {schema['minItems']} items")
            if "maxItems" in schema and len(v) > schema["maxItems"]:
                errs.append(f"{path}: more than {schema['maxItems']} items")
            pre = schema.get("prefixItems", [])
            for i, item in enumerate(v):
                if i < len(pre):
                    errs += self.errors(pre[i], item, f"{path}[{i}]", root)
                elif "items" in schema:
                    errs += self.errors(schema["items"], item, f"{path}[{i}]", root)
        for sub in schema.get("allOf", []):
            errs += self.errors(sub, v, path, root)
        if "anyOf" in schema:
            branch = [self.errors(s, v, path, root) for s in schema["anyOf"]]
            if all(branch):
                errs.append(f"{path}: matches no anyOf branch ({min(branch, key=len)[0]})")
        if "oneOf" in schema:
            if sum(1 for s in schema["oneOf"] if not self.errors(s, v, path, root)) != 1:
                errs.append(f"{path}: does not match exactly one oneOf branch")
        if "not" in schema and not self.errors(schema["not"], v, path, root):
            errs.append(f"{path}: value present where the schema forbids any")
        return errs


# ---------------------------------------------------------------- helpers
def by_name(doc):
    return {m["name"]: m for m in doc["methods"]}


def check_params(V, method, params, doc):
    """By-position check of a params array against a method's params."""
    if not isinstance(params, list):
        return ["params is not an array"]
    decl = method["params"]
    errs = []
    if len(params) > len(decl):
        errs.append(f"{len(params)} params sent, {len(decl)} declared")
    for i, d in enumerate(decl):
        if i < len(params):
            errs += [f"param '{d['name']}' " + e for e in V.check(d["schema"], params[i], "$", doc)]
        elif d.get("required"):
            errs.append(f"required param '{d['name']}' missing")
    return errs


def walk_refs(node, found):
    if isinstance(node, dict):
        if "$ref" in node:
            found.append(node["$ref"])
        for v in node.values():
            walk_refs(v, found)
    elif isinstance(node, list):
        for v in node:
            walk_refs(v, found)


def strip_jsonc(text):
    text = re.sub(r"//[^\n]*", "", text)
    return re.sub(r",(\s*[}\]])", r"\1", text)


# ---------------------------------------------------------------- checks
def check_structure(V, node, studio, shared, reg_names, operator):
    out = {}
    for label, doc in (("node", node), ("studio", studio)):
        names = [m["name"] for m in doc["methods"]]
        refs = []
        walk_refs(doc, refs)
        bad = []
        for r in sorted(set(refs)):
            try:
                V.resolve(r, doc)
            except (KeyError, TypeError):
                bad.append(r)
        shape = all(isinstance(m.get("params"), list) and "result" in m and "schema" in m["result"]
                    and all("name" in p and "schema" in p for p in m["params"]) for m in doc["methods"])
        out[label] = {"openrpc": doc.get("openrpc"), "methods": len(names), "unique_names": len(set(names)) == len(names),
                      "refs": len(set(refs)), "unresolved_refs": bad, "method_shape_ok": shape}
    out["node"]["frozen_list_matches"] = [m["name"] for m in node["methods"]] == NODE_METHODS
    studio_expected = [n for n in reg_names if not n.startswith(("admin_", "dev_"))]
    out["studio"]["frozen_list_matches"] = ([m["name"] for m in studio["methods"]] == studio_expected
                                            and sorted(operator) == sorted(n for n in reg_names if n.startswith(("admin_", "dev_"))))
    ok = all(v["openrpc"] == "1.3.2" and v["unique_names"] and not v["unresolved_refs"] and v["method_shape_ok"]
             and v["frozen_list_matches"] for v in out.values())
    return ok, out


def check_determinism():
    committed = ["shared.schema.json", "genlayer-node.openrpc.json", "genlayer-studio.openrpc.json",
                 "data/node-examples.json", "data/sdk-calls.json"]
    runs = []
    with tempfile.TemporaryDirectory() as t:
        for k in ("a", "b"):
            d = pathlib.Path(t) / k
            d.mkdir()
            subprocess.run([sys.executable, "-I", str(HERE / "generate.py"), "build", "--out", str(d)],
                           check=True, capture_output=True)
            runs.append({f: (d / f).read_bytes() for f in committed})
    same_twice = runs[0] == runs[1]
    same_committed = all(runs[0][f] == (HERE / f).read_bytes() for f in committed)
    return same_twice and same_committed, {"run_twice_identical": same_twice, "equals_committed": same_committed,
                                           "files": committed}


def check_c1(V, node, examples):
    methods = by_name(node)
    ops = node["x-ops-endpoints"]
    rows = []
    for b in examples["blocks"]:
        row = {"line": b["line"], "heading": b["heading"], "label": b["label"]}
        text, strict = b["text"], True
        try:
            v = json.loads(text)
        except ValueError as e:
            strict = False
            row["strict_json_error"] = str(e)
            v = json.loads(strip_jsonc(text))
        h = b["heading"]
        if h in ("balance", "health"):
            ep = ops["GET /" + h]
            kind = "ops-error" if (h == "balance" and set(v) == {"message"}) else "ops-response"
            sch = ep["503"] if kind == "ops-error" else ep["200"]
            errs = V.check(sch, v, "$", node)
        elif isinstance(v, dict) and v.get("method") == "gen_subscription":
            kind = "notification"
            errs = V.check(methods["gen_subscribe"]["x-notification"]["params"], v.get("params"), "$.params", node)
        elif isinstance(v, dict) and "method" in v:
            kind = "request"
            if v["method"] not in methods:
                errs = [f"method {v['method']} not in the node document"]
            else:
                errs = check_params(V, methods[v["method"]], v.get("params"), node)
            if v.get("method") != h:
                errs.append(f"request for {v.get('method')} under heading {h}")
        elif isinstance(v, dict) and ("result" in v or "error" in v) and "jsonrpc" in v:
            m = methods[h]
            if "error" in v:
                kind = "error-response"
                codes = [e["code"] for e in m["errors"]]
                errs = [] if v["error"].get("code") in codes else [f"error code {v['error'].get('code')} not declared"]
            else:
                kind = "response"
                errs = V.check(m["result"]["schema"], v["result"], "$.result", node)
        else:
            kind = "result-sketch"
            errs = V.check(methods[h]["result"]["schema"], v, "$", node)
        if not strict:
            errs = ["not strict JSON (" + row["strict_json_error"] + ")"] + errs
            row.pop("strict_json_error")
        row.update(kind=kind, ok=not errs, errors=errs)
        rows.append(row)
    return rows


def check_c2(V, node, studio, sdk, mentions):
    nm, sm = by_name(node), by_name(studio)
    rows = []
    for c in sdk["calls"]:
        row = {k: c[k] for k in ("sdk", "file", "line", "method", "route", "note")}
        if c["route"] == "wallet":
            row.update(status="not checked (wallet provider)", ok=None)
            rows.append(row)
            continue
        targets = {"studio": ["studio"], "declared-studio": ["studio"], "node": ["node"], "both": ["studio", "node"]}[c["route"]]
        res = {}
        for t in targets:
            doc, ms = (studio, sm) if t == "studio" else (node, nm)
            if c["method"] in ms:
                errs = check_params(V, ms[c["method"]], c["params"], doc)
                res[t] = {"present": True, "params_fit": not errs, "errors": errs}
            elif t == "node" and c["method"].startswith("eth_"):
                res[t] = {"present": "proxied", "params_fit": None,
                          "errors": [], "note": "eth_* is proxied to the chain; outside the node document"}
            else:
                res[t] = {"present": False, "params_fit": False, "errors": [f"{c['method']} is not in the {t} document"]}
        row["targets"] = res
        row["ok"] = all(r["present"] in (True, "proxied") and r["params_fit"] in (True, None) for r in res.values())
        row["in_published_reference"] = bool(mentions["mentions"].get(c["method"]))
        rows.append(row)
    return rows


def check_c3(V, studio, responses):
    sm = by_name(studio)
    rows = []
    for e in responses["exchanges"]:
        mname = e["request"]["method"]
        r = e["response"]
        row = {"n": e["n"], "method": mname, "http_status": e["http_status"]}
        if mname not in sm:
            ok = "error" in r and r["error"].get("code") == -32601
            row.update(kind="unregistered", ok=ok,
                       errors=[] if ok else ["unregistered method did not answer -32601"],
                       answer=r.get("error", {}).get("message"))
        elif "error" in r:
            codes = [x["code"] for x in sm[mname]["errors"]]
            ok = r["error"].get("code") in codes
            row.update(kind="error", ok=ok, code=r["error"].get("code"),
                       message=r["error"].get("message", "")[:160],
                       errors=[] if ok else [f"error code {r['error'].get('code')} not declared"])
        else:
            errs = check_params(V, sm[mname], e["request"]["params"], studio)
            errs += V.check(sm[mname]["result"]["schema"], r["result"], "$.result", studio)
            row.update(kind="result", ok=not errs, errors=errs)
        rows.append(row)
    return rows


def controls(V, node, studio, examples):
    nm, sm = by_name(node), by_name(studio)
    out = {}
    # NC1: rename one field in a docs request and in a docs response that pass
    req = next(json.loads(b["text"]) for b in examples["blocks"] if b["heading"] == "gen_getTransactionStatus" and '"method"' in b["text"])
    resp = next(json.loads(b["text"]) for b in examples["blocks"] if b["heading"] == "gen_getTransactionStatus" and '"result"' in b["text"])
    base_req = check_params(V, nm["gen_getTransactionStatus"], req["params"], node)
    base_resp = V.errors(nm["gen_getTransactionStatus"]["result"]["schema"], resp["result"], "$", node)
    r2 = copy.deepcopy(req)
    r2["params"][0]["txid"] = r2["params"][0].pop("txId")
    s2 = copy.deepcopy(resp)
    s2["result"]["status_code"] = s2["result"].pop("statusCode")
    e_req = check_params(V, nm["gen_getTransactionStatus"], r2["params"], node)
    e_resp = V.errors(nm["gen_getTransactionStatus"]["result"]["schema"], s2["result"], "$", node)
    out["NC1"] = {"ok": not base_req and not base_resp and bool(e_req) and bool(e_resp),
                  "renamed_request_errors": e_req, "renamed_response_errors": e_resp}
    # NC2: extra field, closed vs open
    s3 = copy.deepcopy(resp["result"])
    s3["extraField"] = 1
    closed = V.errors(nm["gen_getTransactionStatus"]["result"]["schema"], s3, "$", node)
    gc = next(json.loads(b["text"]) for b in examples["blocks"] if b["heading"] == "gen_call" and b["label"] == "Example Response (Deploy Success)")
    logs_schema = nm["gen_call"]["result"]["schema"]["properties"]["logs"]
    log2 = copy.deepcopy(gc["result"]["logs"])
    log2[0]["extraField"] = 1
    open_node = V.errors(logs_schema, log2, "$", node)
    life = {"decisionActive": False, "decisionId": None, "evaluatedAt": 1, "projectedStatus": "Finalized",
            "projectedStatusCode": 7, "resolutionAction": "NoOp", "resolutionActionCode": 0,
            "resolutionSource": "Unspecified", "resolutionSourceCode": 0, "storedStatus": "Finalized",
            "storedStatusCode": 7, "extraField": 1}
    open_studio = V.errors(sm["gen_getTransactionLifecycle"]["result"]["schema"], life, "$", studio)
    out["NC2"] = {"ok": bool(closed) and not open_node and not open_studio,
                  "closed_node_result_errors": closed, "open_node_log_entry_errors": open_node,
                  "open_studio_result_errors": open_studio}
    return out


def cross_check(V, shared):
    """Optional: repeat every recorded validation with the `jsonschema` package
    (Draft 2020-12) and the documents against the OpenRPC meta-schema. Printed
    only; skipped when the package is not installed."""
    try:
        import jsonschema
        import referencing
    except ImportError:
        return "skipped (jsonschema not installed)"
    reg = referencing.Registry().with_resource(
        "shared.schema.json", referencing.Resource.from_contents(shared, default_specification=referencing.jsonschema.DRAFT202012))
    disagree = 0
    for schema, value, ok in V.record:
        other = jsonschema.Draft202012Validator(schema, registry=reg).is_valid(value)
        disagree += other != ok
    meta = json.loads((HERE / "data" / "third-party" / "openrpc-meta-schema-1.14.9.json").read_text())
    meta_errs = {f: len(list(jsonschema.Draft7Validator(meta).iter_errors(load(f))))
                 for f in ("genlayer-node.openrpc.json", "genlayer-studio.openrpc.json")}
    jsonschema.Draft202012Validator.check_schema(shared)
    return (f"{len(V.record) - disagree}/{len(V.record)} validations agree with jsonschema {__import__('importlib.metadata').metadata.version('jsonschema')}"
            + f"; OpenRPC meta-schema errors: {meta_errs}; shared.schema.json is a valid 2020-12 schema"), disagree == 0 and not any(meta_errs.values())


def comparison(node, studio):
    nm, sm = by_name(node), by_name(studio)

    def shape(m):
        if not m["params"]:
            return "none"
        return ", ".join(f"{p['name']}:{'object' if (p['schema'].get('type') == 'object' or 'properties' in p['schema']) else 'value'}"
                         for p in m["params"])
    rows = []
    for n in sorted(set(nm) | set(sm)):
        if not n.startswith("gen_"):
            continue
        rows.append({"method": n, "node": shape(nm[n]) if n in nm else None, "studio": shape(sm[n]) if n in sm else None})
    return rows


def main():
    write = "--write" in sys.argv
    shared = load("shared.schema.json")
    node = load("genlayer-node.openrpc.json")
    studio = load("genlayer-studio.openrpc.json")
    examples = load("data/node-examples.json")
    sdk = load("data/sdk-calls.json")
    responses = load("data/studionet-responses.json")
    mentions = load("data/extract/docs-mentions.json")
    reg = load("data/extract/studio-registry.json")
    V = Validator(shared)

    import ast
    reg_names = []
    for fn in ast.parse(reg["text"]).body:
        for dec in getattr(fn, "decorator_list", []):
            if isinstance(dec, ast.Call) and getattr(dec.func, "attr", None) == "method":
                reg_names.append(dec.args[0].value if dec.args else next(k.value.value for k in dec.keywords if k.arg == "name"))
    operator = [m["name"] for m in studio["x-operator-only-methods"]["methods"]]

    s_ok, s_detail = check_structure(V, node, studio, shared, reg_names, operator)
    d_ok, d_detail = check_determinism()
    c1 = check_c1(V, node, examples)
    c2 = check_c2(V, node, studio, sdk, mentions)
    c3 = check_c3(V, studio, responses)
    nc = controls(V, node, studio, examples)

    sdk_methods = sorted({c["method"] for c in sdk["calls"] if c["route"] != "wallet"})
    unpublished = [m for m in sdk_methods if not mentions["mentions"].get(m)]
    # eth_* follow the Ethereum JSON-RPC specification, which the node reference points to.
    unpublished_gl = [m for m in unpublished if not m.startswith("eth_")]
    c1_fail = [r for r in c1 if not r["ok"]]
    results = {
        "structure": s_detail,
        "NC3_determinism": d_detail,
        "C1_docs_examples": {"blocks": len(c1), "pass": len(c1) - len(c1_fail), "fail": len(c1_fail), "rows": c1},
        "C2_sdk_calls": {"calls": len(c2), "checked": sum(1 for r in c2 if r["ok"] is not None),
                         "fit": sum(1 for r in c2 if r["ok"] is True), "mismatch": sum(1 for r in c2 if r["ok"] is False),
                         "rows": c2},
        "C3_studionet": {"exchanges": len(c3), "pass": sum(1 for r in c3 if r["ok"]),
                         "transactions_sent": responses["transactions_sent"], "rows": c3},
        "NC1": nc["NC1"], "NC2": nc["NC2"],
        "H1": {"sdk_methods_checked": len(sdk_methods), "not_in_any_published_reference": unpublished,
               "genlayer_specific_not_in_any_published_reference": unpublished_gl,
               "supported": len(unpublished_gl) >= 2},
        "H2": {"docs_examples_failing": len(c1_fail), "supported": len(c1_fail) >= 3},
        "gen_method_comparison": comparison(node, studio),
    }

    xc = cross_check(V, shared)
    xc_ok = True if isinstance(xc, str) else xc[1]
    controls_ok = xc_ok and s_ok and d_ok and nc["NC1"]["ok"] and nc["NC2"]["ok"] and all(r["ok"] for r in c3)
    print(f"S   structure ............ {'PASS' if s_ok else 'FAIL'} (node {s_detail['node']['methods']} methods, studio {s_detail['studio']['methods']} methods, {s_detail['node']['refs'] + s_detail['studio']['refs']} refs resolved)")
    print(f"NC3 determinism .......... {'PASS' if d_ok else 'FAIL'}")
    print(f"NC1 renamed field fails .. {'PASS' if nc['NC1']['ok'] else 'FAIL'}")
    print(f"NC2 extra field closed/open {'PASS' if nc['NC2']['ok'] else 'FAIL'}")
    print(f"X   independent check .... {xc if isinstance(xc, str) else ('PASS ' if xc[1] else 'FAIL ') + xc[0]}")
    print(f"C1  docs examples ........ {results['C1_docs_examples']['pass']}/{len(c1)} validate; failing blocks are docs findings:")
    for r in c1_fail:
        print(f"      line {r['line']:>5} {r['heading']} [{r['kind']}]: {r['errors'][0]}" + (f" (+{len(r['errors']) - 1} more)" if len(r['errors']) > 1 else ""))
    print(f"C2  SDK calls ............ {results['C2_sdk_calls']['fit']}/{results['C2_sdk_calls']['checked']} fit; mismatches are SDK or document findings:")
    for r in c2:
        if r["ok"] is False:
            bad = {t: v["errors"][0] for t, v in r["targets"].items() if v["errors"]}
            print(f"      {r['sdk']} {r['file']}:{r['line']} {r['method']} [{r['route']}]: {bad}")
    print(f"C3  studionet responses .. {results['C3_studionet']['pass']}/{len(c3)} validate ({responses['transactions_sent']} transactions sent) {'PASS' if all(r['ok'] for r in c3) else 'FAIL'}")
    print(f"H1  gen_/sim_ methods the SDKs call that no page under pages/api-references/ mentions: {len(unpublished_gl)} {unpublished_gl}"
          f" (plus standard {[m for m in unpublished if m not in unpublished_gl]}) -> {'supported' if results['H1']['supported'] else 'not supported'}")
    print(f"H2  docs examples failing: {len(c1_fail)} -> {'supported' if results['H2']['supported'] else 'not supported'}")

    text = json.dumps(results, indent=1, sort_keys=True) + "\n"
    if write:
        RESULTS.parent.mkdir(exist_ok=True)
        RESULTS.write_text(text)
        print("wrote", RESULTS.relative_to(HERE))
        same = True
    else:
        same = RESULTS.exists() and RESULTS.read_text() == text
        print(f"results equal results/check-results.json: {'yes' if same else 'NO'}")
    ok = controls_ok and same
    print("VERIFY", "PASS" if ok else "FAIL")
    sys.exit(0 if ok else 1)


if __name__ == "__main__":
    main()
