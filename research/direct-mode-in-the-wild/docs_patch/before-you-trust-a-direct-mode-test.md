## Before you trust a Direct Mode test

*Proposed addition to genlayer-testing-suite `docs/direct-runner.md`, under "Limitations". Every item is a
measured disagreement between Direct Mode and GenVM (`../direct-mode-fidelity`), and the share is how many of
the 2,717 parseable contracts deployed on studionet contain the pattern (`../direct-mode-in-the-wild`, amended
detectors, hand-label precision in brackets). A passing Direct Mode test does not cover these cases. Run the
test once against a GenLayer network as well, or change the code as suggested.*

**Return values**

1. **Do your public methods return floats, sets, or dicts with non-string keys?** Direct Mode returns them;
   GenVM cannot encode them as calldata and the call fails. Return strings or integers (for example basis
   points). Found in 0.3% of deployed contracts (precision 7/7), almost all as a float inside a returned dict
   (`"confidence": 0.4`, `x / 100`).
2. **Do you compare a returned value with a tuple, or call `TreeMap`/`DynArray` methods on it?** Direct Mode
   hands back the Python object; GenVM callers get a `list` or `dict`. Compare with lists and dicts. 4.8%
   (19/20).

**State after a failure**

3. **Does a test check storage after `expect_revert`?** In Direct Mode the failed call's writes stay; GenVM
   discards all of them. Typical shape: a counter or a "pending" status written at the top of a method that
   later raises. 9.1% of deployed contracts write storage before a later `raise` in the same method; in the
   hand-labelled sample 23/30 of those really can raise after the write (the rest raise only on other branches).
4. **Does a test match an error message with `expect_revert("...")`?** Direct Mode matches any exception's
   text. On GenVM only `gl.vm.UserError` keeps its message; any other exception is reported as `exit_code 1`.
   21.5% of deployed contracts raise a plain `Exception("...")` or `assert ..., "..."` in a public method.

**Mocks**

5. **Do your prompts ask for JSON without `response_format="json"`?** A mocked reply that parses as JSON
   (`'{"a": 1}'`, `"7"`) comes back from Direct Mode as a `dict` or `int`; GenVM always returns `str`. Then
   `.strip()`, `.replace("```json", "")` or `json.loads(...)` behave differently. 30.5% (30/30). Pass
   `response_format="json"`, or use mock replies that do not parse as JSON.
6. **Do you render pages in text mode?** `web.render(url, mode="text")` (the default mode) returns the mock
   body verbatim in Direct Mode, and browser-rendered text on GenVM. 22.0% (30/30). Use mock bodies that look
   like rendered text, not HTML.
7. **Do you read response headers?** Direct Mode's mocked responses have none. 0.6% (10/10).

**Calls**

8. **Does a test call a helper method directly?** Direct Mode lets a test call a method with no
   `@gl.public` decorator (or with `@gl.private`); GenVM refuses. 1.8% (30/30; `gen_getContractSchema` lists
   none of the sampled helpers). Prefix helpers with `_`.
9. **Does a non-payable method read `gl.message.value`?** Direct Mode delivers the value to it; GenVM refuses
   the call before your code runs, so your own "no value" check is never what fails. 1.1% (24/24; the schema
   marks every sampled method `payable: false`).
10. **Does a view method write storage?** Direct Mode keeps the write; GenVM never changes state on a read.
    1 deployed contract.
11. **Is any `gl.nondet.*` call outside a nondet block?** It works in Direct Mode and fails on GenVM.
    genvm-linter's E010 already reports it. 1.8% of deployed contracts (11/11).

**Time, hashing and the host**

12. **Do you use `time.time()`, `datetime.utcnow()` or `date.today()` with `warp()`?** `warp()` moves only
    `datetime.datetime.now()`. 1.1% (10/10).
13. **Does anything depend on `hash()`, `random` or set order?** These change between Direct Mode runs and
    are fixed on GenVM, so a test can pass by luck. 1.3% (16/16).
14. **Deep recursion?** Direct Mode's limit is 100000 (set by a dependency); GenVM fails far earlier. 1.5%
    of deployed contracts have a self-recursive function (10/10).
15. **Do you touch the host?** `open()`, `sys.platform` and threads work in Direct Mode and not on GenVM.
    0.5% (3/3).

**The runner header**

16. **Does your header pin a runner hash?** Studionet's GenVM (v0.2.17) now refuses contracts whose header
    uses `py-genlayer:latest` or `py-genlayer:test` ("runner used in non-debug mode, this is not allowed"),
    whatever Direct Mode does with them. 15.0% of deployed sources use one of those tags.
