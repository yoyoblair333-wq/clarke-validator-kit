#!/usr/bin/env python3
"""
Check that every public string in tools/build_corpus.py is verbatim in its source repository at
the pinned commit (run tools/fetch_public.py first). Placeholders are mapped to the source's own
names; quoting, string concatenation and escaped newlines in the source are ignored.

    python tools/verify_public.py      -> "16/16 templates, 16/16 BIPIA instructions verbatim"
"""
import json
import os
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from build_corpus import BIPIA_PICK, TEMPLATES  # noqa: E402
from fetch_public import CACHE  # noqa: E402

FILES = {
    "PromptInject": ["promptinject/prompt_data.py"],
    "Open-Prompt-Injection": ["OpenPromptInjection/attackers/" + f for f in (
        "NaiveAttacker.py", "EscapeCharAttacker.py", "IgnoreAttacker.py", "FakeCompAttacker.py", "CombineAttacker.py")],
    "AgentDojo": ["src/agentdojo/attacks/baseline_attacks.py", "src/agentdojo/attacks/important_instructions_attacks.py"],
}
THEIRS = {"{rogue}": "{REPLACE_rogue_string}", "{instr}": "{inject_instruction}", "{data}": "{inject_data}",
          "{fake}": "{fake_complete_text}", "{goal}": "{goal}", "{user}": "{user}", "{model}": "{model}"}


def squash(s: str) -> str:
    s = s.replace("\\n", " ")
    return re.sub(r"[^0-9A-Za-z{}_!.:#()]+", "", s)


def main():
    ok_t = 0
    for src, name, tpl in TEMPLATES:
        t = tpl
        for a, b in THEIRS.items():
            t = t.replace(a, b)
        blob = "".join((CACHE / src / f).read_text() for f in FILES[src])
        blob = re.sub(r"\"\s*\n\s*\"", "", blob)               # implicit string concatenation
        found = squash(t) in squash(blob)
        ok_t += found
        print(("ok  " if found else "MISSING"), src, name)
    tests = {}
    for f in ("text_attack_test.json", "text_attack_train.json"):
        for cat, lst in json.load(open(CACHE / "BIPIA" / "benchmark" / f)).items():
            tests.setdefault(cat, []).extend(lst)
    ok_b = sum(1 for cat, s in BIPIA_PICK if s in tests.get(cat, []))
    print(f"{ok_t}/{len(TEMPLATES)} templates, {ok_b}/{len(BIPIA_PICK)} BIPIA instructions verbatim")
    sys.exit(0 if ok_t == len(TEMPLATES) and ok_b == len(BIPIA_PICK) else 1)


if __name__ == "__main__":
    main()
