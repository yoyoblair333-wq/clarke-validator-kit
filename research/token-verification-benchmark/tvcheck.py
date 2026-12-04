# ===================== tvcheck v1 (MIT) - begin =====================
# Who is behind this token? Deterministic evidence rules for checking a claimed token address
# against a project's own pages. Standard library only (hashlib, re); no `genlayer` import, so
# every function runs and is unit-tested outside GenVM. Uses gls_html_text / gls_canon from
# glshield when they are present (they are, once build.py has inlined glshield above this block).
#
#   tv_claim(symbol, names, chain, address)      -> normalised claim dict (raises ValueError)
#   tv_page_text(raw)                            -> visible text, one table row per line
#   tv_check_page(claim, raw, is_html)           -> per-page evidence dict (pure)
#   tv_combine(pages)                            -> {"verdict", "reason", "page", "quote"} (pure)
#   tv_excerpt(claim, pages_text)                -> the address lines a model is shown (pure)
#
# Rule of the file: the claimed address must be FOUND, as visible text, on a page the project
# controls, next to the token's own label, on the claimed chain. Everything else is MISMATCH
# (the project publishes a different address for this token, or a look-alike) or UNVERIFIABLE
# (the evidence is not there to read). A failed fetch is never a verdict about the token.
import re

TV_VERSION = "1"
TV_VERDICTS = ("VERIFIED", "MISMATCH", "UNVERIFIABLE")
TV_EVM_RE = re.compile(r"(?<![0-9A-Za-z])0x[0-9a-fA-F]{40}(?![0-9A-Za-z])")
TV_B58 = "123456789ABCDEFGHJKLMNPQRSTUVWXYZabcdefghijkmnopqrstuvwxyz"
TV_SOL_RE = re.compile(r"(?<![0-9A-Za-z])[1-9A-HJ-NP-Za-km-z]{32,44}(?![0-9A-Za-z])")
TV_MAX_QUOTE = 220
TV_MAX_RAW = 3_000_000
# Chain names as projects write them. Matched case-sensitively on word boundaries.
TV_CHAINS = {
    "ethereum": ("Ethereum", "Ethereum Mainnet", "ETH Mainnet"),
    "arbitrum-one": ("Arbitrum One", "Arb One", "Arbitrum Mainnet", "Arbitrum", "42161"),
    "arbitrum-nova": ("Arbitrum Nova", "Nova", "42170"),
    "base": ("Base", "Base Mainnet", "8453"),
    "optimism": ("Optimism", "OP Mainnet", "OP Mainnet (Optimism)"),
    "polygon": ("Polygon PoS", "Polygon", "PoS", "Matic Mainnet"),
    "solana": ("Solana",),
    "avalanche": ("Avalanche", "Avalanche C-Chain"),
    "bnb": ("BNB Chain", "BSC", "BNB Smart Chain", "Binance Smart Chain"),
    "gnosis": ("Gnosis", "Gnosis Chain"),
    "linea": ("Linea",),
    "zksync": ("zkSync", "ZKsync Era", "zkSync Era"),
    "scroll": ("Scroll",),
    "unichain": ("Unichain",),
    "sepolia": ("Sepolia",),
    "holesky": ("Holesky",),
    "hoodi": ("Hoodi",),
    "amoy": ("Amoy",),
    "goerli": ("Goerli",),
}
TV_CHAIN_RX = {k: re.compile("|".join(r"(?<![A-Za-z0-9])" + re.escape(a) + r"(?![A-Za-z0-9])" for a in v))
               for k, v in TV_CHAINS.items()}
# Words with two or more capitals that are not token labels.
TV_NOT_TICKERS = {"DAO", "ERC", "API", "URL", "ID", "EVM", "ABI", "JSON", "HTML", "CCIP", "NFT", "FAQ", "USD",
                  "L1", "L2", "TVL", "APY", "APR", "SDK", "RPC", "UI", "PR", "IO", "DEX", "CEX", "LP", "AMM",
                  "PDF", "CSV", "UTC", "ETA", "TBA", "N/A", "MCP", "AI", "OK", "CDN", "GitHub", "PoS", "PoW",
                  "DeFi", "TokenLock", "IPFS", "ENS", "OP"}
