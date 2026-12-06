#!/usr/bin/env python3
"""History arm (amendment A1, exploratory): run the checker at every genlayer-docs commit that
touched the validator pages or the shipped files since the config sync began (20 Jul 2025),
and record each block's class. Writes data/history.json.

    python3 -I scripts/history.py /path/to/genlayer-docs-clone-with-history
"""
import json
import os
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import snippet_drift as sd  # noqa: E402

SHIPPED = ('docker-compose.yaml', 'docker-compose-monitoring.yaml', 'alloy-config.river',
           'config.yaml', 'clarke.yaml', 'bradbury.yaml')
PAGE_DIRS = ('pages/validators/', 'pages/api-references/genlayer-node/')
PATHS = ['content/validators', 'pages/validators', 'pages/api-references/genlayer-node']


def git(repo, *a, inp=None):
	return subprocess.run(['git', '-C', repo] + list(a), check=True, capture_output=True, input=inp).stdout


def tree_files(repo, commit):
	out = git(repo, 'ls-tree', '-r', commit, '--', *PATHS).decode().splitlines()
	want = {}
	for ln in out:
		meta, path = ln.split('\t', 1)
		_, typ, oid = meta.split()
		if typ != 'blob':
			continue
		if path.startswith(PAGE_DIRS) and path.endswith(('.md', '.mdx')):
			want[path] = oid
		elif path.startswith('content/validators/') and os.path.basename(path) in SHIPPED and path.count('/') == 2:
			want[path] = oid
	if not want:
		return {}, {}
	data = git(repo, 'cat-file', '--batch', inp=('\n'.join(want.values()) + '\n').encode())
	blobs = {}
	pos = 0
	for path, oid in want.items():
		nl = data.index(b'\n', pos)
		hdr = data[pos:nl].split()
		size = int(hdr[2])
		blobs[path] = data[nl + 1:nl + 1 + size].decode('utf-8', 'replace')
		pos = nl + 1 + size + 1
	pages = {p: t for p, t in blobs.items() if p.startswith(PAGE_DIRS)}
	shipped = {os.path.basename(p): t for p, t in blobs.items() if p.startswith('content/')}
	return pages, shipped


def main():
	repo = sys.argv[1]
	log = git(repo, 'log', '--reverse', '--format=%H %ct %ad', '--date=short', '--since=2025-07-20', '--', *PATHS).decode().split('\n')
	rows = []
	for ln in filter(None, log):
		commit, ts, day = ln.split()
		pages, shipped = tree_files(repo, commit)
		r = sd.run(pages, shipped) if shipped else {'blocks': [], 'pin_conflicts': {}}
		rows.append({'commit': commit, 'ts': int(ts), 'date': day, 'shipped': sorted(shipped),
		             'blocks': [[b['page'], b['line'], b['class'], b['home'], b['lines'], b['share']]
		                        for b in r['blocks']],
		             'pin_conflicts': r['pin_conflicts']})
	with open(os.path.join(os.path.dirname(HERE), 'data', 'history.json'), 'w') as f:
		json.dump(rows, f, indent=0)
		f.write('\n')
	print(len(rows), 'commits')


if __name__ == '__main__':
	main()
