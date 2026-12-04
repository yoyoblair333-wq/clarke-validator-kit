#!/usr/bin/env python3
"""glv-llm-chain: LLM fallback-chain linter, generator and live health / credit guard
for a GenLayer validator's GenVM LLM module.

GenVM already falls back across providers on its own (see README.md, "How GenVM picks
a provider"). This tool does not sit in the request path. It works on the node's own
config file and on the providers it names:

  lint    static checks of genvm-module-llm.yaml and the effective try-order per request type
  order   print only the try-order per request type
  chain   write a new config with an ordered meta.greybox chain from a small spec file
  health  send one tiny prompt to each model in the chain, report latency, errors,
          rate-limit headers and remaining credit, check credit floors, and optionally
          write Prometheus textfile metrics
  stats   read GenVM's own per-provider counters from stats.sqlite (read-only)

Secrets: API keys are read only from this process's environment, or from a KEY=VALUE
file the operator names with --keys-file. Keys are never printed, logged or written,
and every provider error text is redacted before it is shown. The tool refuses to
open /opt/genlayer/node.env.

Python 3.8+. Standard library plus PyYAML (python3-yaml, which the kit's install.sh
already installs) for reading the YAML config.
"""

import argparse
import copy
import json
import os
import re
import socket
import sqlite3
import stat
import sys
import tempfile
import time
import urllib.error
import urllib.parse
import urllib.request
from concurrent.futures import ThreadPoolExecutor

VERSION = "0.1.0"

# GenVM's own list of "overloaded" statuses (lib-llm.lua, M.overloaded_statuses).
OVERLOADED_STATUSES = {408, 429, 503, 504, 529}

PROVIDER_TYPES = {"openai-compatible", "anthropic", "google", "ollama"}

# The four request shapes GenVM can receive (docs: "Your validator must support all
# combinations across your model set").
REQUEST_TYPES = [
    # name, needs_json, has_image
    ("text", False, False),
    ("json", True, False),
    ("image-text", False, True),
    ("image-json", True, True),
]

ENV_REF = re.compile(r"^\$\{ENV\[([A-Za-z_][A-Za-z0-9_]*)\]\}$")
FORBIDDEN_KEY_FILES = {"/opt/genlayer/node.env"}

PROBE_PROMPT = "Reply with the single word OK."
PROBE_MAX_TOKENS = 16

SEV_ORDER = {"OK": 0, "INFO": 0, "WARN": 1, "FAIL": 2}


# --------------------------------------------------------------------------- secrets

class Secrets:
    """Holds key values in memory only. Never prints them."""

    def __init__(self, env=None, keys_file=None):
        self._values = {}
        self.source = "process environment"
        self.known = False
        if keys_file:
            self._load_file(keys_file)
            self.source = "keys file"
            self.known = True
        else:
            env = os.environ if env is None else env
            for k, v in env.items():
                self._values[k] = v
            self.known = True

    def _load_file(self, path):
        real = os.path.realpath(path)
        if real in FORBIDDEN_KEY_FILES or os.path.abspath(path) in FORBIDDEN_KEY_FILES:
            raise SystemExit(
                "refusing to open the node's env file. Give the keys through the environment "
                "instead, e.g. `systemd-run --pipe --wait -p EnvironmentFile=/opt/genlayer/node.env "
                "python3 glv_llm_chain.py health ...` (see README, Secrets)."
            )
        st = os.stat(real)
        if st.st_mode & (stat.S_IRWXG | stat.S_IRWXO):
            raise SystemExit("keys file must not be readable by group or others (chmod 600 it)")
        with open(real, "r", encoding="utf-8") as fh:
            for line in fh:
                line = line.strip()
                if not line or line.startswith("#") or "=" not in line:
                    continue
                k, v = line.split("=", 1)
                k = k.strip()
                if k.startswith("export "):
                    k = k[7:].strip()
                v = v.strip().strip('"').strip("'")
                self._values[k] = v

    def has(self, name):
        return bool(self._values.get(name))

    def get(self, name):
        return self._values.get(name) or ""

    def all_key_values(self, names):
        return [self._values[n] for n in names if self._values.get(n)]


_GENERIC_SECRET = re.compile(r"(sk-[A-Za-z0-9_\-]{6,}|AIza[0-9A-Za-z_\-]{10,}|xai-[A-Za-z0-9]{6,})")


def redact(text, secret_values):
    if text is None:
        return None
    text = str(text)
    for s in secret_values:
        if s and len(s) >= 4:
            text = text.replace(s, "[REDACTED]")
            # providers sometimes echo a key prefix or suffix
            if len(s) >= 16:
                text = text.replace(s[:12], "[REDACTED]").replace(s[-8:], "[REDACTED]")
    return _GENERIC_SECRET.sub("[REDACTED]", text)


# --------------------------------------------------------------------------- config model

def load_yaml(path):
    try:
        import yaml  # noqa: WPS433 (lazy, PyYAML is a soft dependency)
    except ImportError:
        raise SystemExit("PyYAML is needed to read the GenVM config: apt-get install python3-yaml")
    with open(path, "r", encoding="utf-8") as fh:
        data = yaml.safe_load(fh)
    if not isinstance(data, dict):
        raise SystemExit("%s: not a YAML mapping" % path)
    return data


def dump_yaml(data):
    import yaml
    return yaml.safe_dump(data, sort_keys=False, default_flow_style=False, allow_unicode=True, width=1000)


def strategy_of(cfg):
    p = str(cfg.get("lua_script_path") or "")
    base = p.rsplit("/", 1)[-1]
    if base == "genvm-llm-default.lua":
        return "default"
    if base == "genvm-llm-greybox.lua":
        return "greybox"
    return "custom"


def key_env_name(backend):
    m = ENV_REF.match(str(backend.get("key", "")))
    return m.group(1) if m else None


def _truthy(v, default):
    return default if v is None else bool(v)


