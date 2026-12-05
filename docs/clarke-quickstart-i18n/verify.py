#!/usr/bin/env python3
"""Fidelity checker for the Clarke quick-start editions.

Implements checks C1-C13 of PREREG.md. Standard library only.

Usage:
    ./fetch_sources.sh && python3 verify.py
    python3 verify.py --docs DIR --research DIR --cli DIR [--kit DIR] [--out results]

--docs      checkout of genlayerlabs/genlayer-docs at the pinned commit
--research  checkout of genlayerlabs/research at the pinned commit
--cli       unpacked npm package of the GenLayer CLI (the folder holding dist/index.js)
--kit       root of this repository (default: two folders up from this file)

fetch_sources.sh prepares all three source folders.
Exit code 0 means every check passed.
"""
import argparse
import collections
import hashlib
import json
import os
import re
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
LANGS = ["en", "es", "zh", "ru", "tr", "ko"]
PIN = {
    "docs": "264e880c4b432e29166db62d8d6d6266b65ebfd5",
    "research": "9ffae92cf4d102a8527a074eafbbd830af2ea721",
    "kit": "67ee3de5342400d35b22c7027f16faa7987f9a84",
    "cli": "0.40.3",
}
DOC_SOURCES = [
    "pages/validators/setup-guide.mdx",
    "pages/validators/monitoring.mdx",
    "pages/validators/epoch-zero.mdx",
    "pages/validators/system-requirements.mdx",
    "pages/validators/genvm-configuration.mdx",
    "pages/validators/changelog.mdx",
    "content/validators/clarke.yaml",
    "content/validators/config.yaml",
    "content/validators/changelog/v0.6.0.mdx",
    "content/validators/changelog/v0.6.1.mdx",
]
KIT_SOURCES = [
    "README.md",
    "install.sh",
    "config/config.clarke.yaml",
    "scripts/setkey.sh",
    "scripts/setllm.sh",
    "scripts/setnodepass.sh",
    "scripts/import-operator.sh",
    "scripts/gl-monitor.sh",
    "scripts/webdriver-watchdog.sh",
    "docs/FAQ.md",
    "docs/TROUBLESHOOTING.md",
    "docs/OPERATIONS.md",
]
CONFIG_KEY_RE = re.compile(
    r"^(rollup|consensus|node|genvm|logging|metrics|merkleforest|merkletree|datadir)(\.[A-Za-z_][A-Za-z0-9_]*)+$"
)
NATIVE = {
    "zh": lambda c: "一" <= c <= "鿿" or "㐀" <= c <= "䶿",
    "ko": lambda c: "가" <= c <= "힣" or "ᄀ" <= c <= "ᇿ" or "㄰" <= c <= "㆏",
    "ru": lambda c: "Ѐ" <= c <= "ӿ",
}


def sha256_bytes(b):
    return hashlib.sha256(b).hexdigest()


# ---------------------------------------------------------------- markdown parsing

def parse_md(text):
    """Return blocks, headings and per-section inline code, links and prose."""
    blocks, headings = [], []
    sections = [{"code": [], "links": [], "prose": []}]
    in_fence, info, buf = False, "", []
    for line in text.split("\n"):
        if not in_fence and line.startswith("```"):
            in_fence, info, buf = True, line[3:].strip(), []
            continue
        if in_fence:
            if line.startswith("```"):
                blocks.append({"info": info, "content": "\n".join(buf), "section": len(sections) - 1})
                in_fence = False
            else:
                buf.append(line)
            continue
        m = re.match(r"^(#{1,6}) (.*)$", line)
        if m:
            num = re.match(r"^([0-9]+(?:\.[0-9]+)*)\.?\s", m.group(2) + " ")
            headings.append({"level": len(m.group(1)), "number": num.group(1) if num else None, "text": m.group(2)})
            sections.append({"code": [], "links": [], "prose": []})
        sec = sections[-1]
        sec["code"] += re.findall(r"`([^`]+)`", line)
        sec["links"] += re.findall(r"\]\(([^)\s]+)\)", line)
        prose = re.sub(r"`[^`]+`", " ", line)
        prose = re.sub(r"\]\([^)\s]+\)", "]", prose)
        sec["prose"].append(prose)
    if in_fence:
        raise ValueError("unclosed code fence")
    return {"blocks": blocks, "headings": headings, "sections": sections}


# ---------------------------------------------------------------- yaml key paths (no PyYAML needed)

