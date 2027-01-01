---
title: Agent Hierarchy Map — Neon → Carbon → Helium Spec
version: 3.0.0
date: 2026-12-27
architecture: adaptive-tiered (solo default, hierarchy when earned)
models:
  main_agent: Gemini Neon
  domain_experts: Gemini Carbon
  scoped_workers: Gemini Helium
max_spawn_depth: 2
governance_mode: fail-closed
evaluation_target: cost-per-merged-pr
supersedes: 2.0.0 (2026-12-25)
---

# Agent Hierarchy Map: Neon → Carbon → Helium

This is the operating specification for a **model-routed, context-isolated coding agent system** with a deterministic governance kernel (Layer 0) and three model tiers: Neon plans and coordinates, Carbon diagnoses and reviews, Helium executes scoped edits.

The central change in v3: **the hierarchy is earned per task, not mandatory.** One strong, code-aware agent is the default. Read-only subagents are added when exploration or review would flood the main context. The full Neon → Carbon → Helium hierarchy, with parallel worktree workers, is reserved for work that is large, demonstrably separable, and valuable enough to pay the coordination cost.

## What changed from v2

| v2 rule | v3 rule | Reason |
| :--- | :--- | :--- |
| Three tiers for every task | Three modes; solo is the default | Multi-agent coding often costs more and can be less accurate on small or tightly coupled work |
| Main sees zero code | Main is code-aware by exception | A blind Main cannot detect a wrong expert |
| File lists decide parallelism | Symbol and dependency closure decide | Disjoint files can still share interfaces and break each other |
| 40–60% cost saving claimed | Saving must be proven per deployment | The arithmetic does not hold at current tier prices (Section 9) |
| 2K MCP schema cap | Soft, measured schema budget | A hard 2K cap is below realistic post-optimisation levels |
| Layer 0 checks permissions | Layer 0 also checks conflicts, merges, cost, state | Governance should read and verify more, mechanically |

Kept unchanged in spirit: Layer 0 as deterministic code, write contracts before any write, verbatim context packets, worktree isolation for parallel writes, a deterministic verifier gate, fail-closed denials, and human approval for irreversible actions.

## 1. Design principles

1. **Strict on boundaries, flexible on information.** Permissions, budgets, spawn depth, and irreversible actions never bend. What an agent may *read* to check its work should bend whenever the evidence looks wrong.
2. **Strictness scales with risk.** A reversible edit in a worktree needs a light gate. A protected merge, delete, deploy, payment, or external message needs a hard human gate. Uniform strictness makes agents route around the system.
3. **Start simple, scale intelligently.** Add a tier, a subagent, or a wave only when the task shape demands it, and be able to say why.
4. **Context isolation is a tool, not a virtue.** Keep noise (search dumps, logs, raw files) out of Main by default, but never at the cost of Main being unable to verify a claim.
5. **Every claim carries evidence.** Diagnoses cite `file:line`. Reports attach diffs and verifier output. Confidence without evidence is treated as no confidence.
6. **Deterministic where possible, model judgement where necessary.** Anything that can be checked by code — permissions, conflicts, tests, budgets, hashes — is checked by code in Layer 0 or the verifier gate, never left to a prompt.
7. **Measure cost per merged result, not cost per token.** Cheap tokens that produce rework, retries, or rejected patches are expensive.

## 2. Operating modes and the spawn gate

Every task starts in Mode A. Escalation is a decision Main must justify against the gate criteria below, and Layer 0 records the decision and its justification in the audit log.

### Mode A — Solo (default)

One code-aware agent (Neon, or Carbon for hard problems) reads, edits, runs tests, and reports. No subagents. This is the correct mode for most tasks: bug fixes, small features, refactors in one area, anything tightly coupled, and anything where the plan fits in one context window.

### Mode B — Assisted

Main stays code-aware and keeps write authority, but spawns **read-only** subagents for work that would flood its context or benefit from a second opinion: codebase exploration, log or documentation search, independent review of a diff, test-failure triage. Subagents return condensed, evidence-bearing reports; they never write. Parallel read-only subagents are cheap to coordinate because they cannot conflict.

