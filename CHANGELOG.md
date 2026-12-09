# Changelog

## 0.1.0a137 — 2026-12-08

- Replace hardcoded Antigravity (`agy`) tier ordering with explicit project/operator `agy_tier_policy` configuration (`ladder`, `ranking_source`, `roles`, `baseline_by_task_kind`) in descriptors or shared `<git_common_dir>/pdcl-dispatch/launch-defaults.json`, shipping zero unconfigured built-in AGY tier escalation while keeping `hydrogen`, `neon`, `carbon`, and `argon` as unordered short CLI aliases.
- Restrict automatic AGY tier escalation to reviewer-diagnosed `implementation` or `reasoning` failures (explicit reviewer escalation guidance or recurring blocking findings with implementation/reasoning diagnosis), exclude quota/provider limits and non-capability causes, and keep escalated AGY tiers sticky until goal completion without mid-goal baseline resets.
- Select AGY baseline models by `--task-kind` (`baseline_by_task_kind`) with explicit `--coding-model` overrides, and record per-round `tier_observation` and multi-round `tier_decisions` in `usage.json` and `--foundry-usage` reports for empirical first-round pass-rate measurement.

## 0.1.0a136 — 2026-12-08

- Add three-tier Antigravity Gemini-4 model hierarchy (`hydrogen` -> `carbon` -> `neon`) with short CLI tier aliases, automatic tier escalation and baseline reset across auto-amend rounds, token-saving subagent/read/batch-edit execution discipline, and cross-vendor `sonnet-astra` / `sonnet-sol` review profiles.
- Support shared repository `<git_common_dir>/pdcl-dispatch/launch-defaults.json` fallbacks for CodeGraph launch configuration, disposable scratch, and default staffing (`agy_coding_model`) without altering frozen worktree `descriptor_sha256` records, and extend initial `codegraph init` timeout for large monorepos.

## 0.1.0a135 — 2026-12-08

- Organize runtime internals into five acyclic subpackages (`custody`, `staffing`, `transports`, `goal`, `observation`) with stdlib typed record schemas (`goal.contracts`), an explicit manager/goal transition state machine (`goal.state_machine`), crash-atomic turn handle publication, and zero third-party Python runtime dependencies.
- Add ergonomic CLI subcommands (`foundry run`, `recover`, `amend`, `review`, `analyze`, `status`, `usage`, `cancel`, `board`, `doctor`) while preserving full backward compatibility with legacy `--flag` invocations, plus `--dry-run` read-only preflight inspection.
- Provide multi-worktree station aggregation (`foundry board`) and station environment diagnostics (`foundry doctor`), and enable full offline pytest auto-discovery (`pytest tests -m "not native_client"`).

## 0.1.0a134 — 2026-12-06

- The first review covers the complete candidate. Correction rounds review changes since the previous independently reviewed candidate, outstanding findings and operator rulings. Use `--review-scope full` to retain full review throughout a goal.
- Review checkpoints and outcomes record the goal base, review base, previous candidate and current candidate. Recovery reuses completed verdicts, and a runtime upgrade carries forward the latest reviewed candidate.

## 0.1.0a133 — 2026-12-02

- Project descriptors support standalone investigations with a per-run directory for scripts and outputs. A completed investigation can be read from its verified receipt after an interrupted report write.
- Reviewer transfers select a destination model independently of the candidate authors and the other review seat.
- Managers specify how each assigned deliverable can be verified and give the execution lead responsibility for checking shared behavior across affected entry points.

## 0.1.0a132 — 2026-12-01

- Retry the affected review seat once when the returned packet digest differs for the frozen candidate. A replacement must acknowledge the original packet and pass the complete review checks.
- Amendment diagnostics identify the conflicting preflight option and the original run. Omitting the option restores its frozen input.
- Recovery receipts provide the continuation command for the recorded phase and runtime.

## 0.1.0a131 — 2026-11-29

