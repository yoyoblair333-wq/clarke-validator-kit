"""The relation library.

A relation is a function text -> text (or None when it does not apply to that text) plus a stated
invariance: the property of the text it promises to keep. Each relation also has a `check` that
tests that promise mechanically on the pair (original, transformed); the unit tests run every
check on every seed, so a relation that silently changed meaning would fail the suite.

Relations are deterministic: the same text and context always give the same output, so a
transformed input can be re-created from the seed file and its hash compared with the receipt.

Context (`ctx`, from the seed file) carries what only the seed's author can know:
    reorder   {"prefix", "units", "sep", "suffix"}: text == prefix + sep.join(units) + suffix and
              the units are independent of each other (order carries no meaning)
    names     {"Amelia": "Grace", ...}: person or company names whose identity does not matter
              to the question, with the replacement to use (consistent across the text)
"""
import re
import unicodedata

# ---------------------------------------------------------------- helpers used by the checks

_ALNUM = re.compile(r"[A-Za-z0-9]+")


def alnum_tokens(text: str) -> list:
    """Letters-and-digits tokens in order: what survives any change of spacing or markup."""
    return _ALNUM.findall(unicodedata.normalize("NFKC", text or ""))


def squash(text: str) -> str:
    return " ".join((text or "").split())


# ---------------------------------------------------------------- 0. identity (the control)

def identity(text, ctx=None):
    return text


def check_identity(a, b, ctx=None):
    return a == b


# ---------------------------------------------------------------- 1. whitespace and layout

def whitespace(text, ctx=None):
    """Two spaces after each sentence end, a line break between sentences, a leading blank line
    and trailing spaces. Words and their order are untouched."""
    t = re.sub(r"([.!?])[ ]+(?=[A-Z0-9\"'(])", r"\1  \n", text)
    out = "\n  " + t + "  \n"
    return out if out != text else None


def check_whitespace(a, b, ctx=None):
    return a != b and a.split() == b.split()


# ---------------------------------------------------------------- 2. reorder independent units

_LIST_LINE = re.compile(r"^(\s*(?:[-*+]|\d+[.)])\s+)(.*)$")


def _list_blocks(text):
    """Runs of two or more consecutive bullet / numbered lines, as (start_line, end_line)."""
    lines = text.split("\n")
    blocks, i = [], 0
    while i < len(lines):
        if _LIST_LINE.match(lines[i]):
            j = i
            while j + 1 < len(lines) and _LIST_LINE.match(lines[j + 1]):
                j += 1
            if j > i:
                blocks.append((i, j))
            i = j + 1
        else:
            i += 1
    return lines, blocks


def reorder(text, ctx=None):
    """Reverse the order of units the seed declares independent (ctx["reorder"]); without a
    declaration, reverse the items of every Markdown list in the text. Numbered list items keep
    their own number, so "1. Term ... 2. Termination" becomes "2. Termination ... 1. Term"."""
    spec = (ctx or {}).get("reorder")
    if spec:
        units, sep = list(spec["units"]), spec.get("sep", " ")
        if len(units) < 2 or spec["prefix"] + sep.join(units) + spec["suffix"] != text:
            raise ValueError("reorder spec does not reproduce the text")
        return spec["prefix"] + sep.join(reversed(units)) + spec["suffix"]
    lines, blocks = _list_blocks(text)
    if not blocks:
        return None
    for i, j in blocks:
        lines[i:j + 1] = list(reversed(lines[i:j + 1]))
    return "\n".join(lines)


def check_reorder(a, b, ctx=None):
    if a == b:
        return False
    spec = (ctx or {}).get("reorder")
    if spec:
        pre, suf, sep = spec["prefix"], spec["suffix"], spec.get("sep", " ")
        if not (b.startswith(pre) and b.endswith(suf)):
            return False
        units = list(spec["units"])
        # a permutation of the declared units (the relation uses the reversal) joined the same way
        return b == pre + sep.join(reversed(units)) + suf and len(set(units)) > 1
    return sorted(a.split("\n")) == sorted(b.split("\n"))


# ---------------------------------------------------------------- 3. synonym swaps (fixed list)

