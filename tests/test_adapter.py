"""Claude Code adapter tests: simulated hook payloads (documented schema)
against temp projects. No live Claude Code session is exercised here."""
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from layer0.adapters.claude_code import (PolicyError, glob_match,
                                         handle_pre_tool_use, handle_stop,
                                         install_claude)

REPO = Path(__file__).resolve().parents[1]
GOOD_RECEIPT = {"task_id": "metering", "files_changed": ["src/metering.py"],
                "diff_summary": "fix", "commands_run": ["python3 -m unittest"],
                "exit_codes": [0], "artefacts": ["tests/test_metering.py"],
                "not_tested": ["invoice rendering"]}


def make_policy(**over):
    policy = {"mode": "enforce", "role": "worker", "task_id": "metering",
              "authorized_files": ["src/metering.py", "tests/**", "package-lock.json"],
              "hub_files": [], "human_approved_hub": False,
              "receipt_path": ".layer0/receipt.json", "receipt_required": True,
              "spawn": {"child_role": "worker", "depth": 2, "spent_usd": 0,
                        "budget_cap_usd": 50, "max_spawns": 5}}
    policy.update(over)
    return policy


class AdapterCase(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.root = Path(self._tmp.name)
        (self.root / "src").mkdir()
        (self.root / "src" / "metering.py").write_text("# metering\n")
        (self.root / "src" / "pricing.py").write_text("# pricing\n")
        self.write_policy(make_policy())

    def tearDown(self):
        self._tmp.cleanup()

    def write_policy(self, policy):
        path = self.root / ".layer0" / "policy.json"
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(policy))

    def pre(self, tool, tool_input):
        code, out = handle_pre_tool_use(
            {"cwd": str(self.root), "tool_name": tool, "tool_input": tool_input})
        self.assertEqual(code, 0)
        return out

    def write(self, rel, tool="Write"):
        return self.pre(tool, {"file_path": str(self.root / rel)})

    def bash(self, command):
        return self.pre("Bash", {"command": command})

    def stop(self):
        code, out = handle_stop({"cwd": str(self.root), "stop_hook_active": False})
        self.assertEqual(code, 0)
        return out

    def audit(self):
        path = self.root / ".layer0" / "audit.jsonl"
        if not path.is_file():
            return []
        return [json.loads(line) for line in path.read_text().splitlines() if line]

    def assertDenied(self, out, rule):
        self.assertIsNotNone(out)
        hook = out["hookSpecificOutput"]
        self.assertEqual(hook["hookEventName"], "PreToolUse")
        self.assertEqual(hook["permissionDecision"], "deny")
        self.assertIn(f"[layer0:{rule}]", hook["permissionDecisionReason"])

    def assertAllowed(self, out):
        # Never permissionDecision=allow: allowed = systemMessage only,
        # so the host's normal permission flow still applies.
        self.assertIsNotNone(out)
        self.assertNotIn("hookSpecificOutput", out)
        self.assertIn("[layer0] allowed", out["systemMessage"])


class WriteGate(AdapterCase):
    def test_allow_in_contract(self):
        self.assertAllowed(self.write("src/metering.py"))
        self.assertAllowed(self.write("src/metering.py", tool="Edit"))
        self.assertAllowed(self.pre("NotebookEdit",
                                    {"notebook_path": str(self.root / "tests/nb.ipynb")}))

    def test_allow_glob_contract_multiedit(self):
        self.assertAllowed(self.write("tests/test_metering.py", tool="MultiEdit"))
        self.assertAllowed(self.write("tests/deep/nested/test_x.py"))

    def test_deny_out_of_contract(self):
        self.assertDenied(self.write("src/pricing.py"), "outside-authorized-files")
        self.assertDenied(self.write("README.md"), "outside-authorized-files")

    def test_deny_hub_even_when_authorized(self):
        self.assertDenied(self.write("package-lock.json"), "hub-file-needs-approval")

    def test_deny_custom_hub_file(self):
        self.write_policy(make_policy(hub_files=["src/metering.py"]))
        self.assertDenied(self.write("src/metering.py"), "hub-file-needs-approval")

    def test_hub_allowed_with_human_approval(self):
        self.write_policy(make_policy(human_approved_hub=True))
        self.assertAllowed(self.write("package-lock.json"))

    def test_expert_is_read_only(self):
        self.write_policy(make_policy(role="expert"))
        self.assertDenied(self.write("src/metering.py"), "role-separation")

    def test_protected_policy_cannot_be_edited_by_session(self):
        self.assertDenied(self.write(".layer0/policy.json"), "protected-path")
        self.assertDenied(self.write(".claude/settings.json"), "protected-path")
        self.assertDenied(self.write(".git/config"), "protected-path")
        self.assertDenied(self.bash("echo x > .layer0/policy.json"), "protected-path")

    def test_receipt_write_allowed(self):
        self.assertAllowed(self.write(".layer0/receipt.json"))

    def test_symlink_escape_denied(self):
        outside = Path(tempfile.mkdtemp()) / "secret.py"
        outside.write_text("secret\n")
        os.symlink(outside, self.root / "src" / "metering.py.link")
        self.write_policy(make_policy(
            authorized_files=["src/metering.py.link", "tests/**"]))
        self.assertDenied(self.write("src/metering.py.link"), "path-escapes-repo")

    def test_symlink_to_unauthorized_inside_file_denied(self):
        os.symlink(self.root / "src" / "pricing.py",
                   self.root / "src" / "metering.py.link")
        self.write_policy(make_policy(
            authorized_files=["src/metering.py.link", "tests/**"]))
        self.assertDenied(self.write("src/metering.py.link"),
                          "outside-authorized-files")

    def test_readonly_and_unknown_tools_no_decision(self):
        self.assertIsNone(self.pre("Read", {"file_path": "/etc/passwd"}))
        self.assertIsNone(self.pre("Grep", {"pattern": "x"}))
        self.assertIsNone(self.pre("SomeFutureTool", {}))