- Adaptive executors see eligible member models before delegation. The dispatch and resume prompts use the frozen review seats and recorded authors to distinguish implementation, lookup and independent team review.
- Mixed-provider execution retains AGY coding participants when selecting independent reviewers. Completed review seats can be restored from verified archives after an installation moves.
- AGY worker status reports native tool progress. Usage reports reconcile cumulative session totals across rounds and attribute only the increment to the later round.

## 0.1.0a130 — 2026-11-27

- Record Codex account model refusals as failed turns. Explicit recovery can reconcile the bound failure after process cleanup. Descriptor-based settlement identifies an exited pre-session AGY attempt from its verified cleanup.
- Retain transferred review seats and observed coding participants across reviewed amendments. An operator can assign a correction to another provider using the prior worker checkpoint and a fresh native session.
- Reserve explicitly assigned reviewers during Claude delegation on single-worker goals. Conflicts identify independent alternatives by seat.
- Provide a read-only field command for headless AGY reviews requiring a digest acknowledgement. The command reads the frozen checkpoint and returns the requested field and its digest.

## 0.1.0a129 — 2026-11-27

- An AGY startup rejection with zero execution and verified cleanup preserves
  the manager's assignment for explicit retry. Coding, manager and reviewer
  diagnostics retain the provider's error message.
- Interrupted AGY workers support terminal reconciliation and authorized
  same-session recovery. Recovery verifies the native result, process cleanup
  and original journal identity. Coding transfers respect frozen AGY reviewers.

## 0.1.0a128 — 2026-11-27

- New goals can select Gemini 4 Carbon High as their persistent manager through
  Antigravity CLI. Manager continuation, explicit transfer and delivery observations
  use the existing Foundry decision and evidence records.

## 0.1.0a127 — 2026-11-25

- New AGY coding sessions use the trusted executor permission profile. Projects can
  retain exact command authorization by configuring `launch.FOUNDRY_AGY_COMMANDS`.
  Staffing previews and worker instructions identify the selected policy.
- Explicit coding and review model conflicts are reported before manager startup.

## 0.1.0a126 — 2026-11-24

- Antigravity CLI is selectable for coding, correction and independent review.
  Coding handoffs retain the worktree and start a conversation with the selected provider.
- Project descriptors can grant exact AGY coding commands per session. Dispatch
  records retain the executor, conversation, terminal result and reported usage.

## 0.1.0a125 — 2026-11-21

- A missing or incorrect checkpoint field digest reopens the affected review
  slot once. Goal status exposes `review_completion_required` when the
  review needs recovery. A completed peer verdict remains available.
- During live coordination, a queued operator message wakes the manager
  while the worker is running. Goal status reports the age of each queued
  message and flags waits longer than the five-second polling interval.

## 0.1.0a124 — 2026-11-21

- Automatic corrections retain the assigned coding provider across blocked
  reviews. New managers compare candidate progress and counterexamples when
  deciding whether to keep the implementer, consult an expert or reassign work.
- Coding dispatch and adaptive team selection reserve explicitly assigned
  final reviewers. An explicit coding-provider transfer uses the target
  provider's worker when its preferred model occupies a review slot.
- Review recovery can replace one conflicted reviewer on the same provider
  while retaining the peer's completed review and the original candidate.

## 0.1.0a123 — 2026-11-20

- Goal and dispatch status expose the worker's pending tool and latest recorded
  progress when the native session can be bound to the execution attempt.
  Member heartbeats identify long-running calls for inspection. A recorded
  dispatch return or goal outcome takes precedence over earlier tool activity.

## 0.1.0a122 — 2026-11-19

- New Claude executions use a 20-minute default for foreground Bash calls.
  Long commands can request a larger budget up to the existing 24-hour limit.
  Root and adaptive worker instructions cover explicit budgets for long suites
  and short probes. Descriptor-backed goal recovery retains its recorded Bash
  timeout settings.

## 0.1.0a121 — 2026-11-16

- Expose the recorded manager's remaining work in goal status alongside its
  decision receipt. Preserve historical absence and empty-list semantics while
  keeping candidate review and project acceptance separate.
