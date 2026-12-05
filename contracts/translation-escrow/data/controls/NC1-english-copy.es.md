---
title: Testing an Intelligent Contract in Direct Mode
description: Run contract tests in the test process, mock the web and the model, and check what validators will see.
---

# Testing an Intelligent Contract in Direct Mode

Direct Mode runs your contract inside the test process with the real GenVM Python SDK. Tests in Direct Mode run without Docker and without a running node, so a full suite usually finishes in seconds.

## Install

```bash
python3 -m venv .venv
.venv/bin/pip install genlayer-test==0.29.2 pytest
```

The first run downloads the GenVM release once, about 217 MB, into `~/.cache/gltest-direct/`. Later runs reuse it and start in under 5 seconds.

## Write a test

Every test receives the `direct_vm` fixture. Follow these steps in order:

1. Deploy the contract with `direct_deploy` and keep the returned object.
2. Register a mock for every web request and every prompt with `mock_web` and `mock_llm`.
3. Call the method you want to test, as the leader would.
4. Run `direct_vm.run_validator()` to replay the captured validator and check that it agrees.

```python
def test_agrees(direct_vm, direct_deploy):
    c = direct_deploy("contract.py")
    direct_vm.mock_llm(r"sentiment", '{"label": "positive"}')
    c.classify("Works well.")
    assert direct_vm.run_validator() is True
```

## What Direct Mode does not check

<Callout type="warning">
  Direct Mode does not apply every GenVM rule. Never treat a passing Direct Mode test as proof that a contract is safe to deploy with real funds.
</Callout>

The table lists the three differences that matter most.

| Behaviour | Direct Mode | Network |
|---|---|---|
| A view method that writes | the write is kept | the write is discarded |
| A call to a method without `@gl.public` | allowed | refused |
| Model replies | your mock | a real model on each validator |

## Next steps

Read the [equivalence principle guide](https://docs.genlayer.com/developers/intelligent-contracts/equivalence-principle) before you write a validator. When your tests pass, deploy to studionet and compare one real transaction with your test; allow 2 or 3 minutes for a transaction with 5 validators.