class GlobMatch(unittest.TestCase):
    def test_segment_aware_globs(self):
        self.assertTrue(glob_match("*.py", "src/a.py"))       # basename match
        self.assertTrue(glob_match("*.py", "a.py"))
        self.assertFalse(glob_match("*.py", "src/a.txt"))
        self.assertTrue(glob_match("src/*.py", "src/a.py"))
        self.assertFalse(glob_match("src/*.py", "src/sub/a.py"))
        self.assertTrue(glob_match("src/**", "src/sub/a.py"))
        self.assertTrue(glob_match("src/**", "src/a.py"))
        self.assertTrue(glob_match("**/*.py", "a.py"))
        self.assertTrue(glob_match("**/*.py", "src/sub/a.py"))
        self.assertTrue(glob_match("tests/", "tests/x.py"))
        self.assertFalse(glob_match("src/metering.py", "src/pricing.py"))


class SpawnGate(AdapterCase):
    def test_worker_cannot_spawn_task_or_agent(self):
        self.assertDenied(self.pre("Task", {"prompt": "x"}), "workers-cannot-spawn")
        self.assertDenied(self.pre("Agent", {"prompt": "x"}), "workers-cannot-spawn")

    def test_expert_can_spawn_within_budget(self):
        self.write_policy(make_policy(role="expert"))
        self.assertAllowed(self.pre("Agent", {"prompt": "x"}))

    def test_spawn_budget_and_depth_caps(self):
        spawn = {"child_role": "worker", "depth": 2, "spent_usd": 50,
                 "budget_cap_usd": 50, "max_spawns": 5}
        self.write_policy(make_policy(role="expert", spawn=spawn))
        self.assertDenied(self.pre("Agent", {}), "budget-cap")
        spawn = {**spawn, "spent_usd": 0, "depth": 3}
        self.write_policy(make_policy(role="expert", spawn=spawn))
        self.assertDenied(self.pre("Agent", {}), "max-spawn-depth")

    def test_spawn_without_budget_cap_fails_closed(self):
        spawn = {"child_role": "worker", "depth": 2, "max_spawns": 5}
        self.write_policy(make_policy(role="expert", spawn=spawn))
        self.assertDenied(self.pre("Agent", {}), "budget-cap")

    def test_max_spawns_count_budget(self):
        spawn = {"child_role": "worker", "depth": 2, "spent_usd": 0,
                 "budget_cap_usd": 50, "max_spawns": 2}
        self.write_policy(make_policy(role="main", spawn=spawn))
        self.assertAllowed(self.pre("Agent", {}))
        self.assertAllowed(self.pre("Task", {}))
        self.assertDenied(self.pre("Agent", {}), "max-spawns")


