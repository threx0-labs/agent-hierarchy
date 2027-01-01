"""Claude Code adapter: PreToolUse + Stop hooks enforcing Layer 0 policy.

Local-only, stdlib-only. Policy lives in ``.layer0/policy.json`` inside the
project the session runs in::

    {
      "mode": "shadow" | "enforce",
      "role": "main" | "expert" | "worker",
      "task_id": "metering",
      "authorized_files": ["src/metering.py", "tests/**"],
      "hub_files": ["src/generated/**"],
      "human_approved_hub": false,
      "receipt_path": ".layer0/receipt.json",
      "receipt_required": true,
      "spawn": {"child_role": "worker", "depth": 2, "spent_usd": 0,
                "budget_cap_usd": 50, "max_spawns": 5}
    }

Hook contract (Claude Code hooks reference, verified 2027-01-01):
PreToolUse deny = exit 0 + ``hookSpecificOutput.permissionDecision="deny"``;
Stop block = exit 0 + ``{"decision": "block", "reason": ...}``. This adapter
never emits ``permissionDecision="allow"``: an allowed call falls through to
the host's normal permission flow instead of silently bypassing it.

Semantics:
- Fail closed. Malformed hook JSON, a missing/malformed policy, an invalid
  mode/role, a corrupt spawn-state file, or an unwritable audit log (in
  enforce mode) all deny/block rather than allow.
- Shadow mode never blocks: a would-be denial is logged as WOULD_DENY /
  WOULD_BLOCK to ``.layer0/audit.jsonl`` and surfaced as a systemMessage,
  and the call proceeds. Run shadow first, read the audit log, then enforce.
- Paths are resolved with ``os.path.realpath`` before checking, so a symlink
  inside the contract that points outside it (or to an unauthorised file) is
  denied on its real target. ``.layer0/``, ``.claude/`` and ``.git/`` are
  protected: the session cannot edit its own policy, hooks, or git internals.
  The one exception is the receipt file, which the worker must be able to
  write for the Stop gate.
- Bash is best-effort mutation detection (redirects, common mutating
  commands, ``sed -i``, obvious interpreter one-liners), NOT a security
  boundary: arbitrary scripts, build tools and encoded commands can mutate
  files this adapter cannot see. It closes the accidental/out-of-scope route,
  not the adversarial one. A worktree/sandbox is still the containment layer.
- Spawning (Task/Agent) goes through ``core.check_spawn`` plus a persisted
  ``max_spawns`` counter in ``.layer0/state.json``. No budget cap in policy =
  no spawn (fail closed).
- Stop is gated on receipt completeness via ``core.verify_receipt``, plus
  task-id match and files_changed staying inside the contract. Completeness
  only: the adapter cannot prove the receipt is true.
"""
import fnmatch
import json
import os
import re
import shlex
import sys
from datetime import datetime, timezone
from pathlib import Path

from ..core import ROLES, Denial, check_spawn, is_hub, verify_receipt

try:
    import fcntl
except ImportError:  # pragma: no cover - non-POSIX
    fcntl = None

WRITE_TOOLS = {"Write", "Edit", "MultiEdit", "NotebookEdit"}
SPAWN_TOOLS = {"Task", "Agent"}
GATED_TOOLS = WRITE_TOOLS | SPAWN_TOOLS | {"Bash"}
PROTECTED_PREFIXES = (".layer0/", ".claude/", ".git/")
MATCHER = "Write|Edit|MultiEdit|NotebookEdit|Bash|Task|Agent"
DEFAULT_RECEIPT = ".layer0/receipt.json"


class PolicyError(Exception):
    """Policy missing/malformed; callers must fail closed."""


# --------------------------------------------------------------------------
# Glob matching (segment-aware)
# --------------------------------------------------------------------------

def glob_match(pattern, path):
    """Segment-aware glob: ``*``/``?`` stay inside one path segment, ``**``
    crosses segments, and a slash-less pattern matches the basename anywhere
    (``*.py`` matches ``src/a.py``). A trailing ``/`` means ``/**``."""
    pattern = pattern.strip()
    path = path.strip("/")
    if not pattern or not path:
        return False
    if pattern.endswith("/"):
        pattern += "**"
    if "/" not in pattern:
        return fnmatch.fnmatchcase(path.rsplit("/", 1)[-1], pattern)
    return _match_segments(pattern.split("/"), path.split("/"))


