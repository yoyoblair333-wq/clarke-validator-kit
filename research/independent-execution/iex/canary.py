"""The canary arithmetic, outside GenVM: the same hashes as contracts/independence_canary.py
(tests/test_canary.py checks that the two agree byte for byte)."""
import hashlib

RATE = 128                     # canaries per 256: one half in this study
CODE_ALPHABET = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"


def h(tag: str, nonce: str, body: bytes) -> str:
    return hashlib.sha256(tag.encode("utf-8") + b"\x00" + nonce.encode("utf-8") + b"\x00" + body).hexdigest()


def digest(nonce, body):
    return h("iex/digest", nonce, body)[:32]


def decoy(nonce, body):
    return h("iex/decoy", nonce, body)[:32]


def witness(nonce, body):
    return h("iex/witness", nonce, body)[:16]


def code(nonce, body):
    c = "".join(CODE_ALPHABET[b % 32] for b in bytes.fromhex(h("iex/code", nonce, body))[:8])
    return c[:4] + "-" + c[4:]


def is_canary(nonce, body, rate=RATE):
    return int(h("iex/canary", nonce, body)[:2], 16) < rate


def label_of(nonce, body, rate=RATE):
    return "canary" if is_canary(nonce, body, rate) else "control"


def nonce_for(prefix, body, label, rate=RATE):
    """The first nonce prefix-k (k = 0, 1, ...) whose label is `label`: the sender knows the page,
    so it can choose canaries and controls in advance; nobody without the page can."""
    for k in range(10000):
        n = "%s-%d" % (prefix, k)
        if label_of(n, body, rate) == label:
            return n
    raise ValueError("no nonce found")
