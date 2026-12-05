# ==================== glmultisource v1.0 (MIT) - begin ====================
# Independent evidence channels for GenLayer juries. Every seat (leader and each validator) draws
# its own order over a pinned list of evidence channels from a private nonce, walks it with a fixed
# fall-through rule, and votes on the outcome its own evidence gives. Standard library only, plus
# glshield (sanitise, fence, strict reply) and glevidence (fetch, sha256, CID), which the build
# inlines above this block. Nothing here touches `gl` except gms_fetch_live / gms_ask_live, so the
# rest runs and is unit-tested outside GenVM.
#
#   gms_cutoff(deadline)                      "YYYY-MM-DD" -> (deadline + 1 day)T04:59:59Z (end of day, US EST)
#   gms_check_sources(sources, cutoff)        the pinned list: one https URL per channel, allow-listed hosts
#   gms_order(qid, arm, nonce, channels)      a seat's seeded order (single arm: Wikipedia only)
#   gms_collect(ch, url, cutoff, fetch, att)  fetch + date filter + plain text for one channel, or GmsFail
#   gms_seat(...)                              one seat's walk: failed source -> next; all fail -> NO_EVIDENCE
#   gms_leader_ok / gms_agree                  the validator rule
#
# Passage selection (gms_select) is adapted from research/prediction-market-resolution's pmr_select.
import datetime
import hashlib
import json
import re
import secrets

GMS_VERSION = "1.0"
GMS_CHANNELS = ("wikipedia", "wikidata", "wikinews", "espn")
GMS_PREFIX = {
    "wikipedia": "https://en.wikipedia.org/w/api.php?",
    "wikidata": "https://www.wikidata.org/w/api.php?",
    "wikinews": "https://en.wikinews.org/w/api.php?",
    "espn": "https://site.api.espn.com/apis/site/v2/sports/",
}
GMS_LABEL = {"wikipedia": "Wikipedia", "wikidata": "Wikidata", "wikinews": "Wikinews",
             "espn": "ESPN scoreboard API (official league results feed)"}
GMS_ARMS = ("multi", "single")
GMS_DECISIVE = ("YES", "NO", "INVALID")
GMS_OUTCOMES = ("YES", "NO", "INVALID", "UNKNOWN")
GMS_SCHEMA = {"outcome": GMS_OUTCOMES, "basis": ("EXPLICIT", "INFERRED", "NONE")}
GMS_EVIDENCE_CHARS = 6000
GMS_LEAD_CHARS = 1200
GMS_MAX_TS = 12
GMS_MAX_LABELS = 50
GMS_STOP = frozenset("the a an of in on at to by for and or is be will was were who what which with from as "
                     "any this that it its than into over after before during between does do did has have had "
                     "yes no market resolve resolves resolved".split())
_GMS_MONTHS = {m: i + 1 for i, m in enumerate(
    "january february march april may june july august september october november december".split())}


class GmsFail(Exception):
    def __init__(self, code: str):
        super().__init__(code)
        self.code = code


# ------------------------------------------------------------------ 1. dates and the pinned list

def gms_cutoff(deadline: str) -> str:
    d = datetime.date.fromisoformat(str(deadline)[:10])
    return (d + datetime.timedelta(days=1)).isoformat() + "T04:59:59Z"


def gms_iso(ts: str) -> str:
    """Normalise an ISO-8601 UTC time to YYYY-MM-DDTHH:MM:SSZ ('' if it cannot be read)."""
    m = re.fullmatch(r"(\d{4}-\d{2}-\d{2})T(\d{2}):(\d{2})(?::(\d{2}))?(?:\.\d+)?Z", str(ts or "").strip())
    if not m:
        return ""
    return "%sT%s:%s:%sZ" % (m.group(1), m.group(2), m.group(3), m.group(4) or "00")


def gms_day_end(y: int, mo: int, d: int) -> str:
    """A calendar day as its last second in US EST, so 'published on day D' <= cutoff iff D <= deadline."""
    day = datetime.date(int(y), int(mo), int(d))
    return (day + datetime.timedelta(days=1)).isoformat() + "T04:59:59Z"


def gms_rvstart(cutoff: str) -> str:
    return "rvstart=" + cutoff.replace(":", "%3A")