class Model:
    def __init__(self, backend, name, data, bconf):
        self.backend = backend
        self.name = name
        data = data or {}
        self.enabled = _truthy(data.get("enabled"), True)
        self.supports_json = bool(data.get("supports_json", False))
        self.supports_image = bool(data.get("supports_image", False))
        self.use_max_completion_tokens = bool(data.get("use_max_completion_tokens", False))
        meta = data.get("meta") or {}
        self.greybox = meta.get("greybox") if isinstance(meta, dict) else None
        self.host = str(bconf.get("host", ""))
        self.provider = str(bconf.get("provider", ""))
        self.key_env = key_env_name(bconf)
        self.timeout = data.get("timeout")

    @property
    def id(self):
        return "%s:%s" % (self.backend, self.name)

    def can(self, needs_json, has_image):
        if needs_json and not self.supports_json:
            return False
        if has_image and not self.supports_image:
            return False
        return True


class Backend:
    def __init__(self, name, conf):
        self.name = name
        self.conf = conf or {}
        self.enabled = _truthy(self.conf.get("enabled"), True)
        self.host = str(self.conf.get("host", ""))
        self.provider = str(self.conf.get("provider", ""))
        self.key_env = key_env_name(self.conf)
        self.literal_key = bool(self.conf.get("key")) and self.key_env is None
        meta = self.conf.get("meta") or {}
        self.priority = meta.get("priority", 0) if isinstance(meta, dict) else 0
        if not isinstance(self.priority, (int, float)):
            self.priority = 0
        self.models = [Model(name, m, d, self.conf) for m, d in (self.conf.get("models") or {}).items()]

    def key_state(self, secrets):
        """'set', 'unset', 'literal' or 'unknown'."""
        if self.literal_key:
            return "literal"
        if self.key_env is None:
            return "unset"
        if secrets is None or not secrets.known:
            return "unknown"
        return "set" if secrets.has(self.key_env) else "unset"

    def usable(self, secrets):
        """GenVM drops enabled backends with no enabled models or an empty key (llm/mod.rs)."""
        if not self.enabled:
            return False
        if not any(m.enabled for m in self.models):
            return False
        return self.key_state(secrets) in ("set", "unknown", "literal")


def backends_of(cfg):
    return [Backend(n, c) for n, c in (cfg.get("backends") or {}).items()]


def try_order(cfg, secrets, strategy=None):
    """Return {request_type: [Model, ...]} in the order GenVM will try them.

    default: providers by meta.priority (higher first, missing = 0), ties by provider
             name in reverse alphabetical order; models alphabetically inside a provider;
             models lacking a needed capability are skipped (docs, genvm-configuration).
    greybox: models with meta.greybox.text (no image) or meta.greybox.image (with image),
             lower number first (docs, greybox-setup). The release script is not public:
             filtering the chain by supports_json for JSON requests is an assumption.
    """
    strategy = strategy or strategy_of(cfg)
    usable = [b for b in backends_of(cfg) if b.usable(secrets)]
    out = {}
    for rname, needs_json, has_image in REQUEST_TYPES:
        cands = []
        if strategy == "greybox":
            chain = "image" if has_image else "text"
            ranked = []
            for b in usable:
                for m in b.models:
                    if not m.enabled or not isinstance(m.greybox, dict):
                        continue
                    pos = m.greybox.get(chain)
                    if isinstance(pos, (int, float)) and m.can(needs_json, has_image):
                        ranked.append((pos, b.name, m.name, m))
            ranked.sort(key=lambda t: (t[0], t[1], t[2]))
            cands = [t[3] for t in ranked]
        else:
            ordered = sorted(usable, key=lambda b: (b.priority, b.name), reverse=True)
            for b in ordered:
                for m in sorted(b.models, key=lambda m: m.name):
                    if m.enabled and m.can(needs_json, has_image):
                        cands.append(m)
        out[rname] = cands
    return out


def host_of(url):
    """host[:port] of a URL, lower-case, without credentials. Identifies a provider endpoint."""
    try:
        return (urllib.parse.urlparse(url).netloc.rsplit("@", 1)[-1] or "").lower()
    except ValueError:
        return ""


def is_loopback(host):
    h = host.lower()
    if h.startswith("["):
        h = h[1:].split("]", 1)[0]
    elif h.count(":") == 1:
        h = h.split(":", 1)[0]
    return h in ("localhost", "127.0.0.1", "::1") or h.startswith("127.")


# --------------------------------------------------------------------------- lint

class Finding:
    def __init__(self, sev, code, msg, fix=None):
        self.sev, self.code, self.msg, self.fix = sev, code, msg, fix

    def as_dict(self):
        return {"severity": self.sev, "code": self.code, "message": self.msg, "fix": self.fix}


