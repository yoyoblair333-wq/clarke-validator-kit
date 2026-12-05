"""Reconstruct every saved version of every claim report from the public `evidence` branches.

Usage: python3 scripts/extract_evidence.py <dir-with-clones> <out-dir>

<dir-with-clones> holds full-history clones of the four track repositories (branches
origin/evidence, origin/research, origin/main fetched). For each repository this writes:

  data/raw/<repo>/snapshots.jsonl   one compact line per saved report version
  data/raw/<repo>/research_moves.tsv  first-parent commits of `research` (time, sha)
  data/raw/<repo>/workflow_history.tsv  commits on `main` that touched .github/workflows
  data/raw/<repo>/heads.json        the branch heads read

Only scheduling-relevant fields are kept. Claim signatures, attestations, wallets, receipts and
calldata are dropped; each line keeps the git blob id so the full public file can be re-read.
"""
import json
import os
import subprocess
import sys

REPOS = ["post-quantum-signatures", "pq-evm-blueprints", "verified-ethereum", "keccak-proving"]


def git(repo, *args, text=True):
    return subprocess.run(["git", "-C", repo, *args], check=True, capture_output=True, text=text).stdout


def compact_tx(entry):
    if not isinstance(entry, dict):
        return None
    intent = entry.get("intent") or {}
    return {
        "signedAt": entry.get("signedAt"),
        "nonce": entry.get("nonce"),
        "hash": bool(entry.get("hash")),
        "receipt": entry.get("receipt") is not None,
        "failedReceipt": entry.get("failedReceipt") is not None,
        "transportFailure": bool(entry.get("transportFailure")),
        "ambiguousHistory": bool(entry.get("ambiguousHistory")),
        "sender": intent.get("sender"),
        "method": intent.get("method"),
    }


def compact(report):
    rec = report.get("record") or {}
    run = report.get("run") or ""
    run_id = int(run.rsplit("/", 1)[-1]) if run.rsplit("/", 1)[-1].isdigit() else None
    rr = report.get("registrationRejection") or {}
    claim = (report.get("claim") or {}).get("claim") or {}
    att = report.get("attestation") or {}
    err = report.get("error")
    return {
        "id": report.get("id"),
        "pr": report.get("pr"),
        "base": report.get("base"),
        "head": report.get("head"),
        "commentId": report.get("commentId"),
        "commentCreatedAt": report.get("commentCreatedAt"),
        "startedAt": report.get("startedAt"),
        "updatedAt": report.get("updatedAt"),
        "completedAt": report.get("completedAt"),
        "status": report.get("status"),
        "error": err[:400] if isinstance(err, str) else err,
        "temporaryFailure": report.get("temporaryFailure"),
        "blockedConsensus": report.get("blockedConsensus"),
        "run": run_id,
        "registrationRejection": (rr.get("reason") or "")[:200] if rr else None,
        "record_status": rec.get("status"),
        "record_round": rec.get("round"),
        "record_deadline": rec.get("deadline"),
        "expiredBeforeRegistration": report.get("expiredBeforeRegistration"),
        "invalidBeforeRegistration": report.get("invalidBeforeRegistration"),
        "attested": bool(att),
        "evidence_kind": ((att.get("evidence") or {}).get("evidence_kind")),
        "claim_expires": claim.get("expires"),
        "operationalErrors": len(report.get("operationalErrors") or []),
        "tx": {k: compact_tx(v) for k, v in (report.get("transactions") or {}).items()},
    }


def main(src, out):
    for name in REPOS:
        repo = os.path.join(src, name)
        odir = os.path.join(out, "data", "raw", name)
        os.makedirs(odir, exist_ok=True)
        heads = {b: git(repo, "rev-parse", "origin/" + b).strip() for b in ("evidence", "research", "main")}
        json.dump(heads, open(os.path.join(odir, "heads.json"), "w"), indent=1, sort_keys=True)
        log = git(repo, "log", "--reverse", "--format=C %H %ct", "--name-only", "origin/evidence", "--", "reports/")
        todo, cur = [], None
        for line in log.splitlines():
            if line.startswith("C "):
                _, sha, ct = line.split()
                cur = (sha, int(ct))
            elif line.startswith("reports/") and line.endswith(".json"):
                todo.append((cur[0], cur[1], line))
        proc = subprocess.Popen(["git", "-C", repo, "cat-file", "--batch"], stdin=subprocess.PIPE, stdout=subprocess.PIPE)
        n = 0
        with open(os.path.join(odir, "snapshots.jsonl"), "w") as fh:
            for sha, ct, path in todo:
                proc.stdin.write(f"{sha}:{path}\n".encode())
                proc.stdin.flush()
                header = proc.stdout.readline().decode().split()
                if header[-1] == "missing":
                    continue  # file deleted in this commit
                size = int(header[2])
                body = proc.stdout.read(size)
                proc.stdout.read(1)
                try:
                    rep = json.loads(body)
                except ValueError:
                    continue
                row = {"repo": name, "commit": sha, "ct": ct, "path": path, "blob": header[0]}
                row.update(compact(rep))
                fh.write(json.dumps(row, sort_keys=True) + "\n")
                n += 1
        proc.stdin.close()
        proc.wait()
        moves = git(repo, "log", "--first-parent", "--reverse", "--format=%ct %H %P", "origin/research")
        with open(os.path.join(odir, "research_moves.tsv"), "w") as fh:
            fh.write("ct\tsha\tparents\n")
            for line in moves.splitlines():
                ct, sha, *parents = line.split()
                fh.write(f"{ct}\t{sha}\t{','.join(parents)}\n")
        wf = git(repo, "log", "--reverse", "--format=%ct %H %s", "origin/main", "--", ".github/workflows/")
        with open(os.path.join(odir, "workflow_history.tsv"), "w") as fh:
            fh.write("ct\tsha\tsubject\n")
            for line in wf.splitlines():
                ct, sha, subj = line.split(" ", 2)
                fh.write(f"{ct}\t{sha}\t{subj[:120]}\n")
        print(name, "snapshots", n, "report-commits", len(todo))


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2])
