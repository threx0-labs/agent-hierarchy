"""Adapter demo: simulated Claude Code hook payloads (documented schema)
against a temp project. Not a live Claude Code session: it proves the hook
handlers' decisions and output shapes, not host registration behaviour.
"""
import json
import tempfile
from pathlib import Path

from .claude_code import handle_pre_tool_use, handle_stop, install_claude


def _label(output, stop=False):
    if output is None:
        return "ALLOWED (no decision; normal permission flow)" if stop else "ALLOW"
    if stop and output.get("decision") == "block":
        return f"BLOCKED: {output['reason']}"
    hook = output.get("hookSpecificOutput") or {}
    if hook.get("permissionDecision") == "deny":
        return f"DENY: {hook['permissionDecisionReason']}"
    msg = output.get("systemMessage", str(output))
    return f"ALLOW: {msg}" if msg.startswith("[layer0] allowed") else msg


def run_adapter_demo():
    root = Path(tempfile.mkdtemp(prefix="layer0-demo-"))
    (root / "src").mkdir()
    (root / "src" / "metering.py").write_text("# metering\n")
    (root / "src" / "pricing.py").write_text("# pricing\n")
    result = install_claude(root)
    print(f"installed hooks -> {result['settings_path']}")
    policy = {
        "mode": "enforce", "role": "worker", "task_id": "metering",
        "authorized_files": ["src/metering.py", "tests/**", "package-lock.json"],
        "hub_files": [], "human_approved_hub": False,
        "receipt_path": ".layer0/receipt.json", "receipt_required": True,
        "spawn": {"child_role": "worker", "depth": 2, "spent_usd": 0,
                  "budget_cap_usd": 50, "max_spawns": 5},
    }
    policy_path = root / ".layer0" / "policy.json"
    policy_path.write_text(json.dumps(policy, indent=2) + "\n")
    print(f"policy (enforce, worker, authorized={policy['authorized_files']})")

    def pre(label, tool, tool_input):
        code, out = handle_pre_tool_use(
            {"cwd": str(root), "tool_name": tool, "tool_input": tool_input})
        print(f"{label:<34} exit={code} {_label(out)}")

    def stop(label):
        code, out = handle_stop({"cwd": str(root), "stop_hook_active": False})
        print(f"{label:<34} exit={code} {_label(out, stop=True)}")

    pre("Write in-contract", "Write", {"file_path": str(root / "src/metering.py")})
    pre("Write out-of-contract", "Write", {"file_path": str(root / "src/pricing.py")})
    pre("Edit hub file", "Edit", {"file_path": str(root / "package-lock.json")})
    pre("Worker spawns Agent", "Agent", {"prompt": "help"})
    pre("Bash redirect outside", "Bash", {"command": "echo x > src/pricing.py"})
    pre("Bash tests (read-ish)", "Bash",
        {"command": "python3 -m unittest discover -s tests"})
    stop("Stop without receipt")
    receipt = {"task_id": "metering", "files_changed": ["src/metering.py"],
               "diff_summary": "metering fix", "commands_run": ["python3 -m unittest"],
               "exit_codes": [0], "artefacts": ["tests/test_metering.py"],
               "not_tested": ["invoice rendering"]}
    (root / ".layer0" / "receipt.json").write_text(json.dumps(receipt, indent=2) + "\n")
    stop("Stop with receipt")
    policy["mode"] = "shadow"
    policy_path.write_text(json.dumps(policy, indent=2) + "\n")
    pre("Shadow: Write out-of-contract", "Write",
        {"file_path": str(root / "src/pricing.py")})
    lines = (root / ".layer0" / "audit.jsonl").read_text().strip().splitlines()
    print(f"audit log: {len(lines)} decisions recorded; last: {lines[-1]}")
    return 0


if __name__ == "__main__":
    raise SystemExit(run_adapter_demo())
