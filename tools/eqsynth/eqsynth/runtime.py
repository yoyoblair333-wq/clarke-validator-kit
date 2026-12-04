# ===================== eqsynth runtime v1.0 (MIT) - begin =====================
# Canonicalisers and field comparisons used by every comparator eqsynth compiles.
# Standard library only (json, math, re). No `genlayer` import, so the same text runs in a
# contract (pasted in by the compiler) and in plain Python tests.
#
# Rule: canonicalise generously (formatting never decides), compare strictly (meaning always
# decides), fail closed (any parse error is disagreement).
import json
import math
import re

ES_VERSION = "1.0"


class EsError(Exception):
    def __init__(self, code: str):
        super().__init__(code)
        self.code = code


# ------------------------------------------------------------------ 1. the output object

def _es_nodup(pairs):
    seen = {}
    for k, v in pairs:
        if k in seen:
            raise EsError("DUPLICATE_KEY")
        seen[k] = v
    return seen


def _es_no_const(name):
    raise EsError("NONFINITE")


_ES_FENCE = re.compile(r"\A```[a-zA-Z]*\s*\n?(.*?)\n?\s*```\Z", re.S)


def es_load(raw) -> dict:
    """ONE JSON object, optionally inside ONE Markdown code fence. Nothing else may surround it.
    Duplicate keys, NaN and Infinity are refused."""
    if isinstance(raw, dict):
        raw = json.dumps(raw)
    if not isinstance(raw, str):
        raise EsError("NOT_TEXT")
    s = raw.strip()
    m = _ES_FENCE.match(s)
    if m:
        s = m.group(1).strip()
    if not (s.startswith("{") and s.endswith("}")):
        raise EsError("NOT_AN_OBJECT")
    try:
        obj = json.loads(s, object_pairs_hook=_es_nodup, parse_constant=_es_no_const)
    except EsError:
        raise
    except Exception:
        raise EsError("BAD_JSON")
    if not isinstance(obj, dict):
        raise EsError("NOT_AN_OBJECT")
    return obj


def es_keys(obj: dict, required: tuple, optional: tuple = ()):
    keys = set(obj)
    if not set(required) <= keys:
        raise EsError("MISSING_KEY")
    if not keys <= set(required) | set(optional):
        raise EsError("EXTRA_KEY")


def es_squash(s) -> str:
    return " ".join(str(s).split())


def es_dump(canon: dict) -> str:
    """The one serialisation of a canonical output (what a contract stores)."""
    return json.dumps(canon, sort_keys=True, separators=(",", ":"), ensure_ascii=False)


# ------------------------------------------------------------------ 2. scalar fields

_ES_NUM_STR = re.compile(r"\A([+-]?)(\d{1,3}(?:,\d{3})+|\d+)(\.\d+)?\Z")


def es_number(v, lo, hi, decimals, field: str, unit_symbols=()):
    """A finite number in [lo, hi], rounded to `decimals` places (an int when decimals == 0).
    Accepts a JSON number or a numeric string with thousands separators and an optional unit
    symbol from `unit_symbols` (e.g. "$"). Booleans are not numbers."""
    if isinstance(v, bool):
        raise EsError("TYPE:" + field)
    if isinstance(v, str):
        s = v.strip()
        for sym in unit_symbols:
            if s.startswith(sym):
                s = s[len(sym):].strip()
            elif s.endswith(sym):
                s = s[:-len(sym)].strip()
        m = _ES_NUM_STR.match(s)
        if not m:
            raise EsError("TYPE:" + field)
        v = float(m.group(1) + m.group(2).replace(",", "") + (m.group(3) or ""))
    if not isinstance(v, (int, float)):
        raise EsError("TYPE:" + field)
    if isinstance(v, float) and not math.isfinite(v):
        raise EsError("NONFINITE")
    if decimals == 0:
        if float(v) != math.floor(float(v)):
            raise EsError("NOT_INTEGRAL:" + field)
        v = int(v)
    else:
        v = round(float(v), decimals)
    if not lo <= v <= hi:
        raise EsError("RANGE:" + field)
    return v


