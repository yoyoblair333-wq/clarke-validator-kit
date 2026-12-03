# UpgradeSentinel: consensus-verified upgrade advisories for GenLayer validators

**An Intelligent Contract that reads software release notes from GitHub and has GenLayer validators agree, on chain, whether a release is a security fix, a mandatory upgrade with a deadline, or optional.**

Every node operator has the same chore: notice that GenVM, the node or the CLI shipped a release, read the notes, and decide *"do I have to upgrade, and by when?"*. UpgradeSentinel does it once, for everyone, in a way no single party can fake. Scripts, dashboards and other contracts can then ask `must_upgrade(repo, myVersion)` and get a deterministic answer.

- Contract: [`contracts/upgrade_sentinel.py`](contracts/upgrade_sentinel.py) (GenVM Python SDK, v0.2.16 target)
- Tests: [`tests/test_upgrade_sentinel.py`](tests/test_upgrade_sentinel.py): **29 passing** in `genlayer-test` direct mode, using real GenLayer CLI release payloads
- `genvm-lint`: passes (7 methods: 2 write, 5 view)
- Licence: MIT

---

## Why this needs GenLayer (and what it shows off)

| GenLayer capability | How UpgradeSentinel uses it |
|---|---|
| **Web access from a contract** (`gl.nondet.web.get`) | Reads the GitHub Releases API directly; no oracle, no off-chain bot. |
| **LLM judgment** (`gl.nondet.exec_prompt`) | Turns free-form release notes into a structured advisory (severity, breaking, deadline, summary). |
| **Equivalence Principle** (`gl.vm.run_nondet_unsafe` with a custom validator function) | Validators redo the reading and the judgment themselves, then compare only what matters for a decision. Wording is allowed to differ. |
| **Deterministic guardrails around non-deterministic work** | Code extracts what can be checked (release tag, CVE/GHSA ids, dates actually written in the notes) and **overrides the model** when it disagrees. |

### The consensus rule (the interesting part)

Two honest models will word a summary differently, and may call the same release "recommended" or "optional". Neither difference should block consensus. A disagreement about **whether operators must act** should block it. So validators compare a *decision tuple*:

```python
def decision(rec):
    return (rec["tag"],                      # same release
            rec["urgent"],                   # SECURITY/MANDATORY vs not
            rec["severity"] if rec["urgent"] else "NON_URGENT",
            rec["breaking"],                 # will existing setups break?
            rec["deadline"],                 # same deadline (or none)
            tuple(rec["cves"]))              # same CVE / GHSA ids (from code, not the model)
```

| Leader says | Validator says | Agree? |
|---|---|---|
| RECOMMENDED, "Adds Clarke." | OPTIONAL, "New Clarke network and fee fixes." | ✅ both non-urgent, the wording is free |
| RECOMMENDED | MANDATORY | ❌ urgency differs: the transaction is retried or rotated |
| breaking = false | breaking = true | ❌ |
| tag v0.40.2 | tag v0.40.3 (a release landed in between) | ❌ retry later |

### Code beats the model wherever code can check

- **A listed CVE or GHSA id always means `SECURITY`**, even if the model (or a prompt injection) says "optional".
- **A deadline must be a date literally written in the notes**, and only counts on urgent releases. Invented dates are dropped.
- **Drafts, pre-releases and non-semver tags are ignored**. The newest stable release is picked by deterministic code.
- **Release notes are fenced** with a per-release marker derived from `sha256(repo|tag)`. Copies of the marker inside the notes are stripped, so notes can't close the fence and smuggle instructions.

These defences come from my earlier adversarial-testing work on RecallWatch (prompt-section breakout, model overrides) and are covered by tests here.

---

## Tutorial: run it yourself

