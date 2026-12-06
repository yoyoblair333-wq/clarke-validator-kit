"""Tests for scripts/runner_pins.py. Standard library only:  python3 -I -m unittest discover -s tests"""
import contextlib
import hashlib
import io
import os
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(os.path.dirname(HERE), 'scripts'))
import runner_pins as rp  # noqa: E402

# GVM32 vectors copied from genvm-manager v0.6.0-rc17, submodule executors/v0.4.x (441e5745),
# executor/crates/sdk-rs/tests/gvm32.rs lines 8-29.
GVM32_VECTORS = [
	('ab335240fd942ab8191c5e628cd4ff3903c577bda961fb75df08e0303a00527b',
	 'ncsn4g7xjgnbg68wbsh8sn7z741waxxxn5gzpxez13g30eg0a9xg'),
	('47b2d8f260c2d48116044bc43fe3de0f', '8ysdhwk0rba825g49f23zryy1w'),
	('1f74d74729abdc08f4f84e8f7f8c808c8ed92ee5', '3xtdehs9nfe0hx7r9t7qz340hj7djbq5'),
	('a315ab26a0c4829321730c44a26f4497f7da0631402669caa4e24bdcd9db7c87',
	 'mcatp9n0rj1968bk1h2a4vt4jzvxm1hh80k6kjn4w95xspevfj3g'),
	('99a2da84cec54d17325bcee0a079669c1b15eb7ead32246514b75b97862f1e00',
	 'k6hdn16ern6hecjvsvga0yb6kgdhbtvynms28s8mpxdsf1hf3r00'),
]

V02 = 'py-genlayer:1jb45aa8ynh2a9c9xn3b7qqh8sm5q93hwfp7jqmwsfhh8jpz09h6'
V03_GONE = 'py-genlayer:babwp9t37jw9g4j2bccgn14g6x7x9s1f7dsmh7emvz735pz4zxa0'
V04 = 'py-genlayer:kzybg95x1gn21dw72m7hyg0maaap04n4nx55j9yt6fkdqxtz6bz0'


def run(argv):
	buf = io.StringIO()
	with contextlib.redirect_stdout(buf):
		code = rp.main(argv)
	return code, buf.getvalue()


class Encodings(unittest.TestCase):
	def test_gvm32_labs_vectors(self):
		for hexs, enc in GVM32_VECTORS:
			self.assertEqual(rp.gvm32(bytes.fromhex(hexs)), enc)
			self.assertEqual(rp.gvm32_decode(enc), bytes.fromhex(hexs))

	def test_gvm32_lenient_decode_rules(self):
		# same rules as gvm32.rs decode_char: case-insensitive, o->0, i/l->1, '-' skipped
		self.assertEqual(rp.gvm32_decode('OoIiLl'), rp.gvm32_decode('001111'))
		self.assertEqual(rp.gvm32_decode('8YSD-HWK0-RBA8-25G4-9F23-ZRYY-1W'),
		                 bytes.fromhex('47b2d8f260c2d48116044bc43fe3de0f'))
		self.assertIsNone(rp.gvm32_decode('u'))
		self.assertIsNone(rp.gvm32_decode('abc'))  # non-zero padding

	def test_nix32_length_and_alphabet(self):
		s = rp.nix32(hashlib.sha256(b'x').digest())
		self.assertEqual(len(s), 52)
		self.assertTrue(set(s) <= set(rp.NIX32))

	def test_encodings_differ(self):
		d = hashlib.sha256(b'y').digest()
		self.assertNotEqual(rp.nix32(d), rp.gvm32(d))