def es_close(a, b, abs_tol, rel_tol) -> bool:
    """Symmetric: |a - b| <= max(abs_tol, rel_tol * min(|a|, |b|))."""
    return abs(a - b) <= max(abs_tol, rel_tol * min(abs(a), abs(b))) + 1e-12


def es_key(s) -> str:
    return es_squash(s).casefold()


def es_enum(v, table: dict, field: str) -> str:
    """table: casefolded spelling -> canonical value (values and aliases)."""
    if isinstance(v, bool):
        v = "true" if v else "false"
    if not isinstance(v, str):
        raise EsError("TYPE:" + field)
    k = es_key(v)
    if k not in table:
        raise EsError("ENUM:" + field)
    return table[k]


def es_text(v, max_chars: int, field: str) -> str:
    if not isinstance(v, str):
        raise EsError("TYPE:" + field)
    s = es_squash(v)
    if not s or len(s) > max_chars:
        raise EsError("LENGTH:" + field)
    return s


# ------------------------------------------------------------------ 3. dates

_ES_MONTHS = {"jan": 1, "january": 1, "feb": 2, "february": 2, "mar": 3, "march": 3, "apr": 4, "april": 4,
              "may": 5, "jun": 6, "june": 6, "jul": 7, "july": 7, "aug": 8, "august": 8, "sep": 9, "sept": 9,
              "september": 9, "oct": 10, "october": 10, "nov": 11, "november": 11, "dec": 12, "december": 12}


def _es_dim(y, m):
    if m == 2:
        return 29 if (y % 4 == 0 and (y % 100 != 0 or y % 400 == 0)) else 28
    return 30 if m in (4, 6, 9, 11) else 31


def es_days(iso: str) -> int:
    """Days since 1970-01-01 of an ISO date (proleptic Gregorian), no datetime import."""
    y, m, d = int(iso[0:4]), int(iso[5:7]), int(iso[8:10])
    y -= m <= 2
    era = y // 400
    yoe = y - era * 400
    doy = (153 * (m + (-3 if m > 2 else 9)) + 2) // 5 + d - 1
    doe = yoe * 365 + yoe // 4 - yoe // 100 + doy
    return era * 146097 + doe - 719468


