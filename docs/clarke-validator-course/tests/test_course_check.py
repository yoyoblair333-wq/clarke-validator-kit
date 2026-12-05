#!/usr/bin/env python3
"""Tests for course-check.sh against a fake host (standard library only).

    python3 tests/test_course_check.py        # or: python3 -m unittest discover tests

The negative controls are the ones fixed in PREREG.md:
  * on a fresh host every module fails;
  * on a fully set-up host every module passes;
  * each break drill in LAB.md flips exactly the module it names, and its fix flips it back;
  * nothing under the fake root changes, and no fake command is called with a changing verb.
"""
import os
import re
import shutil
import subprocess
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import fakehost as fh  # noqa: E402

ALL = {m: "PASS" for m in range(1, 9)}
CHANGING = {"start", "stop", "restart", "reload", "enable", "disable", "mask", "unmask", "allow",
            "deny", "delete", "reset", "install", "remove", "rm", "kill", "set-interpreter",
            "--set-interpreter", "deposit", "validator-deposit", "validator-join", "create", "import",
            "up", "down", "pause", "unpause", "--force"}


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="course-check-")

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def host(self, state, name="h"):
        return fh.Host(os.path.join(self.tmp, name), state).build()

    def check(self, host, *args, env=None):
        """Run course-check and assert the read-only rules every time."""
        before = host.snapshot()
        p = host.run(*args, env=env)
        self.assertEqual(before, host.snapshot(), "course-check changed the fake root")
        for c in host.calls():
            bad = CHANGING.intersection(c["args"])
            self.assertFalse(bad, "changing call %r" % c)
            if c["cmd"] == "genlayer":
                self.assertNotIn(host.root, c["home"])
                self.assertFalse(os.path.exists(c["home"]), "temporary CLI HOME was not removed")
        self.assertNotIn(fh.SECRET, p.stdout + p.stderr)
        self.assertEqual(p.stderr, "", p.stderr)
        return p


class NegativeControls(Base):
    def test_fresh_host_every_module_fails(self):
        h = self.host(fh.fresh_state())
        p = self.check(h)
        self.assertEqual(fh.verdicts(p.stdout), {m: "FAIL" for m in range(1, 9)}, p.stdout)
        self.assertEqual(p.returncode, 1)

    def test_full_host_every_module_passes(self):
        h = self.host(fh.full_state())
        p = self.check(h)
        self.assertEqual(fh.verdicts(p.stdout), ALL, p.stdout)
        self.assertEqual(p.returncode, 0)
        self.assertTrue(p.stdout.rstrip().endswith(
            "Summary: 8 of 8 modules pass (0 fail, 0 skipped).\nNothing on this server was changed."))

    def test_each_module_alone_ends_with_its_verdict_line(self):
        h = self.host(fh.full_state())
        for m in range(1, 9):
            p = self.check(h, "--module", str(m))
            self.assertEqual(p.stdout.rstrip().splitlines()[-1], "=> Module %d: PASS" % m)


class Drills(Base):
    """Each drill: full host -> break -> exactly one module fails -> fix -> all pass."""

    def flip(self, mutate, expect_module, env=None, fix_env=None):
        broken = fh.full_state()
        mutate(broken)
        h = self.host(broken, "broken")
        got = fh.verdicts(self.check(h, env=env).stdout)
        want = dict(ALL)
        want[expect_module] = "FAIL"
        self.assertEqual(got, want)
        fixed = self.host(fh.full_state(), "fixed")
        self.assertEqual(fh.verdicts(self.check(fixed, env=fix_env).stdout), ALL)
        return h

    def test_drill1_stale_interpreter_on_a_copy(self):
        h = self.host(fh.full_state())
        copy = os.path.join(self.tmp, "drill", "genvm-modules")
        os.makedirs(os.path.dirname(copy))
        fh.elf_with_interp(copy, "/nonexistent/ld-musl-x86_64.so.1")
        p = self.check(h, env={"COURSE_GENVM_BIN": copy})
        want = dict(ALL)
        want[5] = "FAIL"
        self.assertEqual(fh.verdicts(p.stdout), want)
        self.assertIn("interpreter path is stale: /nonexistent/ld-musl-x86_64.so.1", p.stdout)
        fh.elf_with_interp(copy, fh.GOOD_INTERP)
        p = self.check(h, env={"COURSE_GENVM_BIN": copy})
        self.assertEqual(fh.verdicts(p.stdout), ALL)

    def test_drill1_stale_interpreter_installed_binary(self):
        self.flip(lambda s: s.update(interp="/lib/ld-musl-x86_64.so.1"), 5)

    def test_drill2_patchelf_missing(self):
        h = self.flip(lambda s: s.update(patchelf=False), 5)
        self.assertIn("neither patchelf nor the musl loader", h.run().stdout)

    def test_drill2_with_musl_flips_nothing(self):
        s = fh.full_state()
        s.update(patchelf=False, musl=True)
        self.assertEqual(fh.verdicts(self.check(self.host(s)).stdout), ALL)

    def test_drill3_webdriver_stopped(self):
        self.flip(lambda s: s["doctor"].update({"webdriver.health": "fail"}), 8)

    def test_drill4_401_in_the_log(self):
        h = self.flip(lambda s: s.update(journal=fh.JOURNAL_OK + "ERR ws dial: 401 Unauthorized\n"), 7)
        self.assertIn("1 journal line(s) with '401 Unauthorized'", h.run().stdout)

    def test_drill7_ufw_rule_removed_with_alloy(self):
        def mutate(s):
            s["ufw"] = fh.UFW_NO_9153
            s["doctor"]["mon.metrics_path"] = "fail"
        self.flip(mutate, 8)

    def test_drill8_node_stopped(self):
        def mutate(s):
            s["systemd"].update(active="inactive", since="")
            s["doctor"].update({"node.running": "fail", "node.logs": "skip", "rpc.local": "fail",
                                "ops.health": "fail", "ops.metrics": "fail", "node.sync": "skip"})
        self.flip(mutate, 7)


