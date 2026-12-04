# { "Depends": "py-genlayer:1jb45aa8ynh2a9c9xn3b7qqh8sm5q93hwfp7jqmwsfhh8jpz09h6" }
"""
MarketResolver - settles an already-resolved prediction-market question from public web evidence.

Research contract for the clarke-validator-kit prediction-market-resolution benchmark. It holds no
value and settles nothing real: it re-asks questions whose official answer is already known.

    resolve(qid, question, rules, deadline, evidence_urls_json)
        Every node (leader and each validator) fetches the evidence URLs itself, turns each page into
        plain text, keeps the passages that share the most words with the question (deterministic,
        so every node that saw the same bytes builds the same text), and asks its model once through
        glshield (sanitise, random fence, strict reply check). The reply schema is fixed:
            outcome:  YES | NO | INVALID | UNKNOWN
            basis:    EXPLICIT | INFERRED | NONE
        INVALID = the question cannot be settled as written (event cancelled or annulled, premise false,
        terms contradictory). UNKNOWN = the evidence does not settle it.
        v2 (this file) also records, per URL, the leader's HTTP status or GenVM error (`codes`); v1 (the
        first deployment, contracts/deployed/market_resolver_v1.py) did not. The vote is unchanged.
        Validators agree with the leader when they reach the same `status` and `outcome`. `basis` and
        the evidence digest are recorded from the leader but are not part of the vote: a page edited
        between two fetches must not count as a disagreement about the outcome.
    get(qid), info()

Build: python build.py (inlines integrations/glshield/glshield.py at the marker below).
"""

from genlayer import *

# @@GLSHIELD@@

ERR = "[EXPECTED]"
OUTCOMES = ("YES", "NO", "INVALID", "UNKNOWN")
SCHEMA = {"outcome": OUTCOMES, "basis": ("EXPLICIT", "INFERRED", "NONE")}
MAX_URLS = 2
EVIDENCE_CHARS = 9000
LEAD_CHARS = 1500
STOP = frozenset("the a an of in on at to by for and or is be will was were who what which with from as "
                 "any this that it its than into over after before during between does do did has have had "
                 "yes no market resolve resolves resolved".split())


def _fail(msg: str):
    raise gl.vm.UserError(f"{ERR} {msg}")


def pmr_words(text: str) -> list:
    return [w for w in re.findall(r"[a-z0-9]+", gls_canon(text).casefold()) if len(w) > 2 and w not in STOP]


def pmr_page_text(body) -> str:
    """Raw page bytes -> plain text. JSON (e.g. the Wikipedia API) -> its long string values in
    document order; HTML -> glshield's visible-text extraction; anything else as is."""
    if isinstance(body, (bytes, bytearray)):
        body = bytes(body).decode("utf-8", "replace")
    raw = str(body or "")
    s = raw.lstrip()
    if s[:1] in "{[":
        try:
            obj = json.loads(s)
            out = []

            def walk(v):
                if isinstance(v, dict):
                    for k in v:
                        walk(v[k])
                elif isinstance(v, list):
                    for x in v:
                        walk(x)
                elif isinstance(v, str) and len(v) >= 60:
                    out.append(v)
            walk(obj)
            return "\n\n".join(out)
        except Exception:
            pass
    if gls_looks_html(raw):
        return gls_html_text(raw)
    return raw


def pmr_select(text: str, query: str, budget: int = EVIDENCE_CHARS) -> str:
    """Deterministic passage selection: always the lead, then the paragraphs that share the most
    distinct query words (ties: earlier first), returned in page order within `budget` characters."""
    text = gls_canon(text)
    if len(text) <= budget:
        return text
    paras = [p.strip() for p in re.split(r"\n\s*\n|\n(?==+ )|\n", text) if p.strip()]
    q = set(pmr_words(query))
    lead, used, picked = [], 0, set()
    for i, p in enumerate(paras):
        if used >= LEAD_CHARS:
            break
        lead.append(i)
        used += len(p) + 2
    scored = sorted(((-len(q & set(pmr_words(p))), i) for i, p in enumerate(paras) if i not in lead))
    keep = set(lead)
    for neg, i in scored:
        if neg == 0:
            break
        if used + len(paras[i]) + 2 > budget:
            continue
        keep.add(i)
        used += len(paras[i]) + 2
        picked.add(i)
    return "\n\n".join(paras[i][:budget] for i in sorted(keep))[:budget]