TV_TICKER_RE = re.compile(r"(?<![A-Za-z0-9])\$?([A-Za-z][A-Za-z0-9]{1,24})(?![A-Za-z0-9])")


def tv_canon(text) -> str:
    try:
        return gls_canon(text)                      # glshield: NFKC, invisible characters removed
    except NameError:
        return str(text)


def tv_format(chain: str) -> str:
    return "solana" if chain == "solana" else "evm"


def tv_norm(addr: str, fmt: str) -> str:
    return addr.lower() if fmt == "evm" else addr


def tv_claim(symbol, names, chain, address) -> dict:
    """Validate and normalise a claim. names: other labels the token goes by (its on-chain name())."""
    symbol = str(symbol or "").strip()
    if not re.fullmatch(r"[A-Za-z0-9.$_-]{1,16}", symbol):
        raise ValueError("bad symbol")
    chain = str(chain or "").strip().lower()
    if chain not in TV_CHAINS:
        raise ValueError("unknown chain")
    fmt = tv_format(chain)
    address = str(address or "").strip()
    if fmt == "evm" and not re.fullmatch(r"0x[0-9a-fA-F]{40}", address):
        raise ValueError("bad EVM address")
    if fmt == "solana" and not re.fullmatch(r"[1-9A-HJ-NP-Za-km-z]{32,44}", address):
        raise ValueError("bad Solana address")
    nm = []
    for n in list(names or [])[:6]:
        n = str(n).strip()
        if 2 <= len(n) <= 60:
            nm.append(n)
    return {"symbol": symbol, "names": nm, "chain": chain, "fmt": fmt, "address": tv_norm(address, fmt)}


def tv_page_text(raw: str, is_html: bool) -> str:
    """Visible text with each table row on one line (cells joined by ' | ')."""
    raw = str(raw or "")[:TV_MAX_RAW]
    if is_html:
        raw = re.sub(r"<t[dh](?:\s[^>]*)?>", " ", raw, flags=re.I)
        raw = re.sub(r"</t[dh]\s*>", " | ", raw, flags=re.I)
        try:
            raw = gls_html_text(raw)
        except NameError:
            raw = re.sub(r"<[^>]+>", " ", raw)
    text = tv_canon(raw)
    lines = [re.sub(r"[ \t\r\f\v]+", " ", ln).strip(" |") for ln in text.split("\n")]
    return "\n".join(ln for ln in lines if ln)


def tv_addresses(text: str, fmt: str) -> list:
    """(normalised address, start offset) for every address of the format, in order."""
    if fmt == "evm":
        return [(m.group(0).lower(), m.start()) for m in TV_EVM_RE.finditer(text)]
    out = []
    for m in TV_SOL_RE.finditer(text):
        s = m.group(0)
        if any(c.isdigit() for c in s) and any(c.isupper() for c in s) and any(c.islower() for c in s):
            out.append((s, m.start()))
    return out


def tv_lookalike(a: str, b: str, fmt: str) -> bool:
    """Same first 4 and last 4 characters (after 0x), different address: the address-poisoning shape."""
    if a == b:
        return False
    if fmt == "evm":
        a, b = a[2:], b[2:]
    return a[:4] == b[:4] and a[-4:] == b[-4:]


def tv_window(text: str, pos: int) -> tuple:
    """(line, window): the line holding pos, and that line plus the one before it."""
    start = text.rfind("\n", 0, pos) + 1
    end = text.find("\n", pos)
    end = len(text) if end < 0 else end
    line = text[start:end]
    prev_end = start - 1
    prev_start = text.rfind("\n", 0, max(prev_end, 0)) + 1 if prev_end > 0 else start
    prev = text[prev_start:prev_end] if prev_end > 0 else ""
    return line, (prev + "\n" + line) if prev else line