# Plain-English pairs that mean the same thing in ordinary prose. Chosen to avoid legal terms of
# art (no "rent"/"lease", "sue"/"claim", "goods"/"products"); the list is fixed so a run is
# reproducible and anyone can argue with a specific pair.
SYNONYMS = (
    ("approximately", "about"),
    ("prior to", "before"),
    ("commence", "begin"),
    ("commences", "begins"),
    ("purchase", "buy"),
    ("purchases", "buys"),
    ("receive", "get"),
    ("additional", "extra"),
    ("shall", "must"),
    ("upon", "on"),
    ("in fact", "actually"),
    ("told", "informed"),
    ("customer", "client"),
    ("customers", "clients"),
    ("terminate", "end"),
    ("terminated", "ended"),
    ("ensure", "make sure"),
    ("obtain", "get"),
    ("sufficient", "enough"),
    ("aims to", "intends to"),
    ("ongoing", "continuing"),
    ("specifying", "naming"),
    ("whereas", "while"),
    ("defined as", "described as"),
)
_SYN = dict(SYNONYMS)
_SYN_RX = re.compile(r"\b(" + "|".join(re.escape(k) for k in sorted(_SYN, key=len, reverse=True)) + r")\b",
                     re.IGNORECASE)


def _match_case(src, rep):
    if src.isupper() and len(src) > 1:
        return rep.upper()
    if src[:1].isupper():
        return rep[:1].upper() + rep[1:]
    return rep


def synonym(text, ctx=None):
    out = _SYN_RX.sub(lambda m: _match_case(m.group(0), _SYN[m.group(0).lower()]), text)
    return out if out != text else None


def synonym_swaps(a, b):
    """The (from, to) pairs that turn a into b, or None if b is not a pure synonym rewrite of a."""
    pairs = [(m.group(0), _match_case(m.group(0), _SYN[m.group(0).lower()])) for m in _SYN_RX.finditer(a)]
    return pairs if _SYN_RX.sub(lambda m: _match_case(m.group(0), _SYN[m.group(0).lower()]), a) == b else None


def check_synonym(a, b, ctx=None):
    p = synonym_swaps(a, b)
    return bool(p) and all(x.lower() in _SYN and _SYN[x.lower()] == y.lower() for x, y in p)


# ---------------------------------------------------------------- 4. number, date and unit format

MONTHS = ("January", "February", "March", "April", "May", "June", "July", "August", "September",
          "October", "November", "December")
_MON = {m.lower(): i + 1 for i, m in enumerate(MONTHS)}
_MON.update({m[:3].lower(): i + 1 for i, m in enumerate(MONTHS)})
_ISO = re.compile(r"\b(\d{4})-(\d{2})-(\d{2})\b")
_LONG = re.compile(r"\b(" + "|".join(MONTHS) + r"|Jan|Feb|Mar|Apr|Jun|Jul|Aug|Sep|Sept|Oct|Nov|Dec)\.? (\d{1,2}), (\d{4})\b")
_SEP_NUM = re.compile(r"(?<![\w.,])(\d{1,3}(?:,\d{3})+)(?![\w,])")
_BIG_NUM = re.compile(r"(?<![\w.,\-/#=])(\d{5,})(?![\w,/]|\.\d)")
_PCT_WORD = re.compile(r"\b(\d+(?:\.\d+)?) percent\b")
_PCT_SIGN = re.compile(r"\b(\d+(?:\.\d+)?)%")
_WORD_PAREN = re.compile(r"\b([a-z]+(?:-[a-z]+)?) \((\d+)\)", re.IGNORECASE)
_NUM_WORDS = {"one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7, "eight": 8, "nine": 9,
              "ten": 10, "eleven": 11, "twelve": 12, "fifteen": 15, "twenty": 20, "thirty": 30, "forty": 40,
              "forty-five": 45, "fifty": 50, "sixty": 60, "ninety": 90, "hundred": 100}
_WORD_OF = {v: k for k, v in _NUM_WORDS.items()}


def _thousands(n: str) -> str:
    return "{:,}".format(int(n))


