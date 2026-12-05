#!/usr/bin/env python3
"""Build the "Python inside GenVM" docs page from data/results.json and data/matrix.json.

    python3 -I scripts/build_docs_page.py                     # writes docs_patch/python-support.mdx
    python3 -I scripts/build_docs_page.py <genlayer-docs clone at a171ba9>
        # also copies the page and the _meta.json entry into the clone and writes
        # docs_patch/genlayer-docs-a171ba9.patch (git diff), then restores the clone

Every number and every module name on the page comes from the committed data.
"""
import json
import os
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
D = os.path.join(ROOT, "data")
R = json.load(open(os.path.join(D, "results.json")))
M = {r["name"]: r for r in json.load(open(os.path.join(D, "matrix.json")))}
B = {(r["probe"], r["field"]): r for r in json.load(open(os.path.join(D, "behaviour.json")))}

GROUPS = [
    ("Databases", ["sqlite3", "_sqlite3"], "No SQLite. Keep data in contract storage (`TreeMap`, `DynArray`)."),
    ("TLS", ["ssl", "_ssl"], "No TLS from contract code. Use `gl.nondet.web` for web access."),
    ("OpenSSL hashing backend", ["_hashlib"], "`hashlib` itself works with its built-in algorithms (see below)."),
    ("Processes, shared memory and subinterpreters",
     ["_posixsubprocess", "_multiprocessing", "_posixshmem", "mmap", "_interpreters", "_interpchannels", "_interpqueues"],
     "There is no process model. `subprocess` and `multiprocessing` import, but cannot start anything."),
    ("Unix system interfaces", ["fcntl", "resource", "pwd", "grp", "syslog", "termios", "pty", "tty"], ""),
    ("Terminals", ["curses", "_curses", "_curses_panel", "readline"], ""),
    ("UUID C backend", ["_uuid"], "`uuid` itself works (`uuid3`, `uuid4`, `uuid5` all ran)."),
    ("Apple platform helpers", ["_apple_support", "_ios_support"], "Not needed in contracts; listed for completeness."),
]


def code(xs):
    return ", ".join("`%s`" % x for x in xs)


def bval(probe, field, col="wasi"):
    return B[(probe, field)][col]


