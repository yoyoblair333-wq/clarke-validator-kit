"""What studionet's own receipts say about the web calls contracts made.

A studionet transaction record keeps, for the leader, the output of every non-deterministic block in
order (`eq_outputs`: one result-code byte, then the value or the error text), the tail of GenVM's
stderr, and for every validator its vote and GenVM's non-deterministic-disagreement flag. It does not
keep the raw web responses, and it does not say which URL a block fetched. So this module combines:

    observed   what the record shows: whether a non-deterministic block ran, its error text (which
               for an unhandled fetch failure includes GenVM's WEBPAGE_LOAD_FAILED cause, the HTTP
               status and the URL), the validators' votes and the number of consensus rounds
    inferred   which hosts the block could reach: the static map of the method that was called
               (extract.py) plus the hosts of URLs passed in the call's own arguments

and labels every number with which of the two it rests on.
"""
import base64
import re

from genlayer_py.abi import calldata as _cd

from .domains import hosts_in_text, registrable, is_real

WEB_FAIL = re.compile(
    r"WEBPAGE_LOAD_FAILED|NondetException|\b(?:HTTP|status)[ _:]*[45]\d\d\b|\breturned [45]\d\d\b|\b[45]\d\d\b.{0,20}"
    r"(?:Forbidden|Not Found|Too Many|Gateway|Unavailable|Gone|Unauthori[sz]ed)|fetch(?:ing)? failed|failed to fetch|"
    r"could not be (?:retrieved|loaded|fetched)|timed? ?out|timeout|rate.?limit|unreachable|connection|"
    r"TLD_FORBIDDEN|web (?:fetch|request)|gateway returned|source returned|evidence source|RPC error|"
    r"provider_unavailable|PROVIDER_UNAVAILABLE", re.I)
STATUS_IN = re.compile(r"(?:'status': |status[ =:]+|HTTP[ _:]*|returned |error[: ]+)([1-5]\d\d)\b", re.I)
CAUSE_IN = re.compile(r"'causes': \['([A-Z_]+)'")
SOFT_FAIL = re.compile(r"\b(?:UNAVAILABLE|FETCH_FAILED|FETCH_ERROR|WEB_ERROR|NOT_FOUND|HTTP_ERROR|TIMEOUT|"
                       r"SOURCE_UNAVAILABLE|EVIDENCE_UNAVAILABLE|NO_DATA|BLOCKED)\b|'(?:status|http_status)': (?:4|5)\d\d\b"
                       r"|'ok': False|'available': False|'error': '[^']")
LLM_FAIL = re.compile(r"LLM_ERROR|exec_prompt|INVALID_IMAGE|llm", re.I)


def decode_call(tx):
    """(method, args, kwargs) of a call or deploy; ('?', [], {}) when the calldata cannot be read."""
    raw = tx.get("calldata")
    if not raw:
        return ("__init__" if tx.get("type") == 1 else "?", [], {})
    try:
        d = _cd.decode(base64.b64decode(raw))
    except Exception:
        return ("?", [], {})
    if not isinstance(d, dict):
        return ("?", [], {})
    method = d.get("method", d.get("")) if tx.get("type") == 2 else "__init__"
    args = d.get("args") or []
    kwargs = d.get("kwargs") or {}
    return (method if isinstance(method, str) else "?", args if isinstance(args, list) else [args], kwargs)


def strings_in(v, out=None, limit=400):
    out = [] if out is None else out
    if len(out) >= limit:
        return out
    if isinstance(v, str):
        out.append(v)
    elif isinstance(v, (bytes, bytearray)):
        out.append(bytes(v[:2000]).decode("utf-8", "replace"))
    elif isinstance(v, dict):
        for k, x in v.items():
            strings_in(k, out, limit)
            strings_in(x, out, limit)
    elif isinstance(v, (list, tuple)):
        for x in v:
            strings_in(x, out, limit)
    return out


def call_hosts(args, kwargs, bare=False):
    hs = set()
    for s in strings_in([args, kwargs]):
        hs |= hosts_in_text(s, bare=bare)
    return hs


