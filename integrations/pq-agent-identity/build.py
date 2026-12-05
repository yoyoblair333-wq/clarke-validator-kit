"""Inline glshield (../glshield/glshield.py) and cmpguard (../../research/comparator-greyboxing/cmpguard.py),
both unchanged, the LMS and secp256k1 verifier blocks of research/pq-key-registry/pqreg (the code
between their "pqreg.<mod> (MIT) - begin/end" markers, unchanged), and src/pqagent_core.py into
the contract: GenVM deploys a contract as one file.

    python3 build.py           writes contracts/pq_agent_registry.py from src/pq_agent_registry.py
    python3 build.py --check   fails if contracts/ is out of date
"""
import pathlib
import re
import sys

HERE = pathlib.Path(__file__).resolve().parent
KIT = HERE.parent.parent
PQREG = KIT / "research" / "pq-key-registry" / "pqreg"


def pqreg_block(mod: str) -> str:
    text = (PQREG / f"{mod}.py").read_text()
    m = re.search(r"(# =+ pqreg\.%s \(MIT\) - begin =+\n.*?# =+ pqreg\.%s \(MIT\) - end =+\n)" % (mod, mod), text, re.S)
    assert m, mod
    return m.group(1).strip()


def parts() -> dict:
    return {
        "# @@GLSHIELD@@": (HERE.parent / "glshield" / "glshield.py").read_text().strip(),
        "# @@CMPGUARD@@": (KIT / "research" / "comparator-greyboxing" / "cmpguard.py").read_text().strip(),
        "# @@PQREG_LMS@@": pqreg_block("lms"),
        "# @@PQREG_SECP@@": pqreg_block("secp"),
        "# @@PQAGENT_CORE@@": (HERE / "src" / "pqagent_core.py").read_text().strip(),
    }


def built() -> str:
    text = (HERE / "src" / "pq_agent_registry.py").read_text()
    for mark, body in parts().items():
        assert text.count(mark) == 1, mark
        text = text.replace(mark, body)
    return text


def main(check: bool) -> int:
    out = HERE / "contracts" / "pq_agent_registry.py"
    want = built()
    if check:
        if not out.exists() or out.read_text() != want:
            print("out of date:", out.relative_to(HERE))
            return 1
        return 0
    out.parent.mkdir(exist_ok=True)
    out.write_text(want)
    print("built", out.relative_to(HERE), len(want.splitlines()), "lines")
    return 0


if __name__ == "__main__":
    sys.exit(main("--check" in sys.argv))
