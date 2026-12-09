# Command reference

The main entry is `python -m foundry_runtime`; the installed `foundry` command
calls the same parser. Commands below use `$RuntimePython` for the installed
environment's absolute interpreter path and `$ProjectConfig` for its descriptor.

```powershell
& $RuntimePython -I -m foundry_runtime --help
& $RuntimePython -I -m foundry_runtime run --help
& $RuntimePython -I -m foundry_runtime.recovery --help
```

## Subcommands and dual-mode compatibility

Foundry supports both focused subcommands (`foundry <subcommand> ...`) and all legacy flat `--flag` invocations (existing wrapper scripts require zero changes):

| Subcommand | Equivalent legacy flags | Purpose |
| --- | --- | --- |
| `foundry run` | `--foundry-goal --order ...` | Run a new goal through coding, checks, and dual independent review |
| `foundry recover` | `--foundry-goal --recover-goal ... --order ...` | Recover review or answer/resume an unfinished goal |
| `foundry amend` | `--foundry-goal --amend-from ... --order ...` | Continue a completed `BLOCK`/`PASS` review outcome |
| `foundry review` | `--foundry-review --review-base ... --review-head ...` | Independently review an existing committed Git range |
| `foundry analyze` | `--foundry-analyze --order ...` | Inspect a target repository and propose structured work packages |
| `foundry status` | `--foundry-project status ...` / `--hosted-status ...` | Read-only status of a goal, dispatch package, hosted launch, or project |
| `foundry usage` | `--foundry-usage <record> ...` | Reconciled token usage and delivery baseline reports |
| `foundry cancel` | `--cancel-goal <dir> --cancel-reason <text>` | Stop and close an active goal-bound execution |
| `foundry board` | *(multi-worktree extension)* | Aggregate live station states, locks, intents, and paused goals across `--catalog` |
| `foundry doctor` | *(multi-worktree extension)* | Non-destructive station health check (Git identity, rules, CodeGraph, locks, disk free) |

### Full-pipeline preflight (`--dry-run`)

Append `--dry-run` to `foundry run`, `recover`, `amend`, `review`, `analyze`, or a direct `--order` dispatch to perform a read-only preflight inspection (order hash/tag, Git workspace cleanliness, worktree lock & unresolved `ExecutionIntent` occupancy, CodeGraph database readiness, resolved staffing, and native binary paths) without model calls, lock acquisitions, or directory writes.

## Project setup and observation

