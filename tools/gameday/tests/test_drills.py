import copy
import io
import json
import os

import pytest

from conftest import Clock, gd

CHAOS_EXAMPLES = os.path.join(gd.KIT, "tools", "chaos", "examples")


def load_example(name):
    with open(os.path.join(CHAOS_EXAMPLES, name)) as fh:
        return json.load(fh)


# ------------------------------------------------------------------ drill catalogue

def test_catalogue_is_complete():
    drills = gd.load_drills()
    tt = [d for d in drills.values() if d["type"] == "tabletop"]
    tech = [d for d in drills.values() if d["type"] == "technical"]
    assert len(tt) == 8 and len(tech) >= 8
    playbooks = set(gd.playbook_names())
    assert len(playbooks) == 8
    # every playbook has a tabletop drill
    assert {d["playbook"] for d in tt} == playbooks
    for d in drills.values():
        assert d["playbook"] in playbooks, d["id"]
        assert d["expected_actions"], d["id"]
        assert d.get("severity", "").startswith("SEV"), d["id"]


@pytest.mark.parametrize("d", [d for d in gd.load_drills().values() if d["type"] == "tabletop"], ids=lambda d: d["id"])
def test_tabletop_shape(d):
    times = [i["at_min"] for i in d["injects"]]
    assert len(times) >= 4 and times == sorted(times) and times[0] == 0
    t = d["targets"]
    assert 0 < t["detect_min"] < t["mitigate_min"]
    assert all(i.get("ask") for i in d["injects"])


@pytest.mark.parametrize("d", [d for d in gd.load_drills().values() if d["type"] == "technical"], ids=lambda d: d["id"])
def test_technical_drills_use_real_chaos_experiments(d):
    assert os.path.exists(os.path.join(gd.KIT, "tools", "chaos", "experiments", d["experiment"] + ".yaml"))


# ------------------------------------------------------------------ scoring

def test_timing_points_curve():
    assert gd._timing_points(None, 5, 40) == 0
    assert gd._timing_points(3, 5, 40) == 40
    assert gd._timing_points(5, 5, 40) == 40
    assert gd._timing_points(10, 5, 40) == 20
    assert gd._timing_points(15, 5, 40) == 0
    assert gd._timing_points(99, 5, 40) == 0


def test_grade_bands():
    assert gd.grade(100) == "Strong" and gd.grade(85) == "Strong"
    assert gd.grade(70) == "Solid" and gd.grade(50) == "Developing" and gd.grade(10) == "Keep practising"


def test_score_chaos_live_report():
    s = gd.score_chaos(load_example("simulated-webdriver-stop.json"))
    assert s["scored"] is True
    assert s["parts"]["detect"] == 40.0          # 310 s against a 360 s target
    assert 39 < s["parts"]["mitigate"] < 40      # 430 s outage against 420 s
    assert s["parts"]["hygiene"] == 20.0         # clean rollback, low strike risk
    assert s["verdict"] == "FAIL" and s["grade"] == "Strong"


def test_score_chaos_dry_run_is_readiness_only():
    s = gd.score_chaos({"tool": "glv-chaos", "mode": "dry-run",
                        "result": {"verdict": "DRY_RUN", "would_refuse": ["epoch"]}})
    assert s["scored"] is False and s["readiness"] == "blocked" and s["would_refuse"] == ["epoch"]
    s = gd.score_chaos({"tool": "glv-chaos", "mode": "dry-run", "result": {"would_refuse": []}})
    assert s["readiness"] == "ready"


def test_score_chaos_penalises_dirty_rollback_and_elevated_risk():
    rep = copy.deepcopy(load_example("simulated-webdriver-stop.json"))
    rep["rollback"]["clean"] = False
    rep["result"]["strike_risk"]["level"] = "elevated"
    rep["result"]["time_to_detect_s"] = None
    s = gd.score_chaos(rep)
    assert s["parts"]["hygiene"] == 0 and s["parts"]["detect"] == 0
    assert any("NO" in n for n in s["notes"])


# ------------------------------------------------------------------ tabletop engine

def run_tt(world, script, drill="tt-llm-429-storm"):
    host = gd.SimHost(copy.deepcopy(world), clock=Clock(step=30))
    out = io.StringIO()
    args = gd.parse_args(["--record-dir", "/var/lib/glv-gameday", "drill", "run", drill, "--team", "alice, bob"])
    code = gd.cmd_drill_run(args, host, io.StringIO(script), out)
    return code, out.getvalue(), host


def saved(host, suffix):
    return [v for k, v in host.written.items() if k.endswith(suffix)][0]


def test_tabletop_perfect_run(world):
    # detect at the first inject (T+0), mitigate at the third (T+6), all 5 actions yes
    script = "d\n\n\nm\nn reordered chain to provider B\nq\n" + "y\n" * 5
    code, out, host = run_tt(world, script)
    rec = json.loads(saved(host, ".json"))
    assert rec["detected_at_min"] == 0 and rec["mitigated_at_min"] == 6
    assert rec["score"]["points"] == 100 and rec["score"]["grade"] == "Strong"
    assert any(e["event"] == "note" and "reordered" in e["detail"] for e in rec["events"])
    assert rec["_note"].startswith("SIMULATED")
    aar = saved(host, ".aar.md")
    assert "{{" not in aar and "100" in aar and "alice, bob" in aar and "Timeline" in aar


