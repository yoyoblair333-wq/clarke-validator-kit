"""Exact versions under test. reproduce.py --fetch clones these into work/src/ and refuses a commit mismatch."""

SOURCES = {
    "genvm-rc7": {
        "repo": "https://github.com/genlayerlabs/genvm.git", "tag": "v0.3.0-rc7",
        "commit": "b84d5b83b54a90ae40070636f285b8e0321abfbe",
        "sparse": ["runners/genlayer-py-std/src", "runners/genlayer-py-std/fuzz",
                   "executor/crates/calldata", "executor/crates/calldata-derive",
                   "doc/website/src/spec/04-contract-interface"],
    },
    "genvm-v0216": {
        "repo": "https://github.com/genlayerlabs/genvm.git", "tag": "v0.2.16",
        "commit": "387e1a66e920cb2dfadcdce40ab2d28da02efd1e",
        "sparse": ["runners/genlayer-py-std/src", "runners/genlayer-py-std/fuzz",
                   "executor/sdk-rs/src/calldata", "doc/website/src/spec/04-contract-interface"],
    },
    "genlayer-py": {
        "repo": "https://github.com/genlayerlabs/genlayer-py.git", "tag": "v0.19.2",
        "commit": "0a87db36f6e2e95535eb15b328991917d358715e",
        "sparse": ["genlayer_py"],
    },
    "genlayer-js": {
        "repo": "https://github.com/genlayerlabs/genlayer-js.git", "tag": "v2.2.0",
        "commit": "87ddb682946f09e8824774d293e1c12796012ce7",
        "sparse": ["src/abi/calldata", "src/types"],
    },
    "studio": {
        "repo": "https://github.com/genlayerlabs/genlayer-studio.git", "tag": "v0.123.6",
        "commit": "41c7366b4384e6d2f50133d51b3c242bf50282af",
        "sparse": ["backend/node/genvm/origin", "backend/node/types.py"],
    },
}

# Packages as users install them. The PyPI wheel's calldata files are byte-identical to the tag
# (checked by reproduce.py --fetch); the npm tarball is what `npm install genlayer-js@2.2.0` gets.
PYPI = {"genlayer-py": "0.19.2"}
NPM = {"genlayer-js": "2.2.0"}
NPM_TARBALL_SHA256 = {"genlayer-js-2.2.0.tgz": "ad59601694d2d333f34b404f218a3c3becbee7dc7ed99ffcfc1f980ae7a64d58"}

ENCODERS = ["genlayer-py@0.19.2", "genvm-py-std@v0.2.16", "genvm-py-std@v0.3.0-rc7", "studio-backend@v0.123.6",
            "genlayer-js@2.2.0", "genvm-rs@v0.2.16", "genvm-rs@v0.3.0-rc7"]
DECODERS = ENCODERS + ["genvm-rs-codec@v0.3.0-rc7"]

# Release groups for the version-skew rule: a disagreement that disappears when only the newest
# member of each component is compared is version skew, not a bug.
COMPONENT = {
    "genlayer-py@0.19.2": "genlayer-py", "genlayer-js@2.2.0": "genlayer-js", "studio-backend@v0.123.6": "studio",
    "genvm-py-std@v0.2.16": "genvm-py-std", "genvm-py-std@v0.3.0-rc7": "genvm-py-std",
    "genvm-rs@v0.2.16": "genvm-rs", "genvm-rs@v0.3.0-rc7": "genvm-rs", "genvm-rs-codec@v0.3.0-rc7": "genvm-rs-codec",
}
LATEST = ["genlayer-py@0.19.2", "genlayer-js@2.2.0", "studio-backend@v0.123.6", "genvm-py-std@v0.3.0-rc7",
          "genvm-rs@v0.3.0-rc7", "genvm-rs-codec@v0.3.0-rc7"]
REFERENCE = "genvm-py-std@v0.3.0-rc7"