Cancel the bound execution of an exact retained goal with
`--cancel-goal <directory> --cancel-reason <text>`. This operation requires no
order or recovery grant, preserves the work and evidence, and uses the existing
execution closure mechanism. See [cancellation and recovery](RECOVERY.md#cancel-its-bound-execution).

| Operation | Options |
| --- | --- |
| Inspect a Git workspace | `--foundry-project inspect --worktree $Workspace` |
| Create a descriptor | `--foundry-project register --worktree $Workspace --project-config $ProjectConfig` |
| Inspect a descriptor | `--foundry-project check --project-config $ProjectConfig` |
| Read project task history | `--foundry-project status --project-config $ProjectConfig` |
| Read one task's history | Add `--tag TASK1` to project status |
| Read an exact dispatch receipt | `--foundry-project status --status-dispatch $PackagePath` |
| Read an exact goal | `--foundry-project status --status-goal $GoalDirectory` |
| Set a reporting budget for a new goal | Add `--time-budget-minutes 45` to its launch command |
| Print its concise summary | Add `--summary` to exact goal status |
| Include the selected default runtime | Add `--runtime-selection $SelectionFile` to exact goal status |

Setup and status operations perform local inspection. `register` writes the
descriptor; task dispatch is a separate invocation. Exact dispatch and goal
status use their retained paths directly, without `--project-config`.
The optional selection file is the existing release selector's JSON. Its default
version is shown separately from the controller and worker versions recorded by
the task. See [task observation](TASK_OBSERVATION.md).

## Execute one task

### Investigate a project

```powershell
& $RuntimePython -I -m foundry_runtime --project-config $ProjectConfig `
  --order $TaskOrder --foundry-analyze --analyst-backend codex --analyst-model astra
```

The analyst inspects the descriptor's workspace and returns a structured report on stdout.
Foundry saves the same report as `analysis.json` under
`evidence_root/<order key>/analysis-<run ID>/`. Use `--analysis-evidence` for a specific
new directory beneath the evidence root. The analyst may write and execute investigation
scripts in the run's `scratch/` directory. The order authorizes inspection of project
files and leaves source changes to a development task. Native tool permissions still apply.

Choose `codex` or `claude` with `--analyst-backend`. A catalogue tier such as `astra`
selects the current model at high effort unless `--analyst-effort` is supplied.
An explicit native Codex model ID requires an effort. Descriptor-based investigation
runs independently of dispatch preflight and project acceptance.

An investigation may conclude that the project needs no changes. Its report includes
the conclusion, source references, unresolved questions and any proposed work packages.
Each native call records the usage reported by its provider.

To read the historical result, supply the original order and the exact run directory
printed at launch. Foundry verifies the settled receipt and native output before
returning the report on stdout. This also works when the summary file is missing.

```powershell
& $RuntimePython -I -m foundry_runtime --project-config $ProjectConfig `
  --order $TaskOrder --foundry-analyze --analysis-evidence $RunDirectory --retained-only
```

Use a fresh investigation to assess changes made after the recorded run.

### Dispatch an order

```powershell
& $RuntimePython -I -m foundry_runtime --project-config $ProjectConfig `
  --order $TaskOrder --tag TASK1 --provider codex --launcher exec
```

| Option | Meaning |
| --- | --- |
| `--order` | Path to the task's UTF-8 Markdown instructions |
| `--tag` | Task key used in execution records and continuations |
| `--provider` | `codex` or `claude` for new work |
| `--launcher` | `exec` or `app-server` for Codex; `claude` for Claude |
| `--coding-model`, `--coding-effort` | Explicit native model assignment; see [configuration](CONFIGURATION.md#provider-selection) |
| `--project-preflight-input` | Path to the project's JSON invocation inputs |
| `--task-deadline` | Absolute ISO-8601 deadline including a timezone |

Descriptor-based Codex dispatch defaults to `app-server`. The examples select
`exec` explicitly to demonstrate terminal execution. `--provider claude` selects
the Claude transport. The runtime prints the log, report, session, and follow-up
binding for the invocation.

## Implement and independently review

```powershell
& $RuntimePython -I -m foundry_runtime --project-config $ProjectConfig `
  --order $TaskOrder --tag TASK1 --provider codex --launcher exec `
  --foundry-goal --team-profile none --goal-evidence $GoalDirectory
```

`--foundry-goal` coordinates coding, candidate verification, and independent
review. `--team-profile none` selects direct coding while retaining the persistent
manager. `adaptive` selects the native coding team path. New Codex-executed goals
use a Claude Opus manager and require both authenticated native clients; see
[role selection](CONFIGURATION.md#provider-selection).
`--goal-evidence` names the exact directory retained for this goal.

The first review covers the full candidate. By default, correction rounds
review changes since the previously reviewed candidate and recheck outstanding
findings. Add `--review-scope full` to a goal to review its full range on every
round. See [review scope and receipts](REVIEW_CONTEXT.md#scope-of-a-correction).

To inspect staffing before launching the same new goal, add `--print-staffing`.
It resolves models through the installed clients and returns before admission,
coding, or review. `--task-kind` and `--compute-profile` select staffing; their
accepted values are listed in `--help`.

For Antigravity CLI (`--launcher agy`), `--coding-model` and `--review-model`
accept unordered short Gemini-4 aliases (`hydrogen` -> `gemini-4-hydrogen-high`,
`neon` -> `gemini-4-neon-high`, `carbon` -> `gemini-4-carbon-high`,
`argon` -> `gemini-4-argon-high`) as well as full `gemini-*` model IDs. Foundry
ships no hardcoded AGY capability ranking: projects configure an ordered
`agy_tier_policy` (`ladder`, `ranking_source`, `roles`, `baseline_by_task_kind`)
or `default_staffing.agy_coding_model` in their descriptor or in shared
`<git_common_dir>/pdcl-dispatch/launch-defaults.json` (preserving frozen
worktree descriptor hashes). Explicit `--coding-model` always overrides
`baseline_by_task_kind`. When `agy_tier_policy.ladder` is configured, AGY coding
escalates one step only when blocking independent reviews diagnose an
`implementation` or `reasoning` cause (never on quota limits, single-round test
failures, or specification/design/delivery causes), and retains the escalated
tier sticky until goal completion without resetting mid-goal. Each round records
`tier_observation` (and multi-round goals record `tier_decisions`) in
`usage.json`. Cross-vendor review profiles include `opus-astra`, `opus-sol`,
`sonnet-astra`, and `sonnet-sol`.

For a committed range with an existing task order, use `--foundry-review` with
`--review-base`, `--review-head`, and `--goal-evidence`. This selects independent
review of that candidate. See the [coding and review example](../examples/REVIEW.md).

## Continue and recover

| Operation | Options |
| --- | --- |
| Continue a completed direct session | `--project-config $ProjectConfig --resume $SessionId --worktree $Workspace --tag TASK1 --launcher exec --prompt-file $PromptFile` |
| Inspect goal recovery | `--project-config $ProjectConfig --order $TaskOrder --foundry-goal --recover-goal $GoalDirectory --recovery-preflight` |
| Continue an unfinished goal | Use the recorded goal invocation with `--recover-goal` and `--prompt-file` |
| Correct retained review findings | Read goal status and run `feedback.continuation.invocation.powershell` |
| Read delivery baseline and usage | `--foundry-usage $GoalDirectory` or paths to retained manifests and receipts |
| Print a usage summary | `--foundry-usage $GoalDirectory --summary` |
| Compare with a saved report | `--foundry-usage $GoalDirectory --usage-since $SavedReport --summary` |

The [delivery baseline guide](DELIVERY_BASELINE.md) describes task, execution,
candidate, check and review associations, sample selection and timing fields.
The [feedback guide](FEEDBACK_LOOP.md) describes findings, artifact entries and
the generated `--amend-from` invocation for the original coding session.

Use the original provider and interpreter for ordinary continuation. The
[recovery guide](RECOVERY.md) explains retained identity, interrupted execution,
and goal recovery. The main CLI starts execution; `foundry-recovery` produces
or reconciles recovery records through its own documented options.

## Hosted execution

Append `--hosted $LaunchDirectory` to a task invocation to use Windows hosted
execution. `$LaunchDirectory` identifies one launch. Read that launch with
`--hosted-status $LaunchDirectory` and retain the returned binding. The
[operating environment](LIMITATIONS.md) describes host requirements and delivery.

The CLI contract is owned by [`main`](../src/foundry_runtime/cli.py),
[`add_arguments` and `handle_mode`](../src/foundry_runtime/foundry_entry.py), and
the [project command handler](../src/foundry_runtime/_foundry_project.py).