def _match_segments(pat, seg):
    if not pat:
        return not seg
    head, rest = pat[0], pat[1:]
    if head == "**":
        # ** consumes zero or more whole segments.
        return any(_match_segments(rest, seg[i:]) for i in range(len(seg) + 1))
    if not seg:
        return False
    return fnmatch.fnmatchcase(seg[0], head) and _match_segments(rest, seg[1:])


# --------------------------------------------------------------------------
# Policy
# --------------------------------------------------------------------------

def _is_number(v):
    return isinstance(v, (int, float)) and not isinstance(v, bool)


def _check_patterns(value, field):
    if not isinstance(value, list) or not all(isinstance(p, str) and p for p in value):
        raise PolicyError(f"policy {field} must be a list of non-empty strings")
    for p in value:
        if os.path.isabs(p) or ".." in p.split("/"):
            raise PolicyError(f"policy {field} pattern {p!r} must be repo-relative")
    return value


def load_policy(project):
    """Load and validate .layer0/policy.json; raise PolicyError if unusable."""
    path = Path(project) / ".layer0" / "policy.json"
    if not path.is_file():
        raise PolicyError(f"no Layer 0 policy at {path}; run install-claude first")
    try:
        policy = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        raise PolicyError(f"policy at {path} is unreadable/malformed: {exc}") from exc
    if not isinstance(policy, dict):
        raise PolicyError("policy must be a JSON object")
    if policy.get("mode") not in ("enforce", "shadow"):
        raise PolicyError(f"policy mode must be enforce|shadow, got {policy.get('mode')!r}")
    if policy.get("role") not in ROLES:
        raise PolicyError(f"policy role must be one of {sorted(ROLES)}, got {policy.get('role')!r}")
    _check_patterns(policy.get("authorized_files", []), "authorized_files")
    _check_patterns(policy.get("hub_files", []), "hub_files")
    if "task_id" in policy and not isinstance(policy["task_id"], str):
        raise PolicyError("policy task_id must be a string")
    receipt = policy.get("receipt_path", DEFAULT_RECEIPT)
    if not isinstance(receipt, str) or os.path.isabs(receipt) or ".." in receipt.split("/"):
        raise PolicyError("policy receipt_path must be a repo-relative path")
    spawn = policy.get("spawn", {})
    if not isinstance(spawn, dict):
        raise PolicyError("policy spawn must be an object")
    for key in ("depth", "max_spawns"):
        if key in spawn and (not isinstance(spawn[key], int) or isinstance(spawn[key], bool)
                             or spawn[key] < 0):
            raise PolicyError(f"policy spawn.{key} must be a non-negative integer")
    for key in ("spent_usd", "budget_cap_usd"):
        if key in spawn and not _is_number(spawn[key]):
            raise PolicyError(f"policy spawn.{key} must be a number")
    if "child_role" in spawn and spawn["child_role"] not in ROLES:
        raise PolicyError(f"policy spawn.child_role must be one of {sorted(ROLES)}")
    return policy


def sample_policy():
    return {
        "mode": "shadow",
        "role": "worker",
        "task_id": "example-task",
        "authorized_files": ["src/**", "tests/**"],
        "hub_files": [],
        "human_approved_hub": False,
        "receipt_path": DEFAULT_RECEIPT,
        "receipt_required": True,
        "spawn": {"child_role": "worker", "depth": 2, "spent_usd": 0,
                  "budget_cap_usd": 50, "max_spawns": 5},
    }


# --------------------------------------------------------------------------
# Audit + spawn state
# --------------------------------------------------------------------------

def _audit(project, policy, event, action, decision, denial):
    """Append one decision to .layer0/audit.jsonl. Returns True on success."""
    entry = {
        "ts": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "event": event,
        "action": action,
        "decision": decision,
        "mode": policy.get("mode") if policy else None,
        "role": policy.get("role") if policy else None,
        "task_id": policy.get("task_id") if policy else None,
        "rule": denial.rule if denial else None,
        "reason": denial.reason if denial else None,
        "fix": denial.to_proceed if denial else None,
    }
    try:
        audit_dir = Path(project) / ".layer0"
        audit_dir.mkdir(parents=True, exist_ok=True)
        with open(audit_dir / "audit.jsonl", "a", encoding="utf-8") as fh:
            if fcntl is not None:
                fcntl.flock(fh, fcntl.LOCK_EX)
            fh.write(json.dumps(entry) + "\n")
        return True
    except OSError:
        return False