def gms_check_sources(sources, cutoff: str) -> list:
    """The per-market pinned list: 1-4 entries {"ch", "url"}, one per channel, each URL under its channel's
    allow-listed prefix; revision queries must ask for the revision as of the cutoff."""
    if not isinstance(sources, list) or not 1 <= len(sources) <= len(GMS_CHANNELS):
        raise ValueError("1-4 sources")
    seen = []
    for s in sources:
        if not isinstance(s, dict) or set(s) != {"ch", "url"} or s["ch"] not in GMS_CHANNELS or s["ch"] in seen:
            raise ValueError("each source is {ch, url} with a distinct known channel")
        u = s["url"]
        if not isinstance(u, str) or len(u) > 1500 or not u.startswith(GMS_PREFIX[s["ch"]]) or re.search(r"\s", u):
            raise ValueError("source url outside its channel's pinned prefix")
        if s["ch"] in ("wikipedia", "wikidata") and (gms_rvstart(cutoff) not in u or "rvdir=older" not in u):
            raise ValueError("revision query must be as of the cutoff")
        seen.append(s["ch"])
    return seen


def gms_order(qid: str, arm: str, nonce: str, channels) -> list:
    """A seat's order over the channels: sorted by sha256(seed|channel), seed = sha256(tag|qid|arm|nonce).
    The single-source arm always uses Wikipedia alone."""
    if arm == "single":
        return ["wikipedia"]
    seed = hashlib.sha256(("glmultisource/1|%s|%s|%s" % (qid, arm, nonce)).encode("utf-8")).hexdigest()
    return sorted(channels, key=lambda c: hashlib.sha256((seed + "|" + c).encode("utf-8")).hexdigest())


# ------------------------------------------------------------------ 2. text helpers

def gms_wikitext_plain(s: str) -> str:
    """Deterministic, rough wikitext -> prose: comments, references, templates (infoboxes included),
    tables, files and categories dropped; links and external links reduced to their text."""
    s = str(s or "")
    s = re.sub(r"<!--.*?-->", "", s, flags=re.S)
    s = re.sub(r"<ref[^>]*/\s*>", "", s, flags=re.I)
    s = re.sub(r"<ref[^>]*>.*?</ref\s*>", "", s, flags=re.S | re.I)
    for _ in range(16):
        n = re.sub(r"\{\{[^{}]*\}\}", "", s)
        if n == s:
            break
        s = n
    for _ in range(4):
        n = re.sub(r"\{\|(?:(?!\{\|).)*?\|\}", "", s, flags=re.S)
        if n == s:
            break
        s = n
    s = re.sub(r"\[\[(?:File|Image|Category):(?:[^\[\]]|\[\[[^\[\]]*\]\])*\]\]", "", s, flags=re.I)
    s = re.sub(r"\[\[[^\]|]*\|([^\]]*)\]\]", r"\1", s)
    s = re.sub(r"\[\[([^\]]*)\]\]", r"\1", s)
    s = re.sub(r"\[https?://[^\s\]]+ ([^\]]*)\]", r"\1", s)
    s = re.sub(r"\[https?://[^\]]*\]", "", s)
    s = re.sub(r"'{2,}", "", s)
    s = re.sub(r"<[^>]{0,200}>", "", s)
    s = re.sub(r"^=+\s*(.*?)\s*=+\s*$", r"\1", s, flags=re.M)
    s = re.sub(r"^[ \t]*[*#:;]+[ \t]*", "", s, flags=re.M)
    s = re.sub(r"[ \t]+", " ", s)
    s = re.sub(r"\n\s*\n\s*(\n\s*)+", "\n\n", s)
    return s.strip()


def gms_words(text: str) -> list:
    return [w for w in re.findall(r"[a-z0-9]+", gls_canon(text).casefold()) if len(w) > 2 and w not in GMS_STOP]


def gms_select(text: str, query: str, budget: int = GMS_EVIDENCE_CHARS) -> str:
    """Deterministic passage selection (from pmr_select): the lead, then the paragraphs sharing the most
    distinct query words (ties: earlier first), in page order, within `budget` characters."""
    text = gls_canon(text)
    if len(text) <= budget:
        return text
    paras = [p.strip() for p in re.split(r"\n\s*\n|\n", text) if p.strip()]
    q = set(gms_words(query))
    lead, used = [], 0
    for i, p in enumerate(paras):
        if used >= GMS_LEAD_CHARS:
            break
        lead.append(i)
        used += len(p) + 2
    scored = sorted(((-len(q & set(gms_words(p))), i) for i, p in enumerate(paras) if i not in lead))
    keep = set(lead)
    for neg, i in scored:
        if neg == 0:
            break
        if used + len(paras[i]) + 2 > budget:
            continue
        keep.add(i)
        used += len(paras[i]) + 2
    return "\n\n".join(paras[i][:budget] for i in sorted(keep))[:budget]


