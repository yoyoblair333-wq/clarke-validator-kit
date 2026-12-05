#!/usr/bin/env python3
"""The frozen claims: one per pattern, each with the checks that decide it.

    python3 tests/claims.py        # writes prereg.json (byte-identical on every run)

A check is a small JSON predicate evaluated by tests/judge.py and, independently, by verify.py:
  direct      test outcome in data/direct_results.json ("passed", or "xfailed" for a control)
  forge       Solidity test status in data/solidity_results.json ("Success")
  solc_refuses  the negative Solidity file did not compile
  read_eq     a studionet read returned exactly `value` (int/str/bool/list/dict)
  read_err    a studionet read failed and its error text contains every string in `contains`
  read_type   the Python type genlayer-py returned
  tx          a transaction's leader result: `status` ("return" | "rollback" | "contract_error"),
              optional `payload` (exact), `payload_lacks`, `stderr_contains`
  tx_not      the leader result status is NOT `status`
  receipt_lacks  none of the strings occur anywhere in the saved full receipt
  schema_has / schema_lacks  method names in the contract schema
  poll_final  the last value of a poll step
  field_eq    a field of a read's dict value equals `value`, or equals another step's value
  same / differ  two read steps returned equal / different values
  votes_agree the transaction's validators: at least `min` "agree", no "disagree"
  triggered   the transaction created at least one child transaction
  stamps_agree  the ISO datetime, datetime.now() and time.time() stored by stamp() are one instant
Every check under "criteria" must hold for the claim to enter the guide as stated.
"secondary" checks are predictions that are recorded and judged but do not gate the claim.
"""
import json
import os

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
KECCAK_EMPTY = "c5d2460186f7233c927e7db2dcc703c0e500b653ca82273b7bfad8045d85a470"
SHA3_EMPTY = "a7ffc6f8bf1ed76651c14756a061d662f580ff4de43b49fa82d80a4b80f8434a"
TOPIC_TRANSFER = "15f70fb47a199b3c14a6fc3f86f78ffeb048318c94e6566a0a7c5cb24423d03a"  # keccak256("Transfer(from_,to)")
MSG_FIELDS = ["chain_id", "contract_address", "datetime", "entry_data", "entry_kind", "entry_stage_data",
              "is_init", "origin_address", "sender_address", "stack", "value"]


def d(test, outcome="passed"):
    return {"check": "direct", "test": test, "outcome": outcome}


def f(test):
    return {"check": "forge", "test": test}


