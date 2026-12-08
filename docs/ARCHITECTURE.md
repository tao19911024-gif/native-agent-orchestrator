# Architecture and lifecycle

Native Agent Orchestrator (`foundry-runtime`) coordinates durable development tasks across native Codex, Claude Code, and AGY clients. Native clients supply model execution and provider authentication; target projects own requirements, repository rules, tests, and acceptance criteria; Foundry owns OS process custody, durable execution records, manager coordination, dual independent review, and crash-safe recovery.

---

## Ownership and dependency direction

| Surface | Owner |
| --- | --- |
| Requirements, task order, project rules, preflight, and final acceptance | Target project (`--project-config` descriptor or project adapter) |
| OS process lifetime, Win32 Job Objects, file locks, and intent journals | `foundry_runtime.custody` |
| Vendor tier catalogues, staffing profiles, and reviewer independence | `foundry_runtime.staffing` |
| Native client protocols (`exec`, `app-server` JSON-RPC, `claude`, `agy`) | `foundry_runtime.transports` |
| Goal sequencing, typed persisted contracts, manager state machine, and review panel | `foundry_runtime.goal` |
| Read-only status projections, incremental token usage, and delivery baselines | `foundry_runtime.observation` |
| CLI routing, recovery preflight, and hosted Windows service submission | `foundry_runtime.cli` / `foundry_runtime.recovery` |

### Five-layer package architecture

Runtime internals follow a strict bottom-up dependency graph. Lower layers never import upward into higher orchestration or CLI modules; historical top-level module paths remain available as compatibility shims for existing scripts and tests.

```mermaid
flowchart TD
    CLI["Entry Layer: cli / foundry_entry / recovery"] --> GOAL["Layer 4: foundry_runtime.goal (State Machine, Contracts, Orchestrator)"]
    CLI --> OBS["Layer 5: foundry_runtime.observation (Read-Only Status, Usage, Delivery Baseline)"]
    OBS --> CUST["Layer 1: foundry_runtime.custody (Win32 Job Objects, Leases, Atomic IO, Intent Journals)"]
    OBS --> STAFF["Layer 2: foundry_runtime.staffing (Model Catalogue, Tier Escalation, Reviewer Independence)"]
    GOAL --> TRANS["Layer 3: foundry_runtime.transports (AppServer JSON-RPC, NativeAnalyst, Codex/Claude/AGY)"]
    GOAL --> STAFF
    GOAL --> CUST
    TRANS --> STAFF
    TRANS --> CUST
```

---

## Explicit goal and manager state machine

Managed goals persist their durable coordination phase in `manifest.json` under `manager_phase` (defined by `ManagerPhase` and `ALLOWED_MANAGER_TRANSITIONS` in `foundry_runtime/goal/state_machine.py`) and publish their terminal or paused result in `outcome.json` under `status` (`GoalStatus`).

```mermaid
stateDiagram-v2
    [*] --> assignment_pending : Managed goal initialized
    [*] --> expert_pending : Unmanaged pre-dispatch expert consultation
    [*] --> delegation_ready : Unmanaged continuation reuses cached expert answer
    expert_pending --> delegation_ready : Consultation recorded
    assignment_pending --> delegation_ready : Manager delegates slice
    assignment_pending --> awaiting_input : Manager requests operator ruling
    delegation_ready --> dispatch_pending : Worker lease acquired & turn launched
    dispatch_pending --> delegation_ready : DispatchNotStarted rollback
    dispatch_pending --> feedback_pending : Worker turn settled / AdmissionRefused
    dispatch_pending --> review_pending : Live readiness settled (action=review)
    dispatch_pending --> artifacts_pending : Live readiness settled (action=deliver_artifacts)
    dispatch_pending --> awaiting_input : Live readiness settled (action=await_input)
    feedback_pending --> delegation_ready : Manager delegates next slice
    feedback_pending --> review_pending : Manager approves whole-order review (remaining_work=[])
    feedback_pending --> artifacts_pending : Manager approves artifact delivery
    feedback_pending --> awaiting_input : Manager question or repeated non-progress
    review_pending --> feedback_pending : Candidate dirty or unfinished remaining_work
    review_pending --> [*] : Dual independent review -> candidate_verified / review_blocked
    artifacts_pending --> feedback_pending : Artifact validation refused
    artifacts_pending --> [*] : Hash-verified -> artifacts_delivered
    awaiting_input --> feedback_pending : Operator answer or authorized order revision
```

### Phase invariants

- **In-flight boundary (`dispatch_pending`)**: Indicates a worker turn was about to launch or is active. Recovery never replays a `dispatch_pending` worker blindly; `restore_completed_feedback` reconciles verified terminal and cleanup receipts from the `ExecutionIntent` journal before returning feedback to `feedback_pending`.
- **Resumable manager boundaries (`RESUMABLE_MANAGER_PHASES`)**: All phases other than `dispatch_pending` represent settled worker custody where `--recover-goal` can resume manager coordination, answer an `awaiting_input` question, or execute an explicit provider/runtime transfer.
- **Whole-order completion gate**: A manager `review` or `deliver_artifacts` action with non-empty `remaining_work` or a dirty Git worktree returns to `feedback_pending`. Repeating an identical incomplete handoff or identical worker output without source changes transitions to `awaiting_input` rather than looping paid turns.

