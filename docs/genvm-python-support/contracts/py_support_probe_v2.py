# { "Depends": "py-genlayer:1jb45aa8ynh2a9c9xn3b7qqh8sm5q93hwfp7jqmwsfhh8jpz09h6" }
"""PySupportProbe v2 (B17 split, see scripts/build_probe_v2.py): which Python modules import inside GenVM, and how 25 of them behave.

Read-only probe for docs/genvm-python-support. It has three view methods and no write
method. Everything between the "probe core" markers is plain Python with no GenLayer
dependency, so the same text runs unchanged in CPython, in genlayer-test Direct Mode,
in the runner's own cpython.det.wasm under a stock WASI host, and on studionet.

  imports()    tries importlib.import_module(name) for every name in NAMES, in order,
               and returns {"name": "ok" | "<ExceptionType>: <message>"}
  imports_range(lo, hi)  the same for NAMES[lo:hi] (fallback only, if imports() fails)
  behaviour()  runs the 25 behaviour probes B01..B25 plus an environment record M00

Both return canonical JSON (sorted keys, no spaces, ASCII only).
"""

# --- probe core begin ---
import importlib
import json
import sys

STDLIB_NAMES = [
    "__future__", "_abc", "_aix_support", "_android_support", "_apple_support", "_ast",
    "_asyncio", "_bisect", "_blake2", "_bz2", "_codecs", "_codecs_cn", "_codecs_hk",
    "_codecs_iso2022", "_codecs_jp", "_codecs_kr", "_codecs_tw", "_collections",
    "_collections_abc", "_colorize", "_compat_pickle", "_compression", "_contextvars", "_csv",
    "_ctypes", "_curses", "_curses_panel", "_datetime", "_dbm", "_decimal", "_elementtree",
    "_frozen_importlib", "_frozen_importlib_external", "_functools", "_gdbm", "_hashlib",
    "_heapq", "_imp", "_interpchannels", "_interpqueues", "_interpreters", "_io",
    "_ios_support", "_json", "_locale", "_lsprof", "_lzma", "_markupbase", "_md5",
    "_multibytecodec", "_multiprocessing", "_opcode", "_opcode_metadata", "_operator",
    "_osx_support", "_overlapped", "_pickle", "_posixshmem", "_posixsubprocess", "_py_abc",
    "_pydatetime", "_pydecimal", "_pyio", "_pylong", "_pyrepl", "_queue", "_random", "_scproxy",
    "_sha1", "_sha2", "_sha3", "_signal", "_sitebuiltins", "_socket", "_sqlite3", "_sre",
    "_ssl", "_stat", "_statistics", "_string", "_strptime", "_struct", "_suggestions",
    "_symtable", "_sysconfig", "_thread", "_threading_local", "_tkinter", "_tokenize",
    "_tracemalloc", "_typing", "_uuid", "_warnings", "_weakref", "_weakrefset", "_winapi",
    "_wmi", "_zoneinfo", "abc", "antigravity", "argparse", "array", "ast", "asyncio", "atexit",
    "base64", "bdb", "binascii", "bisect", "builtins", "bz2", "cProfile", "calendar", "cmath",
    "cmd", "code", "codecs", "codeop", "collections", "colorsys", "compileall", "concurrent",
    "configparser", "contextlib", "contextvars", "copy", "copyreg", "csv", "ctypes", "curses",
    "dataclasses", "datetime", "dbm", "decimal", "difflib", "dis", "doctest", "email",
    "encodings", "ensurepip", "enum", "errno", "faulthandler", "fcntl", "filecmp", "fileinput",
    "fnmatch", "fractions", "ftplib", "functools", "gc", "genericpath", "getopt", "getpass",
    "gettext", "glob", "graphlib", "grp", "gzip", "hashlib", "heapq", "hmac", "html", "http",
    "idlelib", "imaplib", "importlib", "inspect", "io", "ipaddress", "itertools", "json",
    "keyword", "linecache", "locale", "logging", "lzma", "mailbox", "marshal", "math",
    "mimetypes", "mmap", "modulefinder", "msvcrt", "multiprocessing", "netrc", "nt", "ntpath",
    "nturl2path", "numbers", "opcode", "operator", "optparse", "os", "pathlib", "pdb", "pickle",
    "pickletools", "pkgutil", "platform", "plistlib", "poplib", "posix", "posixpath", "pprint",
    "profile", "pstats", "pty", "pwd", "py_compile", "pyclbr", "pydoc", "pydoc_data", "pyexpat",
    "queue", "quopri", "random", "re", "readline", "reprlib", "resource", "rlcompleter",
    "runpy", "sched", "secrets", "select", "selectors", "shelve", "shlex", "shutil", "signal",
    "site", "smtplib", "socket", "socketserver", "sqlite3", "sre_compile", "sre_constants",
    "sre_parse", "ssl", "stat", "statistics", "string", "stringprep", "struct", "subprocess",
    "symtable", "sys", "sysconfig", "syslog", "tabnanny", "tarfile", "tempfile", "termios",
    "textwrap", "this", "threading", "time", "timeit", "tkinter", "token", "tokenize",
    "tomllib", "trace", "traceback", "tracemalloc", "tty", "turtle", "turtledemo", "types",
    "typing", "unicodedata", "unittest", "urllib", "uuid", "venv", "warnings", "wave",
    "weakref", "webbrowser", "winreg", "winsound", "wsgiref", "xml", "xmlrpc", "zipapp",
    "zipfile", "zipimport", "zlib", "zoneinfo",
]