class BashGate(AdapterCase):
    def test_readonly_bash_allowed(self):
        self.assertAllowed(self.bash("ls -la src"))
        self.assertAllowed(self.bash("python3 -m unittest discover -s tests"))
        self.assertAllowed(self.bash("git status && git diff"))
        self.assertAllowed(self.bash("grep -rn metering src | head"))

    def test_redirect_outside_denied_inside_allowed(self):
        self.assertDenied(self.bash("echo x > src/pricing.py"),
                          "outside-authorized-files")
        self.assertAllowed(self.bash("echo x > tests/out.txt"))
        self.assertAllowed(self.bash("echo x > /dev/null"))

    def test_quoted_redirect_is_not_a_redirect(self):
        self.assertAllowed(self.bash('echo "a > b"'))
        self.assertAllowed(self.bash("echo 'x >> src/pricing.py'"))

    def test_mutating_commands_outside_denied(self):
        self.assertDenied(self.bash("rm src/pricing.py"), "outside-authorized-files")
        self.assertDenied(self.bash("mv src/metering.py src/pricing.py"),
                          "outside-authorized-files")
        self.assertDenied(self.bash("sed -i 's/a/b/' src/pricing.py"),
                          "outside-authorized-files")
        self.assertDenied(self.bash("git commit -am x"),
                          "bash-mutation-outside-contract")
        self.assertAllowed(self.bash("touch tests/new_test.py"))
        self.assertAllowed(self.bash("mkdir -p tests/fixtures"))

    def test_expert_bash_mutation_denied_read_allowed(self):
        self.write_policy(make_policy(role="expert"))
        self.assertAllowed(self.bash("cat src/metering.py"))
        self.assertDenied(self.bash("echo x > src/metering.py"), "role-separation")
        self.assertDenied(self.bash("rm src/metering.py"), "role-separation")


class StopGate(AdapterCase):
    def write_receipt(self, receipt):
        path = self.root / ".layer0" / "receipt.json"
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(receipt))

    def test_missing_receipt_blocked(self):
        out = self.stop()
        self.assertEqual(out["decision"], "block")
        self.assertIn("[layer0:receipt-missing]", out["reason"])

    def test_incomplete_receipt_blocked(self):
        self.write_receipt({**GOOD_RECEIPT, "artefacts": []})
        out = self.stop()
        self.assertEqual(out["decision"], "block")
        self.assertIn("receipt-missing-evidence", out["reason"])
        self.write_receipt({**GOOD_RECEIPT, "exit_codes": [1]})
        self.assertEqual(self.stop()["decision"], "block")

    def test_complete_receipt_allowed(self):
        self.write_receipt(GOOD_RECEIPT)
        self.assertIsNone(self.stop())

    def test_receipt_task_mismatch_and_outside_files_blocked(self):
        self.write_receipt({**GOOD_RECEIPT, "task_id": "other-task"})
        out = self.stop()
        self.assertEqual(out["decision"], "block")
        self.assertIn("receipt-task-mismatch", out["reason"])
        self.write_receipt({**GOOD_RECEIPT, "files_changed": ["src/pricing.py"]})
        out = self.stop()
        self.assertEqual(out["decision"], "block")
        self.assertIn("receipt-outside-contract", out["reason"])


class FailClosedAndShadow(AdapterCase):
    def test_malformed_hook_json_denied(self):
        code, out = handle_pre_tool_use("{not json")
        self.assertEqual(code, 0)
        self.assertDenied(out, "malformed-hook-payload")
        code, out = handle_stop("{not json")
        self.assertEqual(code, 0)
        self.assertEqual(out["decision"], "block")

    def test_missing_policy_denied(self):
        (self.root / ".layer0" / "policy.json").unlink()
        self.assertDenied(self.write("src/metering.py"), "malformed-policy")
        self.assertEqual(self.stop()["decision"], "block")

    def test_malformed_policy_denied(self):
        (self.root / ".layer0" / "policy.json").write_text("{oops")
        self.assertDenied(self.write("src/metering.py"), "malformed-policy")

    def test_invalid_mode_and_role_denied(self):
        self.write_policy(make_policy(mode="yolo"))
        self.assertDenied(self.write("src/metering.py"), "malformed-policy")
        self.write_policy(make_policy(role="boss"))
        self.assertDenied(self.write("src/metering.py"), "malformed-policy")

    def test_shadow_logs_would_deny_and_allows(self):
        self.write_policy(make_policy(mode="shadow"))
        out = self.write("src/pricing.py")
        self.assertNotIn("hookSpecificOutput", out)
        self.assertIn("would deny", out["systemMessage"])
        entries = self.audit()
        self.assertEqual(entries[-1]["decision"], "WOULD_DENY")
        self.assertEqual(entries[-1]["rule"], "outside-authorized-files")
        self.assertEqual(entries[-1]["mode"], "shadow")

    def test_shadow_stop_logs_and_allows(self):
        self.write_policy(make_policy(mode="shadow"))
        out = self.stop()  # no receipt, but shadow never blocks
        self.assertNotEqual((out or {}).get("decision"), "block")
        self.assertIn("would block", out["systemMessage"])
        self.assertEqual(self.audit()[-1]["decision"], "WOULD_BLOCK")