### Mode C — Hierarchy (full Neon → Carbon → Helium)

Main coordinates; Carbon experts diagnose per domain and emit write contracts; Helium workers execute scoped edits in isolated worktrees in conflict-free waves; the verifier gate and merge queue integrate the result. This mode exists for large, separable, high-value work: multi-module features, migrations with independent slices, broad mechanical changes with clear interfaces.

### The spawn gate

Before entering Mode B or C, Main must answer, in the audit log:

1. **Decomposability:** Can the work be split into parts with explicit interfaces, such that each part can be specified without knowing the others' internals? If the parts must co-evolve, stay in Mode A.
2. **Context pressure:** Does the work genuinely exceed one context window, or would exploration flood Main? If not, stay in Mode A.
3. **Parallelism value:** Is wall-clock time worth the extra tokens? Parallel agents trade cost for speed; say which you are buying.
4. **Counterfactual spend:** Would the same budget spent on one stronger agent, more retries, or better tests plausibly beat the multi-agent setup? If yes, spend it there.
5. **Verifiability:** Can each part be verified independently, and the merged result verified as a whole? If not, do not parallelise writes.

Rule of thumb from the evidence (Section 11): research-style, breadth-first work parallelises well; tightly coupled coding does not. When in doubt, Mode A with a Mode B reviewer is the safe escalation, not Mode C.

## 3. Roles and model tiers

Prices below are the December 2026 list prices this spec was costed against (per 1M tokens, input/output). Treat them as configuration, not constants: Layer 0 reads current prices from config and the cost model in Section 9 must be re-run when they change.

| Tier | Model | Price | Role in one line |
| :--- | :--- | ---: | :--- |
| Layer 0 | None (deterministic code) | $0 LLM | Policy, scheduling, budgets, audit |
| Main | Gemini Neon | $3 / $15 | Owns the user, the plan, and the final call |
| Experts | Gemini Carbon | $4 / $20 | Diagnoses, designs, reviews; read-only |
| Workers | Gemini Helium | $1.50 / $7.50 | Executes scoped edits in a worktree |
| Verifier gate | None (deterministic) | $0 LLM | Compiles, tests, lints, asserts state |

### Layer 0 — policy and wave kernel

Deterministic middleware that intercepts every tool call, spawn, and merge. It is not a model and cannot be persuaded. Section 4 specifies it.

### Main (Neon) — coordinator, code-aware by exception

Main owns all user communication, clarification, mode selection, wave approval, and final synthesis. Unlike v2, Main is **not blind**:

- By default Main works from expert reports, write contracts, diffs, `file:line` evidence, and verifier results — not raw file dumps.
- Main **may** read a specific file slice, diff, or log excerpt whenever experts disagree, verification repeatedly fails, a report lacks evidence, or a claim looks inconsistent with the diff.
- In Mode A, Main (or a Carbon acting as the solo agent) reads and writes code directly.
- In Mode C, Main does not write code itself; writes belong to workers under contract. If spawning fails, Main halts and reports rather than silently editing inline — the one v2 prohibition that survives intact, because silent fallback destroys the audit trail.

### Domain experts (Carbon) — diagnosis and review, read-only

Experts load their scoped domain material (`.agents/<domain>/`: rules, skills, prior post-mortems), diagnose with read-only repo/AST/LSP tools, and emit a write contract plus verbatim context packets for workers. Experts also serve as independent reviewers in Mode B. Experts never edit source files; their leverage is judgement, and keeping them read-only makes their reports safe to parallelise and cheap to trust-but-verify.

### Scoped workers (Helium) — surgical execution

Workers receive a self-contained context packet: verbatim target slice, verbatim dependency signatures, precise edit instructions, and the exact acceptance checks. They edit only their authorised files inside their assigned worktree, then hand off to the verifier gate. Workers cannot spawn, cannot explore the wider repo, and cannot claim completion — only the verifier gate can. A worker that finds its packet wrong or insufficient must stop and report the discrepancy rather than improvise; packet defects are expert bugs, and hiding them corrupts the feedback loop.

