"""Write the pre-registered control cases (cases/files/*) and their expected verdicts (cases/expected.json).

Every case is derived deterministically from contracts/demo_target.py (or from a small fixture defined
here). This script does not import or run glsourcify. Run: python3 -I scripts/make_cases.py
"""
import io
import json
import os
import zipfile

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
FILES = os.path.join(ROOT, "cases", "files")
BASE_PATH = os.path.join(ROOT, "contracts", "demo_target.py")

BASE = open(BASE_PATH, "rb").read()
B = BASE.decode("utf-8")
HDR, REST = B.split("\n", 1)


def rep(s, old, new, count=1):
    assert s.count(old) >= count, (old, s.count(old))
    return s.replace(old, new, count)


def zipbytes(entries, order=None, date=(2026, 12, 5, 0, 0, 0), compress=zipfile.ZIP_STORED, prefix=b""):
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", compression=compress) as z:
        for name in (order or sorted(entries)):
            zi = zipfile.ZipInfo(name, date_time=date)
            zi.compress_type = compress
            z.writestr(zi, entries[name])
    return prefix + buf.getvalue()


INTRO = (HDR + "\n" + "from genlayer import *\n\n\nclass Intro(gl.Contract):\n"
         "    n: u256\n\n    def __init__(self):\n        self.n = u256(0)\n\n"
         "    @gl.public.view\n    def where(self) -> str:\n        return __file__\n")

ZIP_ENTRIES = {"runner.json": b'{ "Depends": "py-genlayer:1jb45aa8ynh2a9c9xn3b7qqh8sm5q93hwfp7jqmwsfhh8jpz09h6" }',
               "contract/__init__.py": BASE, "contract/util.py": b"X = 1\n"}

WASM = b"\x00asm\x01\x00\x00\x00" + b"\x00" * 24

# (id, description, onchain bytes, claimed bytes, expected)
CASES = []


def case(cid, desc, claimed, expect, onchain=BASE, warnings=None):
    e = {"source_match": expect[0]}
    if len(expect) > 1:
        e["reasons_include"] = list(expect[1])
    if warnings is not None:
        e["warnings_include"] = list(warnings)
    CASES.append((cid, desc, onchain, claimed, e))


enc = lambda s: s.encode("utf-8")  # noqa: E731

# --- positive controls: layout only -------------------------------------------------------
case("C01", "identical bytes", BASE, ("EXACT",))
case("C02", "CRLF line endings", enc(B.replace("\n", "\r\n")), ("EQUIVALENT",))
case("C03", "trailing spaces on every code line",
     enc("\n".join(l + "   " if l.strip() and not l.startswith("#") else l for l in B.split("\n"))), ("EQUIVALENT",))