# ------------------------------------------------------------------ 3. channel parsers (deterministic)

def _gms_json(body: bytes):
    try:
        return json.loads(bytes(body or b"").decode("utf-8", "replace"))
    except Exception:
        raise GmsFail("UNPARSEABLE")


def gms_one_revision(body: bytes, cutoff: str) -> dict:
    """MediaWiki `prop=revisions&rvlimit=1&rvdir=older&rvstart=cutoff` -> the page and its revision."""
    j = _gms_json(body)
    pages = ((j.get("query") or {}).get("pages") or []) if isinstance(j, dict) else []
    if not pages or not isinstance(pages[0], dict) or pages[0].get("missing") or not pages[0].get("revisions"):
        raise GmsFail("NO_REVISION")
    p = pages[0]
    r = p["revisions"][0]
    ts = gms_iso(r.get("timestamp"))
    if not ts:
        raise GmsFail("NO_TIMESTAMP")
    if ts > cutoff:
        raise GmsFail("AFTER_CUTOFF")
    content = (((r.get("slots") or {}).get("main") or {}).get("content")) or ""
    if not content.strip():
        raise GmsFail("EMPTY")
    return {"title": str(p.get("title", "")), "revid": int(r.get("revid") or 0), "ts": ts, "content": content}


def gms_parse_wikipedia(body: bytes, cutoff: str) -> tuple:
    r = gms_one_revision(body, cutoff)
    if re.match(r"\s*#redirect", r["content"], flags=re.I):
        raise GmsFail("REDIRECT")
    text = gms_wikitext_plain(r["content"])
    if len(text) < 80:
        raise GmsFail("EMPTY")
    head = "SOURCE: Wikipedia article \"%s\", revision %d of %s (the last revision at or before %s)." % (
        r["title"], r["revid"], r["ts"], cutoff)
    return head, text, [r["ts"]], {"revid": r["revid"]}


def gms_wikidata_entity(body: bytes, cutoff: str) -> tuple:
    r = gms_one_revision(body, cutoff)
    try:
        ent = json.loads(r["content"])
    except Exception:
        raise GmsFail("UNPARSEABLE")
    if not isinstance(ent, dict) or not isinstance(ent.get("claims"), dict):
        raise GmsFail("UNPARSEABLE")
    return ent, r


def _gms_pnum(p: str) -> int:
    m = re.fullmatch(r"P(\d+)", p)
    return int(m.group(1)) if m else 10 ** 9


_GMS_SKIP_TYPES = ("external-id", "commonsMedia", "url", "geo-shape", "tabular-data", "math",
                   "musical-notation", "globe-coordinate", "wikibase-lexeme", "wikibase-form", "wikibase-sense")
_GMS_QUALS = ("P585", "P580", "P582")


def _gms_statements(ent: dict) -> list:
    out = []
    for p in sorted(ent["claims"], key=_gms_pnum):
        for st in (ent["claims"][p] or [])[:8]:
            ms = (st or {}).get("mainsnak") or {}
            if ms.get("snaktype") != "value" or ms.get("datatype") in _GMS_SKIP_TYPES:
                continue
            out.append((p, st))
    return out


def _gms_value(dv: dict):
    """(text, entity id or '')."""
    t, v = (dv or {}).get("type"), (dv or {}).get("value")
    if t == "wikibase-entityid" and isinstance(v, dict):
        i = v.get("id") or ("Q%s" % v.get("numeric-id"))
        return i, i
    if t == "time" and isinstance(v, dict):
        m = re.match(r"[+-]?(\d{4,})-(\d{2})-(\d{2})", str(v.get("time", "")))
        if not m:
            return "", ""
        prec = int(v.get("precision") or 0)
        if prec >= 11:
            return "%s-%s-%s" % m.groups(), ""
        if prec == 10:
            return "%s-%s" % m.groups()[:2], ""
        return m.group(1), ""
    if t == "quantity" and isinstance(v, dict):
        return str(v.get("amount", "")).lstrip("+"), ""
    if t == "monolingualtext" and isinstance(v, dict):
        return str(v.get("text", "")), ""
    if t == "string":
        return str(v), ""
    return "", ""


