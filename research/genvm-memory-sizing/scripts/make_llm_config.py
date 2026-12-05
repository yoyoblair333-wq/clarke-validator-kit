"""Write the LLM module config: the release file with its port changed and its
`backends:` section replaced by one local stub backend. Everything else
(prompt templates, timeouts, VM count) is the release's own.

python3 -I make_llm_config.py <release_dir> <out_path>
"""
import sys

STUB = """backends:
  stub:
    enabled: true
    host: http://127.0.0.1:3979
    provider: openai-compatible
    key: stub
    models:
      stub-model:
        supports_json: true
        supports_image: false
"""

rel, out = sys.argv[1], sys.argv[2]
src = open(rel + '/config/genvm-module-llm.yaml').read()
head, rest = src.split('\nbackends:\n', 1)
_, tail = rest.split('\nprompt_templates:', 1)
head = head.replace('bind_address: 127.0.0.1:3031', 'bind_address: 127.0.0.1:3931')
assert 'bind_address: 127.0.0.1:3931' in head
open(out, 'w').write(head + '\n' + STUB + 'prompt_templates:' + tail)
