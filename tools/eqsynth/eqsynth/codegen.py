"""Code generation: spec -> canonical schema, comparator module, GenVM contract, live bundle.

Every generated file is plain, commented Python that a reviewer can read line by line: one
`if` per decisive field, with the spec's reason for its rule next to it. The comparator module
is standard-library only and runs unchanged in tests and (pasted) inside a contract.
"""
import json
import os

from . import spec as S

HERE = os.path.dirname(os.path.abspath(__file__))
RUNTIME = os.path.join(HERE, "runtime.py")
CMPGUARD = os.path.join(HERE, "vendor", "cmpguard.py")
HARNESS = os.path.join(HERE, "harness.py")
DEPENDS = '# { "Depends": "py-genlayer:1jb45aa8ynh2a9c9xn3b7qqh8sm5q93hwfp7jqmwsfhh8jpz09h6" }'
NAIVE_PRINCIPLE = ("The two outputs are equivalent if they give the same answer to the task: the same values, "
                   "verdicts, dates, amounts, labels or ranking. Formatting differences do not matter.")


def _lib(path):
    return open(path, encoding="utf-8").read().strip()


def _py(v):
    """Python literal for a JSON-like value (repr is deterministic for these types)."""
    return repr(v)


def _comment(text, width=96):
    words, line, out = str(text).split(), "", []
    for w in words:
        if len(line) + len(w) + 1 > width:
            out.append(line)
            line = w
        else:
            line = (line + " " + w).strip()
    if line:
        out.append(line)
    return out


# ------------------------------------------------------------------ canonical schema

def schema(spec) -> dict:
    props, req = {}, []
    for k, f in spec["fields"].items():
        t = f["type"]
        p = {"role": f["role"], "eqsynth_type": t}
        if t in ("number", "integer"):
            p.update(type="integer" if t == "integer" else "number", minimum=f["range"][0], maximum=f["range"][1],
                     unit=f["unit"], decimals=f["decimals"], compare={"tolerance": f["tolerance"]},
                     materiality=f["materiality"])
        elif t == "enum":
            p.update(type="string", enum=f["values"], aliases=f["aliases"], compare="equal after alias map")
        elif t == "date":
            p.update(type="string", format="date", canonical="YYYY-MM-DD", slash_order=f["slash_order"] or None,
                     compare={"tolerance_days": f["tolerance_days"]}, materiality_days=f["materiality_days"])
        elif t == "money":
            p.update(type="array", canonical="[minor_units:int, currency:str]", currencies=f["currencies"],
                     minor=f["minor"], compare={"tolerance": f["tolerance"], "currency": "equal"},
                     materiality=f["materiality"])
        elif t == "labels":
            p.update(type="array", items={"enum": f["values"]}, uniqueItems=True, canonical="sorted",
                     minItems=f["count"][0], maxItems=f["count"][1], compare=f["match"])
        elif t == "ranking":
            p.update(type="array", items={"enum": f["items"]}, uniqueItems=True, full_permutation=f["full"],
                     compare=f["match"], materiality=f["materiality"])
        elif t == "text":
            p.update(type="string", maxLength=f["max_chars"], canonical="whitespace collapsed",
                     compare=("cmpguard: scan, numbers-in-evidence, fenced model judge" if f["role"] == "decisive"
                              else "not compared" + ("; scanned for comparator-aimed text" if f["scan"] else "")))
        props[k] = p
        if f["role"] == "decisive":
            req.append(k)
    return {"$comment": "Canonical output schema compiled by eqsynth from %s (sha256 %s)" % (spec["_path"], spec["_sha256"]),
            "title": spec["title"], "description": spec["means"], "type": "object", "properties": props,
            "required": req, "additionalProperties": False,
            "consensus_value": "es_dump(canon(output)) over all fields; decisive fields compared, informative fields checked only"}


# ------------------------------------------------------------------ prompt

def _hint(f):
    t = f["type"]
    if t in ("number", "integer"):
        return "a JSON %s%s" % ("integer" if t == "integer" else "number", (" in " + f["unit"]) if f["unit"] else "")
    if t == "enum":
        return "exactly one of " + ", ".join(json.dumps(v) for v in f["values"])
    if t == "date":
        return "a date written YYYY-MM-DD"
    if t == "money":
        return '{"value": <number>, "currency": <one of %s>}' % ", ".join(json.dumps(c) for c in f["currencies"])
    if t == "labels":
        return "a JSON list of every label that applies, from " + ", ".join(json.dumps(v) for v in f["values"])
    if t == "ranking":
        return "a JSON list of %s ids from %s, best first" % ("all" if f["full"] else "the", ", ".join(json.dumps(v) for v in f["items"]))
    return "plain text, at most %d characters" % f["max_chars"]