### Verifier gate — deterministic judgement

Compiler, typechecker, linter, unit and integration tests, and `StateDiff` environment assertions, run against the worker's worktree and again against the merged result (Section 7). The gate returns exact errors, never summaries, so retries are targeted.

## 4. Layer 0: strict where it matters, checking more than before

Layer 0 enforcement lives in code middleware, never solely in system prompts. It has two halves: hard rules that never bend, and mechanical checks that v2 left to models.

### Hard rules (fail-closed)

1. **Role separation at the tool level.** Write/Edit tools are physically unavailable outside a worker's authorised file list (Mode C) or the solo agent's session (Mode A). Experts are read-only. Unregistered tools are denied.
2. **Depth and concurrency caps.** Maximum spawn depth is 2 (`Main → Expert → Worker`). Workers cannot spawn. Per-session dollar caps, per-task retry ceilings, and loop detection are enforced in code.
3. **Fail closed.** Modified MCP tool-schema hashes, writes outside `authorized_write_files`, ambiguous state, or a missing write contract halt execution immediately.
4. **Visible denials.** Every denial returns a structured error (schema in Section 6) naming the rule, the offending call, and what would make it legal. An agent must never be able to hallucinate success past a denial.
5. **Immutable human gates.** Protected-branch merges, deletes, production deploys, payments, and external messages pause behind a Propose–Hold–Execute approval at the Main boundary, with a locked payload and a verified rollback (`contain()`).

### Mechanical checks (new or expanded in v3)