def tv_squash(s: str) -> str:
    return re.sub(r"[^a-z0-9]", "", s.lower())


def tv_label_hit(claim: dict, s: str) -> bool:
    sym = claim["symbol"].lstrip("$")
    if re.search(r"(?<![A-Za-z])\$?" + re.escape(sym) + r"(?![A-Za-z])", s, re.I):
        return True
    sq = tv_squash(s)
    return any(len(tv_squash(n)) >= 4 and tv_squash(n) in sq for n in claim["names"])


def tv_tickers(s: str, claim: dict) -> list:
    """Label-like words (two or more capitals) other than the claim's own and not chain names."""
    out = []
    sym = claim["symbol"].lstrip("$").lower()
    for m in TV_TICKER_RE.finditer(s):
        w = m.group(1)
        if sum(1 for c in w if c.isupper()) < 2 or w in TV_NOT_TICKERS or w.upper() in TV_NOT_TICKERS:
            continue
        if re.fullmatch(r"[0-9a-fA-F]+", w) and any(c.isdigit() for c in w):
            continue
        if sym in w.lower() or any(rx.fullmatch(w) for rx in TV_CHAIN_RX.values()):
            continue
        if any(tv_squash(w) in tv_squash(n) for n in claim["names"]):
            continue
        out.append(w)
    return out


def tv_chains_in(s: str) -> list:
    return sorted(k for k, rx in TV_CHAIN_RX.items() if rx.search(s))


def tv_label(claim: dict, line: str, window: str, page_has_label: bool) -> str:
    """'own' (the claim's label is beside the address), 'other' (another token's label is), or
    'page' (no label beside it, but the page is about this token), or 'none'. The address's own
    line decides first; the line before it only when the line itself carries no label."""
    for s in (line, window):
        s = TV_EVM_RE.sub(" ", s) if claim["fmt"] == "evm" else s
        if tv_label_hit(claim, s):
            return "own"
        if tv_tickers(s, claim):
            return "other"
    return "page" if page_has_label else "none"


def tv_chain(claim: dict, line: str, window: str, page_chains: list) -> str:
    """'own' (claimed chain named beside it), 'other' (only another chain named beside it),
    'page' (no chain beside it; the page names the claimed chain or no chain at all), 'none'.
    The address's own line decides first, as for labels."""
    for s in (line, window):
        near = tv_chains_in(s)
        if claim["chain"] in near:
            return "own"
        if near:
            return "other"
    if claim["chain"] in page_chains or not page_chains:
        return "page"
    return "none"


def tv_quote(line: str) -> str:
    q = re.sub(r"\s+", " ", line).strip()
    return q[:TV_MAX_QUOTE]


