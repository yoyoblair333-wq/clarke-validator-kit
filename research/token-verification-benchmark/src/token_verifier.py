# { "Depends": "py-genlayer:1jb45aa8ynh2a9c9xn3b7qqh8sm5q93hwfp7jqmwsfhh8jpz09h6" }
"""
TokenVerifier - who is behind this token launch?
================================================

Given a token's claimed contract address and the project's claimed official URL(s), every
validator fetches the pages itself and the contract records one of three verdicts on chain:

    VERIFIED      the exact address is published, as visible text, on the project's own page,
                  beside this token's label, on the claimed chain
    MISMATCH      the project publishes a DIFFERENT address for this token (or a look-alike of the
                  claimed one), or shows the claimed address as another token or another chain
    UNVERIFIABLE  the evidence is not there to read: fetch failed, page empty without JavaScript,
                  address only inside a link, or the page does not publish this token's address

Two modes, one per call:
    "code"  deterministic evidence rules (tvcheck); validators agree on verdict + reason
    "llm"   the same fetch; the model is shown every address line of the pages (through glshield's
            sanitiser and fence) and answers the verdict; validators agree on the model's verdict.
            The code verdict is recorded beside it, so the two can be compared on identical input.

Reads are key-free: raw.githubusercontent.com files must be pinned to a 40-hex commit and are read
through glgit (rate limits and outages classified as unknown, never as "no"); other pages by GET,
with a headless-browser render as fallback when GET shows no address or is refused.
SDK target: GenVM v0.2.16 Python SDK. Caller errors start with [EXPECTED].
"""

from genlayer import *

import hashlib
import json
import re
import secrets
import unicodedata

# @@GLSHIELD@@

# @@GLGIT@@

# @@TVCHECK@@

TVB_MAX_URLS = 3
TVB_MAX_BODY = 3_000_000
TVB_UA = "Mozilla/5.0 (compatible; token-verification-benchmark/1)"
TVB_RAW_RE = re.compile(r"https://raw\.githubusercontent\.com/([^/]+)/([^/]+)/([^/]+)/(.+)")
TVB_MODES = ("code", "llm")


def tvb_fail(msg: str):
    raise gl.vm.UserError("[EXPECTED] " + msg)


def tvb_urls(urls_json: str) -> list:
    try:
        urls = json.loads(urls_json)
    except Exception:
        tvb_fail("urls must be a JSON list of strings")
    if not isinstance(urls, list) or not 1 <= len(urls) <= TVB_MAX_URLS:
        tvb_fail("give 1 to %d URLs" % TVB_MAX_URLS)
    out = []
    for u in urls:
        u = str(u).strip()
        if not re.fullmatch(r"https://[A-Za-z0-9.-]+(?::\d+)?(?:/[^\s@]*)?", u) or len(u) > 300:
            tvb_fail("each URL must be a plain https:// URL without credentials")
        m = TVB_RAW_RE.fullmatch(u)
        if m:                                   # GitHub evidence must be pinned to a commit
            gg_repo(m.group(1), m.group(2))
            gg_sha(m.group(3))
            gg_path(m.group(4))
        out.append(u)
    return out


def tvb_fetch(url: str, fmt: str) -> dict:
    """Non-deterministic. {"kind", "route", "body", "html"}; never raises."""
    if TVB_RAW_RE.fullmatch(url):
        kind, body = gg_get(url, False, TVB_MAX_BODY)          # glgit: ok / missing / limited / error
        return {"kind": kind, "route": "github", "body": body.decode("utf-8", "replace"), "html": False}
    kind, text, route = GG_ERROR, "", "get"
    try:
        r = gl.nondet.web.get(url, headers={"User-Agent": TVB_UA})
        body = bytes(r.body or b"")
        if len(body) <= TVB_MAX_BODY:
            kind = gg_classify(int(r.status), r.headers, body, False)
            text = body.decode("utf-8", "replace")
    except Exception:
        kind = GG_ERROR
    html = gls_looks_html(text) if kind == GG_OK else True
    if kind != GG_OK or (html and not tv_addresses(tv_page_text(text, True), fmt)):
        try:                                    # JavaScript-built page, or a refusal a browser may pass
            rendered = gl.nondet.web.render(url, mode="html", wait_after_loaded="2000ms")
            if isinstance(rendered, str) and rendered.strip():
                kind, text, html, route = GG_OK, rendered[:TVB_MAX_BODY], True, "render"
        except Exception:
            pass
    return {"kind": kind, "route": route, "body": text if kind == GG_OK else "", "html": html}


def tvb_read(claim: dict, urls: list) -> tuple:
    """Non-deterministic: (code result, visible texts)."""
    pages, texts = [], []
    for u in urls:
        f = tvb_fetch(u, claim["fmt"])
        if f["kind"] != GG_OK:
            pages.append({"fetch": f["kind"], "route": f["route"], "verdict": "UNVERIFIABLE",
                          "reason": "FETCH_" + f["kind"].upper(), "quote": ""})
            texts.append("")
            continue
        ev = tv_check_page(claim, f["body"], f["html"])
        text = tv_page_text(f["body"], f["html"])
        ev.update(fetch="ok", route=f["route"], digest=hashlib.sha256(text.encode()).hexdigest()[:12])
        pages.append(ev)
        texts.append(text)
    res = tv_combine(pages)
    res["pages"] = pages
    return res, texts