EXTRA_NAMES = [
    # bundled with the runner (cpython py/libs)
    "numpy", "numpy.linalg", "numpy.fft", "numpy.random", "numpy.polynomial", "numpy.ma",
    "numpy.lib", "numpy.strings", "numpy.testing", "numpy.typing",
    "PIL", "PIL.Image", "PIL.ImageDraw", "PIL.ImageFont", "PIL.ImageFilter", "PIL.ImageOps",
    "PIL.PngImagePlugin", "PIL.JpegImagePlugin", "PIL.WebPImagePlugin", "PIL.GifImagePlugin",
    "PIL.features",
    # the runner's own libraries
    "genlayer", "cloudpickle",
    # third-party names builders commonly reach for (not expected to be shipped)
    "tzdata", "requests", "pydantic", "typing_extensions", "eth_abi",
    # negative control: a name that exists nowhere
    "zz_genvm_no_such_module_58",
]

NAMES = STDLIB_NAMES + EXTRA_NAMES


def _err(e):
    s = type(e).__name__ + ": " + str(e)
    return s[:200]


def _canon(obj):
    return json.dumps(obj, sort_keys=True, separators=(",", ":"), ensure_ascii=True)


def probe_imports(lo=0, hi=None):
    out = {}
    for name in NAMES[lo:hi]:
        try:
            importlib.import_module(name)
            out[name] = "ok"
        except BaseException as e:  # noqa: BLE001 - SystemExit and friends are outcomes too
            out[name] = _err(e)
    return _canon(out)


def _run(fields, key, fn):
    try:
        v = fn()
        fields[key] = v if isinstance(v, str) else repr(v)
    except BaseException as e:  # noqa: BLE001
        fields[key] = "!" + _err(e)


PNG_2X2_B64 = (
    "iVBORw0KGgoAAAANSUhEUgAAAAIAAAACCAIAAAD91JpzAAAAFElEQVR42mP4z8DAAMIM/////w8AH+4F+2BscPIAAAAASUVORK5CYII="
)


def _b01(f):
    import decimal
    from decimal import Decimal
    _run(f, "context", lambda: (decimal.getcontext().prec, str(decimal.getcontext().rounding)))
    _run(f, "one_seventh", lambda: str(Decimal(1) / Decimal(7)))
    _run(f, "point_sum", lambda: str(Decimal("0.1") + Decimal("0.2")))
    _run(f, "from_float", lambda: str(Decimal(0.1)))

    def _sqrt50():
        with decimal.localcontext() as c:
            c.prec = 50
            return str(Decimal(2).sqrt())
    _run(f, "sqrt2_prec50", _sqrt50)
    _run(f, "c_impl", lambda: decimal.__name__ + "/" + type(decimal.Decimal).__module__)


def _b02(f):
    from fractions import Fraction
    _run(f, "sum", lambda: str(Fraction(1, 3) + Fraction(1, 6)))
    _run(f, "from_float", lambda: str(Fraction(0.1)))
    _run(f, "limit", lambda: str(Fraction(3.141592653589793).limit_denominator(1000)))


def _b03(f):
    _run(f, "dumps_floats", lambda: json.dumps([0.1, 1e16, 1 / 3, 2.5e-308, 1e22]))
    _run(f, "dumps_inf", lambda: json.dumps([float("inf"), float("nan")]))
    _run(f, "loads_big", lambda: repr(json.loads("[1e400, 12345678901234567890, 0.30000000000000004]")))
    _run(f, "dumps_unicode", lambda: json.dumps("café ☃"))
    _run(f, "c_scanner", lambda: repr(json.scanner.c_make_scanner is not None))


