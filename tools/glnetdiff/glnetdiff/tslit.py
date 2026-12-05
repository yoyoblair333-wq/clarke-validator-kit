"""A small reader for the literal subset of TypeScript used by genlayer-js chain presets.

Handles module-level `const`/`export const` bindings whose values are object and
array literals, strings, numbers (including hex), booleans, identifiers, `...spread`,
`as Type` / `as const` casts, `defineChain(...)` wrappers, and named imports of such
bindings from relative or `@/` (src/) modules. Anything else becomes an Opaque marker.
"""
import re

TOKEN = re.compile(r"""
  (?P<ws>\s+|//[^\n]*|/\*.*?\*/)
 |(?P<str>"(?:\\.|[^"\\])*"|'(?:\\.|[^'\\])*'|`(?:\\.|[^`\\$])*`)
 |(?P<num>0[xX][0-9a-fA-F_]+|\d[\d_]*(?:\.\d+)?(?:[eE][+-]?\d+)?n?)
 |(?P<id>[A-Za-z_$][\w$]*)
 |(?P<p>\.\.\.|=>|[{}\[\]():;,.=<>|?&@*/+\-!])
""", re.S | re.X)


class Opaque:
    def __init__(self, what):
        self.what = what

    def __repr__(self):
        return "<opaque %s>" % self.what


def tokenize(text):
    toks, i = [], 0
    while i < len(text):
        m = TOKEN.match(text, i)
        if not m:
            toks.append(("p", text[i], i))
            i += 1
            continue
        kind = m.lastgroup
        if kind != "ws":
            toks.append((kind, m.group(kind), i))
        i = m.end()
    return toks


def _unquote(s):
    body = s[1:-1]
    return re.sub(r"\\(.)", r"\1", body)


class Parser:
    def __init__(self, toks, env):
        self.t, self.i, self.env = toks, 0, env

    def peek(self, k=0):
        return self.t[self.i + k] if self.i + k < len(self.t) else ("eof", "", -1)

    def next(self):
        tok = self.peek()
        self.i += 1
        return tok

    def expect(self, v):
        tok = self.next()
        if tok[1] != v:
            raise SyntaxError("expected %r got %r at %d" % (v, tok[1], tok[2]))

    def skip_type(self):
        depth = 0
        while True:
            k, v, _ = self.peek()
            if k == "eof":
                return
            if v in ("<", "(", "[", "{"):
                depth += 1
            elif v in (">", ")", "]", "}"):
                if depth == 0:
                    return
                depth -= 1
            elif depth == 0 and v in (",", ";", "=", ":"):
                return
            self.next()

    def primary(self):
        k, v, pos = self.next()
        if k == "str":
            val = _unquote(v)
        elif k == "num":
            s = v.replace("_", "").rstrip("n")
            val = int(s, 16) if s.lower().startswith("0x") else (float(s) if "." in s or "e" in s.lower() else int(s))
        elif k == "id":
            if v in ("true", "false"):
                val = v == "true"
            elif v in ("null", "undefined"):
                val = None
            elif self.peek()[1] == "(":
                self.next()
                args = []
                while self.peek()[1] != ")":
                    args.append(self.expr())
                    if self.peek()[1] == ",":
                        self.next()
                self.expect(")")
                val = args[0] if (v == "defineChain" and args) else Opaque("call:" + v)
            else:
                val = self.env.get(v, Opaque(v))
                while self.peek()[1] == "." and self.peek(1)[0] == "id":
                    self.next()
                    attr = self.next()[1]
                    val = val.get(attr, Opaque(attr)) if isinstance(val, dict) else Opaque(attr)
        elif v == "{":
            val = {}
            while self.peek()[1] != "}":
                if self.peek()[1] == "...":
                    self.next()
                    sub = self.expr()
                    if isinstance(sub, dict):
                        val.update(sub)
                else:
                    kk, kv, _ = self.next()
                    key = _unquote(kv) if kk == "str" else kv
                    if self.peek()[1] == ":":
                        self.next()
                        val[key] = self.expr()
                    else:
                        val[key] = self.env.get(key, Opaque(key))
                if self.peek()[1] == ",":
                    self.next()
            self.expect("}")
        elif v == "[":
            val = []
            while self.peek()[1] != "]":
                if self.peek()[1] == "...":
                    self.next()
                    sub = self.expr()
                    if isinstance(sub, list):
                        val.extend(sub)
                else:
                    val.append(self.expr())
                if self.peek()[1] == ",":
                    self.next()
            self.expect("]")
        elif v == "(":
            val = self.expr()
            self.expect(")")
        elif v == "-" and self.peek()[0] == "num":
            val = -self.primary()
        else:
            val = Opaque("tok:" + v)
        return val

    def expr(self):
        val = self.primary()
        while self.peek()[1] == "as" or (self.peek()[1] == "satisfies"):
            self.next()
            self.skip_type()
        return val


def parse_module(text, resolve_import):
    """Return (bindings, lines). resolve_import(spec) -> bindings dict of the imported module."""
    toks = tokenize(text)
    env, lines = {}, {}
    i = 0
    while i < len(toks):
        k, v, pos = toks[i]
        if v == "import" and k == "id":
            j = i + 1
            names = []
            if toks[j][1] == "{":
                j += 1
                while toks[j][1] != "}":
                    if toks[j][0] == "id" and toks[j][1] != "type":
                        name = toks[j][1]
                        alias = name
                        if toks[j + 1][1] == "as":
                            alias = toks[j + 2][1]
                            j += 2
                        names.append((name, alias))
                    j += 1
                j += 1
            while j < len(toks) and toks[j][0] != "str":
                j += 1
            if j < len(toks):
                mod = resolve_import(_unquote(toks[j][1]))
                for name, alias in names:
                    if mod is not None and name in mod:
                        env[alias] = mod[name]
            i = j + 1
            continue
        if k == "id" and v in ("const", "let", "var") and i + 1 < len(toks) and toks[i + 1][0] == "id":
            name = toks[i + 1][1]
            p = Parser(toks, env)
            p.i = i + 2
            if p.peek()[1] == ":":
                p.next()
                p.skip_type()
            if p.peek()[1] == "=":
                p.next()
                try:
                    env[name] = p.expr()
                    lines[name] = text.count("\n", 0, pos) + 1
                except (SyntaxError, IndexError, ValueError):
                    env[name] = Opaque("unparsed:" + name)
                i = p.i
                continue
        i += 1
    return env, lines


class TsModules:
    def __init__(self, src):
        self.src, self.cache = src, {}

    def module(self, rel):
        if rel in self.cache:
            return self.cache[rel]
        self.cache[rel] = {}
        if not self.src.exists(rel):
            return {}
        text = self.src.read(rel)
        base = rel.rsplit("/", 1)[0]

        def resolve(spec):
            if spec.startswith("@/"):
                target = "src/" + spec[2:]
            elif spec.startswith("."):
                parts = (base + "/" + spec).split("/")
                out = []
                for p in parts:
                    if p == "..":
                        out.pop()
                    elif p != ".":
                        out.append(p)
                target = "/".join(out)
            else:
                return None
            for cand in (target + ".ts", target + "/index.ts"):
                if self.src.exists(cand):
                    return self.module(cand)
            return None

        env, lines = parse_module(text, resolve)
        env["__lines__"] = lines
        self.cache[rel] = env
        return env