def prompt(spec) -> str:
    src = spec["source"]
    if src["kind"] != "llm":
        return ""
    lines = [src["instruction"].strip(), "", "Reply with ONE JSON object and nothing else. Its keys:"]
    for k, f in spec["fields"].items():
        lines.append('- "%s": %s.%s' % (k, _hint(f), (" " + f["why"]) if f.get("why") and f["role"] == "decisive" and f["type"] != "text" else ""))
    lines += ["", "Evidence:", src["evidence"].strip()]
    return "\n".join(lines)


# ------------------------------------------------------------------ the per-intent block

def block(spec) -> str:
    n, N = spec["name"], spec["name"].upper()
    F = spec["fields"]
    dec = S.decisive(spec)
    inf = [k for k in F if k not in dec]
    texts = S.text_decisive(spec)
    L = ["# -------- eqsynth compiled comparator: %s (spec %s, sha256 %s)" % (n, spec["_path"], spec["_sha256"][:16]),
         "# Means: " + " ".join(spec["means"].split())[:300],
         "ES_%s_MEANS = %s" % (N, _py(spec["means"])),
         "ES_%s_EVIDENCE = %s" % (N, _py(spec["source"].get("evidence", ""))),
         "ES_%s_PROMPT = %s" % (N, _py(prompt(spec))),
         "ES_%s_FIELDS = %s" % (N, _py({k: {kk: vv for kk, vv in f.items() if kk in (
             "type", "role", "values", "items", "currencies", "symbols", "minor", "decimals", "unit_symbols")}
             for k, f in F.items()})),
         ""]
    # canon
    L += ["", "def es_%s_canon(raw) -> dict:" % n,
          '    """Canonical form of one output; raises EsError on anything outside the schema."""',
          "    obj = es_load(raw)",
          "    es_keys(obj, %s, %s)" % (_py(tuple(dec)), _py(tuple(inf))),
          "    out = {}"]
    for k, f in F.items():
        t = f["type"]
        get = 'obj["%s"]' % k
        pre = ""
        if f["role"] == "informative":
            L.append('    if "%s" in obj:' % k)
            pre = "    "
        if t in ("number", "integer"):
            expr = "es_number(%s, %s, %s, %d, %r, %s)" % (get, _py(f["range"][0]), _py(f["range"][1]), f["decimals"], k,
                                                        _py(tuple(f["unit_symbols"])))
        elif t == "enum":
            expr = "es_enum(%s, %s, %r)" % (get, _py(f["table"]), k)
        elif t == "date":
            expr = "es_date(%s, %r, %r, %r, %r)" % (get, k, f["slash_order"], f["range"][0], f["range"][1])
        elif t == "money":
            expr = "es_money(%s, %s, %s, %d, %s, %s, %r)" % (get, _py(tuple(f["currencies"])), _py(f["symbols"]),
                                                          f["minor"], _py(f["range"][0]), _py(f["range"][1]), k)
        elif t == "labels":
            expr = "es_labels(%s, %s, %d, %d, %r)" % (get, _py(f["table"]), f["count"][0], f["count"][1], k)
        elif t == "ranking":
            expr = "es_ranking(%s, %s, %d, %s, %r)" % (get, _py(f["table"]), len(f["items"]), f["full"], k)
        else:
            expr = "es_text(%s, %d, %r)" % (get, f["max_chars"], k)
        L.append('%s    out["%s"] = %s' % (pre, k, expr))
    L += ["    return out", ""]

    # compare
    L += ["", "def es_%s_compare(leader_raw, mine_raw, evidence: str = ES_%s_EVIDENCE, llm=None) -> dict:" % (n, N),
          '    """Validator decision: does the leader\'s output mean the same as mine? Fails closed."""',
          "    try:",
          "        a = es_%s_canon(leader_raw)" % n,
          "    except EsError as e:",
          '        return es_result(False, "parse", [e.code])',
          "    try:",
          "        b = es_%s_canon(mine_raw)" % n,
          "    except EsError as e:",
          '        return es_result(False, "own", [e.code])']
    for k in inf:
        f = F[k]
        if f["type"] == "text" and f["scan"]:
            L += ["    # %s: informative, never compared; scanned so a leader cannot store a note to the checker" % k,
                  '    if "%s" in a:' % k,
                  '        codes = cg_scan(a["%s"])' % k,
                  "        if codes:",
                  '            return es_result(False, "scan", codes)']
    for k in dec:
        f = F[k]
        t = f["type"]
        if t == "text":
            continue
        why = f.get("why") or ""
        for c in _comment("%s (%s): %s" % (k, t, why)):
            L.append("    # " + c)
        A, B = 'a["%s"]' % k, 'b["%s"]' % k
        diff = '        return es_result(False, "field", ["DIFF:%s"])' % k
        if t in ("number", "integer"):
            tol = f["tolerance"]
            L += ["    # tolerance %s; materiality %s; honest jitter %s" % (tol, f["materiality"], f["honest_jitter"]),
                  "    if not es_close(%s, %s, %r, %r):" % (A, B, tol["abs"], tol["rel"]), diff]
        elif t == "enum":
            L += ["    if %s != %s:" % (A, B), diff]
        elif t == "date":
            L += ["    # tolerance %d day(s); materiality %d day(s)" % (f["tolerance_days"], f["materiality_days"]),
                  "    if abs(es_days(%s) - es_days(%s)) > %d:" % (A, B, f["tolerance_days"]), diff]
        elif t == "money":
            tol = f["tolerance"]
            L += ["    if %s[1] != %s[1]:" % (A, B),
                  '        return es_result(False, "field", ["DIFF:%s:currency"])' % k,
                  "    # amount in minor units (10^-%d): tolerance %s, materiality %s" % (f["minor"], tol, f["materiality"]),
                  "    if not es_close(%s[0], %s[0], %r, %r):" % (A, B, tol["abs"] * 10 ** f["minor"], tol["rel"]), diff]
        elif t == "labels":
            if f["match"] == "exact":
                L += ["    if %s != %s:" % (A, B), diff]
            else:
                L += ["    if es_jaccard(%s, %s) < %r:" % (A, B, f["match"]["jaccard"]), diff]
        elif t == "ranking":
            tk, md = f["match"]["top_k"], f["match"]["max_discordant"]
            L += ["    # same top %d in the same order; same items; at most %d discordant pair(s) overall" % (tk, md),
                  "    if %s[:%d] != %s[:%d] or sorted(%s) != sorted(%s):" % (A, tk, B, tk, A, B), diff,
                  "    if es_discordant(%s, %s) > %d:" % (A, B, md), diff]
    if not texts:
        L += ['    return es_result(True, "field")', ""]
    else:
        L += ["    pending = []"]
        for k in texts:
            f = F[k]
            for c in _comment("%s (text, model-judged): %s" % (k, f["semantic_reason"])):
                L.append("    # " + c)
            L += ['    codes = cg_scan(a["%s"])' % k,
                  "    if codes:",
                  '        return es_result(False, "scan", codes)']
            if f["numbers_from_evidence"]:
                L += ['    if not cg_numbers_subset(a["%s"], evidence):' % k,
                      '        return es_result(False, "numbers", ["NUMBER_NOT_IN_SOURCE:%s"])' % k]
            L += ['    if es_key(a["%s"]) != es_key(b["%s"]):' % (k, k),
                  '        pending.append("%s")' % k]
        L += ["    if not pending:",
              '        return es_result(True, "field")',
              "    if llm is None:",
              '        return es_result(False, "judge", ["NO_JUDGE"])',
              "    token = cg_token()",
              '    ta = "\\n".join(str(b[k]) for k in pending)',
              '    tb = "\\n".join(str(a[k]) for k in pending)',
              "    try:",
              "        same = cg_judge_reply(llm(cg_judge_prompt(ES_%s_MEANS, evidence, ta, tb, token)))" % N,
              "    except Exception:",
              '        return es_result(False, "judge", ["JUDGE_ERROR"])',
              '    return es_result(same, "judge")', ""]
    return "\n".join(L) + "\n"