- Clarify the distinction between standalone analysis work packages and managed
  development records in the long-task architecture review.

## 0.1.0a120 — 2026-11-13

- Cancel a goal's bound execution through the existing stop and reconciliation
  owners, preserving source changes and historical evidence without a recovery grant.
- Report the blocking predecessor without appending recovery commands for a
  rejected goal. Observe existing executor occupancy before paid coordination.

- Preserve the owning goal's prior review findings and candidate delta after
  explicit worker recovery or a failed candidate-check retry. Read amendment
  and continuation lineage from the retained manifest without replaying the
  previous continuation instruction.

## 0.1.0a119 — 2026-11-10

- Preserve prior review findings and the last two review results when an
  interrupted correction resumes. Resolve continuation and automatic-round
  references through existing owners so manager and expert decisions receive
  the same feedback as final reviewers.
- Reuse a retained expert answer when an unmanaged correction continues with
  the same review question. A changed question requests a new consultation.
- Preserve whole-goal handback through intermediate design reviews. New manager
  decisions record remaining work; incomplete final handoffs return through the
  existing feedback loop. Intermediate independent reviews use worker delegation,
  while final reviewers assess the complete ordered deliverable.
- Extend independent-review connection recovery to a five-minute admission
  window, with delays of 15, 30, 60, 60, 60 and 60 seconds. Persist the original
  deadline and attempt count in the existing goal manifest. Failed-call time
  counts toward the window; a running review retains its ordinary task deadline.
- Retry only explicit DNS or connection-refused failures whose complete native
  stream records no prior work or uncertain-delivery error. Timeouts, resets and
  interrupted responses stop automatic replay even when no output was received.
- Recover complete recorded review verdicts before issuing another request.
  Completed slots and historical one-shot retry limits remain preserved.

## 0.1.0a118 — 2026-11-10

Explicitly migrated older goals receive the same per-slot retry allowance when
first run on this release; ordinary recovery keeps its recorded runtime.

- Retry a settled independent-review transport failure once after five seconds,
  using the existing review-slot recovery path. Keep the frozen candidate,
  request, model and provider, and reuse the other slot's completed verdict.
- Record the retry decision and failed receipt in the goal manifest before
  admission. Preserve both native attempt receipts and their predecessor link;
  restart does not renew the automatic retry allowance. Repeated failures remain
  available through explicit recovery.
- Exclude model, authentication, quota, schema, task-deadline and unresolved
  cleanup failures from transport retry. Existing reviewer selection and
  independent-review acceptance requirements remain in force.

## 0.1.0a117 — 2026-11-08

- Validate each independent review against its frozen packet and validate the
  shared candidate workspace after both reviewers settle. Temporary reproduction
  files no longer invalidate the other reviewer's returned verdict. Final HEAD,
  index and worktree checks remain required before candidate acceptance.
- Inherit omitted project preflight inputs when amending a reviewed candidate,
  including an explicitly empty resume input. Report the fields that differ
  when supplied inputs or retained project context do not match.
- On recovery refusal for new instructions against a reviewed candidate, show
  the candidate's amendment command instead of another recovery command.

## 0.1.0a116 — 2026-11-08

- Follow retained coding continuations when observing a root goal, including
  continuations after incomplete coding or provider interruption. Project the
  current child's execution, review and delivery through the original root.
- Resolve continuation chains from existing prior-record references, sharing
  link traversal with recovery. Report branching evidence without selecting by
  directory age. Recovery retains its manager-receipt consumption checks.

## 0.1.0a115 — 2026-11-07

- Accept an explicit independent review model pair through the existing frozen
  assignment mechanism, including candidates implemented by both providers.
- Place candidate closure checkouts and all test temporary paths under the
  project's scratch root instead of deriving their volume from durable evidence.
- Clarify new-task release selection and recorded-runtime recovery semantics.
- Bind explicit review pairs to whole-goal upgrade request identities and
  reconstruct their continuation arguments without losing either model.
- Retain the recorded scratch policy across whole-goal upgrades while registering
  a fresh directory for the successor round.
