"""The contract's own prompt builder, loaded from contracts/tok_amp.py without the GenVM runtime.

There is one source of truth for the prompt text: the contract file. Everything offline (token
counts, the plan's sizes, the tests) calls the same functions the validators ran.
"""
import os
import types

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CONTRACT = os.path.join(HERE, "contracts", "tok_amp.py")


def _module():
    src = open(CONTRACT).read()
    head = src.split("class TokAmp")[0].replace("from genlayer import *", "")
    m = types.ModuleType("tok_amp_helpers")
    m.__dict__["gl"] = types.SimpleNamespace(vm=types.SimpleNamespace(UserError=ValueError))
    exec(compile(head, CONTRACT, "exec"), m.__dict__)
    return m


M = _module()
build_prompt = M.build_prompt
evidence = M.evidence
letter = M.letter
det_letter = M.det_letter
