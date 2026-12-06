#!/usr/bin/env python3
"""Snapshot one published genvm-manager release without unpacking or running it.

    python3 -I fetch_release.py v0.6.0-rc19 WORKDIR           # stream both tarballs, then build
    python3 -I fetch_release.py v0.6.0-rc19 WORKDIR --build-only

Streams genvm-amd64-linux.tar.xz and genvm-universal.tar.xz from the GitHub release page,
hashes every member, keeps only small text members (registries, manifest, configs) in WORKDIR,
and writes ../data/releases/<tag>.json. Nothing from the archives is executed.
A release without a universal tarball (rc0 shipped its runners in the amd64 one) is recorded
as such. Standard library only.
"""
import hashlib
import json
import os
import re
import sys
import tarfile
import urllib.error
import urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(os.path.dirname(HERE), 'data', 'releases')
URL = 'https://github.com/genlayerlabs/genvm-manager/releases/download/{tag}/genvm-{kind}.tar.xz'
KINDS = ('amd64-linux', 'universal')
KEEP_SUFFIX = ('.json', '.yaml', '.yml')


def stream(tag, kind, work):
	url = URL.format(tag=tag, kind=kind)
	try:
		resp = urllib.request.urlopen(url)
	except urllib.error.HTTPError as e:
		return {'url': url, 'http_status': e.code, 'members': []}
	whole = hashlib.sha256()

	class Tee:
		def read(self, n=-1):
			b = resp.read(n)
			whole.update(b)
			return b

	members = []
	small = os.path.join(work, f'small-{tag}-{kind}')
	with tarfile.open(fileobj=Tee(), mode='r|xz') as tf:
		for m in tf:
			rec = {'name': m.name, 'size': m.size, 'mode': oct(m.mode), 'type': m.type.decode()}
			if m.issym() or m.islnk():
				rec['linkname'] = m.linkname
			if m.isfile():
				f = tf.extractfile(m)
				h = hashlib.sha256()
				keep = m.name.endswith(KEEP_SUFFIX) and m.size < 1_000_000
				buf = bytearray()
				for chunk in iter(lambda: f.read(1 << 20), b''):
					h.update(chunk)
					if keep:
						buf += chunk
				rec['sha256'] = h.hexdigest()
				if keep:
					p = os.path.join(small, m.name)
					os.makedirs(os.path.dirname(p), exist_ok=True)
					with open(p, 'wb') as out:
						out.write(buf)
			members.append(rec)
	while resp.read(1 << 20):
		pass
	return {'url': url, 'http_status': 200, 'archive_sha256': whole.hexdigest(), 'members': members}


def parse_manifest_forks(text):
	"""executor line -> fork label, from data/manifest.yaml (tiny fixed layout, no YAML library)."""
	forks, cur, in_ev = {}, None, False
	for line in text.splitlines():
		if re.match(r'^executor_versions:\s*$', line):
			in_ev = True
			continue
		if in_ev and re.match(r'^\S', line):
			in_ev = False
		if not in_ev:
			continue
		m = re.match(r'^  (v[0-9][^:]*):\s*$', line)
		if m:
			cur = m.group(1)
			forks[cur] = None
			continue
		m = re.match(r'^    fork:\s*"?([^"\s]+)"?\s*$', line)
		if m and cur:
			forks[cur] = m.group(1)
	return forks


def build(tag, work):
	arch = {}
	for kind in KINDS:
		p = os.path.join(work, f'list-{tag}-{kind}.json')
		with open(p) as f:
			arch[kind] = json.load(f)
	small = os.path.join(work, f'small-{tag}-amd64-linux')
	with open(os.path.join(small, 'data', 'manifest.yaml')) as f:
		manifest_text = f.read()
	line_forks = parse_manifest_forks(manifest_text)
	registries = {}
	exec_dir = os.path.join(small, 'executor')
	for line in sorted(os.listdir(exec_dir)):
		allp = os.path.join(exec_dir, line, 'data', 'all.json')
		if not os.path.exists(allp):
			continue
		with open(allp) as f:
			raw = json.load(f)
		runners, latest, fmt = {}, {}, 'flat'
		for name, v in raw.items():
			if isinstance(v, (list, str)):
				label = line_forks.get(line) or f'line:{line}'
				runners[name] = {h: label for h in ([v] if isinstance(v, str) else v)}
			else:
				fmt = 'versioned'
				runners[name] = {h: x.get('forks') for h, x in v['versions'].items()}
				latest[name] = v.get('latest')
		lp = os.path.join(exec_dir, line, 'data', 'latest.json')
		if os.path.exists(lp):
			with open(lp) as f:
				latest = json.load(f)
		registries[line] = {'format': fmt, 'manifest_fork': line_forks.get(line),
		                    'runners': runners, 'latest': latest}
	cf = os.path.join(small, 'data', 'genvm-chainforks.json')
	chainforks = None
	if os.path.exists(cf):
		with open(cf) as f:
			chainforks = json.load(f)
	snap = {
		'tag': tag,
		'archives': {k: {kk: vv for kk, vv in a.items()} for k, a in arch.items()},
		'manifest_line_forks': line_forks,
		'registries': registries,
		'chainforks': chainforks,
	}
	os.makedirs(OUT, exist_ok=True)
	with open(os.path.join(OUT, tag + '.json'), 'w') as f:
		json.dump(snap, f, indent=1, sort_keys=True)
		f.write('\n')
	return snap


def main():
	tag, work = sys.argv[1], sys.argv[2]
	if '--build-only' not in sys.argv:
		os.makedirs(work, exist_ok=True)
		for kind in KINDS:
			rec = stream(tag, kind, work)
			with open(os.path.join(work, f'list-{tag}-{kind}.json'), 'w') as f:
				json.dump(rec, f)
	build(tag, work)
	print('wrote', tag)


if __name__ == '__main__':
	main()