### 1. Try it in GenLayer Studio (no install)
1. Open **[studio.genlayer.com](https://studio.genlayer.com)** and create a new contract.
2. Paste [`contracts/upgrade_sentinel.py`](contracts/upgrade_sentinel.py) and click **Deploy** (no constructor arguments).
3. Call **`watch("genlayerlabs/genlayer-cli")`**. Any public GitHub repo with releases works, e.g. `genlayerlabs/genvm`, and a full `https://github.com/owner/repo` URL is accepted too.
4. Call **`check("genlayerlabs/genlayer-cli")`**. The leader reads the newest release, the validators redo it, and you get back:
   ```json
   {"repo": "genlayerlabs/genlayer-cli", "status": "NEW",
    "advisory": {"tag": "v0.40.3", "severity": "OPTIONAL", "urgent": false, "breaking": false,
                 "deadline": "", "cves": [], "summary": "Version bump; install with npm install -g genlayer@latest.",
                 "url": "https://github.com/genlayerlabs/genlayer-cli/releases/tag/v0.40.3", ...}}
   ```
5. Ask the question operators care about:
   ```text
   must_upgrade("genlayerlabs/genlayer-cli", "v0.40.1")
   → {"upgrade": true, "urgent": false, "latest": "v0.40.3", "behind": [...], "earliest_deadline": "", "breaking_in_path": false}
   ```
   `must_upgrade` is pure code over stored advisories: free to call, and it gives the same answer everywhere.

### 2. Use it from the CLI
```bash
npm install -g genlayer
genlayer deploy --contract contracts/upgrade_sentinel.py
genlayer write <ADDRESS> watch --args "genlayerlabs/genvm"
genlayer write <ADDRESS> check --args "genlayerlabs/genvm"
genlayer call  <ADDRESS> must_upgrade --args "genlayerlabs/genvm" "v0.3.0-rc6"
```

### 3. Wire it into a node's health check
Run `must_upgrade` from cron next to your node. Push a phone alert (ntfy, Telegram) when `urgent` is true, and include `earliest_deadline` and `urgent_releases[].cves` in the message. The [clarke-validator-kit](../../README.md) monitor is a ready place for it.

### 4. Run the tests
```bash
python -m venv .venv && . .venv/bin/activate
pip install -r requirements-dev.txt          # genlayer-test 0.29.2, genvm-linter
pytest                                       # 29 passed
genvm-lint check contracts/upgrade_sentinel.py
```
The tests use **real GenLayer CLI release payloads** (v0.40.1–v0.40.3, from the GitHub API on 2 Dec 2026). The security and deadline releases are synthetic and labelled in the test file.

| Test group | What it proves |
|---|---|
| Reads real releases (4) | Picks the newest stable release; skips drafts and pre-releases; doesn't re-classify a known tag (no model call); GitHub errors are recorded as `UNREADABLE`, never guessed |
| Code overrides model (6) | A CVE forces SECURITY; invented deadlines are dropped; deadlines are ignored on non-urgent releases; a garbage severity falls back; a prompt injection with a gullible model can't hide a CVE; notes can't forge the fence |
| Consensus (4) | Different wording or non-urgent tier → agree; different urgency, breaking flag or tag → reject |
| Upgrade advice (6) | `must_upgrade` across three releases: behind, urgent, earliest deadline, breaking in path, up to date, newest-first history, bad versions |
| Guards (9) | Hourly rate limit per repo; repo-name validation (path traversal, HTML, other hosts); GitHub URL normalisation; unwatched repo |

---

## API

| Method | Kind | Description |
|---|---|---|
| `watch(repo)` | write | Track `owner/name` (or a `https://github.com/…` URL). Up to 64 repos. |
| `check(repo)` | write | Consensus reading of the newest stable release. Once per repo per hour. Returns `NEW`, `UNCHANGED` or `UNREADABLE`. |
| `latest(repo)` | view | Latest agreed advisory. |
| `advisory(repo, tag)` | view | The advisory for a given release. |
| `history(repo)` | view | Every advisory, newest first. |
| `must_upgrade(repo, running_version)` | view | `upgrade`, `urgent`, `latest`, `behind[]`, `urgent_releases[]`, `earliest_deadline`, `breaking_in_path`. |
| `watched()` | view | Tracked repositories and their check counters. |

**Advisory fields:** `tag`, `published_at`, `url`, `severity` (SECURITY / MANDATORY / RECOMMENDED / OPTIONAL), `urgent`, `breaking`, `deadline` (YYYY-MM-DD or ""), `cves[]`, `summary` (≤140 characters), `recorded_at`.

## Limits

- **It reads GitHub Releases only.** Projects that announce upgrades elsewhere (Discord, blog) aren't covered. It reads the 10 most recent releases.
- **Unauthenticated GitHub API.** That allows 60 requests per hour per IP; each check costs one request per validator, so the hourly limit per repo keeps well inside it.
- **Severity is a judgment.** The contract makes it reproducible and hard to manipulate, not infallible. A release that fixes a security issue without saying so, and without a CVE, can still be rated below SECURITY.

---
Built by Blair White / ForeignRiches Capital, operator of the Clarke validators "ForeignRiches Capital | I" and "| II". Part of the [clarke-validator-kit](../../README.md).
