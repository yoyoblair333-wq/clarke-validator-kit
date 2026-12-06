#!/usr/bin/env python3
"""glv-runner-pins: which GenVM releases can run a contract's pinned runners?

Standard library only. Works from the release snapshots in ../data/releases/ (built by
fetch_release.py from the published tarballs), so it needs no network and runs no GenVM code.

    python3 runner_pins.py check  path/to/contract.py [--release v0.6.0-rc19]
    python3 runner_pins.py diff   v0.6.0-rc17 v0.6.0-rc19
    python3 runner_pins.py verify-tree /path/to/genvm-root      # content-address check of an install
    python3 runner_pins.py releases

Exit code of `check`: 0 if every concrete pin ships in the chosen release, 1 if any does not,
2 if a pin is a tag (`:test` / `:latest`), which validators refuse outside debug mode.
"""
import argparse
import hashlib
import json
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
DATA = os.path.join(os.path.dirname(HERE), 'data')

# ---------------------------------------------------------------- content-address encodings

# Nix base32 (GenVM v0.2 legacy runners, `.tar`): post-install `digest_to_hash_id`.
NIX32 = '0123456789abcdfghijklmnpqrsvwxyz'
# GVM32 (v0.3 / v0.4 runners, `.zip`): executor crate sdk-rs `gvm32.rs` (Crockford alphabet).
GVM32 = '0123456789abcdefghjkmnpqrstvwxyz'


def nix32(digest: bytes) -> str:
	n = len(digest)
	length = (n * 8 - 1) // 5 + 1
	out = []
	for k in range(length - 1, -1, -1):
		b = k * 5
		i, j = b // 8, b % 8
		c = (digest[i] >> j) | (0 if i >= n - 1 else digest[i + 1] << (8 - j))
		out.append(NIX32[c & 0x1F])
	return ''.join(out)


def gvm32(digest: bytes) -> str:
	out, value, bits = [], 0, 0
	for byte in digest:
		value = (value << 8) | byte
		bits += 8
		while bits >= 5:
			bits -= 5
			out.append(GVM32[(value >> bits) & 0x1F])
		value &= (1 << bits) - 1
	if bits:
		out.append(GVM32[(value << (5 - bits)) & 0x1F])
	return ''.join(out)


def gvm32_decode(s: str) -> bytes | None:
	"""Lenient decoder with the same rules as gvm32.rs: case-insensitive, o->0, i/l->1, '-' skipped."""
	out, value, bits = bytearray(), 0, 0
	for ch in s:
		if ch == '-':
			continue
		c = ch.lower()
		c = {'o': '0', 'i': '1', 'l': '1'}.get(c, c)
		if c not in GVM32:
			return None
		value = (value << 5) | GVM32.index(c)
		bits += 5
		if bits >= 8:
			bits -= 8
			out.append((value >> bits) & 0xFF)
			value &= (1 << bits) - 1
	if value != 0:
		return None
	return bytes(out)


def archive_id(member_name: str) -> tuple[str, str, str] | None:
	"""(runner name, hash id, encoding) from `.../<name>/<h2>/<rest>.<tar|zip>`.

	The encoding follows the directory, not the extension: archives under
	`executor/<line>/legacy-runners/` (the v0.2 line) are named by Nix base32 of their sha256;
	archives under `runners/` by GVM32, including the `.tar` ones that rc0-rc2 shipped."""
	parts = member_name.strip('/').split('/')
	if parts and parts[0] == '.':
		parts = parts[1:]
	if len(parts) < 4 or not parts[-1].endswith(('.tar', '.zip')):
		return None
	if 'legacy-runners' in parts[:-3]:
		enc = 'nix32'
	elif 'runners' in parts[:-3]:
		enc = 'gvm32'
	else:
		return None
	return parts[-3], parts[-2] + parts[-1].rsplit('.', 1)[0], enc


def expected_id(sha256_hex: str, encoding: str) -> str:
	d = bytes.fromhex(sha256_hex)
	return nix32(d) if encoding == 'nix32' else gvm32(d)


def member_sha256(members: dict, m: dict) -> str | None:
	"""sha256 of a member, following a hard link to its target (rc0 ships one)."""
	if m.get('sha256'):
		return m['sha256']
	if m.get('linkname'):
		t = members.get(m['linkname'].lstrip('./'))
		return t.get('sha256') if t else None
	return None


def archive_members(rel: dict) -> dict:
	"""name (without leading ./) -> member record, over both tarballs of a release."""
	out = {}
	for a in rel['archives'].values():
		for m in a['members']:
			out[m['name'].lstrip('./')] = m
	return out


# ---------------------------------------------------------------- release snapshots


def release_names() -> list[str]:
	d = os.path.join(DATA, 'releases')
	names = [n[:-5] for n in os.listdir(d) if n.endswith('.json')]
	return sorted(names, key=lambda t: [int(x) if x.isdigit() else x for x in re.split(r'(\d+)', t)])


def load_release(tag: str) -> dict:
	with open(os.path.join(DATA, 'releases', tag + '.json')) as f:
		return json.load(f)


def fork_set(label: str | None, line: str) -> tuple[str, ...]:
	"""Normalised fork set. Flat registries carry no label; use the line's major.minor, which is
	how every manifest that does label lines names them (`v0.2.17` -> `genvm/executor/v0.2`)."""
	if label and not label.startswith('line:'):
		return tuple(sorted(label.split('|')))
	m = re.match(r'^v(\d+)\.(\d+)\.', line)
	return (f'genvm/executor/v{m.group(1)}.{m.group(2)}',)


