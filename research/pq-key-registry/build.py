"""Vendor the pqreg verification modules into the single-file GenVM contract.

    python3 build.py   ->  contracts/pq_key_registry.py

GenVM deploys one file, so the code between the "pqreg.<mod> (MIT) - begin/end" markers of each
module is pasted in verbatim at the "# @@PQREG@@" marker. verify.py and the tests check that the
contract contains exactly these blocks, so what was tested offline is what ran on studionet.
"""
import pathlib
import re

HERE = pathlib.Path(__file__).resolve().parent
MODULES = ["lms", "mldsa", "slhdsa", "secp", "payload", "dispatch"]


def block(mod: str) -> str:
    text = (HERE / "pqreg" / f"{mod}.py").read_text()
    m = re.search(r"(# =+ pqreg\.%s \(MIT\) - begin =+\n.*?# =+ pqreg\.%s \(MIT\) - end =+\n)" % (mod, mod), text, re.S)
    assert m, mod
    return m.group(1)


def build() -> str:
    src = (HERE / "src" / "pq_key_registry.py").read_text()
    assert src.count("# @@PQREG@@") == 1
    vend = "# Vendored from research/pq-key-registry/pqreg/ by build.py; do not edit here.\n" + "\n".join(block(m) for m in MODULES)
    return src.replace("# @@PQREG@@", vend)


if __name__ == "__main__":
    out = HERE / "contracts" / "pq_key_registry.py"
    out.write_text(build())
    print("built", out.relative_to(HERE), len(out.read_text().splitlines()), "lines")
