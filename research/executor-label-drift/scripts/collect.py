#!/usr/bin/env python3
"""Collect the v0.2.x executor source revision behind every genvm-manager release.

    python3 -I collect.py GM_CHECKOUT EXECUTOR_GIT_DIR OUT.json

GM_CHECKOUT: a genvm-manager clone with tags v0.6.0-rc0..rc19 fetched (depth 1 is enough).
EXECUTOR_GIT_DIR: a clone of genlayerlabs/genvm-executor (a blob-less bare clone works; git fetches
blobs on demand) containing every submodule commit. Only git metadata, file lists, line counts and
Cargo.lock versions are recorded. Standard library only (calls git).
"""
import json
import re
import subprocess
import sys

TAGS = [f'v0.6.0-rc{i}' for i in range(20)]


def git(d, *a):
	return subprocess.run(['git', '-C', d] + list(a), check=True, capture_output=True, text=True).stdout


def lock_versions(gx, commit):
	out = {}
	for path in ('Cargo.lock', 'executor/Cargo.lock'):
		try:
			text = git(gx, 'show', f'{commit}:{path}')
		except subprocess.CalledProcessError:
			continue
		for m in re.finditer(r'\[\[package\]\]\nname = "([^"]+)"\nversion = "([^"]+)"', text):
			if m.group(1) in ('wasmtime', 'wasmparser', 'cranelift-codegen', 'wasmtime-wasi'):
				out.setdefault(path, {}).setdefault(m.group(1), set()).add(m.group(2))
	return {p: {k: sorted(v) for k, v in d.items()} for p, d in out.items()}


def main():
	gm, gx, out = sys.argv[1:4]
	rel = []
	for t in TAGS:
		line = git(gm, 'ls-tree', t, 'executors/v0.2.x').split()
		c = line[2] if line else None
		rec = {'tag': t, 'commit': c}
		if c:
			rec['date'], rec['subject'] = git(gx, 'log', '-1', '--format=%cI%x09%s', c).strip().split('\t', 1)
			rec['locks'] = lock_versions(gx, c)
		rel.append(rec)
	pairs = []
	for a, b in zip(rel, rel[1:]):
		if not a['commit'] or not b['commit'] or a['commit'] == b['commit']:
			pairs.append({'from': a['tag'], 'to': b['tag'], 'same_commit': a['commit'] == b['commit'], 'files': []})
			continue
		files = []
		for line in git(gx, 'diff', '--numstat', '--no-renames', a['commit'], b['commit']).splitlines():
			add, dele, path = line.split('\t', 2)
			files.append({'path': path, 'added': None if add == '-' else int(add), 'deleted': None if dele == '-' else int(dele)})
		subjects = git(gx, 'log', '--format=%s', f"{a['commit']}..{b['commit']}").splitlines()
		ahead = git(gx, 'merge-base', '--is-ancestor', a['commit'], b['commit']) if False else None
		try:
			git(gx, 'merge-base', '--is-ancestor', a['commit'], b['commit'])
			linear = True
		except subprocess.CalledProcessError:
			linear = False
		pairs.append({'from': a['tag'], 'to': b['tag'], 'same_commit': False, 'linear': linear,
		              'commits': len(subjects), 'subjects': subjects, 'files': files})
	self_diff = git(gx, 'diff', '--numstat', rel[-1]['commit'], rel[-1]['commit'])
	with open(out, 'w') as f:
		json.dump({'releases': rel, 'pairs': pairs, 'nc2_self_diff_lines': len(self_diff.splitlines())}, f, indent=1)
		f.write('\n')


if __name__ == '__main__':
	main()