def shipped_forks(rel: dict) -> dict[tuple[str, str], tuple[str, ...]]:
	"""(runner, hash) -> union of normalised forks over every line that registers it."""
	out: dict[tuple[str, str], set] = {}
	for line, reg in rel['registries'].items():
		for name, hashes in reg['runners'].items():
			for h, forks in hashes.items():
				out.setdefault((name, h), set()).update(fork_set(forks, line))
	return {k: tuple(sorted(v)) for k, v in out.items()}


def shipped(rel: dict) -> dict[tuple[str, str], list[str]]:
	"""(runner, hash) -> list of (line, forks) strings saying where it is registered."""
	out: dict[tuple[str, str], list[str]] = {}
	for line, reg in rel['registries'].items():
		for name, hashes in reg['runners'].items():
			for h, forks in hashes.items():
				out.setdefault((name, h), []).append(f'{line}:{forks}')
	return out


# ---------------------------------------------------------------- pins

DEPENDS_RE = re.compile(r'"Depends"\s*:\s*"([^"]+)"')
PIN_RE = re.compile(r'^([A-Za-z0-9_-]+):([A-Za-z0-9_=-]+)$')
TAGS = {'test', 'latest'}


def classify_pin(pin: str) -> tuple[str, str | None, str | None]:
	"""('tag'|'concrete'|'placeholder'|'malformed', name, hash)."""
	m = PIN_RE.match(pin)
	if not m:
		return ('placeholder' if ('{' in pin or '<' in pin) else 'malformed', None, None)
	name, h = m.groups()
	if h in TAGS:
		return ('tag', name, h)
	return ('concrete', name, h)


def pins_in_text(text: str) -> list[str]:
	return DEPENDS_RE.findall(text)


def where_pin_ships(name: str, h: str, releases: list[str]) -> list[str]:
	return [t for t in releases if (name, h) in shipped(load_release(t))]


# ---------------------------------------------------------------- commands


def cmd_releases(_a):
	for t in release_names():
		r = load_release(t)
		lines = ', '.join(f'{k} ({sum(len(v) for v in r["registries"][k]["runners"].values())} runners)'
		                  for k in r['registries'])
		print(f'{t}: {lines}')
	return 0


def cmd_check(a):
	rels = release_names()
	target = a.release or rels[-1]
	if target not in rels:
		print(f'unknown release {target}; known: {", ".join(rels)}', file=sys.stderr)
		return 3
	ship = shipped(load_release(target))
	worst = 0
	for path in a.files:
		with open(path, encoding='utf-8', errors='replace') as f:
			pins = pins_in_text(f.read())
		if not pins:
			print(f'{path}: no "Depends" pin found')
			worst = max(worst, 1)
			continue
		for pin in pins:
			kind, name, h = classify_pin(pin)
			if kind == 'tag':
				print(f'{path}: {pin}: TAG pin. Validators refuse :{h} outside debug mode; pin a hash.')
				worst = max(worst, 2)
			elif kind != 'concrete':
				print(f'{path}: {pin}: not a runner id ({kind})')
				worst = max(worst, 1)
			elif (name, h) in ship:
				print(f'{path}: {pin}: ships in {target} ({"; ".join(ship[(name, h)])})')
			else:
				also = where_pin_ships(name, h, rels)
				hint = f'last shipped in {also[-1]}' if also else 'shipped in no known release'
				print(f'{path}: {pin}: NOT in {target} ({hint})')
				worst = max(worst, 1)
	return worst


def cmd_diff(a):
	ra, rb = load_release(a.old), load_release(a.new)
	sa, sb = shipped(ra), shipped(rb)
	la, lb = set(ra['registries']), set(rb['registries'])
	for x in sorted(la - lb):
		print(f'- executor line {x}')
	for x in sorted(lb - la):
		print(f'+ executor line {x}')
	for k in sorted(set(sa) - set(sb)):
		print(f'- runner {k[0]}:{k[1]}  (was {"; ".join(sa[k])})')
	for k in sorted(set(sb) - set(sa)):
		print(f'+ runner {k[0]}:{k[1]}  ({"; ".join(sb[k])})')
	for k in sorted(set(sa) & set(sb)):
		fa = sorted(x.split(':', 1)[1] for x in sa[k])
		fb = sorted(x.split(':', 1)[1] for x in sb[k])
		if fa != fb:
			print(f'~ runner {k[0]}:{k[1]}  forks {fa} -> {fb}')
	return 0


def cmd_verify_tree(a):
	"""Re-hash every runner archive under <root> and compare it with the id in its path."""
	bad = n = 0
	for dp, _dn, fn in os.walk(a.root):
		for name in fn:
			p = os.path.join(dp, name)
			rel = os.path.relpath(p, a.root)
			aid = archive_id(rel.replace(os.sep, '/'))
			if not aid:
				continue
			h = hashlib.sha256()
			with open(p, 'rb') as f:
				for chunk in iter(lambda: f.read(1 << 20), b''):
					h.update(chunk)
			n += 1
			if expected_id(h.hexdigest(), aid[2]) != aid[1]:
				bad += 1
				print(f'MISMATCH {rel}')
	print(f'{n} runner archives checked, {bad} mismatched')
	return 1 if bad or n == 0 else 0


def main(argv=None):
	p = argparse.ArgumentParser(description=__doc__.split('\n')[0])
	sub = p.add_subparsers(dest='cmd', required=True)
	sub.add_parser('releases')
	c = sub.add_parser('check')
	c.add_argument('files', nargs='+')
	c.add_argument('--release')
	d = sub.add_parser('diff')
	d.add_argument('old')
	d.add_argument('new')
	v = sub.add_parser('verify-tree')
	v.add_argument('root')
	a = p.parse_args(argv)
	return {'releases': cmd_releases, 'check': cmd_check, 'diff': cmd_diff,
	        'verify-tree': cmd_verify_tree}[a.cmd](a)


if __name__ == '__main__':
	sys.exit(main())