---

## Repository and task records

All persisted JSON files are written atomically via temporary file + `os.fsync()` + `os.replace()` with sorted UTF-8 keys (`custody.atomic_io`) and validated by pure-stdlib dataclasses (`goal.contracts`) that preserve unknown or legacy fields (`_present` and `_extra`) losslessly across rounds.

| Record | Schema Owner | Role and invariants |
| --- | --- | --- |
| `<goal>/manifest.json` | `GoalManifest` | Root goal identity (`run_id`, `order` SHA-256 `FileFact`, `worktree`, `base_commit`), `requested_compute`, `manager_phase`, `manager_state`, `disposable_scratch`, and hash pointers (`coding_checkpoint`, `review_checkpoint`). |
| `<goal>/coding-checkpoint.json` | `CodingCheckpoint` | Settled worker turn receipt (`coding_session`, `returncode`, `expiration_cause`, `evidence` `FileFact` list, and frozen `options`). Prior checkpoints are archived as `coding-checkpoint-<sha256>.json` before pointer replacement. |
| `<goal>/review-checkpoint.json` | `ReviewCheckpoint` | Frozen review range (`delta` against prior reviewed candidate or `full` from goal/integration base), `changed_files`, `candidate_closure` receipt, `implementation_evidence`, and selected independent `reviewers`. Long context fields (`>4 KiB`) use `/context/<field>` references (`context_delivery="reference-v1"`). |
| `<goal>/outcome.json` | `GoalOutcome` | Final or paused verdict (`candidate_verified`, `review_blocked`, `review_recorded`, `artifacts_delivered`, `coding_incomplete`, `awaiting_input`, `project_handoff`, `admission_blocked`), dual review verdicts, `project_acceptance`, `task_usage` pointer, and `delivery_report`. |
| `<goal>/usage.json` | `_foundry_goal_usage` | Reconciled per-provider/per-role token counters (shared cumulative sessions counted once) and `disposable_scratch` reclamation accounting. |
| `<common-dir>/pdcl-dispatch/task-<TAG>/intents/<ID>/<seq>.json` | `ExecutionIntent` | Append-only SHA-256 hash-chained journal binding OS process PIDs, creation timestamps, turn bindings, terminal proofs, and Win32 Job Object cleanup verification (`job_active_processes == 0`). |

---

## Key lifecycle guarantees

1. **OS Process Custody (`OwnedProcess`)**: On Windows, native child processes are bound atomically at `CreateProcessW` time to a Win32 Job Object. Upon root exit or cancellation (`--cancel-goal`), Foundry terminates remaining descendants in the Job, drains buffered stdout/stderr pipes, closes handles, and records a `CleanupReceipt`. Missing terminal proof with exited processes stays `unknown` until reconciled via `foundry-recovery`.
2. **Reviewer Independence**: `staffing.execution_evidence` collects every model observed editing or participating in coding turns (plus operator-declared `--review-author-model` entries) and excludes them from both independent review slots. Each reviewer must return a matching `candidate_commit` and `packet_sha256` digest over the frozen review context, running in two distinct native sessions.
3. **Amendments and Scoped Delta Review**: `--amend-from` resumes the coding session from a completed `BLOCK` or `PASS` outcome, retaining frozen project preflight and staffing unless explicitly transferred. When the prior round has two completed review verdicts and `review_scope="delta"` (the default), reviewers inspect the delta range from the previous reviewed candidate while project acceptance retains full-candidate authority.
4. **Explicit Disposable Scratch**: Goals launched with `--disposable-scratch` (or project `default_disposable_scratch=true`) register an isolated directory (`<goal>/disposable` or `<scratch-root>/<run-id>`) and bind worker `TMP`/`TEMP`/`TMPDIR` and `PYTEST_DEBUG_TEMPROOT` in `launch_context`. Failed or interrupted goals retain scratch for debugging; `candidate_verified` and `artifacts_delivered` reclaim it (unless a delivered artifact resides inside) before publishing the final `outcome.json`.

---

## Verification and rollback

- **Installed-package verification**: Build wheel and sdist into an isolated virtual environment (`foundry-runtime` has zero third-party runtime Python dependencies) and run `pytest tests -m "not native_client"` plus `examples/quickstart.py` across `execution`, `continuation`, and `review` scenarios.
- **Runtime rollback**: New tasks resolve their Python interpreter from `current.json` managed via `foundry_runtime.release_selection`. Active, paused, and recovering tasks always execute on their recorded provenance interpreter unless explicitly migrated (`--migrate-runtime` or `--upgrade-runtime`).
