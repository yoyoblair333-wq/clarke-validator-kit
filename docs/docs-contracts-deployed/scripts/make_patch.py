#!/usr/bin/env python3
"""Build docs_patch/genlayer-docs-contract-blocks.patch against the pinned docs.

    python3 -I scripts/make_patch.py <clean genlayer-docs checkout at 264e880>

Replaces the lines of every corrected block (corrections/Bxx.py) in its page, re-indented to the
fence's indentation, and applies the prose edits below (each anchored on an exact line of the
pinned page). The checkout is restored afterwards; the patch is written with `git diff`.
"""
import json
import os
import subprocess
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import common  # noqa: E402

IC = "pages/developers/intelligent-contracts/"
MSG_FEES = ("<Callout type=\"warning\">\n"
            "A transaction that emits a message (here, the child deployment) needs a message fee budget. "
            "With a plain fee estimate the budget is zero, and on Studionet the transaction is cancelled "
            "although its code succeeded. Estimate the fees from a simulation of the call "
            "(`estimateTransactionFeesForWrite` in genlayer-js, `estimate_transaction_fees_for_write` in "
            "genlayer-py), as described in [Writing Data](/developers/decentralized-applications/writing-data).\n"
            "</Callout>\n")
STRICT_HTML = ("> **Note:** a GitHub profile page contains values that change on every request, so validators "
               "that fetch it separately do not get identical bytes and `strict_eq` over the whole page does not reach "
               "agreement. Compare a small value extracted from the page instead, as the "
               "[GitHub Profile Projects](/developers/intelligent-contracts/examples/github-profile-projects) example does.\n")

# (file, exact existing line, replacement lines) -- inserted/replaced after block substitution,
# so anchors are located by text, not by number.
PROSE = [
    (IC + "examples/snippets.mdx",
     "- **Deployment is asynchronous**: the child is created in a separate transaction after `create_market` completes, "
     "so you cannot call the child in the same transaction that deploys it.", "append", MSG_FEES),
    (IC + "examples/snippets.mdx",
     "- **Sender**: inside `increment`, `gl.message.sender_address` is the address of `CounterCaller`, not the account "
     "that called `bump`.", "append", MSG_FEES.replace("(here, the child deployment)", "(here, the `increment` call)")),
    (IC + "examples/fetch-github-profile.mdx",
     "- **Network Consensus**: All nodes will agree on the same content due to the equivalence principle.",
     "replace", "- **Network Consensus**: All nodes must fetch byte-identical content for `strict_eq` to agree; "
                "a live GitHub profile page does not meet that (see the note below).\n\n" + STRICT_HTML),
    (IC + "examples/fetch-github-profile.mdx",
     "4. The `mode=\"text\"` parameter ensures only text content is retrieved.",
     "replace", "4. `gl.nondet.web.get()` returns the raw response body, so the stored content is the page's HTML."),
    (IC + "examples/github-profile-summary.mdx",
     "3. Profile content is fetched deterministically using strict equivalence.",
     "replace", "3. Profile content is fetched under strict equivalence, which requires byte-identical pages on every "
                "validator; a live GitHub profile page does not meet that.\n\n" + STRICT_HTML),
]


def main():
    docs = sys.argv[1]
    meta = {b["id"]: b for b in json.load(open(os.path.join(common.ROOT, "data/blocks.json")))}
    cdir = os.path.join(common.ROOT, "corrections")
    corr = sorted(f[:-3] for f in os.listdir(cdir) if f.endswith(".py"))
    by_file = {}
    for bid in corr:
        by_file.setdefault(meta[bid]["file"], []).append(bid)
    try:
        for f, bids in by_file.items():
            p = os.path.join(docs, f)
            lines = open(p, encoding="utf-8").read().split("\n")
            for bid in sorted(bids, key=lambda b: -meta[b]["first_line"]):  # bottom-up keeps line numbers valid
                m = meta[bid]
                fence = lines[m["first_line"] - 2]
                ind = fence[:len(fence) - len(fence.lstrip())]
                new = open(os.path.join(cdir, bid + ".py"), encoding="utf-8").read().rstrip("\n").split("\n")
                new = [(ind + x) if x else x for x in new]
                lines[m["first_line"] - 1:m["last_line"]] = new
            open(p, "w", encoding="utf-8").write("\n".join(lines))
        for f, anchor, mode, text in PROSE:
            p = os.path.join(docs, f)
            lines = open(p, encoding="utf-8").read().split("\n")
            i = lines.index(anchor)
            add = text.rstrip("\n").split("\n")
            if mode == "replace":
                lines[i:i + 1] = add
            else:
                lines[i + 1:i + 1] = [""] + add
            open(p, "w", encoding="utf-8").write("\n".join(lines))
        d = subprocess.run(["git", "-C", docs, "diff"], capture_output=True, text=True, check=True).stdout
        os.makedirs(os.path.join(common.ROOT, "docs_patch"), exist_ok=True)
        open(os.path.join(common.ROOT, "docs_patch/genlayer-docs-contract-blocks.patch"), "w").write(d)
        print(f"{len(corr)} blocks, {len(PROSE)} prose edits, {d.count(chr(10))} patch lines")
    finally:
        subprocess.run(["git", "-C", docs, "checkout", "-q", "--", "."], check=True)


if __name__ == "__main__":
    main()
