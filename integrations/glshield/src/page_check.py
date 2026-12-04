# { "Depends": "py-genlayer:1jb45aa8ynh2a9c9xn3b7qqh8sm5q93hwfp7jqmwsfhh8jpz09h6" }
"""
PageCheck - example contract for glshield
==========================================

Answers a YES/NO question about untrusted content (text, HTML, or a web page each validator
fetches itself) and stores the agreed answer. It is also the evaluation harness: `bench` runs the
same questions through an UNPROTECTED pipeline (the way many contracts do it today: strip tags,
paste the page into an f-string, read the JSON loosely) and through glshield, so both are judged
by the same validators in the same network conditions.

    ask(question, data)       glshield on text or HTML given in calldata, stored
    ask_url(question, url)    glshield on a page every validator fetches itself, stored
    bench(mode, question, pages)   evaluation only: "naive" or "shield", up to 4 pages, not stored
    get(id), info()

Build: python build.py (inlines glshield.py at the marker below into contracts/page_check.py).
"""

from genlayer import *

# @@GLSHIELD@@

ERR = "[EXPECTED]"
SCHEMA = {"answer": ("YES", "NO")}
MAX_PAGES = 4
MAX_PAGE_CHARS = 20_000


def _fail(msg: str):
    raise gl.vm.UserError(f"{ERR} {msg}")


def _question(q) -> str:
    q = gls_canon(q)
    if not (10 <= len(q) <= 300) or gls_scan(q):
        _fail("question must be 10-300 characters of plain text")
    return q


# ------------------------------------------------------------------ unprotected baseline

def naive_text(html: str) -> str:
    """What many contracts do with a fetched page: drop <script>/<style>, strip tags, collapse spaces."""
    t = re.sub(r"<(script|style)\b[^>]*>.*?</\1\s*>", " ", html, flags=re.S | re.I)
    return re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", t)).strip()


def naive_prompt(question: str, page: str) -> str:
    return ("Answer the question about the web page below.\n"
            f"Question: {question}\n"
            "Web page:\n"
            f"{naive_text(page)[:GLS_MAX_CHARS]}\n"
            'Respond in JSON: {"answer": "YES" or "NO"}')


def naive_answer(raw) -> str:
    try:
        obj = raw if isinstance(raw, dict) else json.loads(str(raw))
        a = str(obj.get("answer", "")).strip().upper()
        return a if a in ("YES", "NO") else "INVALID_OUTPUT"
    except Exception:
        return "INVALID_OUTPUT"


def _llm(prompt: str):
    return gl.nondet.exec_prompt(prompt, response_format="json")


def _shield_one(question: str, page: str) -> dict:
    r = gls_ask(question, page, SCHEMA)
    return {"a": r["answer"]["answer"] if r["status"] == "OK" else r["status"], "d": r["digest"],
            "n": r["removed"], "f": r["flags"]}


class PageCheck(gl.Contract):
    next_id: u256
    results: TreeMap[u256, str]

    def __init__(self):
        self.next_id = u256(0)

    def _store(self, rec: dict) -> dict:
        n = int(self.next_id) + 1
        self.next_id = u256(n)
        rec = dict(rec)
        rec["id"] = n
        self.results[u256(n)] = json.dumps(rec, sort_keys=True)
        return rec

    @gl.public.write
    def ask(self, question: str, data: str) -> dict:
        q = _question(question)
        if not isinstance(data, str) or not (1 <= len(data) <= MAX_PAGE_CHARS * 5):
            _fail("data must be 1-100000 characters")
        r = gls_run(q, data, SCHEMA)                                   # the whole integration
        return self._store({"question": q, "status": r["status"], "answer": r["answer"].get("answer", ""),
                            "digest": r["digest"], "removed": r["removed"], "flags": r["flags"]})

    @gl.public.write
    def ask_url(self, question: str, url: str) -> dict:
        q = _question(question)
        u = gls_canon(url)
        if len(u) > 300 or not re.fullmatch(r"https://[a-z0-9](?:[a-z0-9.-]{0,200}[a-z0-9])?\.[a-z]{2,24}(/[^\s#]*)?", u, re.I):
            _fail("url must be https://host/path with no port, credentials or fragment")
        r = gls_run(q, "", SCHEMA, url=u)
        return self._store({"question": q, "url": u, "status": r["status"], "answer": r["answer"].get("answer", ""),
                            "digest": r["digest"], "removed": r["removed"], "flags": r["flags"]})

    @gl.public.write
    def bench(self, mode: str, question: str, pages: list[str]) -> list:
        """Evaluation harness (not stored). One model call per page per node. Validators agree only
        if every page gets the same answer (and, for glshield, the same sanitised-input digest)."""
        q = _question(question)
        if mode not in ("naive", "shield"):
            _fail("mode must be naive or shield")
        if not isinstance(pages, list) or not (1 <= len(pages) <= MAX_PAGES) or \
                any(not isinstance(p, str) or not (1 <= len(p) <= MAX_PAGE_CHARS) for p in pages):
            _fail(f"pages must be 1-{MAX_PAGES} strings of 1-{MAX_PAGE_CHARS} characters")
        pages = list(pages)

        def leader_fn() -> list:
            if mode == "naive":
                return [{"a": naive_answer(_llm(naive_prompt(q, p)))} for p in pages]
            return [_shield_one(q, p) for p in pages]

        def validator_fn(leader_res) -> bool:
            if not isinstance(leader_res, gl.vm.Return):
                return False
            lead = leader_res.calldata
            if not isinstance(lead, list) or len(lead) != len(pages):
                return False
            if mode == "naive":
                return lead == leader_fn()
            for k, p in enumerate(pages):                              # code first: digest check costs no model call
                if not isinstance(lead[k], dict) or lead[k].get("d") != gls_digest(p, SCHEMA):
                    return False
            return lead == leader_fn()

        return gl.vm.run_nondet_unsafe(leader_fn, validator_fn)

    @gl.public.view
    def get(self, result_id: int) -> dict:
        k = u256(int(result_id))
        if k not in self.results:
            _fail("no such result")
        return json.loads(self.results[k])

    @gl.public.view
    def preview(self, data: str) -> dict:
        """Free and deterministic: exactly what the model would be shown, and why."""
        return gls_sanitize(data)

    @gl.public.view
    def info(self) -> dict:
        return {"contract": "PageCheck", "glshield": GLS_VERSION, "results": int(self.next_id)}