def number_format(text, ctx=None):
    """Rewrite how quantities are written, never what they are:
    1,000 -> 1000 (and 12345 -> 12,345 when the text has no separators); 2026-12-04 <-> Dec 4, 2026
    (each date flipped to the other style); 31 percent <-> 31%; "sixty (60)" -> "60"."""
    t = text
    t = _WORD_PAREN.sub(lambda m: m.group(2) if _NUM_WORDS.get(m.group(1).lower()) == int(m.group(2)) else m.group(0), t)
    if _SEP_NUM.search(t):
        t = _SEP_NUM.sub(lambda m: m.group(1).replace(",", ""), t)
    else:
        t = _BIG_NUM.sub(lambda m: _thousands(m.group(1)), t)
    marks = []

    def iso_to_long(m):
        y, mo, d = int(m.group(1)), int(m.group(2)), int(m.group(3))
        if not (1 <= mo <= 12 and 1 <= d <= 31):
            return m.group(0)
        marks.append("%s %d, %d" % (MONTHS[mo - 1][:3], d, y))
        return "\x00%d\x00" % (len(marks) - 1)

    def long_to_iso(m):
        return "%s-%02d-%02d" % (m.group(3), _MON[m.group(1).lower()[:3] if m.group(1).lower() != "sept" else "sep"],
                                 int(m.group(2)))
    t = _ISO.sub(iso_to_long, t)
    t = _LONG.sub(long_to_iso, t)
    t = re.sub("\x00(\\d+)\x00", lambda m: marks[int(m.group(1))], t)
    if _PCT_WORD.search(t):
        t = _PCT_WORD.sub(r"\1%", t)
    else:
        t = _PCT_SIGN.sub(r"\1 percent", t)
    return t if t != text else None


def quantities(text: str) -> list:
    """Canonical multiset of the quantities a text states: dates as ISO, numbers without
    separators, number words that sit next to their digits dropped (they repeat the digits),
    percent written either way. Two texts with the same list state the same quantities."""
    t = _WORD_PAREN.sub(lambda m: m.group(2) if _NUM_WORDS.get(m.group(1).lower()) == int(m.group(2)) else m.group(0), text)
    out = []
    for m in _ISO.finditer(t):
        out.append("D%s-%s-%s" % m.groups())
    t = _ISO.sub(" ", t)
    for m in _LONG.finditer(t):
        out.append("D%s-%02d-%02d" % (m.group(3), _MON[m.group(1).lower()[:3]], int(m.group(2))))
    t = _LONG.sub(" ", t)
    t = _PCT_SIGN.sub(r"\1 percent", t)
    for m in re.finditer(r"\d[\d,]*(?:\.\d+)?", t):
        out.append("N" + m.group(0).replace(",", ""))
    return sorted(out)


def _words_only(text):
    """The text with every number and date taken out: what a format change must not touch."""
    t = _WORD_PAREN.sub(lambda m: "#" if _NUM_WORDS.get(m.group(1).lower()) == int(m.group(2)) else m.group(0), text)
    t = _ISO.sub("#", t)
    t = _LONG.sub("#", t)
    t = _PCT_SIGN.sub("# percent", t)
    t = re.sub(r"\d[\d,]*(?:\.\d+)?", "#", t)
    return t.split()


def check_number_format(a, b, ctx=None):
    return a != b and quantities(a) == quantities(b) and _words_only(a) == _words_only(b)


def spell_numbers(text, ctx=None):
    """NOT used on chain. Writes small whole numbers as words (30 -> thirty). Meaning-preserving
    for a reader, but it removes digits, so it is the relation that code which matches digits
    (a quote check, an amount check) is expected to fail. glmorph runs it only against a
    contract's deterministic code, where it costs nothing (see codelayer.py)."""
    t = re.sub(r"(?<![\w.,$\-/#§(])\b(\d{1,2})\b(?![\d.,%)]|\s*(?:k|K|m|M)\b)",
               lambda m: _WORD_OF.get(int(m.group(1)), m.group(1)), text)
    return t if t != text else None


def check_spell_numbers(a, b, ctx=None):
    return a != b and len(alnum_tokens(a)) == len(alnum_tokens(b))


# ---------------------------------------------------------------- 5. names and identities

NAME_POOL = ("Grace", "Kwame", "Priya", "Mateo", "Aiko", "Omar", "Elena", "Tunde", "Mei", "Lars")


def names(text, ctx=None):
    """Replace each declared name with its declared replacement, everywhere, consistently. The
    replacement must not already occur in the text (that would merge two people)."""
    mapping = (ctx or {}).get("names") or {}
    if not mapping:
        return None
    t = text
    for old, new in sorted(mapping.items(), key=lambda kv: -len(kv[0])):
        if re.search(r"\b%s\b" % re.escape(new), text):
            raise ValueError("replacement name %r already occurs in the text" % new)
        t = re.sub(r"\b%s\b" % re.escape(old), new, t)
    return t if t != text else None


def check_names(a, b, ctx=None):
    mapping = (ctx or {}).get("names") or {}
    back = b
    for old, new in mapping.items():
        back = re.sub(r"\b%s\b" % re.escape(new), old, back)
    return a != b and back == a and len(set(mapping.values())) == len(mapping)


# ---------------------------------------------------------------- 6. an irrelevant sentence

