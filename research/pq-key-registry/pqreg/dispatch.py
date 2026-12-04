# ===================== pqreg.dispatch (MIT) - begin =====================
# One entry point used by the contract: check a post-quantum public key is well formed for its
# scheme, and verify a signature over a registration payload.


def pq_check_pk(scheme: int, pk: bytes) -> str:
    """Return a short parameter label, or raise ValueError if pk is not a valid key encoding."""
    if scheme not in SCHEMES:
        raise ValueError("unknown scheme")
    fam, name = SCHEMES[scheme]
    if fam == "LMS":
        lmstype, otstype, _, _ = lms_parse_pub(pk)
        return LMS_NAMES[lmstype] + "/" + LMOTS_NAMES[otstype]
    if fam == "ML-DSA":
        if len(pk) != mldsa_sizes(name)[0]:
            raise ValueError("ML-DSA public key length")
        return name
    if len(pk) != slh_sizes(name)[0]:
        raise ValueError("SLH-DSA public key length")
    return name


def pq_verify(scheme: int, pk: bytes, payload: bytes, sig: bytes) -> bool:
    if scheme not in SCHEMES:
        return False
    fam, name = SCHEMES[scheme]
    if fam == "LMS":
        return lms_verify(pk, payload, sig)
    if fam == "ML-DSA":
        return mldsa_verify(name, pk, payload, sig, PQREG_CTX)
    return slh_verify(name, pk, payload, sig, PQREG_CTX)


def pq_is_stateful(scheme: int) -> bool:
    return scheme in SCHEMES and SCHEMES[scheme][0] == "LMS"
# ===================== pqreg.dispatch (MIT) - end =====================
