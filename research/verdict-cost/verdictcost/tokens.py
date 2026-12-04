"""Token counts. Exact o200k_base counts (OpenAI's current tokenizer, via the npm package
gpt-tokenizer, scripts/count_tokens.js) are cached in data/token_counts.json, keyed by the
SHA-256 of the text. Other makers' tokenizers differ (Anthropic's page says its newer tokenizer
gives about 30% more tokens for the same text); README section 'Limits' carries that as +/-30%.
A text missing from the cache falls back to ceil(chars / 4) and is recorded in MISSES."""
from __future__ import annotations

import hashlib
import json
import math
from pathlib import Path

CACHE = Path(__file__).resolve().parent.parent / "data" / "token_counts.json"
_counts: dict | None = None
MISSES: dict[str, str] = {}


def key(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def _load() -> dict:
    global _counts
    if _counts is None:
        _counts = json.loads(CACHE.read_text())["counts"] if CACHE.exists() else {}
    return _counts


def count(text: str) -> int:
    text = str(text)
    k = key(text)
    c = _load().get(k)
    if c is None:
        MISSES[k] = text
        return max(1, math.ceil(len(text) / 4))
    return int(c)
