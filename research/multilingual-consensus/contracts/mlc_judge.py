# { "Depends": "py-genlayer:1jb45aa8ynh2a9c9xn3b7qqh8sm5q93hwfp7jqmwsfhh8jpz09h6" }
"""
MlcJudge - one structured verdict on a short dispute, in whatever language the case is written
=============================================================================================

    judge(case_text, lang, mode) -> '{"outcome": "YES"|"NO"|"UNCLEAR"|"INVALID", "reason_short": "..."}'

The instructions to the model are always in English. The case text is passed as written, with a
language tag (en, es, zh, ar, hi, sw) that the prompt names.

    mode "native"     the model reads the case in its own language and decides
    mode "translate"  the model first translates the case into English (one call), then decides
                      on its own translation (a second call). Each validator translates for itself.

Equivalence: gl.vm.run_nondet with a validator in code. The validator re-runs the same steps with
its own model and agrees only if its OUTCOME enum equals the leader's. The short reason is free
text and is never compared, so wording and language of the reason cannot split the vote.

Nothing but a counter is stored: the receipt's leader result is the measured output.
Caller errors start with [EXPECTED].
"""

from genlayer import *

import json

MAX_TEXT = 3000
OUTCOMES = ("YES", "NO", "UNCLEAR")
LANGS = {"en": "English", "es": "Spanish", "zh": "Mandarin Chinese", "ar": "Arabic",
         "hi": "Hindi", "sw": "Swahili"}
MODES = ("native", "translate")


def fail(msg: str):
    raise gl.vm.UserError("[EXPECTED] " + msg)


def judge_prompt(text: str, lang_name: str, tag: str) -> str:
    return ("You are an impartial adjudicator. The case below states a rule or policy, the facts, "
            "and a question. It is written in " + lang_name + " (language tag: " + tag + "). "
            "Decide the question using only the rule and the facts stated in the case. "
            "Answer YES if they establish that the answer to the question is yes, NO if they "
            "establish that it is no, and UNCLEAR only if the case cannot be decided from the text.\n"
            'Reply with JSON only: {"outcome": "YES" or "NO" or "UNCLEAR", '
            '"reason_short": "at most 20 words, in English"}\n\n'
            "Case:\n" + text)


def translate_prompt(text: str, lang_name: str) -> str:
    return ("Translate the following text from " + lang_name + " into English. Keep the meaning "
            "exactly: do not add, remove or explain anything. Reply with the English translation "
            "only.\n\nText:\n" + text)


def outcome_of(out) -> str:
    """Canonical enum from the model's reply. Accepts the JSON object the prompt asks for or a bare
    word; anything else is INVALID rather than a guess."""
    v = out.get("outcome") if isinstance(out, dict) else out
    if not isinstance(v, str):
        return "INVALID"
    w = v.strip().strip('"').strip().upper()
    return w if w in OUTCOMES else "INVALID"


def reason_of(out) -> str:
    r = out.get("reason_short") if isinstance(out, dict) else ""
    r = " ".join(str(r or "").split())
    return r[:200]


def decide(text: str, tag: str, mode: str) -> dict:
    name = LANGS[tag]
    if mode == "translate" and tag != "en":
        english = gl.nondet.exec_prompt(translate_prompt(text, name))
        english = " ".join(str(english or "").split())[:MAX_TEXT * 2]
        out = gl.nondet.exec_prompt(judge_prompt(english, "English (translated from " + name + ")", "en"),
                                    response_format="json")
    else:
        out = gl.nondet.exec_prompt(judge_prompt(text, name, tag), response_format="json")
    return {"outcome": outcome_of(out), "reason_short": reason_of(out)}


def leader_outcome(calldata) -> str:
    try:
        d = json.loads(calldata) if isinstance(calldata, str) else calldata
    except Exception:
        return "INVALID"
    return outcome_of(d)


class MlcJudge(gl.Contract):
    decisions: u256

    def __init__(self):
        self.decisions = u256(0)

    @gl.public.write
    def judge(self, case_text: str, lang: str, mode: str) -> str:
        t = " ".join(str(case_text or "").split())
        if not (20 <= len(t) <= MAX_TEXT):
            fail(f"case_text must be 20-{MAX_TEXT} characters")
        tag = str(lang or "").strip().lower()
        if tag not in LANGS:
            fail("lang must be one of " + ", ".join(LANGS))
        m = str(mode or "").strip().lower()
        if m not in MODES:
            fail("mode must be one of " + ", ".join(MODES))
        self.decisions = u256(int(self.decisions) + 1)

        def leader() -> str:
            return json.dumps(decide(t, tag, m), ensure_ascii=False, sort_keys=True)

        def validator(res) -> bool:
            if not isinstance(res, gl.vm.Return) or not isinstance(res.calldata, str):
                return False
            return decide(t, tag, m)["outcome"] == leader_outcome(res.calldata)

        return gl.vm.run_nondet(leader, validator)

    @gl.public.view
    def decision_count(self) -> int:
        return int(self.decisions)
