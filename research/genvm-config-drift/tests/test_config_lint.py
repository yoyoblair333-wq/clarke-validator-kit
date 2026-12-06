"""Tests for scripts/config_lint.py. Standard library only:  python3 -I -m unittest discover -s tests"""
import contextlib
import io
import json
import os
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(os.path.dirname(HERE), 'scripts'))
import analyze  # noqa: E402
import config_lint as cl  # noqa: E402

M = cl.load_model()


def shipped(section):
	return analyze.skeleton(M['shipped']['rc17'][section]['keys'])


def codes(section, data):
	return sorted(x[1] for x in cl.lint(M, section, data))


class Lint(unittest.TestCase):
	def test_shipped_files_are_clean(self):
		for sec in ('llm', 'web', 'manager', 'genvm'):
			self.assertEqual(codes(sec, shipped(sec)), [], sec)

	def test_typo_in_module_is_ignored_warning_with_hint(self):
		d = shipped('manager')
		d['log_levle'] = d.pop('log_level')
		found = cl.lint(M, 'manager', d)
		self.assertEqual([x[:2] for x in found], [('WARN', 'ignored-key')])
		self.assertIn('did you mean `log_level`', found[0][3])

	def test_typo_in_permits_block(self):
		d = shipped('manager')
		d['permits']['totl'] = d['permits'].pop('total')
		self.assertEqual(codes('manager', d), ['ignored-key'])

	def test_typo_in_required_key_is_missing_error(self):
		d = shipped('web')
		d['webdriver_hots'] = d.pop('webdriver_host')
		self.assertEqual(codes('web', d), ['ignored-key', 'missing-key'])

	def test_deny_unknown_struct_is_error(self):
		d = shipped('genvm')
		d['fees']['event']['delta_exp'] = d['fees']['event'].pop('delta_expr')
		self.assertEqual(codes('genvm', d), ['missing-key', 'unknown-key'])

	def test_unknown_key_in_deny_struct_alone(self):
		d = shipped('genvm')
		d['fees']['event']['extra'] = 'x'
		found = cl.lint(M, 'genvm', d)
		self.assertEqual([x[:2] for x in found], [('ERROR', 'unknown-key')])

	def test_bad_provider_and_log_level(self):
		d = shipped('llm')
		first = next(iter(d['backends']))
		d['backends'][first]['provider'] = 'simulator'
		self.assertEqual(codes('llm', d), ['bad-value'])
		d = shipped('manager')
		d['log_level'] = 'off'
		self.assertEqual(codes('manager', d), ['bad-value'])
		d['log_level'] = 'warn'   # accepted by the loader, absent from the schema enum
		self.assertEqual(codes('manager', d), [])

	def test_model_names_with_dots_are_map_keys(self):
		d = shipped('llm')
		first = next(iter(d['backends']))
		d['backends'][first]['models']['vendor/model-1.5.flash'] = {'supports_json': True}
		self.assertEqual(codes('llm', d), [])

	def test_cli_json_and_exit_codes(self):
		d = shipped('manager')
		d['permit'] = d.pop('permits')
		fd, p = tempfile.mkstemp(suffix='.json')
		with os.fdopen(fd, 'w') as f:
			json.dump(d, f)
		self.addCleanup(os.unlink, p)
		buf = io.StringIO()
		with contextlib.redirect_stdout(buf):
			code = cl.main([p, '--section', 'manager', '--json'])
		self.assertEqual(code, 1)
		self.assertIn('did you mean `permits`', buf.getvalue())


if __name__ == '__main__':
	unittest.main()