- Allow an instructed amendment when a completed review reports BLOCK and the
  other review is interrupted by provider failure. Retain the findings and
  original coding session; the corrected candidate receives a fresh review pair.
- Propagate registered temporary directories to independent reviewers, managers
  and experts through their existing native launch contexts, including manager
  provider transfers and completed-call replay.

## 0.1.0a114 — 2026-11-07

- Return empty root mailbox waits on the next observation tick when no native
  command, active member or pending input owns unfinished work. Waiting teams
  retain their existing quiet-progress interval and native wait configuration.
- Suppress an empty-wait observation when a background completion already owns
  that wait's wake-up. Retain original command handles and result collection.
- Keep input pauses, repeated-result suppression, frozen launch instructions,
  independent review and process cleanup under their existing owners.

## 0.1.0a113 — 2026-11-07

- Consolidate Codex member, command and mailbox-wait observations under the
  existing member activity owner. Recognize resumed member turns and ignore
  stale child-turn notifications.
- Re-arm quiet-team delivery after new successful edits or changed command
  results. Repeated waits and unchanged results retain their previous observation.
  Include root-only mailbox waits after all members have completed.
  Replayed child item events retain their original transcript activity time.
- Let managed execution roots implement assigned slices directly and make
  reversible decisions within scope. The manager retains scope and readiness;
  independent candidate review remains separate.
- Report index, reading and model-cost heuristics as advice for new launches.
  Preserve explicit model choice, storage ownership and reviewer admission,
  including the root executor when coding work is shared with members.
  Recovery retains its recorded launch policy and team instructions.

## 0.1.0a112 — 2026-11-06

- Resolve the review base for a new automatic candidate review from the
  project's recorded integration branch when its merge base advances along
  the goal's starting history. Freeze the selected base in the review checkpoint.
- Follow the consumed continuation across an authorized order revision and
  bind manager calls to the linked runs when projecting goal status.

## 0.1.0a111 — 2026-11-06

- Deliver Codex command completion notices only for commands observed to finish
  during the owning thread's wait. Completed foreground results stay with the
  original command tool.
- Notify the root once per turn when all observed active owners are waiting and
  no command or operator or manager input is pending at the existing member
  progress threshold. Native wait intervals and process cleanup are unchanged.
- Show the active worker and coordinator, recent worker updates and questions,
  manager decision receipts, index preparation, and temporary storage in goal
  status.
- Accept a soft wall-clock reporting budget on new goals. Keep manager checks
  within the order's acceptance criteria and required project gates.

## 0.1.0a110 — 2026-11-06

- Follow the manager's retained answer chain in goal status and show the current
  continuation outcome and recovery command.
- Allow projects to place registered worker scratch on a separate volume from
  goal evidence. Continuations retain the recorded location policy, and the
  owning goal reclaims disposable storage at completion.

## 0.1.0a109 — 2026-11-05

- Freeze the manager assignment in each managed continuation's execution intent.
  Recovery uses that assignment and the recorded dispatch input to identify the
  attempt that actually ran.
- Associate live operator input and manager receipts with the active or settled
  worker attempt. Show the execution and assignment in status and the delivery
  baseline, and recover the coding session from a matching review checkpoint
  when the outcome omits it.
- Finalize completed independent reviews using the original call's recorded
  backend identity and verified receipt. New native calls check the current
  configuration at admission.

## 0.1.0a108 — 2026-11-05

- Bind managed worker packages to the active goal round, including resumed
  worker streams, and display the recorded phase for settled outcomes.
- Preserve completed review verdicts when another slot fails. Show the
  retained checkpoint recovery command on review refusal.
- Allow operator-directed coding to continue in the original session after a
  provider interrupts review. Retain the old review outcome and its recovery route.
- Select the active round's bound worker package for manager handback, including
  numbered continuations.
- Apply project review staffing to standalone review and preserve explicit
  selectors. Identify order revision field mismatches and route closure
  corrections through the existing goal recovery entry.

