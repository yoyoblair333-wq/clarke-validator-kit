# ====================== glnews v1.0 (MIT) - begin ======================
# "Did this real-world event happen?" for GenLayer Intelligent Contracts: a k-of-n, time-bounded,
# injection-shielded event oracle for DeFi circuit breakers. Needs glshield (inlined above it by
# build.py). Standard library only; `gl` is looked up only in gln_fetch, gln_llm and gln_run, so
# every other function runs and is unit-tested outside GenVM.
#
#   gln_run(ev, now_s)                    one call inside a contract: fetch, judge, corroborate, agree
#   gln_evaluate(ev, now_s, fetch, llm)   the same without consensus (tests pass fake fetch / llm)
#   gln_plan(ev, now_s)                   deterministic: which source URLs this event will read
#   gln_items(src, body, ev)              deterministic: one source's raw bytes -> dated, matching items
#   gln_verdict(rows, k, quorum)          deterministic: per-source labels -> the verdict
#
# Rule of the file (from glshield): the model LABELS one source at a time, code DECIDES.
#   * URLs are built from a fixed allow-list of hosts; no caller-supplied URL is ever fetched.
#   * Every item is dated by the source itself and kept only if its date is inside [t0, t1];
#     the window must be closed for `settle` seconds before anything is fetched.
#   * Items must name the subject (code match) before a model sees them; a source with no such
#     item is NO_EVIDENCE without a model call, so a non-event costs no inference.
#   * One model call per source: a poisoned source can move only its own label.
#   * Evidence quotes are copied by code from the item the model pointed at, never written by
#     the model, so a quote always exists verbatim in what every validator fetched.
#   * CONFIRMED needs k independent OPERATORS (two Wikipedia sources count once).
import json
import re
from datetime import datetime, timezone

GLN_VERSION = "1.0"
GLN_VERDICTS = ("CONFIRMED", "NOT_FOUND", "CONTRADICTED", "UNKNOWN")
GLN_LABELS = ("REPORTS", "DENIES", "NO_EVIDENCE")
GLN_EVENTS = {
    "EXPLOIT": "was exploited or hacked: an attacker stole or drained funds from it",
    "INSOLVENCY": "became insolvent: it halted or froze customer withdrawals, or filed for bankruptcy",
    "HALT": "was halted or paused: block production, minting/redemption, or deposits and withdrawals "
            "were stopped (a stop, not merely a delay or slowdown)",
    "DEPEG": "lost its peg: the stablecoin traded materially below its target value",
}
GLN_MAX_WINDOW = 8 * 86400          # an event window is at most 8 days
GLN_MIN_SETTLE = 3600               # the window must have closed at least this long ago
GLN_MAX_ITEMS = 20                  # items per source shown to the model
GLN_ITEM_CHARS = 360
GLN_MAX_BODY = 2_000_000