CLAIMS = [
    {"id": "C01", "pattern": 1, "title": "State variables",
     "claim": "Fields need a sized integer type (a plain int field is refused when the contract loads), start at zero values, and get no automatic getter: an outside call to a field name is refused.",
     "docs_terms": ["getter", "use `bigint`", "sized integer"],
     "criteria": [d("test_p01_fields_start_at_zero_values"), d("test_p01_plain_int_field_is_refused"),
                  {"check": "read_err", "step": "sb.count_field", "contains": ["private"]},
                  {"check": "read_eq", "step": "sb.get_count", "value": 0},
                  f("test_p01_defaults_and_auto_getter")]},
    {"id": "C02", "pattern": 2, "title": "Reading a mapping",
     "claim": "Reading a key that was never written raises KeyError instead of returning 0; use .get(key, default).",
     "docs_terms": ["KeyError", ".get(", "missing key"],
     "criteria": [d("test_p02_missing_key_raises_keyerror"), d("test_ctl_p02_missing_key_read_as_zero", "xfailed"),
                  {"check": "read_err", "step": "sb.missing_key", "contains": []},
                  {"check": "read_eq", "step": "sb.missing_key_get", "value": 0},
                  f("test_p02_missing_key_reads_zero")]},
    {"id": "C03", "pattern": 3, "title": "Deleting, counting and iterating a mapping",
     "claim": "A TreeMap has a length and can be iterated, in key order rather than insertion order, and deleting a missing key raises KeyError.",
     "docs_terms": ["TreeMap", "iterat", "sorted", "del "],
     "criteria": [d("test_p03_iteration_is_sorted_and_delete_of_missing_key_raises"),
                  d("test_ctl_p03_delete_missing_is_noop", "xfailed"), f("test_p03_delete_missing_key_is_a_no_op")]},
    {"id": "C04", "pattern": 4, "title": "Nested mappings",
     "claim": "Writing map[a][b] fails with KeyError until the inner map for a exists; get_or_insert_default creates it.",
     "docs_terms": ["get_or_insert_default", "nested"],
     "criteria": [d("test_p04_nested_write_needs_inner_map"), f("test_p04_nested_mapping_first_write")]},
    {"id": "C05", "pattern": 5, "title": "Dynamic arrays",
     "claim": "DynArray accepts negative indexes (items[-1] is the last element); pop() returns nothing and raises on an empty array.",
     "docs_terms": ["DynArray", "pop", "[-1]"],
     "criteria": [d("test_p05_negative_index_and_empty_pop"), f("test_p05_pop_on_empty_reverts")]},
    {"id": "C06", "pattern": 6, "title": "Structs",
     "claim": "Reading a stored dataclass gives a reference into storage (like `storage`); appending one copies it; dataclasses.replace makes an in-memory copy (like `memory`).",
     "docs_terms": ["allow_storage", "reference", "copy"],
     "criteria": [d("test_p06_storage_reference_and_explicit_copy"), f("test_p06_storage_reference_and_memory_copy")]},
    {"id": "C07", "pattern": 7, "title": "Returning several values",
     "claim": "A returned tuple reaches the caller as a list; there is no named-struct return, so return a dict.",
     "docs_terms": ["tuple", "return"],
     "criteria": [{"check": "read_type", "step": "sb.tuple", "type": "list"},
                  {"check": "read_eq", "step": "sb.tuple", "value": ["", 0]},
                  d("test_dm_p07_direct_returns_python_tuple")]},
    {"id": "C08", "pattern": 8, "title": "Constants and immutables",
     "claim": "A constant is a class attribute without an annotation; assigning to self.SOMETHING that is not a declared field raises no error, and the value is gone after the transaction.",
     "docs_terms": ["constant", "immutable", "annotation"],
     "criteria": [{"check": "tx", "step": "sb.set_undeclared", "status": "return"},
                  {"check": "read_eq", "step": "sb.max_fee_after", "value": 500},
                  d("test_p08_constant_guard"), d("test_dm_p08_direct_keeps_undeclared_attribute"),
                  f("test_p08_constant_guard")]},
    {"id": "C09", "pattern": 9, "title": "Constructor",
     "claim": "__init__ is the constructor and cannot be called after deployment: the runner refuses any method whose name starts with __.",
     "docs_terms": ["__init__", "constructor"],
     "criteria": [d("test_p09_constructor_args"),
                  {"check": "read_err", "step": "d.init_again", "contains": ["start with __"]}]},
    {"id": "C10", "pattern": 10, "title": "Events",
     "claim": "gl.Event exists and emit() succeeds on studionet, but the event appears nowhere in the transaction's receipt; indexed fields are matched to positional arguments in alphabetical order, not declaration order.",
     "docs_terms": ["gl.Event", "emit_raw_event", "event"],
     "criteria": [{"check": "tx", "step": "v.send", "status": "return"},
                  {"check": "read_eq", "step": "v.sends", "value": 1},
                  {"check": "receipt_lacks", "step": "v.send", "strings": [TOPIC_TRANSFER, "Transfer(from_,to)", "EmitEvent"]},
                  {"check": "field_eq", "step": "v.event_fields", "field": "to", "addr_of": "D"},
                  {"check": "field_eq", "step": "v.event_fields", "field": "from_", "addr_of": "SB"},
                  d("test_p10_indexed_fields_bind_in_sorted_order")]},
    {"id": "C11", "pattern": 11, "title": "msg.sender",
     "claim": "gl.message.sender_address is an Address object; comparing it with a hex string is always False.",
     "docs_terms": ["sender_address", "as_hex", "Address("],
     "criteria": [{"check": "read_eq", "step": "d.is_owner", "value": True},
                  {"check": "read_eq", "step": "d.is_owner_by_string", "value": False},
                  {"check": "read_eq_runner", "step": "d.whoami"},
                  d("test_p11_sender_is_an_address_not_a_string")]},
    {"id": "C12", "pattern": 12, "title": "tx.origin",
     "claim": "In a contract reached by a message, sender_address is the calling contract and origin_address is the account that signed the first transaction.",
     "docs_terms": ["origin_address"],
     "criteria": [{"check": "field_eq", "step": "ce.last_caller", "field": "sender", "addr_of": "CR"},
                  {"check": "field_eq", "step": "ce.last_caller", "field": "origin", "runner": True},
                  f("test_p12_p27_calls_are_synchronous")],
     "secondary": [{"check": "field_eq", "step": "cr.callee_sees", "field": "sender", "addr_of": "CR"}]},
    {"id": "C13", "pattern": 13, "title": "Modifiers",
     "claim": "There are no modifiers; a decorator works if it uses functools.wraps, and without it the method silently becomes private (missing from the schema, refused when called).",
     "docs_terms": ["functools.wraps", "decorator", "modifier"],
     "criteria": [{"check": "schema_has", "step": "d.schema", "method": "set_fee"},
                  {"check": "schema_lacks", "step": "d.schema", "method": "set_fee_broken"},
                  {"check": "read_err", "step": "d.set_fee_broken", "contains": ["private"]},
                  d("test_p13_owner_check_uses_usererror"), d("test_dm_p13_direct_calls_unmarked_method")]},
    {"id": "C14", "pattern": 14, "title": "require and revert messages",
     "claim": "raise gl.vm.UserError(msg) is require(cond, msg): the message is the transaction's result. A failed assert (or any other exception) reports only exit_code 1.",
     "docs_terms": ["UserError", "exit_code", "assert"],
     "criteria": [{"check": "tx", "step": "e.withdraw", "status": "rollback", "payload": "insufficient balance"},
                  {"check": "tx", "step": "e.withdraw_assert", "status": "contract_error", "payload": "exit_code 1",
                   "payload_lacks": "insufficient"},
                  d("test_p14_usererror_message"), d("test_dm_p14_direct_shows_assert_text"),
                  f("test_p14_require_message_reaches_caller")]},
    {"id": "C15", "pattern": 15, "title": "Revert discards every write",
     "claim": "An uncaught error discards every write of the transaction, as a revert does; a Direct Mode test keeps them.",
     "docs_terms": ["rolled back", "rollback", "discard"],
     "criteria": [{"check": "tx", "step": "e.revert", "status": "rollback", "payload": "rolled back"},
                  {"check": "read_eq", "step": "e.state1", "value": "100|"},
                  d("test_dm_p15_direct_keeps_writes_of_failed_call"), f("test_p15_revert_discards_writes")]},
    {"id": "C16", "pattern": 16, "title": "try/catch",
     "claim": "Catching an exception inside the contract does not undo the writes made before it was raised; Solidity's try/catch undoes the failed call's writes.",
     "docs_terms": ["try:", "except", "partial"],
     "criteria": [{"check": "tx", "step": "e.catch", "status": "return"},
                  {"check": "read_eq", "step": "e.state2", "value": "1|caught"},
                  d("test_p16_caught_error_keeps_earlier_writes"), f("test_p16_try_catch_undoes_the_callee_writes")]},
    {"id": "C17", "pattern": 17, "title": "view and write",
     "claim": "A @gl.public.view that assigns to storage is accepted and its read returns the new value, but nothing is saved; Solidity refuses to compile it.",
     "docs_terms": ["view", "read-only", "readonly"],
     "criteria": [{"check": "read_eq", "step": "d.touch1", "value": 1},
                  {"check": "read_eq", "step": "d.touches", "value": 0},
                  {"check": "read_eq", "step": "d.touch2", "value": 1},
                  {"check": "solc_refuses"}, d("test_dm_p17_direct_keeps_write_in_view")]},
    {"id": "C18", "pattern": 18, "title": "internal and private functions",
     "claim": "A method without a @gl.public decorator is internal: an outside call is refused. @gl.private does nothing.",
     "docs_terms": ["private", "gl.private"],
     "criteria": [{"check": "read_err", "step": "d.fee_for", "contains": ["private"]},
                  {"check": "read_eq", "step": "d.quote", "value": 9970},
                  d("test_p18_internal_helper"), d("test_dm_p18_direct_calls_internal_helper")]},
    {"id": "C19", "pattern": 19, "title": "payable and msg.value",
     "claim": "@gl.public.write.payable and gl.message.value replace payable and msg.value; value sent to a method without .payable is refused.",
     "docs_terms": ["payable", "message.value"],
     "criteria": [{"check": "tx", "step": "d.deposit", "status": "return"},
                  {"check": "read_eq", "step": "d.balance_after_deposit", "value": 1000},
                  {"check": "tx", "step": "d.register_with_value", "status": "contract_error", "stderr_contains": "non-payable"},
                  d("test_dm_p19_direct_accepts_value_on_non_payable"), f("test_p19_value_to_non_payable_reverts")]},
    {"id": "C20", "pattern": 20, "title": "Sending native tokens",
     "claim": "emit_transfer queues a message: inside the transaction self.balance has not changed, and the balance drops only after the transaction is finalized.",
     "docs_terms": ["emit_transfer", "balance"],
     "criteria": [{"check": "tx", "step": "d.withdraw", "status": "return"},
                  {"check": "read_eq", "step": "d.seen_after_send", "value": 1000},
                  {"check": "poll_final", "step": "d.balance_after_finalized", "value": 600},
                  {"check": "triggered", "step": "d.withdraw"}]},
    {"id": "C21", "pattern": 21, "title": "Integer overflow",
     "claim": "u256 values are plain Python ints in memory: arithmetic never wraps or reverts, the range is checked only when a value is stored, and arguments typed u8 or u256 are not range-checked at all.",
     "docs_terms": ["overflow", "OverflowError", "range"],
     "criteria": [{"check": "read_eq", "step": "n.add_in_memory", "value": 2 ** 256},
                  {"check": "read_eq", "step": "n.echo_u8_300", "value": 300},
                  {"check": "read_eq", "step": "n.echo_u8_minus5", "value": -5},
                  d("test_p21_overflow_unchecked_in_memory_checked_on_store"), d("test_p21_arguments_not_range_checked"),
                  f("test_p21_checked_overflow_wrapping_and_abi_range")]},
    {"id": "C22", "pattern": 22, "title": "Integer division",
     "claim": "Python's // and % round toward minus infinity (-7 // 2 == -4, -7 % 2 == 1) where Solidity rounds toward zero (-3, -1); / gives a float, which a contract cannot return.",
     "docs_terms": ["//", "division", "float"],
     "criteria": [{"check": "read_eq", "step": "n.div_floor", "value": -4},
                  {"check": "read_eq", "step": "n.div_like_solidity", "value": -3},
                  {"check": "read_eq", "step": "n.mod_floor", "value": 1},
                  {"check": "read_err", "step": "n.div_true", "contains": []},
                  d("test_p22_floor_division_and_modulo"), d("test_ctl_p22_floor_division_as_solidity", "xfailed"),
                  d("test_dm_p22_direct_returns_float"), f("test_p22_division_rounds_toward_zero")]},
    {"id": "C23", "pattern": 23, "title": "keccak256",
     "claim": "Keccak256 from genlayer matches Solidity's keccak256; hashlib.sha3_256 is the NIST variant and gives a different hash.",
     "docs_terms": ["Keccak256", "keccak", "sha3"],
     "criteria": [{"check": "read_eq", "step": "n.hashes", "value": {"keccak256": KECCAK_EMPTY, "sha3_256": SHA3_EMPTY}},
                  d("test_p23_keccak_is_not_sha3"), d("test_ctl_p23_sha3_as_keccak", "xfailed"),
                  f("test_p23_keccak_of_empty_string")]},
    {"id": "C24", "pattern": 24, "title": "block.timestamp and block.number",
     "claim": "The transaction datetime replaces block.timestamp (datetime.now(), time.time() and gl.message_raw['datetime'] agree); there is no block number.",
     "docs_terms": ["block number", "timestamp", "datetime"],
     "criteria": [{"check": "tx", "step": "v.stamp", "status": "return"},
                  {"check": "stamps_agree", "step": "v.stamps"},
                  {"check": "read_eq", "step": "v.message_fields", "value": MSG_FIELDS},
                  d("test_dm_p24_warp_does_not_move_time_time")]},
    {"id": "C25", "pattern": 25, "title": "Randomness",
     "claim": "Python's random module returns the same numbers on every call; seed it from transaction data to vary it.",
     "docs_terms": ["random", "seed"],
     "criteria": [{"check": "same", "a": "v.roll1", "b": "v.roll2"},
                  {"check": "differ", "a": "v.roll_seeded_a", "b": "v.roll_seeded_b"},
                  d("test_dm_p25_direct_random_advances")],
     "secondary": [{"check": "field_eq", "step": "v.stamps", "field": "roll_in_tx", "step_value": "v.roll1"}]},
    {"id": "C26", "pattern": 26, "title": "Calling another contract's view",
     "claim": "A view call to another contract runs immediately and returns its value, like an external view call.",
     "docs_terms": ["view()", "get_contract_at", "contract_interface"],
     "criteria": [{"check": "read_eq", "step": "cr.callee_hits0", "value": 0},
                  {"check": "read_eq", "step": "cr.callee_hits1", "value": 1}]},
    {"id": "C27", "pattern": 27, "title": "Calling another contract's write method",
     "claim": "emit() queues a message and returns None at once: the callee runs later as its own transaction, the caller cannot see its effect or its return value, and a callee failure does not revert the caller. Reentrancy into the caller during the call cannot happen.",
     "docs_terms": ["emit()", "asynchronous", "reentran"],
     "criteria": [{"check": "tx", "step": "cr.poke_ok", "status": "return"},
                  {"check": "field_eq", "step": "cr.log1", "field": "log", "value": "before=0 after=0 returned=None"},
                  {"check": "poll_final", "step": "ce.hits_after_ok", "value": 1},
                  {"check": "tx", "step": "cr.poke_fail", "status": "return"},
                  {"check": "field_eq", "step": "cr.log2", "field": "log", "value": "before=1 after=1 returned=None"},
                  {"check": "poll_final", "step": "ce.hits_after_fail", "value": 1},
                  {"check": "triggered", "step": "cr.poke_fail"},
                  f("test_p12_p27_calls_are_synchronous")]},
    {"id": "C28", "pattern": 28, "title": "Upgrades",
     "claim": "No proxy is needed: an upgrader replaces the code in place, the address and storage stay, and a non-upgrader's attempt fails. The storage layout rule still applies.",
     "docs_terms": ["upgraders", "lock_default"],
     "criteria": [{"check": "read_eq", "step": "u.version0", "value": "v1"},
                  {"check": "tx", "step": "u.upgrade", "status": "return"},
                  {"check": "read_eq", "step": "u.version1", "value": "v2"},
                  {"check": "read_eq", "step": "u.note1", "value": "hello"},
                  {"check": "read_eq", "step": "u.edits1", "value": 0},
                  {"check": "tx_not", "step": "u.outsider_upgrade", "status": "return"},
                  {"check": "read_eq", "step": "u.version2", "value": "v2"},
                  f("test_p28_proxy_keeps_storage_across_upgrade")]},
    {"id": "C29", "pattern": 29, "title": "Oracles and web data",
     "claim": "A contract fetches web data itself inside a non-deterministic block; each validator repeats the fetch and the result is accepted only if they agree under the chosen rule.",
     "docs_terms": ["web.get", "strict_eq"],
     "criteria": [{"check": "tx", "step": "o.refresh", "status": "return"},
                  {"check": "votes_agree", "step": "o.refresh", "min": 2},
                  {"check": "field_eq", "step": "o.state", "field": "first_line", "value": "Business Source License 1.1"},
                  d("test_p29_web_fetch_in_strict_eq")]},
    {"id": "C30", "pattern": 30, "title": "LLM calls",
     "claim": "exec_prompt calls a language model from the contract; validators run their own model and must agree, here on an integer parsed from the reply. exec_prompt returns str, while a Direct Mode mock of a number-like reply returns int.",
     "docs_terms": ["exec_prompt"],
     "criteria": [{"check": "tx", "step": "o.ask", "status": "return"},
                  {"check": "votes_agree", "step": "o.ask", "min": 2},
                  {"check": "field_eq", "step": "o.state", "field": "answer", "value": 42},
                  d("test_p30_llm_answer_parsed"), d("test_dm_p30_direct_mock_json_like_reply_becomes_int")]},
]

