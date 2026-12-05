#!/usr/bin/env python3
"""Frozen per-block plan (PREREG.md section 4). Writes prereg/cases.json.

    python3 -I scripts/cases.py            # writes prereg/cases.json
    python3 -I scripts/cases.py --check    # exit 1 if prereg/cases.json differs

Each case lists, for one extracted block: how it is completed (fragments only), the constructor
arguments, an ordered list of steps (read = view call, write = transaction), the documented
behaviour each step is checked against (`expect`, with the docs file and line it comes from in
`ref`), the Direct Mode mocks, and the pre-registered prediction.

Argument tokens, substituted at run time:
  "$SENDER"  the sending account's address (checksummed hex string)
  "$HELPER"  the address of the helper contract (helpers/counter_token.py), for B12/B13 only
  "$DEAD"    0x000000000000000000000000000000000000dEaD (an address with no contract)
  {"$bytes_of": "Bxx"}   the UTF-8 bytes of an extracted block (B24 upgrade payload)
  {"$int": "2**256"}     a large integer literal

Expectation predicates (judged by scripts/judge.py, also re-implemented in verify.py):
  {"eq": v} {"contains": s} {"nonempty_str": true} {"max_len": n} {"in": [..]}
  {"is_none": true} {"len": n} {"dict_eq_sender": v} {"success": true} {"error": true}
  {"addr_list_len": n} {"truthy": true}
"""
import json
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
IC = "pages/developers/intelligent-contracts/"
DEAD = "0x000000000000000000000000000000000000dEaD"

EXAMPLE_HTML = ("<!doctype html><html><head><title>Example Domain</title></head><body><div><h1>Example Domain</h1>"
                "<p>This domain is for use in illustrative examples in documents.</p>"
                "<p><a href=\"https://www.iana.org/domains/example\">More information...</a></p></div></body></html>")
GITHUB_HTML = "<html><body><span>octocat</span> Repositories 8 Projects 0 Packages 0</body></html>"


def W(method, args=None, expect=None, ref=None, value=0):
    s = {"op": "write", "method": method, "args": args or [], "expect": expect or {"success": True}, "ref": ref}
    if value:
        s["value"] = value
    return s


def R(method, args=None, expect=None, ref=None):
    return {"op": "read", "method": method, "args": args or [], "expect": expect or {"success": True}, "ref": ref}