## 0.1.0a107 — 2026-11-04

- Explain missing recorded runtime dependencies during amendment or recovery
  with an explicit `--upgrade-runtime current` invocation at the settled boundary.
- Return the current worker's absolute live log path in status summaries,
  using the exact execution binding and recorded launcher.
- Retain the latest launch policy when consecutive session records share a
  timestamp, using their existing numbered continuation order.
- Consolidate currently known scope dependencies into one operator question.
  New manager requests and worker instructions carry the same versioned guidance;
  retained requests preserve their original rendering.

## 0.1.0a106 — 2026-11-04

- Show current goal execution, runtime provenance, pending operator input and
  the recorded next invocation through a concise read-only status summary.
- Summarize usage by role and provider and compare native identities against a
  saved report with `--usage-since`, counting cumulative session growth once.
- Display execution, candidate review and project acceptance as separate delivery
  levels. Document direct single-client execution and managed independent review
  as two first-use routes.
- Start distinct persistent goals after abandoned executions are closed, with
  numbered dispatch evidence and unchanged historical journals. Identical goal
  retries reuse their successor; new goals can select their current assignment.
- Consume operator updates arriving during coordination before applying the
  returned decision. Retain the updated feedback phase across recovery and
  process live updates before steering the worker.

## 0.1.0a105 — 2026-11-04

- Coalesce unchanged tool observations across live coordination using the request,
  result and member identity. Preserve new results, changed working contents and
  explicit operator input; ignore outer blank lines in repeated protocol reports.
- Recognize recurring candidate trees and blocking findings during automatic
  correction, retaining new measured failures and existing escalation opportunities.
- Publish an operator question when coordination repeats an expert question whose
  valid answer it already received against unchanged evidence. Retain native
  receipts and resume through the existing explicit-answer lifecycle.
- Select goal recovery before project launch defaults when `--recover-goal` is
  supplied, including retained-only inspection without a separate mode flag.

## 0.1.0a104 — 2026-11-04

- Consume live manager readiness decisions after the current native worker turn
  settles. Publish commander questions as awaiting-input outcomes; route review
  and artifact delivery through their existing stages without restarting workers.
- Coalesce repeated worker protocol messages across manager delivery when the
  observed commit and execution evidence remain unchanged. Preserve new questions,
  tool results and terminal-race events through the existing goal records.
- End repeated review of an unchanged dirty candidate and identical worker
  assignments returning the same result against unchanged source. Retain the
  completed checkpoint and request an explicit commander decision.
- Restore completed Claude handbacks through the original execution journal,
  including verified native terminals whose completion publication was interrupted.
  Preserve failed return codes, session identity and original execution evidence.

## 0.1.0a103 — 2026-10-28

- Remove the obsolete directory-timestamp cache from explicit history audits.
  Each audit reads its requested roots afresh, including records created with
  unchanged directory timestamps. Routine version rotation continues without
  archive traversal.

- Separate Sonnet implementation from Opus coordination for new Claude goals.
  Add project staffing defaults and the catalogue-resolved `opus-sol` review
  profile; infer the coding transport from a known explicit model family.
- Preserve eligible review slots during automatic reselection and apply single
  slot handoffs before selecting remaining defaults. Record review admission
  failures with a recoverable outcome and their original refusal.
- Reuse tier-state decisions for automatic Codex reviewers between correction
  rounds. Retain completed sibling verdicts when a measured Sol quota refusal
  permits one Astra attempt, and record the transition in the outcome.

- Admit an explicit contract revision after a failed worker has settled at the
  manager feedback boundary. Verify the retained checkpoint through the existing
  dispatch completion owner before publishing the revision.

- Rotate installed version directories from current selection, one rollback,
  explicit active-task holds and live host references. Daily cleanup no longer
  traverses historical archives; archive investigation uses `--audit-history`.
- Stop rotation after ten minutes and report the completed removals and remaining
  targets. Record removed bytes through the existing native deletion operation.
- Add the release-rotation skill and make storage disposition part of each release.