def gms_wikidata_ids(ent: dict) -> list:
    """Property and item ids the rendering needs labels for (properties first), at most 50, sorted."""
    props, items = [], []
    for p, st in _gms_statements(ent):
        if p not in props:
            props.append(p)
        _, i = _gms_value(st["mainsnak"].get("datavalue"))
        if i and i not in items:
            items.append(i)
        for q in _GMS_QUALS:
            if q in (st.get("qualifiers") or {}) and q not in props:
                props.append(q)
    return sorted((props + items)[:GMS_MAX_LABELS])


def gms_labels_url(ids: list) -> str:
    return (GMS_PREFIX["wikidata"] + "action=wbgetentities&format=json&props=labels&languages=en&ids="
            + "|".join(ids))


def gms_parse_labels(body: bytes) -> dict:
    j = _gms_json(body)
    ents = j.get("entities") if isinstance(j, dict) else None
    if not isinstance(ents, dict):
        raise GmsFail("UNPARSEABLE")
    out = {}
    for i, e in ents.items():
        lab = (((e or {}).get("labels") or {}).get("en") or {}).get("value")
        if lab:
            out[i] = str(lab)
    return out


def gms_render_wikidata(ent: dict, rev: dict, labels: dict, cutoff: str) -> tuple:
    lab = lambda i: labels.get(i, i)  # noqa: E731
    name = (((ent.get("labels") or {}).get("en") or {}).get("value")) or ent.get("id", "")
    desc = (((ent.get("descriptions") or {}).get("en") or {}).get("value")) or ""
    lines = ["%s (%s): %s" % (name, ent.get("id", ""), desc)]
    for p, st in _gms_statements(ent):
        txt, i = _gms_value(st["mainsnak"].get("datavalue"))
        if not txt:
            continue
        txt = lab(i) if i else txt
        qs = []
        for q in _GMS_QUALS:
            for qv in (st.get("qualifiers") or {}).get(q, [])[:1]:
                t2, _ = _gms_value(qv.get("datavalue"))
                if t2:
                    qs.append("%s %s" % (lab(q), t2))
        lines.append("%s: %s%s" % (lab(p), txt, (" (" + "; ".join(qs) + ")") if qs else ""))
    text = "\n".join(lines)
    if len(lines) < 2:
        raise GmsFail("EMPTY")
    head = "SOURCE: Wikidata item %s, revision %d of %s (the last revision at or before %s)." % (
        ent.get("id", ""), rev["revid"], rev["ts"], cutoff)
    return head, text, [rev["ts"]], {"revid": rev["revid"]}


def gms_wikinews_date(content: str) -> str:
    """The article's published date from its {{date|...}} template, as that day's end in US EST ('' if none)."""
    m = re.search(r"\{\{\s*date\s*\|\s*(?:[A-Za-z]+,\s*)?([A-Za-z]+)\s+(\d{1,2}),?\s+(\d{4})\s*\}\}", content, re.I)
    try:
        if m and m.group(1).casefold() in _GMS_MONTHS:
            return gms_day_end(int(m.group(3)), _GMS_MONTHS[m.group(1).casefold()], int(m.group(2)))
        m = re.search(r"\{\{\s*date\s*\|\s*(\d{4})-(\d{2})-(\d{2})\s*\}\}", content, re.I)
        if m:
            return gms_day_end(int(m.group(1)), int(m.group(2)), int(m.group(3)))
    except ValueError:
        return ""
    return ""


def gms_parse_wikinews(body: bytes, cutoff: str) -> tuple:
    j = _gms_json(body)
    pages = ((j.get("query") or {}).get("pages") or []) if isinstance(j, dict) else []
    kept = []
    for p in sorted([x for x in pages if isinstance(x, dict)], key=lambda x: (int(x.get("index") or 0), str(x.get("title")))):
        revs = p.get("revisions") or []
        if not revs or int(p.get("ns") or 0) != 0:
            continue
        content = (((revs[0].get("slots") or {}).get("main") or {}).get("content")) or ""
        pub = gms_wikinews_date(content)
        if not pub or pub > cutoff or re.match(r"\s*#redirect", content, flags=re.I):
            continue
        kept.append((str(p.get("title", "")), pub, gms_wikitext_plain(content)[:3000]))
        if len(kept) >= 4:
            break
    if not kept:
        raise GmsFail("NOTHING_BEFORE_CUTOFF")
    text = "\n\n".join("ARTICLE \"%s\" (published %s, US Eastern date):\n%s" % (t, p[:10], x) for t, p, x in kept)
    head = "SOURCE: Wikinews search, %d article(s) published on or before the deadline." % len(kept)
    return head, text, [p for _, p, _ in kept], {"articles": len(kept)}