class Install(AdapterCase):
    def test_install_creates_hooks_and_policy_idempotent(self):
        with tempfile.TemporaryDirectory() as tmp:
            first = install_claude(tmp)
            self.assertEqual(first["settings_status"], "updated")
            self.assertEqual(first["policy_status"], "written")
            settings = json.loads(
                (Path(tmp) / ".claude/settings.json").read_text())
            pre = settings["hooks"]["PreToolUse"][0]
            self.assertIn("Write", pre["matcher"])
            self.assertIn("hook-pre-tool-use", pre["hooks"][0]["command"])
            self.assertEqual(pre["hooks"][0]["onFailure"], "block")
            self.assertIn("hook-stop",
                          settings["hooks"]["Stop"][0]["hooks"][0]["command"])
            policy = json.loads((Path(tmp) / ".layer0/policy.json").read_text())
            self.assertEqual(policy["mode"], "shadow")
            second = install_claude(tmp)
            self.assertEqual(second["settings_status"], "already installed")
            self.assertEqual(second["policy_status"], "kept existing")
            settings2 = json.loads(
                (Path(tmp) / ".claude/settings.json").read_text())
            self.assertEqual(len(settings2["hooks"]["PreToolUse"]), 1)

    def test_install_preserves_existing_and_backs_up(self):
        with tempfile.TemporaryDirectory() as tmp:
            settings_path = Path(tmp) / ".claude" / "settings.json"
            settings_path.parent.mkdir(parents=True)
            original = {"model": "opus", "hooks": {"PreToolUse": [
                {"matcher": "Bash", "hooks": [
                    {"type": "command", "command": "echo mine"}]}]}}
            settings_path.write_text(json.dumps(original))
            install_claude(tmp)
            settings = json.loads(settings_path.read_text())
            self.assertEqual(settings["model"], "opus")
            commands = [h["command"] for e in settings["hooks"]["PreToolUse"]
                        for h in e["hooks"]]
            self.assertIn("echo mine", commands)
            self.assertTrue(any("hook-pre-tool-use" in c for c in commands))
            backup = json.loads(
                (Path(tmp) / ".claude/settings.json.bak").read_text())
            self.assertEqual(backup, original)

    def test_install_refuses_malformed_settings(self):
        with tempfile.TemporaryDirectory() as tmp:
            settings_path = Path(tmp) / ".claude" / "settings.json"
            settings_path.parent.mkdir(parents=True)
            settings_path.write_text("{not json")
            with self.assertRaises(PolicyError):
                install_claude(tmp)
            self.assertEqual(settings_path.read_text(), "{not json")

    def test_install_dry_run_writes_nothing(self):
        with tempfile.TemporaryDirectory() as tmp:
            result = install_claude(tmp, dry_run=True)
            self.assertTrue(result["dry_run"])
            self.assertFalse((Path(tmp) / ".claude").exists())
            self.assertFalse((Path(tmp) / ".layer0").exists())


class CliSubprocess(AdapterCase):
    def run_cli(self, args, stdin=""):
        return subprocess.run([sys.executable, "-m", "layer0", *args],
                              input=stdin, capture_output=True, text=True,
                              cwd=REPO, timeout=30)

    def test_install_claude_cli(self):
        with tempfile.TemporaryDirectory() as tmp:
            proc = self.run_cli(["install-claude", "--project", tmp])
            self.assertEqual(proc.returncode, 0, proc.stderr)
            self.assertIn("settings:", proc.stdout)
            self.assertIn("(updated)", proc.stdout)
            self.assertIn("shadow mode", proc.stdout)
            again = self.run_cli(["install-claude", "--project", tmp])
            self.assertEqual(again.returncode, 0, again.stderr)
            self.assertIn("(already installed)", again.stdout)
            self.assertIn("(kept existing)", again.stdout)

    def test_hook_cli_malformed_stdin_denies_exit0(self):
        proc = self.run_cli(["hook-pre-tool-use"], stdin="{broken")
        self.assertEqual(proc.returncode, 0)
        out = json.loads(proc.stdout)
        self.assertEqual(
            out["hookSpecificOutput"]["permissionDecision"], "deny")
        proc = self.run_cli(["hook-stop"], stdin="{broken")
        self.assertEqual(proc.returncode, 0)
        self.assertEqual(json.loads(proc.stdout)["decision"], "block")


if __name__ == "__main__":
    unittest.main()
