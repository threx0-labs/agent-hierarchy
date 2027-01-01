# Evidence — actual runs, 2027-01-01 (adapter rebuild)

Note: the first adapter build was verified (60 tests) and then its files
were rolled back/deleted twice, leaving this file's captured runs as the
record. The adapter was rebuilt from that record plus the spec; the runs
below are fresh captures from the rebuilt code, not copies of the old ones.
A backup of the rebuilt tree is kept outside the repo
(`adapter-backup/` + `adapter-backup.tar.gz` next to the repo).

Hook output format verified against the official Claude Code hooks
reference (https://code.claude.com/docs/en/hooks, fetched 2027-01-01):
PreToolUse deny = exit 0 + `hookSpecificOutput.permissionDecision="deny"`;
Stop block = exit 0 + `{"decision":"block","reason":...}`; exit 1 is a
non-blocking error; `onFailure:"block"` (Claude Code >= 2.1.295) blocks when
the hook itself fails; Stop continuations are capped at 8 by the host.

## Tests: `python3 -m unittest discover -s tests -v`
(21 core tests + 39 adapter tests in tests/test_adapter.py)
```
Python 3.12.3
test_expert_bash_mutation_denied_read_allowed (test_adapter.BashGate.test_expert_bash_mutation_denied_read_allowed) ... ok
test_mutating_commands_outside_denied (test_adapter.BashGate.test_mutating_commands_outside_denied) ... ok
test_quoted_redirect_is_not_a_redirect (test_adapter.BashGate.test_quoted_redirect_is_not_a_redirect) ... ok
test_readonly_bash_allowed (test_adapter.BashGate.test_readonly_bash_allowed) ... ok
test_redirect_outside_denied_inside_allowed (test_adapter.BashGate.test_redirect_outside_denied_inside_allowed) ... ok
test_hook_cli_malformed_stdin_denies_exit0 (test_adapter.CliSubprocess.test_hook_cli_malformed_stdin_denies_exit0) ... ok
test_install_claude_cli (test_adapter.CliSubprocess.test_install_claude_cli) ... ok
test_invalid_mode_and_role_denied (test_adapter.FailClosedAndShadow.test_invalid_mode_and_role_denied) ... ok
test_malformed_hook_json_denied (test_adapter.FailClosedAndShadow.test_malformed_hook_json_denied) ... ok
test_malformed_policy_denied (test_adapter.FailClosedAndShadow.test_malformed_policy_denied) ... ok
test_missing_policy_denied (test_adapter.FailClosedAndShadow.test_missing_policy_denied) ... ok
test_shadow_logs_would_deny_and_allows (test_adapter.FailClosedAndShadow.test_shadow_logs_would_deny_and_allows) ... ok
test_shadow_stop_logs_and_allows (test_adapter.FailClosedAndShadow.test_shadow_stop_logs_and_allows) ... ok
test_segment_aware_globs (test_adapter.GlobMatch.test_segment_aware_globs) ... ok
test_install_creates_hooks_and_policy_idempotent (test_adapter.Install.test_install_creates_hooks_and_policy_idempotent) ... ok
test_install_dry_run_writes_nothing (test_adapter.Install.test_install_dry_run_writes_nothing) ... ok
test_install_preserves_existing_and_backs_up (test_adapter.Install.test_install_preserves_existing_and_backs_up) ... ok
test_install_refuses_malformed_settings (test_adapter.Install.test_install_refuses_malformed_settings) ... ok
test_expert_can_spawn_within_budget (test_adapter.SpawnGate.test_expert_can_spawn_within_budget) ... ok
test_max_spawns_count_budget (test_adapter.SpawnGate.test_max_spawns_count_budget) ... ok
test_spawn_budget_and_depth_caps (test_adapter.SpawnGate.test_spawn_budget_and_depth_caps) ... ok
test_spawn_without_budget_cap_fails_closed (test_adapter.SpawnGate.test_spawn_without_budget_cap_fails_closed) ... ok
test_worker_cannot_spawn_task_or_agent (test_adapter.SpawnGate.test_worker_cannot_spawn_task_or_agent) ... ok
test_complete_receipt_allowed (test_adapter.StopGate.test_complete_receipt_allowed) ... ok
test_incomplete_receipt_blocked (test_adapter.StopGate.test_incomplete_receipt_blocked) ... ok
test_missing_receipt_blocked (test_adapter.StopGate.test_missing_receipt_blocked) ... ok
test_receipt_task_mismatch_and_outside_files_blocked (test_adapter.StopGate.test_receipt_task_mismatch_and_outside_files_blocked) ... ok
test_allow_glob_contract_multiedit (test_adapter.WriteGate.test_allow_glob_contract_multiedit) ... ok
test_allow_in_contract (test_adapter.WriteGate.test_allow_in_contract) ... ok
test_deny_custom_hub_file (test_adapter.WriteGate.test_deny_custom_hub_file) ... ok
test_deny_hub_even_when_authorized (test_adapter.WriteGate.test_deny_hub_even_when_authorized) ... ok
test_deny_out_of_contract (test_adapter.WriteGate.test_deny_out_of_contract) ... ok
test_expert_is_read_only (test_adapter.WriteGate.test_expert_is_read_only) ... ok
test_hub_allowed_with_human_approval (test_adapter.WriteGate.test_hub_allowed_with_human_approval) ... ok
test_protected_policy_cannot_be_edited_by_session (test_adapter.WriteGate.test_protected_policy_cannot_be_edited_by_session) ... ok
test_readonly_and_unknown_tools_no_decision (test_adapter.WriteGate.test_readonly_and_unknown_tools_no_decision) ... ok
test_receipt_write_allowed (test_adapter.WriteGate.test_receipt_write_allowed) ... ok
test_symlink_escape_denied (test_adapter.WriteGate.test_symlink_escape_denied) ... ok
test_symlink_to_unauthorized_inside_file_denied (test_adapter.WriteGate.test_symlink_to_unauthorized_inside_file_denied) ... ok
test_hierarchy_earned (test_layer0.Mode.test_hierarchy_earned) ... ok
test_hierarchy_too_expensive_falls_back (test_layer0.Mode.test_hierarchy_too_expensive_falls_back) ... ok
test_solo_default (test_layer0.Mode.test_solo_default) ... ok
test_command_exit_mismatch_rejected (test_layer0.Receipt.test_command_exit_mismatch_rejected) ... ok
test_good_receipt_passes (test_layer0.Receipt.test_good_receipt_passes) ... ok
test_hidden_failure_rejected (test_layer0.Receipt.test_hidden_failure_rejected) ... ok
test_missing_not_tested_rejected (test_layer0.Receipt.test_missing_not_tested_rejected) ... ok
test_no_artefacts_rejected (test_layer0.Receipt.test_no_artefacts_rejected) ... ok
test_budget_cap (test_layer0.Spawn.test_budget_cap) ... ok
test_expert_can_spawn_within_budget (test_layer0.Spawn.test_expert_can_spawn_within_budget) ... ok
test_unknown_role_fails_closed (test_layer0.Spawn.test_unknown_role_fails_closed) ... ok
test_worker_cannot_spawn (test_layer0.Spawn.test_worker_cannot_spawn) ... ok
test_conflict_reason_named (test_layer0.Waves.test_conflict_reason_named) ... ok
test_independent_contracts_share_wave (test_layer0.Waves.test_independent_contracts_share_wave) ... ok
test_symbol_dependency_sequences_disjoint_files (test_layer0.Waves.test_symbol_dependency_sequences_disjoint_files) ... ok
test_authorised_write_allowed (test_layer0.Write.test_authorised_write_allowed) ... ok
test_expert_read_only (test_layer0.Write.test_expert_read_only) ... ok
test_hub_needs_approval (test_layer0.Write.test_hub_needs_approval) ... ok
test_no_contract_fails_closed (test_layer0.Write.test_no_contract_fails_closed) ... ok
test_outside_contract_denied (test_layer0.Write.test_outside_contract_denied) ... ok
test_path_traversal_denied (test_layer0.Write.test_path_traversal_denied) ... ok

----------------------------------------------------------------------
Ran 60 tests in 0.361s

OK
EXIT:0
```

## Adapter demo: `python3 -m layer0 demo-adapter`
Simulated hook payloads (documented schema) against a temp project —
not a live Claude Code session.
```
installed hooks -> /tmp/layer0-demo-ql9ozx4x/.claude/settings.json
policy (enforce, worker, authorized=['src/metering.py', 'tests/**', 'package-lock.json'])
Write in-contract                  exit=0 ALLOW: [layer0] allowed: Write /tmp/layer0-demo-ql9ozx4x/src/metering.py
Write out-of-contract              exit=0 DENY: [layer0:outside-authorized-files] src/pricing.py is not authorised by ['src/metering.py', 'tests/**', 'package-lock.json']. Fix: Amend the contract through Main, then re-schedule waves.
Edit hub file                      exit=0 DENY: [layer0:hub-file-needs-approval] package-lock.json is a hub file (lockfile/migration/barrel or listed in policy hub_files). Fix: Serialise under one owner with human approval (human_approved_hub), or regenerate after merge.
Worker spawns Agent                exit=0 DENY: [layer0:workers-cannot-spawn] Workers are leaves. Fix: Return a receipt to Main; let Main spawn.
Bash redirect outside              exit=0 DENY: [layer0:outside-authorized-files] src/pricing.py is not authorised by ['src/metering.py', 'tests/**', 'package-lock.json']. Fix: Amend the contract through Main, then re-schedule waves.
Bash tests (read-ish)              exit=0 ALLOW: [layer0] allowed: Bash('python3 -m unittest discover -s tests')
Stop without receipt               exit=0 BLOCKED: [layer0:receipt-missing] No receipt at .layer0/receipt.json; 'done' without evidence is rejected. Fix: Write .layer0/receipt.json with task_id, files_changed, diff_summary, commands_run, exit_codes, artefacts and not_tested (actual commands and exit codes, not claims), then finish.
Stop with receipt                  exit=0 ALLOWED (no decision; normal permission flow)
Shadow: Write out-of-contract      exit=0 Layer 0 shadow: would deny Write /tmp/layer0-demo-ql9ozx4x/src/pricing.py. [layer0:outside-authorized-files] src/pricing.py is not authorised by ['src/metering.py', 'tests/**', 'package-lock.json']. Fix: Amend the contract through Main, then re-schedule waves. (logged to .layer0/audit.jsonl)
audit log: 9 decisions recorded; last: {"ts": "2027-01-01T17:20:56+00:00", "event": "PreToolUse", "action": "Write /tmp/layer0-demo-ql9ozx4x/src/pricing.py", "decision": "WOULD_DENY", "mode": "shadow", "role": "worker", "task_id": "metering", "rule": "outside-authorized-files", "reason": "src/pricing.py is not authorised by ['src/metering.py', 'tests/**', 'package-lock.json'].", "fix": "Amend the contract through Main, then re-schedule waves."}
EXIT:0
```

## Install helper + shadow hook: `python3 -m layer0 install-claude --project /tmp/l0-install-demo` (twice), then one PreToolUse payload via `hook-pre-tool-use`
```
settings: /tmp/l0-install-demo/.claude/settings.json (updated)
policy:   /tmp/l0-install-demo/.layer0/policy.json (written)
Next: edit .layer0/policy.json (role, authorized_files), run a session in shadow mode, read .layer0/audit.jsonl, then set "mode": "enforce".
EXIT:0
settings: /tmp/l0-install-demo/.claude/settings.json (already installed)
policy:   /tmp/l0-install-demo/.layer0/policy.json (kept existing)
Next: edit .layer0/policy.json (role, authorized_files), run a session in shadow mode, read .layer0/audit.jsonl, then set "mode": "enforce".
EXIT:0 (idempotent re-run)
{"systemMessage": "Layer 0 shadow: would deny Write /tmp/l0-install-demo/evil.py. [layer0:outside-authorized-files] evil.py is not authorised by ['src/**', 'tests/**']. Fix: Amend the contract through Main, then re-schedule waves. (logged to .layer0/audit.jsonl)"}
EXIT:0 (shadow sample policy: would-deny, call proceeds)
{"ts": "2027-01-01T17:20:56+00:00", "event": "PreToolUse", "action": "Write /tmp/l0-install-demo/evil.py", "decision": "WOULD_DENY", "mode": "shadow", "role": "worker", "task_id": "example-task", "rule": "outside-authorized-files", "reason": "evil.py is not authorised by ['src/**', 'tests/**'].", "fix": "Amend the contract through Main, then re-schedule waves."}
```

## Core demo: `python3 -m layer0 demo`
```
Mode: C (3 separable parts, high value, hierarchy cost passes counterfactual-spend test)
Waves: [['metering', 'invoice-emails'], ['pricing-api']]
  -> pricing-api waits for metering despite disjoint files
Out-of-contract write: DENIED [outside-authorized-files] Amend the contract through Main, then re-schedule waves.
Worker spawning:       DENIED [workers-cannot-spawn] Return a receipt to Main; let Main spawn.
'Done' with no proof:  DENIED [receipt-missing-evidence] Missing or empty: artefacts.
Receipt with proof:    ALLOWED
Audit log: 3 decisions recorded
EXIT:0
```

## Red-before-green (this rebuild)
Deliberate breakage in a throwaway copy (/tmp/l0-red-adapter): the hub-file
check in `_check_write_path` was disabled (`hub = False`), then
`python3 -m unittest tests.test_adapter`:
```

----------------------------------------------------------------------
Ran 39 tests in 0.337s

FAILED (errors=2)
EXIT:1
```
Two hub tests fail (errors=2) with the rule disabled; the full suite above
is green (60 tests, exit 0) with it intact. The earlier build also recorded
a real glob bug found by probing (`glob_match("*.py", "src/a.py")` recursed
infinitely); slash-less patterns now match the basename directly and
`GlobMatch.test_segment_aware_globs` is the regression test.

## Not tested
- Live Claude Code session (no `claude` binary in this environment):
  hook registration, matcher behaviour, subagent hook coverage, and
  `onFailure:"block"` are per official docs + simulated payloads only.
- MCP tools and other harnesses (not gated by this adapter).
- Bash bypasses beyond the documented best-effort patterns (arbitrary
  scripts, build tools, encoded commands) — by design, not a sandbox.
- Receipt truth (completeness only; hash-chained receipts not built).
- Windows/PowerShell hook execution; concurrent-hook spawn-count races
  on platforms without fcntl; performance under large policies.
- Worktrees, merge queue, symbol derivation, metered cost accounting.

---

## Earlier core-only evidence (superseded not-tested list above)
Python: Python 3.12.3

## Tests: `python3 -m unittest discover -s tests -v`
```
test_hierarchy_earned (test_layer0.Mode.test_hierarchy_earned) ... ok
test_hierarchy_too_expensive_falls_back (test_layer0.Mode.test_hierarchy_too_expensive_falls_back) ... ok
test_solo_default (test_layer0.Mode.test_solo_default) ... ok
test_command_exit_mismatch_rejected (test_layer0.Receipt.test_command_exit_mismatch_rejected) ... ok
test_good_receipt_passes (test_layer0.Receipt.test_good_receipt_passes) ... ok
test_hidden_failure_rejected (test_layer0.Receipt.test_hidden_failure_rejected) ... ok
test_missing_not_tested_rejected (test_layer0.Receipt.test_missing_not_tested_rejected) ... ok
test_no_artefacts_rejected (test_layer0.Receipt.test_no_artefacts_rejected) ... ok
test_budget_cap (test_layer0.Spawn.test_budget_cap) ... ok
test_expert_can_spawn_within_budget (test_layer0.Spawn.test_expert_can_spawn_within_budget) ... ok
test_unknown_role_fails_closed (test_layer0.Spawn.test_unknown_role_fails_closed) ... ok
test_worker_cannot_spawn (test_layer0.Spawn.test_worker_cannot_spawn) ... ok
test_conflict_reason_named (test_layer0.Waves.test_conflict_reason_named) ... ok
test_independent_contracts_share_wave (test_layer0.Waves.test_independent_contracts_share_wave) ... ok
test_symbol_dependency_sequences_disjoint_files (test_layer0.Waves.test_symbol_dependency_sequences_disjoint_files) ... ok
test_authorised_write_allowed (test_layer0.Write.test_authorised_write_allowed) ... ok
test_expert_read_only (test_layer0.Write.test_expert_read_only) ... ok
test_hub_needs_approval (test_layer0.Write.test_hub_needs_approval) ... ok
test_no_contract_fails_closed (test_layer0.Write.test_no_contract_fails_closed) ... ok
test_outside_contract_denied (test_layer0.Write.test_outside_contract_denied) ... ok
test_path_traversal_denied (test_layer0.Write.test_path_traversal_denied) ... ok

----------------------------------------------------------------------
Ran 21 tests in 0.001s

OK
EXIT:0
```

## Demo: `python3 -m layer0 demo`
```
Mode: C (3 separable parts, high value, hierarchy cost passes counterfactual-spend test)
Waves: [['metering', 'invoice-emails'], ['pricing-api']]
  -> pricing-api waits for metering despite disjoint files
Out-of-contract write: DENIED [outside-authorized-files] Amend the contract through Main, then re-schedule waves.
Worker spawning:       DENIED [workers-cannot-spawn] Return a receipt to Main; let Main spawn.
'Done' with no proof:  DENIED [receipt-missing-evidence] Missing or empty: artefacts.
Receipt with proof:    ALLOWED
Audit log: 3 decisions recorded
EXIT:0
```

## CLI denial (exit 1 expected)
```
{
  "denied": true,
  "rule": "outside-authorized-files",
  "call": "write(role=worker, path=src/pricing.py)",
  "reason": "src/pricing.py is not in ['src/metering.py'].",
  "to_proceed": "Amend the contract through Main, then re-schedule waves."
}
EXIT:1
```

## Red-before-green
Disabling the authorised-files rule in a throwaway copy (/tmp/l0-red) and re-running the suite:
```
----------------------------------------------------------------------
Ran 21 tests in 0.001s

FAILED (errors=1)
EXIT:1
```

## Not tested
- Real tool interception in a live harness (Claude Code / MCP)
- Worktrees, merge queue, persistence, cost accounting (not built)
- Symbol closure derivation from a real codebase (declared only)
- Performance under large contract sets
