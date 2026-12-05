"""Second method: a token-level re-implementation of eight rules, written without the ast module.

It reads the token stream (tokenize), never the syntax tree, so it shares no parsing code with
detectors.py. Rules and the part of each rule it covers:
  R02 all;  R06 hash() and the random module (not set order);  R07 all;  R12 all;  R13 all;
  R16 all;  R20 all;  R21 all (raw text lines).
`lex_rules(src)` returns the set of rules that fire.
"""
import io
import re
import tokenize

CLOCKS = {"time.time", "time.time_ns", "time.monotonic", "time.monotonic_ns", "time.perf_counter",
          "time.perf_counter_ns", "time.localtime", "time.gmtime", "time.ctime",
          "datetime.utcnow", "datetime.datetime.utcnow", "date.today", "datetime.date.today",
          "datetime.today", "datetime.datetime.today", "dt.utcnow", "dt.datetime.utcnow"}
HOST = {"threading", "_thread", "multiprocessing", "concurrent", "subprocess", "socket", "platform"}
COVERED = ["R02", "R06", "R07", "R12", "R13", "R16", "R20", "R21"]


def toks(src):
    out = []
    for t in tokenize.generate_tokens(io.StringIO(src).readline):
        if t.type in (tokenize.COMMENT, tokenize.NL, tokenize.NEWLINE, tokenize.INDENT, tokenize.DEDENT,
                      tokenize.ENCODING, tokenize.ENDMARKER):
            if t.type == tokenize.NEWLINE:
                out.append(("NL", "\n"))
            continue
        kind = "NAME" if t.type == tokenize.NAME else "STR" if t.type == tokenize.STRING else "OP" if t.type == tokenize.OP else "X"
        out.append((kind, t.string))
    return out


def dotted_at(ts, i):
    """Longest dotted name starting at i (NAME (. NAME)*): (text, index after it)."""
    if ts[i][0] != "NAME":
        return None, i
    parts, j = [ts[i][1]], i + 1
    while j + 1 < len(ts) and ts[j] == ("OP", ".") and ts[j + 1][0] == "NAME":
        parts.append(ts[j + 1][1])
        j += 2
    return ".".join(parts), j


def call_args(ts, j):
    """Tokens of the call's top-level argument list, if ts[j] is '('."""
    if j >= len(ts) or ts[j] != ("OP", "("):
        return None
    depth, k, out = 0, j, []
    while k < len(ts):
        t = ts[k]
        if t[0] == "OP" and t[1] in "([{":
            depth += 1
        elif t[0] == "OP" and t[1] in ")]}":
            depth -= 1
            if depth == 0:
                return out
        if depth == 1 and k > j:
            out.append(t)
        elif depth > 1:
            out.append(("DEEP", t[1]))
        k += 1
    return out


def kw_value(args, name):
    for i in range(len(args) - 2):
        if args[i] == ("NAME", name) and args[i + 1] == ("OP", "="):
            return args[i + 2]
    return None


def strval(t):
    if t is None or t[0] != "STR":
        return None
    s = t[1]
    m = re.match(r"^[A-Za-z]*('''|\"\"\"|'|\")(.*)\1$", s, re.S)
    return m.group(2) if m else None


def lex_rules(src):
    ts = toks(src)
    hit = set()
    uses_web = "nondet.web" in src or "get_webpage" in src or "web.request" in src
    i = 0
    while i < len(ts):
        prev = ts[i - 1] if i else ("", "")
        if ts[i][0] != "NAME" or prev == ("OP", "."):
            i += 1
            continue
        name, j = dotted_at(ts, i)
        is_call = j < len(ts) and ts[j] == ("OP", "(")
        defn = prev == ("NAME", "def")
        if name in ("import", "from"):
            mod, _ = dotted_at(ts, i + 1) if i + 1 < len(ts) else (None, 0)
            if mod:
                root = mod.split(".")[0]
                if root == "random":
                    hit.add("R06")
                if root in HOST:
                    hit.add("R20")
            # import a, b
            if name == "import":
                k = i + 1
                while k < len(ts) and ts[k] != ("NL", "\n"):
                    if ts[k][0] == "NAME" and ts[k - 1][1] in ("import", ","):
                        r = ts[k][1]
                        if r == "random":
                            hit.add("R06")
                        if r in HOST:
                            hit.add("R20")
                    k += 1
        if name == "raise" and j < len(ts):
            nxt, _ = dotted_at(ts, j)
            if nxt in ("SystemExit", "sys.SystemExit"):
                hit.add("R02")
        if not defn and is_call:
            if name in ("sys.exit", "exit", "quit", "os._exit"):
                hit.add("R02")
            if name == "hash" or name.startswith("random."):
                hit.add("R06")
            if name in CLOCKS:
                hit.add("R07")
            if name == "open" or name in ("os.getenv", "os.listdir") or name.startswith("os.path.") or name.startswith("platform."):
                hit.add("R20")
            args = call_args(ts, j) or []
            if (name.endswith("web.render") and "nondet" in name) or name == "gl.get_webpage":
                v = kw_value(args, "mode")
                if v is None or strval(v) == "text":
                    hit.add("R13")
            if name.endswith("exec_prompt") and ("nondet" in name or name == "gl.exec_prompt"):
                v = kw_value(args, "response_format")
                starstar = any(args[k] == ("OP", "**") and (k == 0 or args[k - 1] == ("OP", ",")) for k in range(len(args)))
                if strval(v) != "json" and not starstar:
                    hit.add("R16")
        if name == "sys.platform" or name.startswith("sys.platform."):
            hit.add("R20")
        if name == "os.environ" or name.startswith("os.environ."):
            hit.add("R20")
        if uses_web and (name.endswith(".headers") or ".headers." in name):
            hit.add("R12")
        i = j if j > i else i + 1
    # .headers after a call or subscript: ") . headers"
    if uses_web:
        for k in range(1, len(ts) - 1):
            if ts[k] == ("OP", ".") and ts[k + 1] == ("NAME", "headers") and ts[k - 1][0] == "OP" and ts[k - 1][1] in ")]":
                hit.add("R12")
    lines = src.splitlines()
    for n, ln in enumerate(lines[:3]):
        if ln.lstrip().startswith("#") and '"Depends"' in ln:
            if n + 1 < len(lines) and lines[n + 1].lstrip().startswith("#"):
                hit.add("R21")
            break
    return hit
