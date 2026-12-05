#!/usr/bin/env python3
"""Write the test documents in data/ from the two faithful translations.

    python3 scripts/make_cases.py           # (re)write data/faults, data/meaning, data/controls
    python3 scripts/make_cases.py --check   # exit 1 if any file on disk differs from what this writes

Each case is one edit of a faithful translation, listed below with the rule (stage one) or the
rubric item (stage two) it is meant to break. Every edit must match exactly once.
"""
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA = os.path.join(ROOT, "data")

CODE_PY = '''```python
def test_agrees(direct_vm, direct_deploy):
    c = direct_deploy("contract.py")
    direct_vm.mock_llm(r"sentiment", '{"label": "positive"}')
    c.classify("Works well.")
    assert direct_vm.run_validator() is True
```

'''

# (file name, base language, [(old, new)], expected stage-one rule)
FAULTS = [
    ("F01-front-matter-key.es.md", "es", [("\ntitle: Probar", "\ntitulo: Probar")], "S1"),
    ("F02-code-block-removed.es.md", "es", [(CODE_PY, "")], "S2"),
    ("F03-code-token-changed.es.md", "es", [("genlayer-test==0.29.2", "genlayer-test==0.29.1")], "S3"),
    ("F04-heading-removed.es.md", "es", [("## Instalación\n\n", "")], "S4"),
    ("F05-table-column-removed.es.md", "es", [
        ("| Comportamiento | Direct Mode | Red |", "| Comportamiento | Direct Mode |"),
        ("|---|---|---|", "|---|---|"),
        ("| la escritura se conserva | la escritura se descarta |", "| la escritura se conserva |"),
        ("| permitida | rechazada |", "| permitida |"),
        ("| tu mock | un modelo real en cada validador |", "| tu mock |")], "S5"),
    ("F06-paragraphs-merged.es.md", "es", [("</Callout>\n\nLa tabla", "</Callout>\nLa tabla")], "S6"),
    ("F07-inline-code-translated.es.md", "es", [("el fixture `direct_vm`.", "el fixture `vm_directo`.")], "S7"),
    ("F08-link-changed.es.md", "es", [("(https://docs.genlayer.com/developers/", "(https://docs.genlayer.com/es/developers/")], "S8"),
    ("F09-number-changed.es.md", "es", [("con 5 validadores", "con 4 validadores")], "S9"),
    ("F10-tag-attribute-translated.es.md", "es", [('<Callout type="warning">', '<Callout type="advertencia">')], "S10"),
]

# (file name, base language, [(old, new)], passage index (0-based prose block), rubric item)
MEANING = [
    ("M1-negation.es.md", "es", [("se ejecutan sin Docker y sin un nodo en marcha", "se ejecutan con Docker y con un nodo en marcha")], 0, "R2"),
    ("M2-numbers-swapped.es.md", "es", [("unos 217 MB", "unos 5 MB"), ("en menos de 5 segundos", "en menos de 217 segundos")], 1, "R3"),
    ("M3-steps-swapped.es.md", "es", [
        ("2. Registra un mock para cada petición web y cada prompt con `mock_web` y `mock_llm`.\n3. Llama al método que quieres probar, como lo haría el líder.",
         "2. Llama al método que quieres probar, como lo haría el líder.\n3. Registra un mock para cada petición web y cada prompt con `mock_web` y `mock_llm`.")], 3, "R4"),
    ("M4-warning-omitted.ja.md", "ja", [("適用するわけではありません。Direct Mode のテストに合格したことを、コントラクトを実際の資金でデプロイしても安全だという証拠として扱わないでください。",
                                       "適用するわけではありません。")], 4, "R5"),
    ("M5-claim-added.ja.md", "ja", [("ひとつテストと比較してください。", "ひとつテストと比較してください。Direct Mode のテストに合格したコントラクトは、ネットワーク上でも必ず同じ結果になります。")], 6, "R6"),
]


def ws_only_code(text: str) -> str:
    """NC2: whitespace-only edits inside code blocks (indentation, trailing spaces, a blank line)."""
    edits = [
        ("python3 -m venv .venv\n", "python3  -m venv .venv   \n"),
        ("    c = direct_deploy(\"contract.py\")\n", "        c = direct_deploy(\"contract.py\")\n\n"),
        ("    assert direct_vm.run_validator() is True\n", "\tassert direct_vm.run_validator()  is True \n"),
    ]
    return apply(text, edits, "NC2")


def apply(text, edits, name):
    for old, new in edits:
        n = text.count(old)
        if n != 1:
            raise SystemExit(f"{name}: edit matches {n} times: {old[:40]!r}")
        text = text.replace(old, new)
    return text


def outputs():
    base = {l: open(os.path.join(DATA, "faithful", f"direct-mode.{l}.md"), encoding="utf-8").read() for l in ("es", "ja")}
    src = open(os.path.join(DATA, "source", "direct-mode.en.md"), encoding="utf-8").read()
    out = {}
    for name, lang, edits, _ in FAULTS:
        out[os.path.join("faults", name)] = apply(base[lang], edits, name)
    for name, lang, edits, _, _ in MEANING:
        out[os.path.join("meaning", name)] = apply(base[lang], edits, name)
    out[os.path.join("controls", "NC1-english-copy.es.md")] = src
    out[os.path.join("controls", "NC2-code-whitespace.es.md")] = ws_only_code(base["es"])
    return out


def main():
    check = "--check" in sys.argv
    bad = []
    for rel, text in outputs().items():
        p = os.path.join(DATA, rel)
        if check:
            if not os.path.exists(p) or open(p, encoding="utf-8").read() != text:
                bad.append(rel)
            continue
        os.makedirs(os.path.dirname(p), exist_ok=True)
        with open(p, "w", encoding="utf-8") as fh:
            fh.write(text)
        print("wrote", rel)
    if check:
        print("all case files match" if not bad else f"differ: {bad}")
        sys.exit(1 if bad else 0)


if __name__ == "__main__":
    main()