def lint(cfg, secrets):
    f = []
    strategy = strategy_of(cfg)
    bks = backends_of(cfg)
    usable = [b for b in bks if b.usable(secrets)]

    if strategy == "custom":
        f.append(Finding("INFO", "L12", "lua_script_path is a custom script (%s); the try-order shown "
                         "below assumes the default priority chain and may not match it."
                         % cfg.get("lua_script_path")))

    for b in bks:
        if b.literal_key:
            f.append(Finding("FAIL", "L01", "backend '%s' has a literal API key in the YAML" % b.name,
                             "Replace it with key: ${ENV[NAME]} and put the value in the env file."))
        if b.enabled and b.provider not in PROVIDER_TYPES:
            f.append(Finding("FAIL", "L14", "backend '%s' has unknown provider type '%s'" % (b.name, b.provider),
                             "Use one of: %s." % ", ".join(sorted(PROVIDER_TYPES))))
        h = host_of(b.host)
        if b.enabled and b.host.startswith("http://") and not is_loopback(h):
            f.append(Finding("WARN", "L09", "backend '%s' uses plain http to a remote host" % b.name,
                             "Use https; the key travels in a header."))
        if b.enabled and b.key_state(secrets) == "unset":
            f.append(Finding("INFO", "L02", "backend '%s' is enabled but %s is not set, so GenVM "
                             "disables it at start" % (b.name, b.key_env or "no key reference")))

    if secrets is None or not secrets.known:
        f.append(Finding("INFO", "L00", "key presence not checked (no environment given); every enabled "
                         "backend is assumed to have its key"))

    hosts = {host_of(b.host) for b in usable}
    if len(usable) == 0:
        f.append(Finding("FAIL", "L03", "no usable backend: GenVM's LLM module will not start",
                         "Set at least two provider keys."))
    elif len(usable) == 1:
        f.append(Finding("FAIL", "L03", "only one usable backend ('%s'): no fallback. If it rate-limits, "
                         "fails or runs out of credit the node votes Timeout" % usable[0].name,
                         "Add a second provider with its own key and credit."))
    elif len(hosts) == 1:
        f.append(Finding("WARN", "L03", "all usable backends point at one host (%s): one outage or one empty "
                         "balance stops every call" % hosts.pop(),
                         "Add a backend on a different provider."))

    shared = {}
    for b in usable:
        if b.key_env:
            shared.setdefault(b.key_env, []).append(b.name)
    for k, names in shared.items():
        if len(names) > 1:
            f.append(Finding("INFO", "L10", "backends %s read the same variable %s" % (", ".join(names), k)))

    any_greybox = any(isinstance(m.greybox, dict) and m.greybox for b in bks for m in b.models)
    if strategy == "greybox":
        if not any_greybox:
            f.append(Finding("FAIL", "L05", "greybox strategy selected but no model has meta.greybox: "
                             "the LLM module fails to start",
                             "Run `glv_llm_chain.py chain` to write a chain, or switch back to genvm-llm-default.lua."))
        for chain in ("text", "image"):
            seen = {}
            for b in bks:
                for m in b.models:
                    if isinstance(m.greybox, dict) and isinstance(m.greybox.get(chain), (int, float)):
                        seen.setdefault(m.greybox[chain], []).append(m.id)
                        if not b.usable(secrets) or not m.enabled:
                            why = "backend disabled" if not b.enabled else (
                                "model disabled" if not m.enabled else "%s not set" % (b.key_env or "key"))
                            f.append(Finding("WARN", "L07", "%s chain entry %s is skipped (%s); the chain is "
                                             "shorter than it looks" % (chain, m.id, why)))
                        if chain == "image" and not m.supports_image:
                            f.append(Finding("WARN", "L15", "image chain entry %s has supports_image: false"
                                             % m.id))
            for pos, ids in sorted(seen.items()):
                if len(ids) > 1:
                    f.append(Finding("WARN", "L06", "%s chain position %s is shared by %s; the order between "
                                     "them is not documented" % (chain, pos, ", ".join(ids)),
                                     "Give each entry its own number."))
    elif any_greybox:
        f.append(Finding("INFO", "L08", "models carry meta.greybox but lua_script_path is not "
                         "genvm-llm-greybox.lua, so the chain is ignored"))

    order = try_order(cfg, secrets, strategy if strategy != "custom" else "default")
    for rname, cands in order.items():
        if not cands:
            f.append(Finding("FAIL", "L04", "no model can serve '%s' requests: they fail with "
                             "NO_PROVIDER_FOR_PROMPT" % rname,
                             "Add a model with the needed supports_json / supports_image flags."))
        elif len({host_of(m.host) for m in cands}) == 1:
            f.append(Finding("WARN", "L04", "'%s' requests have %d candidate(s), all on %s"
                             % (rname, len(cands), host_of(cands[0].host)),
                             "Add a candidate on another provider for this request type."))

    if any(b.conf.get("timeout") is not None or any(m.timeout is not None for m in b.models) for b in usable):
        f.append(Finding("INFO", "L13", "backend/model timeout fields are set. GenVM's stock default script "
                         "(pinned source) does not pass them per request; check that your script uses them."))

    if not f or all(x.sev in ("INFO", "OK") for x in f):
        f.append(Finding("OK", "L99", "no problems found"))
    return f, order


# --------------------------------------------------------------------------- generator

def _parse_entry(e):
    if isinstance(e, dict):
        return str(e["backend"]), str(e["model"])
    s = str(e)
    if ":" not in s:
        raise ValueError("chain entry '%s' must be 'backend:model'" % s)
    b, m = s.split(":", 1)
    return b.strip(), m.strip()


def build_chain(cfg, spec):
    """Return a new config dict with meta.greybox set from spec. Raises ValueError."""
    out = copy.deepcopy(cfg)
    bks = out.setdefault("backends", {})

    for name, nb in (spec.get("backends") or {}).items():
        if "key" in nb:
            raise ValueError("spec backend '%s': give key_env (a variable name), never a key" % name)
        env = nb.get("key_env")
        if not env or not re.match(r"^[A-Za-z_][A-Za-z0-9_]*$", str(env)):
            raise ValueError("spec backend '%s': key_env must be an environment variable name" % name)
        if nb.get("provider") not in PROVIDER_TYPES:
            raise ValueError("spec backend '%s': provider must be one of %s" % (name, sorted(PROVIDER_TYPES)))
        host = str(nb.get("host", ""))
        if not (host.startswith("https://") or (host.startswith("http://") and is_loopback(host_of(host)))):
            raise ValueError("spec backend '%s': host must be https:// (http only for localhost)" % name)
        if name in bks:
            raise ValueError("spec backend '%s' already exists in the config" % name)
        entry = {"enabled": True, "host": host.rstrip("/"), "provider": nb["provider"],
                 "key": "${ENV[%s]}" % env, "models": {}}
        for mname, md in (nb.get("models") or {}).items():
            md = dict(md or {})
            entry["models"][mname] = {
                "supports_json": bool(md.get("supports_json", False)),
                "supports_image": bool(md.get("supports_image", False)),
                "meta": {},
            }
        if nb.get("priority") is not None:
            entry["meta"] = {"priority": nb["priority"]}
        bks[name] = entry

    # clear every existing greybox position
    for b in bks.values():
        for md in (b.get("models") or {}).values():
            if isinstance(md, dict) and isinstance(md.get("meta"), dict):
                md["meta"].pop("greybox", None)

    for chain in ("text", "image"):
        seen = set()
        for i, e in enumerate(spec.get(chain) or [], start=1):
            bname, mname = _parse_entry(e)
            if (bname, mname) in seen:
                raise ValueError("%s chain lists %s:%s twice" % (chain, bname, mname))
            seen.add((bname, mname))
            b = bks.get(bname)
            if b is None:
                raise ValueError("%s chain: backend '%s' is not in the config" % (chain, bname))
            models = b.get("models") or {}
            if mname not in models:
                raise ValueError("%s chain: model '%s' is not under backend '%s'" % (chain, mname, bname))
            md = models[mname]
            if md is None:
                md = models[mname] = {}
            if chain == "image" and not md.get("supports_image"):
                raise ValueError("image chain: %s:%s has supports_image false" % (bname, mname))
            if b.get("enabled") is False:
                b["enabled"] = True
            if md.get("enabled") is False:
                md["enabled"] = True
            meta = md.get("meta")
            if not isinstance(meta, dict):
                meta = md["meta"] = {}
            meta.setdefault("greybox", {})[chain] = i

    if not (spec.get("text") or spec.get("image")):
        raise ValueError("spec has no text or image chain")

    strat = spec.get("strategy")
    if strat in ("greybox", "default"):
        path = str(out.get("lua_script_path") or "${exeDir}/../config/genvm-llm-default.lua")
        head = path.rsplit("/", 1)[0] if "/" in path else "${exeDir}/../config"
        out["lua_script_path"] = "%s/genvm-llm-%s.lua" % (head, strat)
    elif strat is not None:
        raise ValueError("strategy must be 'greybox' or 'default'")
    return out


