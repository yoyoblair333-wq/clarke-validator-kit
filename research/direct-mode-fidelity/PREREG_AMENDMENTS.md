# Amendments to the pre-registration

## Amendment 1 (5 Dec 2026, after the first studionet attempt, before any comparison)

**What happened.** The first studionet attempt deployed 14 case contracts and every
deployment was rejected with `invalid_contract runner malformed`
(`data/studionet_attempt1_header_rejected.jsonl`). No case call was made and no Direct
Mode case had been run.

**Cause.** `cases/build.py` wrote a second comment line directly under the
`# { "Depends": ... }` header. GenVM reads the leading comment block as the runner
header, so the extra line made the header malformed. Two pilot deployments confirmed it
(not cases): header + second comment line → `0x12cd2899…19eb` rejected;
header + docstring → `0x9fe7fbc8…81b2f` accepted.

**Change.** The description line moved into a module docstring. No case logic,
prediction or rule changed. `prereg.json` changes only in the contract hashes.

* prereg.json before: `eb6f2cb376325f1ae397e33862507ca6c2defb1ec7bcc542e70afc1b14262187`
* prereg.json after: `212a17894dd8e3f032dd19449fef0a06d6dedbc3839d0e34518c7ee264cd0b1b`

The studionet runner also now reuses one fee estimate per run, polls every 12 s and backs
off on studionet's shared-IP rate limit (`-32029 Rate limit exceeded: 500 requests per
hour`, hit during the first attempt). This changes request volume only.

**Incidental observation (not a pre-registered case).** genlayer-test's Direct Mode reads
the runner header with a regular expression over the first 2000 characters
(`gltest/direct/sdk_loader.py`, `parse_contract_header`), so the same malformed header
loads without complaint in Direct Mode. It is reported separately in the README as an
incidental divergence and has its own reproducer.

## Amendment 2 (5 Dec 2026, during the main studionet run)

**What happened.** For two results that contain `bytes` (CTL08, CALL02), studionet's
receipt gave the leader result as base64 of the raw result (`ABsA/xA=`, `ABUEAw==`)
instead of the `{status, payload: {readable}}` object seen in the pilot. The comparison
script stopped on the first one.

**Change.** `harness/normlib.py` gained a decoder for this raw form: 1 result-code byte
(0 return, 1 user error, 2 VM error), then calldata decoded with genlayer-py-std's
`calldata.decode` rules into the same normal form. The readable parser, the normal form
and every comparison rule are unchanged. `verify.py` decodes the raw form with its own,
separate implementation.

* `harness/normlib.py` before: `327f6be8e4f68bee82e5124b46a92b8df35b24786b189051eb300c6b2fd8d872`
* `harness/normlib.py` after: `e3d3bf571c8757ee500043013b4919dba0ae42277f641b6d996074d2271b804c`