def _spawn_count(project):
    """Current persisted spawn count; raise PolicyError if state is corrupt."""
    path = Path(project) / ".layer0" / "state.json"
    if not path.is_file():
        return 0
    try:
        state = json.loads(path.read_text(encoding="utf-8"))
        count = state["spawns"]
        if not isinstance(count, int) or isinstance(count, bool) or count < 0:
            raise ValueError("spawns must be a non-negative integer")
        return count
    except (OSError, ValueError, KeyError, TypeError) as exc:
        raise PolicyError(f"spawn state at {path} is corrupt: {exc}") from exc


def _record_spawn(project):
    path = Path(project) / ".layer0" / "state.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    count = _spawn_count(project) + 1
    tmp = path.with_suffix(".json.tmp")
    tmp.write_text(json.dumps({"spawns": count}) + "\n", encoding="utf-8")
    os.replace(tmp, path)
    return count


# --------------------------------------------------------------------------
# Path checks
# --------------------------------------------------------------------------

def _resolve(project, raw_path, base=None):
    """Real path + repo-relative path, or (real, None) if it escapes."""
    root = os.path.realpath(project)
    candidate = raw_path if os.path.isabs(raw_path) else os.path.join(base or root, raw_path)
    real = os.path.realpath(candidate)
    rel = os.path.relpath(real, root)
    if rel == ".." or rel.startswith("../") or os.path.isabs(rel):
        return real, None
    return real, rel.replace(os.sep, "/")


def _check_write_path(policy, project, raw_path, action, base=None):
    """Denial or None for writing raw_path under this policy. Shared by the
    Write/Edit tools and by Bash mutation targets."""
    role = policy["role"]
    _, rel = _resolve(project, raw_path, base=base)
    if rel is None:
        return Denial("path-escapes-repo", action,
                      f"{raw_path!r} resolves outside the project (symlink or ..).",
                      "Write inside the project, inside the contract.")
    receipt_rel = policy.get("receipt_path", DEFAULT_RECEIPT)
    if rel == receipt_rel:
        if role == "expert":
            return Denial("role-separation", action,
                          "Role 'expert' is read-only; only workers write.",
                          "Hand the contract to a worker.")
        return None
    if any(rel == p.rstrip("/") or rel.startswith(p) for p in PROTECTED_PREFIXES):
        return Denial("protected-path", action,
                      f"{rel} is protected (.layer0/.claude/.git): the session "
                      "cannot edit its own policy, hooks, or git internals.",
                      "Ask the human to change policy/hooks outside the session.")
    if role == "expert":
        return Denial("role-separation", action,
                      "Role 'expert' is read-only; only workers write.",
                      "Hand the contract to a worker.")
    hub = is_hub(rel) or any(glob_match(p, rel) for p in policy.get("hub_files", []))
    if hub and not policy.get("human_approved_hub", False):
        return Denial("hub-file-needs-approval", action,
                      f"{rel} is a hub file (lockfile/migration/barrel or listed "
                      "in policy hub_files).",
                      "Serialise under one owner with human approval "
                      "(human_approved_hub), or regenerate after merge.")
    authorized = policy.get("authorized_files", [])
    if not any(glob_match(p, rel) for p in authorized):
        return Denial("outside-authorized-files", action,
                      f"{rel} is not authorised by {authorized}.",
                      "Amend the contract through Main, then re-schedule waves.")
    return None


# --------------------------------------------------------------------------
# Bash best-effort mutation detection (documented: not a security boundary)
# --------------------------------------------------------------------------

_MUTATING = {"rm", "mv", "cp", "tee", "touch", "mkdir", "rmdir", "chmod",
             "chown", "ln", "install", "truncate", "shred", "patch"}
_GIT_MUTATING = {"commit", "push", "checkout", "switch", "reset", "clean",
                 "restore", "stash", "merge", "rebase", "cherry-pick",
                 "apply", "am", "rm", "mv", "init", "clone"}
_INTERPRETER_WRITE = re.compile(
    r"(open\s*\([^)]*['\"][wa]|\.write_(text|bytes)\s*\(|os\.(remove|unlink|rename|"
    r"replace|mkdir|rmdir)\s*\(|shutil\.(rmtree|move|copy)|fs\.(writeFile|rm|unlink|"
    r"rename|mkdir)|writeFileSync|rmSync|unlinkSync)")