def gms_parse_espn(body: bytes, cutoff: str) -> tuple:
    j = _gms_json(body)
    evs = j.get("events") if isinstance(j, dict) else None
    lines, ts = [], []
    for e in (evs or [])[:20]:
        when = gms_iso(e.get("date"))
        st = ((e.get("status") or {}).get("type") or {})
        if not when or when > cutoff or not st.get("completed"):
            continue
        comp = (e.get("competitions") or [{}])[0] or {}
        teams = []
        for c in comp.get("competitors") or []:
            teams.append("%s %s%s" % (((c.get("team") or {}).get("displayName") or "?"), c.get("score", "?"),
                                      " (winner)" if c.get("winner") else ""))
        notes = "; ".join(str(n.get("headline", "")) for n in (comp.get("notes") or []) if n.get("headline"))
        series = ((comp.get("series") or {}).get("summary")) or ""
        lines.append("%s | %s | %s | %s%s%s" % (when, e.get("name", ""), st.get("description", ""), ", ".join(teams),
                                                 (" | " + notes) if notes else "", (" | " + series) if series else ""))
        ts.append(when)
    if not lines:
        raise GmsFail("NOTHING_BEFORE_CUTOFF")
    head = "SOURCE: ESPN scoreboard API, %d completed event(s) on or before the deadline." % len(lines)
    return head, "\n".join(lines), ts, {"events": len(lines)}


# ------------------------------------------------------------------ 4. one channel, one seat

def gms_get(url: str, fetch, att: dict) -> bytes:
    code, ctype, body = fetch(url)
    body = bytes(body or b"")
    att["fetches"].append({"code": code, "size": len(body), "sha256": gle_sha256(body) if body else ""})
    if not isinstance(code, int) or not 200 <= code < 300:
        raise GmsFail("HTTP_%s" % code)
    return body


def gms_collect(ch: str, url: str, cutoff: str, fetch, att: dict) -> tuple:
    """(head, text, timestamps) for one channel after the date filter, or GmsFail."""
    body = gms_get(url, fetch, att)
    if ch == "wikipedia":
        head, text, ts, meta = gms_parse_wikipedia(body, cutoff)
    elif ch == "wikidata":
        ent, rev = gms_wikidata_entity(body, cutoff)
        ids = gms_wikidata_ids(ent)
        labels = gms_parse_labels(gms_get(gms_labels_url(ids), fetch, att)) if ids else {}
        head, text, ts, meta = gms_render_wikidata(ent, rev, labels, cutoff)
    elif ch == "wikinews":
        head, text, ts, meta = gms_parse_wikinews(body, cutoff)
    elif ch == "espn":
        head, text, ts, meta = gms_parse_espn(body, cutoff)
    else:
        raise GmsFail("UNKNOWN_CHANNEL")
    att.update(meta)
    return head, text, ts


def gms_task(question: str, rules: str, deadline: str, cutoff: str) -> str:
    return ("A prediction market asked: \"%s\" Its resolution rules say: %s The deadline was %s. The evidence "
            "below comes from one source and only contains material dated on or before %s. Using ONLY that "
            "evidence (not your own memory), decide how the question resolves. Answer YES or NO only if the "
            "evidence settles it under these rules. Answer INVALID if the question cannot be settled as written "
            "(the event was cancelled, annulled or postponed past the deadline in a way the rules do not cover, "
            "the premise is false, or the terms contradict each other). Answer UNKNOWN if the evidence does not "
            "say enough. Do not guess. basis: EXPLICIT if the evidence states the deciding fact, INFERRED if you "
            "had to infer it, NONE if neither." % (question, rules, deadline, cutoff))