def _b04(f):
    import re
    _run(f, "findall_unicode", lambda: re.findall(r"\w+", "héllo wörld 123 ٣"))
    _run(f, "sub", lambda: re.sub(r"(\d+)", r"<\1>", "a1b22c333"))
    _run(f, "ignorecase", lambda: bool(re.fullmatch("STRASSE", "straße", re.IGNORECASE)))
    _run(f, "split", lambda: re.split(r"[,;]\s*", "a, b;c ,d"))


def _b05(f):
    import hashlib
    _run(f, "algorithms_available", lambda: sorted(hashlib.algorithms_available))
    _run(f, "algorithms_guaranteed", lambda: sorted(hashlib.algorithms_guaranteed))
    _run(f, "sha256", lambda: hashlib.sha256(b"abc").hexdigest())
    _run(f, "sha3_256", lambda: hashlib.sha3_256(b"abc").hexdigest())
    _run(f, "md5", lambda: hashlib.md5(b"abc").hexdigest())
    _run(f, "blake2b_16", lambda: hashlib.blake2b(b"abc", digest_size=16).hexdigest())
    _run(f, "new_ripemd160", lambda: hashlib.new("ripemd160", b"abc").hexdigest())
    _run(f, "pbkdf2", lambda: hashlib.pbkdf2_hmac("sha256", b"pw", b"salt", 1000).hex())
    _run(f, "scrypt", lambda: hashlib.scrypt(b"pw", salt=b"salt", n=16, r=1, p=1).hex())


def _b06(f):
    import datetime
    import zoneinfo

    def _paris():
        z = zoneinfo.ZoneInfo("Europe/Paris")
        return str(datetime.datetime(2026, 7, 1, 12, 0, tzinfo=z).utcoffset())
    _run(f, "paris_offset", _paris)
    _run(f, "utc_key", lambda: zoneinfo.ZoneInfo("UTC").key)
    _run(f, "available_count", lambda: len(zoneinfo.available_timezones()))
    _run(f, "tzpath", lambda: list(zoneinfo.TZPATH))
    _run(f, "fixed_offset", lambda: str(datetime.datetime(2026, 1, 1, tzinfo=datetime.timezone(datetime.timedelta(hours=5, minutes=30))).isoformat()))


def _b07(f):
    import datetime
    _run(f, "now_utc_type", lambda: type(datetime.datetime.now(datetime.timezone.utc)).__name__)
    _run(f, "now_utc_tz", lambda: str(datetime.datetime.now(datetime.timezone.utc).tzinfo))
    _run(f, "now_utc_value", lambda: datetime.datetime.now(datetime.timezone.utc).isoformat())
    _run(f, "fromisoformat", lambda: datetime.datetime.fromisoformat("2026-12-05T10:00:00+01:00").isoformat())
    _run(f, "strptime", lambda: datetime.datetime.strptime("05/12/2026 10:30", "%d/%m/%Y %H:%M").isoformat())
    _run(f, "strftime", lambda: datetime.datetime(2026, 12, 5, 10, 30).strftime("%A %d %B %Y %I:%M %p"))
    _run(f, "astimezone_naive", lambda: datetime.datetime(2026, 12, 5, 10, 30).astimezone().utcoffset())


def _b08(f):
    import locale
    _run(f, "setlocale_default", lambda: locale.setlocale(locale.LC_ALL, ""))
    _run(f, "getlocale", lambda: locale.getlocale())
    _run(f, "decimal_point", lambda: locale.localeconv()["decimal_point"])
    _run(f, "setlocale_de", lambda: locale.setlocale(locale.LC_ALL, "de_DE.UTF-8"))
    _run(f, "preferred_encoding", lambda: locale.getpreferredencoding(False))
    _run(f, "reset_C", lambda: locale.setlocale(locale.LC_ALL, "C"))


def _b09(f):
    import statistics as st
    d = [1, 2, 3, 4, 5, 6, 7, 8, 9, 10]
    _run(f, "mean", lambda: st.mean(d))
    _run(f, "median", lambda: st.median(d))
    _run(f, "stdev", lambda: st.stdev(d))
    _run(f, "fmean", lambda: st.fmean([0.1, 0.2, 0.3]))
    _run(f, "normal_cdf", lambda: st.NormalDist(0, 1).cdf(1.96))
    _run(f, "correlation", lambda: st.correlation(d, [x * x for x in d]))


