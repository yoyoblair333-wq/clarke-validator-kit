"""Validator fallback chains: each validator is an ordered list of Candidates.

A Candidate is one model reached through one gateway. A validator answers
with the first candidate on its chain that is not affected by an outage.
Every attribute that can fail together is a field, so an outage can be
specified by any of them (gateway, maker or model family).

Two sources of chains:
  * studionet's live validator list (sim_getAllValidators), parsed from the
    router policies and OpenRouter model lists it returns;
  * the LLM configs a default GenLayer operator gets, transcribed from the
    files listed in SOURCES (see the README for what each claim rests on).
"""
from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path

# Model family -> maker. ASSUMPTION: inferred from the model name only.
# Open-weight families are marked so a "maker API outage" can leave them up
# (they are usually served by third-party hosts); see README, Limits.
MAKERS = {
    "gpt-6.1-sol": ("OpenAI", False),
    "gpt-oss-120b": ("OpenAI", True),
    "gemini-3.5-flash-lite": ("Google", False),
    "gemma-4-31b-it": ("Google", True),
    "gemma-4-26b-a4b-it": ("Google", True),
    "claude-sonnet-5.5": ("Anthropic", False),
    "deepseek-v4.1-flash-1017": ("DeepSeek", True),
    "grok-4.3": ("xAI", False),
    "mistral-large-2512": ("Mistral", True),
    "kimi-k2.7-code": ("Moonshot", True),
    "qwen3.8-27b": ("Alibaba", True),
    "glm-5.3": ("Zhipu", True),
    "minimax-m3": ("MiniMax", True),
    "minimax-m3.1-flash": ("MiniMax", True),
    # default-config models
    "llama-3.3-70b-instruct": ("Meta", True),
    "gemini-2.5-flash": ("Google", False),
    "claude-haiku-4-5": ("Anthropic", False),
    "claude-haiku-4-5-20251001": ("Anthropic", False),
    "grok-3": ("xAI", False),
    "deepseek-v3.2": ("DeepSeek", True),
    "qwen3-235b": ("Alibaba", True),
    "kimi-k2": ("Moonshot", True),
    "glm-5": ("Zhipu", True),
}


@dataclass(frozen=True)
class Candidate:
    family: str
    gateway: str  # the HTTP endpoint the node calls

    @property
    def maker(self) -> str:
        return MAKERS.get(self.family, ("unknown", False))[0]

    @property
    def open_weight(self) -> bool:
        return MAKERS.get(self.family, ("unknown", False))[1]


def family_of(label: str) -> str:
    """'openai/gpt-6.1-sol' -> 'gpt-6.1-sol'; 'policy:prd-glm-5.3' -> 'glm-5.3'."""
    s = label.split("/", 1)[1] if "/" in label else label
    for prefix in ("policy:prd-", "policy:dev-"):
        if s.startswith(prefix):
            s = s[len(prefix):]
    return s


def _policy_order(policy_ir) -> list[str]:
    """Families of a router policy, highest score weight first.

    The policies seen gate each family with a fixed weight (100, 10, 1) and add
    small price/latency/success terms of at most 1 in total, so the gate weight
    fixes the order; 'next_candidate' then moves down it on failure."""
    weights: dict[str, float] = {}

    def walk(o):
        if isinstance(o, list):
            if (len(o) == 3 and o[0] == "scale" and isinstance(o[2], list) and o[2][:1] == ["gate"]
                    and isinstance(o[2][1], list) and o[2][1][:1] == ["family_eq"]):
                weights[o[2][1][1]] = float(o[1])
            for x in o:
                walk(x)

    walk(policy_ir)
    return [f for f, _ in sorted(weights.items(), key=lambda kv: -kv[1])]


def studionet_chains(raw: dict | list) -> dict[str, dict]:
    """Parse sim_getAllValidators output into {address: {label, gateway, chain}}."""
    rows = raw["result"] if isinstance(raw, dict) else raw
    out = {}
    for v in rows:
        gw_url = (v.get("plugin_config") or {}).get("api_url", "")
        gateway = "openrouter" if "openrouter.ai" in gw_url else ("llm-router" if "router.ygr.ai" in gw_url else gw_url)
        cfg = v.get("config") or {}
        if "policy_ir" in cfg:
            fams = _policy_order(cfg["policy_ir"])
        else:
            fams = [family_of(m) for m in cfg.get("models", [])] or [family_of(v["model"])]
        out[v["address"]] = {"label": v["model"], "gateway": gateway,
                             "chain": [Candidate(f, gateway) for f in fams],
                             "timeout_ms": cfg.get("timeout_ms")}
    return out


# ---------------------------------------------------------------------------
# Operator defaults. Each entry: chain per prompt kind, plus where it comes from.
# "bool" is the format of the equivalence-judge templates (EqComparative,
# EqNonComparativeValidator) in lib-llm.lua; "text" is a plain prompt.
# ---------------------------------------------------------------------------

PINNED_RC7 = Path(__file__).resolve().parent.parent / "data" / "genvm_rc7_llm_backends.json"


def default_rc7_chain(keys: set[str], kind: str = "bool", pinned: Path = PINNED_RC7) -> list[Candidate]:
    """genvm-llm-default.lua over the release genvm-module-llm.yaml of GenVM v0.3.0-rc7,
    read from the pinned copy in data/ (scripts/pin_defaults.py).

    Rules, from the Lua and Rust sources (README, section 2):
      * a backend with enabled: false is skipped; one whose key variable is
        empty is dropped at start (llm/mod.rs);
      * order is meta.priority descending (absent = 0), ties by backend name
        descending (Lua `a > b`), so heurist > google > anthropic > xai;
      * bool/json prompts (the equivalence-judge templates) only use models
        with supports_json, which drops anthropic's claude-haiku-4-5;
      * the first model of each backend is used; any error moves to the next."""
    cfg = json.loads(Path(pinned).read_text())["backends"]
    rows = []
    for name, b in cfg.items():
        if not b["enabled"] or b["key_env"] not in keys:
            continue
        models = [m for m, f in b["models"].items() if kind == "text" or f["supports_json"]]
        if models:
            rows.append((name, b["priority"], family_of(models[0])))
    rows.sort(key=lambda r: r[0], reverse=True)   # ties: name descending (Lua: a > b)
    rows.sort(key=lambda r: -r[1])                 # stable: priority descending
    return [Candidate(fam, name) for name, _, fam in rows]


def greybox_release_text_chain(keys: set[str]) -> list[Candidate]:
    """Default greybox text chain as documented in the node docs
    (greybox-setup-guide.md, genlayer-docs 264e880c). The YAML itself
    (genvm-modules-llm-release.yaml) ships only in the node tarball and was not
    read here. OpenRouter carries the first five; heurist and io.net carry
    llama-3.3. The Unhardcoded route is left out (only with its own key)."""
    chain = []
    if "OPENROUTERKEY" in keys:
        chain += [Candidate(f, "openrouter") for f in
                  ("deepseek-v3.2", "qwen3-235b", "claude-haiku-4-5", "kimi-k2", "glm-5")]
    if "HEURISTKEY" in keys:
        chain.append(Candidate("llama-3.3-70b-instruct", "heurist"))
    if "IOINTELLIGENCEKEY" in keys:
        chain.append(Candidate("llama-3.3-70b-instruct", "ionet"))
    return chain


def load_studionet(path: Path) -> dict[str, dict]:
    return studionet_chains(json.loads(Path(path).read_text()))