# ------------------------------------------------------------------ sources (allow-listed hosts)
# kind: how the bytes are parsed. op: the operator; k counts distinct operators.
# horizon: how far back (seconds before the fetch) the source can answer at all. None = archive.
# events: which event types the source is asked about (None = all).
GLN_SOURCES = (
    {"id": "hn", "kind": "hn", "op": "Y Combinator (Hacker News)", "horizon": None, "events": None},
    {"id": "wiki_ce", "kind": "wiki_ce", "op": "Wikimedia", "horizon": None, "events": None},
    {"id": "wiki_article", "kind": "wiki_article", "op": "Wikimedia", "horizon": None, "events": None},
    {"id": "defillama", "kind": "defillama", "op": "DefiLlama", "horizon": None, "events": ("EXPLOIT",)},
    {"id": "forum", "kind": "discourse", "op": "subject (official forum)", "horizon": None, "events": None},
    {"id": "status_coinbase", "kind": "statuspage", "op": "Coinbase", "horizon": 30 * 86400, "events": ("HALT", "INSOLVENCY", "DEPEG"),
     "url": "https://status.coinbase.com/api/v2/incidents.json"},
    {"id": "status_kraken", "kind": "statuspage", "op": "Kraken", "horizon": 30 * 86400, "events": ("HALT", "INSOLVENCY", "DEPEG"),
     "url": "https://status.kraken.com/api/v2/incidents.json"},
    {"id": "status_gemini", "kind": "statuspage", "op": "Gemini", "horizon": 30 * 86400, "events": ("HALT", "INSOLVENCY", "DEPEG"),
     "url": "https://status.gemini.com/api/v2/incidents.json"},
    {"id": "status_circle", "kind": "statuspage", "op": "Circle", "horizon": 30 * 86400, "events": ("HALT", "INSOLVENCY", "DEPEG"),
     "url": "https://status.circle.com/api/v2/incidents.json"},
    {"id": "status_paxos", "kind": "statuspage", "op": "Paxos", "horizon": 30 * 86400, "events": ("HALT", "INSOLVENCY", "DEPEG"),
     "url": "https://status.paxos.com/api/v2/incidents.json"},
    {"id": "rss_coindesk", "kind": "rss", "op": "CoinDesk", "horizon": 2 * 86400, "events": None,
     "url": "https://www.coindesk.com/arc/outboundfeeds/rss/"},
    {"id": "rss_cointelegraph", "kind": "rss", "op": "Cointelegraph", "horizon": 2 * 86400, "events": None,
     "url": "https://cointelegraph.com/rss"},
    {"id": "rss_decrypt", "kind": "rss", "op": "Decrypt", "horizon": 3 * 86400, "events": None,
     "url": "https://decrypt.co/feed"},
    {"id": "rss_theblock", "kind": "rss", "op": "The Block", "horizon": 2 * 86400, "events": None,
     "url": "https://www.theblock.co/rss.xml"},
)
GLN_FORUM_HOST_RE = re.compile(r"(?:[a-z0-9-]+\.)+[a-z]{2,}")
_GLN_MONTHS = ("January", "February", "March", "April", "May", "June", "July", "August", "September",
               "October", "November", "December")