## 0.1.0a102 — 2026-10-24

- Record observed coding leads and team members separately from editing authors.
  Reconcile older participation from hash-bound retained streams for review
  selection without changing the frozen checkpoint.
- Exclude retained reviewer models when replacing unfinished default slots, so
  partial reselection preserves distinct models and completed results.
- Accept retry progress before Codex thread identity while retaining identity,
  completion and terminal-error requirements.
- Match registered release aliases in process, scheduler and Python dependency
  observations. Remove unused relocated installations and their aliases through
  the existing serialized retention operation.

## 0.1.0a101 — 2026-10-24

- Treat Codex stream reconnect notices before the final retry as progress.
  Preserve terminal provider failures and nonzero process exits, and retain a
  completed healthy reviewer when its sibling fails.
- Apply the same reviewer-independence selection during launch and recovery.
  Reselect conflicting default assignments through existing review transfers,
  retain explicit choices and reuse completed eligible reviews.
- Report directory counts, discovered records and cumulative reader time by
  physical evidence root in release-retention results.
- Establish an ordered storage closeout procedure: dispose of completed
  generated output, retain primary evidence, reuse the full maintenance
  invocation and prune authorized candidates in one operation.

## 0.1.0a100 — 2026-10-24

- Allow an explicit coding-provider handoff in a managed goal while retaining
  the manager session, failed-worker feedback and completed evidence. Resume the
  replacement worker after normal return or interrupted checkpoint publication.
- Report invalid project-adapter default values at the configuration boundary.
  Support `--no-disposable-scratch` as an explicit override for a new goal.
- Treat previously observed evidence directories and records that disappear
  during retention refresh as absent, while retaining missing dependencies of
  records that still exist. Rediscover replacement directories on later refreshes.
- Verify artifact path normalization at the existing delivery boundary before
  scratch reclamation.

## 0.1.0a99 — 2026-10-24

- Complete owned-process cleanup when a native root exits, then drain buffered
  output before closing pipe handles. Descendants retaining inherited output
  handles no longer hold manager or execution completion open.
- Preserve the prior coding checkpoint before publishing its replacement in
  normal execution and recovery. Interrupted multi-turn publication can recover
  completed worker feedback without replaying the worker.
- Preserve declared review-author exclusions during standalone review recovery
  and provider handoff.
- Apply the existing explicit task deadline to project review and acceptance
  hooks, including admission and owned-process cleanup.
- Discover new goal and hosted-request records in changed evidence directories
  during release pruning, while reusing unchanged directory discovery.
- Retain an explicit native wait interval across hosted scheduler submission.
- Resolve new-goal provider and disposable-storage defaults through the same
  project contract for descriptors and adapters. Explicit role selections and
  retained task configuration preserve their precedence.
- Pass registered temporary directories to Codex exec, Codex app-server and
  Claude coding workers through the frozen launch context. Standard temporary
  files and pytest's default temporary directories use the owning goal's storage.

## 0.1.0a98 — 2026-10-23

- Add opt-in disposable storage for new goals, retained through review and
  recovery and reclaimed by the existing completion owner. Record removed
  bytes and cleanup failures in task usage; preserve named delivered artifacts
  and historical directories.
  Finalize cleanup and usage before publishing completion so interrupted
  cleanup resumes from the existing checkpoint without a stale usage reference.

- Allow project descriptors to select the default coding provider for new goals.
  Explicit choices take precedence and recorded recovery choices remain unchanged;
  staffing output and prepared goals record the project source.

- Wait for the controller's intent-lock handoff within the existing stop deadline
  after verified cleanup is published; both native transports preserve unfinished work.
- Verify that failed-worker feedback carries the operator answer to the retained
  manager, including interruption after feedback publication, and correct the
  waiting-for-input recovery fixture's phase.
- Include recovery-preflight and controller-stop regression tests in public CI.
- Add per-run elapsed time to the worker output and scoped-reading comparisons.
  Native output reduced aggregate elapsed time by 3.18%; scoped reading increased
  it by 6.94% despite reducing tokens.