def _segments(command):
    """Tokenise respecting quotes; split on ; && || | & .
    Redirect operators stay as tokens inside their segment."""
    lex = shlex.shlex(command, posix=True, punctuation_chars=";|&<>")
    lex.whitespace_split = True
    tokens = list(lex)  # ValueError on unbalanced quotes
    segments, current = [], []
    for tok in tokens:
        if tok in (";", "&&", "||", "|", "&"):
            if current:
                segments.append(current)
            current = []
        else:
            current.append(tok)
    if current:
        segments.append(current)
    return segments


def _path_args(args):
    """Non-flag arguments (a token containing '=' before any '/' is a
    key=value, not a path)."""
    return [a for a in args if a and not a.startswith("-") and "=" not in a.split("/")[0]]


def _check_bash(policy, project, command, action):
    try:
        segments = _segments(command)
    except ValueError:
        return Denial("bash-unparseable", action,
                      "Bash command could not be parsed (unbalanced quotes).",
                      "Simplify the command or use Write/Edit inside the contract.")
    base = os.path.realpath(project)
    for seg in segments:
        # Redirect targets mutate regardless of the command.
        for i, tok in enumerate(seg):
            if tok in (">", ">>") and i + 1 < len(seg):
                target = seg[i + 1]
                if target in ("/dev/null", "/dev/stdout", "/dev/stderr"):
                    continue
                denial = _check_write_path(policy, project, target, action, base=base)
                if denial:
                    return denial
        # Strip leading env assignments / wrappers; sudo is denied outright.
        words = [t for t in seg if t not in (">", ">>", "<", "<<")]
        while words and (re.match(r"^[A-Za-z_][A-Za-z0-9_]*=", words[0])
                         or words[0] in ("sudo", "command", "env")):
            if words[0] == "sudo":
                return Denial("bash-mutation-outside-contract", action,
                              "sudo in Bash is outside the write contract.",
                              "Ask the human; do not escalate from a worker session.")
            words = words[1:]
        if not words:
            continue
        cmd = os.path.basename(words[0])
        args = words[1:]
        if cmd == "cd" and args:
            dest = args[0] if os.path.isabs(args[0]) else os.path.join(base, args[0])
            base = os.path.realpath(dest)
            continue
        if cmd == "xargs" and any(os.path.basename(a) in _MUTATING for a in args):
            return Denial("bash-mutation-outside-contract", action,
                          "xargs driving a mutating command cannot be checked "
                          "against the contract.",
                          "Mutate explicit paths inside the contract instead.")
        if cmd == "git":
            sub = next((a for a in args if not a.startswith("-")), None)
            if sub in _GIT_MUTATING:
                return Denial("bash-mutation-outside-contract", action,
                              f"'git {sub}' mutates the repository outside the "
                              "write contract (.git is protected).",
                              "Leave git state changes to Main/human after the receipt.")
            continue
        if cmd in ("sed", "perl") and any(a.startswith("-i") for a in args):
            targets = _path_args(args)[1:]  # first non-flag is the script
            if not targets:
                return Denial("bash-mutation-outside-contract", action,
                              f"{cmd} -i with no identifiable target file.",
                              "Use Edit inside the contract instead.")
            for target in targets:
                denial = _check_write_path(policy, project, target, action, base=base)
                if denial:
                    return denial
            continue
        if cmd == "dd":
            targets = [a[3:] for a in args if a.startswith("of=")]
            if not targets:
                return Denial("bash-mutation-outside-contract", action,
                              "dd with no of= target cannot be checked.",
                              "Use Write/Edit inside the contract instead.")
            for target in targets:
                if target != "/dev/null":
                    denial = _check_write_path(policy, project, target, action, base=base)
                    if denial:
                        return denial
            continue
        if cmd in ("python", "python3", "node", "ruby", "perl") and \
                any(a in ("-c", "-e") for a in args) and _INTERPRETER_WRITE.search(command):
            return Denial("bash-mutation-outside-contract", action,
                          f"{cmd} one-liner appears to write/delete files; "
                          "interpreter writes cannot be checked against the contract.",
                          "Use Write/Edit inside the contract instead.")
        if cmd in _MUTATING:
            targets = _path_args(args)
            if cmd in ("cp", "ln", "install") and targets:
                targets = targets[-1:]  # destination is what gets written
            if cmd in ("chmod", "chown") and targets:
                targets = targets[1:]  # first arg is mode/owner, not a path
            # mv: source and destination both mutate, check all targets.
            if not targets:
                return Denial("bash-mutation-outside-contract", action,
                              f"'{cmd}' with no identifiable target path.",
                              "Mutate explicit paths inside the contract instead.")
            for target in targets:
                denial = _check_write_path(policy, project, target, action, base=base)
                if denial:
                    return denial
    return None


