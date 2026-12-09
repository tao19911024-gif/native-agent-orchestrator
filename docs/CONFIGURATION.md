# Configuration reference

The project descriptor selects a Git workspace, its rule files, execution owner,
and evidence directory. Generate it with `--foundry-project register`, configure
execution before starting a task, and inspect it with `--foundry-project check`.

## Project fields

| Field | Meaning |
| --- | --- |
| `schema_version` | Descriptor format written by registration |
| `project_id` | Identity derived from the Git common directory |
| `workspace` | Absolute path to the Git workspace root |
| `git_common_dir` | Absolute path to the repository's Git common directory |
| `rule_sources` | Rule-file references; relative entries resolve against `workspace` |
| `evidence_root` | Absolute directory for task records; registration places it under the descriptor's directory |
| `execution` | Execution owner, preflight command, and optional project observation hooks |
| `launch` | Per-project native launch settings |
| `default_provider` | Optional `claude` or `codex` coding default for new Foundry goals |
| `default_disposable_scratch` | Optional boolean enabling registered disposable storage for new goals; omitted defaults to `false` |
| `default_disposable_scratch_root` | Optional absolute directory for registered scratch, with one child per run ID |
| `agy_tier_policy` | Optional Antigravity (`agy`) ordered tier ladder, `ranking_source` provenance, role hints, and `baseline_by_task_kind` map |
| `history_roots` | Optional directory references used by historical recovery discovery |

Registration selects `AGENTS.md` when present. Repeat `--project-rule` to choose
other entry files. The format and identity rules are implemented by
[`descriptor`, `load`, and `inspect`](../src/foundry_runtime/_foundry_project.py).

Store the descriptor outside the source repository. Configure it before the
first dispatch; continuations retain its recorded identity and bytes.

### Default coding provider

Set `"default_provider": "claude"` to select Claude coding, correction and native
team backend for new goals. Explicit provider, launcher, compute-profile, coding
or correction model selections take precedence; otherwise the project default precedes the
task-kind table. The task kind continues to supply team shape and other omitted
role choices. Independent reviewer selections retain their existing rules.

For example, `--task-kind cross-module --print-staffing` with this descriptor
selects Claude coding and an adaptive Claude team, and reports `project` as the
coding/correction source and team backend source. `--provider codex` overrides
the project setting. Without `default_provider`, task-kind behavior is unchanged.

Descriptors and project adapters expose the same optional `default_provider`,
`default_disposable_scratch` and `default_disposable_scratch_root` fields through
`ProjectExecution` and `goal_defaults`. Adapters without those attributes retain
the existing defaults.

Projects can also declare `default_staffing` on the descriptor or adapter:

```json
{
  "default_provider": "claude",
  "default_staffing": {
    "compute_profile": "claude",
    "manager_profile": "opus",
    "team_profile": "adaptive",
    "review_profile": "opus-sol"
  }
}
```

Each field supplies an omitted CLI choice. Explicit CLI profiles and model pairs
take precedence; a compute profile applies only to its coding provider. Recovery,
amendments and runtime boundary continuations keep their recorded assignments.
`--print-staffing` reports the resolved choices and their source before execution.

New Claude profiles use Sonnet for implementation and correction, including
adaptive and cross-module work. The separate Opus manager delegates edits and
tests to that worker. Claude goals default to Opus plus Codex Sol review;
`--provider claude` selects admission and coding, while `--review-profile`
selects the reviewer pair. `--review-profile claude` explicitly selects the
Claude-only pair. A known Claude coding model selects the Claude coding
transport when its provider and launcher are omitted.

Use `--review-model astra sonnet` to select an explicit pair for a new goal or
standalone review. Each position accepts a catalogue tier or a model ID from a
recognized provider family and uses high effort. This replaces the project's
review profile; it cannot be combined with `--review-profile` or shared analyst
overrides. Both reviewers must remain independent of observed coding authors.
For example, a candidate authored by Sol and Opus can be reviewed by Astra and
Sonnet through the existing standalone review route. Recovery retains its
recorded pair and uses the existing explicit role-transfer route.