def _b10(f):
    import struct
    _run(f, "pack_double", lambda: struct.pack("<d", 0.1).hex())
    _run(f, "pack_q", lambda: struct.pack(">q", -1).hex())
    _run(f, "calcsize_P", lambda: struct.calcsize("P"))
    _run(f, "calcsize_l", lambda: struct.calcsize("l"))
    _run(f, "calcsize_native_n", lambda: struct.calcsize("n"))
    _run(f, "unpack_e", lambda: struct.unpack("<e", bytes.fromhex("003c"))[0])


def _b11(f):
    import hashlib
    import zlib
    data = b"GenLayer " * 200
    _run(f, "zlib_version", lambda: zlib.ZLIB_VERSION)
    _run(f, "crc32", lambda: zlib.crc32(data))
    _run(f, "adler32", lambda: zlib.adler32(data))
    _run(f, "compress_sha256", lambda: hashlib.sha256(zlib.compress(data, 9)).hexdigest())
    _run(f, "roundtrip", lambda: zlib.decompress(zlib.compress(data)) == data)


def _b12(f):
    import hashlib
    import lzma
    data = b"GenLayer " * 200
    _run(f, "roundtrip", lambda: lzma.decompress(lzma.compress(data)) == data)
    _run(f, "compress_xz_sha256", lambda: hashlib.sha256(lzma.compress(data, preset=6)).hexdigest())
    _run(f, "check_sha256_supported", lambda: lzma.is_check_supported(lzma.CHECK_SHA256))


def _b13(f):
    import bz2
    import hashlib
    data = b"GenLayer " * 200
    _run(f, "roundtrip", lambda: bz2.decompress(bz2.compress(data)) == data)
    _run(f, "compress_sha256", lambda: hashlib.sha256(bz2.compress(data, 9)).hexdigest())


def _b14(f):
    import csv
    import io
    text = 'name,score,note\r\n"Doe, Jane",3.5,"said ""hi"""\r\nBob,4,\r\n'
    _run(f, "reader", lambda: list(csv.reader(io.StringIO(text))))
    _run(f, "dictreader", lambda: [dict(r) for r in csv.DictReader(io.StringIO(text))])

    def _w():
        b = io.StringIO()
        csv.writer(b).writerows([["a,b", 1, 2.5], ['q"q', None, True]])
        return b.getvalue()
    _run(f, "writer", _w)
    _run(f, "sniff", lambda: csv.Sniffer().sniff("a;b;c\n1;2;3\n").delimiter)


def _b15(f):
    import xml.etree.ElementTree as ET
    doc = "<root><item id='1'>alpha</item><item id='2'>beta &amp; gamma</item></root>"
    _run(f, "findall", lambda: [(e.get("id"), e.text) for e in ET.fromstring(doc).findall("item")])
    _run(f, "tostring", lambda: ET.tostring(ET.fromstring(doc), encoding="unicode"))
    _run(f, "expat_version", lambda: __import__("pyexpat").EXPAT_VERSION)
    _run(f, "c_accelerator", lambda: ET.Element.__module__)

    def _dom():
        import xml.dom.minidom
        return xml.dom.minidom.parseString(doc).documentElement.tagName
    _run(f, "minidom", _dom)


def _b16(f):
    import numpy as np
    _run(f, "version", lambda: np.__version__)
    _run(f, "solve", lambda: np.linalg.solve(np.array([[3.0, 1.0], [1.0, 2.0]]), np.array([9.0, 8.0])).tolist())
    _run(f, "det", lambda: float(np.linalg.det(np.array([[1.0, 2.0], [3.0, 4.0]]))))
    _run(f, "inv", lambda: np.linalg.inv(np.array([[4.0, 7.0], [2.0, 6.0]])).tolist())
    _run(f, "eigvals_sym", lambda: np.linalg.eigvalsh(np.array([[2.0, 1.0], [1.0, 2.0]])).tolist())
    _run(f, "svd", lambda: np.linalg.svd(np.array([[3.0, 0.0], [4.0, 5.0]]), compute_uv=False).tolist())
    _run(f, "rng42", lambda: np.random.default_rng(42).random(3).tolist())
    _run(f, "sum_float", lambda: float(np.sum(np.arange(1, 1001) * 0.1)))
    _run(f, "fft", lambda: np.round(np.abs(np.fft.fft([1.0, 2.0, 3.0, 4.0])), 12).tolist())


