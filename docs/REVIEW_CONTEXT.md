# Review context references

Independent review uses the complete candidate context saved in
`review-checkpoint.json`. Long context fields are supplied through references
to that checkpoint, so each review starts with candidate identity, checks and
feedback alongside direct access to the supporting material.

## Input delivery

The review request builder examines `original_order`, `changed_files`,
`project_record` and `execution_decision`. Checkpoints with a recorded
`review_range` also support references for `prior_review` and `operator_rulings`.
When a field's UTF-8 JSON representation exceeds 4,096 bytes, the request
replaces its inline value with a JSON pointer under `context_fields`.
`context_reference` supplies the checkpoint path and SHA-256. Short fields
remain inline; requests with no long fields retain their existing rendering.

The complete values remain under the checkpoint's `context` object. The
4,096-byte threshold selects presentation; it imposes no task input limit.
The request identifies the candidate, base commits, project checks, closure
results and full context hash. Prior findings are available inline or by reference.

For a new automatic review in a descriptor project, Foundry compares the
candidate with the locally recorded default integration branch
(`refs/remotes/origin/HEAD`). When their merge base advances along the goal's
recorded starting history, full review uses that merge base. The checkpoint
records the original goal base, integration commit and selected base before
either review starts. Projects without that ref and goals based on an
unintegrated predecessor keep the recorded goal base. Standalone review uses
its explicit base. Review recovery uses the base already in its checkpoint.

Read the complete task requirements and any referenced execution decision
before judging a candidate. Read the relevant project details and changed-file
list from their indicated fields. Extract those fields from the JSON document
instead of printing the whole checkpoint and its coding usage observations.
## Scope of a correction

The first pair of reviewers assesses the complete candidate. Subsequent
rounds default to the diff from the last candidate with two completed
verdicts. Both reviewers receive the same range, prior findings and recorded
operator instructions. They check that each blocking finding is resolved,
trace the effect of changed code throughout the tree and apply the original
requirements to the affected behavior. An unresolved blocker or a defect newly
exposed in unchanged code can block delivery. Record unrelated observations
in unchanged code as non-blocking findings with their locations.

Both reviewers still decide an amendment with an empty diff, including one
that relies on an operator ruling. A missing completed pair or a previous
candidate outside the new candidate's lineage calls for full review.
`--review-scope full` selects full review for every round of a goal.

The checkpoint's `context.review_range` and the outcome's `review_range`
record `scope`, `goal_base_commit`, the actual review `base_commit`,
`previous_candidate` and `candidate_commit`. The first round has a null
`previous_candidate`. Recovery of an interrupted review retains the original
checkpoint and any completed verdict. Project acceptance still covers the
complete candidate.

### Candidate checks before review

A Python project adapter can implement
`candidate_closure_command(checkout, source_worktree)` and return an argument
list for its project check, for example `["npm", "run", "check"]` on a Linux
runner. Foundry calls the method to obtain the command, creates a detached
checkout of the candidate, then runs the command there. Select a command
that can provision or locate the dependencies required by that fresh checkout.
The closure receipt records the candidate, exit status and output references.
A failed check returns to the correction workflow before either reviewer starts.

## Evidence reading policy

If a reviewer omits a required field pointer or returns a different digest,
Foundry repeats that slot once against the same candidate and checkpoint.
The peer retains its own verdict. A second invalid acknowledgement sets
`review_completion_required` in the outcome and goal status. Recover the
unfinished review with the command supplied by status. A valid blocking
finding follows the regular correction workflow.

New review checkpoints record `review_read_policy: 1`. The native request uses
that policy to plan evidence reads before tool execution:

- Use fields already supplied inline and extract complete required references.
- Group independent small reads and candidate checks within the tool output size.
- Read long guidance and logs in bounded sections, retrieving missing sections
  when an output is truncated.
- Reuse inspected content at the same revision; read further for uncovered
  criteria, changed dependencies or conflicting observations.

The existing checkpoint supplies the policy to normal review, recovery and
runtime-upgrade history. Checkpoints without it retain their original prompt.
The policy changes reading guidance; complete context hashes, review coverage
and response contracts retain their existing meaning. Actual token and tool-loop
measurements are recorded in [review token analysis](REVIEW_TOKEN_ANALYSIS.md).

## Status and recovery

Use the existing goal status command to locate the checkpoint:

```powershell
$GoalStatus = & $RuntimePython -I -m foundry_runtime --foundry-project status `
    --status-goal $GoalDirectory | ConvertFrom-Json
$GoalStatus.feedback.artifacts.review_checkpoint
```

For a stopped review before an outcome is available, status supplies the same
checkpoint reference and `feedback.continuation.invocation`. Its continuation
status is `review_completion_required`; the invocation uses the existing
`--recover-goal` entry described in [recovery](RECOVERY.md).

New checkpoints record `context_delivery: reference-v1`. Existing checkpoints
retain their original request format. The goal's review request builder selects
the representation before native admission, so the stored request and recovery
reader share the same envelope. `packet_sha256` continues to identify the full
checkpoint context, including referenced fields. Reviewers echo that value.
Successful review results remain reusable when another reviewer is interrupted.

## Field read receipts

Starting with a95, newly created contexts that contain long referenced fields
record `review_field_reads: true`. Their review response contract requires
`read_fields`, an array of `{ "pointer": "...", "sha256": "..." }` entries.
Each entry binds a complete referenced value to its checkpoint JSON pointer.
The reviewer computes the digest after extracting and reading the value:

```python
raw = json.dumps(value, ensure_ascii=False, sort_keys=True,
                 separators=(",", ":"), allow_nan=False).encode("utf-8")
digest = hashlib.sha256(raw).hexdigest()
```

The goal review owner checks every required pointer and value digest before
accepting the verdict. An absent or different digest reports the exact pointer
as `review required field unread or digest differs`. The receipt establishes
value retrieval; independent review still evaluates requirements and evidence.
Short contexts and historical checkpoints without the marker keep their prior
response contracts. Native allocation records retain the marker so recovery
uses the same contract and reuses completed review results.

## Measured retained-record comparison

The comparison uses the retained first-use and development selections from the
[delivery baseline](DELIVERY_BASELINE.md), rendered with the same candidate
context and response contract before and after this change.

| Selection | Previous bytes per reviewer | Referenced bytes per reviewer | Reduction |
| --- | ---: | ---: | ---: |
| First-use candidate | 13,309 | 13,309 | 0% |
| Development candidate | 49,147 | 12,174 | 75.23% |

The development selection moves the task text and changed-file list to
checkpoint references. The two independent review inputs together carry
73,946 fewer bytes. These measurements cover initial rendered request bytes;
subsequent evidence reads and model usage remain in native execution records.
Historical task records retain their original contents and runtime selection.

Installed tests verify both Codex and Claude rendering, complete field
retrieval, full-context verdict binding and unchanged short/legacy requests.
A local subprocess regression exercises the goal review and recovery owners:
one reviewer succeeds, the other is interrupted, and recovery calls only the
unfinished reviewer using the same checkpoint reference.

The [live delivery validation](LIVE_DELIVERY_VALIDATION.md) reports actual
native token counters, original-session correction and partial-review recovery.
Its matched review pair recorded a 35.37% initial-byte reduction, a 0.86% input
token reduction and a 17.38% output-token increase.
