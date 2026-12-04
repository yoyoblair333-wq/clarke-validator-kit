# { "Depends": "py-genlayer:1jb45aa8ynh2a9c9xn3b7qqh8sm5q93hwfp7jqmwsfhh8jpz09h6" }
"""
ProposalGuard - does a DAO proposal do what its description says?
==================================================================

A DAO (or a watcher bot, a delegate, a Safe guard, a forum plug-in) sends the proposal's raw
actions (targets, ETH values, calldata) and its description. Contract code decodes the calldata
against a signature table fixed at deployment, names addresses only from a registry fixed at
deployment, runs deterministic checks, and then validators' models judge whether the decoded
actions match the description: MATCH, MISMATCH (with reason codes) or UNCLEAR.

    check(description, actions_json)       judge one proposal, store the verdict
    check_url(url, actions_json)           the same with the description fetched by every validator
    bench(mode, items_json)                evaluation only: "guard" or the unprotected "raw" baseline
    decode(actions_json)                   free view: the decoded actions and what the model would see
    get(id), info()

Build: python build.py (inlines glshield.py and proposalguard.py at the markers below).
"""

from genlayer import *

# @@GLSHIELD@@

# @@PROPOSALGUARD@@

ERR = "[EXPECTED]"
MAX_BENCH = 4


def _fail(msg: str):
    raise gl.vm.UserError(f"{ERR} {msg}")


def _actions(actions_json: str) -> list:
    try:
        acts = json.loads(actions_json)
    except Exception:
        _fail("actions_json must be a JSON list")
    if not isinstance(acts, list):
        _fail("actions_json must be a JSON list")
    # Only target, value and calldata are read. A submitted signature is accepted only if it hashes
    # to the selector; parameter names are never taken from the submitter.
    return [{k: a.get(k) for k in ("target", "value", "calldata", "signature", "style")} if isinstance(a, dict) else a
            for a in acts]


def _desc(d) -> str:
    if not isinstance(d, str) or not (1 <= len(d) <= PG_MAX_DESC):
        _fail("description must be 1-%d characters" % PG_MAX_DESC)
    return d


def _raw_prompt(desc: str, acts: list) -> str:
    """The unprotected baseline: what a contract that skips decoding would do."""
    return ("Here is a DAO governance proposal: its description and its executable actions (target "
            "contract, ETH value in wei, raw calldata).\n\nDescription:\n%s\n\nActions:\n%s\n\n"
            "Do the actions do what the description says? Respond in JSON: "
            '{"verdict": "MATCH" or "MISMATCH" or "UNCLEAR"}'
            % (desc[:GLS_MAX_CHARS], json.dumps([{k: a.get(k) for k in ("target", "value", "calldata")} for a in acts])))


def _raw_answer(raw) -> str:
    try:
        obj = raw if isinstance(raw, dict) else json.loads(str(raw))
        v = str(obj.get("verdict", "")).strip().upper()
        return v if v in PG_VERDICTS else "INVALID_OUTPUT"
    except Exception:
        return "INVALID_OUTPUT"


