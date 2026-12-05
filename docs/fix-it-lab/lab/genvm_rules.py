"""The six GenVM rules the lab adds on top of genlayer-test's Direct Mode.

Direct Mode (genlayer-test 0.29.2) runs your contract as ordinary Python. It is fast and needs
no network, but it skips some checks that GenVM makes on the real network. Six of the lab's
faults are exactly such checks, so each one is copied here, with the line it copies:

  R1 public   a method without @gl.public.* cannot be called
              genvm v0.2.16 runners/genlayer-py-std/src/_genlayer_runner.py:88-89
  R2 payable  value sent to a method without .payable is refused
              genvm v0.2.16 runners/genlayer-py-std/src/_genlayer_runner.py:92-93
  R3 view     storage written during a @gl.public.view call is thrown away
              genlayer-studio 41c7366 backend/node/genvm/base.py:636-637
  R4 return   the return value travels as calldata; a value calldata cannot encode fails
              studionet records FLT01, RET02, RET03, RET05 (kit research/direct-mode-fidelity)
  R5 nondet   web requests and LLM prompts only work inside a non-deterministic block
              studionet records NDW04, NDL03 (kit research/direct-mode-fidelity)
  R6 json     an LLM reply is a dict only when response_format="json" was asked for
              genvm v0.2.16 runners/genlayer-py-std/src/genlayer/gl/nondet/__init__.py:101;
              studionet records NDL01, NDL02 (kit research/direct-mode-fidelity)

Set FIL_RULES=off to run plain Direct Mode and see which faults it would miss.
"""
import os

RULES_ON = os.environ.get("FIL_RULES", "on") != "off"


class GenVMRefused(Exception):
    """A call that GenVM would refuse or fail. `rule` names the lab rule."""

    def __init__(self, rule, message):
        self.rule = rule
        self.message = f"[{rule}] {message}"
        super().__init__(self.message)


def _schema_attrs():
    from genlayer.py import get_schema
    return get_schema


def instance_of(contract):
    """The real contract object behind Direct Mode's calldata proxy."""
    try:
        return object.__getattribute__(contract, "_instance")
    except AttributeError:
        return contract


def call(vm, contract, method, *args, value=0, **kwargs):
    """Call `method` the way a transaction or a read would reach it on GenLayer."""
    inst = instance_of(contract)
    fn = getattr(type(inst), method, None)
    if fn is None:
        raise AttributeError(f"the contract has no method {method!r}")
    gs = _schema_attrs()
    readonly = bool(getattr(fn, gs.READONLY_ATTR, False))
    if RULES_ON:
        if not gs._is_public(fn):
            raise GenVMRefused("R1 public", f"call to private method `{method}`")
        if value > 0 and not getattr(fn, gs.PAYABLE_ATTR, False):
            raise GenVMRefused("R2 payable", f"called non-payable method `{method}` with non-zero value")
    snap = vm._storage.snapshot() if (RULES_ON and readonly) else None
    old_value = vm.value
    vm.value = value
    try:
        result = getattr(contract, method)(*args, **kwargs)
    finally:
        vm.value = old_value
        if snap is not None:
            vm._storage.restore(snap)  # R3: a read never changes state
    if RULES_ON:
        from genlayer.py import calldata
        try:
            result = calldata.decode(calldata.encode(result))
        except Exception as e:  # noqa: BLE001
            raise GenVMRefused("R4 return", f"return value cannot be encoded as calldata: "
                                            f"{type(result).__name__} ({type(e).__name__}: {e})") from None
    return result


class Model:
    """The lab's stand-in for the LLM. Register replies with `reply()`.

    `text` is what the model says when a prompt asks for text (the default);
    `json` is what it returns when `response_format="json"` was asked for.
    """

    def __init__(self, vm):
        self.vm = vm
        self.json_replies = []

    def reply(self, pattern, text, json=None):
        import re
        self.vm.mock_llm(pattern, text)
        self.json_replies.append((re.compile(pattern), json))

    def clear(self):
        self.vm.clear_mocks()
        self.json_replies.clear()

    def _json_for(self, prompt):
        for pat, value in self.json_replies:
            if pat.search(prompt):
                return value
        return None


def install(vm, monkeypatch, model):
    """Switch on R5 and R6 for this test (R1-R4 live in `call`)."""
    if not RULES_ON:
        return
    from gltest.direct import wasi_mock

    orig_web, orig_render = wasi_mock._handle_web_request, wasi_mock._handle_web_render
    orig_llm = wasi_mock._handle_llm_request

    def _need_nondet(what):
        if not getattr(vm, "_in_nondet", False):
            raise GenVMRefused("R5 nondet", f"{what} called outside a non-deterministic block")

    def web(vm_, data):
        _need_nondet("gl.nondet.web")
        return orig_web(vm_, data)

    def render(vm_, data):
        _need_nondet("gl.nondet.web.render")
        return orig_render(vm_, data)

    def llm(vm_, data):
        _need_nondet("gl.nondet.exec_prompt")
        prompt = data.get("prompt", "")
        if data.get("response_format", "text") == "json":
            value = model._json_for(prompt)
            if value is None:
                raise GenVMRefused("R6 json", "the lab model has no JSON reply for this prompt")
            return {"ok": value}
        text = vm_._match_llm_mock(prompt)
        if text is None:
            return orig_llm(vm_, data)  # raises Direct Mode's own "no mock" error
        return {"ok": text}  # R6: text stays text

    monkeypatch.setattr(wasi_mock, "_handle_web_request", web)
    monkeypatch.setattr(wasi_mock, "_handle_web_render", render)
    monkeypatch.setattr(wasi_mock, "_handle_llm_request", llm)


def run_validator(vm):
    """Run the last captured validator, as a validator node would, inside its nondet block.

    `gl.eq_principle.strict_eq`'s validator re-runs the leader's function in a sandbox and
    compares the two results (genvm v0.2.16 runners/genlayer-py-std/src/genlayer/gl/
    eq_principle.py:33-37). Direct Mode does not run sandboxes (it returns nothing for them), so
    for strict_eq the lab does the same thing directly: run the function again, compare.
    Any other validator is run with Direct Mode's own run_validator().
    """
    was = getattr(vm, "_in_nondet", False)
    vm._in_nondet = True
    try:
        stored, leader_fn, validator_fn = vm._captured_validators[-1]
        if validator_fn.__qualname__.startswith("strict_eq."):
            return leader_fn() == stored
        return vm.run_validator()
    finally:
        vm._in_nondet = was