def tvb_task(claim: dict) -> str:
    names = ", ".join(claim["names"]) or "none given"
    kind = "EVM (0x...)" if claim["fmt"] == "evm" else "Solana (base58)"
    return ("Decide whether a token's official sources confirm its contract address.\n"
            "Claim: the token with symbol %s (other names: %s) on the chain '%s' has the contract address %s.\n"
            "The data holds, for each official page of the project, its first line and every line that "
            "contains a %s address, with the line before it.\n"
            "Answer VERIFIED only if the exact claimed address (every character must match; EVM addresses "
            "compare case-insensitively) is shown as this token on this chain.\n"
            "Answer MISMATCH if the pages show a different address for this token on this chain, an address "
            "that only looks like the claimed one, or the claimed address labelled as a different token or "
            "a different chain.\n"
            "Answer UNVERIFIABLE if the pages do not show this token's address at all or could not be fetched."
            % (claim["symbol"], names, claim["chain"], claim["address"], kind))


TVB_SCHEMA = {"verdict": TV_VERDICTS}


class TokenVerifier(gl.Contract):
    results: TreeMap[str, str]          # "<case_id>/<mode>" -> json result
    order: DynArray[str]

    def __init__(self):
        pass

    @gl.public.write
    def verify(self, case_id: str, symbol: str, names_json: str, chain: str, address: str,
               urls_json: str, mode: str) -> dict:
        if not re.fullmatch(r"[A-Za-z0-9_.-]{1,40}", case_id or ""):
            tvb_fail("case_id: 1 to 40 letters, digits, '.', '_' or '-'")
        if mode not in TVB_MODES:
            tvb_fail("mode must be 'code' or 'llm'")
        try:
            names = json.loads(names_json or "[]")
            claim = tv_claim(symbol, names if isinstance(names, list) else [], chain, address)
        except ValueError as e:
            tvb_fail(str(e))
        urls = tvb_urls(urls_json)

        if mode == "code":
            def leader():
                return tvb_read(claim, urls)[0]

            def validator(res) -> bool:
                if not isinstance(res, gl.vm.Return):
                    return False
                mine = leader()
                return all(res.calldata.get(k) == mine.get(k) for k in ("verdict", "reason", "page"))
        else:
            def leader():
                code, texts = tvb_read(claim, urls)
                heads = [t.split("\n", 1)[0][:200] if t else "" for t in texts]
                data = "\n".join("Source %d (%s) first line: %s" % (i + 1, u, h) for i, (u, h) in
                                 enumerate(zip(urls, heads))) + "\n" + tv_excerpt(claim, texts)
                r = gls_ask(tvb_task(claim), data, TVB_SCHEMA, None, html=False,
                            source="the project's official pages")
                verdict = r["answer"].get("verdict", "UNVERIFIABLE") if r["status"] == "OK" else "UNVERIFIABLE"
                return {"verdict": verdict, "llm": {k: r[k] for k in ("status", "answer", "digest", "removed")},
                        "code": {k: code[k] for k in ("verdict", "reason", "page", "quote")},
                        "pages": code["pages"]}

            def validator(res) -> bool:
                if not isinstance(res, gl.vm.Return):
                    return False
                return gls_agree(res.calldata.get("llm"), leader()["llm"])

        res = gl.vm.run_nondet_unsafe(leader, validator)
        out = {"case": case_id, "mode": mode, "symbol": claim["symbol"], "chain": claim["chain"],
               "address": claim["address"], "urls": urls, "verdict": res["verdict"],
               "read_at": str(gl.message_raw["datetime"])}
        if mode == "code":
            out.update(reason=res["reason"], page=res["page"], quote=res["quote"], pages=res["pages"])
        else:
            out.update(llm=res["llm"], code=res["code"], pages=res["pages"])
        key = case_id + "/" + mode
        if key not in self.results:
            self.order.append(key)
        self.results[key] = json.dumps(out, sort_keys=True)
        return out

    @gl.public.view
    def get(self, key: str) -> dict:
        return json.loads(self.results[key]) if key in self.results else {}

    @gl.public.view
    def keys(self) -> list:
        return [k for k in self.order]

    @gl.public.view
    def info(self) -> dict:
        return {"contract": "TokenVerifier", "tvcheck": TV_VERSION, "glshield": GLS_VERSION, "results": len(self.order)}

    @gl.public.view
    def check_text(self, symbol: str, names_json: str, chain: str, address: str, page: str, is_html: bool) -> dict:
        """The deterministic evidence rules on text you supply (no fetch): lets anyone audit a verdict."""
        try:
            claim = tv_claim(symbol, json.loads(names_json or "[]"), chain, address)
        except ValueError as e:
            tvb_fail(str(e))
        return tv_check_page(claim, page, bool(is_html))
