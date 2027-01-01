# Agent Hierarchy — Layer 0

**A deterministic policy kernel for coding agents.** Models propose; Layer 0
decides what is allowed. No model gets to grade its own homework.

Multi-agent coding setups fail in predictable ways: workers write outside
their scope, parallel agents collide on shared interfaces (not just shared
files), experts edit code they were only meant to review, budgets drift, and
"done" arrives with green ticks and no evidence. Layer 0 is the small,
boring, mechanical layer that prevents exactly those failures — fail-closed,
with a structured denial naming the rule and what would make the call legal.

## Architecture: hierarchy earned per task

Three tiers, but only when the task earns them (full spec: `docs/SPEC-v3.md`):

- **Neon (Main)** — coordinator, code-aware by exception. Decides how much
  machinery a task earns; approves anything irreversible with the human.
- **Carbon (Domain experts)** — read-only diagnosis and review. They produce
  evidence-bearing reports and write contracts; they never write code.
- **Helium (Scoped workers)** — surgical execution inside a write contract,
  in isolated worktrees. Leaves: they cannot spawn.
- **Layer 0** — this package. Deterministic policy/wave kernel sitting under
  all three: spawn rules, write contracts, conflict-aware wave scheduling,
  receipt verification, audit log.
- **Verifier gate** — deterministic judgement of the merged result.

Modes: **A Solo** (default, one strong agent), **B Assisted** (read-only
explorers/reviewers), **C Hierarchy** (full Neon → Carbon → Helium for large,
separable, high-value work). `decide_mode()` encodes the spawn gate,
including a counterfactual-spend test: if the hierarchy costs much more
than solo, it doesn't run.

## What Layer 0 enforces

| Check | Rule examples |
|---|---|
| `check_spawn` | workers cannot spawn · depth cap 2 · hard budget cap · unknown role fails closed |
| `check_write` | no contract = no write · experts read-only · outside authorised files denied · hub files (lockfiles, migrations, barrels) need human approval · path traversal denied |
| `schedule_waves` | conflicts computed from files, changed symbols, symbol dependencies, hub files — disjoint files can still conflict |
| `verify_receipt` | "done" without artefacts, commands, exit codes, or an explicit not-tested list is rejected |
| `AuditLog` | every decision recorded, allowed or denied |

## Quickstart

Stdlib-only Python 3.10+. No dependencies.

```bash
python3 -m layer0 demo          # billing example: hidden symbol conflict caught
python3 -m layer0 demo-adapter  # Claude Code hook payloads vs a temp project
python3 -m unittest discover -s tests -v
```

Use it from any harness, as a library:

```python
from layer0 import WriteContract, check_write, schedule_waves

metering = WriteContract("metering", "w1", ("src/metering.py",), symbols=("UsageEvent",))
pricing  = WriteContract("pricing",  "w2", ("src/pricing.py",),
                         depends_on_symbols=("UsageEvent",))
schedule_waves([metering, pricing])   # [['metering'], ['pricing']] — sequenced
check_write(metering, "worker", "src/pricing.py")  # Denial(outside-authorized-files)
```

Or as a CLI gate (JSON in, JSON verdict out, exit 0 = allowed, 1 = denied):

```bash
echo '{"contract":{"task_id":"m","files":["src/metering.py"]},
       "role":"worker","path":"src/pricing.py"}' | python3 -m layer0 check-write
```

## Claude Code adapter (tool-call interception)

`layer0/adapters/claude_code.py` wires Layer 0 into Claude Code hooks:
`PreToolUse` for Write/Edit/MultiEdit/NotebookEdit/Bash/Task/Agent, and a
`Stop` gate that rejects "done" without a complete evidence receipt.

```bash
python3 -m layer0 install-claude --project /path/to/project
```

That idempotently merges the hooks into `.claude/settings.json` (previous
file backed up to `settings.json.bak`, malformed settings refused, never
duplicated on re-run) and writes a sample **shadow** policy to
`.layer0/policy.json` if none exists. The hook command pins `PYTHONPATH` to
this checkout, so re-run install if you move it. Then:

1. Edit `.layer0/policy.json`: `role`, `task_id`, `authorized_files` (globs:
   `*` stays in one segment, `**` crosses, slash-less matches basename),
   `hub_files`, spawn caps (`budget_cap_usd`, `max_spawns`, `depth`).
2. Run sessions in `"mode": "shadow"`: nothing blocks, every would-be denial
   is logged as `WOULD_DENY`/`WOULD_BLOCK` to `.layer0/audit.jsonl`.
3. Read the audit log, fix the contract, then set `"mode": "enforce"`.

Enforce semantics, all fail-closed (malformed hook JSON or policy denies,
never allows): writes outside `authorized_files` denied; hub files need
`human_approved_hub`; experts read-only; workers cannot spawn and spawn
budget/depth/count caps are hard; paths are `realpath`-resolved so symlinks
escaping the contract are denied on their real target; `.layer0/`, `.claude/`
and `.git/` are protected so the session cannot edit its own policy or hooks
(the receipt file is the one exception); Stop requires a receipt passing
`verify_receipt` for this task with `files_changed` inside the contract.
The adapter never emits `permissionDecision="allow"`, so allowed calls still
go through the host's normal permission flow. Every decision is appended to
`.layer0/audit.jsonl`.

## Honest limitations

This is an MVP policy core, not a production orchestrator:

- **Interception is Claude Code hooks only**, verified against simulated
  payloads from the documented schema, not a live session. MCP tools and
  other harnesses are not gated. A worktree is collision isolation, not a
  sandbox.
- **Bash checking is best-effort, not a security boundary**: redirects and
  common mutating commands are checked against the contract, but arbitrary
  scripts, build tools and encoded commands can mutate files unseen.
- **Symbol closure is declared** on the contract, not derived from your
  codebase. Deriving it needs an AST/import-graph pass per language.
- **No worktrees, merge queue, or cost accounting** yet. The adapter's audit
  log and spawn counter persist in `.layer0/`; the core `AuditLog` is
  in-memory. Receipt checking is completeness only — hash-chained,
  kernel-minted receipts are not built, so a receipt can still lie.
- **Wave packing is greedy**, not optimal.
- Tiering savings are modest and conditional (~20–25% where it fits, per
  the spec's cost model) — anyone promising 40–60% is selling something.
  The metric that matters is cost per merged PR.

## Roadmap

1. ~~Tool-call interception adapter (Claude Code hooks)~~ — done, shadow +
   enforce; MCP proxy and live-session verification still open
2. Kernel-minted hash-chained receipts + verify command
3. Symbol-closure derivation from Python + TypeScript ASTs
4. Worktree lifecycle + merge queue verifying the merged result
5. Cost-per-merged-PR accounting + budget circuit breakers
6. Five-arm evaluation harness with pre-set falsification criteria (spec §12)

## Evidence

`EVIDENCE.md` contains the actual test/demo/CLI runs with exit codes,
including a red-before-green proof: disabling the authorised-files rule
turns the suite red. We test the running code, not green ticks.

## Licence

MIT — see `LICENSE`.
## Progress

**Layer 0 MVP: 15%** `███░░░░░░░░░░░░░░░░░`

See [PROGRESS.md](PROGRESS.md) for milestones. A milestone counts only when tests/demo evidence exists.
