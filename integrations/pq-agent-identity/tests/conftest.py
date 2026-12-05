import os
import sys
import tempfile

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(HERE, "tests"))
# Tests never touch the real key store: a throw-away keys.json and LMS state directory per session.
_TMP = tempfile.mkdtemp(prefix="pqagent-test-")
os.environ["GLKIT_KEYS"] = os.path.join(_TMP, "keys.json")
os.environ["PQAGENT_STATE"] = os.path.join(_TMP, "state")