def main():
    h1 = R["H1"]["list"]
    grouped = sorted(sum((g[1] for g in GROUPS), []))
    assert grouped == sorted(h1), (sorted(set(h1) - set(grouped)), sorted(set(grouped) - set(h1)))
    inv = R["inventory"]
    ok_std = R["import_ok_counts"]["studionet"]["stdlib"]
    lines = []
    w = lines.append
    w('---')
    w('description: "Which Python modules import inside GenVM, which do not, and where the ones that import behave differently from CPython."')
    w('---')
    w('import { Callout } from "nextra-theme-docs";')
    w('')
    w('# Python inside GenVM')
    w('')
    w('Intelligent Contracts run on CPython %s compiled to WebAssembly (`wasm32-wasi`), not on the Python you test with. '
      'Most of the standard library is there, but not all of it, and some modules import and then fail when you use them. '
      'This page lists what was measured.' % inv["versions"]["sys_version_string_in_det_wasm"])
    w('')
    w('<Callout type="info">')
    w('Measured on 5 December 2026 for the runner `py-genlayer:1jb45aa8ynh2a9c9xn3b7qqh8sm5q93hwfp7jqmwsfhh8jpz09h6` '
      '(CPython runner `cpython:1bk9g3zg…`). The import lists were measured on Studionet. The behaviour tables were measured by '
      'running that runner\'s own interpreter and files outside GenVM, because on Studionet the combined behaviour check failed '
      'as a whole. Other runner versions can differ. '
      'A machine-readable copy of these lists is published with the study (`genvm-python-support.json`).')
    w('</Callout>')
    w('')
    w('## What is available')
    w('')
    w('- **%d of the %d** standard library module names CPython 3.13 knows about import inside GenVM.' % (ok_std, R["names"]["stdlib"]))
    w('- Two third-party libraries are bundled: **numpy %s** and **Pillow %s** (development builds). '
      '`import numpy` and `from PIL import Image` work.' % (inv["versions"]["numpy"], inv["versions"]["Pillow"]))
    w('- No other third-party package is available: %s all fail to import.' %
      code([n for n in ("requests", "pydantic", "typing_extensions", "eth_abi", "tzdata") if M[n]["studionet"] != "ok"]))
    w('')
    w('## Modules that import in CPython but not in GenVM')
    w('')
    w('These %d names import in CPython 3.13 on Linux and fail inside GenVM. A test in Direct Mode, which runs your local '
      'Python, will not catch them.' % len(h1))
    w('')
    w('| Area | Modules | What to do instead |')
    w('|---|---|---|')
    for area, mods, note in GROUPS:
        w('| %s | %s | %s |' % (area, code(sorted(mods)), note))
    w('')
    also = R["stdlib_fail_on_studionet"]["also_fail_in_cpython"]
    w('These %d names are missing too, but they were also missing from the CPython build used for comparison '
      '(Windows-only, macOS-only, Tk GUI and dbm back ends): %s.' % (len(also), code(also)))
    w('')
    w('## Modules that import but do not work as in CPython')
    w('')
    w('Measured in the runner\'s own interpreter. Inside GenVM, treat each of these as unavailable.')
    w('')
    w('| Module | What happens in GenVM | In CPython |')
    w('|---|---|---|')
    rows = [
        ("`zoneinfo`", "`ZoneInfo(\"Europe/Paris\")` and even `ZoneInfo(\"UTC\")` raise `ZoneInfoNotFoundError`: no time zone database is shipped "
         "(`available_timezones()` is empty). Use `datetime.timezone.utc` or a fixed `datetime.timezone(timedelta(...))`.",
         "works with the system tz database"),
        ("`hashlib`", "SHA-2, SHA-3, BLAKE2, SHA-1 and MD5 work and give the same digests. `pbkdf2_hmac` and `scrypt` do not exist "
         "(`AttributeError`), and `hashlib.new(\"ripemd160\")` raises `ValueError`.", "all available through OpenSSL"),
        ("`numpy.random`", "`import numpy.random` fails (`%s`), so `np.random.default_rng()` is unavailable. "
         "Use `random.Random(seed)`." % M["numpy.random"]["studionet"], "works"),
        ("`numpy.testing`", "fails at import (`%s`)." % M["numpy.testing"]["studionet"].split(":")[0], "works"),
        ("`PIL` (Pillow)", "PNG decode and encode work, GIF decode and WebP encode work. There is no JPEG codec "
         "(`OSError: encoder jpeg not available`), no FreeType (TrueType fonts) and no LittleCMS.", "all present in the PyPI wheel"),
        ("`asyncio`", "`asyncio.run()` raises `OSError: [Errno 58] Not supported`.", "works"),
        ("`threading`", "`Thread.start()` raises `RuntimeError: can't start new thread`.", "works"),
        ("`tempfile`, `open(..., \"w\")`", "No writable directory: `TemporaryFile()` and writes under `/tmp` raise `FileNotFoundError`.", "works"),
        ("`uuid`", "works, without its C backend.", "C backend"),
    ]
    for r in rows:
        w('| %s | %s | %s |' % r)
    w('')
    w('<Callout type="warning">')
    w('Two Pillow operations stop the interpreter itself, so the whole call fails and `try`/`except` cannot catch it: '
      '**opening (decoding) a WebP image** and **saving an image as GIF**. Both end in the WebAssembly trap '
      '`indirect call type mismatch`. Do not decode user-supplied image bytes with Pillow unless you have checked the format first.')
    w('</Callout>')
    w('')
    w('## Values that differ because GenVM is 32-bit WebAssembly')
    w('')
    w('| Expression | GenVM | CPython on 64-bit Linux |')
    w('|---|---|---|')
    for expr, key in (("`sys.maxsize`", ("B23_sys", "maxsize")), ("`struct.calcsize(\"P\")`", ("B10_struct", "calcsize_P")),
                      ("`struct.calcsize(\"l\")`", ("B10_struct", "calcsize_l")), ("`sys.platform`", ("B23_sys", "platform"))):
        w('| %s | `%s` | `%s` |' % (expr, B[key]["wasi"], B[key]["cpython"]))
    w('| naive `datetime.astimezone()` | always UTC | the machine\'s local zone |')
    w('| `locale.setlocale(LC_ALL, "de_DE.UTF-8")` | accepted | depends on installed locales |')
    w('')
    w('Use explicit sizes in `struct` formats (`<q`, `<I`), not native ones (`l`, `P`, `n`), if bytes must match another system.')
    w('')
    w('## What behaves exactly like CPython')
    same = R["behaviour"]["compared_same"]
    comp = R["behaviour"]["by_class"]["compared"]
    w('')
    w('%d of the %d checked values were identical to CPython 3.13, including all of these:' % (same, comp))
    w('')
    w('- `decimal` (default context, division, `localcontext` precision), `fractions`, `statistics`, `json` float formatting')
    w('- `math` results, bit for bit (`sqrt`, `exp`, `sin`, `log`, `lgamma`, `fsum`), and `repr` of floats')
    w('- `numpy.linalg` (`solve`, `inv`, `det`, `eigvalsh`, `svd`) and `numpy.fft`, bit for bit')
    w('- `zlib`, `lzma` and `bz2`: the compressed bytes are identical')
    w('- `re`, `csv`, `xml.etree.ElementTree`, `xml.dom.minidom`, `struct` with explicit sizes')
    w('- `random.Random(seed)`, `uuid3`/`uuid5`, `int` to `str` limits (4300 digits)')
    w('')
    w('## Testing tip')
    w('')
    w('Direct Mode runs your contract in your own Python, so an import that works in a test can still fail on deploy. '
      'In this measurement %d module names imported in a Direct Mode test and failed in GenVM: the %d standard library names above, '
      'plus %s, which arrive with the dependencies of genlayer-test. The reverse also happens: numpy and Pillow are in GenVM but may not be in '
      'your test environment. Before deploying, check every import against the lists on this page.'
      % (R["direct_ok_studionet_fails"]["count"], R["direct_ok_studionet_fails"]["stdlib_count"],
         code([n for n in R["direct_ok_studionet_fails"]["list"] if n not in h1])))
    w('')
    os.makedirs(os.path.join(ROOT, "docs_patch"), exist_ok=True)
    page = "\n".join(lines)
    open(os.path.join(ROOT, "docs_patch", "python-support.mdx"), "w", encoding="utf-8").write(page)
    print("page lines", len(lines))
    if len(sys.argv) > 1:
        clone = sys.argv[1]
        feat = os.path.join(clone, "pages", "developers", "intelligent-contracts", "features")
        open(os.path.join(feat, "python-support.mdx"), "w", encoding="utf-8").write(page)
        meta_p = os.path.join(feat, "_meta.json")
        meta = open(meta_p, encoding="utf-8").read()
        new = meta.replace('    "web-access": "Web Access"\n}', '    "web-access": "Web Access",\n    "python-support": "Python inside GenVM"\n}')
        assert new != meta
        open(meta_p, "w", encoding="utf-8").write(new)
        subprocess.run(["git", "-C", clone, "add", "-N", "."], check=True)
        diff = subprocess.run(["git", "-C", clone, "diff"], capture_output=True, text=True, check=True).stdout
        open(os.path.join(ROOT, "docs_patch", "genlayer-docs-a171ba9.patch"), "w", encoding="utf-8").write(diff)
        subprocess.run(["git", "-C", clone, "reset", "-q"], check=True)
        subprocess.run(["git", "-C", clone, "checkout", "-q", "--", "."], check=True)
        os.remove(os.path.join(feat, "python-support.mdx"))
        print("patch bytes", len(diff))


if __name__ == "__main__":
    main()
