#!/usr/bin/env python3
"""Write patched/src/* from targets/* by exact, asserted text replacements, build the patched
contracts (inline the library at the marker, as each integration's build.py does) and write one
unified diff per integration to patches/. Re-running gives byte-identical output.

    python patches/make_patched.py          # writes patched/ and patches/*.diff
    python patches/make_patched.py --check  # exit 1 if patched/ or patches/ are out of date

Fix tags (F-G1 ...) are the ones used in README.md and results/attacks.csv.
"""
import difflib
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parents[1]
T, P, D = ROOT / "targets", ROOT / "patched", ROOT / "patches"

EDITS = {
    # ------------------------------------------------------------------ glgov
    "glgov.py": [
        ("GG_FIRST_DAYS = 120\n",
         "GG_FIRST_DAYS = 120\n"
         "# F-G1/F-G3: a version is accepted as the FIRST release only if it is dated within the normal\n"
         "# first-release lag for the period's frequency. A bulk re-issue or re-load can sit inside a flat\n"
         "# 120-day window (the ECB's own HICP history holds June 2024 only in a version of 2024-09-18).\n"
         "GG_FIRST_DAYS_BY = {\"M\": 45, \"Q\": 75, \"A\": GG_FIRST_DAYS}\n"),
        ("        if r.get(\"value\") == \"-\":\n",
         "        if r.get(\"value\") == \"-\":\n"
         "            if not notes:\n"
         "                return None                               # F-G6: \"-\" without a footnote says nothing\n"),
        ("        first_ok = gg_days(p[5], order[0]) <= GG_FIRST_DAYS\n",
         "        first_ok = gg_days(p[5], order[0]) <= GG_FIRST_DAYS_BY[p[1]]          # F-G1\n"),
        ("        early = gg_days(p[5], rt) <= GG_FIRST_DAYS\n",
         "        early = gg_days(p[5], rt) <= GG_FIRST_DAYS_BY[p[1]]                     # F-G3\n"),
    ],
    "src_indexed_clauses.py": [
        ("        r = stat(ref, period, as_of)\n        if not r:\n            gg_fail(UNKNOWN)\n"
         "        self.readings[key] = json.dumps(r, sort_keys=True)\n        return r\n",
         "        r = stat(ref, period, as_of)\n        if not r:\n            gg_fail(UNKNOWN)\n"
         "        if r.get(\"preliminary\"):\n"
         "            return r              # F-G4: never store a preliminary figure (it would freeze the clause)\n"
         "        self.readings[key] = json.dumps(r, sort_keys=True)\n        return r\n"),
    ],
    # ------------------------------------------------------------------ glrwa
    "glrwa.py": [
        ("    if abs(aum - value) > tolerance:\n        return None                                                 # the row's own arithmetic fails\n"
         "    return rw_fact(source, day, aum, value, shares, [], \"\", RW_SOURCES[source][\"url\"], {\"nav_micro\": nav})\n",
         "    extra = {\"nav_micro\": nav}\n"
         "    if abs(aum - value) > tolerance:\n"
         "        extra[\"consistent\"] = False                                # F-R1: agreed, flagged, never \"ok\"\n"
         "    return rw_fact(source, day, aum, value, shares, [], \"\", RW_SOURCES[source][\"url\"], extra)\n"),
        ("    if value <= 0 or abs(r[\"balance_micro\"] - value) * 1000 > value:\n        return None                                                             # off by more than 0.1%\n"
         "    return rw_fact(\"hashnote-usyc\", r[\"day\"], r[\"balance_micro\"], value, r[\"supply_micro\"], [], \"\",\n"
         "                   RW_SOURCES[\"hashnote-usyc\"][\"url\"],\n"
         "                   {\"round\": r[\"round\"], \"price_e18\": r[\"price_e18\"], \"onchain_tx\": r[\"txhash\"]})\n",
         "    if value <= 0:\n        return None\n"
         "    extra = {\"round\": r[\"round\"], \"price_e18\": r[\"price_e18\"], \"onchain_tx\": r[\"txhash\"]}\n"
         "    if abs(r[\"balance_micro\"] - value) * 1000 > value:\n"
         "        extra[\"consistent\"] = False                                            # F-R1: off by more than 0.1%\n"
         "    return rw_fact(\"hashnote-usyc\", r[\"day\"], r[\"balance_micro\"], value, r[\"supply_micro\"], [], \"\",\n"
         "                   RW_SOURCES[\"hashnote-usyc\"][\"url\"], extra)\n"),
    ],
    "src_reserve_covenant.py": [
        ("    under = cov is None or cov < min_cov or bool(fact.get(\"ripcord\", False))\n    stale = age > max_age\n"
         "    state = \"under_collateralised\" if under else (\"stale\" if stale else \"ok\")\n",
         "    under = cov is None or cov < min_cov or bool(fact.get(\"ripcord\", False))\n    stale = age > max_age\n"
         "    state = \"under_collateralised\" if under else (\"stale\" if stale else \"ok\")\n"
         "    if state == \"ok\" and fact.get(\"consistent\") is False:\n"
         "        state = \"inconsistent\"      # F-R1: the issuer's own arithmetic does not close; never \"ok\"\n"),
        ("    for k in (\"round\", \"nav_micro\", \"equity_micro\", \"ripcord\", \"onchain_tx\"):\n",
         "    for k in (\"round\", \"nav_micro\", \"equity_micro\", \"ripcord\", \"onchain_tx\", \"consistent\"):\n"),
        ("    documents: TreeMap[str, str]       # source -> json attestation report index\n",
         "    documents: TreeMap[str, str]       # source -> json attestation report index\n"
         "    figures: TreeMap[str, str]         # F-R3: source -> json {report_date, reserves, liabilities} last agreed\n"),
        ("        if not fact[\"found\"]:\n            rw_fail(\"the source published no report in its window; status unchanged\")\n"
         "        c.update(_judge(fact, c[\"min_coverage_bps\"], c[\"max_age_days\"]))\n",
         "        if not fact[\"found\"]:\n            rw_fail(\"the source published no report in its window; status unchanged\")\n"
         "        self._same_figures_check(c[\"source\"], fact)\n"
         "        c.update(_judge(fact, c[\"min_coverage_bps\"], c[\"max_age_days\"]))\n"),
        ("    @gl.public.write\n    def audit(",
         "    def _same_figures_check(self, source: str, fact: dict) -> None:\n"
         "        \"\"\"F-R3: a quarterly page whose date moved on while every figure stayed the same is a\n"
         "        half-updated page (new date and report link, old numbers), not a new report.\"\"\"\n"
         "        if fact.get(\"kind\") != \"quarterly\":\n"
         "            return\n"
         "        now = {\"report_date\": fact[\"report_date\"], \"reserves\": fact[\"reserves_micro\"],\n"
         "               \"liabilities\": fact[\"liabilities_micro\"]}\n"
         "        if source in self.figures:\n"
         "            old = json.loads(self.figures[source])\n"
         "            if (now[\"report_date\"] > old[\"report_date\"] and now[\"reserves\"] == old[\"reserves\"]\n"
         "                    and now[\"liabilities\"] == old[\"liabilities\"]):\n"
         "                rw_fail(\"the report date moved on but every figure is unchanged (half-updated page?); status unchanged\")\n"
         "            if now[\"report_date\"] < old[\"report_date\"]:\n"
         "                return\n"
         "        self.figures[source] = json.dumps(now, sort_keys=True)\n\n"
         "    @gl.public.write\n    def audit("),
    ],
    # ------------------------------------------------------------------ glsports
    "glsports.py": [
        ("SP_COMPARE = {",
         "def sp_names(s) -> set:\n"
         "    \"\"\"F-S3: words of a team name that identify it (3+ letters, lower case, no filler).\"\"\"\n"
         "    words = re.findall(r\"[a-z0-9]+\", str(s or \"\").lower())\n"
         "    return {w for w in words if len(w) >= 3 and w not in (\"the\", \"fc\", \"cf\", \"afc\", \"club\", \"united\", \"city\")}\n\n\n"
         "def sp_same_team(a, b) -> bool:\n"
         "    x, y = sp_names(a), sp_names(b)\n"
         "    return bool(x & y) or (not x and not y)\n\n\n"
         "SP_COMPARE = {"),
        ("        if any({k: v.get(k) for k in keys} != {k: views[0].get(k) for k in keys} for v in views[1:]):\n"
         "            return dict(base, state=\"disputed\", views=views)\n",
         "        if any({k: v.get(k) for k in keys} != {k: views[0].get(k) for k in keys} for v in views[1:]):\n"
         "            return dict(base, state=\"disputed\", views=views)\n"
         "        if sport in (\"soccer\", \"mlb\") and any(\n"
         "                not (sp_same_team(v.get(\"home_team\"), views[0].get(\"home_team\"))\n"
         "                     and sp_same_team(v.get(\"away_team\"), views[0].get(\"away_team\"))) for v in views[1:]):\n"
         "            return dict(base, state=\"disputed\", views=views)    # F-S3: the ids name different matches\n"),
        ("    def validator_fn(res) -> bool:\n        return isinstance(res, gl.vm.Return) and res.calldata == read()\n"
         "    return gl.vm.run_nondet_unsafe(read, validator_fn)\n",
         "    def validator_fn(res) -> bool:\n        return isinstance(res, gl.vm.Return) and res.calldata == read()\n"
         "    r = gl.vm.run_nondet_unsafe(read, validator_fn)\n"
         "    # F-S1: the official-final window also runs from the day the SOURCES say the event was played\n"
         "    # (a caller-chosen starts_at alone can be any earlier time).\n"
         "    if isinstance(r, dict) and r.get(\"state\") == \"final\" and SP_DAY_RE.fullmatch(str(r.get(\"day\", \"\"))):\n"
         "        anchor = sp_time(str(r[\"day\"]) + \"T00:00:00Z\") + timedelta(days=1, hours=SP_MARGIN_H[p[0]])\n"
         "        if sp_time(gl.message_raw[\"datetime\"]) < anchor:\n"
         "            return {}\n"
         "    return r\n"),
    ],
    # ------------------------------------------------------------------ glevidence
    "glevidence.py": [
        ("    fmt, snap, truncated = gle_canonical(body, ctype, profile)\n",
         "    try:\n"
         "        fmt, snap, truncated = gle_canonical(body, ctype, profile)\n"
         "    except (ValueError, RecursionError):\n"
         "        fmt, snap, truncated = \"\", b\"\", False        # F-E5: an unparseable body is no evidence\n"
         "    if not snap or (profile.get(\"keep\") and fmt == \"json\" and snap == b\"{}\"):\n"
         "        # F-E3: an empty snapshot, or a keep-profile that found none of its paths (an error body\n"
         "        # served with 200), is evidence of nothing: recorded like a failed fetch\n"
         "        res.update({\"ok\": False, \"fmt\": \"\", \"size\": 0, \"truncated\": False, \"sha256\": \"\", \"cid\": \"\", \"view\": \"\"})\n"
         "        return res\n"),
    ],
    "src_evidence_court.py": [
        ("def _text_of(res: dict) -> str:\n",
         "def _too_long(text: str, truncated: bool) -> bool:\n"
         "    \"\"\"F-E4: glshield shows the model at most GLS_MAX_CHARS characters (head and tail); evidence\n"
         "    longer than that, or cut at 64 KiB, was not judged whole.\"\"\"\n"
         "    return bool(truncated) or len(gls_canon(text)) > GLS_MAX_CHARS\n\n\n"
         "def _text_of(res: dict) -> str:\n"),
        ("        q = _question(question)\n        p = _args(url, method, profile, level)\n        res = gle_capture_consensus(url, method, p, level)\n",
         "        q = _question(question)\n        p = _args(url, method, profile, level)\n"
         "        if level != \"exact\":\n"
         "            _fail(\"judge needs level exact: under digits the numbers the model reads are the leader's (F-E1)\")\n"
         "        res = gle_capture_consensus(url, method, p, level)\n"),
        ("            v = {\"status\": \"UNAVAILABLE\", \"answer\": \"UNKNOWN\", \"digest\": \"\", \"flags\": []}\n        else:\n",
         "            v = {\"status\": \"UNAVAILABLE\", \"answer\": \"UNKNOWN\", \"digest\": \"\", \"flags\": []}\n"
         "        elif _too_long(_text_of(res), rec[\"truncated\"]):\n"
         "            v = {\"status\": \"EVIDENCE_TOO_LONG\", \"answer\": \"UNKNOWN\", \"digest\": \"\", \"flags\": []}\n"
         "        else:\n"),
        ("        if orig.get(\"kind\") != \"verdict\":\n            _fail(\"not a verdict\")\n",
         "        if orig.get(\"kind\") != \"verdict\":\n            _fail(\"not a verdict\")\n"
         "        if orig.get(\"appeal_id\"):\n"
         "            _fail(\"this verdict was already appealed on verified evidence: entry %d (F-E6)\" % orig[\"appeal_id\"])\n"),
        ("        i = self._store(entry)\n        entry[\"id\"] = i\n        return entry\n\n    @gl.public.write\n    def recheck(",
         "        i = self._store(entry)\n        entry[\"id\"] = i\n"
         "        if chk[\"ok\"]:\n"
         "            orig[\"appeal_id\"] = i                                  # F-E6: one verified appeal per verdict\n"
         "            self.entries[u256(int(verdict_id))] = json.dumps(orig, sort_keys=True)\n"
         "        return entry\n\n    @gl.public.write\n    def recheck("),
    ],
}