# --------------------------------------------------------------------------------------------
# Complete blocks: deployed on studionet as written, plus lint and Direct Mode.
# --------------------------------------------------------------------------------------------
COMPLETE = {
    "B02": dict(ctor=[], web=True, llm=False, steps=[
        R("show_github_profile", expect={"eq": ""}, ref=IC + "examples/fetch-github-profile.mdx:65"),
        W("fetch_github_profile", ["octocat"], ref=IC + "examples/fetch-github-profile.mdx:71"),
        R("show_github_profile", expect={"contains": "octocat"}, ref=IC + "examples/fetch-github-profile.mdx:90")],
        direct_web=[["github\\.com/octocat", GITHUB_HTML]],
        predict="NO_CONSENSUS", why="strict_eq over a whole GitHub HTML page; the page embeds per-request values"),
    "B03": dict(ctor=[], web=True, llm=False, steps=[
        R("show_content", expect={"eq": ""}, ref=IC + "examples/fetch-web-content.mdx:64"),
        W("fetch_web_content", ref=IC + "examples/fetch-web-content.mdx:70"),
        R("show_content", expect={"contains": "Example Domain"}, ref=IC + "examples/fetch-web-content.mdx:87")],
        direct_web=[["example\\.com", EXAMPLE_HTML]], predict="WORKS", why="static page, strict_eq on its bytes"),
    "B05": dict(ctor=[], web=True, llm=False, steps=[
        R("show_github_profiles", expect={"eq": []}, ref=IC + "examples/github-profile-projects.mdx:80"),
        W("store_high_contributors_github_profile", ["octocat"], ref=IC + "examples/github-profile-projects.mdx:86"),
        R("show_github_profiles", expect={"eq": []}, ref=IC + "examples/github-profile-projects.mdx:106")],
        direct_web=[["github\\.com/octocat", GITHUB_HTML]],
        predict="WORKS", why="the regex result (an int) is stable; octocat has fewer than 25 repositories"),
    "B06": dict(ctor=[], web=True, llm=True, steps=[
        R("show_github_profile_summaries", expect={"eq": {}}, ref=IC + "examples/github-profile-summary.mdx:85"),
        W("store_github_profile_summary", ["octocat"], ref=IC + "examples/github-profile-summary.mdx:91"),
        R("show_github_profile_summaries", expect={"len": 1}, ref=IC + "examples/github-profile-summary.mdx:109")],
        direct_web=[["github\\.com/octocat", GITHUB_HTML]],
        direct_llm=[[".*", "octocat: GitHub's mascot account with 8 public repositories."]],
        predict="NO_CONSENSUS", why="the page is first fetched under strict_eq, as in B02"),
    "B07": dict(ctor=[], web=False, llm=True, steps=[
        R("get_message", expect={"eq": ""}, ref=IC + "examples/llm-hello-world-non-comparative.mdx:68"),
        W("set_message", ref=IC + "examples/llm-hello-world-non-comparative.mdx:74"),
        R("get_message", expect={"nonempty_str": True}, ref=IC + "examples/llm-hello-world-non-comparative.mdx:91")],
        direct_llm=[[".*", "yes"]], predict="WORKS", why="non-comparative principle accepts any truthy answer"),
    "B08": dict(ctor=[], web=False, llm=True, steps=[
        R("get_message", expect={"eq": ""}, ref=IC + "examples/llm-hello-world.mdx:73"),
        W("set_message", ref=IC + "examples/llm-hello-world.mdx:79"),
        R("get_message", expect={"nonempty_str": True}, ref=IC + "examples/llm-hello-world.mdx:96")],
        direct_llm=[[".*", "Welcome aboard, and congratulations on your first Intelligent Contract!"]],
        predict="WORKS", why="non-comparative principle"),
    "B09": dict(ctor=["2024-06-05", "Brazil", "Jamaica"], web=True, llm=True, steps=[
        W("resolve", ref=IC + "examples/prediction.mdx:117")],
        ctor_ref=IC + "examples/prediction.mdx:101",
        direct_web=[["bbc\\.com", "<html>Brazil 1 - 0 Jamaica FT</html>"]],
        direct_llm=[[".*", "{\"score\": \"1:0\", \"winner\": 1}"]],
        predict="WORKS_OR_WEB", why="resolve() returns the parsed JSON; a found winner writes the undeclared "
                                    "fields winner/score, which the docs say are discarded (first-contract.mdx:43-44)"),
    "B10": dict(ctor=[], web=False, llm=False, steps=[
        W("create_market", ["Will it rain in Lisbon tomorrow?"], ref=IC + "examples/snippets.mdx:74"),
        R("get_markets", expect={"addr_list_len": 1}, ref=IC + "examples/snippets.mdx:74")],
        predict="WORKS", why="factory deploy with on=accepted"),
    "B11": dict(ctor=[], web=True, llm=True, steps=[
        W("classify", ["https://example.com/"], ref=IC + "examples/snippets.mdx:149"),
        R("get_label", ["https://example.com/"], expect={"in": ["finance", "sports", "technology", "other"]},
          ref=IC + "examples/snippets.mdx:146")],
        direct_web=[["example\\.com", EXAMPLE_HTML]], direct_llm=[[".*", "{\"label\": \"other\"}"]],
        predict="WORKS", why="leader and validators each pick one of four labels for a static page"),
    "B12": dict(ctor=["$HELPER"], web=False, llm=False, helper=True, steps=[
        W("record_balance", ["$SENDER"], ref=IC + "examples/snippets.mdx:200"),
        R("get_balance", ["$SENDER"], expect={"eq": 42}, ref=IC + "examples/snippets.mdx:200")],
        predict="WORKS", why="cross-contract view call against the helper (get_balance_of returns 42)"),
    "B13": dict(ctor=["$HELPER"], web=False, llm=False, helper=True, steps=[
        W("bump_untyped", [3], ref=IC + "examples/snippets.mdx:242")],
        after_helper={"method": "get_count", "expect": {"eq": 3}, "ref": IC + "examples/snippets.mdx:239"},
        predict="WORKS", why="emit(on=accepted) queues increment(3) on the helper"),
    "B14": dict(ctor=["Hello, World!"], web=False, llm=False, ctor_ref=IC + "examples/storage.mdx:43", steps=[
        R("get_storage", expect={"eq": "Hello, World!"}, ref=IC + "examples/storage.mdx:63"),
        W("update_storage", ["Hello, GenLayer!"], ref=IC + "examples/storage.mdx:52"),
        R("get_storage", expect={"eq": "Hello, GenLayer!"}, ref=IC + "examples/storage.mdx:64")],
        predict="WORKS", why="plain storage"),
    "B15": dict(ctor=[], web=False, llm=False, steps=[
        R("get_complete_storage", expect={"eq": {}}, ref=IC + "examples/user-storage.mdx:70"),
        W("update_storage", ["my note"], ref=IC + "examples/user-storage.mdx:71"),
        R("get_complete_storage", expect={"dict_eq_sender": "my note"}, ref=IC + "examples/user-storage.mdx:71"),
        R("get_account_storage", ["$DEAD"], expect={"error": True}, ref=IC + "examples/user-storage.mdx:74")],
        predict="WORKS", why="plain TreeMap[Address, str]"),
    "B16": dict(ctor=[], web=False, llm=False, steps=[
        R("get_closest_vector", ["disk full"], expect={"is_none": True}, ref=IC + "examples/vector-store-log-indexer.mdx:109"),
        W("add_log", ["Disk full on node 3", 1], ref=IC + "examples/vector-store-log-indexer.mdx:116"),
        R("get_closest_vector", ["disk is full"], expect={"field_eq": ["id", 1]}, ref=IC + "examples/vector-store-log-indexer.mdx:120")],
        predict="DEPLOY_FAIL", why="the genlayermodelwrappers runner line reuses py-genlayer's hash"),
    "B17": dict(ctor=[True], web=False, llm=True, ctor_ref=IC + "examples/wizard-of-coin.mdx:73", steps=[
        R("get_have_coin", expect={"eq": True}, ref=IC + "examples/wizard-of-coin.mdx:84"),
        W("ask_for_coin", ["Please give me the coin"], ref=IC + "examples/wizard-of-coin.mdx:90"),
        R("get_have_coin", expect={"eq": True}, ref=IC + "examples/wizard-of-coin.mdx:104")],
        direct_llm=[[".*", "{\"reasoning\": \"I keep it.\", \"give_coin\": false}"]],
        predict="WORKS", why="strict_eq on a bool"),
    "B24": dict(ctor=["hello"], web=False, llm=False, ctor_ref=IC + "features/upgradability.mdx:153", steps=[
        R("get_storage", expect={"eq": "hello"}, ref=IC + "features/upgradability.mdx:156"),
        W("upgrade", [{"$bytes_of": "B25"}], ref=IC + "features/upgradability.mdx:160"),
        R("get_storage", expect={"eq": "hello"}, ref=IC + "features/upgradability.mdx:170"),
        R("get_storage_length", expect={"eq": 5}, ref=IC + "features/upgradability.mdx:173")],
        predict="WORKS", why="documented upgrade lifecycle"),
    "B25": dict(ctor=[], web=False, llm=False, steps=[
        R("get_storage", expect={"eq": ""}, ref=IC + "storage.mdx:113"),
        R("get_storage_length", expect={"eq": 0}, ref=IC + "storage.mdx:113")],
        predict="WORKS", why="v2 deployed on its own; zero-initialised storage"),
    "B29": dict(ctor=[], web=False, llm=False, steps=[
        W("add_log", ["Disk full on node 3", 1], ref=IC + "features/vector-storage.mdx:24"),
        R("get_closest_vector", ["disk is full"], expect={"field_eq": ["id", 1]}, ref=IC + "features/vector-storage.mdx:15")],
        predict="DEPLOY_FAIL", why="same runner line as B16, and `typing` is used but never imported"),
    "B30": dict(ctor=["GenLayer"], web=False, llm=False, steps=[
        R("run", expect={"eq": "Hello, GenLayer"}, ref=IC + "first-contract.mdx:60"),
        W("set_name", ["Ada"], ref=IC + "first-contract.mdx:60"),
        R("run", expect={"eq": "Hello, Ada"}, ref=IC + "first-contract.mdx:60")],
        predict="WORKS", why="plain storage"),
    "B31": dict(ctor=[], web=True, llm=False, steps=[],
                direct_web=[["example\\.org", EXAMPLE_HTML]],
                predict="WORKS", why="constructor checks a static page under strict_eq; no public method to call"),
    "B32": dict(ctor=[], web=False, llm=False, steps=[
        R("read_method", expect={"eq": "initial value"}, ref=IC + "introduction.mdx:47"),
        W("write_method", ["new value"], ref=IC + "introduction.mdx:33"),
        R("read_method", expect={"eq": "new value"}, ref=IC + "introduction.mdx:33")],
        predict="DEPLOY_FAIL", why="every line of the block is indented by three spaces (IndentationError)"),
    "B37": dict(ctor=[], web=False, llm=False, steps=[
        W("plain", ref=IC + "storage.mdx:123"), W("generic", ref=IC + "storage.mdx:125")],
        predict="WORKS", why="inmem_allocate / copy_to_memory example"),
}

