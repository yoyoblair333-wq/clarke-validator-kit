"""Write MANIFEST.json: SHA-256 of every file in this folder (except itself, verifier output and private notes)."""
import hashlib
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent.parent
SKIP = {"MANIFEST.json", "PRIVATE-NOTES.md", "data/verify_report.json", "data/leak_scan.json"}


def main():
    files = {}
    for p in sorted(HERE.rglob("*")):
        r = str(p.relative_to(HERE))
        if p.is_file() and r not in SKIP and "__pycache__" not in p.parts and ".pytest_cache" not in p.parts:
            files[r] = hashlib.sha256(p.read_bytes()).hexdigest()
    (HERE / "MANIFEST.json").write_text(json.dumps({"algorithm": "sha256", "files": files}, indent=1, sort_keys=True) + "\n")
    print(len(files), "files in MANIFEST.json")


if __name__ == "__main__":
    main()
