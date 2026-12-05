"""Route DM: the Direct Mode Quick Start (genlayer-test 0.30.2 docs/direct-runner.md), pointed at the guide's .wasm.

    RCE2E_WASM=/tmp/x/G.wasm (run from a folder with no artifacts/ subfolder) /tmp/rce2e/venv-gltest/bin/python -m pytest scripts/dm -q -p no:cacheprovider
"""
import os


def test_deploy_and_greet(direct_vm, direct_deploy):
    contract = direct_deploy(os.environ["RCE2E_WASM"])
    assert contract.greet("Ada") == "Hello, Ada!"
