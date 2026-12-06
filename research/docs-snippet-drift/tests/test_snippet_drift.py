import os
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(os.path.dirname(HERE), 'scripts'))
import snippet_drift as sd  # noqa: E402

SHIPPED = {
	'a.yaml': 'services:\n  web:\n    image: x/web:1.0@sha256:aa\n    ports:\n      - "80:80"\n  db:\n    image: x/db:2\n',
	'config.yaml': 'node:\n  mode: "validator"\n  # id: "node"\n  rpc:\n    port: 9151\n',
}


class Blocks(unittest.TestCase):
	def test_fences_and_candidates(self):
		page = 'x\n```yaml copy\nnode:\n  mode: "validator"\n```\n\n```bash\nls\n```\n\n```\nfoo:\n  bar: 1\n  baz: 2\n```\n'
		bl = sd.blocks(page)
		self.assertEqual([b[0] for b in bl], ['yaml', 'bash', ''])
		self.assertEqual([sd.is_candidate(i, b) for i, _, b in bl], [True, False, True])

	def test_classes(self):
		self.assertEqual(sd.classify('services:\n  web:\n    image: x/web:1.0@sha256:aa\n', SHIPPED)[0], 'exact')
		c, home, share, missing = sd.classify('node:\n  mode: "full"\n  rpc:\n    port: 9151\n', SHIPPED)
		self.assertEqual((c, home, missing), ('drifted', 'config.yaml', ['  mode: "full"']))
		self.assertEqual(sd.classify('rpc:\n    port: 9151\nnode:\n', SHIPPED)[0], 'drifted')  # order
		self.assertEqual(sd.classify('other:\n  thing: 1\n', SHIPPED)[0], 'unrelated')
		self.assertEqual(sd.classify('# only a comment\n\n', SHIPPED)[0], 'unrelated')

	def test_images_and_pins(self):
		ims = sd.images(SHIPPED['a.yaml'])
		self.assertEqual([(i['name'], i['tag'], i['digest']) for i in ims], [('x/web', '1.0', 'sha256:aa'), ('x/db', '2', None)])
		refs = [('f', i) for i in ims] + [('p:3', sd.images('    image: "x/db:3"')[0])]
		self.assertEqual(list(sd.pin_conflicts(refs)), ['x/db'])
		self.assertEqual(sd.images('image: reg.io:5000/x/y')[0]['name'], 'reg.io:5000/x/y')

	def test_config_keys(self):
		self.assertEqual(sd.config_key_issues('node:\n  id: "a"\n  colour: 1\n', SHIPPED['config.yaml']), ['node.colour'])
		self.assertIsNone(sd.config_key_issues('node: [\n', SHIPPED['config.yaml']))

	def test_run(self):
		page = '```yaml\nnode:\n  mode: "full"\n  rpc:\n    port: 9151\n```\n'
		r = sd.run({'p.mdx': page}, SHIPPED)
		self.assertEqual(r['blocks'][0]['class'], 'drifted')
		self.assertEqual(r['blocks'][0]['unknown_keys'], [])


if __name__ == '__main__':
	unittest.main()