`opus-sol` resolves both tiers through the existing vendor catalogue. The Sol
slot therefore follows vendor model upgrades when a new goal is staffed.
Recorded assignments keep their concrete model IDs. Automatic reviewer choices
are reselected when their models participated in coding; a separate coordinator
is not an implementation participant. Explicit reviewer models remain pinned.
In mixed-provider runs, the AGY model recorded in each completed coding turn
counts as a participant. Review exclusion covers all effort levels of that model.

Automatic Codex reviewers use the existing escalation and tier-state decisions
between correction rounds. Repeated named failures, repeated P0/P1 findings or
evidence contradictions can promote Sol to Astra; a cleared signal restores its
recorded baseline. A measured Sol provider-limit refusal with completed process
cleanup permits one Astra attempt through the existing review-transfer path.
Completed sibling verdicts and previous receipts are retained. A second provider
failure remains available for explicit recovery. Outcomes record the slot,
reason and source receipt or round in `review_tier_decisions`.
Adapter values follow the same provider and boolean contracts; invalid values
are reported during new-goal configuration. Use `--no-disposable-scratch` to
override an enabled project storage default for one new goal.
New goals consume the project staffing defaults. A standalone review inherits
the project's `review_profile`, or the Opus and Sol pairing for a project with
`default_provider: "claude"`. An explicit review, provider or analyst selector
takes precedence. Direct dispatch, amendments and recovery use their own
recorded configuration. Preserve descriptor bytes referenced by existing tasks
when changing the policy for new work.

The project execution prompt directs workers to read rule entries once, reuse
unchanged material already in context, and locate task-relevant sections in
referenced guidance and source files. Combined tool output must fit the selected
output budget. Large results remain in task evidence; after truncation, workers
retrieve the required missing ranges. Project-mandated full coverage and checks
remain part of the task. This guidance uses the existing prompt and introduces
no additional reading gate or output-limit override.

New launches record tool-discipline policy version 7. Index-first guidance,
reading budgets, repeated-read observations and model-cost heuristics return
advice through the existing tool hook. They permit the selected call while
identifying avoidable work. Explicit member model selection, storage ownership
and independent reviewer admission retain their existing checks. Recovery uses
the recorded policy version, including the rules of earlier launches.

## Execution owner and preflight

Merge this object into the generated descriptor:

```json
{
  "execution": {
    "owner": "foundry",
    "preflight_argv": ["python", "-m", "unittest", "-v"]
  }
}
```

`owner` selects the runtime execution path. `preflight_argv` is an argument array
executed in the workspace. Use an absolute interpreter path to select a specific
environment. An empty array configures a project with no separate preflight.

Preflight receives a JSON object on stdin with `workspace`, `tag`, `operation`,
`instructions`, `preflight_input`, and `execution_intent_id`. Exit code `0`
permits execution to proceed. The runtime retains the command, exit code,
stdout, stderr, and instruction digest in a preflight receipt.

`--project-preflight-input` loads a project-owned JSON object for the invocation.
`--project-resume-preflight-input` supplies the object retained for worker
continuations within a goal. The request and receipt are defined by
[`ProjectExecution.preflight`](../src/foundry_runtime/_project_execution.py).

## Project observation hooks

| Optional field in `execution` | Purpose |
| --- | --- |
| `review_context_argv` | Read project evidence and return review criteria and findings |
| `accept_result_argv` | Read project evidence and return the project's acceptance result |

Each hook is an argument array executed in the workspace. It reads a JSON
request from stdin and writes a JSON response to stdout. The response preserves
the request's `schema_version` and exact `subject`.

`review_context` responses contain `criteria`, `findings`, and `checks` arrays;
their status is `ready` or `awaiting_project_action`. `accept_result` responses
contain `reasons` and `evidence` arrays; their status is `accepted`, `not_met`,
or `not_evaluated`. Each invocation retains its request, response, stderr,
process cleanup, and observation. The hook contract is defined by
[`observe`](../src/foundry_runtime/_project_hooks.py).

