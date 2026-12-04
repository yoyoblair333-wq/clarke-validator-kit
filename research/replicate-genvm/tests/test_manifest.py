import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def test_every_data_file_is_listed_and_hash_matches():
	m = json.loads((ROOT / 'MANIFEST.json').read_text())['files']
	on_disk = {str(p.relative_to(ROOT)) for p in (ROOT / 'data').rglob('*') if p.is_file()}
	assert on_disk == set(m), f'unlisted or missing: {on_disk ^ set(m)}'
	for rel, e in m.items():
		assert hashlib.sha256((ROOT / rel).read_bytes()).hexdigest() == e['sha256'], rel


def test_every_entry_has_producer_and_derived_have_inputs():
	m = json.loads((ROOT / 'MANIFEST.json').read_text())['files']
	for rel, e in m.items():
		assert e['producer']
		if e['producer'] == 'scripts/parse_logs.py':
			assert e['inputs'] and all((ROOT / i).exists() for i in e['inputs'])