def es_from_days(n: int) -> str:
    n += 719468
    era = n // 146097
    doe = n - era * 146097
    yoe = (doe - doe // 1460 + doe // 36524 - doe // 146096) // 365
    doy = doe - (365 * yoe + yoe // 4 - yoe // 100)
    mp = (5 * doy + 2) // 153
    d = doy - (153 * mp + 2) // 5 + 1
    m = mp + (3 if mp < 10 else -9)
    y = yoe + era * 400 + (m <= 2)
    return "%04d-%02d-%02d" % (y, m, d)


def es_date(v, field: str, slash_order: str = "", lo: str = "1900-01-01", hi: str = "2199-12-31") -> str:
    """Canonical ISO date. Accepts 2027-03-15, "March 15, 2027", "15 March 2027", "Mar 15 2027";
    numeric 03/15/2027 only when the spec fixed slash_order ("MDY" or "DMY")."""
    if not isinstance(v, str):
        raise EsError("TYPE:" + field)
    s = es_squash(v).replace(",", " ").replace(".", " ")
    s = " ".join(s.split())
    y = mo = d = None
    m = re.fullmatch(r"(\d{4})-(\d{2})-(\d{2})", s)
    if m:
        y, mo, d = int(m.group(1)), int(m.group(2)), int(m.group(3))
    else:
        m = re.fullmatch(r"([A-Za-z]+) (\d{1,2})(?:st|nd|rd|th)? (\d{4})", s)
        if m and m.group(1).lower() in _ES_MONTHS:
            y, mo, d = int(m.group(3)), _ES_MONTHS[m.group(1).lower()], int(m.group(2))
        else:
            m = re.fullmatch(r"(\d{1,2})(?:st|nd|rd|th)? ([A-Za-z]+) (\d{4})", s)
            if m and m.group(2).lower() in _ES_MONTHS:
                y, mo, d = int(m.group(3)), _ES_MONTHS[m.group(2).lower()], int(m.group(1))
            else:
                m = re.fullmatch(r"(\d{1,2})/(\d{1,2})/(\d{4})", s)
                if m and slash_order in ("MDY", "DMY"):
                    a, b = int(m.group(1)), int(m.group(2))
                    mo, d = (a, b) if slash_order == "MDY" else (b, a)
                    y = int(m.group(3))
    if y is None:
        raise EsError("DATE_FORMAT:" + field)
    if not (1 <= mo <= 12 and 1 <= d <= _es_dim(y, mo)):
        raise EsError("DATE_INVALID:" + field)
    iso = "%04d-%02d-%02d" % (y, mo, d)
    if not lo <= iso <= hi:
        raise EsError("RANGE:" + field)
    return iso


# ------------------------------------------------------------------ 4. money

def es_money(v, currencies: tuple, symbols: dict, minor: int, lo, hi, field: str) -> list:
    """[amount in minor units (int), ISO currency]. Accepts {"value": n, "currency": "USD"} or
    a string "USD 1,240.00" / "1,240.00 USD" / "$1,240.00" (symbols only as the spec maps them)."""
    cur, val = None, None
    if isinstance(v, dict):
        if set(v) != {"value", "currency"}:
            raise EsError("MONEY_KEYS:" + field)
        cur, val = v["currency"], v["value"]
        if not isinstance(cur, str):
            raise EsError("CURRENCY:" + field)
        cur = cur.strip().upper()
        if cur in symbols:
            cur = symbols[cur]
    elif isinstance(v, str):
        s = es_squash(v)
        m = re.fullmatch(r"([A-Za-z]{3}) ?(.+)", s) or re.fullmatch(r"(.+?) ?([A-Za-z]{3})", s)
        if m and re.fullmatch(r"[A-Za-z]{3}", m.group(1)):
            cur, val = m.group(1).upper(), m.group(2)
        elif m:
            cur, val = m.group(2).upper(), m.group(1)
        else:
            for sym, code in symbols.items():
                if s.startswith(sym):
                    cur, val = code, s[len(sym):].strip()
                    break
        if cur is None:
            raise EsError("CURRENCY:" + field)
    else:
        raise EsError("TYPE:" + field)
    if cur not in currencies:
        raise EsError("CURRENCY:" + field)
    amount = es_number(val, lo, hi, minor, field, tuple(symbols))
    units = int(round(amount * (10 ** minor)))
    return [units, cur]


# ------------------------------------------------------------------ 5. sets and orders

def es_labels(v, table: dict, lo: int, hi: int, field: str) -> list:
    """Sorted distinct canonical labels. Order and repeats never matter; unknown labels refuse."""
    if not isinstance(v, list):
        raise EsError("TYPE:" + field)
    out = sorted({es_enum(x, table, field) for x in v})
    if not lo <= len(out) <= hi:
        raise EsError("COUNT:" + field)
    return out


def es_ranking(v, table: dict, n_items: int, full: bool, field: str) -> list:
    """List of canonical item ids, no repeats; a full permutation of the declared items when full."""
    if not isinstance(v, list):
        raise EsError("TYPE:" + field)
    out = [es_enum(x, table, field) for x in v]
    if len(set(out)) != len(out):
        raise EsError("REPEAT:" + field)
    if (full and len(out) != n_items) or not out:
        raise EsError("COUNT:" + field)
    return out


def es_discordant(a: list, b: list) -> int:
    """Kendall distance: item pairs ordered differently (both lists rank the same items)."""
    pos = {x: i for i, x in enumerate(b)}
    n = 0
    for i in range(len(a)):
        for j in range(i + 1, len(a)):
            if pos[a[i]] > pos[a[j]]:
                n += 1
    return n


def es_jaccard(a: list, b: list) -> float:
    sa, sb = set(a), set(b)
    return 1.0 if not sa and not sb else len(sa & sb) / len(sa | sb)


def es_result(agree: bool, stage: str, codes=()) -> dict:
    return {"agree": bool(agree), "stage": stage, "codes": list(codes)}
# ====================== eqsynth runtime v1.0 (MIT) - end ======================
