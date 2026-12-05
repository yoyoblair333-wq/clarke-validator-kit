"""Second, automatic classifier (frozen before sampling; see PREREG.md). Standard library only.

Written to disagree with the primary classifier wherever the evidence is weak. It does not walk tracebacks or apply
an ordered rule list. Instead it:
  1. re-implements Studio's own string heuristic (backend/node/genvm/error_codes.py:328-348, `_extract_from_message`)
     on the result message plus the last 400 characters of stderr, and
  2. scores keyword bags over the lower-cased tokens of the result message plus the last 3 non-empty stderr lines.
The highest-scoring group wins; a tie between two groups, or no evidence at all, gives UNCLASSIFIABLE.
Output: (fine_class, group). Fine classes are coarser than the primary's and are compared only where both define them.
"""
import base64
import re

TOK = re.compile(r"[a-z_][a-z0-9_]*|\d+")

BAGS = {
    # group: {keyword: weight}
    "CALLER": {"positional": 2, "argument": 1, "arguments": 1, "keyword": 1, "private": 2, "payable": 2,
               "decodingerror": 3, "calldata": 1, "malformed_entry": 3, "abstract": 2},
    "CONTRACT": {"forbidden": 2, "jsondecodeerror": 3, "expecting": 1, "syntaxerror": 3, "invalid_contract": 3,
                 "runner": 1, "modulenotfounderror": 3, "treemap": 2, "during": 1, "processing": 1, "encodable": 2,
                 "out_of": 2, "oom": 2, "wasm_trap": 2, "inbalance": 2, "valueerror": 1, "keyerror": 1,
                 "typeerror": 1, "attributeerror": 1, "indexerror": 1, "zerodivisionerror": 1, "assertionerror": 1,
                 "exception": 1, "runtimeerror": 1, "nameerror": 1, "overflowerror": 1, "recursionerror": 1,
                 "tld_forbidden": 3, "empty": 1, "prompt": 1},
    "SENDER_FEES": {"fee": 2, "allocation": 2, "budget": 2, "insufficientfees": 3},
    "EXTERNAL": {"nondetexception": 2, "webpage_load_failed": 3, "status_not_ok": 3, "no_provider_for_prompt": 3,
                 "internal": 1, "leader_fault": 3, "rate": 1, "provider": 1},
    "TIMEOUT": {"timeout": 3},
}
FINE_HINTS = [
    ("forbidden", "NONDET_RULE"), ("jsondecodeerror", "MODEL_OUTPUT_PARSE"), ("invalid_contract", "INVALID_PACKAGE"),
    ("positional", "CALL_ARGS_MISMATCH"), ("private", "CALL_NOT_ALLOWED"), ("payable", "CALL_NOT_ALLOWED"),
    ("treemap", "STORAGE_TYPE"), ("encodable", "RETURN_NOT_ENCODABLE"), ("modulenotfounderror", "UNSUPPORTED_ENV"),
    ("webpage_load_failed", "WEB_FETCH_FAILED"), ("status_not_ok", "LLM_PROVIDER_FAILED"),
    ("no_provider_for_prompt", "LLM_PROVIDER_FAILED"), ("timeout", "TIMEOUT"),
]
STUDIO_HEUR = {"LLM_RATE_LIMITED": "EXTERNAL", "LLM_INVALID_API_KEY": "EXTERNAL", "LLM_TIMEOUT": "TIMEOUT",
               "GENVM_TIMEOUT": "TIMEOUT", "LLM_NO_PROVIDER": "EXTERNAL"}


def studio_heuristic(message, stderr):
    """Verbatim logic of error_codes.py:_extract_from_message (lines 328-348)."""
    combined = f"{message} {stderr}".lower()
    if "rate limit" in combined or "429" in combined:
        return "LLM_RATE_LIMITED"
    if "invalid api key" in combined or "authentication" in combined:
        return "LLM_INVALID_API_KEY"
    if "timeout" in combined:
        if "llm" in combined or "provider" in combined or "openai" in combined:
            return "LLM_TIMEOUT"
        return "GENVM_TIMEOUT"
    if "no provider" in combined:
        return "LLM_NO_PROVIDER"
    return None


def classify(rec):
    lead = rec.get("leader")
    if not lead or not lead.get("execution_result"):
        return "NOT_EXECUTED", "NOT_EXECUTED"
    if lead["execution_result"] == "SUCCESS":
        return "NO_ERROR", "NO_ERROR"
    raw = lead.get("result_b64") or ""
    try:
        b = base64.b64decode(raw)
    except Exception:
        b = b""
    kind = b[0] if b else None
    msg = b[1:].decode("utf-8", "replace") if b else ""
    stderr = lead.get("stderr") or ""
    code = lead.get("error_code") or ""
    if code and code[0].isupper() and not code.isupper():  # CamelCase = a Studio fee class name
        return "FEE_REFUSED", "SENDER_FEES"
    if kind == 1 and not msg.startswith("vm error"):
        return "DELIBERATE_REVERT", "INTENDED"
    tail = [l for l in stderr.strip().split("\n") if l.strip()][-3:]
    toks = TOK.findall((msg + " " + " ".join(tail)).lower())
    score = {g: 0 for g in BAGS}
    for t in toks:
        for g, bag in BAGS.items():
            score[g] += bag.get(t, 0)
    h = studio_heuristic(msg, stderr[-400:])
    # Studio's heuristic counts only when the VM message itself is not an exit code (a traceback outranks it)
    if h and not msg.replace("vm error: ", "").startswith("exit_code"):
        score[STUDIO_HEUR[h]] += 3
    if kind in (3, 4):
        score["EXTERNAL"] += 5
    best = max(score.values())
    top = [g for g, s in score.items() if s == best]
    if best == 0 or len(top) > 1:
        return "UNCLASSIFIABLE", "UNCLASSIFIABLE"
    g = top[0]
    fine = None
    for k, f in FINE_HINTS:
        if k in toks:
            fine = f
            break
    if fine is None:
        fine = {"CALLER": "CALLER_OTHER", "CONTRACT": "UNCAUGHT_EXCEPTION", "SENDER_FEES": "FEE_REFUSED",
                "EXTERNAL": "EXTERNAL_OTHER", "TIMEOUT": "TIMEOUT"}[g]
    return fine, g
