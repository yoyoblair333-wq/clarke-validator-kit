#!/usr/bin/env python3
"""Write MANIFEST.json: SHA-256 of every data and output file, with its producer and inputs."""
import hashlib, json, sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DERIVED = {
	'data/summary.json': 'scripts/parse_logs.py',
	'data/release_preset_results.csv': 'scripts/parse_logs.py',
	'data/py_std_results.csv': 'scripts/parse_logs.py',
	'data/ci_coverage.csv': 'scripts/parse_logs.py',
	'data/full_suite_results.csv': 'scripts/parse_logs.py',
}
RAW_PRODUCER = {
	'data/genvm_presets/': 'copied from genvm@v0.3.0-rc7 tests/presets/',
	'data/logs/permits_probe_step1_bucket_totals.log': 'interactive probe: first hunk of data/permits_probe_fix.diff only (bucket_totals) plus a line logging the manager reply',
	'data/permits_probe_fix.diff': 'git diff of the probe-only patch (scripts/replicate.sh step 9); never applied to any repo',
}


def sha(p):
	return hashlib.sha256(p.read_bytes()).hexdigest()


def manifest():
	files = sorted(p for p in (ROOT / 'data').rglob('*') if p.is_file())
	raw_inputs = sorted(str(p.relative_to(ROOT)) for p in files if str(p.relative_to(ROOT)).startswith(('data/logs/', 'data/genvm_presets/')))
	entries = {}
	for p in files:
		rel = str(p.relative_to(ROOT))
		if rel in DERIVED:
			producer, inputs = DERIVED[rel], raw_inputs
		else:
			producer = next((v for k, v in RAW_PRODUCER.items() if rel.startswith(k)), 'scripts/replicate.sh (raw log or artifact from the run)')
			inputs = []
		entries[rel] = {'sha256': sha(p), 'bytes': p.stat().st_size, 'producer': producer, 'inputs': inputs}
	return {'about': 'SHA-256 of every file under data/. tests/test_manifest.py recomputes them.', 'files': entries}


if __name__ == '__main__':
	(ROOT / 'MANIFEST.json').write_text(json.dumps(manifest(), indent=1, sort_keys=True) + '\n')
	print('wrote MANIFEST.json')
