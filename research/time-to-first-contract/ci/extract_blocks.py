"""Extract the three code blocks a reader copies from tooling-setup.mdx (standard library only).

  python3 extract_blocks.py path/to/tooling-setup.mdx OUTDIR

Writes OUTDIR/contracts/my_contract.py, OUTDIR/tests/direct/test_my_contract.py and
OUTDIR/tests/integration/test_my_contract.py: the first ```python block after each marker.
"""
import os
import sys

MARKERS = [
    ("### 1. Write Your Contract", "contracts/my_contract.py"),
    ("Direct mode provides Foundry-style test fixtures:", "tests/direct/test_my_contract.py"),
    ("Integration tests use the `genlayer-test` SDK", "tests/integration/test_my_contract.py"),
]


def first_block_after(lines, marker):
    i = next(n for n, l in enumerate(lines) if l.startswith(marker))
    while not lines[i].startswith("```python"):
        i += 1
    j = i + 1
    while not lines[j].startswith("```"):
        j += 1
    return "\n".join(lines[i + 1:j]) + "\n"


def main():
    src, out = sys.argv[1], sys.argv[2]
    lines = open(src, encoding="utf-8").read().split("\n")
    for marker, rel in MARKERS:
        path = os.path.join(out, rel)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w", encoding="utf-8") as f:
            f.write(first_block_after(lines, marker))
        print("wrote", rel)


if __name__ == "__main__":
    main()