## 0.1.0a97 — 2026-10-23

- Scope project startup reading to task-relevant sections and reuse unchanged
  instructions already present in the worker context.
- Keep combined read output within the enclosing tool-call budget and retrieve
  required missing ranges after truncation, preserving large output in task evidence.
- Publish the same-task worker comparison: the two scoped-reading repetitions
  used 16.06% fewer total tokens and 9.23% fewer uncached input tokens than the
  retained controls; overlapping guidance reads decreased from 19 to 9.
- Retain role-based output defaults, explicit overrides and recorded task settings.
  See [scoped project reading](docs/WORKER_READING_ANALYSIS.md) for the task,
  measurements and validation results.

## 0.1.0a96 — 2026-10-23

- Capture the reviewer role for independent review-group members, preserving
  native Codex output settings and recording the selected settings in backend identity.
- Bound deadline-free Git observations by 300 seconds without stdout or stderr
  output; progressing observations continue and stalled calls return a named block.
- Validate review response shape before inspecting field-read receipts.
- Restore the recovery test fixture's persisted outcome and include its manager
  continuation cases in public CI.
- Clarify assignment-scan bounds, capacity-retry exception ownership and rollback
  for tasks that retain a95 review contracts.

## 0.1.0a95 — 2026-10-23

- Require pointer and value-digest receipts for referenced fields in new review
  checkpoints. Historical review requests and completed verdicts retain their contracts.
- Bound legacy assignment reads to 1 MiB and report malformed or unmatched input
  through the existing manager hand-back outcome.
- Keep usage reporting available when delivery-baseline projection fails.
- Apply the task deadline to Git observations and report expiry as a named goal block.
- Preserve capacity-retry failures without masking their cause or attaching a
  predecessor package to deadline stops.
- Restore the 3,000-token output default for workers and managers; retain native
  output settings for Codex reviewers and preserve explicit or recorded settings.
- Require a version-bound acceptance receipt for default runtime selection.
  Document one source authority, clean tagged builds, publication and rollback.
- Correct the recovered-assignment test's public fixture reference and extend CI.

## 0.1.0a94 — 2026-10-23

- Preserve the exact dispatch package when provider-capacity retry admission
  stops before the goal publishes worker feedback.
- Resolve ambiguous legacy manager assignments from the bound native input,
  frozen request digest and retained manager decision. Exclude worker results
  already recorded in the coding checkpoint.
- Restore verified failed dispatches with their original return code and return
  them to the existing manager-feedback path on explicit recovery.
- Clear consumed pending-dispatch references when publishing a checkpoint.
- Add installed-package regression coverage for failed handback, historical
  ambiguity, stale packets and recovery without repeating completed work.

## 0.1.0a93 — 2026-10-23

This release includes the delivery baseline, retained review feedback, review
context references, evidence-reading policy and native Codex output configuration
described below. It also includes the expanded examples, terminal demonstration,
contribution workflow and Windows installed-package CI introduced after 0.1.0a92.

See the [release and upgrade guide](docs/RELEASING.md) for installation, runtime
selection, project configuration and rollback.

### Native Codex tool-output settings — 2026-10-23

- Default new Codex launches to native tool-output settings through the existing
  launch configuration; preserve explicit limits and frozen historical values.
- Verified reduced requirement and guidance rereads with byte-identical native
  review requests, and published the actual token comparison.
- Added launch-context regressions to public CI and documented zero/default
  selection and explicit-limit restoration.

### Review evidence reading — 2026-10-23

- Added a checkpoint-owned reading policy that groups focused evidence reads
  and reuses inspected content at the same candidate revision.
- Preserved historical request rendering, complete requirement coverage and
  request identity through review recovery and runtime-upgrade history.
- Published native token and tool-loop measurements from the retained
  conflict-response scenario.

### Live delivery validation and stopped-review status — 2026-10-23

- Exposed task, candidate, checkpoint and recorded recovery invocation when a
  review stops before publishing its outcome.