def test_tabletop_slow_team_scores_lower_and_lists_what_to_practise(world):
    # Enter through injects; detect at T+10 (4th), mitigate at T+25 (6th); 2 of 5 actions
    script = "\n\n\nd\n\n\nm\nq\n" + "y\nn\nn\ny\nn\n"
    code, out, host = run_tt(world, script)
    rec = json.loads(saved(host, ".json"))
    s = rec["score"]
    assert rec["detected_at_min"] == 10 and rec["mitigated_at_min"] == 25
    assert s["parts"]["detect"] == 20.0      # target 5, actual 10
    assert s["parts"]["mitigate"] == 35.0    # target 20, actual 25: 40 * (1 - 5/40)
    assert s["parts"]["actions"] == 8.0
    assert len(s["missed_actions"]) == 3
    assert "to practise:" in out


def test_tabletop_mitigation_implies_detection(world):
    code, out, host = run_tt(world, "\nm\nq\n" + "n\n" * 5)
    rec = json.loads(saved(host, ".json"))
    assert rec["detected_at_min"] == 3 and rec["mitigated_at_min"] == 3


def test_tabletop_eof_ends_cleanly(world):
    code, out, host = run_tt(world, "")
    rec = json.loads(saved(host, ".json"))
    assert rec["detected_at_min"] is None and rec["score"]["points"] == 0
    assert code == 0


def test_every_tabletop_runs(world):
    for d in [d for d in gd.load_drills().values() if d["type"] == "tabletop"]:
        code, out, host = run_tt(world, "d\nm\nq\n" + "y\n" * 10, drill=d["id"])
        assert code == 0
        assert json.loads(saved(host, ".json"))["score"]["parts"]["detect"] == 40


# ------------------------------------------------------------------ technical drills via glv-chaos

def run_tech(world, *extra):
    host = gd.SimHost(copy.deepcopy(world), clock=Clock())
    out = io.StringIO()
    args = gd.parse_args(["--record-dir", "/var/lib/glv-gameday", "drill", "run", "tech-llm-provider-down"] + list(extra))
    code = gd.cmd_drill_run(args, host, io.StringIO(), out)
    return code, out.getvalue(), host


def test_technical_drill_is_a_dry_run_by_default(world):
    world["chaos_would_refuse"] = ["epoch"]
    code, out, host = run_tech(world)
    chaos_calls = [a for a in host.log if len(a) > 1 and a[1] == gd.CHAOS]
    assert chaos_calls and "--i-understand" not in chaos_calls[0]
    assert chaos_calls[0][2:4] == ["run", "llm-provider-down"]
    rec = json.loads([v for k, v in host.written.items() if k.endswith("tech-llm-provider-down.json")][0])
    assert rec["live"] is False
    assert rec["score"]["scored"] is False and rec["score"]["would_refuse"] == ["epoch"]
    assert "Dry run of glv-chaos" in out


def test_technical_drill_live_passes_consent_and_scores(world):
    code, out, host = run_tech(world, "--live")
    chaos_calls = [a for a in host.log if len(a) > 1 and a[1] == gd.CHAOS]
    assert "--i-understand" in chaos_calls[0] and "--markdown" in chaos_calls[0]
    rec = json.loads([v for k, v in host.written.items() if k.endswith("tech-llm-provider-down.json")][0])
    assert rec["live"] is True and rec["score"]["scored"] is True
    assert "Score:" in out


def test_drill_score_command_on_chaos_report(world):
    host = gd.SimHost(copy.deepcopy(world))
    host.w["files"]["/tmp/r.json"] = json.dumps(load_example("simulated-webdriver-stop.json"))
    out = io.StringIO()
    args = gd.parse_args(["drill", "score", "/tmp/r.json", "--json"])
    assert gd.cmd_drill_score(args, host, out) == 0
    assert '"points"' in out.getvalue()


def test_aar_command(world):
    code, out, host = run_tt(world, "d\nm\nq\n" + "y\n" * 5)
    path = [k for k in host.written if k.endswith(".json")][0]
    out2 = io.StringIO()
    args = gd.parse_args(["aar", path])
    assert gd.cmd_aar(args, host, out2) == 0
    assert out2.getvalue().startswith("# After-action report:")


def test_recorded_drill_satisfies_go_live_gate(world):
    code, out, host = run_tt(world, "d\nm\nq\n" + "y\n" * 5)
    name = os.path.basename([k for k in host.written if k.endswith(".json")][0])
    world["dirs"]["/var/lib/glv-gameday"] = [name]
    world["modes"]["/var/lib/glv-gameday/" + name] = "600"
    from conftest import by_id, launch
    rec, *_ = launch(world)
    assert by_id(rec)["golive.drill"]["status"] == "pass"


def test_drill_list_and_show():
    out = io.StringIO()
    gd.main(["drill", "list"], out=out)
    assert "tt-key-compromise" in out.getvalue() and "tech-node-restart" in out.getvalue()
    out = io.StringIO()
    gd.main(["drill", "show", "tt-bad-upgrade"], out=out)
    assert "T+0" in out.getvalue() and "Expected actions" in out.getvalue()
    out = io.StringIO()
    gd.main(["drill", "show", "tech-disk-fill-critical"], out=out)
    assert "glv_chaos.py run disk-fill-critical" in out.getvalue()