PREREG = {
    "item": "solidity-to-genlayer: 30 patterns, Solidity and GenLayer side by side",
    "pins": {
        "runner": "py-genlayer:1jb45aa8ynh2a9c9xn3b7qqh8sm5q93hwfp7jqmwsfhh8jpz09h6",
        "std": "py-lib-genlayer-std:11rhn002yfajawsz7fai6mykznbxkxs6l91iskj5cm82c92qhy3v",
        "genvm": "387e1a66e920cb2dfadcdce40ab2d28da02efd1e (tag v0.2.16)",
        "genlayer-docs": "a171ba9e26f3210f72cc38c4e4e29db06c4fd519",
        "genlayer-studio": "41c7366b4384e6d2f50133d51b3c242bf50282af (tag v0.123.6)",
        "genlayer-testing-suite": "genlayer-test 0.29.2 (PyPI)",
        "genlayer-py": "0.19.2 (PyPI)",
        "solc": "0.8.28+commit.7893614a",
    },
    "budget": {"studionet_transactions_max": 25, "request_gap_s": 1.2},
    "hypothesis": {
        "H1": "At least 5 of the 30 claims are confirmed, describe behaviour a Solidity developer would not expect, and are not stated in genlayer-docs a171ba9.",
        "rule": "A claim counts for H1 when every criterion holds AND its docs check (data/docs_check.json) finds no docs line stating the behaviour. The docs check searches pages/ for the claim's docs_terms; each hit is read and classed 'states it' or 'does not'.",
    },
    "deviation_rule": "If a criterion fails, the guide states the observed behaviour instead, marks the claim 'prediction failed' in results/claims.json, and the claim does not count for H1.",
    "claims": CLAIMS,
}

if __name__ == "__main__":
    with open(os.path.join(ROOT, "prereg.json"), "w") as fh:
        json.dump(PREREG, fh, indent=1, sort_keys=True)
        fh.write("\n")
    print(len(CLAIMS), "claims")