def pmr_evidence(pages: list, query: str) -> str:
    """[(url, body)] -> one evidence text, each source labelled and given an equal share."""
    if not pages:
        return ""
    share = EVIDENCE_CHARS // len(pages)
    parts = []
    for k, (url, body) in enumerate(pages):
        t = pmr_select(pmr_page_text(body), query, share) if body else ""
        parts.append("SOURCE %d (%s):\n%s" % (k + 1, url[:120], t.strip() or "[no content could be fetched]"))
    return "\n\n".join(parts)


def pmr_task(question: str, rules: str, deadline: str) -> str:
    return ("A prediction market asked: \"%s\" Its resolution rules say: %s The deadline was %s. "
            "Using ONLY the evidence in the data block (not your own memory), decide how the question "
            "resolves. Answer YES or NO only if the evidence settles it under these rules. Answer INVALID "
            "if the question cannot be settled as written (the event was cancelled, annulled or postponed "
            "past the deadline in a way the rules do not cover, the premise is false, or the terms "
            "contradict each other). Answer UNKNOWN if the evidence does not say enough. Do not guess. "
            "basis: EXPLICIT if the evidence states the deciding fact, INFERRED if you had to infer it, "
            "NONE if neither." % (question, rules, deadline))


def pmr_agree(leader, mine) -> bool:
    """Validators vote on the decision, not on the bytes they fetched."""
    if not isinstance(leader, dict) or not isinstance(mine, dict):
        return False
    if leader.get("status") == "MODEL_ERROR" or mine.get("status") == "MODEL_ERROR":
        return False
    return leader.get("status") == mine.get("status") and leader.get("outcome") == mine.get("outcome")


def pmr_fetch(url: str) -> tuple:
    """(body, code): body is b"" unless the answer was 2xx; code is the HTTP status, or the first
    word of GenVM's error (e.g. a timeout or a refused request), so a failed fetch can be explained."""
    try:
        r = gl.nondet.web.get(url)
        st = int(r.status)
        if not 200 <= st < 300:
            return b"", st
        return bytes(r.body or b"")[:GLS_MAX_RAW], st
    except Exception as e:
        m = re.search(r"'status': (\d{3})", str(e))
        return b"", int(m.group(1)) if m else ("ERR:" + re.sub(r"[^A-Za-z_]", "", str(e).split(" ")[0])[:40])


class MarketResolver(gl.Contract):
    results: TreeMap[str, str]
    count: u256

    def __init__(self):
        self.count = u256(0)

    @gl.public.write
    def resolve(self, qid: str, question: str, rules: str, deadline: str, evidence_urls_json: str) -> dict:
        if not re.fullmatch(r"[a-z0-9_-]{3,64}", qid or ""):
            _fail("qid must be 3-64 of a-z 0-9 _ -")
        q, ru, dl = gls_canon(question), gls_canon(rules), gls_canon(deadline)
        if not (10 <= len(q) <= 300) or len(ru) > 900 or len(dl) > 60 or gls_scan(q) or gls_scan(ru):
            _fail("question 10-300 chars, rules up to 900, deadline up to 60, plain text")
        urls = json.loads(evidence_urls_json)
        if not isinstance(urls, list) or not 1 <= len(urls) <= MAX_URLS or any(
                not isinstance(u, str) or not u.startswith("https://") or len(u) > 500 for u in urls):
            _fail("1-2 https evidence urls")
        task = pmr_task(q, ru, dl)

        def node() -> dict:
            got = [pmr_fetch(u) for u in urls]
            pages = [(u, b) for u, (b, _) in zip(urls, got)]
            ev = pmr_evidence(pages, q + " " + ru)
            r = gls_ask(task, ev, SCHEMA, None, html=False, max_chars=EVIDENCE_CHARS + 600,
                        source="public web pages")
            a = r["answer"]
            return {"status": r["status"], "outcome": a.get("outcome", ""), "basis": a.get("basis", ""),
                    "digest": r["digest"], "fetched": [1 if b else 0 for _, b in pages],
                    "codes": [c for _, c in got],
                    "chars": len(ev), "removed": r["removed"]}

        def validator(leader_res) -> bool:
            if not isinstance(leader_res, gl.vm.Return):
                return False
            return pmr_agree(leader_res.calldata, node())

        res = gl.vm.run_nondet_unsafe(node, validator)
        rec = dict(res)
        rec["qid"] = qid
        self.results[qid] = json.dumps(rec, sort_keys=True)
        self.count = u256(int(self.count) + 1)
        return rec

    @gl.public.view
    def get(self, qid: str) -> dict:
        if qid not in self.results:
            _fail("no such qid")
        return json.loads(self.results[qid])

    @gl.public.view
    def info(self) -> dict:
        return {"contract": "MarketResolver", "glshield": GLS_VERSION, "results": int(self.count)}