class Checks(Base):
    def test_offline_skips_module4_and_never_calls_the_cli(self):
        h = self.host(fh.full_state())
        p = self.check(h, "--offline")
        want = dict(ALL)
        want[4] = "SKIP"
        self.assertEqual(fh.verdicts(p.stdout), want)
        self.assertFalse([c for c in h.calls() if c["cmd"] == "genlayer"])
        self.assertEqual(p.returncode, 0)

    def test_stake_below_minimum_is_a_warning(self):
        s = fh.full_state()
        s["chain"]["vStake"] = "50 GEN"
        p = self.check(self.host(s), "--module", "4")
        self.assertIn("[WARN] self-stake 50 GEN is below 42000 GEN", p.stdout)
        self.assertEqual(fh.verdicts(p.stdout), {4: "PASS"})

    def test_zero_stake_fails(self):
        s = fh.full_state()
        s["chain"]["vStake"] = "0.0 GEN"
        self.assertEqual(fh.verdicts(self.check(self.host(s), "--module", "4").stdout), {4: "FAIL"})

    def test_wrong_operator_on_chain_fails(self):
        s = fh.full_state()
        s["chain"]["operator"] = "0x" + "4" * 40
        p = self.check(self.host(s), "--module", "4")
        self.assertIn("chain operator 0x4444...4444 differs", p.stdout)
        self.assertEqual(fh.verdicts(p.stdout), {4: "FAIL"})

    def test_banned_fails(self):
        s = fh.full_state()
        s["chain"]["banned"] = "7"
        self.assertEqual(fh.verdicts(self.check(self.host(s), "--module", "4").stdout), {4: "FAIL"})

    def test_flaky_chain_read_is_retried(self):
        s = fh.full_state()
        s["chain_flaky"] = 2
        p = self.check(self.host(s), "--module", "4")
        self.assertEqual(fh.verdicts(p.stdout), {4: "PASS"})

    def test_chain_read_failing_three_times_fails_with_the_error(self):
        s = fh.full_state()
        s["chain_flaky"] = 3
        p = self.check(self.host(s), "--module", "4")
        self.assertIn("after 3 tries (last error: RPC error: rate limited)", p.stdout)
        self.assertEqual(fh.verdicts(p.stdout), {4: "FAIL"})

    def test_text_before_the_json_is_skipped(self):
        s = fh.full_state()
        s["chain_preamble"] = "Fetching validator info {network: testnet-clarke}\n"
        self.assertEqual(fh.verdicts(self.check(self.host(s), "--module", "4").stdout), {4: "PASS"})

    def test_pre_kit_monitor_without_saved_address_is_a_warning(self):
        s = fh.full_state()
        s["gl_validator_file"] = False
        s["monitor_script"] = "#!/bin/bash\nV=0x%s\n" % ("c" * 40)
        p = self.check(self.host(s), "--module", "1")
        self.assertIn("[WARN] /root/.gl-validator is missing; your phone monitor predates the kit", p.stdout)
        self.assertEqual(fh.verdicts(p.stdout), {1: "PASS"})

    def test_kit_monitor_without_saved_address_fails(self):
        s = fh.full_state()
        s["gl_validator_file"] = False
        s["monitor_script"] = "#!/bin/bash\nV=$(cat /root/.gl-validator)\n"
        self.assertEqual(fh.verdicts(self.check(self.host(s), "--module", "1").stdout), {1: "FAIL"})

    def test_old_cli_fails(self):
        s = fh.full_state()
        s["cli_version"] = "0.39.9"
        self.assertEqual(fh.verdicts(self.check(self.host(s), "--module", "3").stdout), {3: "FAIL"})

    def test_password_file_readable_by_others_fails(self):
        s = fh.full_state()
        s["password_file_mode"] = 0o644
        p = self.check(self.host(s), "--module", "6")
        self.assertIn("owner-password.txt in /root can be read by others (mode 644)", p.stdout)
        self.assertEqual(fh.verdicts(p.stdout), {6: "FAIL"})

    def test_operator_not_imported_fails(self):
        s = fh.full_state()
        s["node_keystore"] = False
        self.assertEqual(fh.verdicts(self.check(self.host(s), "--module", "6").stdout), {6: "FAIL"})

    def test_doctor_warning_on_required_check_fails(self):
        s = fh.full_state()
        s["doctor"]["webdriver.watchdog"] = "warn"
        p = self.check(self.host(s), "--module", "8")
        self.assertIn("required for this course", p.stdout)
        self.assertEqual(fh.verdicts(p.stdout), {8: "FAIL"})

    def test_doctor_warning_on_advisory_check_passes(self):
        s = fh.full_state()
        s["doctor"].update({"mon.alloy": "warn", "mon.metrics_path": "warn", "host.cpu": "warn"})
        p = self.check(self.host(s), "--module", "2,8")
        self.assertEqual(fh.verdicts(p.stdout), {2: "PASS", 8: "PASS"})

    def test_no_doctor_turns_its_checks_into_skips(self):
        p = self.check(self.host(fh.full_state()), "--no-doctor", "--module", "7")
        self.assertIn("[SKIP] glv-doctor check node.running (skipped: --no-doctor)", p.stdout)

    def test_addresses_are_shortened(self):
        p = self.check(self.host(fh.full_state()))
        self.assertNotIn(fh.VALIDATOR, p.stdout)
        self.assertNotIn(fh.OPERATOR, p.stdout)
        self.assertIn("0x1111...1111", p.stdout)

    def test_usage_errors(self):
        h = self.host(fh.full_state())
        for args in (["--module", "9"], ["--bogus"], ["--module"]):
            self.assertEqual(h.run(*args).returncode, 2, args)