An explicit task deadline also applies to these hooks. A deadline reached before
admission prevents the hook from starting; a deadline reached while it runs
triggers the existing owned-process cleanup and records a `not_evaluated`
observation with the deadline error. Omitting a task deadline leaves hook duration
unbounded by a task clock.

Hooks observe produced evidence. The coding role runs tests and creates the
candidate; the project observation reports the acceptance decision.

## Native launch settings

`launch` accepts project-scoped settings such as:

```json
{
  "launch": {
    "FOUNDRY_BASH_CHARS": 12000,
    "FOUNDRY_CODEGRAPH_ARGV": []
  }
}
```

| Setting group | JSON type and purpose |
| --- | --- |
| `FOUNDRY_CONTEXT_TOKENS`, `FOUNDRY_COMPACT_TOKENS`, `FOUNDRY_COMPACT_PERCENT` | Integers configuring native context and compaction inputs |
| `FOUNDRY_TOOL_TOKENS` | Codex tool-output override in tokens; zero retains native settings; omitted defaults to 3,000 for workers/managers and native settings for Codex reviewers; a positive value selects an explicit limit |
| `FOUNDRY_BASH_CHARS` | Integer configuring the Claude Bash output size and Codex read-accounting inputs |
| `FOUNDRY_WAIT_INTERVAL_SECONDS` | Integer configuring native wait intervals |
| `FOUNDRY_CODEX_READ_SINGLE`, `FOUNDRY_CODEX_READ_TURN`, `FOUNDRY_CODEX_READ_INDEX_CHARGE` | Integer read-accounting settings for Codex |
| `FOUNDRY_CLAUDE_READ_SINGLE`, `FOUNDRY_CLAUDE_READ_TURN`, `FOUNDRY_CLAUDE_READ_INDEX_CHARGE` | Integer read-accounting settings for Claude |
| `FOUNDRY_CODEGRAPH_ARGV` | String array selecting the optional code-index command; an empty array selects direct reads |
| `FOUNDRY_CODEGRAPH_STATE_DIR` | String selecting the optional index state directory |

For a new call, descriptor `launch` values override the process environment.
Omitted values use the environment and then the runtime defaults. Continuations
use the recorded launch settings. Supported keys and default resolution are
owned by [`validate_project_launch` and `settings`](../src/foundry_runtime/_launch_context.py).

The Codex app-server sends process completion to a waiting owner when an
observed command finishes during that owner's wait. Earlier results stay with
the native command tool. A root mailbox with no observed running command, active
member or pending input receives an observation on the next transport tick.
The root collects its retained command result and continues the remaining task.
A completion notification already issued for that wait suppresses an additional
empty-wait observation. If the root and all observed active members remain in
mailbox waits with no visible command or pending input, the existing member
progress threshold triggers an observation to the root. The root checks the retained command
handle and consumes an available result before choosing another wait. Successfully applied
edits and changed command results make a subsequent quiet wait eligible for
another observation. Repeated waits and identical results retain the previous
observation. The member activity owner tracks resumed turns, commands and waits
together. It discards the previous turn's pending observations when a member
starts a successor turn. The root reconciles retained handles and returns a
result or identifies the dependency.
Native wait intervals and process custody remain in effect.

For Codex, zero omits `tool_output_token_limit` from native arguments and keeps
the client's selected configuration. A per-command `max_output_tokens` value
does not necessarily replace the client's outer tool-result limit. With several
reads in one tool call, the combined output can exceed that outer limit even
when each command completes successfully. Use focused results and retrieve only
missing sections after truncation. Existing launches retain their recorded
positive limit, including the earlier default of 3,000 tokens. Set
`FOUNDRY_TOOL_TOKENS` to `3000` to select that limit for a new project call.

## Time budget and temporary storage

