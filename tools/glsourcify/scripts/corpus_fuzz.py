"""S2: soundness and completeness on the pinned upstream corpus, against an independent AST oracle.

python3.13 -I scripts/corpus_fuzz.py --repos /path/to/clones [--out data/corpus_fuzz.json]

The repos directory must hold genvm, genlayer-studio, genlayer-docs, genlayer-py and genlayer-js checked out
at the commits in PREREG.md. Seeds are derived from each file's path, so the run is reproducible.
"""
import ast
import hashlib
import io
import json
import os
import random
import sys
import tokenize

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
from glsourcify.canon import gs_compare  # noqa: E402

REPOS = {"genvm": "abb71bf891695b737e6a4f5211f4740a3b25543d",
         "genlayer-studio": "c94072951e483510329670aa427fba3fa6944f45",
         "genlayer-docs": "264e880c4b432e29166db62d8d6d6266b65ebfd5",
         "genlayer-py": "38dc2bec7d739f546f25a9b9d31959dc5c61b435",
         "genlayer-js": "1b7f50a3a3f2963ea857941b0fb386081dd5c326"}
LAYOUT = ["crlf", "reindent", "comment", "trailing", "blank", "nofinalnl"]
TOKEN = ["name", "number", "string", "op", "delete"]
OPSWAP = {"+": "-", "-": "+", "<": ">", ">": "<", "<=": ">=", ">=": "<=", "==": "!=", "!=": "==", "*": "/", "/": "*",
          "%": "//", "//": "%", "&": "|", "|": "&", "+=": "-=", "-=": "+="}


def corpus(repos):
    out = []
    for name in sorted(REPOS):
        base = os.path.join(repos, name)
        for dp, dn, fn in os.walk(base):
            dn[:] = sorted(d for d in dn if d not in (".git", "node_modules"))
            for f in sorted(fn):
                if not f.endswith(".py"):
                    continue
                p = os.path.join(dp, f)
                b = open(p, "rb").read()
                if not (b.startswith(b"# {") or b.startswith(b"# v")):
                    continue
                try:
                    compile(b.decode("utf-8"), "<c>", "exec", dont_inherit=True)
                except Exception:
                    continue
                out.append((os.path.relpath(p, repos), b))
    return out


def header(text):
    text = text.replace("\r\n", "\n")
    h = []
    for ln in text.split("\n"):
        if not ln.startswith("#"):
            break
        h.append(ln)
    return h


def oracle_same(a, b):
    ta, tb = a.decode("utf-8"), b.decode("utf-8")
    if header(ta) != header(tb):
        return False
    return ast.dump(ast.parse(ta), include_attributes=False) == ast.dump(ast.parse(tb), include_attributes=False)


def analyse(text):
    """logical-line starts: list of (line_no, indent_level); NEWLINE lines; tokens."""
    toks = list(tokenize.generate_tokens(io.StringIO(text).readline))
    starts, nl_lines = [], []
    level = 0
    expect_start = True
    for t in toks:
        if t.type == tokenize.INDENT:
            level += 1
            continue
        if t.type == tokenize.DEDENT:
            level -= 1
            continue
        if t.type in (tokenize.NL, tokenize.COMMENT, tokenize.ENCODING, tokenize.ENDMARKER):
            continue
        if t.type == tokenize.NEWLINE:
            nl_lines.append(t.start[0])
            expect_start = True
            continue
        if expect_start:
            starts.append((t.start[0], level))
            expect_start = False
    return toks, starts, nl_lines


def lines_of(text):
    return text.split("\n")


def m_layout(kind, text, rnd, hlen):
    toks, starts, nl_lines = analyse(text)
    L = lines_of(text)
    starts = [s for s in starts if s[0] > hlen + 1]  # never touch the line right under the header
    if kind == "crlf":
        return text.replace("\n", "\r\n")
    if kind == "nofinalnl":
        return text.rstrip("\n")
    if kind == "reindent":
        unit = rnd.choice([" ", "  ", "   ", " " * 8, "\t"])
        for ln, lvl in starts:
            L[ln - 1] = unit * lvl + L[ln - 1].lstrip(" \t")
        return "\n".join(L)
    if kind == "trailing":
        for ln in rnd.sample(nl_lines, min(len(nl_lines), 1 + rnd.randrange(5))):
            L[ln - 1] = L[ln - 1] + " " * (1 + rnd.randrange(4))
        return "\n".join(L)
    if not starts:
        return None
    picks = sorted(rnd.sample(starts, min(len(starts), 1 + rnd.randrange(3))), reverse=True)
    for ln, lvl in picks:
        ind = L[ln - 1][:len(L[ln - 1]) - len(L[ln - 1].lstrip(" \t"))]
        L.insert(ln - 1, ind + "# glsourcify fuzz comment" if kind == "comment" else "")
    return "\n".join(L)


def splice(text, start, end, new):
    L = lines_of(text)
    offs = [0]
    for ln in L:
        offs.append(offs[-1] + len(ln) + 1)
    a = offs[start[0] - 1] + start[1]
    b = offs[end[0] - 1] + end[1]
    return text[:a] + new + text[b:]


