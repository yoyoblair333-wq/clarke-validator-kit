"""cvr.py offline: manifests, claim extraction, receipt and result parsing."""
import hashlib
import json
import os
import shutil

import pytest

import cvr

KIT = cvr.KIT


class TestManifest:
    def test_root_rule_is_the_sorted_line_hash(self):
        es = [{"path": "b", "size": 2, "sha256": "2" * 64}, {"path": "a", "size": 1, "sha256": "1" * 64}]
        want = hashlib.sha256(("1" * 64 + "  1  a\n" + "2" * 64 + "  2  b\n").encode()).hexdigest()
        assert cvr.manifest_root(es) == want == cvr.manifest_root(list(reversed(es)))

    def test_real_study_manifest_hashes_every_file(self):
        m = cvr.build_manifest(os.path.join(KIT, "research", "three-strikes"))
        assert m["file_count"] == len(m["files"]) >= 2 and m["study"] == "research/three-strikes"
        for e in m["files"]:
            p = os.path.join(KIT, e["path"])
            assert e["sha256"] == hashlib.sha256(open(p, "rb").read()).hexdigest() and e["size"] == os.path.getsize(p)
        assert m["root_sha256"] == cvr.manifest_root(m["files"])

    def test_one_changed_byte_changes_the_root(self, tmp_path, monkeypatch):
        d = tmp_path / "research" / "toy"
        (d / "data").mkdir(parents=True)
        (d / "README.md").write_text("12 things\n")
        (d / "data" / "s.json").write_text('{"n": 12}')
        monkeypatch.setattr(cvr, "KIT", str(tmp_path))
        files = cvr.study_files(str(d), tracked_only=False)
        r1 = cvr.build_manifest(str(d), files)["root_sha256"]
        (d / "data" / "s.json").write_text('{"n": 13}')
        assert cvr.build_manifest(str(d), files)["root_sha256"] != r1

    def test_saved_manifests_match_their_commit(self):
        """Each saved (and anchored) manifest is reproduced from the files at its recorded commit."""
        import subprocess
        for n in sorted(os.listdir(os.path.join(cvr.DATA, "manifests"))):
            m = json.load(open(os.path.join(cvr.DATA, "manifests", n)))
            es = []
            for e in m["files"]:
                b = subprocess.run(["git", "show", f"{m['commit']}:{e['path']}"], cwd=KIT, capture_output=True, check=True).stdout
                es.append({"path": e["path"], "size": len(b), "sha256": hashlib.sha256(b).hexdigest()})
            assert es == m["files"] and cvr.manifest_root(es) == m["root_sha256"], n


class TestExtract:
    def test_numbers(self):
        assert cvr.numbers("4,945 rounds, 0.520% and v0.6.1 and #12") == ["4945", "0.52"]
        assert [n for n in ["4945", "2026", "12", "0.5"] if cvr.interesting(n)] == ["4945", "0.5"]

    def test_three_strikes_headline_is_found_with_its_source(self):
        cl = cvr.extract_claims(os.path.join(KIT, "research", "three-strikes"))
        hit = [c for c in cl if "441" in c["numbers_matched"]]
        assert hit and hit[0]["source_file"] == "research/three-strikes/data/stats.json"
        assert all(hit[0]["where"]["441"])

    def test_linked_data_of_another_study_is_a_candidate(self):
        cl = cvr.extract_claims(os.path.join(KIT, "research", "reveal-timing"))
        assert 1 <= len(cl) <= 3
        assert any(c["source_file"].startswith("research/full-history/") or "reveal-timing" in c["source_file"] for c in cl)

    def test_every_claim_cites_a_line_of_its_readme(self):
        for st in ("bradbury-consensus", "studio-validators", "idleness-bans"):
            for c in cvr.extract_claims(os.path.join(KIT, "research", st)):
                lines = open(os.path.join(KIT, c["readme"])).read().splitlines()
                assert c["numbers_matched"][0] in cvr.numbers(lines[c["readme_line"] - 1])
                assert len(c["claim"]) <= 300

    def test_claims_json_numbers_are_in_their_readme_line(self):
        for c in json.load(open(os.path.join(cvr.DATA, "claims.json")))["claims"]:
            if not c["expected"]:
                continue
            line = open(os.path.join(KIT, c["readme_path"])).read().splitlines()[c["readme_line"] - 1]
            nums = [n for n in cvr.numbers(c["claim"]) if cvr.interesting(n)]
            missing = [n for n in nums if n not in cvr.numbers(line)]
            assert not missing, (c["id"], missing)


RECEIPT = {
    "result_name": "MAJORITY_AGREE", "status_name": "ACCEPTED",
    "consensus_data": {
        "leader_receipt": [{"execution_result": "SUCCESS", "result": {"payload": {"readable":
            '{"id": 3, "supported": false, "value_found": "4945", "data_sha256": "ab", "literal_data": {"all_present": false}}'}},
            "node_config": {"primary_model": {"model": "m1"}}}],
        "votes": {"0xAA": "agree", "0xBB": "agree", "0xCC": "idle"},
        "validators": [{"node_config": {"address": "0xBB", "primary_model": {"model": "m2", "provider": "p"}},
                        "vote": "agree", "execution_result": "SUCCESS"}]},
    "data": {"contract_address": "0xC0"}}