# --------------------------------------------------------------------------------------------
# Fragments: completed by the frozen wrapper, then lint and Direct Mode only (never deployed).
# --------------------------------------------------------------------------------------------
FRAG = {
    "B01": dict(ctor=["hello"], steps=[R("get_storage", expect={"eq": "hello"}), W("update_storage", ["x"]),
                                       R("get_storage", expect={"eq": "x"})]),
    "B04": dict(ctor=[], steps=[W("fetch_html_content"), R("show_html_content", expect={"contains": "Example Domain"},
                                                               ref=IC + "examples/fetch-web-content.mdx:113")],
                direct_web=[["example\\.com", EXAMPLE_HTML]]),
    "B18": dict(ctor=[], steps=[W("verify_receipt", [{"$hex": "89504e470d0a1a0a"}, "$10.00"])],
                direct_llm=[[".*", "{\"matches\": true, \"actual_amount\": \"$10.00\"}"]]),
    "B19": dict(ctor=[], steps=[]),
    "B20": dict(ctor=[], steps=[W("set_data", [5, "Ada"])]),
    "B21": dict(ctor=[], steps=[W("add_item", ["apple"]), R("get_all_items", expect={"eq": ["apple"]})]),
    "B22": dict(ctor=[], steps=[W("update_balance", ["alice", 10]), R("get_balance", ["alice"], expect={"eq": 10})]),
    "B23": dict(ctor=[], steps=[W("add_user", ["Ada"], ref=IC + "features/storage.mdx:62")]),
    "B26": dict(ctor=[], steps=[W("tip", value=100), R("get_tips", expect={"eq": 100}, ref=IC + "features/value-transfers.mdx:37")]),
    "B27": dict(ctor=[], steps=[W("send", ["$DEAD"], value=100)]),
    "B28": dict(ctor=[], steps=[]),
    "B33": dict(ctor=[], steps=[]),
    "B34": dict(ctor=[], steps=[]),
    "B35": dict(ctor=[], steps=[R("get_complete_storage", expect={"eq": []})]),
    "B36": dict(ctor=[], steps=[]),
    "B38": dict(ctor=[], steps=[W("set_data", ["v"]), R("get_data", ["$SENDER"], expect={"eq": "v"})]),
    "B39": dict(ctor=["0x5aAeb6053F3E94C9b9A09f33669435E7Ef1BeAed"], steps=[
        R("get_address_hex", expect={"eq": "0x5aAeb6053F3E94C9b9A09f33669435E7Ef1BeAed"}, ref=IC + "types/address.mdx:41"),
        R("get_address_bytes", expect={"len": 20}, ref=IC + "types/address.mdx:46"),
        R("get_address_string", expect={"eq": "0x5aAeb6053F3E94C9b9A09f33669435E7Ef1BeAed"}, ref=IC + "types/address.mdx:56"),
        R("get_address_b64", expect={"nonempty_str": True}),
        R("format_address", ["x"], expect={"eq": "0x5aAeb6053F3E94C9b9A09f33669435E7Ef1BeAed"}, ref=IC + "types/address.mdx:63"),
        R("format_address", ["b64"], expect={"nonempty_str": True}),
        R("format_address", ["cd"], expect={"nonempty_str": True})]),
    "B40": dict(ctor=[], steps=[W("add_authorized_user", ["$DEAD"]), R("is_authorized", ["$DEAD"], expect={"eq": True}),
                                W("register_contract", ["token", "$DEAD"])]),
    "B41": dict(ctor=[], steps=[R("get_my_balance", expect={"eq": 0}, ref=IC + "types/address.mdx:121"),
                                W("set_balance_from_hex", ["$DEAD", 100]),
                                R("get_balance", ["$DEAD"], expect={"eq": 100}), R("get_my_address", expect={"nonempty_str": True})]),
    "B42": dict(ctor=[], steps=[W("add_number", [5]), R("get_number_at", [0], expect={"eq": 5}),
                                R("get_array_length", expect={"eq": 1}), W("add_row", [[1, 2]]),
                                R("get_matrix_element", [0, 1], expect={"eq": 2})]),
    "B43": dict(ctor=[], steps=[W("add_user", ["Ada", 30, 100]),
                                R("find_user_by_name", ["Ada"], expect={"field_eq": ["name", "Ada"]})]),
    "B44": dict(ctor=[], steps=[W("set_balance", ["$DEAD", 100]), R("get_balance", ["$DEAD"], expect={"eq": 100}),
                                W("set_name", ["k", "Ada"]), R("get_name", ["k"], expect={"eq": "Ada"}),
                                R("has_balance", ["$DEAD"], expect={"eq": True})]),
    "B45": dict(ctor=[], steps=[W("create_profile", ["Ada", "ada@example.com"]),
                                R("get_profile", ["$SENDER"], expect={"field_eq": ["name", "Ada"]}),
                                W("add_permission", ["$SENDER", "admin"]),
                                R("has_permission", ["$SENDER", "admin"], expect={"eq": True})]),
    "B46": dict(ctor=[], steps=[W("create_user", ["Ada", 100]), R("get_user", ["$SENDER"], expect={"field_eq": ["balance", 100]})]),
    "B47": dict(ctor=[], steps=[W("add_item", ["x", "y"]), R("get_items", expect={"len": 1})]),
    "B48": dict(ctor=[], steps=[R("get_uint8", expect={"eq": 255}), R("get_int64", expect={"eq": -9223372036854775808}),
                                R("get_uint24", expect={"eq": 16777215}), R("calculate_sum", [1, 2], expect={"eq": 3}),
                                W("set_uint256", [{"$int": "2**256"}], expect={"error": True}, ref=IC + "types/primitive.mdx:36")]),
    "B49": dict(ctor=[], steps=[W("store_text", ["abc"]), R("get_text_length", expect={"eq": 3}),
                                R("get_bytes_length", expect={"eq": 16}), R("concatenate_strings", ["a", "b"], expect={"eq": "ab"})]),
    "B50": dict(ctor=[], steps=[W("toggle_flag"), R("get_flag_status", expect={"eq": False}),
                                W("set_named_flag", ["x", True]), R("check_named_flag", ["x"], expect={"eq": True}),
                                R("check_named_flag", ["y"], expect={"eq": False})]),
    "B51": dict(ctor=[], steps=[R("string_to_bytes", ["hi"], expect={"eq": {"$hex": "6869"}}),
                                R("bytes_to_string", expect={"eq": "binary_data_here"}),
                                R("int_to_string", [5], expect={"eq": "5"}), R("string_to_int", ["42"], expect={"eq": 42})]),
}

