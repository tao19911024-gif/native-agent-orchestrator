# Task status, usage and delivery

The existing status and usage commands read retained task records. Summary mode
provides a compact view; the full report retains the linked observations.

## Inspect current work

```powershell
& $RuntimePython -I -m foundry_runtime --foundry-project status `
  --status-goal $GoalDirectory --summary
```

The summary contains the recorded phase, waiting role, queued operator-input
count, runtime versions, evidence paths and next command. A current worker is
joined through its package's exact goal directory, run ID and current journal
attempt. Completed attempts, another goal with the same tag and superseded
attempts are excluded from active work. Historical goals without this binding
retain their original observations.

The active round owns the worker package binding for a managed goal. The
manager's native conversation lock owns its call receipts. A settled outcome
with no continuation action displays the recorded outcome status as its phase.
An answered goal follows its retained continuation across an authorized order
revision. The observer binds the manager calls to the linked runs so a later
amendment in the same conversation does not replace the answer.

`progress` shows the active round, bound worker, active coordinator calls,
last recorded worker activity and the latest available manager decision with its
receipt. It reads up to 64 KiB of the Codex root-message projection or Claude
worker stream for the latest root update and question. Pending worker
questions and questions addressed to the operator come from the goal record.
Inspect the referenced message log for earlier messages and the manager receipt
for the corresponding native decision. The observer can run from a separate
terminal while the launch command is still waiting.

For AGY workers the activity view reads the latest 1 MiB of complete native
events for the bound conversation. Step indices identify active and completed
tools. Stream order identifies the latest output when the CLI omits timestamps.
The byte limit also bounds which active tools are visible.

`progress.last_manager_decision.remaining_work` exposes the unfinished work in
that recorded decision, alongside its receipt. An empty array records the
manager's judgment that no ordered work remains; candidate review and project
acceptance retain their separate verdicts. A `null` value means that the selected
decision did not record this field, including historical decisions. The observer
does not infer completion from the instruction text or create a progress ledger.

`time_budget` shows elapsed wall time and whether a progress report is due when
the order was launched with `--time-budget-minutes`. `scratch` shows registered
task storage and its latest reclamation record. `index_observation` shows the
code index preparation recorded for the active attempt.

`evidence.worker_live_event_log` is the absolute path for the uniquely bound
current worker. Claude writes stream events to the matching `.claude.jsonl`;
Codex app-server and exec use the recorded `.log`. The path is available before
the writer creates the file. A watcher reads this field after launch and follows
that file instead of predicting numbered continuation names. The field is `null`
when no unique current execution is recorded. The full dispatch observation
exposes the same path as `live_event_log`.

The exact dispatch status and the goal summary expose `worker_wait`. For a
bound execution, `dispatch`, `execution`, `session_id` and `source` identify
the package, attempt, provider session and log. `last_progress` records a
tool result (including errors) or supported Codex output with its timestamp.
Claude call and result offsets locate the original events without displaying
command arguments. `progress_recorded` means a recent event was observed;
successful delivery is determined separately.

`tool_result_pending` identifies observed tool calls awaiting a result.
`inspect_pending_tool` identifies an open call whose own member continued
to send heartbeats spanning at least five minutes. The span starts at the
first heartbeat observed during that call. It is a reason to inspect the
referenced command; a legitimate long test can produce the same observation.
Heartbeat traffic alone supplies neither a tool identity nor effective progress.
Missing bindings, unsupported logs or stale progress leave the wait unconfirmed.

A returned dispatch or recorded goal outcome takes precedence over earlier
tool activity. External shell monitors have no Foundry execution binding.
If a monitor continues polling after a result, use the receipt to establish
that Foundry has returned and the monitor's own log to identify its wait.
These observations do not change the existing status, next action or recovery
commands.

The summary's `execution` identifies the observed intent, attempt and frozen
manager assignment when recorded. `operator_inputs` shows the queued input and
its native manager request and receipt once admitted. A live request carries
the active execution identity. A request consumed after the worker returns
carries the settled attempt from its coding receipt. A response confirms delivery to the
manager. Worker implementation is evaluated from the subsequent execution and
candidate evidence.

For a deployment using the release selector, include its selection file:

```powershell
& $RuntimePython -I -m foundry_runtime --foundry-project status `
  --status-goal $GoalDirectory --runtime-selection $SelectionFile --summary
```