def failure_of(tx):
    """Classify the leader's non-deterministic block outputs.

    Returns (kind, http_status, cause, hosts named in the error):
      kind = 'ok' | 'web' (a fetch failure surfaced as an error) | 'llm' | 'other' (an app or code error)
             | 'soft' (the block returned normally, with an unavailable/failed marker in its value)
    """
    status = cause = None
    hosts = set()
    kind = "ok"
    err_texts = [txt for code, txt in tx.get("eq") or [] if code != 0]
    stderr = (tx.get("leader_error") or [None, ""])[1] or ""
    if err_texts:
        joined = " ".join(err_texts) + " " + (stderr if any(t.startswith("exit_code") for t in err_texts) else "")
        if WEB_FAIL.search(joined):
            kind = "web"
        elif LLM_FAIL.search(joined):
            kind = "llm"
        else:
            kind = "other"
        m = STATUS_IN.search(joined)
        status = int(m.group(1)) if m else None
        m = CAUSE_IN.search(joined)
        cause = m.group(1) if m else None
        hosts = hosts_in_text(joined)
    else:
        for code, txt in tx.get("eq") or []:
            if code == 0 and SOFT_FAIL.search(txt or ""):
                kind = "soft"
                m = STATUS_IN.search(txt)
                status = int(m.group(1)) if m else None
                break
    return kind, status, cause, hosts


def votes(tx):
    """Counts of the final round's validator receipts (the leader's own receipt is not among them)."""
    c = {"agree": 0, "disagree": 0, "timeout": 0, "idle": 0, "other": 0, "flagged": 0}
    for v, flag, _ex in tx.get("validators") or []:
        c[v if v in c else "other"] += 1
        if v == "disagree" and flag is not None:      # GenVM stores the index of the block that disagreed
            c["flagged"] += 1
    return c


def observe(tx, scan_rec, contract_hosts=None):
    """One web-reaching transaction -> a flat record, or None if the called method reaches no web call."""
    method, args, kwargs = decode_call(tx)
    methods = scan_rec["methods"]
    if method in methods:
        reached = methods[method]
        method_known = True
    else:
        reached = sorted({i for v in methods.values() for i in v})
        method_known = False
    if not reached:
        return None
    sites = [scan_rec["sites"][i] for i in reached]
    static_hosts, dyn = set(), set()
    for s in sites:
        for k, hs in s["kinds"].items():
            if k in ("literal", "template", "wildcard"):
                static_hosts |= set(hs)
            elif k.startswith("dynamic"):
                dyn.add(k)
    bare = any(k in dyn for k in ("dynamic_arg",))
    arg_hosts = call_hosts(args, kwargs, bare=bare) if dyn else set()
    kind, status, cause, err_hosts = failure_of(tx)
    v = votes(tx)
    hosts = {h for h in static_hosts | arg_hosts | err_hosts if is_real(registrable(h))}
    return {
        "hash": tx["hash"], "to": tx.get("to"), "type": tx.get("type"), "created_at": tx.get("created_at"),
        "method_known": method_known, "ran_nondet": bool(tx.get("eq")), "n_blocks": len(tx.get("eq") or []),
        "apis": sorted({s["api"] for s in sites}), "wrappers": sorted({w for s in sites for w in s["wrappers"]}),
        "static_hosts": sorted(static_hosts), "arg_hosts": sorted(arg_hosts - static_hosts),
        "err_hosts": sorted(err_hosts), "hosts": sorted(hosts), "dynamic": sorted(dyn),
        "fail": kind, "status": status, "cause": cause,
        "v_agree": v["agree"], "v_disagree": v["disagree"], "v_flagged": v["flagged"], "v_timeout": v["timeout"],
        "v_idle": v["idle"], "rounds": tx.get("rounds") or 0, "leader_only": bool(tx.get("leader_only")),
        "appealed": bool(tx.get("appealed")), "tx_status": tx.get("status"),
    }


def trouble(r):
    """Consensus trouble after a web call: a disagreeing or timed-out validator, or more than one round."""
    return r["v_disagree"] > 0 or r["v_timeout"] > 0 or r["rounds"] > 1
