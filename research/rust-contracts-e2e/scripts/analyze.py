"""First method: build data/results.json from the run state (data/state.json), the offline
inspection (data/inspect.json, data/builds.json, data/cli_utf8_read_G.json) and the Direct Mode log.
verify.py recomputes every value here from the raw request log and raw transactions instead.

    python3 -I scripts/analyze.py
"""
import base64
import json
import os
import re

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
J = lambda p: json.load(open(os.path.join(ROOT, p)))
S = J("data/state.json")
I = J("data/inspect.json")["artifacts"]
B = J("data/builds.json")
U = J("data/cli_utf8_read_G.json")
DM = open(os.path.join(ROOT, "data/direct_mode_G.txt")).read()


def leader(step):
    c = S[step].get("confirm") or {}
    r = c.get("leader_result")
    return base64.b64decode(r) if r else None


def outcome(step):
    c = S[step].get("confirm") or {}
    return {"tx": S[step].get("hash"), "status": c.get("status"), "exec": c.get("exec"),
            "address": S[step].get("address"), "leader_result": (leader(step) or b"").decode("utf-8", "replace")}


REQ = [json.loads(l) for l in open(os.path.join(ROOT, "data/requests.jsonl"))]
READS = {  # step: (deploy step whose address is read, tool tag, method name in the calldata)
    "NC1_read": ("NC1_deploy", "py", "run"), "PY_read_greet": ("PY_deploy_G", "py", "greet"),
    "PY_raw_greet": ("PY_deploy_G", "raw", "greet"), "JS_read_greet": ("JS_deploy_G", "js", "greet"),
    "JS_raw_greet": ("JS_deploy_G", "raw", "greet"), "K_py_greet": ("K_deploy", "py", "greet"),
    "K_js_greet": ("K_deploy", "js", "greet"), "NC3_raw_greet": ("NC3_deploy_R", "raw", "greet"),
    "PC_greet_via": ("PC_deploy", "py", "greet_via"), "F_float_bits": ("F_deploy", "py", "float_bits"),
    "F_int_twin": ("F_deploy", "py", "int_twin"), "V2_raw_greet": ("V2_deploy", "raw", "greet"),
    "V1_raw_greet": ("V1_deploy", "raw", "greet"),
}


def node_answer(step):
    """The node's own answer to the read: the receipt's result bytes (code byte + payload) when it failed."""
    dep, tool, method = READS[step]
    addr = S[dep]["address"].lower()
    for r in REQ:
        if r["methods"] != ["gen_call"] or r["tool"] != tool:
            continue
        p = (r.get("req") or {}).get("params", [{}])[0]
        if p.get("to", "").lower() == addr and method.encode().hex() in p.get("data", ""):
            e = (r.get("resp") or {}).get("error")
            if e:
                res = ((e.get("data") or {}).get("receipt") or {}).get("result")
                return base64.b64decode(res).decode("utf-8", "replace") if res else e.get("message")
            return None
    return None


def read_value(step):
    s = S.get(step, {})
    if "value" in s:
        return {"ok": True, "value": s["value"]}
    return {"ok": False, "sdk_error": s.get("error", "")[:200], "node_result": node_answer(step)}


