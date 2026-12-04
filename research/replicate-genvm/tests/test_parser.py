import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / 'scripts'))
import parse_logs as P  # noqa: E402


def test_tag_expr_presets():
	rel = P.tag_expr('integration & stable & !bench')
	assert rel({'integration', 'stable'})
	assert not rel({'integration', 'stable', 'bench'})
	assert not rel({'integration', 'unstable'})
	rust = P.tag_expr('(rust | integration) & !bench & !fuzz')
	assert rust({'rust', 'unit'}) and rust({'integration', 'semi-stable'})
	assert not rust({'fuzz', 'integration'})
	assert P.tag_expr('true')(set())


def test_semi_stable_is_not_stable():
	assert not P.tag_expr('stable')({'semi-stable'})


def test_status_lines_strip_ansi():
	text = '\x1b[92m✓\x1b[0m tests/a.jsonnet/0l in 1s\n\x1b[91m✗\x1b[0m tests/b.jsonnet/0s in 2s\n⊘ tests/c.jsonnet/0v skipped (dependency failed: x)\n'
	assert P.parse_status_lines(text) == {'tests/a.jsonnet/0l': 'pass', 'tests/b.jsonnet/0s': 'fail', 'tests/c.jsonnet/0v': 'skipped'}


def test_summary_counts():
	assert P.parse_summary_counts('Test execution summary\n  success_count: 5\n  failed_count: 2\n') == {'success_count': 5, 'failed_count': 2}


def test_inventory_parser():
	t = "    -\n      name: 'x/y'\n      tags:\n        - 'rust'\n        - 'unit'\n"
	assert P.parse_inventory(t) == [('x/y', frozenset({'rust', 'unit'}))]


def test_cargo_parser():
	t = ('     Running tests/rat.rs (/t/rat-1)\ntest result: ok. 30 passed; 0 failed; 0 ignored; 0 measured\n'
	     '     Running unittests src/lib.rs (/t/l)\ntest a::b ... FAILED\ntest result: FAILED. 2 passed; 1 failed; 0 ignored; 0 measured\n'
	     '---- a::b stdout ----\nerror sending request for url (https://test-server.genlayer.com/x)\nEXIT 101\n')
	r = P.parse_cargo(t)
	assert r['totals'] == {'passed': 32, 'failed': 1, 'ignored': 0}
	assert r['binaries'][0]['target'] == 'tests/rat.rs'
	assert r['failed_tests']['a::b'].startswith('env: test-server')


def test_saved_summary_matches_fresh_parse(tmp_path, monkeypatch):
	before = (ROOT / 'data' / 'summary.json').read_text()
	monkeypatch.setattr(P, 'OUT', tmp_path)
	P.main()
	assert json.loads((tmp_path / 'summary.json').read_text()) == json.loads(before)
	for name in ('release_preset_results.csv', 'py_std_results.csv', 'ci_coverage.csv', 'full_suite_results.csv'):
		assert (tmp_path / name).read_bytes() == (ROOT / 'data' / name).read_bytes(), name