def gln_iso(ts: int) -> str:
    return datetime.fromtimestamp(int(ts), timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def gln_parse_time(s) -> int:
    """Unix seconds from ISO-8601 (Z or offset, optional fraction), RFC 822 (RSS pubDate) or digits.
    -1 if it cannot be read. Pure."""
    s = str(s or "").strip()
    if re.fullmatch(r"\d{9,11}", s):
        return int(s)
    m = re.fullmatch(r"(\d{4})-(\d\d)-(\d\d)(?:[T ](\d\d):(\d\d)(?::(\d\d)(?:\.\d+)?)?)?\s*(Z|[+-]\d\d:?\d\d)?", s)
    if m:
        y, mo, d = int(m.group(1)), int(m.group(2)), int(m.group(3))
        hh, mm, ss = int(m.group(4) or 0), int(m.group(5) or 0), int(m.group(6) or 0)
        off = 0
        z = m.group(7)
        if z and z != "Z":
            sign = -1 if z[0] == "-" else 1
            z = z[1:].replace(":", "")
            off = sign * (int(z[:2]) * 3600 + int(z[2:]) * 60)
        try:
            return int(datetime(y, mo, d, hh, mm, ss, tzinfo=timezone.utc).timestamp()) - off
        except ValueError:
            return -1
    m = re.fullmatch(r"(?:[A-Za-z]{3},\s*)?(\d{1,2})\s+([A-Za-z]{3})[a-z]*\s+(\d{4})\s+(\d\d):(\d\d)(?::(\d\d))?\s*(GMT|UTC|UT|Z|[+-]\d{4})?", s)
    if m:
        mons = [x[:3].lower() for x in _GLN_MONTHS]
        if m.group(2).lower() not in mons:
            return -1
        mo = mons.index(m.group(2).lower()) + 1
        off = 0
        z = m.group(7) or "GMT"
        if z[0] in "+-":
            off = (-1 if z[0] == "-" else 1) * (int(z[1:3]) * 3600 + int(z[3:5]) * 60)
        try:
            return int(datetime(int(m.group(3)), mo, int(m.group(1)), int(m.group(4)), int(m.group(5)),
                                int(m.group(6) or 0), tzinfo=timezone.utc).timestamp()) - off
        except ValueError:
            return -1
    return -1


# ------------------------------------------------------------------ event spec

def gln_event(subject: str, event: str, t0, t1, aliases=(), wiki: str = "", forum: str = "",
              k: int = 2, quorum: int = 2, settle: int = 6 * 3600) -> dict:
    """Validate and normalise an event spec. Raises ValueError. Pure."""
    subject = re.sub(r"\s+", " ", str(subject or "")).strip()
    if not 2 <= len(subject) <= 60 or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9 .&'()+-]*", subject):
        raise ValueError("subject: 2-60 characters, letters, digits and . & ' ( ) + -")
    if event not in GLN_EVENTS:
        raise ValueError("event must be one of " + ", ".join(GLN_EVENTS))
    a = gln_parse_time(t0) if not isinstance(t0, int) else t0
    b = gln_parse_time(t1) if not isinstance(t1, int) else t1
    if a < 0 or b < 0 or not a < b:
        raise ValueError("window: t0 < t1 required")
    if b - a > GLN_MAX_WINDOW:
        raise ValueError("window: at most 8 days")
    names = [subject]
    for x in aliases or ():
        x = re.sub(r"\s+", " ", str(x)).strip()
        if 2 <= len(x) <= 40 and re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9 .&'()+-]*", x) and x not in names:
            names.append(x)
    if len(names) > 6:
        raise ValueError("at most 5 aliases")
    wiki = str(wiki or "").strip()
    if wiki and not re.fullmatch(r"[^|#<>\[\]{}]{1,100}", wiki):
        raise ValueError("wiki: a plain article title")
    forum = str(forum or "").strip().lower()
    if forum and not GLN_FORUM_HOST_RE.fullmatch(forum):
        raise ValueError("forum: a bare host name")
    if not 1 <= int(k) <= 5 or not 1 <= int(quorum) <= 8:
        raise ValueError("k 1-5, quorum 1-8")
    if int(settle) < GLN_MIN_SETTLE:
        raise ValueError("settle: at least 3600 seconds")
    return {"subject": subject, "event": event, "t0": a, "t1": b, "aliases": names, "wiki": wiki,
            "forum": forum, "k": int(k), "quorum": int(quorum), "settle": int(settle)}


def gln_alias_rx(names):
    """Word-bounded match. An alias of 2-5 characters in capitals (FTX, UST, DAI) is matched
    case-sensitively so 'dai' or 'ust' in ordinary words never count."""
    parts = []
    for n in names:
        p = re.escape(n).replace(r"\ ", r"[\s-]+")
        if len(n) <= 5 and n.upper() == n:
            parts.append(r"(?-i:(?<![A-Za-z0-9])%s(?![A-Za-z0-9]))" % p)
        else:
            parts.append(r"(?<![A-Za-z0-9])%s(?![A-Za-z0-9])" % p)
    return re.compile("|".join(parts), re.I)


# ------------------------------------------------------------------ plan: which URLs

def _gln_q(s: str) -> str:
    out = []
    for ch in str(s):
        if ch.isalnum() and ord(ch) < 128 or ch in "-._~":
            out.append(ch)
        else:
            out.extend("%%%02X" % b for b in ch.encode("utf-8"))
    return "".join(out)


def gln_days(t0: int, t1: int) -> list:
    """Calendar days (UTC) touched by the window, oldest first, as (year, month, day)."""
    out = []
    d = (t0 // 86400) * 86400
    while d <= t1:
        x = datetime.fromtimestamp(d, timezone.utc)
        out.append((x.year, x.month, x.day))
        d += 86400
    return out


def gln_plan(ev: dict, now_s: int) -> list:
    """Deterministic list of {"id", "kind", "op", "urls"} this event reads, or [] when the window is
    not settled. Sources that cannot answer for the window (an RSS feed for last year, a status page
    for an exploit) are left out here, before anything is fetched."""
    if now_s < ev["t1"] + ev["settle"]:
        return []
    plan = []
    for s in GLN_SOURCES:
        if s["events"] is not None and ev["event"] not in s["events"]:
            continue
        if s["horizon"] is not None and ev["t0"] < now_s - s["horizon"]:
            continue
        kind = s["kind"]
        if kind == "hn":
            urls = ["https://hn.algolia.com/api/v1/search_by_date?query=%s&tags=story&hitsPerPage=100"
                    "&typoTolerance=false&numericFilters=created_at_i%%3E%d,created_at_i%%3C%d"
                    "&attributesToRetrieve=title,url,created_at_i&attributesToHighlight=none"
                    % (_gln_q(n), ev["t0"] - 1, ev["t1"] + 1) for n in ev["aliases"][:2]]
        elif kind == "wiki_ce":
            titles = "|".join("Portal:Current_events/%d_%s_%d" % (y, _GLN_MONTHS[m - 1], d)
                              for y, m, d in gln_days(ev["t0"], ev["t1"]))
            urls = ["https://en.wikipedia.org/w/api.php?action=query&format=json&formatversion=2"
                    "&prop=revisions&rvprop=content&rvslots=main&titles=" + _gln_q(titles)]
        elif kind == "wiki_article":
            if not ev["wiki"]:
                continue
            urls = ["https://en.wikipedia.org/w/api.php?action=query&format=json&formatversion=2&prop=revisions"
                    "&rvprop=ids%%7Ctimestamp%%7Ccontent&rvslots=main&rvlimit=1&rvdir=older&redirects=1"
                    "&rvstart=%s&titles=%s" % (gln_iso(t), _gln_q(ev["wiki"].replace(" ", "_")))
                    for t in (ev["t0"], ev["t1"])]
        elif kind == "defillama":
            urls = ["https://api.llama.fi/hacks"]
        elif kind == "discourse":
            if not ev["forum"]:
                continue
            a = datetime.fromtimestamp(ev["t0"] - 86400, timezone.utc).strftime("%Y-%m-%d")
            b = datetime.fromtimestamp(ev["t1"] + 86400, timezone.utc).strftime("%Y-%m-%d")
            urls = ["https://%s/search.json?q=%s" % (ev["forum"], _gln_q("%s after:%s before:%s" % (n, a, b)))
                    for n in ev["aliases"][:1]]
        else:
            urls = [s["url"]]
        plan.append({"id": s["id"], "kind": kind, "op": s["op"] if s["id"] != "forum" else "%s (official forum)" % ev["subject"],
                     "urls": urls})
    return plan


# ------------------------------------------------------------------ parsing: bytes -> items

def _gln_text(b) -> str:
    if isinstance(b, (bytes, bytearray)):
        return bytes(b[:GLN_MAX_BODY]).decode("utf-8", "replace")
    return str(b or "")[:GLN_MAX_BODY]


def _gln_json(b):
    try:
        return json.loads(_gln_text(b))
    except Exception:
        return None


_GLN_WIKI_REF = re.compile(r"<ref[^>/]*/>|<ref[^>]*>.*?</ref>", re.S | re.I)


def gln_wikitext(s: str) -> str:
    """Wikitext line -> plain text (deterministic, lossy): refs, templates, files, link targets and
    external URLs dropped; '''bold''' marks removed. The source name in [url (AP)] is kept."""
    s = _GLN_WIKI_REF.sub(" ", s)
    for _ in range(3):
        s = re.sub(r"\{\{[^{}]*\}\}", " ", s)
    s = re.sub(r"\[\[(?:File|Image|Category):[^\]]*\]\]", " ", s, flags=re.I)
    s = re.sub(r"\[\[(?:[^\]|]*\|)?([^\]]*)\]\]", r"\1", s)
    s = re.sub(r"\[https?://\S+\s+([^\]]*)\]", r"[\1]", s)
    s = re.sub(r"\[https?://\S+\]", " ", s)
    s = s.replace("'''", "").replace("''", "")
    s = re.sub(r"<[^>]{0,200}>", " ", s)
    return re.sub(r"\s+", " ", s).strip(" *:#")


def _gln_rss_field(it: str, tag: str) -> str:
    m = re.search(r"<%s\b[^>]*>(.*?)</%s>" % (tag, tag), it, re.S | re.I)
    if not m:
        return ""
    v = m.group(1).strip()
    c = re.fullmatch(r"<!\[CDATA\[(.*?)\]\]>", v, re.S)
    return c.group(1) if c else v


def gln_raw_items(kind: str, bodies: list, ev: dict) -> dict:
    """Bytes of one source -> {"ok", "items": [(ts, text)], "oldest", "note"}. Pure. `ok` False means
    the source did not answer usefully (non-JSON, an error page, a missing article)."""
    out = {"ok": False, "items": [], "oldest": None, "note": ""}
    if not bodies or any(b is None for b in bodies):
        out["note"] = "FETCH_FAILED"
        return out
    items = []
    if kind == "hn":
        for b in bodies:
            j = _gln_json(b)
            if not isinstance(j, dict) or not isinstance(j.get("hits"), list):
                out["note"] = "BAD_PAYLOAD"
                return out
            for h in j["hits"]:
                if isinstance(h, dict) and isinstance(h.get("created_at_i"), int) and isinstance(h.get("title"), str):
                    dom = re.match(r"https?://(?:www\.)?([^/:?#]+)", str(h.get("url") or ""))
                    items.append((h["created_at_i"], h["title"] + (" (%s)" % dom.group(1) if dom else "")))
        out["oldest"] = 0                                   # an archive: covers any past window
    elif kind == "wiki_ce":
        j = _gln_json(bodies[0])
        pages = (j or {}).get("query", {}).get("pages") if isinstance(j, dict) else None
        if not isinstance(pages, list):
            out["note"] = "BAD_PAYLOAD"
            return out
        for p in pages:
            m = re.fullmatch(r"Portal:Current events/(\d{4}) ([A-Za-z]+) (\d{1,2})", str(p.get("title", "")))
            revs = p.get("revisions") or []
            if not m or not revs or m.group(2) not in _GLN_MONTHS:
                continue
            day = int(datetime(int(m.group(1)), _GLN_MONTHS.index(m.group(2)) + 1, int(m.group(3)),
                               12, tzinfo=timezone.utc).timestamp())   # a day page is dated at its noon
            txt = str(((revs[0].get("slots") or {}).get("main") or {}).get("content", ""))
            for line in txt.split("\n"):
                if line.startswith("*"):
                    t = gln_wikitext(line)
                    if len(t) > 25:
                        items.append((day, t))
        out["oldest"] = 0
    elif kind == "wiki_article":
        texts = []
        for b in bodies:
            j = _gln_json(b)
            pages = (j or {}).get("query", {}).get("pages") if isinstance(j, dict) else None
            if not isinstance(pages, list) or not pages or pages[0].get("missing"):
                out["note"] = "NO_ARTICLE"
                return out
            revs = pages[0].get("revisions") or []
            texts.append(str(((revs[0].get("slots") or {}).get("main") or {}).get("content", "")) if revs else "")
        before = set(gln_wikitext(x) for x in re.split(r"\n|(?<=\.)\s+(?=[A-Z])", texts[0]))
        mid = (ev["t0"] + ev["t1"]) // 2                     # added during the window: dated inside it
        seen = set()
        for x in re.split(r"\n|(?<=\.)\s+(?=[A-Z])", texts[1]):
            t = gln_wikitext(x)
            if len(t) > 30 and t not in before and t not in seen:
                seen.add(t)
                items.append((mid, t))
        out["oldest"] = 0
    elif kind == "defillama":
        j = _gln_json(bodies[0])
        if not isinstance(j, list):
            out["note"] = "BAD_PAYLOAD"
            return out
        for h in j:
            if isinstance(h, dict) and isinstance(h.get("date"), int) and isinstance(h.get("name"), str):
                txt = "%s: %s exploit (%s). %s" % (h["name"], h.get("classification") or "", h.get("technique") or "",
                                                     str(h.get("description") or "")[:240])
                items.append((h["date"] + 43200, txt))      # DefiLlama dates are UTC days; dated at noon
        out["oldest"] = 0
    elif kind == "discourse":
        j = _gln_json(bodies[0])
        if not isinstance(j, dict) or not ("posts" in j or "topics" in j or "grouped_search_result" in j):
            out["note"] = "BAD_PAYLOAD"
            return out
        titles = {t.get("id"): str(t.get("title") or "") for t in (j.get("topics") or []) if isinstance(t, dict)}
        for p in j.get("posts") or []:
            if isinstance(p, dict):
                items.append((gln_parse_time(p.get("created_at")),
                              "%s: %s" % (titles.get(p.get("topic_id"), ""), str(p.get("blurb") or ""))))
        out["oldest"] = 0
    elif kind == "statuspage":
        j = _gln_json(bodies[0])
        inc = j.get("incidents") if isinstance(j, dict) else None
        if not isinstance(inc, list):
            out["note"] = "BAD_PAYLOAD"
            return out
        oldest = None
        for i in inc:
            if not isinstance(i, dict):
                continue
            ts = gln_parse_time(i.get("created_at"))
            oldest = ts if oldest is None or 0 <= ts < oldest else oldest
            ups = [u for u in (i.get("incident_updates") or []) if isinstance(u, dict)]
            first = str(ups[-1].get("body") or "") if ups else ""
            items.append((ts, "%s [impact: %s] %s" % (i.get("name") or "", i.get("impact") or "", first[:300])))
        out["oldest"] = oldest if len(inc) >= 50 else 0      # a short list is the whole history
    elif kind == "rss":
        x = _gln_text(bodies[0])
        its = re.findall(r"<item\b[^>]*>(.*?)</item>", x, re.S | re.I)
        if not its and not re.search(r"<rss\b|<channel\b", x[:2000], re.I):
            out["note"] = "BAD_PAYLOAD"
            return out
        oldest = None
        for it in its:
            ts = gln_parse_time(_gln_rss_field(it, "pubDate"))
            oldest = ts if oldest is None or 0 <= ts < oldest else oldest
            items.append((ts, "%s. %s" % (_gln_rss_field(it, "title"), _gln_rss_field(it, "description")[:400])))
        out["oldest"] = oldest
    else:
        out["note"] = "UNKNOWN_KIND"
        return out
    out["ok"] = True
    out["items"] = items
    return out


_GLN_AMOUNT = re.compile(r"(?:US)?\$\s?\d[\d,.]*\s*(?:[kKmMbB]n?|million|billion|thousand)?\b|\b\d[\d,.]*\s*(?:million|billion)\s+(?:dollars|USD)\b"
                         r"|\bUSD\s?\d[\d,.]*\s*(?:[kKmMbB]n?|million|billion)?\b", re.I)


def gln_clean(text: str) -> str:
    """One item -> what the model sees and what a quote may contain: glshield's deterministic
    sanitiser (hidden HTML, invisible Unicode, instruction-like sentences), then dollar amounts
    replaced by [amount] (glnews never outputs value figures), capped."""
    t = gls_sanitize(text, html=None, max_chars=4000, reserved=("label", "evidence"))["text"]
    t = _GLN_AMOUNT.sub("[amount]", t)
    t = re.sub(r"\s+", " ", t).strip()
    return t[:GLN_ITEM_CHARS]


def gln_items(src: dict, bodies: list, ev: dict) -> dict:
    """One source's bytes -> {"ok", "covered", "items": [(ts, clean text)], "note", "matched"}.
    Keeps items dated inside [t0, t1] that name the subject (every added line of the subject's own
    Wikipedia article counts: the page is about it, and its sentences often say "the company"), cleaned, de-duplicated, newest first,
    at most GLN_MAX_ITEMS. `covered` is False when the source's own history starts after t0, so it
    cannot say the event did NOT happen (it may still report it). Pure and deterministic."""
    r = gln_raw_items(src["kind"], bodies, ev)
    res = {"ok": r["ok"], "covered": False, "items": [], "note": r["note"], "matched": 0}
    if not r["ok"]:
        return res
    res["covered"] = r["oldest"] is not None and 0 <= r["oldest"] <= ev["t0"]
    rx = gln_alias_rx(ev["aliases"])
    keep, seen = [], set()
    for ts, txt in r["items"]:
        if not ev["t0"] <= ts <= ev["t1"]:
            continue
        c = gln_clean(txt)
        if not c or c in seen or (src["kind"] != "wiki_article" and not rx.search(c)):
            continue
        seen.add(c)
        keep.append((ts, c))
    keep.sort(key=lambda x: (-x[0], x[1]))
    res["matched"] = len(keep)
    res["items"] = keep[:GLN_MAX_ITEMS]
    return res


# ------------------------------------------------------------------ judging one source

def gln_task(ev: dict, src: dict) -> str:
    return ("Event under test: %s %s, at some time between %s and %s UTC. The data is a numbered list of "
            "dated items from %s. Label what THIS source reports. REPORTS: at least one item states as fact "
            "that this event happened to %s in that period (not a rumour, a question, a warning about risk, "
            "a denial, a test, or something that happened to a different project or token). DENIES: an item "
            "states that it did not happen (for example an official denial) and no item reports it. "
            "NO_EVIDENCE: anything else. evidence: the number of the one item that best supports REPORTS or "
            "DENIES, or 0 for NO_EVIDENCE."
            % (ev["subject"], GLN_EVENTS[ev["event"]], gln_iso(ev["t0"]), gln_iso(ev["t1"]), src["op"], ev["subject"]))


def gln_numbered(items: list) -> str:
    return "\n".join("[%d] (%s) %s" % (i + 1, gln_iso(ts)[:16].replace("T", " "), t) for i, (ts, t) in enumerate(items))


def gln_judge(ev: dict, src: dict, got: dict, llm=None) -> dict:
    """One source -> its row. No model call unless the source has matching items. The model's
    evidence index must point at an item that names the subject; the quote is that item, copied by
    code. A failed or invalid model reply makes the row UNAVAILABLE (never a label)."""
    row = {"id": src["id"], "op": src["op"], "label": "UNAVAILABLE", "covered": got["covered"],
           "n": len(got["items"]), "quote": "", "at": "", "note": got["note"]}
    if not got["ok"]:
        return row
    if not got["items"]:
        row["label"] = "NO_EVIDENCE"
        return row
    schema = {"label": GLN_LABELS, "evidence": {"type": "int", "lo": 0, "hi": len(got["items"])}}
    r = gls_ask(gln_task(ev, src), gln_numbered(got["items"]), schema, llm, html=False,
                source="the news source " + src["op"])
    if r["status"] != "OK":
        row["note"] = r["status"] + ("" if not r["flags"] else ":" + ",".join(r["flags"][:3]))
        return row
    lab, k = r["answer"]["label"], r["answer"]["evidence"]
    if lab != "NO_EVIDENCE":
        if not 1 <= k <= len(got["items"]):
            row["note"] = "NO_EVIDENCE_INDEX"
            return row
        ts, txt = got["items"][k - 1]
        row["quote"], row["at"] = txt[:240], gln_iso(ts)
    row["label"] = lab
    return row


# ------------------------------------------------------------------ the decision

def gln_verdict(rows: list, k: int = 2, quorum: int = 2) -> dict:
    """Per-source rows -> {"verdict", "reason", "reports", "denies", "answered"}. Pure.
    Counts distinct operators. A source that does not cover the window counts only if it REPORTS.
      CONFIRMED     >= k operators report it, and more operators report than deny
      CONTRADICTED  at least one operator denies and no fewer deny than report
      UNKNOWN       fewer than `quorum` operators could answer, or 1..k-1 operators report it
                    (uncorroborated: never an alarm on one source)
      NOT_FOUND     >= quorum operators answered and none reports or denies"""
    rep, den, ans = set(), set(), set()
    for r in rows:
        if r["label"] == "UNAVAILABLE":
            continue
        if r["label"] == "REPORTS":
            rep.add(r["op"])
        elif r["label"] == "DENIES" and r["covered"]:
            den.add(r["op"])
        if r["covered"] or r["label"] == "REPORTS":
            ans.add(r["op"])
    den -= rep          # an operator with one source reporting and another denying counts as reporting
    out = {"reports": len(rep), "denies": len(den), "answered": len(ans)}
    if len(rep) >= k and len(rep) > len(den):
        return dict(out, verdict="CONFIRMED", reason="CORROBORATED")
    if den and len(den) >= len(rep):
        return dict(out, verdict="CONTRADICTED", reason="DENIED")
    if len(ans) < quorum:
        return dict(out, verdict="UNKNOWN", reason="TOO_FEW_SOURCES")
    if rep:
        return dict(out, verdict="UNKNOWN", reason="UNCORROBORATED")
    return dict(out, verdict="NOT_FOUND", reason="NO_REPORT")


def gln_evaluate(ev: dict, now_s: int, fetch, llm=None) -> dict:
    """Plan, fetch (fetch(url) -> bytes, or None on failure), parse, judge, decide. Returns
    {"verdict", "reason", "reports", "denies", "answered", "sources": [...rows]}."""
    if now_s < ev["t1"] + ev["settle"]:
        return {"verdict": "UNKNOWN", "reason": "WINDOW_OPEN", "reports": 0, "denies": 0, "answered": 0, "sources": []}
    rows = []
    for src in gln_plan(ev, now_s):
        bodies = [fetch(u) for u in src["urls"]]
        rows.append(gln_judge(ev, src, gln_items(src, bodies, ev), llm))
    v = gln_verdict(rows, ev["k"], ev["quorum"])
    v["sources"] = rows
    return v


def gln_agree(leader, mine) -> bool:
    """Equivalence: the same verdict, and every quote the leader cites was seen verbatim by this
    validator in the same source (a leader cannot invent evidence). Labels of single sources may
    differ between models; the verdict and the evidence may not."""
    if not isinstance(leader, dict) or not isinstance(mine, dict):
        return False
    if leader.get("verdict") not in GLN_VERDICTS or leader.get("verdict") != mine.get("verdict"):
        return False
    seen = mine.get("_seen") or {}
    for r in leader.get("sources") or []:
        q = r.get("quote") if isinstance(r, dict) else None
        if q and q not in seen.get(r.get("id"), ()):
            return False
    return True


def gln_fetch(url: str):
    """GET, body bytes for a 2xx answer, otherwise None (a refusal is never evidence)."""
    try:
        r = gl.nondet.web.get(url)
    except Exception:
        return None
    if not 200 <= int(r.status) < 300:
        return None
    return bytes(r.body or b"")[:GLN_MAX_BODY]


def gln_run(ev: dict, now_s: int, fetch=None) -> dict:
    """Consensus on one event question. `fetch` lets a contract replay captured payloads (audit)."""
    urls = [u for src in gln_plan(ev, now_s) for u in src["urls"]]

    def leader() -> dict:
        pages = {u: (gln_fetch(u) if fetch is None else fetch(u)) for u in urls}
        return gln_evaluate(ev, now_s, pages.get, None)

    def validator(leader_res) -> bool:
        if not isinstance(leader_res, gl.vm.Return):
            return False
        pages = {u: (gln_fetch(u) if fetch is None else fetch(u)) for u in urls}
        return gln_agree(leader_res.calldata, _gln_with_seen(ev, now_s, pages.get))

    return gl.vm.run_nondet_unsafe(leader, validator)


def _gln_with_seen(ev: dict, now_s: int, get) -> dict:
    """gln_evaluate plus, per source, every cleaned item text this node saw (validator side only)."""
    if now_s < ev["t1"] + ev["settle"]:
        return gln_evaluate(ev, now_s, get, None)
    rows, seen = [], {}
    for src in gln_plan(ev, now_s):
        got = gln_items(src, [get(u) for u in src["urls"]], ev)
        seen[src["id"]] = [t[:240] for _, t in got["items"]]
        rows.append(gln_judge(ev, src, got, None))
    v = gln_verdict(rows, ev["k"], ev["quorum"])
    v["sources"] = rows
    v["_seen"] = seen
    return v
# ======================= glnews v1.0 (MIT) - end =======================