case("C04", "indentation 4 -> 2 spaces",
     enc("\n".join((" " * ((len(l) - len(l.lstrip(" "))) // 2) + l.lstrip(" ")) for l in B.split("\n"))), ("EQUIVALENT",))
case("C05", "indentation spaces -> tabs (consistent)",
     enc("\n".join(("\t" * ((len(l) - len(l.lstrip(" "))) // 4) + l.lstrip(" ")) for l in B.split("\n"))), ("EQUIVALENT",))
case("C07", "body comment removed, another added",
     enc(rep(rep(B, "        # The owner is passed as a hex string and stored as an Address.\n", ""),
             "    @gl.public.view\n", "    # audited 2026-12-05\n    @gl.public.view\n")), ("EQUIVALENT",))
case("C08", "extra blank lines", enc(rep(B, "\n\nclass", "\n\n\n\n\nclass")), ("EQUIVALENT",))
case("C09", "bracketed expression re-wrapped",
     enc(rep(B, '        return {\n            "owner": self.owner.as_hex,\n            "label": self.label,\n',
             '        return {"owner": self.owner.as_hex, "label": self.label,\n')), ("EQUIVALENT",))
case("C31", "final newline removed", BASE.rstrip(b"\n"), ("EQUIVALENT",))
case("C38", "backslash continuation added between tokens",
     enc(rep(B, "        self.total = u256(int(self.total) + amount)\n",
             "        self.total = \\\n            u256(int(self.total) + amount)\n")), ("EQUIVALENT",))

# --- negative controls: header ------------------------------------------------------------
case("C10", "second header line added (a comment directly under the runner line)",
     enc(HDR + "\n# audited by X\n" + REST), ("NO_MATCH", ["HEADER_DIFFERS"]))
case("C11", "runner pin changed to py-genlayer:test",
     enc(rep(B, "py-genlayer:1jb45aa8ynh2a9c9xn3b7qqh8sm5q93hwfp7jqmwsfhh8jpz09h6", "py-genlayer:test")),
     ("NO_MATCH", ["HEADER_DIFFERS"]))
case("C11b", "runner pin changed to another hash (one character)",
     enc(rep(B, "py-genlayer:1jb45aa8", "py-genlayer:1jb45aa9")), ("NO_MATCH", ["HEADER_DIFFERS"]))
case("C12", "header JSON spacing only (accepted false negative)",
     enc(rep(B, '# { "Depends": "', '# {"Depends": "')), ("NO_MATCH", ["HEADER_DIFFERS"]))

# --- negative controls: body --------------------------------------------------------------
case("C13", "docstring edited", enc(rep(B, "Deterministic only", "Deterministic")), ("NO_MATCH", ["BODY_DIFFERS"]))
case("C14", "whitespace inside a string literal", enc(rep(B, '"amount must be positive"', '"amount must be  positive"')),
     ("NO_MATCH", ["BODY_DIFFERS"]))
case("C15", "quote style changed (accepted false negative)", enc(rep(B, '"amount must be positive"', "'amount must be positive'")),
     ("NO_MATCH", ["BODY_DIFFERS"]))
case("C16", "unused import added", enc(rep(B, "import typing\n", "import json\nimport typing\n")), ("NO_MATCH", ["BODY_DIFFERS"]))
case("C17", "imports reordered", enc(rep(B, "import typing\n\nfrom genlayer import *\n", "from genlayer import *\n\nimport typing\n")),
     ("NO_MATCH", ["BODY_DIFFERS"]))
case("C18", "star import narrowed", enc(rep(B, "from genlayer import *", "from genlayer import gl, Address, u256")),
     ("NO_MATCH", ["BODY_DIFFERS"]))
case("C19", "Cyrillic a (U+0430) in an identifier", enc(B.replace("self.label", "self.l\u0430bel")),
     ("NO_MATCH", ["BODY_DIFFERS"]), warnings=["NON_ASCII_IDENTIFIER"])
case("C20", "fullwidth l (U+FF4C) in an identifier: Python NFKC-folds it (accepted false negative)",
     enc(B.replace("self.label", "self.\uff4cabel")), ("NO_MATCH", ["BODY_DIFFERS"]), warnings=["NON_ASCII_IDENTIFIER"])
case("C21", "Cyrillic o (U+043E) inside a string literal", enc(rep(B, '"amount must be positive"', '"am\u043eunt must be positive"')),
     ("NO_MATCH", ["BODY_DIFFERS"]))
case("C26", "1000-style literal with underscore", enc(rep(B, "u256(0)", "u256(0_0)")), ("NO_MATCH", ["BODY_DIFFERS"]))
case("C27", "redundant parentheses (accepted false negative)", enc(rep(B, "if amount <= 0:", "if (amount <= 0):")),
     ("NO_MATCH", ["BODY_DIFFERS"]))
case("C28", "comparison weakened (> to >=)", enc(rep(B, "+ amount > int(self.limit)", "+ amount >= int(self.limit)")),
     ("NO_MATCH", ["BODY_DIFFERS"]))
case("C30", "empty claimed source", b"", ("NO_MATCH", ["REFUSED_CLAIMED:NO_PY_HEADER"]))
case("C32", "spacing inside an f-string field (accepted false negative)",
     enc(rep(B, 'f"limit {int(self.limit)} reached"', 'f"limit { int(self.limit) } reached"')), ("NO_MATCH", ["BODY_DIFFERS"]))
case("C33", "two statements joined with ;",
     enc(rep(B, "        self.label = label\n        self.limit = u256(limit)\n", "        self.label = label; self.limit = u256(limit)\n")),
     ("NO_MATCH", ["BODY_DIFFERS"]))
case("C39", "method renamed", enc(rep(B, "def describe(", "def describe_(")), ("NO_MATCH", ["BODY_DIFFERS"]))
case("C40", "decorator view -> write", enc(rep(B, "    @gl.public.view\n", "    @gl.public.write\n")), ("NO_MATCH", ["BODY_DIFFERS"]))

# --- refusals -----------------------------------------------------------------------------
case("C06", "inconsistent tabs and spaces (TabError)",
     enc(rep(B, "        self.label = label\n", "\tself.label = label\n")), ("NO_MATCH", ["REFUSED_CLAIMED:"]))
case("C22", "U+202E (right-to-left override) inside a comment",
     enc(rep(B, "# The owner is passed", "# The \u202eowner is passed")), ("NO_MATCH", ["REFUSED_CLAIMED:INVISIBLE"]))
case("C23", "zero-width space inside a comment",
     enc(rep(B, "# The owner is passed", "# The\u200b owner is passed")), ("NO_MATCH", ["REFUSED_CLAIMED:INVISIBLE"]))
case("C24", "UTF-8 byte-order mark", b"\xef\xbb\xbf" + BASE, ("NO_MATCH", ["REFUSED_CLAIMED:BOM"]))
case("C25", "lone CR inside a comment", enc(rep(B, "# The owner is passed", "# The owner\ris passed")),
     ("NO_MATCH", ["REFUSED_CLAIMED:LONE_CR"]))
case("C29", "non-UTF-8 byte inside a comment", rep(BASE.decode("latin-1"), "# The owner is passed", "# The owner\xff is passed").encode("latin-1"),
     ("NO_MATCH", ["REFUSED_CLAIMED:NOT_UTF8"]))
case("C34", "self-introspecting contract, comment-only change (INTROSPECTION tripwire)",
     enc(INTRO.replace("    @gl.public.view", "    # where am I\n    @gl.public.view")), ("NO_MATCH", ["REFUSED_ONCHAIN:INTROSPECTION"]),
     onchain=enc(INTRO))
case("C34b", "self-introspecting contract, identical bytes", enc(INTRO), ("EXACT",), onchain=enc(INTRO))
case("C41", "form feed between statements", enc(rep(B, "\n\nclass", "\n\x0c\nclass")), ("NO_MATCH", ["REFUSED_CLAIMED:FORMFEED_VT"]))

# --- warnings on exact matches ------------------------------------------------------------
TROJAN = enc(rep(B, "# The owner is passed", "# The \u202eowner is passed"))
case("C37", "on-chain code carries U+202E; claimed is byte-identical", TROJAN, ("EXACT",), onchain=TROJAN,
     warnings=["INVISIBLE_ONCHAIN"])

# --- zip and wasm -------------------------------------------------------------------------
Z = zipbytes(ZIP_ENTRIES)
case("C35", "zip: identical bytes", Z, ("EXACT",), onchain=Z)
case("C35b", "zip: same entries, other timestamps and order", zipbytes(ZIP_ENTRIES, order=["contract/util.py", "runner.json", "contract/__init__.py"],
     date=(2030, 1, 1, 12, 0, 0)), ("EQUIVALENT",), onchain=Z)
case("C35c", "zip: one entry changed", zipbytes(dict(ZIP_ENTRIES, **{"contract/util.py": b"X = 2\n"})), ("NO_MATCH", ["ENTRIES_DIFFER"]), onchain=Z)
case("C35d", "zip: compressed entries", zipbytes(ZIP_ENTRIES, compress=zipfile.ZIP_DEFLATED), ("NO_MATCH", ["REFUSED_CLAIMED:ZIP_COMPRESSED"]), onchain=Z)
case("C35e", "zip: claimed is the plain text of the main entry", BASE, ("NO_MATCH", ["KIND_DIFFERS"]), onchain=Z)
case("C35f", "zip: bytes prepended before the first entry", zipbytes(ZIP_ENTRIES, prefix=b"#junk\n"), ("NO_MATCH", ["KIND_DIFFERS"]), onchain=Z)
case("C36", "wasm: identical bytes", WASM, ("EXACT",), onchain=WASM)
case("C36b", "wasm: one byte changed", WASM[:-1] + b"\x01", ("NO_MATCH", ["REFUSED_ONCHAIN:WASM"]), onchain=WASM)


def main():
    os.makedirs(FILES, exist_ok=True)
    out = []
    blobs = {}
    for cid, desc, onchain, claimed, exp in CASES:
        for role, data in (("onchain", onchain), ("claimed", claimed)):
            if data == BASE:
                name = "base.py"
            else:
                name = f"{cid}.{role}.bin"
            blobs[name] = data
            exp_role = name
            if role == "onchain":
                on = exp_role
            else:
                cl = exp_role
        out.append({"id": cid, "description": desc, "onchain": on, "claimed": cl, "expect": exp})
    for name, data in blobs.items():
        if name == "base.py":
            continue
        with open(os.path.join(FILES, name), "wb") as f:
            f.write(data)
    with open(os.path.join(ROOT, "cases", "expected.json"), "w") as f:
        json.dump({"base": "contracts/demo_target.py", "cases": out}, f, indent=1, ensure_ascii=True)
        f.write("\n")
    print(len(out), "cases,", len(blobs) - 1, "files")


if __name__ == "__main__":
    main()
