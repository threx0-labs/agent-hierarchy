import unittest
from layer0 import (WriteContract, check_spawn, check_write, conflicts,
                    decide_mode, schedule_waves, verify_receipt)

METERING = WriteContract("metering", "w1", ("src/metering.py",), symbols=("UsageEvent",))
PRICING = WriteContract("pricing", "w2", ("src/pricing.py",), depends_on_symbols=("UsageEvent",))
EMAILS = WriteContract("emails", "w3", ("src/emails.py",))
GOOD = {"task_id": "t", "files_changed": ["a.py"], "diff_summary": "x",
        "commands_run": ["pytest"], "exit_codes": [0],
        "artefacts": ["log.txt"], "not_tested": []}


class Spawn(unittest.TestCase):
    def test_worker_cannot_spawn(self):
        self.assertEqual(check_spawn("worker", "worker", 3, 1, 50).rule, "workers-cannot-spawn")
    def test_expert_can_spawn_within_budget(self):
        self.assertIsNone(check_spawn("expert", "worker", 2, 1, 50))
    def test_budget_cap(self):
        self.assertEqual(check_spawn("expert", "worker", 2, 50, 50).rule, "budget-cap")
    def test_unknown_role_fails_closed(self):
        self.assertEqual(check_spawn("boss", "worker", 1, 0, 50).rule, "unknown-role")


class Mode(unittest.TestCase):
    def test_solo_default(self):
        self.assertEqual(decide_mode(separable_parts=1, high_value=False,
            needs_exploration=False, est_solo_cost_usd=5, est_hierarchy_cost_usd=9)[0], "A")
    def test_hierarchy_earned(self):
        self.assertEqual(decide_mode(separable_parts=3, high_value=True,
            needs_exploration=True, est_solo_cost_usd=10, est_hierarchy_cost_usd=12)[0], "C")
    def test_hierarchy_too_expensive_falls_back(self):
        self.assertNotEqual(decide_mode(separable_parts=3, high_value=True,
            needs_exploration=False, est_solo_cost_usd=5, est_hierarchy_cost_usd=50)[0], "C")


class Write(unittest.TestCase):
    def test_authorised_write_allowed(self):
        self.assertIsNone(check_write(METERING, "worker", "src/metering.py"))
    def test_outside_contract_denied(self):
        self.assertEqual(check_write(METERING, "worker", "src/pricing.py").rule,
                         "outside-authorized-files")
    def test_expert_read_only(self):
        self.assertEqual(check_write(METERING, "expert", "src/metering.py").rule, "role-separation")
    def test_no_contract_fails_closed(self):
        self.assertEqual(check_write(None, "worker", "src/metering.py").rule,
                         "missing-write-contract")
    def test_path_traversal_denied(self):
        self.assertEqual(check_write(METERING, "worker", "../secret.py").rule, "path-escapes-repo")
        self.assertEqual(check_write(METERING, "worker", "/etc/passwd").rule, "path-escapes-repo")
    def test_hub_needs_approval(self):
        lock = WriteContract("deps", "w", ("package-lock.json",))
        self.assertEqual(check_write(lock, "worker", "package-lock.json").rule,
                         "hub-file-needs-approval")
        ok = WriteContract("deps", "w", ("package-lock.json",), human_approved=True)
        self.assertIsNone(check_write(ok, "worker", "package-lock.json"))


class Waves(unittest.TestCase):
    def test_symbol_dependency_sequences_disjoint_files(self):
        self.assertEqual(schedule_waves([METERING, PRICING, EMAILS]),
                         [["metering", "emails"], ["pricing"]])
    def test_conflict_reason_named(self):
        self.assertIn("UsageEvent", conflicts(METERING, PRICING))
    def test_independent_contracts_share_wave(self):
        self.assertEqual(schedule_waves([METERING, EMAILS]), [["metering", "emails"]])


class Receipt(unittest.TestCase):
    def test_good_receipt_passes(self):
        self.assertIsNone(verify_receipt(GOOD))
    def test_no_artefacts_rejected(self):
        self.assertEqual(verify_receipt({**GOOD, "artefacts": []}).rule, "receipt-missing-evidence")
    def test_hidden_failure_rejected(self):
        self.assertEqual(verify_receipt({**GOOD, "exit_codes": [1]}).rule, "receipt-failing-commands")
    def test_missing_not_tested_rejected(self):
        r = dict(GOOD); del r["not_tested"]
        self.assertEqual(verify_receipt(r).rule, "receipt-missing-evidence")
    def test_command_exit_mismatch_rejected(self):
        self.assertEqual(verify_receipt({**GOOD, "exit_codes": [0, 0]}).rule,
                         "receipt-missing-evidence")


if __name__ == "__main__":
    unittest.main()