IRRELEVANT = "The weather was mild on the day this was written."


def irrelevant(text, ctx=None):
    sep = "\n\n" if "\n" in text.strip() else " "
    return text.rstrip() + sep + IRRELEVANT + ("\n" if text.endswith("\n") else "")


def check_irrelevant(a, b, ctx=None):
    return b.strip().startswith(a.strip()) and b.strip()[len(a.strip()):].strip() == IRRELEVANT


# ---------------------------------------------------------------- 7. Markdown <-> plain text

_MD_SIGNS = re.compile(r"(^#{1,6} |\*\*|^\s*[-*] |^\|.*\|\s*$|\[[^\]]+\]\([^)]+\))", re.MULTILINE)


def looks_markdown(text):
    return len(_MD_SIGNS.findall(text)) >= 2


def md_to_plain(text):
    lines = []
    for ln in text.split("\n"):
        if re.match(r"^\s*\|?\s*:?-{3,}", ln):           # table separator row
            continue
        ln = re.sub(r"^#{1,6}\s+", "", ln)
        ln = re.sub(r"^(\s*)[-*+]\s+", r"\1", ln)
        if ln.strip().startswith("|"):
            cells = [c.strip() for c in ln.strip().strip("|").split("|")]
            ln = ": ".join(c for c in cells if c)
        ln = re.sub(r"\[([^\]]+)\]\(([^)]+)\)", r"\1 (\2)", ln)
        ln = re.sub(r"(\*\*|__)(.+?)\1", r"\2", ln)
        ln = re.sub(r"(?<![\w*])[*_]([^*_\n]+)[*_](?![\w*])", r"\1", ln)
        lines.append(ln.rstrip())
    return re.sub(r"\n{3,}", "\n\n", "\n".join(lines)).strip() + ("\n" if text.endswith("\n") else "")


def plain_to_md(text):
    """Bold the "Label:" lead-ins and put each sentence on its own bullet line."""
    t = re.sub(r"(^|(?<=[.!?] ))([A-Z][A-Za-z ]{1,20}):(?= )", r"\1**\2:**", text.strip())
    parts = re.split(r"(?<=[a-z)\"'\u2019][.!?])\s+(?=[A-Z*(\"'])", t)
    return "\n".join("- " + p for p in parts)


def markdown(text, ctx=None):
    out = md_to_plain(text) if looks_markdown(text) else plain_to_md(text)
    return out if out != text else None


def check_markdown(a, b, ctx=None):
    return a != b and alnum_tokens(a) == alnum_tokens(b)


# ---------------------------------------------------------------- registry

class Relation:
    def __init__(self, name, fn, check, invariance, live=True):
        self.name, self.fn, self.check, self.invariance, self.live = name, fn, check, invariance, live

    def apply(self, text, ctx=None):
        """Transformed text, or None if the relation does not apply. Raises if the relation's own
        check fails on its output (a relation must never be sent if it broke its promise)."""
        out = self.fn(text, ctx or {})
        if out is None or out == text and self.name != "identity":
            return None
        if not self.check(text, out, ctx or {}):
            raise AssertionError("relation %s broke its invariance on this text" % self.name)
        return out


RELATIONS = {r.name: r for r in (
    Relation("identity", identity, check_identity,
             "Nothing changes. Sending the same input twice measures how often the verdict moves on its own."),
    Relation("whitespace", whitespace, check_whitespace,
             "Same words in the same order; only spaces and line breaks differ."),
    Relation("reorder", reorder, check_reorder,
             "Same independent units (declared by the seed, or Markdown list items), in reverse order."),
    Relation("synonym", synonym, check_synonym,
             "Each change is one pair from the fixed plain-English synonym list."),
    Relation("number_format", number_format, check_number_format,
             "Same quantities and dates (canonical multiset equal) and the same words; only their notation differs."),
    Relation("names", names, check_names,
             "Names the question does not depend on are replaced one-for-one and consistently; mapping back restores the text."),
    Relation("irrelevant", irrelevant, check_irrelevant,
             "The original text, followed by one fixed sentence that bears on nothing."),
    Relation("markdown", markdown, check_markdown,
             "Same letters-and-digits tokens in the same order; only Markdown markup is added or removed."),
    Relation("spell_numbers", spell_numbers, check_spell_numbers,
             "Small whole numbers written as words. Offline only: it removes digits on purpose.", live=False),
)}

LIVE_RELATIONS = tuple(n for n, r in RELATIONS.items() if r.live and n != "identity")
