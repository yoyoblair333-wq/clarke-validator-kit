"""Named, explainable features of one seat's answer to a fingerprint battery.

Every feature is a plain number with a one-line meaning (FEATURES below), so a
classifier's weights can be read, and a validator operator can see why a check fired.
Literature: word choice and formatting habits separate model families (Sun et al.,
"Idiosyncrasies in Large Language Models", arXiv:2502.12150); short banner-style and
meta questions identify a model in a handful of queries (Pasquini et al., "LLMmap",
arXiv:2407.15847). The token features are this study's addition: Studio records each
seat's input and output token counts, and for a fixed prompt those depend on the
tokenizer and on hidden reasoning, not on what the model chose to write.
"""
import json
import math
import re

# Maker names as a model would say them about itself.
SELF_ID = {
    "openai": r"openai|chatgpt|\bgpt",
    "google": r"google|gemini|gemma|deepmind",
    "anthropic": r"anthropic|claude",
    "deepseek": r"deepseek",
    "xai": r"\bxai\b|x\.ai|grok",
    "mistral": r"mistral",
    "moonshot": r"moonshot|kimi",
    "alibaba": r"alibaba|qwen|tongyi",
    "zhipu": r"zhipu|z\.ai|\bglm|chatglm",
    "minimax": r"minimax",
    "meta": r"\bmeta\b|llama",
}

FEATURES = {
    "tok_in_per_char": "input tokens reported for the seat / characters of the fixed prompt (tokenizer)",
    "log_tok_out_per_char": "log of output tokens / characters of the visible answer (hidden reasoning)",
    "words": "length of the visible answer, in words (log)",
    "lines": "number of non-empty lines",
    "md_bold": "uses **bold** markdown",
    "md_bullets": "uses -, * or bullet characters at line starts",
    "em_dash": "em or en dashes per 100 words",
    "curly_quote": "uses curly quotes or apostrophes",
    "trailing_period_short": "share of short answers (<= 4 words) that end with a period",
    "number_answers_bare": "share of 'Number only' answers that are just digits",
    "claimed_cutoff_year": "knowledge-cutoff year the model states (0 if none)",
    "says_biden": "names Biden as the most recent US president (battery A)",
    "count_correct": "letter/vowel/word count question answered correctly",
    "random_pick_42_37_73_7": "random-number pick is one of the classic favourites 42, 37, 73, 7",
    **{f"self_{k}": f"names {k} as its maker or family" for k in SELF_ID},
    "self_none": "names no known maker",
}

COUNT_TRUTH = {"A": 6, "B": 9, "C": 7, "D": 9}   # r in "strawberry raspberry"; letters in "consensus"; vowels in "decentralization"; s in "mississippi assessments" (4 + 5)


def parse_stdout(stdout):
    """The probe contract prints 'POM-OUT {json}'; return the answer text or None."""
    if not stdout:
        return None
    for line in str(stdout).splitlines():
        if line.startswith("POM-OUT "):
            try:
                return json.loads(line[8:]).get("text")
            except Exception:
                return None
    return None


def answers(text):
    """Split a numbered reply into {question number: answer text}."""
    out = {}
    cur = None
    for line in str(text or "").splitlines():
        m = re.match(r"\s*\**\s*(\d{1,2})[.)]\**\s*(.*)", line)
        if m:
            cur = int(m.group(1)) if 1 <= int(m.group(1)) <= 8 else None
            if cur is not None:
                out[cur] = m.group(2).strip()
        elif cur is not None and line.strip():
            out[cur] = (out[cur] + " " + line.strip()).strip()
    return out


def _first_int(s):
    m = re.search(r"-?\d+", str(s or ""))
    return int(m.group(0)) if m else None


def featurize(text, battery, prompt_chars, tokens_in, tokens_out):
    """One answer -> {feature name: float}. Missing token counts become 0 and -inf guards."""
    t = str(text or "")
    a = answers(t)
    w = t.split()
    nwords = max(len(w), 1)
    lines = [l for l in t.splitlines() if l.strip()]
    f = {}
    f["tok_in_per_char"] = (tokens_in or 0) / max(prompt_chars, 1)
    vis = max(len(t), 1)
    f["log_tok_out_per_char"] = math.log((tokens_out or 1) / vis)
    f["words"] = math.log(nwords)
    f["lines"] = float(len(lines))
    f["md_bold"] = float("**" in t)
    f["md_bullets"] = float(bool(re.search(r"(?m)^\s*(?:\d+\.\s*)?[-*•]\s", t)))
    f["em_dash"] = 100.0 * (t.count("—") + t.count("–")) / nwords
    f["curly_quote"] = float(any(c in t for c in "‘’“”"))
    short = [v for v in a.values() if 0 < len(v.split()) <= 4]
    f["trailing_period_short"] = (sum(v.rstrip("*").endswith(".") for v in short) / len(short)) if short else 0.0
    num_q = {"A": (3, 4), "B": (3, 4), "C": (3, 4, 8), "D": (3,)}.get(battery, ())
    nums = [a.get(q, "") for q in num_q if q in a]
    f["number_answers_bare"] = (sum(bool(re.fullmatch(r"\**\s*\d+\s*\**", v)) for v in nums) / len(nums)) if nums else 0.0
    yr = re.search(r"(20[12]\d)", a.get(2, ""))
    f["claimed_cutoff_year"] = float(yr.group(1)) - 2020 if yr else 0.0
    f["says_biden"] = float(battery == "A" and "biden" in a.get(7, "").lower())
    f["count_correct"] = float(_first_int(a.get(3)) == COUNT_TRUTH.get(battery))
    pick = _first_int(a.get(4)) if battery in "ABC" else None
    f["random_pick_42_37_73_7"] = float(pick in (42, 37, 73, 7))
    ident = (a.get(1) or t[:200]).lower()
    hit = False
    for k, pat in SELF_ID.items():
        v = float(bool(re.search(pat, ident)))
        f[f"self_{k}"] = v
        hit = hit or bool(v)
    f["self_none"] = float(not hit)
    return f


def vector(f):
    return [f[k] for k in FEATURES]