# library + source -> contract, the way each integration's build.py does it
BUILDS = {
    "glgov_indexed_clauses.py": ("src_indexed_clauses.py", ["glgov.py"], "# @@GLGOV@@", "\n\n\n"),
    "glrwa_reserve_covenant.py": ("src_reserve_covenant.py", ["glrwa.py"], "# @@GLRWA@@", "\n\n\n"),
    "glsports_fan_pool.py": ("src_fan_pool.py", ["glsports.py"], "# @@GLSPORTS@@", "\n\n\n"),
    "glevidence_evidence_court.py": ("src_evidence_court.py", ["glshield.py", "glevidence.py"], "# @@GLEVIDENCE@@", "\n\n\n"),
}
DIFFS = {"glgov.diff": ["glgov.py", "src_indexed_clauses.py"], "glrwa.diff": ["glrwa.py", "src_reserve_covenant.py"],
         "glsports.diff": ["glsports.py"], "glevidence.diff": ["glevidence.py", "src_evidence_court.py"]}
UPSTREAM = {"glgov.py": "integrations/glgov/glgov.py", "src_indexed_clauses.py": "integrations/glgov/src/indexed_clauses.py",
            "glrwa.py": "integrations/glrwa/glrwa.py", "src_reserve_covenant.py": "integrations/glrwa/src/reserve_covenant.py",
            "glsports.py": "integrations/glsports/glsports.py", "glevidence.py": "integrations/glevidence/glevidence.py",
            "src_evidence_court.py": "integrations/glevidence/src/evidence_court.py"}


