"""pqreg: post-quantum key registry primitives for GenLayer validators (research prototype).

Modules marked "vendored" are copied verbatim into contracts/pq_key_registry.py by build.py:
lms (verify part), mldsa, slhdsa, secp, payload, dispatch. The rest (state, keys, signing in
lms) runs only on the validator side.
"""
from .lms import (LMS_NAMES, LMOTS_NAMES, LMS_TYPES, LMOTS_TYPES, lms_parse_pub, lms_sig_index,  # noqa: F401
                  lms_verify, lms_sig_len, lms_pub_len, lmots_params)
from .mldsa import mldsa_verify, mldsa_verify_internal, mldsa_sizes  # noqa: F401
from .slhdsa import slh_verify, slh_verify_internal, slh_sizes  # noqa: F401
from .secp import keccak256, ecrecover_address, eth_personal_digest  # noqa: F401
from .payload import (PQREG_MAGIC, PQREG_CTX, ACT_REGISTER, ACT_ROTATE, ACT_REVOKE, SCHEMES,  # noqa: F401
                      SCHEME_IDS, ACTION_NAMES, key_id, encode_payload, payload_digest)
from . import dispatch as _dispatch

# dispatch.py is written to run inside the flat contract namespace; give it the names it uses.
for _n in ("SCHEMES", "lms_parse_pub", "LMS_NAMES", "LMOTS_NAMES", "mldsa_sizes", "slh_sizes",
           "lms_verify", "mldsa_verify", "slh_verify", "PQREG_CTX"):
    setattr(_dispatch, _n, globals()[_n])
from .dispatch import pq_check_pk, pq_verify, pq_is_stateful  # noqa: E402,F401
