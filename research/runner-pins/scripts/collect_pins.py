#!/usr/bin/env python3
"""Record every "Depends" runner pin in official GenLayer repositories at pinned commits.

    python3 -I collect_pins.py OUT.json NAME=COMMIT=DIR [NAME=COMMIT=DIR ...]

DIR is a checkout (or `git archive` extract) of the repository at COMMIT. Writes, for each pin,
the repository, commit, file path, line number and the pin string. Records no source text beyond
the pin itself. Standard library only.
"""
import json
import os
import re
import sys

DEPENDS_RE = re.compile(r'"Depends"\s*:\s*"([^"]+)"')
SKIP_DIRS = {'.git', 'node_modules', '__pycache__', '.venv', 'dist', 'build'}


def scan(root):
	out = []
	for dp, dn, fn in os.walk(root):
		dn[:] = sorted(d for d in dn if d not in SKIP_DIRS)
		for name in sorted(fn):
			p = os.path.join(dp, name)
			try:
				with open(p, 'rb') as f:
					raw = f.read()
			except OSError:
				continue
			if b'\0' in raw[:4096] or b'Depends' not in raw:
				continue
			text = raw.decode('utf-8', errors='replace')
			for i, line in enumerate(text.splitlines(), 1):
				for pin in DEPENDS_RE.findall(line):
					out.append({'path': os.path.relpath(p, root).replace(os.sep, '/'), 'line': i, 'pin': pin})
	return out


def main():
	out_path = sys.argv[1]
	result = []
	for spec in sys.argv[2:]:
		name, commit, root = spec.split('=', 2)
		for rec in scan(root):
			result.append({'repo': name, 'commit': commit, **rec})
	with open(out_path, 'w') as f:
		json.dump(result, f, indent=1)
		f.write('\n')
	print(len(result), 'pins')


if __name__ == '__main__':
	main()
