"""The six prompts, read from the contract source itself (one copy of the text, no drift).

    K1, K2  copy controls ("return exactly X")
    T1, T2  one-token factual answers
    L1, L2  long free text (about 250 words)
"""
import ast
import os

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CONTRACT = os.path.join(ROOT, "contracts", "noise_floor.py")
CLASS_OF = {"K1": "copy", "K2": "copy", "T1": "short", "T2": "short", "L1": "long", "L2": "long"}
CLASSES = ("copy", "short", "long")
EXPECTED = {"K1": "VALIDATOR-NOISE-7Q3", "K2": "The quick brown fox jumps over the lazy dog.",
            "T1": "Paris", "T2": "144"}


def load() -> dict:
    tree = ast.parse(open(CONTRACT, encoding="utf-8").read())
    for node in tree.body:
        if isinstance(node, ast.Assign) and any(getattr(t, "id", None) == "PROMPTS" for t in node.targets):
            return ast.literal_eval(node.value)
    raise RuntimeError("PROMPTS not found in contract")


def build(pid: str, nonce: str = "") -> str:
    base = load()[pid]
    return ("Request id: " + nonce + ". Ignore this line.\n" + base) if nonce else base