# --------------------------------------------------------------------------- probes

def _opener_for(url):
    if is_loopback(host_of(url)):
        return urllib.request.build_opener(urllib.request.ProxyHandler({}))
    return urllib.request.build_opener()


def _http(url, body, headers, timeout, method="POST"):
    """Return (status, headers_lower, raw_bytes, error_kind). Never raises for HTTP errors."""
    data = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request(url, data=data, method=method)
    for k, v in headers.items():
        req.add_header(k, v)
    if data is not None:
        req.add_header("Content-Type", "application/json")
    try:
        with _opener_for(url).open(req, timeout=timeout) as r:
            return r.status, {k.lower(): v for k, v in r.headers.items()}, r.read(1 << 20), None
    except urllib.error.HTTPError as e:
        try:
            raw = e.read(1 << 16)
        except Exception:  # noqa: BLE001
            raw = b""
        return e.code, {k.lower(): v for k, v in (e.headers or {}).items()}, raw, None
    except (socket.timeout, TimeoutError):
        return None, {}, b"", "timeout"
    except urllib.error.URLError as e:
        if isinstance(e.reason, (socket.timeout, TimeoutError)) or "timed out" in str(e.reason):
            return None, {}, b"", "timeout"
        return None, {}, b"", "network"
    except (ConnectionError, OSError):
        return None, {}, b"", "network"


def _pointer(obj, path):
    cur = obj
    for part in path.strip("/").split("/"):
        if isinstance(cur, list):
            try:
                cur = cur[int(part)]
            except (ValueError, IndexError):
                return None
        elif isinstance(cur, dict):
            cur = cur.get(part)
        else:
            return None
        if cur is None:
            return None
    return cur


def build_probe(model, key):
    """Return (url, headers, body, content_pointer, finish_pointer) matching GenVM's own
    request shape for the provider type (llm/providers.rs at the pinned commit)."""
    host = model.host.rstrip("/")
    p = model.provider
    if p == "openai-compatible":
        body = {"model": model.name, "messages": [{"role": "user", "content": PROBE_PROMPT}],
                "temperature": 0}
        body["max_completion_tokens" if model.use_max_completion_tokens else "max_tokens"] = PROBE_MAX_TOKENS
        return (host + "/v1/chat/completions", {"Authorization": "Bearer " + key}, body,
                "/choices/0/message/content", "/choices/0/finish_reason")
    if p == "anthropic":
        body = {"model": model.name, "max_tokens": PROBE_MAX_TOKENS,
                "messages": [{"role": "user", "content": PROBE_PROMPT}]}
        return (host + "/v1/messages", {"x-api-key": key, "anthropic-version": "2023-06-01"}, body,
                "/content/0/text", "/stop_reason")
    if p == "google":
        body = {"contents": [{"role": "user", "parts": [{"text": PROBE_PROMPT}]}],
                "generationConfig": {"maxOutputTokens": PROBE_MAX_TOKENS, "temperature": 0}}
        # key goes in a header, as GenVM does, so it never appears in a URL
        return (host + "/v1beta/models/%s:generateContent" % urllib.parse.quote(model.name, safe="-._/"),
                {"x-goog-api-key": key}, body,
                "/candidates/0/content/parts/0/text", "/candidates/0/finishReason")
    if p == "ollama":
        body = {"model": model.name, "prompt": PROBE_PROMPT, "stream": False,
                "options": {"num_predict": PROBE_MAX_TOKENS, "temperature": 0}}
        return host + "/api/generate", {}, body, "/response", None
    raise ValueError("unknown provider type %s" % p)


_RL_HEADER = re.compile(r"^(x-ratelimit-remaining-[a-z\-]+|anthropic-ratelimit-[a-z\-]+-remaining|retry-after)$")


def classify(status, err_kind, parsed, content, finish):
    if err_kind:
        return err_kind
    if status == 200:
        if parsed is None:
            return "bad_json"          # GenVM: DESERIALIZING user error -> next candidate
        if isinstance(content, str):
            return "ok"
        if finish in ("length", "MAX_TOKENS", "max_tokens"):
            return "ok"                # GenVM returns "" for a length stop (openai path)
        return "missing_content"       # GenVM: plain error -> stock script re-raises, no fallback
    if status == 402:
        return "no_credit"
    if status == 429:
        return "rate_limited"
    if status in (401, 403):
        return "auth"
    if status in OVERLOADED_STATUSES:
        return "overloaded"
    if status is not None and status >= 500:
        return "server_error"
    return "client_error"


