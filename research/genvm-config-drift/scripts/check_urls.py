#!/usr/bin/env python3
"""HTTP status of every schema URL the shipped files and the schema name, plus the file's real home.

    python3 -I check_urls.py            # writes data/url_checks.json (network: GET, no body kept)
"""
import datetime
import hashlib
import json
import os
import urllib.error
import urllib.request

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
REAL = 'https://raw.githubusercontent.com/genlayerlabs/genvm-manager/refs/tags/v0.6.0-rc17/docs/schemas/default-config.json'


def status(url):
	try:
		with urllib.request.urlopen(urllib.request.Request(url.split('#')[0]), timeout=30) as r:
			return r.status, hashlib.sha256(r.read()).hexdigest()
	except urllib.error.HTTPError as e:
		return e.code, None


def main():
	m = json.load(open(os.path.join(ROOT, 'data', 'model.json')))
	urls = {}
	for tag, secs in m['shipped'].items():
		for sec, v in secs.items():
			urls.setdefault(v['schema_url'].split('#')[0], []).append(f'{tag}:{sec}')
	urls.setdefault(m['sources']['schema_id'], []).append('schema $id')
	urls.setdefault(REAL, []).append('genvm-manager tag v0.6.0-rc17 (where the file is)')
	out = {'checked_utc': datetime.datetime.now(datetime.timezone.utc).strftime('%Y-%m-%dT%H:%MZ'), 'urls': []}
	for u, who in urls.items():
		code, sha = status(u)
		out['urls'].append({'url': u, 'named_by': who, 'status': code, 'body_sha256': sha})
	json.dump(out, open(os.path.join(ROOT, 'data', 'url_checks.json'), 'w'), indent=1)
	for x in out['urls']:
		print(x['status'], x['url'], x['named_by'])


if __name__ == '__main__':
	main()
