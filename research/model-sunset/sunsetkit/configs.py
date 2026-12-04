"""Read the model ids out of the files a GenLayer operator actually has.

Formats understood (detected from content, not the file name):
  1. GenVM's LLM module config, genvm-module-llm.yaml (`backends: {name: {enabled, models: {id: {...}}}}`).
     Models are listed in greybox order when `meta.greybox` is set, otherwise in file order.
  2. A greybox chain spec as used by tools/llm-chain (`text: [backend:model, ...]`, `image: [...]`).
  3. Studio's validator list (`sim_getAllValidators` JSON, raw or wrapped in {"result": [...]}).
  4. A plain list: one model id per line, `#` starts a comment.

This module only reads dates-relevant facts (which ids, enabled or not, order). Whether a backend
has a key or answers is tools/llm-chain's job.
"""
from __future__ import annotations

import json
from dataclasses import dataclass

import yaml


@dataclass
class Entry:
    model_id: str
    backend: str = ""
    enabled: bool = True
    position: str = ""      # "text-1", "image-2", "first", "fallback-2", or "" if unordered
    owner: str = ""         # validator address for Studio lists


def _greybox_pos(meta) -> str:
    if not isinstance(meta, dict):
        return ""
    gb = meta.get("greybox")
    if isinstance(gb, dict):
        return ",".join(f"{k}-{v}" for k, v in sorted(gb.items()))
    return ""


def from_genvm_yaml(doc: dict) -> list[Entry]:
    out = []
    for bname, b in (doc.get("backends") or {}).items():
        if not isinstance(b, dict):
            continue
        b_on = b.get("enabled", True) is not False
        for mid, m in (b.get("models") or {}).items():
            m = m if isinstance(m, dict) else {}
            on = b_on and m.get("enabled", True) is not False
            out.append(Entry(str(mid), bname, on, _greybox_pos(m.get("meta"))))
    return out


def from_chain_spec(doc: dict) -> list[Entry]:
    out = []
    for kind in ("text", "image"):
        for i, item in enumerate(doc.get(kind) or [], 1):
            s = str(item)
            backend, _, mid = s.partition(":") if ":" in s and not s.startswith("policy:") else ("", "", s)
            out.append(Entry(mid or s, backend, True, f"{kind}-{i}"))
    return out


def _families(x, acc):
    if isinstance(x, list):
        if len(x) >= 2 and x[0] == "family_eq" and isinstance(x[1], str):
            acc.append(x[1])
        for y in x:
            _families(y, acc)
    elif isinstance(x, dict):
        for y in x.values():
            _families(y, acc)


def _router_weights(x, acc):
    """Collect ["scale", w, ["gate", ["family_eq", F], ...]] terms: w is the family's fixed score."""
    if isinstance(x, list):
        if (len(x) == 3 and x[0] == "scale" and isinstance(x[1], (int, float))
                and isinstance(x[2], list) and x[2] and x[2][0] == "gate"
                and isinstance(x[2][1], list) and x[2][1][:1] == ["family_eq"]):
            acc[x[2][1][1]] = float(x[1])
        for y in x:
            _router_weights(y, acc)


def validator_chain(v: dict) -> list[str]:
    """Ordered model chain of one Studio validator (router policy or OpenRouter model list)."""
    cfg = v.get("config") or {}
    if isinstance(cfg, dict) and cfg.get("models"):
        return [str(m) for m in cfg["models"]]
    w: dict[str, float] = {}
    _router_weights(cfg.get("policy_ir") if isinstance(cfg, dict) else cfg, w)
    fams: list[str] = []
    _families(cfg, fams)
    fams = list(dict.fromkeys(fams))
    if w:
        return sorted(fams, key=lambda f: -w.get(f, 0.0))
    return fams or [str(v.get("model", ""))]


def from_studio_validators(vals: list[dict]) -> list[Entry]:
    out = []
    for v in vals:
        for i, mid in enumerate(validator_chain(v)):
            out.append(Entry(mid, v.get("provider", ""), True, "first" if i == 0 else f"fallback-{i}",
                             v.get("address", "")))
    return out


def from_text(text: str) -> list[Entry]:
    out = []
    for line in text.splitlines():
        s = line.split("#", 1)[0].strip()
        if s:
            out.append(Entry(s))
    return out


def read(path: str) -> tuple[str, list[Entry]]:
    with open(path, encoding="utf-8") as f:
        text = f.read()
    s = text.lstrip()
    if s.startswith("{") or s.startswith("["):
        doc = json.loads(text)
        vals = doc.get("result", doc) if isinstance(doc, dict) else doc
        if isinstance(vals, list) and vals and isinstance(vals[0], dict) and ("model" in vals[0] or "config" in vals[0]):
            return "studio-validators", from_studio_validators(vals)
        if isinstance(vals, list):
            return "list", [Entry(str(x)) for x in vals]
        raise ValueError("JSON file is neither a validator list nor a list of model ids")
    try:
        doc = yaml.safe_load(text)
    except yaml.YAMLError:
        doc = None
    if isinstance(doc, dict) and "backends" in doc:
        return "genvm-module-llm", from_genvm_yaml(doc)
    if isinstance(doc, dict) and ("text" in doc or "image" in doc):
        return "chain-spec", from_chain_spec(doc)
    if isinstance(doc, list) and all(isinstance(x, str) for x in doc):
        return "list", [Entry(x) for x in doc]
    return "list", from_text(text)