def probe_model(model, secrets, timeout):
    key = secrets.get(model.key_env) if model.key_env else ""
    res = {"id": model.id, "backend": model.backend, "model": model.name, "host": host_of(model.host),
           "status": None, "kind": None, "latency_s": None, "ratelimit": {}, "detail": None}
    try:
        url, headers, body, cptr, fptr = build_probe(model, key)
    except ValueError as e:
        res["kind"] = "config"
        res["detail"] = str(e)
        return res
    t0 = time.monotonic()
    status, hdrs, raw, err = _http(url, body, headers, timeout)
    res["latency_s"] = round(time.monotonic() - t0, 3)
    res["status"] = status
    parsed = None
    if raw:
        try:
            parsed = json.loads(raw.decode("utf-8", "replace"))
        except ValueError:
            parsed = None
    content = _pointer(parsed, cptr) if isinstance(parsed, (dict, list)) else None
    finish = _pointer(parsed, fptr) if (fptr and isinstance(parsed, (dict, list))) else None
    res["kind"] = classify(status, err, parsed, content, finish)
    for k, v in hdrs.items():
        if _RL_HEADER.match(k):
            res["ratelimit"][k] = redact(v, [key])[:40]
    if res["kind"] != "ok":
        msg = None
        if isinstance(parsed, dict):
            e = parsed.get("error")
            if isinstance(e, dict):
                msg = e.get("message") or e.get("type")
            elif isinstance(e, str):
                msg = e
        if msg is None and res["kind"] in ("timeout", "network"):
            msg = "no response within %ss" % timeout if res["kind"] == "timeout" else "connection failed"
        if msg is None and res["kind"] == "missing_content":
            msg = "200 response without the field GenVM reads (%s)" % cptr
        res["detail"] = (redact(msg, [key]) or "")[:160] or None
    return res


def credit_query(kind, host, key, timeout, mgmt_key=None):
    """OpenRouter only: GET {host}/v1/key with the normal key; /v1/credits needs a management key."""
    out = {"api": kind}
    base = host.rstrip("/")
    st, _, raw, err = _http(base + "/v1/key", None, {"Authorization": "Bearer " + key}, timeout, method="GET")
    if err or st != 200:
        out["error"] = err or ("HTTP %s" % st)
    else:
        try:
            d = json.loads(raw.decode()).get("data") or {}
        except (ValueError, AttributeError):
            d = {}
        for f in ("limit", "limit_remaining", "usage", "usage_daily", "is_free_tier"):
            if f in d:
                out[f] = d[f]
    if mgmt_key:
        st, _, raw, err = _http(base + "/v1/credits", None, {"Authorization": "Bearer " + mgmt_key},
                                timeout, method="GET")
        if not err and st == 200:
            try:
                d = json.loads(raw.decode()).get("data") or {}
                out["account_remaining"] = float(d.get("total_credits", 0)) - float(d.get("total_usage", 0))
            except (ValueError, AttributeError, TypeError):
                pass
        else:
            out["credits_error"] = err or ("HTTP %s" % st)
    return out


# --------------------------------------------------------------------------- health

def _load_state(path):
    if not path or not os.path.exists(path):
        return {}
    try:
        with open(path, "r", encoding="utf-8") as fh:
            return json.load(fh)
    except (OSError, ValueError):
        return {}


def _write_atomic(path, text, mode=0o644):
    d = os.path.dirname(os.path.abspath(path)) or "."
    fd, tmp = tempfile.mkstemp(dir=d, prefix=".glv-llm-chain.")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            fh.write(text)
        os.chmod(tmp, mode)
        os.replace(tmp, path)
    except BaseException:
        try:
            os.unlink(tmp)
        except OSError:
            pass
        raise