HEADER = '# { "Depends": "py-genlayer:1jb45aa8ynh2a9c9xn3b7qqh8sm5q93hwfp7jqmwsfhh8jpz09h6" }\n'
W1_PREFIX = HEADER + "\nfrom genlayer import *\n"
W2_PREFIX = W1_PREFIX + "import typing\nimport datetime\nimport collections.abc\nfrom dataclasses import dataclass\n"


def build():
    blocks = json.load(open(os.path.join(ROOT, "data/blocks.json")))
    cases = []
    for b in blocks:
        c = {"id": b["id"], "file": b["file"], "first_line": b["first_line"], "last_line": b["last_line"],
             "kind": b["kind"], "block_sha256": b["sha256"]}
        spec = COMPLETE.get(b["id"]) or FRAG.get(b["id"])
        if spec is None:
            raise SystemExit("no plan for " + b["id"])
        if (b["kind"] == "complete") != (b["id"] in COMPLETE):
            raise SystemExit("kind mismatch " + b["id"])
        c.update(spec)
        c.setdefault("web", False)
        c.setdefault("llm", False)
        c["arms"] = ["lint", "direct", "studionet"] if b["kind"] == "complete" else ["lint_w1", "lint_w2", "direct_w2"]
        cases.append(c)
    return {"docs_commit": "264e880c4b432e29166db62d8d6d6266b65ebfd5", "w1_prefix": W1_PREFIX, "w2_prefix": W2_PREFIX,
            "dead": DEAD, "cases": cases}


def main():
    out = os.path.join(ROOT, "prereg/cases.json")
    txt = json.dumps(build(), indent=1, sort_keys=True) + "\n"
    if "--check" in sys.argv:
        same = open(out).read() == txt
        print("cases.json matches" if same else "CASES DIFFER")
        sys.exit(0 if same else 1)
    os.makedirs(os.path.dirname(out), exist_ok=True)
    open(out, "w").write(txt)
    print(out)


if __name__ == "__main__":
    main()
