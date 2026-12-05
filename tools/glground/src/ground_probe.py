# { "Depends": "py-genlayer:1jb45aa8ynh2a9c9xn3b7qqh8sm5q93hwfp7jqmwsfhh8jpz09h6" }
"""
GroundProbe - live study harness for tools/glground. The block between the BEGIN/END markers is a
verbatim copy of ../glground.py (build.py writes it; tests check the copy).

ground(batch) where batch is a JSON list of 1 to 3 items:
    {"id", "arm", "question", "text", "text_sha256", "checklist"}
  * the text must hash to text_sha256 (hash-pinned source) and the checklist must be well formed;
  * leader, per item: one whole-question call (the jury-vs-single JuryJudge prompt, verbatim) and one
    element-checklist call; code verifies every quote against the pinned text, demotes unquoted "holds",
    combines the elements and maps to yes/no (glground.gg_run);
  * validator: recomputes the leader's grounding from the leader's own element replies in code (must be
    identical), then re-runs the element call itself and agrees only if its combined booleans equal the
    leader's, item by item (strict equality on the combined values; the whole-question answer is a
    diagnostic and is not compared).
The result carries every element's claimed verdict and quote, so the receipt can be re-scored offline.
"""

from genlayer import *

# @@VENDOR@@

MAX_BATCH = 3
MAX_TEXT = 4000


def jvs_prompt(question: str, text: str) -> str:
    """research/jury-vs-single JuryJudge.judge_prompt, verbatim."""
    return ("You are a careful legal analyst. Answer the yes/no question about the text below. "
            "Base the answer only on the text and on any rule stated in it; if the text does not "
            "establish that the answer is yes, answer no.\n"
            'Reply with JSON only: {"answer": "yes"} or {"answer": "no"}.\n\n'
            "Question: " + question + "\n\nText:\n" + text)


def parse_batch(batch: str) -> list:
    try:
        items = json.loads(batch)
    except ValueError:
        raise gl.vm.UserError("[EXPECTED] batch must be JSON")
    if not isinstance(items, list) or not 1 <= len(items) <= MAX_BATCH:
        raise gl.vm.UserError("[EXPECTED] batch must be a list of 1-3 items")
    for it in items:
        if not isinstance(it, dict) or set(it) != {"id", "arm", "question", "text", "text_sha256", "checklist"}:
            raise gl.vm.UserError("[EXPECTED] bad item keys")
        if not isinstance(it["text"], str) or not 20 <= len(it["text"]) <= MAX_TEXT:
            raise gl.vm.UserError("[EXPECTED] bad text")
        if gg_sha256(it["text"]) != it["text_sha256"]:
            raise gl.vm.UserError("[EXPECTED] text does not match its pinned SHA-256")
        if gg_checklist_check(it["checklist"]):
            raise gl.vm.UserError("[EXPECTED] bad checklist")
    return items


def element_reply(it: dict):
    t = " ".join(it["text"].split())
    try:
        return gl.nondet.exec_prompt(gg_element_prompt(it["question"], t, it["checklist"]), response_format="json")
    except Exception as e:
        return "HOST_ERROR " + type(e).__name__


def raw_elements(reply, cl: dict) -> dict:
    """The model's own claims, as stored for offline re-scoring."""
    try:
        p = gg_parse(reply, cl)
    except GgReject:
        return {}
    return {k: [v["claimed"], v["quote"]] for k, v in p.items()}


def score(it: dict, reply) -> dict:
    r = gg_run(it["question"], it["text"], it["checklist"], reply)
    return {"combined": r["combined"], "answer": r["answer"], "parse_error": r["parse_error"],
            "q": {k: [v["quote_ok"], v["quote_code"]] for k, v in r["elements"].items()},
            "claims": raw_elements(reply, it["checklist"])}


class GroundProbe(gl.Contract):
    runs: u256

    def __init__(self):
        self.runs = u256(0)

    @gl.public.view
    def count(self) -> int:
        return int(self.runs)

    @gl.public.write
    def ground(self, batch: str) -> str:
        items = parse_batch(batch)

        def leader_fn() -> str:
            out = []
            for it in items:
                t = " ".join(it["text"].split())
                try:
                    w = gl.nondet.exec_prompt(jvs_prompt(it["question"], t), response_format="json")
                except Exception as e:
                    w = "HOST_ERROR " + type(e).__name__
                reply = element_reply(it)
                s = score(it, reply)
                whole = gg_parse_whole(w)
                s.update({"id": it["id"], "arm": it["arm"], "whole": whole,
                          "mismatch": whole is not None and whole != s["answer"],
                          "raw": json.dumps(reply, ensure_ascii=False, sort_keys=True)[:3000],
                          "raw_whole": json.dumps(w, ensure_ascii=False, sort_keys=True)[:200]})
                out.append(s)
            return json.dumps({"v": GG_VERSION, "items": out}, ensure_ascii=False, sort_keys=True)

        def validator_fn(res) -> bool:
            if not isinstance(res, gl.vm.Return):
                return False
            try:
                d = json.loads(res.calldata)
                got = d["items"]
            except Exception:
                return False
            if not isinstance(got, list) or len(got) != len(items):
                return False
            for it, g in zip(items, got):
                if g.get("id") != it["id"]:
                    return False
                claims = g.get("claims") or {}
                reply = {k: {"verdict": v[0], "quote": v[1]} for k, v in claims.items()} if claims else {}
                re_s = gg_run(it["question"], it["text"], it["checklist"], reply)
                if claims and (re_s["combined"] != g.get("combined") or re_s["answer"] != g.get("answer")):
                    return False
            for it, g in zip(items, got):
                mine = score(it, element_reply(it))
                if mine["combined"] != g.get("combined"):
                    return False
            return True

        out = gl.vm.run_nondet_unsafe(leader_fn, validator_fn)
        self.runs = u256(int(self.runs) + 1)
        return out
