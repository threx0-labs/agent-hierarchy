"""CLI: python -m layer0 demo | check-write | waves | receipt
        | install-claude | hook-pre-tool-use | hook-stop | demo-adapter

check-write/waves/receipt read JSON from stdin, print JSON verdict,
exit 0 = allowed, 1 = denied. Designed to be called from any agent harness.

install-claude merges Layer 0 hooks into a project's .claude/settings.json
(idempotent, backs up the previous file) and writes a sample shadow policy
to .layer0/policy.json if none exists.

hook-pre-tool-use / hook-stop are the Claude Code hook entry points: they
read the hook payload JSON from stdin and always exit 0, carrying the
decision in stdout JSON (PreToolUse permissionDecision=deny, Stop
decision=block). Even a crash in the handler fails closed with a
deny/block payload rather than letting the call through.
"""
import argparse
import json
import sys

from .core import WriteContract, check_write, conflicts, schedule_waves, verify_receipt


def _verdict(denial):
    print(json.dumps({"allowed": True} if denial is None else denial.to_dict(), indent=2))
    return 0 if denial is None else 1


def _hook(handler_name):
    from .adapters import claude_code
    raw = sys.stdin.read()
    try:
        code, output = getattr(claude_code, handler_name)(raw)
    except Exception as exc:  # fail closed: never let a crash allow the call
        if handler_name == "handle_stop":
            output = {"decision": "block",
                      "reason": f"[layer0:adapter-error] {exc}. Failing closed."}
        else:
            output = {"hookSpecificOutput": {
                "hookEventName": "PreToolUse", "permissionDecision": "deny",
                "permissionDecisionReason":
                    f"[layer0:adapter-error] {exc}. Failing closed."}}
        code = 0
    if output is not None:
        print(json.dumps(output))
    return code


def _install_claude(argv):
    from .adapters.claude_code import PolicyError, install_claude
    parser = argparse.ArgumentParser(prog="layer0 install-claude")
    parser.add_argument("--project", default=".",
                        help="project directory (default: current directory)")
    parser.add_argument("--dry-run", action="store_true",
                        help="report what would change, write nothing")
    args = parser.parse_args(argv)
    try:
        result = install_claude(args.project, dry_run=args.dry_run)
    except PolicyError as exc:
        print(f"install-claude refused: {exc}", file=sys.stderr)
        return 1
    prefix = "(dry run) " if result["dry_run"] else ""
    print(f"{prefix}settings: {result['settings_path']} ({result['settings_status']})")
    print(f"{prefix}policy:   {result['policy_path']} ({result['policy_status']})")
    print("Next: edit .layer0/policy.json (role, authorized_files), run a session "
          "in shadow mode, read .layer0/audit.jsonl, then set \"mode\": \"enforce\".")
    return 0


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    if not argv or argv[0] == "demo":
        from .demo import run_demo
        return run_demo()
    cmd = argv[0]
    if cmd == "demo-adapter":
        from .adapters.demo import run_adapter_demo
        return run_adapter_demo()
    if cmd == "install-claude":
        return _install_claude(argv[1:])
    if cmd == "hook-pre-tool-use":
        return _hook("handle_pre_tool_use")
    if cmd == "hook-stop":
        return _hook("handle_stop")
    if cmd in ("check-write", "waves", "receipt"):
        data = json.load(sys.stdin)
        if cmd == "check-write":
            contract = WriteContract.from_dict(data["contract"]) if data.get("contract") else None
            return _verdict(check_write(contract, data["role"], data["path"]))
        if cmd == "waves":
            contracts = [WriteContract.from_dict(d) for d in data["contracts"]]
            reasons = {f"{a.task_id} vs {b.task_id}": conflicts(a, b)
                       for i, a in enumerate(contracts) for b in contracts[i + 1:]
                       if conflicts(a, b)}
            print(json.dumps({"waves": schedule_waves(contracts),
                              "conflicts": reasons}, indent=2))
            return 0
        return _verdict(verify_receipt(data))
    print(f"unknown command: {cmd}", file=sys.stderr)
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