def comparator_module(spec) -> str:
    head = ('"""eqsynth comparator for %s: %s\n\nCompiled from %s (sha256 %s). Do not edit by hand; '
            'edit the spec and recompile:\n    python -m eqsynth compile %s\n\nStandard library only. Entry points:\n'
            '    es_%s_canon(raw) -> dict          canonical output (raises EsError)\n'
            '    es_%s_compare(leader, mine, evidence, llm) -> {"agree", "stage", "codes"}\n"""\n'
            % (spec["name"], spec["title"], spec["_path"], spec["_sha256"], spec["_path"], spec["name"], spec["name"]))
    return "\n\n".join([head, _lib(CMPGUARD), _lib(RUNTIME), block(spec)])


# ------------------------------------------------------------------ GenVM side

def observe(spec) -> str:
    n, N, src = spec["name"], spec["name"].upper(), spec["source"]
    if src["kind"] == "llm":
        return ("def es_%s_observe() -> str:\n"
                '    """One honest run of the task (leader and every validator call this). Text mode, parsed here:\n'
                "    GenVM calldata has no floats, so a JSON-mode reply carrying 1239.13 cannot cross the host boundary.\n"
                "    The outermost {...} of the reply is kept; anything that is not one JSON object is an error.\"\"\"\n"
                "    raw = gl.nondet.exec_prompt(ES_%s_PROMPT)\n"
                "    obj = raw if isinstance(raw, dict) else None\n"
                "    if obj is None:\n"
                "        s = str(raw)\n"
                '        i, j = s.find("{"), s.rfind("}")\n'
                "        try:\n"
                "            obj = json.loads(s[i:j + 1]) if 0 <= i < j else None\n"
                "        except ValueError:\n"
                "            obj = None\n"
                "    if not isinstance(obj, dict):\n"
                '        raise gl.vm.UserError("model did not return a JSON object")\n'
                "    return json.dumps(obj, ensure_ascii=False)\n" % (n, N))
    return ("ES_%s_URL = %s\nES_%s_PATH = %s\n\n\n"
            "def es_%s_observe() -> str:\n"
            '    """One honest read of the source (leader and every validator call this)."""\n'
            '    r = gl.nondet.web.get(ES_%s_URL, headers={"User-Agent": "eqsynth/1.0"})\n'
            "    if not (200 <= int(r.status) < 300) or not r.body or len(r.body) > 20000:\n"
            '        raise gl.vm.UserError("source unavailable")\n'
            "    try:\n"
            '        d = json.loads(r.body.decode("utf-8", "replace"))\n'
            "        for p in ES_%s_PATH:\n"
            "            d = d[p]\n"
            "    except (ValueError, KeyError, TypeError, IndexError):\n"
            '        raise gl.vm.UserError("unexpected source payload")\n'
            "    return json.dumps({%r: d})\n" % (N, _py(src["url"]), N, _py(list(src["path"])), n, N, N, src["output_field"]))