class Pins(unittest.TestCase):
	def test_classify(self):
		self.assertEqual(rp.classify_pin('py-genlayer:test')[0], 'tag')
		self.assertEqual(rp.classify_pin('py-genlayer:latest')[0], 'tag')
		self.assertEqual(rp.classify_pin(V02)[0], 'concrete')
		self.assertEqual(rp.classify_pin('py-genlayer:{runner_hash}')[0], 'placeholder')
		self.assertEqual(rp.classify_pin('py-genlayer')[0], 'malformed')

	def test_archive_id_rule_follows_directory(self):
		self.assertEqual(rp.archive_id('executor/v0.2.17/legacy-runners/softfloat/08/g85.tar'),
		                 ('softfloat', '08g85', 'nix32'))
		self.assertEqual(rp.archive_id('./runners/cpython/5t/nhg.tar'), ('cpython', '5tnhg', 'gvm32'))
		self.assertEqual(rp.archive_id('runners/cpython/3t/4hs.zip'), ('cpython', '3t4hs', 'gvm32'))
		self.assertIsNone(rp.archive_id('bin/genvm-modules'))


class Commands(unittest.TestCase):
	def contract(self, pin):
		fd, p = tempfile.mkstemp(suffix='.py')
		with os.fdopen(fd, 'w') as f:
			f.write(f'# {{ "Depends": "{pin}" }}\nfrom genlayer import *\n')
		self.addCleanup(os.unlink, p)
		return p

	def test_check_shipped(self):
		code, out = run(['check', self.contract(V02), '--release', 'v0.6.0-rc19'])
		self.assertEqual(code, 0, out)
		self.assertIn('ships in v0.6.0-rc19', out)

	def test_check_dropped_runner(self):
		code, out = run(['check', self.contract(V03_GONE), '--release', 'v0.6.0-rc19'])
		self.assertEqual(code, 1)
		self.assertIn('last shipped in v0.6.0-rc17', out)

	def test_check_v04_runner_absent_before_rc12(self):
		code, _ = run(['check', self.contract(V04), '--release', 'v0.6.0-rc11'])
		self.assertEqual(code, 1)
		code, _ = run(['check', self.contract(V04), '--release', 'v0.6.0-rc12'])
		self.assertEqual(code, 0)

	def test_check_tag(self):
		code, out = run(['check', self.contract('py-genlayer:test')])
		self.assertEqual(code, 2)
		self.assertIn('TAG pin', out)

	def test_check_planted_unknown(self):
		fake = 'py-genlayer:' + rp.gvm32(hashlib.sha256(b'not a runner').digest())
		code, out = run(['check', self.contract(fake)])
		self.assertEqual(code, 1)
		self.assertIn('shipped in no known release', out)

	def test_diff_rc17_rc18(self):
		_, out = run(['diff', 'v0.6.0-rc17', 'v0.6.0-rc18'])
		self.assertIn('- executor line v0.3.0', out)
		self.assertIn('- runner ' + V03_GONE, out)

	def test_verify_tree(self):
		with tempfile.TemporaryDirectory() as root:
			blobs = {'legacy': b'legacy runner bytes', 'new': b'new runner bytes'}
			ids = {k: (rp.nix32 if k == 'legacy' else rp.gvm32)(hashlib.sha256(v).digest()) for k, v in blobs.items()}
			paths = {
				'legacy': os.path.join(root, 'executor', 'v0.2.17', 'legacy-runners', 'py-genlayer',
				                       ids['legacy'][:2], ids['legacy'][2:] + '.tar'),
				'new': os.path.join(root, 'runners', 'py-genlayer', ids['new'][:2], ids['new'][2:] + '.zip'),
			}
			for k, p in paths.items():
				os.makedirs(os.path.dirname(p))
				with open(p, 'wb') as f:
					f.write(blobs[k])
			code, out = run(['verify-tree', root])
			self.assertEqual(code, 0, out)
			self.assertIn('2 runner archives checked, 0 mismatched', out)
			with open(paths['new'], 'r+b') as f:  # one flipped byte
				f.write(b'N')
			code, out = run(['verify-tree', root])
			self.assertEqual(code, 1)
			self.assertIn('MISMATCH', out)

	def test_verify_tree_empty_is_failure(self):
		with tempfile.TemporaryDirectory() as root:
			code, _ = run(['verify-tree', root])
			self.assertEqual(code, 1)


if __name__ == '__main__':
	unittest.main()