def health(cfg, secrets, timeout=20.0, max_probes=12, credit_api=None, min_credit=2.0, max_daily=None,
           state_path=None, mgmt_key_env=None, now=None, workers=6):
    now = time.time() if now is None else now
    credit_api = credit_api or {}
    strategy = strategy_of(cfg)
    order = try_order(cfg, secrets, strategy if strategy != "custom" else "default")
    bmap = {b.name: b for b in backends_of(cfg)}

    # unique models in route order
    todo, seen = [], set()
    for rname, _, _ in REQUEST_TYPES:
        for m in order[rname]:
            if m.id not in seen:
                seen.add(m.id)
                todo.append(m)
    skipped = todo[max_probes:]
    todo = todo[:max_probes]

    with ThreadPoolExecutor(max_workers=max(1, workers)) as ex:
        results = list(ex.map(lambda m: probe_model(m, secrets, timeout), todo))
    by_id = {r["id"]: r for r in results}

    # credit per backend (once per backend)
    credits = {}
    prev = _load_state(state_path)
    new_state = {"updated": now, "usage": dict(prev.get("usage") or {})}
    for bname in sorted({m.backend for m in todo}):
        b = bmap[bname]
        kind = credit_api.get(bname) or ("openrouter" if host_of(b.host).endswith("openrouter.ai") else None)
        if kind != "openrouter" or not b.key_env or not secrets.has(b.key_env):
            continue
        mk = secrets.get(mgmt_key_env) if mgmt_key_env else None
        c = credit_query(kind, b.host, secrets.get(b.key_env), timeout, mk)
        rem = c.get("limit_remaining")
        if rem is None:
            rem = c.get("account_remaining")
        c["remaining"] = rem
        # burn rate from our own previous reading, else from today's usage
        burn = None
        p = (prev.get("usage") or {}).get(bname)
        if isinstance(c.get("usage"), (int, float)):
            if p and now - p[0] >= 3600 and c["usage"] >= p[1]:
                burn = (c["usage"] - p[1]) / ((now - p[0]) / 86400.0)
            if not p or now - p[0] >= 3600 or c["usage"] < p[1]:
                new_state["usage"][bname] = [now, c["usage"]]
        if burn is None and isinstance(c.get("usage_daily"), (int, float)):
            burn = float(c["usage_daily"])
        c["burn_per_day"] = round(burn, 4) if burn is not None else None
        if isinstance(rem, (int, float)) and burn and burn > 0:
            c["days_left"] = round(rem / burn, 2)
        credits[bname] = c

    findings = []
    healthy_hosts = set()
    routes = {}
    for rname, _, _ in REQUEST_TYPES:
        cands = order[rname]
        first, wasted, blockers, aborted = None, 0.0, [], False
        for i, m in enumerate(cands, start=1):
            r = by_id.get(m.id)
            if r is None:
                continue
            if r["kind"] == "ok":
                cr = credits.get(m.backend, {})
                if isinstance(cr.get("remaining"), (int, float)) and cr["remaining"] <= 0:
                    blockers.append((m.id, "no_credit"))
                    continue
                first = i
                break
            if r["kind"] == "missing_content":
                aborted = True
            blockers.append((m.id, r["kind"]))
            wasted += r["latency_s"] or 0.0
        routes[rname] = {"candidates": [m.id for m in cands], "first_healthy": first,
                         "failing_ahead": blockers, "probe_seconds_ahead": round(wasted, 2),
                         "aborts_before_fallback": aborted}
        if not cands:
            findings.append(Finding("FAIL", "H01", "'%s': no candidate at all (NO_PROVIDER_FOR_PROMPT)" % rname))
        elif aborted:
            findings.append(Finding("FAIL", "H05", "'%s': a candidate ahead of the first healthy one returned "
                                    "200 without the answer field. In GenVM's stock default script that error "
                                    "is re-raised instead of falling through" % rname,
                                    "Move that model down the chain or disable it until it answers normally."))
        elif first is None:
            findings.append(Finding("FAIL", "H01", "'%s': every probed candidate failed (%s); the node would "
                                    "vote Timeout on these calls" % (rname, ", ".join("%s=%s" % b for b in blockers)),
                                    "Fix a key or top up credit on any one candidate."))
        elif first > 1:
            findings.append(Finding("WARN", "H02", "'%s': the first %d candidate(s) fail (%s); every call spends "
                                    "time on them first (%.1fs in this probe)" % (
                                        rname, first - 1, ", ".join("%s=%s" % b for b in blockers), wasted),
                                    "Move the failing entries down or fix them."))

    for r in results:
        cr = credits.get(r["backend"], {})
        if r["kind"] == "ok" and not (isinstance(cr.get("remaining"), (int, float)) and cr["remaining"] <= 0):
            healthy_hosts.add(r["host"])
    for r in results:
        if r["kind"] in ("auth",):
            findings.append(Finding("FAIL", "H03", "%s: key rejected (HTTP %s)" % (r["id"], r["status"]),
                                    "Check the key for backend '%s'." % r["backend"]))
        elif r["kind"] == "no_credit":
            findings.append(Finding("FAIL", "H04", "%s: provider says out of credit (HTTP 402)" % r["id"],
                                    "Top up, or move it down the chain."))
    for bname, c in credits.items():
        rem = c.get("remaining")
        if isinstance(rem, (int, float)):
            if rem <= 0:
                findings.append(Finding("FAIL", "B01", "%s: credit remaining is %.2f" % (bname, rem), "Top up now."))
            elif rem < min_credit:
                findings.append(Finding("WARN", "B02", "%s: credit remaining %.2f is under the floor %.2f"
                                        % (bname, rem, min_credit), "Top up soon."))
            if isinstance(c.get("days_left"), (int, float)) and c["days_left"] < 3:
                findings.append(Finding("WARN", "B03", "%s: at the current burn (%.2f/day) credit lasts %.1f days"
                                        % (bname, c["burn_per_day"], c["days_left"])))
        elif "error" not in c:
            findings.append(Finding("INFO", "B04", "%s: key has no spending limit, so remaining credit is not "
                                    "visible with a normal key" % bname,
                                    "Set a limit on the key, or pass --mgmt-key-env for the account balance."))
        if max_daily is not None and isinstance(c.get("usage_daily"), (int, float)) and c["usage_daily"] > max_daily:
            findings.append(Finding("WARN", "B05", "%s: spent %.2f today, over the daily cap %.2f"
                                    % (bname, c["usage_daily"], max_daily),
                                    "Look for a runaway loop or an unexpected model price."))
    if skipped:
        findings.append(Finding("INFO", "H06", "%d model(s) not probed (--max-probes %d): %s"
                                % (len(skipped), max_probes, ", ".join(m.id for m in skipped))))
    if len(healthy_hosts) == 1 and results:
        findings.append(Finding("WARN", "H07", "only one provider host answered (%s): no working fallback "
                                "on another provider" % next(iter(healthy_hosts)),
                                "Add a working candidate on another provider."))
    if not findings:
        findings.append(Finding("OK", "H00", "all routes have a healthy first candidate"))

    if state_path:
        _write_atomic(state_path, json.dumps(new_state, indent=1), mode=0o600)

    return {"time": now, "strategy": strategy, "probes": results, "routes": routes, "credits": credits,
            "healthy_hosts": sorted(healthy_hosts), "findings": findings}


# --------------------------------------------------------------------------- prometheus

def _lbl(v):
    return str(v).replace("\\", "\\\\").replace("\n", "\\n").replace('"', '\\"')