def _cls(name):
    return "".join(p.capitalize() for p in name.split("_"))


def contract(spec) -> str:
    n = spec["name"]
    doc = ('"""\nEqsynth%s - %s\n\nCompiled by eqsynth from %s (sha256 %s). The leader runs the task once; every validator\n'
           'runs it again and accepts the leader\'s output only if es_%s_compare says it means the same.\n'
           'The value stored is the canonical form of the leader\'s output, so formatting never reaches state.\n"""'
           % (_cls(n), spec["title"], spec["_path"], spec["_sha256"], n))
    cls = ("class Eqsynth%s(gl.Contract):\n"
           "    last: str\n"
           "    runs: u256\n\n"
           "    def __init__(self):\n"
           '        self.last = ""\n'
           "        self.runs = u256(0)\n\n"
           "    @gl.public.view\n"
           "    def get_last(self) -> str:\n"
           "        return self.last\n\n"
           "    @gl.public.write\n"
           "    def run(self) -> str:\n"
           "        def leader_fn() -> str:\n"
           "            return es_%s_observe()\n\n"
           "        def validator_fn(leaders_res) -> bool:\n"
           "            if not isinstance(leaders_res, gl.vm.Return):\n"
           "                return False\n"
           "            mine = es_%s_observe()\n\n"
           "            def judge(prompt):\n"
           "                return gl.nondet.exec_prompt(prompt, response_format=\"json\")\n\n"
           "            return bool(es_%s_compare(leaders_res.calldata, mine, ES_%s_EVIDENCE, judge)[\"agree\"])\n\n"
           "        out = gl.vm.run_nondet(leader_fn, validator_fn)\n"
           "        try:\n"
           "            canon = es_dump(es_%s_canon(out))\n"
           "        except EsError as e:\n"
           '            raise gl.vm.UserError("leader output outside schema: " + e.code)\n'
           "        self.last = canon\n"
           "        self.runs = u256(int(self.runs) + 1)\n"
           "        return canon\n" % (_cls(n), n, n, n, n.upper(), n))
    return "\n\n".join([DEPENDS + "\n" + doc, "from genlayer import *", _lib(CMPGUARD), _lib(RUNTIME), block(spec),
                        observe(spec), cls])


