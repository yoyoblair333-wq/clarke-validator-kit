#!/usr/bin/env python3
"""Copy the frozen config.yaml snapshots and the changelogs out of a genlayer-docs clone.

    python3 -I scripts/fetch_snapshots.py /path/to/genlayer-docs   (needs full history)
"""
import hashlib
import json
import os
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
DATA = os.path.join(ROOT, 'data')

SNAPSHOTS = [
	('v0.3.7', 'b031539'), ('v0.3.8', '2b40f59'), ('v0.3.9', '40f06d2'), ('v0.3.11', 'e662ebf'),
	('v0.4.1', '11eac14'), ('v0.4.2', '7127bfd'), ('v0.4.5', '895c3d6'), ('v0.5.0', '56ed8ba'),
	('v0.5.8', 'bc5c24e'), ('v0.5.10', 'd55b568'), ('v0.5.11', 'c891c06'), ('v0.5.13', '59c753e'),
	('v0.5.14', '31098f0'), ('v0.6.0-rc.1', 'd96c305'), ('v0.6.0-rc.2', 'e14301d'),
	('v0.6.0-rc.3', 'f3f4eb4'), ('v0.6.0', 'f786f8d'), ('docs-a171ba9', 'a171ba9e'),
]
PATH = 'content/validators/config.yaml'


def git(repo, *args):
	return subprocess.run(['git', '-C', repo] + list(args), check=True, capture_output=True).stdout


def main():
	repo = sys.argv[1]
	os.makedirs(os.path.join(DATA, 'templates'), exist_ok=True)
	os.makedirs(os.path.join(DATA, 'changelog'), exist_ok=True)
	index = []
	prev = None
	for name, short in SNAPSHOTS:
		full = git(repo, 'rev-parse', short).decode().strip()
		blob = git(repo, 'show', f'{full}:{PATH}')
		with open(os.path.join(DATA, 'templates', name + '.yaml'), 'wb') as f:
			f.write(blob)
		spans = []
		if prev:
			spans = git(repo, 'log', '--format=%h %ad %s', '--date=short', f'{prev}..{full}', '--', PATH).decode().splitlines()
		index.append({'release': name, 'commit': full, 'sha256': hashlib.sha256(blob).hexdigest(), 'spans': spans})
		prev = full
	head = SNAPSHOTS[-1][1]
	for fn in git(repo, 'ls-tree', '--name-only', head, 'content/validators/changelog/').decode().split():
		blob = git(repo, 'show', f'{head}:{fn}')
		with open(os.path.join(DATA, 'changelog', os.path.basename(fn)), 'wb') as f:
			f.write(blob)
	with open(os.path.join(DATA, 'snapshots.json'), 'w') as f:
		json.dump(index, f, indent=1)
		f.write('\n')
	print(len(index), 'templates')


if __name__ == '__main__':
	main()