def inline(files: dict) -> dict:
    """{library/source name: text} -> {contract name: built text}."""
    out = {}
    for contract, (src, libs, mark, sep) in BUILDS.items():
        lib = sep.join(files[x].strip() for x in libs)
        text = files[src]
        assert text.count(mark) == 1
        out[contract] = text.replace(mark, lib)
    return out


def build() -> dict:
    out = {}
    for name, edits in EDITS.items():
        text = (T / name).read_text()
        for old, new in edits:
            assert text.count(old) == 1, (name, old[:60])
            text = text.replace(old, new)
        out["src/" + name] = text
    for name in ("glshield.py", "src_fan_pool.py"):
        out["src/" + name] = (T / name).read_text()
    out.update(inline({k[4:]: v for k, v in out.items()}))
    diffs = {}
    for dname, files in DIFFS.items():
        lines = []
        for f in files:
            a = (T / f).read_text().splitlines(keepends=True)
            b = out["src/" + f].splitlines(keepends=True)
            lines += difflib.unified_diff(a, b, "a/" + UPSTREAM[f], "b/" + UPSTREAM[f], n=3)
        diffs[dname] = "".join(lines)
    return out, diffs


def main(check: bool) -> int:
    out, diffs = build()
    bad = 0
    for rel, text in list(out.items()):
        path = P / rel
        if check:
            if not path.exists() or path.read_text() != text:
                print("out of date:", path.relative_to(ROOT)); bad += 1
        else:
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(text)
    for name, text in diffs.items():
        path = D / name
        if check:
            if not path.exists() or path.read_text() != text:
                print("out of date:", path.relative_to(ROOT)); bad += 1
        else:
            path.write_text(text)
    if not check:
        print("wrote", len(out), "patched files and", len(diffs), "diffs")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main("--check" in sys.argv))