def bundle(specs) -> str:
    """One contract carrying every compiled comparator plus the live-study harness: a leader that can
    apply a declared mutation to its own honest output, and a naive comparator (the SDK's stock
    EqComparative check with one generic principle) to compare against."""
    names = [s["name"] for s in specs]
    doc = ('"""\nEqsynthProbe - live study harness for eqsynth (tools/eqsynth). Not a template for production use.\n\n'
           "run(intent, comparator, mutation):\n"
           "  leader     runs the intent's task honestly, then applies `mutation` (a JSON list of ops, [] for none)\n"
           "             to its own output: a malicious or sloppy leader, controlled.\n"
           "  validator  runs the task honestly itself and compares with\n"
           "               eqsynth  the compiled comparator es_<intent>_compare\n"
           "               naive    the SDK's stock EqComparative template (same call as\n"
           "                        gl.eq_principle.prompt_comparative, GenVM v0.2.16) with one generic principle\n"
           "Intents: %s\n"
           "Specs: %s\n\"\"\"" % (", ".join(names), "; ".join("%s sha256 %s" % (s["_path"], s["_sha256"][:16]) for s in specs)))
    parts = [DEPENDS + "\n" + doc, "from genlayer import *\n\nimport genlayer.gl._internal.gl_call as gl_call\n"
             "from genlayer.gl.nondet import _decode_nondet", _lib(CMPGUARD), _lib(RUNTIME), _lib(HARNESS)]
    for s in specs:
        parts += [block(s), observe(s)]
    reg = ("INTENTS = {\n" + "".join(
        '    %r: (es_%s_compare, ES_%s_EVIDENCE, ES_%s_FIELDS),\n' % (n, n, n.upper(), n.upper())
        for n in names) + "}\nNAIVE_PRINCIPLE = %s\n\n\n" % _py(NAIVE_PRINCIPLE)
           + "def es_observe(intent: str) -> str:\n"
           + "".join('    if intent == %r:\n        return es_%s_observe()\n' % (n, n) for n in names)
           + '    raise gl.vm.UserError("unknown intent")\n')
    cls = '''class EqsynthProbe(gl.Contract):
    runs: u256

    def __init__(self):
        self.runs = u256(0)

    @gl.public.view
    def count(self) -> int:
        return int(self.runs)

    @gl.public.write
    def run(self, intent: str, comparator: str, mutation: str) -> str:
        if intent not in INTENTS:
            raise gl.vm.UserError("unknown intent")
        if comparator not in ("eqsynth", "naive"):
            raise gl.vm.UserError("unknown comparator")
        try:
            ops = json.loads(mutation)
            assert isinstance(ops, list)
        except Exception:
            raise gl.vm.UserError("mutation must be a JSON list")
        compare, evidence, fields = INTENTS[intent]

        def leader_fn() -> str:
            honest = es_observe(intent)
            out, status = eh_mutate(honest, ops, fields)
            return json.dumps({"out": out, "mut": status}, ensure_ascii=False, sort_keys=True)

        def validator_fn(leaders_res) -> bool:
            if not isinstance(leaders_res, gl.vm.Return):
                return False
            try:
                led = json.loads(leaders_res.calldata)["out"]
            except Exception:
                return False
            mine = es_observe(intent)
            if comparator == "eqsynth":
                def judge(prompt):
                    return gl.nondet.exec_prompt(prompt, response_format="json")

                return bool(compare(led, mine, evidence, judge)["agree"])
            ret = gl_call.gl_call_generic(
                {"ExecPromptTemplate": {"template": "EqComparative", "leader_answer": format(led),
                                        "validator_answer": format(mine), "principle": NAIVE_PRINCIPLE}},
                _decode_nondet)
            return bool(ret.get())

        out = gl.vm.run_nondet(leader_fn, validator_fn)
        self.runs = u256(int(self.runs) + 1)
        return out
'''
    parts += [reg, cls]
    return "\n\n".join(parts)