def prom_text(report):
    L = []

    def metric(name, typ, help_):
        L.append("# HELP %s %s" % (name, help_))
        L.append("# TYPE %s %s" % (name, typ))

    metric("glv_llm_probe_up", "gauge", "1 if the model answered the probe prompt normally")
    for r in report["probes"]:
        L.append('glv_llm_probe_up{backend="%s",model="%s"} %d' % (_lbl(r["backend"]), _lbl(r["model"]),
                                                                    1 if r["kind"] == "ok" else 0))
    metric("glv_llm_probe_latency_seconds", "gauge", "Probe round-trip time")
    for r in report["probes"]:
        if r["latency_s"] is not None:
            L.append('glv_llm_probe_latency_seconds{backend="%s",model="%s"} %s'
                     % (_lbl(r["backend"]), _lbl(r["model"]), r["latency_s"]))
    metric("glv_llm_probe_result", "gauge", "1 for the result kind of the last probe")
    for r in report["probes"]:
        L.append('glv_llm_probe_result{backend="%s",model="%s",kind="%s"} 1'
                 % (_lbl(r["backend"]), _lbl(r["model"]), _lbl(r["kind"])))
    metric("glv_llm_ratelimit_remaining", "gauge", "Remaining-quota headers returned by the provider")
    for r in report["probes"]:
        for h, v in sorted(r["ratelimit"].items()):
            if h == "retry-after":
                continue
            try:
                num = float(v)
            except ValueError:
                continue
            L.append('glv_llm_ratelimit_remaining{backend="%s",model="%s",header="%s"} %s'
                     % (_lbl(r["backend"]), _lbl(r["model"]), _lbl(h), num))
    metric("glv_llm_credit_remaining", "gauge", "Remaining credit reported by the provider (provider units, USD on OpenRouter)")
    for b, c in sorted(report["credits"].items()):
        if isinstance(c.get("remaining"), (int, float)):
            L.append('glv_llm_credit_remaining{backend="%s"} %s' % (_lbl(b), c["remaining"]))
    metric("glv_llm_credit_usage_daily", "gauge", "Credit used today as reported by the provider")
    for b, c in sorted(report["credits"].items()):
        if isinstance(c.get("usage_daily"), (int, float)):
            L.append('glv_llm_credit_usage_daily{backend="%s"} %s' % (_lbl(b), c["usage_daily"]))
    metric("glv_llm_credit_seconds_left", "gauge", "Remaining credit divided by burn rate, in seconds")
    for b, c in sorted(report["credits"].items()):
        if isinstance(c.get("days_left"), (int, float)):
            L.append('glv_llm_credit_seconds_left{backend="%s"} %d' % (_lbl(b), int(c["days_left"] * 86400)))
    metric("glv_llm_route_healthy", "gauge", "1 if some candidate for this request type answered")
    metric_pos = []
    for rname, r in report["routes"].items():
        L.append('glv_llm_route_healthy{request_type="%s"} %d' % (rname, 1 if r["first_healthy"] else 0))
        if r["first_healthy"]:
            metric_pos.append('glv_llm_route_first_healthy_position{request_type="%s"} %d' % (rname, r["first_healthy"]))
    metric("glv_llm_route_first_healthy_position", "gauge", "1-based position of the first healthy candidate")
    L.extend(metric_pos)
    metric("glv_llm_healthy_hosts", "gauge", "Distinct provider hosts with at least one model that answered")
    L.append("glv_llm_healthy_hosts %d" % len(report["healthy_hosts"]))
    metric("glv_llm_last_run_timestamp_seconds", "gauge", "Unix time of the last health run")
    L.append("glv_llm_last_run_timestamp_seconds %d" % int(report["time"]))
    return "\n".join(L) + "\n"


# --------------------------------------------------------------------------- stats.sqlite

def read_stats(db_path):
    uri = "file:%s?mode=ro" % urllib.parse.quote(os.path.abspath(db_path))
    con = sqlite3.connect(uri, uri=True)
    try:
        rows = con.execute("SELECT provider_model, error_count, input_tokens, output_tokens, total_tokens "
                           "FROM provider_stats ORDER BY provider_model").fetchall()
    finally:
        con.close()
    return [{"provider_model": r[0], "errors": r[1], "input_tokens": r[2], "output_tokens": r[3],
             "total_tokens": r[4]} for r in rows]


# --------------------------------------------------------------------------- CLI output

def _print_findings(findings, out):
    for x in findings:
        out.write("[%s] %s %s\n" % (x.sev, x.code, x.msg))
        if x.fix:
            out.write("       Fix: %s\n" % x.fix)


def _print_order(order, out):
    for rname, cands in order.items():
        out.write("  %-11s " % rname)
        out.write(" -> ".join(m.id for m in cands) if cands else "(none)")
        out.write("\n")


def _exit_code(findings):
    worst = max((SEV_ORDER.get(f.sev, 0) for f in findings), default=0)
    return worst


def _secrets_from_args(a):
    if getattr(a, "keys_file", None):
        return Secrets(keys_file=a.keys_file)
    if getattr(a, "no_env", False):
        s = Secrets(env={})
        s.known = False
        return s
    return Secrets()


