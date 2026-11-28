# Troubleshooting

Start with the exact interpreter, project descriptor, tag, and execution path
printed by the task. Project inspection and task status locate configuration and
execution evidence:

```powershell
& $RuntimePython -I -m foundry_runtime --foundry-project check `
  --project-config $ProjectConfig
& $RuntimePython -I -m foundry_runtime --foundry-project status `
  --project-config $ProjectConfig --tag TASK1
```

## Git observation stops

Git observations use the recorded task deadline. Without a task deadline, a
continuous 300-second interval without stdout or stderr produces
`git observation stalled`. Inspect the named Git command and filesystem state,
then continue through the task's recorded recovery command. Output progress
renews this interval; it is not a total execution limit.

## Installation and client discovery

| Symptom | Resolution |
| --- | --- |
| `No module named foundry_runtime` | Install the source or downloaded wheel with the same interpreter used to run the command. From the source root, run `& $RuntimePython -m pip install .` |
| `PackageNotFoundError` in quickstart | Install the package in the selected environment before running `examples/quickstart.py` |
| `codex` or `claude` is unavailable | Follow [native client setup](GETTING_STARTED.md#prepare-a-native-client), add its executable directory to `PATH`, and confirm it in the launch shell |
| A Codex goal requests Claude Code | New Codex-executed goals use a Claude Opus manager. Prepare both clients for [coding and review](../examples/REVIEW.md#requirements); `--team-profile none` selects direct coding and retains the manager |
| Authentication or account-limit error | Open the selected native client, complete its sign-in or account procedure, and inspect the recorded task before continuing |

Show the installed package and entry points with:

```powershell
& $RuntimePython -m pip show foundry-runtime
& $RuntimePython -I -m foundry_runtime --help
& $RuntimePython -I -m foundry_runtime.recovery --help
```

## Project configuration

| Symptom | Resolution |
| --- | --- |
| `descriptor already exists with different settings` | Inspect that descriptor. Use `check` for an existing configuration; register a separate descriptor for another project |
| Repository identity mismatch or missing rule source | Restore the recorded workspace and rule file, or register the intended new workspace before starting a new task |
| `project execution owner is not configured` | Add the `execution` object described in the [configuration reference](CONFIGURATION.md#execution-owner-and-preflight), then check the descriptor before its first dispatch |
| `project preflight did not pass` | Read the printed preflight receipt's `argv`, `returncode`, `stdout`, and `stderr`; run the project check in its workspace and correct the reported project issue |
| `amendment project input differs from original run` | The error names the differing input fields. Omit preflight flags to inherit the recorded launch and resume inputs, or supply matching inputs explicitly |
| `project context differs from retained invocation` | Inspect the named context fields and use the recorded project descriptor and workspace |
| `explicit compute requires both nonempty model and effort` | For Codex, supply `--coding-model` and `--coding-effort` together, or omit both to use native assignment |

The quickstart helper requires a new destination directory. Select another
directory to create an independent demonstration from the original baseline.
If the README quickstart already created the project, continue at
[task execution](../examples/README.md#2-execute-the-task-with-codex).

## Execution results

| Observation | Meaning and next action |
| --- | --- |
| The same command returns a prior result | The execution intent was replayed. Read the result; submit new instructions through the recorded session to continue |
| `unknown`, or an exited owner with unfinished state | Follow the exact task's reconciliation advice in the [recovery guide](RECOVERY.md#reconcile-interrupted-execution) |
| `candidate_verified` | The goal verified a committed candidate through its coding and review lifecycle. Inspect the candidate diff and project acceptance result |
| New instructions supplied through `--recover-goal` after candidate review | Recovery exits with code 2. Use the printed `--amend-from`, recorded coding session and `--prompt-file` command for additional code changes |
| `candidate worktree is dirty` after independent review | Inspect `workspace.status_porcelain` in the review refusal. Reviewers must finish their reproductions and remove untracked probes before the pair completes; HEAD and index must still describe the reviewed candidate |
| `task_acceptance: not_evaluated` | The project has no recorded acceptance observation for that result. Run its acceptance checks and record the maintainer's decision, or configure its observation hook |
| `Foundry code index unavailable` | Execution uses scoped direct reads. Configure `FOUNDRY_CODEGRAPH_ARGV` when the project requires indexed navigation |
| Codex reports `Reconnecting... n/m` with retries remaining | The current native turn is retrying. Keep its existing operation handle; inspect the terminal result when the client finishes |
| `automatic_delivery_unavailable` | Follow the retained command handle or read its exact task status. Hosted execution custody and chat delivery are separate host capabilities |

## Evidence for a problem report

### Worker feedback stopped before reaching the manager

Read the goal status with an installed runtime version 0.1.0a94 or later:

```powershell
& $RuntimePython -I -m foundry_runtime --foundry-project status --status-goal $Goal
```

For a pending handback, `coding_recovery.retained_dispatch` identifies the
package, intent, attempt, state and return code. `stop_cause` and `provider_error`
describe a retained failed terminal. The previous manager packet can describe
an earlier turn already present in the coding checkpoint; recovery selects the
unconsumed assignment using the recorded package or its bound native input and
frozen request digest.

Use the reported `manager_recovery` command with an operator answer in
`--prompt-file`. For an explicitly approved runtime transfer, use its
`migration_powershell` command with the qualified interpreter. The command
verifies terminal and cleanup evidence, publishes the original return code,
and passes the result to the manager before another worker assignment. Keep
the recorded project descriptor and original task evidence at their paths.

### A manager decision is taking a long time

Root status follows retained coding continuations in runtime a116 and later.
Read `continuation_goal` and `active_round` to locate the current execution;
the root's earlier incomplete outcome remains preserved. If the report lists
multiple continuation tips, inspect the named child records. Status does not
choose a branch by age or resume either branch.

Read the existing goal with `--foundry-project status --status-goal <goal>`.
`manager_wait_observation` distinguishes a reserved call without a published
process, an observed native process, a native terminal awaiting its receipt,
and an exited process whose receipt is still pending. A running coordination
stage without active native evidence is reported separately; it can include
local preparation and settlement and must not be attributed to the provider.

`coordination_elapsed_seconds` covers the whole live coordination operation.
Each observed native call has its own `process_observed_utc` and, when recorded,
`process_elapsed_seconds`. These are different intervals. Existing call
receipts retain completed native elapsed time. Missing historical timestamps
remain unknown. Status only reads these records and never cancels or retries.
Neither a long silent interval nor an existing process proves deadlock or
progress. An exited process without a receipt still needs cleanup and result
reconciliation; it is not evidence of a deadlock. Preserve successful native
terminals and inspect the exact attempt before considering recovery.

### Antigravity session startup and recovery

If AGY reports `failed to start conversation`, inspect the dispatch's
`.agy.jsonl` and `.cleanup.json`. A single startup rejection with an empty
conversation ID, zero turns and zero tokens, followed by verified process
cleanup, leaves the assignment ready for an explicit retry. Recover the
managed goal through its existing entry, or repeat the original standalone
dispatch. Each attempt retains its own stream and cleanup record.

After AGY has returned a conversation ID, use the recorded session for
continuations. If the controller stopped before publishing the hand-back,
goal recovery verifies the existing terminal result and process cleanup
before returning the result to the manager. An interrupted turn without a
terminal uses the original active journal event and the project's recovery
grant. The recovery command in project status supplies the session header.

Include the reproduction command, installed package version, Python and native
client versions, operating system, expected result, actual result, and relevant
receipt fields. Retain full logs locally and provide excerpts with synthetic
paths and identifiers. Use [GitHub Issues](https://github.com/tao19911024-gif/native-agent-orchestrator/issues)
and the [contribution guide](../CONTRIBUTING.md).

## Reassign a reviewed correction

Use `--foundry-goal --amend-from <outcome.json> --provider codex` or
`--launcher agy` with the original order and project descriptor to assign the
correction to another coding provider. Foundry reads the previous worker
checkpoint and starts a native session with the reviewed candidate and findings.
For a same-provider continuation, supply its original `--coding-session`.
The next round inherits transferred review seats. Prior coding participants
remain excluded from review.

Recovery of a completed review checks its frozen request against the original
captured input and receipt. An AGY long-field reader command keeps its recorded
interpreter path as evidence. A different Foundry installation can read the
verdict and original session without executing the command or starting a reviewer.

## Close an abandoned descriptor-based assignment

When another order has delivered the work, inspect the blocking intent and its
owner first. Use the selected runtime to record the operator's decision:

```powershell
& $RuntimePython -m foundry_runtime.recovery --project-config $Descriptor --task $OriginalTask --predecessor $IntentId --reconcile --output $CleanupReceipt --close-reason $Reason
```

The command measures process exit and closes the named intent. The cleanup
receipt needs a fresh output path. A failed Codex turn retains its account
error and return code. A new dispatch can select an eligible model.
