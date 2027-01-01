"""Layer 0: deterministic policy kernel for coding agents.

Fail-closed checks for the four decisions a model should never make alone:
spawning, writing, wave scheduling, and accepting a worker receipt.
Stdlib only. See docs/SPEC-v3.md for the full design.
"""
from dataclasses import dataclass, field
import posixpath

HUB_BASENAMES = {"package-lock.json", "yarn.lock", "pnpm-lock.yaml",
                 "Cargo.lock", "go.sum", "index.ts", "index.js", "__init__.py"}
HUB_MARKERS = ("migrations/", "alembic/versions/")
MAX_DEPTH = 2  # Main -> Expert -> Worker
ROLES = {"main", "expert", "worker"}


@dataclass(frozen=True)
class Denial:
    rule: str
    offending_call: str
    reason: str
    to_proceed: str
    denied: bool = True

    def to_dict(self):
        return {"denied": True, "rule": self.rule, "call": self.offending_call,
                "reason": self.reason, "to_proceed": self.to_proceed}


@dataclass(frozen=True)
class WriteContract:
    task_id: str
    owner: str
    files: tuple
    symbols: tuple = ()               # exports/interfaces this contract changes
    depends_on_symbols: tuple = ()
    human_approved: bool = False

    @classmethod
    def from_dict(cls, d):
        return cls(task_id=d["task_id"], owner=d.get("owner", ""),
                   files=tuple(d.get("files", ())),
                   symbols=tuple(d.get("symbols", ())),
                   depends_on_symbols=tuple(d.get("depends_on_symbols", ())),
                   human_approved=bool(d.get("human_approved", False)))


def _norm(path):
    """Normalize a repo-relative path; return None if it escapes the repo."""
    if not path or path.startswith("/") or "\\" in path:
        return None
    n = posixpath.normpath(path)
    if n.startswith("../") or n == ".." or n == ".":
        return None
    return n


def is_hub(path):
    return path.rsplit("/", 1)[-1] in HUB_BASENAMES or any(m in path for m in HUB_MARKERS)


def check_spawn(parent_role, child_role, depth, spent_usd, cap_usd):
    """None = allowed. Workers cannot spawn; depth and budget are hard caps."""
    call = f"spawn(parent={parent_role}, child={child_role}, depth={depth})"
    if parent_role not in ROLES or child_role not in ROLES:
        return Denial("unknown-role", call, f"Roles must be one of {sorted(ROLES)}.",
                      "Use main/expert/worker.")
    if parent_role == "worker":
        return Denial("workers-cannot-spawn", call, "Workers are leaves.",
                      "Return a receipt to Main; let Main spawn.")
    if depth > MAX_DEPTH:
        return Denial("max-spawn-depth", call, f"Depth {depth} exceeds cap {MAX_DEPTH}.",
                      "Flatten the task or escalate to Main.")
    if cap_usd <= 0 or spent_usd >= cap_usd:
        return Denial("budget-cap", call,
                      f"Spent ${spent_usd:.2f} of ${cap_usd:.2f} cap.",
                      "Get a human-approved cap increase.")
    return None


def decide_mode(*, separable_parts, high_value, needs_exploration,
                est_solo_cost_usd, est_hierarchy_cost_usd):
    """Hierarchy is earned per task (spec section 2), not mandatory.

    Returns (mode, reasons). Mode A solo, B assisted, C full hierarchy.
    """
    reasons = []
    if separable_parts >= 2 and high_value:
        if est_hierarchy_cost_usd < est_solo_cost_usd * 1.5:
            reasons.append(f"{separable_parts} separable parts, high value, "
                           "hierarchy cost passes counterfactual-spend test")
            return "C", reasons
        reasons.append("separable but hierarchy costs too much vs solo")
    if needs_exploration:
        reasons.append("exploration/review help is cheap and read-only")
        return "B", reasons
    reasons.append("default: one strong code-aware agent")
    return "A", reasons


def check_write(contract, role, path):
    """Fail closed: no contract, wrong role, escaping/unauthorised/hub path."""
    call = f"write(role={role}, path={path})"
    norm = _norm(path)
    if norm is None:
        return Denial("path-escapes-repo", call,
                      f"{path!r} is absolute or escapes the repository.",
                      "Use a repo-relative path inside the contract.")
    if contract is None:
        return Denial("missing-write-contract", call,
                      "No write contract registered for this task.",
                      "Submit a contract and get it scheduled first.")
    if role != "worker":
        return Denial("role-separation", call,
                      f"Role '{role}' is read-only; only workers write.",
                      "Hand the contract to a worker.")
    allowed = {_norm(f) for f in contract.files}
    if norm not in allowed:
        return Denial("outside-authorized-files", call,
                      f"{norm} is not in {sorted(a for a in allowed if a)}.",
                      "Amend the contract through Main, then re-schedule waves.")
    if is_hub(norm) and not contract.human_approved:
        return Denial("hub-file-needs-approval", call,
                      f"{norm} is a hub file (lockfile/migration/barrel).",
                      "Serialise under one owner with human approval, "
                      "or regenerate after merge.")
    return None


def conflicts(a, b):
    """Why two contracts cannot share a wave, or None. Computed, not declared."""
    fa = {_norm(f) for f in a.files}; fb = {_norm(f) for f in b.files}
    if fa & fb:
        return f"same file(s): {sorted(fa & fb)}"
    shared = set(a.symbols) & set(b.symbols)
    if shared:
        return f"same symbol(s): {sorted(shared)}"
    dep = (set(a.depends_on_symbols) & set(b.symbols)) | \
          (set(b.depends_on_symbols) & set(a.symbols))
    if dep:
        return f"one changes a symbol the other depends on: {sorted(dep)}"
    if any(is_hub(f) for f in fa if f) and any(is_hub(f) for f in fb if f):
        return "both touch hub files"
    return None


def schedule_waves(contracts):
    """Greedy wave packing: earliest wave with no conflict. Returns task-id waves."""
    waves = []
    for c in contracts:
        for wave in waves:
            if all(conflicts(c, o) is None for o in wave):
                wave.append(c); break
        else:
            waves.append([c])
    return [[c.task_id for c in w] for w in waves]


REQUIRED_RECEIPT_FIELDS = ("task_id", "files_changed", "diff_summary",
                           "commands_run", "exit_codes", "artefacts", "not_tested")


def verify_receipt(receipt):
    """Reject evidence-free 'done' claims. No artefacts / hidden failure /
    no explicit not-tested list = rejected, however green the ticks look."""
    call = f"verify_receipt(task={receipt.get('task_id', '?')})"
    missing = [f for f in REQUIRED_RECEIPT_FIELDS
               if f not in receipt or (f != "not_tested" and not receipt[f])]
    if missing:
        return Denial("receipt-missing-evidence", call,
                      f"Missing or empty: {', '.join(missing)}.",
                      "Attach the artefacts and commands actually run.")
    if len(receipt["commands_run"]) != len(receipt["exit_codes"]):
        return Denial("receipt-missing-evidence", call,
                      "commands_run and exit_codes lengths differ.",
                      "Report one exit code per command.")
    if any(c != 0 for c in receipt["exit_codes"]):
        return Denial("receipt-failing-commands", call,
                      f"Non-zero exit codes: {receipt['exit_codes']}.",
                      "Fix the failure or escalate; do not claim done.")
    return None


@dataclass
class AuditLog:
    """Append-only in-memory record of every Layer 0 decision."""
    entries: list = field(default_factory=list)

    def record(self, action, denial):
        self.entries.append({"action": action,
                             "decision": "denied" if denial else "allowed",
                             "rule": denial.rule if denial else None})
        return denial