`runtime.controller` and `runtime.worker` describe recorded execution.
`runtime.observer_python` identifies this inspection command. `runtime.selected`
describes new-task selection from the supplied file. Inspecting a selection does
not change a task's runtime.

`next_action=wait` retains the current execution. When status provides
`next_invocation`, run its recorded `argv` and `environment`, or paste its
`powershell` command. The command selects the retained interpreter, project
entry, order and recovery target. Use that command directly without translating
it into project wrapper flags. Recoverable CLI results also include
`next_invocation` and `recovery_action` when the exact goal status supplies them.

- `answer_input_request` and `continue_coding` require an operator input file.
  Substitute the placeholder named in `required_inputs` in `argv`, or set
  `$PromptFile` to that path before running the PowerShell command. An unset
  variable or missing file fails immediately.
- `resume_review` continues the recorded review without an answer file, a new
  reviewer assignment or a replacement preflight input. A stopped review in
  an active round uses the owning goal's command so it can publish the result.
- `continue_from_feedback` uses the recorded amendment entry for review
  findings. Review amendments and runtime transfers retain their own checks.

See [goal recovery](RECOVERY.md#recover-a-goal) for preflight and phase details.

## Save a usage baseline

Before the continuation to be measured, save the full report outside disposable
task storage:

```powershell
$ReportDirectory = Join-Path (Split-Path $GoalDirectory -Parent) 'reports'
New-Item -ItemType Directory -Path $ReportDirectory -Force | Out-Null
$SavedReport = Join-Path $ReportDirectory 'before-continuation.json'
& $RuntimePython -I -m foundry_runtime --foundry-usage $GoalDirectory |
  Set-Content -LiteralPath $SavedReport -Encoding utf8
```

After the continuation, compare the same selected task chain:

```powershell
& $RuntimePython -I -m foundry_runtime --foundry-usage $GoalDirectory `
  --usage-since $SavedReport --summary
```

The comparison uses the saved report's native identities and counters. Reading a
mutable predecessor directory again would observe its current contents rather
than the earlier baseline. The result retains the baseline file's SHA-256.

| Field | Meaning |
| --- | --- |
| `by_role_and_backend` | Counters grouped by provider and observed roles |
| `tokens.uncached_input_tokens` | Codex input less cache reads; Claude ordinary input |
| `observed_native_invocations` | Distinct retained coding turns and native call attempts |
| `observed_responses` | Responses with retained per-response evidence |
| `reading.identical_call_output_repeats` | Repeated observed read command/output pairs |
| `reading.truncated_read_outputs` | Read outputs carrying a truncation observation |
| `reused_units`, `added_units`, `changed_units` | Reused identity, new identity and cumulative-growth groups |

Same-session cumulative snapshots contribute their growth once. Sessions shared
across roles remain one shared row. Native invocations and model responses are
separate counts: a client invocation can contain multiple model requests.
Unknown counters remain `null`, with unobserved-unit counts and coverage. Reading
signals describe observed tools; they do not allocate token cost to a file read.
Provider token rows remain separate from actual account charges.

To inspect current totals rather than a change, use
`--foundry-usage $GoalDirectory --summary`. Keep the full report when another
comparison baseline is required.

## Read delivery levels

Goal status exposes `delivery.levels`; full usage records expose the same levels
under each invocation's delivery:

| Level | Authority and evidence |
| --- | --- |
| `execution` | Goal outcome and retained coding evidence |
| `candidate_review` | Candidate commit and independent review verdicts |
| `project_acceptance` | Project-owned acceptance status and evidence |

`candidate_verified` records successful candidate verification.
`project_acceptance.status=not_evaluated` remains visible until the project records
its acceptance. Artifact delivery retains its artifact references and project
acceptance status. These views use the existing outcome; they add no new gate.

## AGY session usage

AGY token summaries use the latest verified cumulative counters for each
conversation across coding, review, management and expert roles. A conversation
used in multiple roles appears once with those roles listed. Cache reads and
thinking tokens retain their native counts. The total comes directly from AGY.
Incremental reports require comparable counters in the saved baseline.

## Queued manager instructions

During live Codex app-server or Claude worker execution, the controller checks
the operator inbox every five seconds while the manager is available. A new
message starts a manager decision even during a quiet worker turn. An active
manager decision incorporates later input through the same serialized conversation.
Status reports `queued_seconds` and `exceeds_poll_interval` for queued messages.
The native request records admission, and the receipt records the response.
Worker application follows the provider's steering boundary. Claude applies
the manager's reply after the current worker result.