# --------------------------------------------------------------------------
# Spawn gate
# --------------------------------------------------------------------------

def _check_spawn(policy, project, action):
    spawn = policy.get("spawn", {})
    role = policy["role"]
    child = spawn.get("child_role", "worker")
    depth = spawn.get("depth", {"main": 1, "expert": 2}.get(role, 3))
    cap = spawn.get("budget_cap_usd")
    if cap is None and role != "worker":
        return Denial("budget-cap", action,
                      "No spawn budget cap in policy (spawn.budget_cap_usd).",
                      "Set a hard budget cap in .layer0/policy.json before spawning.")
    denial = check_spawn(role, child, depth, spawn.get("spent_usd", 0), cap or 0)
    if denial:
        return Denial(denial.rule, action, denial.reason, denial.to_proceed)
    max_spawns = spawn.get("max_spawns")
    if max_spawns is not None:
        try:
            count = _spawn_count(project)
        except PolicyError as exc:
            return Denial("malformed-policy", action, str(exc),
                          "Fix .layer0/state.json (human, outside the session).")
        if count >= max_spawns:
            return Denial("max-spawns", action,
                          f"Spawn count {count} reached policy max_spawns {max_spawns}.",
                          "Return a receipt to Main; let Main re-plan or raise the cap.")
    return None


# --------------------------------------------------------------------------
# Hook handlers. Each returns (exit_code, output_dict_or_None); exit is
# always 0 because the decision travels in the JSON, per the hook contract.
# --------------------------------------------------------------------------

def _parse_payload(raw):
    if isinstance(raw, dict):
        return raw
    if isinstance(raw, (bytes, bytearray)):
        raw = raw.decode("utf-8", "replace")
    if isinstance(raw, str):
        return json.loads(raw)
    raise ValueError("hook payload must be a JSON object")


def _deny_output(denial):
    return {"hookSpecificOutput": {
        "hookEventName": "PreToolUse",
        "permissionDecision": "deny",
        "permissionDecisionReason":
            f"[layer0:{denial.rule}] {denial.reason} Fix: {denial.to_proceed}"}}


def _shadow_output(action, denial, verb="deny"):
    return {"systemMessage":
            f"Layer 0 shadow: would {verb} {action}. "
            f"[layer0:{denial.rule}] {denial.reason} Fix: {denial.to_proceed} "
            "(logged to .layer0/audit.jsonl)"}