def _b17(f):
    import base64
    import io
    from PIL import Image, features
    _run(f, "version", lambda: __import__("PIL").__version__)

    def _png():
        im = Image.open(io.BytesIO(base64.b64decode(PNG_2X2_B64)))
        im.load()
        return [im.format, im.mode, list(im.size), [im.getpixel((x, y)) for y in range(2) for x in range(2)]]
    _run(f, "png_decode", _png)

    def _rt(fmt):
        def g():
            im = Image.new("RGB", (4, 4), (10, 20, 30))
            b = io.BytesIO()
            im.save(b, fmt)
            b.seek(0)
            im2 = Image.open(b)
            im2.load()
            return [im2.format, list(im2.size)]
        return g
    _run(f, "png_roundtrip", _rt("PNG"))
    _run(f, "jpeg_roundtrip", _rt("JPEG"))
    def _enc(fmt):
        def g():
            b = io.BytesIO()
            Image.new("RGB", (4, 4), (10, 20, 30)).save(b, fmt)
            return [fmt, len(b.getvalue())]
        return g

    def _gif_dec():
        im = Image.open(io.BytesIO(base64.b64decode("R0lGODdhBAAEAIEAAAoUHgAAAAAAAAAAACwAAAAABAAEAAAICQABCBxIsCCAgAA7")))
        im.load()
        return [im.format, im.mode, list(im.size)]
    _run(f, "webp_encode", _enc("WEBP"))
    _run(f, "gif_decode", _gif_dec)
    f["webp_decode"] = "<not run in v2: stops the interpreter (D2)>"
    f["gif_encode"] = "<not run in v2: stops the interpreter (D2)>"
    _run(f, "codecs", lambda: {c: features.check_codec(c) for c in ("jpg", "jpg_2000", "zlib", "libtiff")})
    _run(f, "modules", lambda: {m: features.check_module(m) for m in ("pil", "tkinter", "freetype2", "littlecms2", "webp", "avif")})


def _b18(f):
    def _mem():
        import sqlite3
        con = sqlite3.connect(":memory:")
        return con.execute("select sqlite_version()").fetchone()[0]
    _run(f, "import", lambda: importlib.import_module("sqlite3").__name__)
    _run(f, "memory_db", _mem)


def _b19(f):
    _run(f, "import", lambda: importlib.import_module("ssl").__name__)
    _run(f, "openssl_version", lambda: importlib.import_module("ssl").OPENSSL_VERSION)


def _b20(f):
    import uuid
    _run(f, "uuid3", lambda: str(uuid.uuid3(uuid.NAMESPACE_DNS, "genlayer.com")))
    _run(f, "uuid5", lambda: str(uuid.uuid5(uuid.NAMESPACE_URL, "https://genlayer.com/")))
    _run(f, "uuid4_version", lambda: uuid.uuid4().version)
    _run(f, "uuid4_value", lambda: str(uuid.uuid4()))
    _run(f, "uuid1", lambda: uuid.uuid1().version)
    _run(f, "c_backend", lambda: repr(getattr(uuid, "_uuid", None) is not None))


def _b21(f):
    import os
    import random
    import time
    _run(f, "seeded_random", lambda: random.Random(42).random())
    _run(f, "seeded_randint", lambda: [random.Random(7).randint(1, 100) for _ in range(1)])
    _run(f, "seeded_shuffle", lambda: (lambda r, l: (r.shuffle(l), l)[1])(random.Random(1), list(range(8))))
    _run(f, "unseeded_random_value", lambda: random.random())
    _run(f, "urandom_value", lambda: os.urandom(8).hex())
    _run(f, "time_value", lambda: time.time())
    _run(f, "monotonic_type", lambda: type(time.monotonic()).__name__)
    _run(f, "secrets_token_len", lambda: len(__import__("secrets").token_hex(16)))


def _b22(f):
    import asyncio

    async def _co(x):
        await asyncio.sleep(0)
        return x * 2

    async def _gather():
        return await asyncio.gather(_co(1), _co(2))
    _run(f, "run", lambda: asyncio.run(_co(21)))
    _run(f, "gather", lambda: asyncio.run(_gather()))

    def _thread():
        import threading
        t = threading.Thread(target=lambda: None)
        t.start()
        t.join()
        return "started"
    _run(f, "thread_start", _thread)