def m_token(kind, text, rnd, hlen):
    toks, starts, nl_lines = analyse(text)
    code = [t for t in toks if t.start[0] > hlen]
    if kind == "name":
        c = [t for t in code if t.type == tokenize.NAME]
        if not c:
            return None
        t = rnd.choice(c)
        return splice(text, t.start, t.end, t.string + "_x")
    if kind == "number":
        c = [t for t in code if t.type == tokenize.NUMBER]
        if not c:
            return None
        t = rnd.choice(c)
        return splice(text, t.start, t.end, t.string + "1")
    if kind == "string":
        c = [t for t in code if t.type == tokenize.STRING]
        if not c:
            return None
        t = rnd.choice(c)
        s = t.string
        i = 0
        while s[i] not in "'\"":
            i += 1
        q = 3 if s[i:i + 3] in ('"""', "'''") else 1
        return splice(text, t.start, t.end, s[:i + q] + "z" + s[i + q:])
    if kind == "op":
        c = [t for t in code if t.type == tokenize.OP and t.string in OPSWAP]
        if not c:
            return None
        t = rnd.choice(c)
        return splice(text, t.start, t.end, OPSWAP[t.string])
    if kind == "delete":
        single = [ln for ln, lvl in starts if ln in nl_lines and ln > hlen]
        if not single:
            return None
        ln = rnd.choice(single)
        L = lines_of(text)
        del L[ln - 1]
        return "\n".join(L)
    raise ValueError(kind)


def compiles(text):
    try:
        compile(text, "<m>", "exec", dont_inherit=True)
        return True
    except Exception:
        return False


def run(repos):
    files = corpus(repos)
    seen = {}
    res = {"python": "%d.%d.%d" % sys.version_info[:3], "repos": REPOS, "files": [], "mutants": 0, "dropped_not_compiling": 0,
           "dropped_no_target": 0, "soundness_violations": [], "layout": {"oracle_same": 0, "equivalent": 0, "refused_original": 0,
           "not_equivalent": []}, "token": {"oracle_differs": 0, "no_match": 0, "oracle_same": 0, "oracle_same_no_match": 0},
           "by_kind": {}}
    for rel, b in files:
        h = hashlib.sha256(b).hexdigest()
        rid = rel.split(os.sep)[0] + "/" + h[:16]  # recorded id: repository + content hash (the seed below still uses the path)
        dup = h in seen
        res["files"].append({"id": rid, "sha256": h, "duplicate_of": seen.get(h)})
        if dup:
            continue
        seen[h] = rid
        text = b.decode("utf-8")
        hlen = len(header(text))
        rnd = random.Random(int(hashlib.sha256(rel.encode()).hexdigest()[:16], 16))
        orig_refused = None
        for i in range(40):
            layout = i < 20
            if layout:
                kinds = [LAYOUT[i % 6]] if i < 12 else rnd.sample(LAYOUT[:5], 2 + (i % 2))
                kinds.sort(key=lambda k: k == "crlf")  # line-ending change last, so edits never split a \r\n
                m = text
                for k in kinds:
                    m = m_layout(k, m, rnd, hlen) if m is not None else None
                kname = "+".join(kinds)
            else:
                kname = TOKEN[i % 5]
                m = m_token(kname, text, rnd, hlen)
            if m is None:
                res["dropped_no_target"] += 1
                continue
            if not compiles(m):
                res["dropped_not_compiling"] += 1
                continue
            mb = m.encode("utf-8")
            res["mutants"] += 1
            r = gs_compare(b, mb)
            same = oracle_same(b, mb)
            tool_same = r["source_match"] in ("EXACT", "EQUIVALENT")
            bk = res["by_kind"].setdefault(("L:" if layout else "T:") + kname, {"n": 0, "tool_same": 0, "oracle_same": 0})
            bk["n"] += 1
            bk["tool_same"] += tool_same
            bk["oracle_same"] += same
            if tool_same and not same:
                res["soundness_violations"].append({"file": rid, "mutant": i, "kind": kname})
            if layout:
                if not same:
                    continue
                if any(x.startswith("REFUSED_ONCHAIN") for x in r["reasons"]):
                    res["layout"]["refused_original"] += 1
                    orig_refused = r["reasons"]
                    continue
                res["layout"]["oracle_same"] += 1
                if tool_same:
                    res["layout"]["equivalent"] += 1
                else:
                    res["layout"]["not_equivalent"].append({"file": rid, "mutant": i, "kind": kname, "reasons": r["reasons"]})
            else:
                if same:
                    res["token"]["oracle_same"] += 1
                    res["token"]["oracle_same_no_match"] += (not tool_same)
                else:
                    res["token"]["oracle_differs"] += 1
                    res["token"]["no_match"] += (not tool_same)
        if orig_refused:
            res.setdefault("refused_originals", []).append({"file": rid, "reasons": orig_refused})
    res["unique_files"] = len(seen)
    lo = res["layout"]
    lo["completeness"] = lo["equivalent"] / lo["oracle_same"] if lo["oracle_same"] else None
    return res


if __name__ == "__main__":
    repos = sys.argv[sys.argv.index("--repos") + 1]
    r = run(repos)
    lo, to = r["layout"], r["token"]
    print(f"S2 corpus: {r['unique_files']} unique files ({len(r['files'])} files), {r['mutants']} mutants scored "
          f"(dropped: {r['dropped_not_compiling']} not compiling, {r['dropped_no_target']} no target)")
    print(f"S2a soundness violations: {len(r['soundness_violations'])}")
    print(f"S2b layout completeness: {lo['equivalent']} / {lo['oracle_same']} = {lo['completeness']:.4f} "
          f"(refused originals: {lo['refused_original']})")
    print(f"S2c token mutants changing the AST -> NO_MATCH: {to['no_match']} / {to['oracle_differs']}; "
          f"AST-preserving token mutants: {to['oracle_same']} ({to['oracle_same_no_match']} NO_MATCH)")
    if "--out" in sys.argv:
        with open(os.path.join(ROOT, sys.argv[sys.argv.index("--out") + 1]), "w") as f:
            json.dump(r, f, indent=1, ensure_ascii=True)
            f.write("\n")