class Static(unittest.TestCase):
    def setUp(self):
        with open(fh.SCRIPT) as f:
            self.src = f.read()

    def test_every_doctor_id_exists_in_glv_doctor(self):
        with open(os.path.join(fh.KIT, "tools", "glv-doctor", "glv_doctor.py")) as f:
            real = set(re.findall(r'Result\("([a-z_.]+)"', f.read()))
        used = set(re.findall(r"^\s*doc ([a-z_.]+) (?:required|advisory)$", self.src, re.M))
        self.assertEqual(len(used), 22)
        self.assertFalse(used - real, used - real)
        self.assertTrue(set(fh.DOCTOR_IDS) <= real)

    def test_script_has_no_changing_commands(self):
        code = "\n".join(l for l in self.src.splitlines() if not l.lstrip().startswith("#"))
        code = re.sub(r'"[^"\n]*"', '""', code)   # messages and fix hints are text, not commands
        code = re.sub(r"'[^'\n]*'", "''", code)
        code = re.sub(r"\s#\s.*", "", code)
        patterns = (r"\bsystemctl (start|stop|restart|enable|disable|mask)\b", r"\bufw (allow|delete|enable|disable)\b",
                    r"\bdocker (restart|stop|start|compose|pause|rm)\b", r"\bapt-get\b", r"\bchmod\b",
                    r"\bpatchelf\b(?! >)", r"\bmv\b", r"\bcp\b", r"\btouch\b", r"\bmkdir\b",
                    r"(?<![0-9&<=-])>>?\s*(?!/dev/null)(?!&)[^\s)]", r"\btee\b", r"\bsed -i\b", r"\bcurl\b")
        for sample in ("echo x > /tmp/f", "systemctl restart genlayer-node", "ufw allow 22",
                       "docker restart genlayer-node-webdriver", "cp a b", "printf x >> f"):
            self.assertTrue(any(re.search(b, sample) for b in patterns), sample)   # the net catches
        for bad in patterns:
            self.assertIsNone(re.search(bad, code, re.M), bad)
        self.assertEqual(code.count("rm -rf"), 1)   # only the temporary CLI HOME

    def test_shellcheck(self):
        sc = shutil.which("shellcheck")
        if not sc:
            self.skipTest("shellcheck is not installed")
        p = subprocess.run([sc, "-x", fh.SCRIPT], stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
        self.assertEqual(p.returncode, 0, p.stdout)


class RealDoctorContract(unittest.TestCase):
    """Run the kit's real glv-doctor through course-check on this machine. The verdicts depend
    on the machine, so only the contract is checked: the JSON is read and every id is found."""

    def test_real_glv_doctor_output_is_understood(self):
        env = {"PATH": os.environ.get("PATH", "/usr/bin:/bin"), "HOME": os.environ.get("HOME", "/root")}
        p = subprocess.run(["bash", fh.SCRIPT, "--offline", "--module", "2,5,6,7,8"], env=env,
                           stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, timeout=180)
        self.assertNotIn("did not return JSON", p.stdout)
        self.assertNotIn("glv-doctor has no check called", p.stdout)
        self.assertNotIn("glv-doctor not found", p.stdout)
        self.assertEqual(len(re.findall(r"\(glv-doctor [a-z_.]+", p.stdout)), 22, p.stdout)


if __name__ == "__main__":
    unittest.main(verbosity=2)