def yaml_key_paths(text):
    paths, stack = set(), []
    for raw in text.split("\n"):
        if not raw.strip() or raw.lstrip().startswith("#") or raw.lstrip().startswith("-"):
            continue
        m = re.match(r"^(\s*)([A-Za-z_][A-Za-z0-9_]*):(.*)$", raw)
        if not m:
            continue
        ind = len(m.group(1))
        while stack and stack[-1][0] >= ind:
            stack.pop()
        stack.append((ind, m.group(2)))
        paths.add(".".join(k for _, k in stack))
    return paths


def yaml_values(text):
    out, stack = {}, []
    for raw in text.split("\n"):
        if not raw.strip() or raw.lstrip().startswith("#"):
            continue
        m = re.match(r"^(\s*)([A-Za-z_][A-Za-z0-9_]*):(.*)$", raw)
        if not m:
            continue
        ind = len(m.group(1))
        while stack and stack[-1][0] >= ind:
            stack.pop()
        stack.append((ind, m.group(2)))
        val = m.group(3)
        val = re.sub(r"\s+#.*$", "", val).strip().strip("'\"")
        if val:
            out[".".join(k for _, k in stack)] = val
    return out


def slugify(h):
    h = re.sub(r"[`*_]", "", h).strip().lower()
    h = re.sub(r"[^\w\s-]", "", h)
    return re.sub(r"\s+", "-", h)


# ---------------------------------------------------------------- source loading

def git_head(path):
    try:
        return subprocess.check_output(["git", "-C", path, "rev-parse", "HEAD"], text=True).strip()
    except Exception:
        return None


def load_sources(a):
    src, pins = {}, {}
    pins["docs"] = git_head(a.docs)
    pins["research"] = git_head(a.research)
    for rel in DOC_SOURCES:
        src["genlayer-docs/" + rel] = open(os.path.join(a.docs, rel), "rb").read()
    for rel in KIT_SOURCES:
        try:
            b = subprocess.check_output(["git", "-C", a.kit, "show", f"{PIN['kit']}:{rel}"])
        except Exception:
            b = open(os.path.join(a.kit, rel), "rb").read()
        src["clarke-validator-kit/" + rel] = b
    src["research/index.html"] = open(os.path.join(a.research, "index.html"), "rb").read()
    for l in ["es", "zh", "ru", "tr"]:
        src[f"research/{l}/index.html"] = open(os.path.join(a.research, l, "index.html"), "rb").read()
    cli_js = os.path.join(a.cli, "dist", "index.js")
    src["genlayer-cli/dist/index.js"] = open(cli_js, "rb").read()
    pkg = json.load(open(os.path.join(a.cli, "package.json")))
    pins["cli"] = pkg.get("version")
    return src, pins


def gl_i18n(index_html):
    s = index_html
    i = s.find("const GL_I18N = {")
    j = s.find("\n    };", i)
    parts = re.split(r'\n      "([a-z]{2}(?:-[A-Za-z]+)?)": \{', s[i:j])
    out = {}
    for k in range(1, len(parts), 2):
        d = {}
        for m in re.finditer(r'^\s*"((?:[^"\\]|\\.)*)":\s*"((?:[^"\\]|\\.)*)",?\s*$', parts[k + 1], re.M):
            d[json.loads('"' + m.group(1) + '"')] = json.loads('"' + m.group(2) + '"')
        out[parts[k]] = d
    return out