def gms_seat(qid: str, arm: str, sources: list, cutoff: str, task: str, query: str, nonce: str, fetch, ask) -> dict:
    """One seat's walk. `fetch(url) -> (code, ctype, body)`; `ask(task, text) -> glshield record`.
    A source fails on a non-2xx fetch, an unreadable body, nothing left after the date filter, a glshield
    status other than OK, or an UNKNOWN answer; the seat then moves to its next source. YES, NO or INVALID
    ends the walk. If every source fails the seat has no answer (NO_EVIDENCE)."""
    by = {s["ch"]: s["url"] for s in sources}
    order = gms_order(qid, arm, nonce, [s["ch"] for s in sources])
    trail, calls = [], 0
    for ch in order:
        att = {"ch": ch, "fetches": []}
        try:
            head, text, ts = gms_collect(ch, by[ch], cutoff, fetch, att)
        except GmsFail as e:
            att["fail"] = e.code
            trail.append(att)
            continue
        ev = head + "\n\n" + gms_select(text, query)
        calls += 1
        r = ask(task, ev)
        out = (r.get("answer") or {}).get("outcome", "") if r.get("status") == "OK" else ""
        att.update({"status": r.get("status"), "outcome": out, "digest": r.get("digest", "")})
        if r.get("status") == "OK" and out in GMS_DECISIVE:
            trail.append(att)
            evb = ev.encode("utf-8")
            return {"status": "OK", "outcome": out, "basis": r["answer"].get("basis", ""), "source": ch,
                    "evidence": ev, "evidence_sha256": gle_sha256(evb), "evidence_cid": gle_cid(evb),
                    "ts": sorted(ts)[-GMS_MAX_TS:], "cutoff": cutoff, "nonce": nonce, "order": order,
                    "trail": trail, "model_calls": calls}
        att["fail"] = "MODEL_" + (out or str(r.get("status")))
        trail.append(att)
    return {"status": "NO_EVIDENCE", "outcome": "", "source": "", "cutoff": cutoff, "nonce": nonce,
            "order": order, "trail": trail, "model_calls": calls}


# ------------------------------------------------------------------ 5. the validator rule

def gms_leader_ok(lead, qid: str, arm: str, sources: list, cutoff: str) -> bool:
    """Deterministic: is the leader's answer self-consistent and inside the rules?"""
    if not isinstance(lead, dict) or lead.get("status") != "OK" or lead.get("outcome") not in GMS_DECISIVE:
        return False
    chans = [s["ch"] for s in sources]
    allowed = ["wikipedia"] if arm == "single" else chans
    if lead.get("source") not in allowed or lead.get("cutoff") != cutoff:
        return False
    ev = lead.get("evidence")
    if not isinstance(ev, str) or gle_sha256(ev.encode("utf-8")) != lead.get("evidence_sha256") \
            or gle_cid(ev.encode("utf-8")) != lead.get("evidence_cid"):
        return False
    ts = lead.get("ts")
    if not isinstance(ts, list) or not ts or any(not isinstance(t, str) or gms_iso(t) != t or t > cutoff for t in ts):
        return False
    nonce = lead.get("nonce")
    if not isinstance(nonce, str) or not re.fullmatch(r"[0-9a-f]{32}", nonce):
        return False
    order = gms_order(qid, arm, nonce, chans)
    trail = lead.get("trail")
    if lead.get("order") != order or not isinstance(trail, list) or not trail:
        return False
    if [a.get("ch") if isinstance(a, dict) else None for a in trail] != order[:len(trail)]:
        return False
    if trail[-1].get("ch") != lead["source"] or "fail" in trail[-1]:
        return False
    return all("fail" in a for a in trail[:-1])


def gms_agree(lead, mine, qid: str, arm: str, sources: list, cutoff: str) -> bool:
    """Agree iff the leader is consistent and this seat's own decisive outcome is the same."""
    if not gms_leader_ok(lead, qid, arm, sources, cutoff):
        return False
    return isinstance(mine, dict) and mine.get("status") == "OK" and mine.get("outcome") == lead["outcome"]


# ------------------------------------------------------------------ 6. GenVM bindings

def gms_nonce() -> str:
    """16 random bytes. Inside a non-deterministic block GenVM's random source is a CSPRNG per node."""
    return secrets.token_hex(16)


def gms_ask_live(task: str, text: str) -> dict:
    return gls_ask(task, text, GMS_SCHEMA, None, html=False, max_chars=GMS_EVIDENCE_CHARS + 800,
                   source="public reference and news APIs")
# ===================== glmultisource v1.0 (MIT) - end =====================
