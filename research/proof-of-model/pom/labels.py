"""Model label -> family and gateway, as recorded in studionet's validator configs."""
import re

# Studionet labels look like "policy:prd-gpt-6.1-sol" (LLM router policy whose
# first choice is that family) or "openai/gpt-6.1-sol" (OpenRouter model id).
_SUFFIX = re.compile(r"-(\d{4})$")          # router build suffixes such as "-1017"

MAKER = {
    "gpt": "OpenAI", "o": "OpenAI", "gemini": "Google", "gemma": "Google",
    "claude": "Anthropic", "deepseek": "DeepSeek", "grok": "xAI", "mistral": "Mistral",
    "kimi": "Moonshot", "qwen": "Alibaba", "glm": "Zhipu", "minimax": "MiniMax",
    "llama": "Meta",
}


def family_of(label):
    """'policy:prd-deepseek-v4.1-flash-1017' -> 'deepseek-v4.1-flash'."""
    if not label:
        return None
    s = str(label).strip().lower()
    if s.startswith("policy:"):
        s = s.split(":", 1)[1]
        if s.startswith("prd-"):
            s = s[4:]
    if "/" in s:
        s = s.rsplit("/", 1)[1]
    s = _SUFFIX.sub("", s)
    return s


def maker_of(family):
    if not family:
        return None
    head = re.split(r"[-.\d]", family, maxsplit=1)[0]
    if family.startswith("gpt-oss"):
        return "OpenAI"
    return MAKER.get(head, "other")


def gateway_of(provider, api_url=None):
    p = (provider or "").lower()
    u = (api_url or "").lower()
    if "openrouter" in p or "openrouter" in u:
        return "openrouter"
    if "router" in p or "ygr" in u:
        return "llm-router"
    return p or "unknown"