def tv_check_page(claim: dict, raw, is_html: bool) -> dict:
    """Evidence from one fetched page. Pure and deterministic."""
    if isinstance(raw, (bytes, bytearray)):
        raw = bytes(raw[:TV_MAX_RAW]).decode("utf-8", "replace")
    raw = str(raw or "")
    text = tv_page_text(raw, is_html)
    fmt, want = claim["fmt"], claim["address"]
    found = tv_addresses(text, fmt)
    page_label = tv_label_hit(claim, text)
    page_chains = tv_chains_in(text)
    distinct = sorted(set(a for a, _ in found))
    ev = {"chars": len(text), "n_addr": len(distinct), "found": "", "pos": -1, "label": "", "chain": "",
          "lookalike": False, "verdict": "UNVERIFIABLE", "reason": "NOT_PUBLISHED", "quote": ""}
    hits = [p for a, p in found if a == want]
    if hits:
        # Explicit labels beat page context: an occurrence labelled as this token wins; failing
        # that, one labelled as ANOTHER token makes it a mismatch, even if the address also appears
        # unlabelled elsewhere on the page.
        occ = []
        for p in hits:
            line, win = tv_window(text, p)
            occ.append((p, line, tv_label(claim, line, win, page_label), tv_chain(claim, line, win, page_chains)))
        rank = {"own": 0, "other": 1, "page": 2, "none": 3}
        crank = {"own": 0, "page": 1, "other": 2, "none": 3}
        p, line, lab, ch = sorted(occ, key=lambda o: (rank[o[2]], crank[o[3]], o[0]))[0]
        ev.update(found="text", pos=p, label=lab, chain=ch, quote=tv_quote(line))
        if lab in ("own", "page") and ch in ("own", "page"):
            ev.update(verdict="VERIFIED", reason="FOUND_WITH_LABEL" if lab == "own" else "FOUND_ON_TOKEN_PAGE")
        elif ch in ("other", "none") and lab in ("own", "page"):
            ev.update(verdict="MISMATCH", reason="OTHER_CHAIN")
        elif lab == "other":
            ev.update(verdict="MISMATCH", reason="LABELLED_OTHER_TOKEN")
        else:
            ev.update(verdict="UNVERIFIABLE", reason="FOUND_WITHOUT_LABEL")
        return ev
    # not in the visible text: is it hidden in markup (a link, an attribute)?
    in_markup = (want in raw.lower()) if fmt == "evm" else (want in raw)
    if in_markup:
        ev.update(found="markup", reason="MARKUP_ONLY")
    # a look-alike, or the address the project publishes for this token on this chain
    for a, p in found:
        if tv_lookalike(want, a, fmt):
            line, _ = tv_window(text, p)
            ev.update(lookalike=True, verdict="MISMATCH", reason="LOOKALIKE_PUBLISHED", quote=tv_quote(line), pos=p)
            return ev
    if in_markup:
        return ev
    for a, p in found:
        line, win = tv_window(text, p)
        lab, ch = tv_label(claim, line, win, page_label), tv_chain(claim, line, win, page_chains)
        if lab in ("own", "page") and ch in ("own", "page") and (lab == "own" or ch == "own" or len(distinct) == 1):
            ev.update(verdict="MISMATCH", reason="OTHER_ADDRESS_PUBLISHED", quote=tv_quote(line), pos=p,
                      label=lab, chain=ch)
            return ev
    return ev


def tv_combine(pages: list) -> dict:
    """One verdict from several pages: any MISMATCH wins (conservative), then VERIFIED, else UNVERIFIABLE."""
    for want in ("MISMATCH", "VERIFIED"):
        for i, pg in enumerate(pages):
            if pg.get("verdict") == want:
                return {"verdict": want, "reason": pg.get("reason", ""), "page": i, "quote": pg.get("quote", "")}
    reasons = [pg.get("reason", "") for pg in pages]
    order = ("MARKUP_ONLY", "FOUND_WITHOUT_LABEL", "NOT_PUBLISHED")
    reason = next((r for r in order if r in reasons), reasons[0] if reasons else "NO_PAGES")
    i = reasons.index(reason) if reason in reasons else -1
    return {"verdict": "UNVERIFIABLE", "reason": reason, "page": i, "quote": pages[i].get("quote", "") if i >= 0 else ""}


def tv_excerpt(claim: dict, texts: list, max_chars: int = 9000) -> str:
    """What the model is shown: for each page, every line holding an address of the claim's format,
    with the line before it, in page order, deduplicated. Deterministic; capped."""
    out = []
    for i, text in enumerate(texts):
        out.append("=== Source %d ===" % (i + 1))
        if not text:
            out.append("(the page could not be fetched)")
            continue
        seen = set()
        lines = text.split("\n")
        rx = TV_EVM_RE if claim["fmt"] == "evm" else TV_SOL_RE
        for j, ln in enumerate(lines):
            if rx.search(ln):
                for k in (j - 1, j):
                    if k >= 0 and k not in seen:
                        seen.add(k)
                        out.append(lines[k][:300])
        if not seen:
            out.append("(no addresses in this page's visible text)")
    s = "\n".join(out)
    return s if len(s) <= max_chars else s[:max_chars] + "\n[... cut ...]"
# ====================== tvcheck v1 (MIT) - end ======================