def handle_pre_tool_use(raw):
    try:
        payload = _parse_payload(raw)
        if not isinstance(payload, dict):
            raise ValueError("hook payload must be a JSON object")
        tool = payload.get("tool_name")
        tool_input = payload.get("tool_input", {})
        if not isinstance(tool, str) or not isinstance(tool_input, dict):
            raise ValueError("hook payload needs tool_name (str) and tool_input (object)")
    except (ValueError, TypeError) as exc:
        denial = Denial("malformed-hook-payload", "PreToolUse",
                        f"Unparseable hook payload: {exc}. Failing closed.",
                        "Fix the hook registration/payload; Layer 0 does not guess.")
        return 0, _deny_output(denial)
    if tool not in GATED_TOOLS:
        return 0, None  # read-only/unknown: no decision, normal flow
    project = payload.get("cwd") or os.getcwd()
    if tool in WRITE_TOOLS:
        raw_path = tool_input.get("notebook_path") or tool_input.get("file_path")
        action = f"{tool} {raw_path}"
    elif tool == "Bash":
        action = f"Bash({tool_input.get('command', '')!r})"
    else:
        action = f"{tool} spawn"
    try:
        policy = load_policy(project)
    except PolicyError as exc:
        denial = Denial("malformed-policy", action, f"{exc}. Failing closed.",
                        "Fix .layer0/policy.json (human, outside the session).")
        _audit(project, None, "PreToolUse", action, "DENY", denial)
        return 0, _deny_output(denial)

    if tool in WRITE_TOOLS:
        if not isinstance(raw_path, str) or not raw_path:
            denial = Denial("malformed-hook-payload", action,
                            f"{tool} payload has no file_path/notebook_path.",
                            "Fix the hook payload; Layer 0 does not guess.")
        else:
            denial = _check_write_path(policy, project, raw_path, action)
    elif tool == "Bash":
        command = tool_input.get("command")
        if not isinstance(command, str) or not command.strip():
            denial = Denial("malformed-hook-payload", action,
                            "Bash payload has no command.",
                            "Fix the hook payload; Layer 0 does not guess.")
        else:
            denial = _check_bash(policy, project, command, action)
    else:
        denial = _check_spawn(policy, project, action)

    shadow = policy["mode"] == "shadow"
    if denial is None:
        if tool in SPAWN_TOOLS:
            try:
                _record_spawn(project)  # counts in shadow too: the spawn happens
            except (OSError, PolicyError) as exc:
                if not shadow:
                    denial = Denial("malformed-policy", action,
                                    f"Could not record spawn: {exc}. Failing closed.",
                                    "Fix .layer0/state.json (human, outside the session).")
        if denial is None:
            audited = _audit(project, policy, "PreToolUse", action, "ALLOW", None)
            if not audited and not shadow:
                denial = Denial("audit-unavailable", action,
                                "Could not write .layer0/audit.jsonl. Failing closed.",
                                "Make .layer0 writable; unaudited writes are not allowed.")
            else:
                return 0, {"systemMessage": f"[layer0] allowed: {action}"}
    decision = "WOULD_DENY" if shadow else "DENY"
    _audit(project, policy, "PreToolUse", action, decision, denial)
    if shadow:
        return 0, _shadow_output(action, denial)
    return 0, _deny_output(denial)


def handle_stop(raw):
    try:
        payload = _parse_payload(raw)
        if not isinstance(payload, dict):
            raise ValueError("hook payload must be a JSON object")
    except (ValueError, TypeError) as exc:
        return 0, {"decision": "block",
                   "reason": f"[layer0:malformed-hook-payload] Unparseable Stop "
                             f"payload: {exc}. Failing closed."}
    project = payload.get("cwd") or os.getcwd()
    action = "Stop"
    try:
        policy = load_policy(project)
    except PolicyError as exc:
        denial = Denial("malformed-policy", action, f"{exc}. Failing closed.",
                        "Fix .layer0/policy.json (human, outside the session).")
        _audit(project, None, "Stop", action, "BLOCK", denial)
        return 0, {"decision": "block",
                   "reason": f"[layer0:{denial.rule}] {denial.reason} Fix: {denial.to_proceed}"}

    denial = None
    if policy.get("receipt_required", True):
        receipt_rel = policy.get("receipt_path", DEFAULT_RECEIPT)
        _, rel = _resolve(project, receipt_rel)
        receipt_file = Path(project) / receipt_rel
        if rel is None:
            denial = Denial("receipt-missing", action,
                            f"Receipt path {receipt_rel} resolves outside the project.",
                            "Point receipt_path inside the project.")
        elif not receipt_file.is_file():
            denial = Denial(
                "receipt-missing", action,
                f"No receipt at {receipt_rel}; 'done' without evidence is rejected.",
                f"Write {receipt_rel} with task_id, files_changed, diff_summary, "
                "commands_run, exit_codes, artefacts and not_tested (actual "
                "commands and exit codes, not claims), then finish.")
        else:
            try:
                receipt = json.loads(receipt_file.read_text(encoding="utf-8"))
                if not isinstance(receipt, dict):
                    raise ValueError("receipt must be a JSON object")
            except (OSError, ValueError) as exc:
                denial = Denial("receipt-malformed", action,
                                f"Receipt at {receipt_rel} is unreadable/malformed: {exc}.",
                                "Rewrite the receipt as a JSON object with the required fields.")
            else:
                denial = verify_receipt(receipt)
                if denial is None and policy.get("task_id") \
                        and receipt.get("task_id") != policy["task_id"]:
                    denial = Denial("receipt-task-mismatch", action,
                                    f"Receipt task_id {receipt.get('task_id')!r} does not "
                                    f"match policy task_id {policy['task_id']!r}.",
                                    "Write the receipt for this task, not another one.")
                if denial is None:
                    files = receipt.get("files_changed")
                    if not isinstance(files, list) or not all(
                            isinstance(f, str) for f in files):
                        denial = Denial("receipt-malformed", action,
                                        "files_changed must be a list of path strings.",
                                        "List every file actually changed.")
                    else:
                        for f in files:
                            if f == receipt_rel:
                                continue
                            bad = _check_write_path(policy, project, f, action)
                            if bad:
                                denial = Denial(
                                    "receipt-outside-contract", action,
                                    f"Receipt claims {f} changed, but: {bad.reason}",
                                    "Revert out-of-contract changes or amend the "
                                    "contract through Main, then rewrite the receipt.")
                                break
    shadow = policy["mode"] == "shadow"
    if denial is None:
        _audit(project, policy, "Stop", action, "ALLOW", None)
        return 0, None  # no decision: normal stop flow
    _audit(project, policy, "Stop", action, "WOULD_BLOCK" if shadow else "BLOCK", denial)
    if shadow:
        return 0, _shadow_output(action, denial, verb="block")
    return 0, {"decision": "block",
               "reason": f"[layer0:{denial.rule}] {denial.reason} Fix: {denial.to_proceed}"}


