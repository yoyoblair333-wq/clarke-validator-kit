#!/usr/bin/env python3
"""Negative controls: each mutation below must make verify.py fail the named check.

Usage: python3 negative_controls.py [same --docs/--research/--cli arguments as verify.py]
"""
import json, os, shutil, subprocess, sys, tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
KIT = os.path.normpath(os.path.join(HERE, "..", ".."))
MUTATIONS = [
    ("C1_code_blocks_identical", "QUICKSTART.zh.md", "--network testnet-clarke\n```", "--network testnet-bradbury\n```"),
    ("C2_code_block_coverage", "QUICKSTART.ru.md", "```bash\ndocker restart genlayer-node-webdriver\n```\n", ""),
    ("C3_inline_code_per_section", "QUICKSTART.es.md", "`GENLAYERNODE_ROLLUP_GENLAYERCHAINRPCKEY`", "`GENLAYERNODE_ROLLUP_RPCKEY`"),
    ("C4_links_per_section", "QUICKSTART.tr.md", "(https://docs.genlayer.com/validators/changelog)", "(https://docs.genlayer.com/validators/changelogs)"),
    ("C5_headings_parity", "QUICKSTART.ko.md", "### 10.9 ", "#### 10.9 "),
    ("C6_config_keys_exist", "QUICKSTART.en.md", "`node.network` to", "`node.networkname` to"),
    ("C8_provenance", "QUICKSTART.en.md", "journalctl -u genlayer-node -n 50 --no-pager", "journalctl -u genlayer-node -n 500 --no-pager"),
    ("C10_cli_flags", "QUICKSTART.en.md", "--account owner --network testnet-clarke\n```", "--acount owner --network testnet-clarke\n```"),
    ("C11_clarke_constants", "QUICKSTART.en.md", "  genesis: 713692", "  genesis: 713693"),
    ("C13_real_translation", "QUICKSTART.es.md", "Necesitas un servidor y algunas cosas en tu propio ordenador.", "You need a server and a few things on your own computer."),
]

def main():
    extra = sys.argv[1:]
    results, ok_all = [], True
    for check, fname, old, new in MUTATIONS:
        tmp = tempfile.mkdtemp()
        dst = os.path.join(tmp, "docs", "clarke-quickstart-i18n")
        shutil.copytree(HERE, dst, ignore=shutil.ignore_patterns("sources", "results", "__pycache__"))
        for f in ["FAQ.md", "TROUBLESHOOTING.md", "OPERATIONS.md"]:
            shutil.copy(os.path.join(KIT, "docs", f), os.path.join(tmp, "docs", f))
        for f in ["install.sh", "failover/README.md"]:
            os.makedirs(os.path.dirname(os.path.join(tmp, f)), exist_ok=True)
            shutil.copy(os.path.join(KIT, f), os.path.join(tmp, f))
        p = os.path.join(dst, fname)
        s = open(p, encoding="utf-8").read()
        assert old in s, (check, old)
        open(p, "w", encoding="utf-8").write(s.replace(old, new, 1))
        out = os.path.join(tmp, "out")
        subprocess.run([sys.executable, os.path.join(dst, "verify.py"), "--kit", KIT, "--out", out] + extra,
                       capture_output=True, text=True)
        R = json.load(open(os.path.join(out, "verify-report.json")))
        caught = not R[check]["ok"]
        ok_all &= caught
        results.append((check, fname, caught))
        shutil.rmtree(tmp)
    for check, fname, caught in results:
        print(f"{'CAUGHT' if caught else 'MISSED'}  {check}  (mutation in {fname})")
    print(f"negative controls caught: {sum(c for *_, c in results)}/{len(results)}")
    return 0 if ok_all else 1

if __name__ == "__main__":
    sys.exit(main())