class TestReceipts:
    def test_parse_receipt(self):
        s = cvr.parse_receipt(RECEIPT)
        assert s["result"] == "MAJORITY_AGREE" and s["leader_model"] == "m1" and s["contract_address"] == "0xC0"
        assert s["votes"] == {"0xaa": "agree", "0xbb": "agree", "0xcc": "idle"}
        assert s["validators"][0]["model"] == "m2"
        assert cvr.returned_record(s)["supported"] is False

    def test_python_repr_payload_is_read(self):
        assert cvr.returned_record({"returned": "{'supported': True, 'value_found': '1'}"})["supported"] is True
        assert cvr.returned_record({"returned": "not a record"}) is None

    def test_results_from_a_run(self, tmp_path):
        claims = {"claims": [
            {"id": "C01", "study": "research/a", "claim": "12 x", "data_path": "d", "readme_path": "r", "expected": True},
            {"id": "F01", "study": "research/b", "claim": "13 x", "data_path": "d", "readme_path": "r", "expected": False}]}
        s1 = dict(cvr.parse_receipt(RECEIPT), claim_id="C01", tx="0x1")
        s1["returned"] = json.dumps({"supported": True, "value_found": "12", "literal_data": {"all_present": True}})
        s2 = dict(cvr.parse_receipt(RECEIPT), claim_id="F01", tx="0x2")
        run = {"steps": [{"name": "deploy", "tx": "0x0"}, s1, s2], "contract": "0xC0", "ref": "abc"}
        (tmp_path / "run.json").write_text(json.dumps(run))
        (tmp_path / "claims.json").write_text(json.dumps(claims))
        old = cvr.DATA
        cvr.DATA = str(tmp_path / "out")
        try:
            rows, summ = cvr.results(str(tmp_path / "run.json"), str(tmp_path / "claims.json"))
        finally:
            cvr.DATA = old
        assert summ["true_confirmed"] == 1 and summ["false_rejected"] == 1 and summ["transactions_sent"] == 3
        assert summ["final_round_votes"] == {"total": 6, "agree": 4, "disagree": 0, "timeout": 0, "idle": 2}
        assert summ["split_claims"] == [] and summ["claims_without_any_dissent"] == ["C01", "F01"]
        assert [r["correct"] for r in rows] == [True, True]
        assert (tmp_path / "out" / "results.csv").exists()

    def test_round_history_drives_dissent_and_leader_counts(self, tmp_path):
        claims = {"claims": [{"id": "C01", "study": "research/a", "claim": "12 x", "data_path": "d", "readme_path": "r",
                              "expected": True}]}
        s1 = dict(cvr.parse_receipt(RECEIPT), claim_id="C01", tx="0x1", result="MAJORITY_DISAGREE")
        seats = lambda votes: [{"mode": "leader", "vote": None, "model": "m1", "address": "0xaa"}] + [
            {"mode": "validator", "vote": v, "model": "policy:prd-m" + str(i), "address": "0xaa" if i == 0 else f"0x{i}"}
            for i, v in enumerate(votes)]
        hist = {"transactions": [{"name": "claim_C01", "claim_id": "C01", "kind": "claim", "tx": "0x1",
                                  "final_status": "UNDETERMINED", "rounds_count": 2, "rounds": [
            {"round": "Leader Rotation", "leader_verdict": {"supported": True}, "seats": seats(["disagree", "agree", "disagree"])},
            {"round": "Undetermined", "leader_verdict": {"supported": False}, "seats": seats(["agree", "timeout", "idle"])}]}]}
        (tmp_path / "run.json").write_text(json.dumps({"steps": [s1]}))
        (tmp_path / "history.json").write_text(json.dumps(hist))
        (tmp_path / "claims.json").write_text(json.dumps(claims))
        old = cvr.DATA
        cvr.DATA = str(tmp_path / "out")
        try:
            rows, summ = cvr.results(str(tmp_path / "run.json"), str(tmp_path / "claims.json"))
        finally:
            cvr.DATA = old
        assert rows[0]["supported"] is None and rows[0]["rounds"] == 2 and rows[0]["dissent_votes_all_rounds"] == 3
        assert summ["true_confirmed"] == 0 and summ["not_determined"] == ["C01"] and summ["split_claims"] == ["C01"]
        lv = summ["leader_verdicts_all_rounds"]
        assert lv["total"] == 2 and lv["matches_expected"] == 1 and lv["own_node_disagreed"] == ["claim_C01 round 1"]
        assert summ["seat_votes_by_model_all_rounds"]["m0"] == {"disagree": 1, "agree": 1}

    def test_short_model_names(self):
        assert [cvr.short_model(m) for m in ("policy:prd-gpt-6.1-sol", "openai/gpt-6.1-sol", None)] == \
            ["gpt-6.1-sol", "gpt-6.1-sol", "(none)"]


class TestVerifier:
    def test_verifier_shares_no_code_with_the_producer(self):
        src = open(os.path.join(cvr.HERE, "verify.py")).read()
        imports = [l.strip() for l in src.splitlines() if l.strip().startswith(("import ", "from "))]
        assert imports and not any("cvr" in l or "claim_checker" in l or "genlayer" in l for l in imports)
        assert "exec(" not in src

    @pytest.mark.skipif(not os.path.exists(os.path.join(cvr.DATA, "live_run.json")), reason="no live run saved")
    def test_saved_run_verifies(self, capsys):
        import verify
        assert verify.main() == 0
