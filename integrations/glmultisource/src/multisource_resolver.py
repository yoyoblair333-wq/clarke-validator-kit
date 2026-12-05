# { "Depends": "py-genlayer:1jb45aa8ynh2a9c9xn3b7qqh8sm5q93hwfp7jqmwsfhh8jpz09h6" }
"""
MultiSourceResolver - settles an already-resolved prediction-market question with independent evidence
channels per validator (integrations/glmultisource).

    resolve(qid, question, rules, deadline, sources_json, arm)
        sources_json: the market's pinned list, [{"ch": channel, "url": pinned URL}, ...], channels from
        wikipedia | wikidata | wikinews | espn, each URL under that channel's allow-listed prefix.
        arm "multi": every seat (leader and each validator) draws a private nonce and walks its own order
        over the list; arm "single": every seat uses Wikipedia only (the control). The date filter keeps
        only material dated at or before the cutoff, the end of the deadline day in US EST.
        A source fails on a non-2xx fetch, an unreadable body, nothing left after the date filter, a
        glshield status other than OK, or an UNKNOWN answer: the seat moves to its next source. If every
        source fails, a leader returns NO_EVIDENCE (validators reject it) and a validator disagrees.
        Validators agree only with a self-consistent leader (evidence hash, timestamps <= cutoff, source
        allowed, attempt trail = prefix of the order its nonce gives) whose outcome equals their own.
        The leader's evidence text is returned with its sha256 and CID for archiving; the stored record
        keeps the hashes, not the text.
    get(key), info()

Research contract: it holds no value and settles nothing real. Build: python build.py.
"""

from genlayer import *

# @@GLMULTISOURCE@@


def _fail(msg: str):
    raise gl.vm.UserError("[EXPECTED] " + msg)


class MultiSourceResolver(gl.Contract):
    results: TreeMap[str, str]
    count: u256

    def __init__(self):
        self.count = u256(0)

    @gl.public.write
    def resolve(self, qid: str, question: str, rules: str, deadline: str, sources_json: str, arm: str) -> dict:
        if not re.fullmatch(r"[a-z0-9_-]{3,64}", qid or ""):
            _fail("qid must be 3-64 of a-z 0-9 _ -")
        if arm not in GMS_ARMS:
            _fail("arm must be multi or single")
        q, ru = gls_canon(question), gls_canon(rules)
        if not (10 <= len(q) <= 300) or len(ru) > 900 or gls_scan(q) or gls_scan(ru):
            _fail("question 10-300 chars, rules up to 900, plain text")
        if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", deadline or ""):
            _fail("deadline must be YYYY-MM-DD")
        cutoff = gms_cutoff(deadline)
        try:
            sources = json.loads(sources_json)
            chans = gms_check_sources(sources, cutoff)
        except Exception as e:
            _fail("sources: " + str(e)[:80])
        if arm == "single" and "wikipedia" not in chans:
            _fail("the single-source arm needs a wikipedia source")
        task = gms_task(q, ru, deadline, cutoff)
        query = q + " " + ru

        def seat() -> dict:
            return gms_seat(qid, arm, sources, cutoff, task, query, gms_nonce(),
                            lambda u: gle_fetch(u, "GET"), gms_ask_live)

        def validator(leader_res) -> bool:
            if not isinstance(leader_res, gl.vm.Return):
                return False
            lead = leader_res.calldata
            if not gms_leader_ok(lead, qid, arm, sources, cutoff):
                return False
            return gms_agree(lead, seat(), qid, arm, sources, cutoff)

        res = gl.vm.run_nondet_unsafe(seat, validator)
        rec = {k: v for k, v in dict(res).items() if k != "evidence"}
        rec.update({"qid": qid, "arm": arm,
                    "sources_sha256": hashlib.sha256(sources_json.encode("utf-8")).hexdigest()})
        key = arm + ":" + qid
        self.results[key] = json.dumps(rec, sort_keys=True)
        self.count = u256(int(self.count) + 1)
        out = dict(rec)
        out["evidence"] = dict(res).get("evidence", "")
        return out

    @gl.public.view
    def get(self, key: str) -> dict:
        if key not in self.results:
            _fail("no such key")
        return json.loads(self.results[key])

    @gl.public.view
    def info(self) -> dict:
        return {"contract": "MultiSourceResolver", "glmultisource": GMS_VERSION, "glevidence": GLE_VERSION,
                "glshield": GLS_VERSION, "results": int(self.count)}