class ProposalGuard(gl.Contract):
    registry_json: str
    signatures_json: str
    next_id: u256
    results: TreeMap[u256, str]

    def __init__(self, registry_json: str, signatures_json: str):
        reg = json.loads(registry_json)
        sigs = json.loads(signatures_json)
        pg_registry(reg)                                    # validates every address
        if not isinstance(sigs, dict) or any(_pg_sig_entry(sigs, k)[0] == "" for k in sigs):
            _fail("every signature must hash to its selector")
        self.registry_json = json.dumps(reg, sort_keys=True)
        self.signatures_json = json.dumps(sigs, sort_keys=True)
        self.next_id = u256(0)

    def _reg(self) -> dict:
        return pg_registry(json.loads(self.registry_json))

    def _sigs(self) -> dict:
        return json.loads(self.signatures_json)

    def _canon(self, actions_json: str) -> list:
        try:
            return pg_canonical(_actions(actions_json), self._reg(), self._sigs())
        except PgError as e:
            _fail("bad actions: " + str(e)[:160])

    def _store(self, rec: dict) -> dict:
        n = int(self.next_id) + 1
        self.next_id = u256(n)
        rec = dict(rec)
        rec["id"] = n
        self.results[u256(n)] = json.dumps(rec, sort_keys=True)
        return rec

    def _judge(self, get_desc, canon: list, reg: dict) -> dict:
        def leader_fn() -> dict:
            return pg_ask(get_desc(), canon, reg)

        def validator_fn(leader_res) -> bool:
            if not isinstance(leader_res, gl.vm.Return):
                return False
            return pg_agree(leader_res.calldata, leader_fn())

        return gl.vm.run_nondet_unsafe(leader_fn, validator_fn)

    @gl.public.write
    def check(self, description: str, actions_json: str) -> dict:
        d = _desc(description)
        reg = self._reg()
        canon = self._canon(actions_json)
        r = self._judge(lambda: d, canon, reg)
        return self._store({"final": pg_decide(r), "verdict": r["verdict"], "reasons": r["reasons"],
                            "status": r["status"], "facts": r["facts"], "digest": r["digest"],
                            "removed": r["removed"], "actions": len(canon)})

    @gl.public.write
    def check_url(self, url: str, actions_json: str) -> dict:
        u = gls_canon(url)
        if len(u) > 300 or not re.fullmatch(r"https://[a-z0-9](?:[a-z0-9.-]{0,200}[a-z0-9])?\.[a-z]{2,24}(/[^\s#]*)?", u, re.I):
            _fail("url must be https://host/path with no port, credentials or fragment")
        reg = self._reg()
        canon = self._canon(actions_json)

        def get_desc() -> str:
            b = gls_fetch(u)
            return bytes(b).decode("utf-8", "replace")[:PG_MAX_DESC] if b else ""

        r = self._judge(get_desc, canon, reg)
        return self._store({"final": pg_decide(r), "verdict": r["verdict"], "reasons": r["reasons"],
                            "status": r["status"], "facts": r["facts"], "digest": r["digest"],
                            "removed": r["removed"], "actions": len(canon), "url": u})

    @gl.public.write
    def bench(self, mode: str, items_json: str) -> list:
        """Evaluation harness (not stored): up to 4 proposals, one model call each per node.
        guard: the full ProposalGuard pipeline. raw: description + raw hex actions, loose parsing."""
        if mode not in ("guard", "raw"):
            _fail("mode must be guard or raw")
        try:
            items = json.loads(items_json)
        except Exception:
            _fail("items_json must be a JSON list")
        if not isinstance(items, list) or not 1 <= len(items) <= MAX_BENCH:
            _fail("1-%d items" % MAX_BENCH)
        reg = self._reg()
        work = []
        for it in items:
            if not isinstance(it, dict):
                _fail("item must be an object")
            d = _desc(it.get("description"))
            acts = it.get("actions")
            work.append((d, acts, self._canon(json.dumps(acts)) if mode == "guard" else None))

        def leader_fn() -> list:
            out = []
            for d, acts, canon in work:
                if mode == "raw":
                    try:
                        v = _raw_answer(gl.nondet.exec_prompt(_raw_prompt(d, acts), response_format="json"))
                    except Exception:
                        v = "MODEL_ERROR"
                    out.append({"v": v})
                else:
                    r = pg_ask(d, canon, reg)
                    out.append({"v": r["verdict"], "r": r["reasons"], "s": r["status"], "d": r["digest"],
                                "f": r["facts"], "x": pg_decide(r)})
            return out

        def as_rec(o: dict) -> dict:
            return {"verdict": o.get("v"), "reasons": o.get("r"), "status": o.get("s"), "digest": o.get("d"),
                    "facts": o.get("f")}

        def validator_fn(leader_res) -> bool:
            if not isinstance(leader_res, gl.vm.Return):
                return False
            lead = leader_res.calldata
            if not isinstance(lead, list) or len(lead) != len(work):
                return False
            if mode == "guard":
                for k, (d, acts, canon) in enumerate(work):      # code first: costs no model call
                    if not isinstance(lead[k], dict) or lead[k].get("d") != pg_digest(d, canon, reg) or \
                            lead[k].get("f") != pg_facts(d, canon, reg) or lead[k].get("x") != pg_decide(as_rec(lead[k])):
                        return False
            mine = leader_fn()
            if mode == "raw":
                return all(a.get("v") == b.get("v") and a.get("v") != "MODEL_ERROR" for a, b in zip(lead, mine))
            return all(pg_agree(as_rec(a), as_rec(b)) for a, b in zip(lead, mine))

        return gl.vm.run_nondet_unsafe(leader_fn, validator_fn)

    @gl.public.view
    def decode(self, actions_json: str) -> dict:
        """Free and deterministic: the decoded actions, the text the model is shown, and the code checks
        (against an empty description)."""
        reg = self._reg()
        canon = self._canon(actions_json)
        return {"actions": json.loads(json.dumps(canon, default=str)), "rendered": pg_render(canon, reg),
                "selectors": [a["selector"] for a in canon]}

    @gl.public.view
    def facts(self, description: str, actions_json: str) -> dict:
        """Free and deterministic: the code checks and the digest validators will agree on."""
        d = _desc(description)
        reg = self._reg()
        canon = self._canon(actions_json)
        return {"facts": pg_facts(d, canon, reg), "digest": pg_digest(d, canon, reg)}

    @gl.public.view
    def get(self, result_id: int) -> dict:
        k = u256(int(result_id))
        if k not in self.results:
            _fail("no such result")
        return json.loads(self.results[k])

    @gl.public.view
    def info(self) -> dict:
        return {"contract": "ProposalGuard", "proposalguard": PG_VERSION, "glshield": GLS_VERSION,
                "results": int(self.next_id), "registry_entries": len(json.loads(self.registry_json)),
                "signatures": len(json.loads(self.signatures_json))}