def _b23(f):
    _run(f, "platform", lambda: sys.platform)
    _run(f, "maxsize", lambda: sys.maxsize)
    _run(f, "byteorder", lambda: sys.byteorder)
    _run(f, "recursionlimit", lambda: sys.getrecursionlimit())
    _run(f, "int_max_str_digits", lambda: sys.get_int_max_str_digits())
    _run(f, "float_info_dig", lambda: sys.float_info.dig)
    _run(f, "hash_str_value", lambda: hash("a"))
    _run(f, "hash_randomization", lambda: sys.flags.hash_randomization)
    _run(f, "set_order_value", lambda: list({"alpha", "beta", "gamma", "delta"}))
    _run(f, "bigint_pow", lambda: len(str(3 ** 20000)))


def _b24(f):
    import math
    _run(f, "point_sum", lambda: repr(0.1 + 0.2))
    _run(f, "sqrt2_hex", lambda: math.sqrt(2).hex())
    _run(f, "exp1_hex", lambda: math.exp(1).hex())
    _run(f, "sin1_hex", lambda: math.sin(1).hex())
    _run(f, "log10_hex", lambda: math.log(10).hex())
    _run(f, "pow_hex", lambda: (1.1 ** 100).hex())
    _run(f, "lgamma_hex", lambda: math.lgamma(0.5).hex())
    _run(f, "fsum", lambda: repr(math.fsum([0.1] * 10)))
    _run(f, "format_g", lambda: "{:.17g}|{:e}|{:,.2f}".format(2 / 3, 12345.678, 1234567.891))
    _run(f, "round_half", lambda: [round(0.5), round(1.5), round(2.675, 2)])
    _run(f, "float_str", lambda: float("1e-320").hex())


def _b25(f):
    import os
    import pathlib
    import tempfile
    _run(f, "cwd", lambda: os.getcwd())
    _run(f, "listdir_root", lambda: sorted(os.listdir("/")))
    _run(f, "std_exists", lambda: pathlib.Path("/py/std/json/__init__.py").exists())

    def _w():
        with open("/tmp/genvm58_probe.txt", "w") as fh:
            fh.write("x")
        os.remove("/tmp/genvm58_probe.txt")
        return "written and removed"
    _run(f, "write_tmp", _w)

    def _t():
        with tempfile.TemporaryFile() as fh:
            fh.write(b"x")
        return "ok"
    _run(f, "temporary_file", _t)
    _run(f, "environ_keys", lambda: sorted(os.environ.keys()))


def _m00(f):
    _run(f, "version", lambda: sys.version)
    _run(f, "version_info", lambda: list(sys.version_info)[:3])
    _run(f, "implementation", lambda: sys.implementation.name + "/" + getattr(sys.implementation, "_multiarch", ""))
    _run(f, "builtin_module_names", lambda: sorted(sys.builtin_module_names))
    _run(f, "path", lambda: list(sys.path))
    _run(f, "executable", lambda: sys.executable)


BEHAVIOUR = [
    ("B01_decimal", _b01), ("B02_fractions", _b02), ("B03_json", _b03), ("B04_re", _b04),
    ("B05_hashlib", _b05), ("B06_zoneinfo", _b06), ("B07_datetime", _b07), ("B08_locale", _b08),
    ("B09_statistics", _b09), ("B10_struct", _b10), ("B11_zlib", _b11), ("B12_lzma", _b12),
    ("B13_bz2", _b13), ("B14_csv", _b14), ("B15_xml", _b15), ("B16_numpy", _b16),
    ("B17_pil", _b17), ("B18_sqlite3", _b18), ("B19_ssl", _b19), ("B20_uuid", _b20),
    ("B21_random_time", _b21), ("B22_asyncio_threads", _b22), ("B23_sys", _b23),
    ("B24_math_float", _b24), ("B25_filesystem", _b25), ("M00_environment", _m00),
]


def probe_behaviour():
    out = {}
    for key, fn in BEHAVIOUR:
        fields = {}
        try:
            fn(fields)
        except BaseException as e:  # noqa: BLE001 - e.g. the probe's own module import fails
            fields["_probe"] = "!" + _err(e)
        out[key] = fields
    return _canon(out)
# --- probe core end ---


from genlayer import *  # noqa: E402,F403


class PySupportProbe(gl.Contract):
    label: str

    def __init__(self):
        self.label = "genvm-python-support probe v2"

    @gl.public.view
    def imports(self) -> str:
        return probe_imports()

    @gl.public.view
    def imports_range(self, lo: int, hi: int) -> str:
        return probe_imports(lo, hi)

    @gl.public.view
    def behaviour(self) -> str:
        return probe_behaviour()
