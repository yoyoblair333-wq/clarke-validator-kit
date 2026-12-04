"""Rebuild, character for character, every prompt an LLM saw in the equivalence benchmark.

Sources (both read from files, not retyped where avoidable):
  * the task prompts and principle strings of ../equivalence-benchmark/contracts/eq_bench.py
    (copied below; tests/test_prompts.py checks each string still occurs in that file)
  * GenVM v0.2.16's equivalence templates, pinned in data/genvm_templates.json
  * the benchmark's input texts, imported from ../equivalence-benchmark/scripts/corpus.py
"""
from __future__ import annotations

import importlib.util
import json
from functools import lru_cache
from pathlib import Path

HERE = Path(__file__).resolve().parent.parent
EQ = HERE.parent / "equivalence-benchmark"
LABELS = ("billing", "technical", "account", "shipping", "other")
SUMMARY_WORDS = 40

# The leader's raw web read for the price task. ASSUMED shape: Coinbase's documented v2 spot
# response; studionet receipts do not keep the body. Only its length matters here (about 25 tokens).
PRICE_BODY_TEMPLATE = '{"data":{"amount":"%s","base":"BTC","currency":"USD"}}'

# ---- principle / task / criteria strings, verbatim from eq_bench.py ----------------------------
COMPARATIVE_PRINCIPLE = {
    "price": "The two numbers are BTC prices in US cents. They are equivalent if they differ by at most 0.5% of the larger one.",
    "classify": "Both answers name the same category.",
    "summarize": "Both summaries state the same main facts and neither adds a fact the other contradicts. Wording, order and length may differ.",
    "extract": "Both answers give the same number of days. The quoted sentence may differ.",
}
NONCOMP = {
    "price": ("The input is a JSON price quote. Reply with the BTC price in US dollars as a plain number with two decimals and nothing else.",
              "The output is a single number. It must be within 0.5% of the amount in the input (the input is a later quote, so small differences are expected)."),
    "classify": ("Classify the customer message into exactly one category: " + ", ".join(LABELS) + ". Reply with the category word only.",
                 "The output is exactly one of: " + ", ".join(LABELS) + ", and it is a reasonable category for the message."),
    "summarize": (f"Summarise the input in at most {SUMMARY_WORDS} words using only facts it states.",
                  f"The summary is at most {SUMMARY_WORDS + 10} words, is accurate, covers the main point, and adds no fact absent from the input."),
    "extract": ("Find the notice period in days required to terminate, and copy the sentence that states it exactly. Reply as: <days> | <exact sentence>",
                "The day count is correct for the input, and the sentence after | appears verbatim in the input and states that notice period."),
}


def classify_prompt(text: str) -> str:
    return ("Classify the customer message below into exactly one category: "
            + ", ".join(LABELS) + ".\n"
            'Reply as JSON: {"label": "<category>"}.\n\nMessage:\n' + text)


def summary_prompt(text: str) -> str:
    return (f"Summarise the passage below in at most {SUMMARY_WORDS} words. Use only facts stated in "
            "it. Reply with the summary text only.\n\nPassage:\n" + text)


def extract_prompt(text: str) -> str:
    return ("From the contract text below, find the notice period (in days) a party must give to "
            "terminate. Copy the one sentence that states it, exactly as written.\n"
            'Reply as JSON: {"days": <integer>, "quote": "<exact sentence>"}.\n\nText:\n' + text)


TASK_PROMPT = {"classify": classify_prompt, "summarize": summary_prompt, "extract": extract_prompt}
TASK_IS_JSON = {"classify": True, "summarize": False, "extract": True}


@lru_cache(maxsize=1)
def templates() -> dict:
    return json.loads((HERE / "data" / "genvm_templates.json").read_text())


@lru_cache(maxsize=1)
def corpus():
    spec = importlib.util.spec_from_file_location("eq_corpus", EQ / "scripts" / "corpus.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    out = {}
    for group in (mod.CLASSIFY, mod.SUMMARY, mod.EXTRACT):
        for it in group:
            out[it["id"]] = " ".join(it["text"].split())  # the contract's need_text() normalisation
    return out


def fill(template_name: str, **kw) -> str:
    """System + user text of a GenVM template, as one string (both are billed as input)."""
    t = templates()["templates"][template_name]
    user = t["user"]
    for k, v in kw.items():
        user = user.replace("#{" + k + "}", str(v))
    return t["system"] + "\n" + user


def with_json_system(prompt: str) -> str:
    return templates()["json_system_message"] + "\n" + prompt