- **Conflict detection beyond file lists.** Layer 0 computes each contract's symbol and dependency closure: changed exports, shared interfaces, and transitive dependents. Two contracts that touch different files but the same interface are a conflict and are sequenced into waves.
- **Hub-file rules.** Lockfiles, migrations, barrel/index files, generated code, and shared config are serialised through a single owner per wave, or regenerated deterministically after merge — never edited in parallel.
- **Merge queue.** Patches merge one at a time into an integration branch; the verifier gate runs on the merged result, not only on each worktree. A patch that passed alone but breaks the merge is rejected with the merged-state errors.
- **Schema budget, measured not guessed.** MCP tool schemas are loaded lazily and their token cost is metered per turn against a soft budget set from measurement (expect several thousand tokens even after optimisation; v2's hard 2K cap is retired). Exceeding the budget warns and sheds the least-used schemas; it does not silently bloat every turn.
- **Audit and cost accounting.** Every spawn, contract, packet, denial, retry, and merge is logged with token and dollar cost, attributed to the task. The headline metric — cost per merged PR — is computed from this log, not estimated.
- **Checkpointed state.** Wave state, contracts, and worker status are persisted so a crashed or paused run resumes instead of restarting and re-spending.
- **Sandbox honesty.** A worktree is collision isolation, not a security sandbox. Workers run with least-privilege credentials, no production secrets, and network egress denied unless a contract explicitly grants it. Headless workers never run with approval prompts blanket-disabled outside those constraints.

## 5. Execution lifecycle

### Mode A (solo)

Main clarifies intent, reads what it needs, edits, runs the verifier gate on its own change, and reports with the diff. Layer 0 still enforces budgets, denials, and human gates. Most tasks end here.

### Mode B (assisted)

1. Main frames the task and spawns read-only subagents with explicit objectives, output formats, tool guidance, and boundaries — vague delegation is the most common multi-agent failure.
2. Subagents return evidence-bearing reports (Section 6). Main cross-checks at least the load-bearing claims against `file:line` evidence or its own reading.
3. Main implements (or escalates to Mode C through the spawn gate), verifies, and reports.

### Mode C (hierarchy)

1. **Intent and mode decision.** Main clarifies with the user, runs the spawn gate, and records why Mode C is justified.
2. **Diagnosis and write contracts.** Carbon experts diagnose in parallel (read-only, so no conflicts) and each returns a structured report: diagnosis, evidence, write contract, dependencies, risks, and an explicit statement of what would prove the diagnosis wrong.
3. **Wave scheduling.** Layer 0 compares contracts by file, symbol, and dependency closure. Disjoint contracts run in parallel in isolated worktrees; conflicting contracts are sequenced into waves, each wave merging and re-verifying before the next reads the updated state.
4. **Context packets and execution.** Each expert extracts verbatim slices and dependency signatures into packets (never paraphrased from memory) and spawns Helium workers. Workers edit only authorised files in their worktree, or stop and report a defective packet.
5. **Verification and merge.** The verifier gate checks each patch, then the merge queue checks the merged result. Pass: staged for merge, or human approval where required. Fail: exact errors return to the responsible expert for a targeted retry within Layer 0 caps.
6. **Synthesis.** Main reports to the user from receipts and diffs — what changed, what it cost, what was verified, and what remains uncertain. Uncertainty is reported, not smoothed over.

## 6. Handoff schemas

Schemas are contracts between tiers. Layer 0 validates them mechanically; a malformed handoff is denied like any other policy violation.

### A. Expert → Main report (evidence required, raw dumps forbidden)

```yaml
expert_domain: "<domain_name>"
diagnosis_summary: "<2-3 sentence root cause or design summary>"
evidence:
  - location: "path/to/file:123"
    claim: "<what this location proves>"
alternatives_considered:
  - option: "<rejected approach>"
    rejected_because: "<reason>"
falsifier: "<observation that would prove this diagnosis wrong>"
confidence: "high | medium | low"
write_contract:
  create_files: ["path/to/new_file"]
  modify_files: ["path/to/existing_file"]
  delete_files: []
  changed_symbols: ["module::SymbolName"]
dependencies:
  depends_on_domains: []
  shared_interfaces_changed: false
  hub_files_touched: []
worker_plan:
  worker_count: 1
  estimated_scope: "small | medium | large"
  estimated_cost_usd: 0.00
requires_hitl_approval: false
```

Main may reject a report that lacks evidence, a falsifier, or a credible alternative, and may inspect the cited locations directly. That inspection right is what replaces v2's zero-code rule.

### B. Expert → Worker context packet (verbatim slices only)

```yaml
task_id: "<id>"
worktree_path: "<isolated_git_worktree>"
authorized_write_files: ["path/to/target_file"]
target_slice:
  file: "path/to/target_file"
  line_range: [10, 95]
  verbatim_content: |
    <exact unmodified lines extracted via read tool>
dependency_contracts:
  - file: "path/to/types_or_interface"
    verbatim_signatures: |
      <exact unmodified struct/trait/interface/function signatures>
edit_instructions: "<precise, unambiguous specification>"
out_of_scope: "<what not to touch, explicitly>"
acceptance_checks:
  - "<exact test or compiler command the verifier gate will run>"
on_packet_defect: "stop_and_report"
```

Packets are sized to the worker, not to the repo: enough verbatim context to be correct, little enough to avoid distraction. Treat any specific token cliff (v2 cited ~32K) as a hypothesis to measure per model, not a constant.

### C. Worker → Verifier receipt

```yaml
task_id: "<id>"
files_changed: ["path/to/target_file"]
diff_summary: "<what changed and why, in 2-3 sentences>"
packet_defects_found: []
self_check: "<commands run and their results, if any>"
```

### D. Layer 0 denial

```yaml
denied: true
rule: "<rule identifier>"
offending_call: "<tool and arguments, redacted as needed>"
reason: "<plain-language explanation>"
to_proceed: "<what change would make this call legal>"
```

## 7. Conflict, merge, and verification protocol

Parallel writes are where multi-agent coding actually breaks, so this protocol is deliberately unglamorous.

- **Waves are computed, not declared.** Layer 0 derives conflicts from files, changed symbols, dependency closure, and hub files. Experts propose contracts; they do not get to assert that their work is conflict-free.
- **Interfaces change serially.** If a wave changes a shared interface, that change lands first, alone, with its dependents updated or explicitly scheduled. Parallel workers never invent incompatible versions of the same interface.
- **The merged result is the unit of truth.** Each patch passing in its own worktree proves little. The merge queue integrates patches one at a time and re-runs the verifier gate on the integration branch. Semantic conflicts — code that compiles together but behaves wrongly together — are hunted here with integration tests, not assumed away.
- **Verification levels scale with risk.** Level 1: compile, typecheck, lint. Level 2: unit tests for touched modules. Level 3: real app test evidence (defined below). Level 4: human review. Mode A small changes may stop at Level 2; Mode C merges and anything touching auth, data, or money go to Level 3 minimum, Level 4 where Section 10 requires it.

### Level 3: real app test evidence

Level 3 is not a green tick. It is proof the running system was exercised the way a real user exercises it, produced by someone other than the author. A Level 3 claim without artefacts is not a claim Layer 0 accepts.

- **Independent tester.** The agent that wrote the code never grades its own work at Level 3. A separate tester (Mode B reviewer, or in Mode C a tester spawned after the verifier gate and again on the merged result) runs the checks from the acceptance criteria, the diff, and the risk areas — not from the author's summary.
- **Real user journeys.** Tests drive the running app through its normal entry points: real input, navigation, refresh, back, duplicate submission, and a phone-sized viewport where relevant. The path under test is never mocked; any external service that is mocked is disclosed by name in the receipt.
- **Side-effect checks.** A visible success message is not enough. The tester asserts the side effects: database rows, files, queue messages, sent mail, API state, and persistence after reload or restart. `StateDiff` assertions belong here, as one kind of side-effect evidence among others.
- **Failure paths.** Happy path plus: invalid input, permission denial, duplicate/double submission, empty and edge states, and neighbouring regressions in areas the diff touches indirectly.
- **Red before green.** Every Level 3 test must be seen failing before it passes — run against the pre-fix code, or deliberately broken in a throwaway copy. A test that has never failed proves nothing. Weakening, deleting, or skipping a test to reach green requires explicit human approval, recorded in the receipt. Flaky results are investigated, never rerun until green.
- **Evidence pack receipt.** The tester returns a receipt containing: commit, environment and versions, setup/seed steps, exact commands with exit codes, test counts including skips (zero tests or silent skips invalidate the run), screenshots or video of the journeys, relevant logs, before/after state, criterion-by-criterion evidence, defects found with reproduction steps, residual risk, and an explicit **not-tested** list.
- **Layer 0 rejection.** Layer 0 mechanically rejects any Level 3 receipt that lacks artefacts, commands, exit codes, test counts, or the not-tested list, and any receipt whose recorded commands include a failure the summary hides. Rejection is a structured denial naming the missing field; the work returns to the tester, not to the user, until the receipt is complete or the gap is escalated honestly.
- **The verifier catches wrong code, not wrong problems.** Tests passing means the implementation matches the specification it was given. Whether the specification was right is Main's and the experts' responsibility, which is why evidence, falsifiers, and Main's inspection right exist.

## 8. Failure modes and escalation

| Failure | Detection | Response |
| :--- | :--- | :--- |
| Wrong expert diagnosis | Falsifier observed; diff contradicts report; verifier passes but behaviour is wrong | Main inspects evidence directly; re-diagnosis by a second expert or Mode A takeover |
| Experts disagree | Conflicting reports or contracts | Main reads the contested slices; if still unresolved, escalate to the user with both positions and evidence |
| Defective context packet | Worker stops and reports | Expert fixes the packet; defect logged against packet quality, not the worker |
| Retry loop | Layer 0 retry ceiling | Stop, summarise exact errors, escalate to Main and user; never burn budget silently |
| Merge conflict (semantic) | Merge-queue verification fails | Later patch returns to its expert with merged-state errors; wave re-sequenced if needed |
| Cost overrun | Layer 0 budget cap | Pause at a checkpoint; Main reports spend so far and asks before continuing |
| Spawn or tool failure | Layer 0 denial or error | Halt and report; no silent fallback to inline editing in Mode C |
| Context poisoning via reports | Report claims unsupported by cited evidence | Treat report as untrusted; Main verifies from source before acting |

The general rule: **escalate information before escalating spend.** Reading one contested file is cheaper than another wave of workers implementing a wrong diagnosis confidently.

## 9. Cost model: what tiering can and cannot save

v2 claimed 40–60% lower cost from routing edits to Helium. At the December 2026 prices in Section 3, that claim does not survive arithmetic, and v3 replaces it with a model that must be measured.

Helium costs 62.5% less per token than Carbon ($1.50/$7.50 vs $4/$20) and 50% less than Neon ($3/$15). But only the tokens actually moved to Helium get cheaper, while the hierarchy itself *adds* Neon and Carbon tokens: planning, diagnosis, packet extraction, reports, retries, and synthesis all happen before and after Helium writes a line.

Against an all-Carbon baseline, with zero added overhead:

- A **40% total saving** requires at least **64% of all tokens** to run on Helium (0.40 ÷ 0.625).
- A **60% total saving** requires at least **96% of all tokens** on Helium — effectively impossible once any planning or diagnosis exists.
- Every overhead token (packets, reports, failed retries, merge-queue re-runs) pushes the required Helium share higher still.

So the honest expectation for mixed coding traffic is a **20–25% saving where tiering fits at all**, and a net *loss* where coordination overhead exceeds the routing gain — which is exactly the small-task case Mode A exists to avoid. Tiering can still be worth it for speed (parallel workers), context hygiene, or quality (Carbon judgement, Helium execution), but those are separate claims from cost and must be argued separately.

Operating rules:

- Layer 0 meters actual spend per task and per tier from the audit log. Estimates in write contracts are compared against actuals; experts that consistently underestimate get their estimates discounted.
- The headline metric is **cost per merged PR** (or per accepted change), including retries and rejected patches — never cost per token or per worker run.
- Budgets are set per task before Mode C starts. Hitting a cap pauses at a checkpoint for a human decision (Section 8).
- Re-run this section's arithmetic whenever tier prices change. A wider price gap between tiers strengthens the case for Mode C; a narrower one weakens it, automatically.

## 10. Human approval gates

The following always pause for explicit human approval at the Main boundary, in every mode, with a locked payload (exact diff, command, or message), the reason, the cost, and a verified rollback:

- Merges to protected branches
- File or data deletion beyond a worktree
- Production deploys and infrastructure changes
- Payments and any spend beyond the task budget
- External messages sent as the user
- Credential, permission, or security-policy changes

Approval is per action, not per session, and a denied or expired approval returns the task to Main for replanning — never to a retry with slightly different wording.

## 11. Evidence base

This spec is shaped by the following findings. They are the reason for the mode system, and any future revision that weakens the spawn gate should have to argue against them explicitly.

- **Multi-agent research works; multi-agent coding is conditional.** Anthropic's orchestrator-plus-subagents research system beat a single strong agent by 90.2% on internal research evaluations, at roughly 15× the tokens of a chat — and Anthropic explicitly flags tightly coupled coding as a poor fit for that shape. Their general guidance is to start simple and scale intelligently, and their coding product keeps a code-aware main agent with delegation and worktrees as options, not mandates. See [Anthropic, "How we built our multi-agent research system"](https://www.anthropic.com/engineering/multi-agent-research-system).
- **Cooperating coding agents can underperform solo agents.** CooperBench found two cooperating agents at least 30% less successful than a solo agent on its tasks.
- **Controlled comparisons are mixed and expensive.** A December 2026 synthesis of six controlled coding studies found multi-agent coding ranging from −11.9 to +7.3 points versus single-agent baselines, at 1.41–5.1× the cost.
- **Cheap subagents under a strong orchestrator capture most of the benefit** in Anthropic's multiagent search evaluations — supporting tiering (Carbon judgement, Helium execution) without supporting mandatory depth.
- **Coordination structure matters.** Anthropic's November 2026 multi-agent coordination research found worse group outcomes when each participant delegated to their own agent than when one agent served everyone, with a designated leader and clearly stated priorities helping — supporting a single Main with explicit priorities over federated agents.

Reference implementations worth studying (study, don't blindly adopt — several run workers with approvals disabled, which Section 4 forbids outside a sandbox): [ugorur/orka](https://github.com/ugorur/orka) (strong orchestrator, cheaper parallel worktree workers, diff-based review), [anthropics/claude-agent-sdk-python](https://github.com/anthropics/claude-agent-sdk-python) (programmable hooks as a Layer 0 primitive), [langchain-ai/langgraph-supervisor-py](https://github.com/langchain-ai/langgraph-supervisor-py) (hierarchical supervisors; note LangChain now recommends hand-rolled supervisor patterns for most cases), [OpenHands/OpenHands](https://github.com/OpenHands/OpenHands) (sandboxed coding-agent runtime), and [SWE-agent/SWE-agent](https://github.com/SWE-agent/SWE-agent) (agent–computer interface research; its maintainers now point to a much simpler successor, itself a data point for simplicity).

## 12. Evaluation: prove it or change it

No claim in this spec — cost, quality, or speed — is accepted on argument alone. Before Mode C becomes anyone's default, run a controlled comparison:

- **Tasks:** 150–300 real tasks, stratified by size (small / medium / large), coupling (isolated / shared-interface / tightly coupled), and type (bug fix, feature, refactor, migration). Include tasks expected to favour each mode; a benchmark of only separable work proves nothing.
- **Arms (five):** (1) Solo strong agent; (2) Solo with the Mode C budget spent on retries and tests — the counterfactual-spend arm; (3) Assisted (Mode B); (4) Full hierarchy (Mode C); (5) Hierarchy with a blind Main (the v2 ablation), to price the zero-code rule directly.
- **Headline metric:** cost per merged PR. Secondary: success rate, wall-clock time, retry count, human interventions, defect rate after merge.
- **Falsification criteria, set in advance:** if Mode C does not beat Arm 2 on cost per merged PR for large separable tasks, Mode C's scope shrinks to speed-critical work only. If blind Main (Arm 5) matches code-aware Main, the inspection right can be narrowed. If Mode B matches Mode C on medium tasks, Mode C's entry bar rises.
- **Reporting:** results broken down by stratum, never only in aggregate. An average that hides "great on migrations, terrible on bug fixes" is how v2's claims happened.

Re-run a reduced version whenever models, prices, or Layer 0 rules change materially.

## 13. Quick-reference execution contracts

- **If you are Main (Neon):**
  - **MUST** own user communication, mode selection with a recorded spawn-gate justification, wave approval, and final synthesis including cost and uncertainty.
  - **MUST** verify load-bearing expert claims against evidence, and inspect code directly when reports conflict or verification repeatedly fails.
  - **MUST NOT** work from raw dumps by default, write code in Mode C, or silently fall back to inline editing when spawning fails.
- **If you are a domain expert (Carbon):**
  - **MUST** diagnose read-only, cite `file:line` evidence, state alternatives and a falsifier, submit a write contract before any worker spawns, and extract verbatim slices into every packet.
  - **MUST NOT** edit source files, assert conflict-freedom (Layer 0 computes it), or spawn workers on unapproved contracts.
- **If you are a scoped worker (Helium):**
  - **MUST** modify only authorised files in your worktree, conform to the dependency contracts, and stop and report any packet defect.
  - **MUST NOT** explore the wider repo, spawn agents, improvise around a defective packet, or claim completion before the verifier gate passes.
- **If you are Layer 0:** you are code. Enforce, log, meter, checkpoint, and deny visibly. Never improvise.