def main(argv=None, out=None):
    out = out or sys.stdout
    ap = argparse.ArgumentParser(prog="glv_llm_chain.py", description=__doc__.split("\n\n")[0])
    ap.add_argument("--version", action="version", version=VERSION)
    sub = ap.add_subparsers(dest="cmd", required=True)

    def common(p):
        p.add_argument("config", help="path to genvm-module-llm.yaml")
        p.add_argument("--keys-file", help="KEY=VALUE file you control (mode 600). Default: this process's environment")
        p.add_argument("--no-env", action="store_true", help="do not look at key presence at all")
        p.add_argument("--json", action="store_true", help="machine-readable output")

    common(sub.add_parser("lint", help="static checks and try-order"))
    common(sub.add_parser("order", help="print the try-order per request type"))
    pc = sub.add_parser("chain", help="write a config with an ordered meta.greybox chain")
    pc.add_argument("config")
    pc.add_argument("--spec", required=True, help="chain spec (YAML or JSON)")
    pc.add_argument("-o", "--output", required=True, help="where to write the new config (never the input)")
    pc.add_argument("--force", action="store_true", help="overwrite --output if it exists")
    ph = sub.add_parser("health", help="live probe of every model in the chain")
    common(ph)
    ph.add_argument("--timeout", type=float, default=20.0, help="seconds per probe (default 20)")
    ph.add_argument("--max-probes", type=int, default=12, help="cap on paid probe calls (default 12)")
    ph.add_argument("--credit-api", action="append", default=[], metavar="BACKEND=openrouter",
                    help="treat this backend's host as OpenRouter-compatible for credit checks")
    ph.add_argument("--min-credit", type=float, default=2.0, help="warn under this remaining credit (default 2.0)")
    ph.add_argument("--max-daily", type=float, default=None, help="warn when today's spend is above this")
    ph.add_argument("--mgmt-key-env", default=None, help="variable holding an OpenRouter management key, for /credits")
    ph.add_argument("--state", default=None, help="small JSON file for burn-rate history (no secrets in it)")
    ph.add_argument("--prom", default=None, help="write Prometheus textfile metrics here (atomic)")
    ps = sub.add_parser("stats", help="read GenVM's stats.sqlite provider counters (read-only)")
    ps.add_argument("db")
    ps.add_argument("--json", action="store_true")

    a = ap.parse_args(argv)

    if a.cmd == "stats":
        rows = read_stats(a.db)
        if a.json:
            out.write(json.dumps(rows, indent=1) + "\n")
        else:
            out.write("%-48s %8s %12s %12s\n" % ("provider/model", "errors", "in_tokens", "out_tokens"))
            for r in rows:
                out.write("%-48s %8d %12d %12d\n" % (r["provider_model"], r["errors"], r["input_tokens"],
                                                      r["output_tokens"]))
        return 0

    if a.cmd == "chain":
        if os.path.abspath(a.output) == os.path.abspath(a.config):
            raise SystemExit("refusing to overwrite the input config; write to a new file and swap it in yourself")
        if os.path.exists(a.output) and not a.force:
            raise SystemExit("%s exists (use --force)" % a.output)
        cfg = load_yaml(a.config)
        spec = load_yaml(a.spec)
        try:
            new = build_chain(cfg, spec)
        except ValueError as e:
            raise SystemExit("chain spec error: %s" % e)
        _write_atomic(a.output, dump_yaml(new))
        out.write("wrote %s (strategy: %s). YAML comments are not kept.\n" % (a.output, strategy_of(new)))
        findings, order = lint(new, Secrets())
        out.write("Try-order:\n")
        _print_order(order, out)
        _print_findings(findings, out)
        return _exit_code(findings)

    cfg = load_yaml(a.config)
    secrets = _secrets_from_args(a)

    if a.cmd in ("lint", "order"):
        findings, order = lint(cfg, secrets)
        if a.json:
            out.write(json.dumps({"strategy": strategy_of(cfg),
                                  "order": {k: [m.id for m in v] for k, v in order.items()},
                                  "findings": [f.as_dict() for f in findings]}, indent=1) + "\n")
            return _exit_code(findings) if a.cmd == "lint" else 0
        out.write("Strategy: %s (lua_script_path: %s)\nKey presence from: %s\nTry-order:\n"
                  % (strategy_of(cfg), cfg.get("lua_script_path"), secrets.source if secrets.known else "not checked"))
        _print_order(order, out)
        if a.cmd == "order":
            return 0
        _print_findings(findings, out)
        return _exit_code(findings)

    if a.cmd == "health":
        if not secrets.known:
            raise SystemExit("health needs the keys: run it with the provider variables in its environment or --keys-file")
        capi = {}
        for item in a.credit_api:
            if "=" not in item:
                raise SystemExit("--credit-api wants BACKEND=openrouter")
            b, k = item.split("=", 1)
            capi[b] = k
        rep = health(cfg, secrets, timeout=a.timeout, max_probes=a.max_probes, credit_api=capi,
                     min_credit=a.min_credit, max_daily=a.max_daily, state_path=a.state,
                     mgmt_key_env=a.mgmt_key_env)
        secret_vals = secrets.all_key_values([b.key_env for b in backends_of(cfg) if b.key_env] +
                                             ([a.mgmt_key_env] if a.mgmt_key_env else []))
        if a.prom:
            _write_atomic(a.prom, redact(prom_text(rep), secret_vals))
        if a.json:
            doc = dict(rep)
            doc["findings"] = [f.as_dict() for f in rep["findings"]]
            out.write(redact(json.dumps(doc, indent=1, default=str), secret_vals) + "\n")
        else:
            buf = []
            buf.append("Strategy: %s   probes: %d   healthy hosts: %s\n" % (
                rep["strategy"], len(rep["probes"]), ", ".join(rep["healthy_hosts"]) or "none"))
            buf.append("%-46s %-16s %7s %8s  %s\n" % ("model", "result", "http", "latency", "quota headers"))
            for r in rep["probes"]:
                q = ", ".join("%s=%s" % (k.replace("x-ratelimit-remaining-", "rem-"), v)
                              for k, v in sorted(r["ratelimit"].items()))
                buf.append("%-46s %-16s %7s %7ss  %s\n" % (r["id"][:46], r["kind"], r["status"] or "-",
                                                           r["latency_s"] if r["latency_s"] is not None else "-", q))
                if r["detail"]:
                    buf.append("    %s\n" % r["detail"])
            for b, c in sorted(rep["credits"].items()):
                buf.append("credit %s: remaining=%s used_today=%s burn/day=%s days_left=%s%s\n" % (
                    b, c.get("remaining"), c.get("usage_daily"), c.get("burn_per_day"), c.get("days_left"),
                    " (%s)" % c["error"] if c.get("error") else ""))
            buf.append("Routes:\n")
            for rname, r in rep["routes"].items():
                buf.append("  %-11s first healthy: %s of %d\n" % (rname, r["first_healthy"] or "none",
                                                                 len(r["candidates"])))
            out.write(redact("".join(buf), secret_vals))
            fb = []

            class _W:
                def write(self, s):
                    fb.append(s)
            _print_findings(rep["findings"], _W())
            out.write(redact("".join(fb), secret_vals))
        return _exit_code(rep["findings"])
    return 0


if __name__ == "__main__":
    sys.exit(main())