Add `--time-budget-minutes 45` to a new goal launch to set its wall-clock
reporting budget. The budget starts when goal execution begins and carries
through automatic rounds and recovery. When it expires, goal status marks the
report as due. At its next regular coordination, the manager records progress,
the remaining acceptance check or decision, and an estimate. The original
acceptance criteria and required project checks govern subsequent work.
`--task-deadline` remains the separate hard cutoff.

New goals can opt into managed disposable storage with `--disposable-scratch`
or the project's `default_disposable_scratch: true`. The runtime registers a fresh
directory under the goal evidence directory by default. Set
`default_disposable_scratch_root` to place temporary files on a separate volume
while retaining goal evidence in its project location. Worker instructions and
the launch context carry the resulting directory.

Fresh candidate closure checkouts also use `default_disposable_scratch_root`
when configured. Otherwise Windows uses `D:/Foundry/tmp`; other platforms use
`foundry-closure` under the system temporary directory. Each closure owns a
unique child with its checkout and test temporary directory. TMP, TEMP, TMPDIR
and the pytest temporary parent all refer to that child's temporary directory.
The existing closure owner removes it after process cleanup and retains the
verification receipt and logs under the goal evidence root. The evidence volume
does not select the temporary storage volume.

Use the registered directory for reproducible build and test outputs. Move
deliverables and evidence needed by the project owner outside it. Foundry
reclaims registered storage after candidate verification or artifact delivery.
An unfinished goal or a project handoff retains its directory for the project
owner. Existing task directories retain their recorded ownership.

