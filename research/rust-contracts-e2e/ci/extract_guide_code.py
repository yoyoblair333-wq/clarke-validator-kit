"""Write the guide's Cargo.toml and src/main.rs, taken from its code blocks, into a fresh project folder.

    python3 extract_guide_code.py <first-rust-contract.mdx> <out-dir>
"""
import os
import re
import sys

src = open(sys.argv[1]).read()
blocks = re.findall(r"```(\w+)\n(.*?)```", src, re.S)
toml = [b for lang, b in blocks if lang == "toml"]
rust = [b for lang, b in blocks if lang == "rust"]
if len(toml) != 1 or not rust:
    sys.exit(f"expected 1 toml block and at least 1 rust block, found {len(toml)} and {len(rust)}")
out = sys.argv[2]
os.makedirs(os.path.join(out, "src"), exist_ok=True)
open(os.path.join(out, "Cargo.toml"), "w").write(toml[0])
open(os.path.join(out, "src", "main.rs"), "w").write(rust[0])
print(f"wrote {out}/Cargo.toml and {out}/src/main.rs")