# ---------------------------------------------------------------- checks

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--docs", default=os.path.join(HERE, "sources", "genlayer-docs"))
    ap.add_argument("--research", default=os.path.join(HERE, "sources", "research"))
    ap.add_argument("--cli", default=os.path.join(HERE, "sources", "genlayer-cli"))
    ap.add_argument("--kit", default=os.path.normpath(os.path.join(HERE, "..", "..")))
    ap.add_argument("--out", default=os.path.join(HERE, "results"))
    a = ap.parse_args()

    src, pins = load_sources(a)
    texts = {l: open(os.path.join(HERE, f"QUICKSTART.{l}.md"), encoding="utf-8").read() for l in LANGS}
    md = {l: parse_md(texts[l]) for l in LANGS}
    en = md["en"]
    R = collections.OrderedDict()
    R["pins"] = {"expected": PIN, "found": pins,
                 "ok": pins["docs"] == PIN["docs"] and pins["research"] == PIN["research"] and pins["cli"] == PIN["cli"]}

    # C1 / C2 code blocks
    c1, c2 = {}, {}
    en_blocks = [(b["info"], b["content"]) for b in en["blocks"]]
    for l in LANGS[1:]:
        lb = [(b["info"], b["content"]) for b in md[l]["blocks"]]
        diff = sum(1 for i in range(max(len(lb), len(en_blocks)))
                   if i >= len(lb) or i >= len(en_blocks) or lb[i] != en_blocks[i])
        c1[l] = {"english_blocks": len(en_blocks), "edition_blocks": len(lb), "differing": diff}
        ce, cl = collections.Counter(en_blocks), collections.Counter(lb)
        c2[l] = {"missing": sum((ce - cl).values()), "extra": sum((cl - ce).values())}
    R["C1_code_blocks_identical"] = {"per_language": c1, "ok": all(v["differing"] == 0 for v in c1.values())}
    R["C2_code_block_coverage"] = {"per_language": c2, "ok": all(v["missing"] == 0 and v["extra"] == 0 for v in c2.values())}

    # C3 / C4 / C5 per-section inline code, links, headings
    c3, c4, c5 = {}, {}, {}
    for l in LANGS[1:]:
        S, E = md[l]["sections"], en["sections"]
        bad_code, bad_link = [], []
        for i in range(max(len(S), len(E))):
            s = S[i] if i < len(S) else {"code": [], "links": []}
            e = E[i] if i < len(E) else {"code": [], "links": []}
            if collections.Counter(s["code"]) != collections.Counter(e["code"]):
                ce, cs = collections.Counter(e["code"]), collections.Counter(s["code"])
                bad_code.append({"section": i, "missing": sorted((ce - cs).elements()), "extra": sorted((cs - ce).elements())})
            if collections.Counter(s["links"]) != collections.Counter(e["links"]):
                ce, cs = collections.Counter(e["links"]), collections.Counter(s["links"])
                bad_link.append({"section": i, "missing": sorted((ce - cs).elements()), "extra": sorted((cs - ce).elements())})
        c3[l] = {"inline_code_spans": sum(len(x["code"]) for x in S), "differing_sections": bad_code}
        c4[l] = {"links": sum(len(x["links"]) for x in S), "differing_sections": bad_link}
        H, EH = md[l]["headings"], en["headings"]
        mism = [i for i in range(max(len(H), len(EH)))
                if i >= len(H) or i >= len(EH) or H[i]["level"] != EH[i]["level"] or H[i]["number"] != EH[i]["number"]]
        c5[l] = {"english_headings": len(EH), "edition_headings": len(H), "mismatches": mism}
    R["C3_inline_code_per_section"] = {"per_language": c3, "ok": all(not v["differing_sections"] for v in c3.values())}
    R["C4_links_per_section"] = {"per_language": c4, "ok": all(not v["differing_sections"] for v in c4.values())}
    R["C5_headings_parity"] = {"per_language": c5, "ok": all(not v["mismatches"] for v in c5.values())}

    # C6 config keys
    known = yaml_key_paths(src["genlayer-docs/content/validators/config.yaml"].decode()) | \
        yaml_key_paths(src["genlayer-docs/content/validators/clarke.yaml"].decode())
    seen, unknown = set(), set()
    for l in LANGS:
        for s in md[l]["sections"]:
            for c in s["code"]:
                if CONFIG_KEY_RE.match(c):
                    seen.add(c)
                    if c not in known:
                        unknown.add(c)
        for b in md[l]["blocks"]:
            if b["info"] == "yaml":
                for p in yaml_key_paths(b["content"]):
                    seen.add(p)
                    if p not in known:
                        unknown.add(p)
    R["C6_config_keys_exist"] = {"keys_checked": sorted(seen), "unknown": sorted(unknown), "ok": not unknown}

    # C7 links resolve (all editions carry the same links, C4; resolve the union)
    all_src_text = "\n".join(b.decode("utf-8", "replace") for b in src.values())
    links = sorted({u for l in LANGS for s in md[l]["sections"] for u in s["links"]})
    res = []
    for u in links:
        how, ok = "", False
        if u.startswith("https://docs.genlayer.com/"):
            path, _, anchor = u[len("https://docs.genlayer.com/"):].partition("#")
            if path.endswith(".json"):
                f = os.path.join(a.docs, "content", path)
            else:
                f = next((p for p in [os.path.join(a.docs, "pages", path + ".mdx"),
                                      os.path.join(a.docs, "pages", path, "index.mdx")] if os.path.exists(p)), "")
            ok = bool(f) and os.path.exists(f)
            how = "genlayer-docs@" + PIN["docs"][:7] + ":" + os.path.relpath(f, a.docs) if ok else "no page"
            if ok and anchor:
                slugs = {slugify(h) for h in re.findall(r"^#{1,6} (.*)$", open(f).read(), re.M)}
                ok = anchor in slugs
                how += "#" + anchor + (" (heading found)" if ok else " (heading NOT found)")
        elif u.startswith("https://github.com/yoyoblair333-wq/clarke-validator-kit"):
            rest = u[len("https://github.com/yoyoblair333-wq/clarke-validator-kit"):]
            if rest in ("", ".git", "/"):
                ok, how = True, "this repository"
            else:
                m = re.match(r"^/(?:blob|tree)/[^/]+/(.*)$", rest)
                ok = bool(m) and os.path.exists(os.path.join(a.kit, m.group(1)))
                how = "file in this repository" if ok else "missing in this repository"
        elif re.match(r"^[a-z]+://", u):
            ok = u in all_src_text
            how = "appears verbatim in a pinned source" if ok else "not in any pinned source"
        else:
            p = os.path.normpath(os.path.join(HERE, u.split("#")[0]))
            ok = os.path.exists(p)
            how = "relative: " + os.path.relpath(p, a.kit) + (" exists" if ok else " MISSING")
        res.append({"link": u, "ok": ok, "resolved_by": how})
    R["C7_links_resolve"] = {"links": res, "dead": [r["link"] for r in res if not r["ok"]],
                             "ok": all(r["ok"] for r in res)}

    # C8 provenance of every English shell/yaml line
    src_lines = collections.defaultdict(list)
    for name, b in src.items():
        if name.startswith("research/") or name.startswith("genlayer-cli/"):
            continue
        for ln in b.decode("utf-8", "replace").split("\n"):
            src_lines[ln.strip()].append(name)
    prov, unsourced = [], []
    for bi, b in enumerate(en["blocks"]):
        if b["info"] not in ("bash", "sh", "yaml"):
            continue
        for ln in b["content"].split("\n"):
            t = ln.strip()
            if not t or t.startswith("#"):
                continue
            names = sorted(set(src_lines.get(t, [])))
            prov.append({"block": bi, "line": t, "sources": names})
            if not names:
                unsourced.append({"block": bi, "line": t})
    R["C8_provenance"] = {"lines_checked": len(prov), "unsourced": unsourced, "lines": prov, "ok": not unsourced}

    # C9 bash -n
    fails = []
    for bi, b in enumerate(en["blocks"]):
        if b["info"] not in ("bash", "sh"):
            continue
        body = re.sub(r"<[A-Z_]+>", "PLACEHOLDER", b["content"])
        with tempfile.NamedTemporaryFile("w", suffix=".sh", delete=False) as f:
            f.write(body + "\n")
        r = subprocess.run(["bash", "-n", f.name], capture_output=True, text=True)
        os.unlink(f.name)
        if r.returncode != 0:
            fails.append({"block": bi, "error": r.stderr.strip()})
    R["C9_shell_syntax"] = {"blocks_checked": sum(1 for b in en["blocks"] if b["info"] in ("bash", "sh")),
                            "failures": fails, "ok": not fails}

    # C10 CLI flags
    cli = src["genlayer-cli/dist/index.js"].decode("utf-8", "replace")
    flags, unknown_flags = set(), set()
    for b in en["blocks"]:
        if b["info"] not in ("bash", "sh"):
            continue
        joined = re.sub(r"\\\n\s*", " ", b["content"])
        for ln in joined.split("\n"):
            if re.match(r"^\s*genlayer\s", ln):
                for fl in re.findall(r"(?<![\w-])(--[a-z][a-z0-9-]*)", ln):
                    flags.add(fl)
                    if not re.search(re.escape(fl) + r"(?![\w-])", cli):
                        unknown_flags.add(fl)
    for s in en["sections"]:
        for c in s["code"]:
            if c.startswith("genlayer "):
                for fl in re.findall(r"(?<![\w-])(--[a-z][a-z0-9-]*)", c):
                    flags.add(fl)
                    if not re.search(re.escape(fl) + r"(?![\w-])", cli):
                        unknown_flags.add(fl)
    R["C10_cli_flags"] = {"flags_checked": sorted(flags), "unknown": sorted(unknown_flags), "ok": not unknown_flags}

    # C11 Clarke constants
    official = yaml_values(src["genlayer-docs/content/validators/clarke.yaml"].decode())
    shown = {}
    for b in en["blocks"]:
        if b["info"] == "yaml":
            shown.update(yaml_values(b["content"]))
    cmp_ = []
    for k in ["rollup.genlayerchainrpcurl", "rollup.genlayerchainwebsocketurl", "rollup.provider",
              "consensus.consensusaddress", "consensus.manifestpath", "consensus.chainid",
              "consensus.genesis", "node.network"]:
        cmp_.append({"key": k, "guide": shown.get(k), "official": official.get(k),
                     "ok": shown.get(k) is not None and shown.get(k) == official.get(k)})
    R["C11_clarke_constants"] = {"compared": cmp_, "ok": all(c["ok"] for c in cmp_)}

    # C12 glossary
    gl = json.load(open(os.path.join(HERE, "glossary.json"), encoding="utf-8"))
    site = gl_i18n(src["research/index.html"].decode())
    gbad = []
    for l in LANGS[1:]:
        prose = "\n".join(x for s in md[l]["sections"] for x in s["prose"]).lower()
        for t in gl[l]:
            if t["research_source"] == "GL_I18N":
                site_val = site.get(l, {}).get(t["en"])
                if site_val != t["research_term"]:
                    gbad.append({"lang": l, "term": t["en"], "problem": "research term differs",
                                 "glossary": t["research_term"], "site": site_val})
            elif t["research_source"] == "research-body":
                body = src[f"research/{l}/index.html"].decode()
                if t["research_term"] not in body:
                    gbad.append({"lang": l, "term": t["en"], "problem": "not found in research page body"})
            if t.get("used_in_edition") and t["used"].lower() not in prose:
                gbad.append({"lang": l, "term": t["en"], "problem": "marked used but absent from edition",
                             "used": t["used"]})
    R["C12_glossary"] = {"entries": {l: len(gl[l]) for l in LANGS[1:]}, "problems": gbad, "ok": not gbad}

    # C13 real translation
    en_prose = {x.strip() for s in en["sections"] for x in s["prose"] if len(x.strip()) > 40}
    c13 = {}
    for l in LANGS[1:]:
        lines = [x for s in md[l]["sections"] for x in s["prose"]]
        if l in NATIVE:
            letters = [c for c in "".join(lines) if c.isalpha()]
            nat = sum(1 for c in letters if NATIVE[l](c))
            ratio = nat / len(letters) if letters else 0
            c13[l] = {"native_letter_share": round(ratio, 3), "ok": ratio >= 0.5}
        else:
            same = [x.strip() for x in lines if len(x.strip()) > 40 and x.strip() in en_prose]
            c13[l] = {"prose_lines_identical_to_english": same, "ok": not same}
    R["C13_real_translation"] = {"per_language": c13, "ok": all(v["ok"] for v in c13.values())}

    checks = [k for k in R if k.startswith("C")]
    summary = {k: R[k]["ok"] for k in checks}
    R["summary"] = {"checks": summary, "passed": sum(summary.values()), "total": len(summary),
                    "pins_ok": R["pins"]["ok"], "all_ok": all(summary.values()) and R["pins"]["ok"]}

    os.makedirs(a.out, exist_ok=True)
    with open(os.path.join(a.out, "verify-report.json"), "w", encoding="utf-8") as f:
        json.dump(R, f, ensure_ascii=False, indent=1)
    lines = [f"pins: {'OK' if R['pins']['ok'] else 'MISMATCH'} {R['pins']['found']}"]
    for k in checks:
        lines.append(f"{k}: {'PASS' if R[k]['ok'] else 'FAIL'}")
    lines.append(f"C1 blocks per edition: " + ", ".join(f"{l}={c1[l]['edition_blocks']}/{c1[l]['english_blocks']} diff={c1[l]['differing']}" for l in c1))
    lines.append(f"C3 inline code spans: " + ", ".join(f"{l}={c3[l]['inline_code_spans']}" for l in c3))
    lines.append(f"C4 links: " + ", ".join(f"{l}={c4[l]['links']}" for l in c4))
    lines.append(f"C6 config keys checked: {len(seen)}, unknown: {sorted(unknown)}")
    lines.append(f"C7 distinct links: {len(res)}, dead: {R['C7_links_resolve']['dead']}")
    lines.append(f"C8 lines checked: {len(prov)}, unsourced: {len(unsourced)}")
    lines.append(f"C10 flags checked: {sorted(flags)}")
    lines.append(f"C13: " + ", ".join(f"{l}={'%.3f' % v['native_letter_share'] if 'native_letter_share' in v else len(v['prose_lines_identical_to_english'])}" for l, v in c13.items()))
    lines.append(f"RESULT: {R['summary']['passed']}/{R['summary']['total']} checks pass; all_ok={R['summary']['all_ok']}")
    txt = "\n".join(lines) + "\n"
    open(os.path.join(a.out, "verify-report.txt"), "w", encoding="utf-8").write(txt)
    sys.stdout.write(txt)
    return 0 if R["summary"]["all_ok"] else 1


if __name__ == "__main__":
    sys.exit(main())