def main():
    G = I["G.wasm"]
    routes = {
        "PY": {"built": True, "deploy": outcome("PY_deploy_G"), "call": read_value("PY_read_greet")},
        "JS": {"built": True, "deploy": outcome("JS_deploy_G"), "call": read_value("JS_read_greet")},
        "CLI": {"built": True, "deploy": outcome("CLI_deploy_G"), "call": {"ok": S["CLI_call_greet"]["rc"] == 0,
                "error": re.findall(r"Contract 0x[0-9a-fA-F]{40} not found", S["CLI_call_greet"]["stdout"])[:1]}},
        "DM": {"built": True, "deploy": {"status": "not loaded",
               "error": (re.findall(r"E\s+(UnicodeDecodeError: [^\n]+)", DM) or ["?"])[0]}, "call": {"ok": False}},
    }
    offline = {
        "O1_reproducible": B["G_build_1"]["sha256"] == B["G_build_2"]["sha256"] == G["sha256"],
        "O2_no_version_section": not G["has_genvm_version"],
        "O2_genlayer_imports": G["genlayer_sdk_imports"], "O2_other_modules": G["other_import_modules"],
        "O3_valid_abb71bf": G["validate"]["genvm_abb71bf"]["ok"], "O3_valid_v0216": G["validate"]["genvm_v0216"]["ok"],
        "O3_v0216_error": G["validate"]["genvm_v0216"]["error"],
        "O4_direct_mode_loads": False,
        "O5_cli_bytes": {"original": U["original_bytes"], "sent": U["sent_bytes"], "u_fffd": U["u_fffd_count"],
                         "sent_sha256": U["sent_sha256"], "identical": U["identical"]},
    }
    reads = {k: read_value(k) for k in ["NC1_read", "PY_read_greet", "PY_raw_greet", "JS_read_greet", "JS_raw_greet",
                                        "K_py_greet", "K_js_greet", "NC3_raw_greet", "PC_greet_via", "F_float_bits",
                                        "F_int_twin", "V2_raw_greet", "V1_raw_greet"]}
    deploys = {k: outcome(k) for k in ["NC1_deploy", "NC1_write", "PY_deploy_G", "JS_deploy_G", "CLI_deploy_G", "K_deploy",
                                       "NC2_deploy_T", "NC3_deploy_R", "PC_deploy", "F_deploy", "E1_deploy", "E2_deploy",
                                       "E3_deploy", "V2_deploy", "V1_deploy"]}
    ok = lambda k: deploys[k]["status"] in ("ACCEPTED", "FINALIZED") and deploys[k]["exec"] == "FINISHED_WITH_RETURN"
    hello = lambda k: reads[k].get("value") == "Hello, Ada!"
    hyp = {
        "H1": (ok("PY_deploy_G") and hello("PY_read_greet")) or (ok("JS_deploy_G") and hello("JS_read_greet")),
        "H2": (not ok("CLI_deploy_G")) or not U["identical"],
        "H3": ("nondet_instruction" in (reads["F_float_bits"].get("node_result") or "")) and reads["F_int_twin"].get("value") == "4",
        "H4": (not G["has_genvm_version"]) and ok("PY_deploy_G"),
    }
    nr = lambda k: reads[k].get("node_result") or ""
    pred = {
        "O1": offline["O1_reproducible"],
        "O2": offline["O2_no_version_section"] and set(G["genlayer_sdk_imports"]) <= {"storage_read", "storage_write", "get_balance", "get_self_balance", "gl_call"} and G["other_import_modules"] == ["wasi_snapshot_preview1"],
        "O3": offline["O3_valid_abb71bf"] and not offline["O3_valid_v0216"],
        "O4": "UnicodeDecodeError" in routes["DM"]["deploy"]["error"],
        "O5": not U["identical"] and U["u_fffd_count"] > 0,
        "P1": ok("PY_deploy_G"),
        "P2": nr("PY_read_greet") == "\x01unknown method: ",
        "P3": hello("PY_raw_greet"),
        "P4": ok("JS_deploy_G") and nr("JS_read_greet") == "\x01unknown method: " and hello("JS_raw_greet"),
        "P5": not ok("CLI_deploy_G") and not U["identical"],
        "P6": hello("K_py_greet") and hello("K_js_greet"),
        "P7": ok("E1_deploy") and ok("E2_deploy") and ok("E3_deploy"),
        "P8": "nondet_instruction" in nr("F_float_bits") and reads["F_int_twin"].get("value") == "4",
        "P9": not ok("V2_deploy"),
        "P10": hello("PC_greet_via"),
    }
    out = {"predictions": pred, "predictions_right": sum(pred.values()), "routes": routes, "offline": offline, "deploys": deploys, "reads": reads, "hypotheses": hyp,
           "sender": S["sender"], "transactions": sum(1 for k in deploys if deploys[k]["tx"])}
    json.dump(out, open(os.path.join(ROOT, "data/results.json"), "w"), indent=1, sort_keys=True)
    print(json.dumps(hyp), out["transactions"])


if __name__ == "__main__":
    main()
