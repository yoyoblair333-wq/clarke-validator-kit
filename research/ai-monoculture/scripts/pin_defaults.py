"""Pin the LLM backends of GenVM's public release config into data/.

Usage: python scripts/pin_defaults.py EXTRACTED_GENVM_RELEASE_DIR
  EXTRACTED_GENVM_RELEASE_DIR: genvm-linux-amd64.tar.xz of tag v0.3.0-rc7,
  extracted (the same artifact research/docs-vs-code pins).
Writes data/genvm_rc7_llm_backends.json: per backend its enabled flag, key
variable, host, priority and models with their capability flags, plus the
SHA-256 of the three files the default chain depends on. Needs PyYAML.
"""
import hashlib, json, re, sys
from pathlib import Path

import yaml

HERE = Path(__file__).resolve().parent.parent
FILES = ["config/genvm-module-llm.yaml", "config/genvm-llm-default.lua", "lib/genvm-lua/lib-llm.lua"]


def main(root):
    root = Path(root)
    cfg = yaml.safe_load((root / FILES[0]).read_text())
    out = {"source": "GenVM v0.3.0-rc7 release artifact genvm-linux-amd64.tar.xz, extracted",
           "sha256": {f: hashlib.sha256((root / f).read_bytes()).hexdigest() for f in FILES},
           "backends": {}}
    for name, b in cfg["backends"].items():
        m = re.search(r"ENV\[(\w+)\]", b.get("key", ""))
        out["backends"][name] = {
            "enabled": b.get("enabled", True), "key_env": m.group(1) if m else None,
            "host": b["host"], "priority": (b.get("meta") or {}).get("priority", 0),
            "models": {k: {"supports_json": bool(v.get("supports_json")), "supports_image": bool(v.get("supports_image"))}
                       for k, v in b["models"].items()}}
    lua = (root / FILES[1]).read_text()
    out["lua_tie_break_name_descending"] = "return a > b" in lua
    out["lua_priority_descending"] = "return a_priority > b_priority" in lua
    out["lua_falls_through_on_any_user_error"] = "lets fall back to retry" in lua
    lib = (root / FILES[2]).read_text()
    out["eq_templates_use_bool_format"] = 'EqComparative = { template_id = "eq_comparative", format = "bool" }' in lib
    (HERE / "data" / "genvm_rc7_llm_backends.json").write_text(json.dumps(out, indent=1) + "\n")
    print(json.dumps(out, indent=1))


if __name__ == "__main__":
    sys.exit(main(sys.argv[1]))