# --------------------------------------------------------------------------
# Install helper
# --------------------------------------------------------------------------

def _hook_command(subcommand):
    package_parent = Path(__file__).resolve().parents[2]
    return (f"PYTHONPATH={shlex.quote(str(package_parent))} "
            f"{shlex.quote(sys.executable or 'python3')} -m layer0 {subcommand}")


def _merge_hooks(settings):
    """Add/refresh Layer 0 hook entries in a settings dict. Returns changed?"""
    hooks = settings.setdefault("hooks", {})
    if not isinstance(hooks, dict):
        raise PolicyError(".claude/settings.json 'hooks' must be an object")
    changed = False
    for event, matcher, sub in (("PreToolUse", MATCHER, "hook-pre-tool-use"),
                                ("Stop", "", "hook-stop")):
        entries = hooks.setdefault(event, [])
        if not isinstance(entries, list):
            raise PolicyError(f".claude/settings.json hooks.{event} must be a list")
        command = _hook_command(sub)
        desired = {"matcher": matcher,
                   "hooks": [{"type": "command", "command": command,
                              "onFailure": "block"}]}
        existing = None
        for entry in entries:
            if isinstance(entry, dict) and isinstance(entry.get("hooks"), list):
                for h in entry["hooks"]:
                    if isinstance(h, dict) and sub in str(h.get("command", "")):
                        existing = entry
        if existing is None:
            entries.append(desired)
            changed = True
        elif existing != desired:
            entries[entries.index(existing)] = desired
            changed = True
    return changed


def install_claude(project, dry_run=False):
    """Idempotently merge Layer 0 hooks into .claude/settings.json (backing
    up the previous file to settings.json.bak when it changes) and write a
    sample shadow policy if none exists. Refuses malformed settings."""
    project = Path(project)
    settings_path = project / ".claude" / "settings.json"
    policy_path = project / ".layer0" / "policy.json"
    settings, original = {}, None
    if settings_path.is_file():
        original = settings_path.read_text(encoding="utf-8")
        try:
            settings = json.loads(original)
        except ValueError as exc:
            raise PolicyError(f"{settings_path} is malformed JSON ({exc}); refusing "
                              "to overwrite it. Fix it and re-run.") from exc
        if not isinstance(settings, dict):
            raise PolicyError(f"{settings_path} must contain a JSON object; refusing.")
    changed = _merge_hooks(settings)
    policy_exists = policy_path.is_file()
    result = {
        "settings_path": str(settings_path),
        "settings_status": "updated" if changed else "already installed",
        "policy_path": str(policy_path),
        "policy_status": "kept existing" if policy_exists else "written",
        "dry_run": dry_run,
    }
    if dry_run:
        return result
    if changed:
        settings_path.parent.mkdir(parents=True, exist_ok=True)
        if original is not None:
            settings_path.with_suffix(".json.bak").write_text(original, encoding="utf-8")
        settings_path.write_text(json.dumps(settings, indent=2) + "\n", encoding="utf-8")
    if not policy_exists:
        policy_path.parent.mkdir(parents=True, exist_ok=True)
        policy_path.write_text(json.dumps(sample_policy(), indent=2) + "\n",
                               encoding="utf-8")
    return result