- Verified the generated recovery command with real native reviewers and
  preserved completed review receipts.
- Published measured token usage, original-session correction and recovery
  results for the retained conflict-response defect.

### Review context references — 2026-10-23

- Reused the existing review checkpoint for long task, changed-file, project
  and execution-decision fields in independent review requests.
- Preserved complete context hashes, inline checks and findings, and the
  original rendering of retained checkpoints and short inputs.
- Added installed coverage for field retrieval and interrupted review recovery
  that reuses the completed reviewer.

### Retained review feedback — 2026-10-23

- Connected goal and hosted status to retained task, candidate, review findings
  and artifact references.
- Added the existing recorded-session amendment command to feedback status,
  using the shared interpreter, project-entry and environment formatter.
- Added an anonymized conflict-response correction regression covering PASS
  and BLOCK findings, candidate checks and linked successor results.
- Documented feedback states and continuation steps and included the regression
  in public installed-package CI.

### Delivery baseline — 2026-10-22

- Extended `--foundry-usage` with task, native execution, candidate commit,
  check, review and project acceptance associations from retained records.
- Added invocation counts and recorded status distributions, with separate
  automatic-container and direct-dispatch counts.
- Included retained invocation elapsed time and existing phase timing summaries.
- Added offline coverage for linked records, duplicate selection and partial
  history to the public installed-package CI.

### First-use documentation — 2026-10-22

- Connected the README quickstart directly to task execution, preserving the
  initialized project and interpreter variables.
- Aligned all example guides with source and wheel installation environments.
- Added release extraction steps, checksum verification instructions, and
  official native-client setup links.
- Documented the Claude Opus manager required by the Codex coding/review goal
  and clarified manager selection alongside coding and review providers.
- Recorded fresh installation, native execution, continuation, and independent
  review verification results.

### Project showcase — 2026-10-22

- Added a 24-second terminal demonstration, asciicast replay, and text transcript
  of a completed native Codex continuation and its four result tests.
- Documented a runtime recovery-routing development case with synthetic project
  details, public implementation references, and nine passing regression cases.
- Linked the showcase from the README and included its assets in the source
  distribution.

### Contribution infrastructure — 2026-10-22

- Added public Windows/Python CI for package builds, installed-runtime checks,
  and example initialization, with downloadable reports and distributions.
- Documented contribution setup, test selection, pull request submission, and review.
- Added structured bug and feature forms and a pull request template.

### Documentation update — 2026-10-22

- Added project use cases, an architecture diagram, and package-name mapping.
- Added configuration, CLI, recovery, and troubleshooting references.
- Added runnable checkpoint-continuation and coding-with-review scenarios.
- Recorded live session continuation and two independent review results.
- Updated installation and distribution instructions for GitHub release assets.

## 0.1.0a92 — 2026-10-22

First tagged public release of Native Agent Orchestrator.

### Runtime

- Native Codex and Claude execution through a shared Python runtime.
- Durable task identity, session custody, continuation, and recovery records.
- Goal coordination, independent review, and execution usage reporting.
- Descriptor-based project registration, inspection, and status commands.

### Examples and documentation

- Standalone greeting project with a baseline test and an executable task order.
- Quickstart script using the installed runtime's public CLI.
- Instructions covering project setup, Codex execution, status inspection, and
  verification of the resulting code and tests.
- Recorded native Codex demonstration with four passing result tests.
- Source distribution includes the examples and documentation.

### Distribution

- MIT-licensed source, wheel, and source distribution.
- Python package: `foundry-runtime`; import: `foundry_runtime`.
- Commands: `foundry` and `foundry-recovery`.
- Python 3.13 or newer; Windows is the verified platform for this release.
- Native Codex and Claude clients are installed and authenticated separately.

### Verification

- 20 installed-runtime and project-launch tests passed.
- Quickstart completed from the repository and the extracted source distribution,
  using directory paths containing spaces.
- Native Codex execution completed with exit code `0`; all four task-result
  tests passed.
- Wheel installation, source archive contents, and secret scanning passed.