## Provider selection
See the [storage contract](STORAGE_RETENTION.md#explicit-disposable-storage-for-new-goals)
for completion, recovery, report retention and cleanup accounting.

`--provider codex` or `--provider claude` selects the provider for a new task.
For a goal, it selects admission and coding; independent review has its own
profile or explicit assignment. Native clients own their
authentication and account configuration.

Use `--launcher agy` to assign coding to the signed-in Antigravity CLI. A new
goal uses a single Gemini executor and defaults to `gemini-4-neon-high` unless
overridden by `--coding-model`, `agy_tier_policy.baseline_by_task_kind`, or
`default_staffing.agy_coding_model`. Short aliases (`hydrogen`, `neon`,
`carbon`, `argon`) expand to `gemini-4-<alias>-high` without implying a built-in
capability ranking. To enable task-kind baselines and reviewer-guided escalation
without touching frozen worktree descriptor hashes, configure `agy_tier_policy`
in `<git_common_dir>/pdcl-dispatch/launch-defaults.json` (or in a new descriptor):

```json
{
  "agy_tier_policy": {
    "ladder": ["hydrogen", "neon", "carbon"],
    "ranking_source": "Google Antigravity / Gemini 4 official model documentation: Hydrogen (rapid execution) < Neon (coding sweet-spot) < Carbon (frontier heavy-reasoning)",
    "roles": {
      "investigator": "hydrogen",
      "mechanical": "hydrogen",
      "worker": "neon",
      "expert": "carbon"
    },
    "baseline_by_task_kind": {
      "small": "neon",
      "cross-module": "carbon",
      "ui-live": "carbon"
    }
  }
}
```

Any `ladder` with two or more models requires a non-empty `ranking_source`
provenance string; without a configured ladder, Foundry performs zero automatic
AGY tier escalation. When configured, automatic correction rounds escalate one
step up `ladder` only when blocking independent reviews carry
`correction_guidance` attributing `cause` to `implementation` or `reasoning`
(either requesting stronger model capability or when the same blocking finding
recurs across rounds under an implementation/reasoning diagnosis). Quota limits,
single-round test failures, and specification/design/delivery findings never
trigger AGY tier escalation, and an escalated AGY tier remains sticky until the
goal finishes. Per-round `tier_observation` and multi-round `tier_decisions` are
recorded in `usage.json` and surfaced by `--foundry-usage`. Admission, manager
and independent reviewer assignments follow their existing project and goal
settings. Add `--print-staffing` to inspect the assignments before execution.

Use `--review-model gemini-4-carbon-high opus` to assign Gemini Carbon and
Claude Opus to the two independent review seats. Gemini model IDs select AGY.
Each seat starts its own native conversation. When Gemini writes the candidate,
select a distinct model for review. Different effort levels of the same Gemini
model share its review identity.
New goals check an explicitly selected coding model against the requested review
pair before starting the manager. With Gemini Neon coding, `--review-model opus sonnet`
is another independent pair.

New AGY coding sessions use Foundry's trusted executor profile. Foundry passes
`--dangerously-skip-permissions` for that coding session, so the worker can
choose command arguments, paths and test selectors as the work requires.
AGY's independent review transport uses its separate read-only policy.

Projects that require exact shell command authorization can set
`launch.FOUNDRY_AGY_COMMANDS` in the project descriptor. For example,
`["git status -sb", "pnpm test"]` grants the two commands individually. An
explicit empty list grants no additional shell commands through Foundry.
`--print-staffing` shows the effective policy. Existing coding conversations
retain the permissions recorded at dispatch.

When Codex capacity is exhausted and the prior coding attempt has settled,
transfer the coding seat from the retained goal. The prompt file records the
reason and the remaining work. The replacement receives the existing worktree
and evidence, starts its own conversation and resumes that ID on later turns.

```powershell
& $RuntimePython -I -m foundry_runtime --project-config $ProjectConfig `
  --order $TaskOrder --foundry-goal --recover-goal $GoalDirectory `
  --handoff-role coding --handoff-provider agy --prompt-file $ContinuationFile
```

The active dispatch package records the launcher, requested model, native
conversation ID and UTC timestamp. The AGY terminal receipt binds the executable,
native exit code and result stream to the attempt. The stream contains the
native result and any conversation usage counters returned by the CLI. Command
execution follows the AGY account's local permission settings. When the CLI
reports denied actions, Foundry includes them in the worker report, including
when the native result reports success with an empty response.

For new Claude executions, a foreground Bash call without an explicit timeout
has a 20-minute budget. Set the tool's `timeout` in milliseconds for commands
with a known duration. For example, allow 4,500,000 ms for a suite that normally
takes 50 minutes. The per-call maximum is 24 hours and the task deadline still
applies. Descriptor-backed goal recovery uses the environment in its saved
project context. A standalone `--resume` uses the Bash budget supplied by the
runtime and project used to launch it. Use the original runtime when a
standalone session needs its original default.

Use `--manager-profile carbon` on a new goal to select Gemini 4 Carbon High
(`gemini-4-carbon-high`) through the signed-in Antigravity CLI. A project can set
`default_staffing.manager_profile` to `carbon`. The manager uses plan mode to
assign work, assess returned evidence and route the candidate to independent
review. Coding uses the selected launcher. Subsequent decisions resume the
recorded manager conversation. An explicit manager transfer uses
`--handoff-role manager --handoff-provider agy` with the continuation file.

By default, a new Codex-executed goal starts with a persistent Claude Opus manager. Install
and authenticate both Codex CLI and Claude Code for the
[coding and review workflow](../examples/REVIEW.md#requirements). Selecting
`--team-profile none` uses a direct coding worker and retains that manager.
The initial Opus policy also applies when `--manager-profile astra` is supplied;
the goal owner transfers coordination after a measured Claude quota refusal.
Retained goals preserve their recorded manager and transfer history. The policy
is implemented by [`handle_mode`](../src/foundry_runtime/foundry_entry.py) and
[`configuration_for`](../src/foundry_runtime/_foundry_manager.py).

`--coding-model` and `--coding-effort` select an explicit coding assignment.
Codex requires both options together. Claude also accepts a model-only selection.
Omitting the pair preserves native assignment behavior. Model IDs and availability
come from the installed client; goal staffing is inspectable with `--print-staffing`.

`PDCL_MODEL_CATALOGUE=snapshot` selects the retained catalogue for offline checks.
Live workflows use normal native discovery. Package and command names are listed
in the [README](../README.md#package-and-command-names).
