"""One goal coding lifecycle; Foundry goal owns shared contracts and review."""
from __future__ import annotations
from ._compute_selection import (
    backend_for_launcher,
    compute_for_kind,
    freeze_roles,
    resolve_goal_compute,
    review_assignments,
    team_kwargs,
)
import json
from pathlib import Path
import sys
import uuid

from . import _foundry_dispatch as dispatch
from . import _foundry_goal_continuation as goal_continuation
from . import _foundry_goal_usage as goal_usage
from . import _task_identity
from ._foundry_goal_delivery import STOP_OUTCOMES, stop_cause
from ._foundry_goal_transitions import reserved_review_models
from ._project_execution import AdmissionRefused, from_record
from ._runtime_provenance import observe
from ._task_deadline import goal_scope
from .goal.contracts import CodingCheckpoint, GoalManifest, GoalOutcome, GoalRunConfig, ReviewCheckpoint
from .goal.primitives import GoalBlocked
from .goal.state_machine import (
    LIVE_SETTLEMENT_ACTION_PHASES,
    ManagerPhase,
    phase_for_manager_action,
    transition_manager_phase,
)


def apply_live_readiness(manifest, checkpoint):
    """Consume a saved live decision only after its worker completion settles."""
    guidance = manifest.get('live_manager_decision') or {}
    if checkpoint['returncode'] != 0 or guidance.get('action') not in LIVE_SETTLEMENT_ACTION_PHASES:
        return
    decision = {**(manifest.get('execution_decision') or {}), 'manager': guidance}
    manifest['execution_decision'] = decision
    transition_manager_phase(manifest, LIVE_SETTLEMENT_ACTION_PHASES[guidance['action']])
    checkpoint['options']['execution_decision'] = decision
    return decision


@goal_scope
def run_owned(order: Path, evidence_dir: Path, executable: Path, **kwargs):
    """Execute the three-part task, then judge the frozen commit twice."""
    return _execute_with_config(GoalRunConfig.from_kwargs(order, evidence_dir, executable, **kwargs))


def _execute_with_config(cfg: GoalRunConfig):
    from . import foundry_goal as owner
    _amendment = owner._amendment
    _candidate = owner._candidate
    _fact = owner._fact
    _finish_review = owner._finish_review
    _git = owner._git
    _json_bytes = owner._json_bytes
    _record_usage = owner._record_usage
    _review_focus = owner._review_focus
    _review_range = owner._review_range
    _session_from_log = owner._session_from_log
    _write = owner._write
    _write_manifest = owner._write_manifest
    amendment_prompt = owner.amendment_prompt
    artifacts = owner.artifacts
    incomplete = owner.incomplete
    resolve_executable = owner.resolve_executable

    target_worktree = cfg.target_worktree
    backend = cfg.backend
    analyst_model, analyst_effort = cfg.analyst_model, cfg.analyst_effort
    coding_model, coding_effort = cfg.coding_model, cfg.coding_effort
    role_compute = cfg.role_compute
    coding_launcher = cfg.coding_launcher
    app_server_policy = cfg.app_server_policy
    predispatch_receipt = cfg.predispatch_receipt
    review_range = cfg.review_range
    amend_from, coding_session, amend_prompt = cfg.amend_from, cfg.coding_session, cfg.amend_prompt
    compute_assignment, native_team = cfg.compute_assignment, cfg.native_team
    continuation, execution_decision = cfg.continuation, cfg.execution_decision
    launch_context = cfg.launch_context
    recovery_file, manager_state, retained = cfg.recovery_file, cfg.manager_state, cfg.retained
    task_staffing, handover, project_record = cfg.task_staffing, cfg.handover, cfg.project_record
    manager_answer, follow_up_goal = cfg.manager_answer, cfg.follow_up_goal
    migrate_recovered_manager = cfg.migrate_recovered_manager
    worker_recovery = cfg.worker_recovery
    task_deadline_at = cfg.task_deadline_at
    review_author_models = cfg.review_author_models
    review_scope = cfg.review_scope
    initializing = cfg.initializing
    disposable_scratch = cfg.disposable_scratch
    disposable_scratch_root = cfg.disposable_scratch_root
    time_budget = cfg.time_budget

    project = from_record(project_record) if project_record is not None else None
    adapter = dispatch._project_adapter(project)
    plan_prompt = adapter.execution_plan_prompt
    order = Path(cfg.order).resolve(strict=True)
    evidence_dir = Path(cfg.evidence_dir).resolve()
    executable = Path(cfg.executable).resolve(strict=True)
    reviewers = review_assignments(cfg.reviewers)
    if reviewers is not None:
        reviewers = [{**row, "executable": str(Path(row["executable"]).resolve(strict=True)
                       if row.get("executable") else resolve_executable(row["backend"]))} for row in reviewers]
    tag = _task_identity.normalized_line(order)
    cfg.validate_mode_and_pairing()
    amendment, recovery = None, None
    if review_range is None:
        authority = project if project else adapter.goal_authority()
        tree = Path(target_worktree or (project.workspace if project else authority.resolve_task(tag).worktree)).resolve(strict=True)
        if recovery_file is not None:
            from ._recovery_authorization import RecoveryAuthorization
            recovery = RecoveryAuthorization.load(recovery_file, task_key=tag, worktree=tree,
                session_id=coding_session, candidate_head=None, amendment=None,
                source_verifier=adapter.recovery_source_verifier)
        if retained is not None:
            base = retained['base_commit']
            amendment = retained['manifest'].get('amendment')
            if retained['returncode'] is None:
                mode = 'resume' if amendment or coding_session else 'dispatch'
                authority.require_task(tag, tree, mode=mode, **({'recovery': recovery} if recovery else {}))
        elif continuation:
            authority.require_task(tag, tree, mode='resume' if coding_session else 'dispatch')
            base = continuation["base_commit"]
            _git(tree, "merge-base", "--is-ancestor", base, "HEAD")
        elif amend_from:
            authority.require_task(tag, tree, mode="resume", **({'recovery': recovery} if recovery else {}))
            amendment = _amendment(order, tree, amend_from, coding_session, operator_additions=amend_prompt)
            base = amendment["base_commit"]
        else:
            authority.require_task(tag, tree)
            from ._execution_intent import ExecutionIntent
            ExecutionIntent.check_goal_occupancy(authority.common_dir, tag, tree,
                source_verifier=adapter.recovery_source_verifier)
            base = _candidate(tree)
    else:
        tree = Path(target_worktree).resolve(strict=True)
        base, candidate = _review_range(tree, *review_range)
    if project is not None and tree != project.workspace.resolve():
        raise ValueError("goal workspace differs from project descriptor")
    cfg.validate_transports()

    coding_backend = backend_for_launcher(coding_launcher)
    if (coding_backend == "agy" and review_range is None and retained is None
            and (not coding_session or handover) and launch_context is None):
        from ._launch_context import capture
        launch_context = capture(tree, backend="agy")
    analyst_compute, coding_compute, role_policy = resolve_goal_compute(
        role_compute, coding_backend=coding_backend, backend=backend, analyst_model=analyst_model,
        analyst_effort=analyst_effort, coding_model=coding_model,
        coding_effort=coding_effort)

    evidence_dir.mkdir(parents=True, exist_ok=retained is not None or initializing)
    receipt_path = (Path(predispatch_receipt).resolve(strict=True)
                    if amendment is not None and predispatch_receipt else None)
    if project is None and review_range is None and amendment is None and continuation is None and retained is None:
        receipt_path, admitted = adapter.ensure_goal_admission(
            order, tree, evidence_dir, predispatch_receipt,
            ((task_staffing or {}).get("admission") or {}).get("provider", "claude") if coding_backend == "agy" else coding_backend)
        if not admitted:
            result = GoalOutcome.admission_blocked(_fact(receipt_path)).to_dict()
            _write(evidence_dir / "outcome.json", result)
            return result
    run_id = retained['run_id'] if retained is not None else uuid.uuid4().hex
    from . import _goal_scratch
    registered_scratch = None
    if (retained is None and review_range is None and
            (disposable_scratch or (launch_context or {}).get('worker_environment'))):
        # A new child goal owns fresh scratch even if its parent's was reclaimed.
        # Same-folder recovery reuses the context stored in its checkpoint.
        scratch_base = disposable_scratch_root or (launch_context or {}).get('disposable_scratch_root')
        if scratch_base is not None:
            scratch_base = str(Path(scratch_base).resolve())
        scratch_holder = {'run_id': run_id}
        worker_environment = _goal_scratch.register(evidence_dir, scratch_holder, base=scratch_base)
        registered_scratch = scratch_holder['disposable_scratch']
        from ._launch_context import capture
        launch_context = {**(launch_context or capture(tree,
            root_role=(native_team or {}).get('lead_role', 'executor'), backend=coding_backend,
            coding_model=(coding_compute or {}).get('model'), resume_session=coding_session)), 'worker_environment': worker_environment,
            **({'disposable_scratch_root': scratch_base} if scratch_base is not None else {})}
    from ._followup import origin, announce
    requested_compute = {
        "coding": ({"backend": coding_backend, **coding_compute} if coding_compute else None)
                  if review_range is None else None,
        "review": None if reviewers is not None else {"backend": backend, **compute_for_kind(
            freeze_roles(role_policy), "review", analyst_compute)},
        "scope": "requested settings; omitted model/effort inherit native defaults",
        **({"reviews": reviewers} if reviewers is not None else {}),
    }
    if manager_state is not None:
        if (launch_context or {}).get('worker_environment'):
            manager_state = {**manager_state, 'worker_environment': launch_context['worker_environment']}
        if task_deadline_at is not None:
            manager_state = {**manager_state, 'task_deadline_at': task_deadline_at}
        if time_budget is not None:
            manager_state = {**manager_state, 'time_budget': time_budget}
    execution_options = cfg.build_execution_options(
        role_policy=role_policy,
        reviewers=reviewers,
        launch_context=launch_context,
        handover=handover,
        migrate_recovered_manager=migrate_recovered_manager,
    )
    order_fact = _fact(order)
    delivery_ctx = goal_usage.delivery_context(
        "review-only" if review_range is not None else "amendment" if amendment else "goal",
        order=order_fact, run_id=run_id, amendment=amendment,
        requested_compute=requested_compute,
    )
    if continuation is not None:
        delivery_ctx.update(mode="continuation", continues=continuation["prior_record"])
    if retained is not None:
        manifest_model = GoalManifest.from_dict(retained['manifest'])
        if recovery_file is not None:
            manifest_model.execution_recovery = _fact(recovery_file)
        manifest = manifest_model.to_dict()
    else:
        manifest = GoalManifest.create_initial(
            run_id=run_id,
            order_fact=order_fact,
            predispatch_fact=_fact(receipt_path) if receipt_path else None,
            worktree=str(tree),
            base_commit=base,
            review_scope=review_scope,
            tag=tag,
            runtime_provenance=observe(adapter=adapter),
            dispatch_evidence_root=str(adapter.evidence(tag)),
            coding_launcher=coding_launcher if review_range is None else None,
            requested_compute=requested_compute,
            disposable_scratch=registered_scratch,
            originating_session=origin(),
            task_deadline_at=task_deadline_at,
            time_budget=time_budget,
            follow_up_goal=str(Path(follow_up_goal).resolve()) if follow_up_goal is not None else None,
            project_record=project_record,
            compute_assignment=compute_assignment,
            task_staffing=task_staffing,
            handover=handover,
            reviewers=reviewers,
            native_team=native_team,
            launch_context=launch_context,
            execution_decision=execution_decision,
            manager_state=manager_state,
            manager_phase='assignment_pending' if manager_state is not None else None,
            manager_start=(
                {
                    'executable': str(executable),
                    'coding_session': coding_session,
                    'options': {**execution_options, **({'recovery_file': str(recovery_file)} if recovery_file else {})},
                }
                if manager_state is not None
                else None
            ),
            candidate_commit=candidate if review_range is not None else None,
            amendment=amendment,
            execution_recovery=_fact(recovery_file) if recovery_file is not None else None,
            continuation=continuation,
            continuation_start=(
                {
                    'executable': str(executable),
                    'options': {**execution_options, 'execution_decision': execution_decision, 'handover': handover},
                }
                if continuation is not None
                else None
            ),
            delivery_context=delivery_ctx,
        ).to_dict()
        if manifest.get('predispatch'):
            goal_usage._reference(manifest['predispatch'])
            receipt_path = Path(manifest['predispatch']['path'])
    # All recovery entries retain review lineage in the owning manifest;
    # reading it does not replay its historical continuation instruction.
    previous_review = manifest.get('amendment') or (manifest.get('continuation') or {}).get('prior_review')
    if previous_review:
        continuation_record = manifest.get('continuation') or {}
        rulings = [*manifest.get('operator_rulings', continuation_record.get('operator_rulings', [])),
                   previous_review.get('operator_additions'), continuation_record.get('answer'), manager_answer]
        manifest['operator_rulings'] = list(dict.fromkeys(text for text in rulings if text))
    if retained is None and manager_state is None and ((native_team and native_team.get('expert_consultation')) or
            (execution_decision or {}).get('tier_escalation', {}).get('action') == 'expert_consultation_required'):
        from ._compute_selection import member_roles
        manifest['expert_state'] = {'native_dir': str(evidence_dir / 'expert-owner'), 'context_reuse': 1,
            'expert': {'backend': coding_backend, **((native_team or {}).get('member_roles') or member_roles(coding_backend))['expert']}}
        if (launch_context or {}).get('worker_environment'):
            manifest['expert_state']['worker_environment'] = launch_context['worker_environment']
        if project_record:
            manifest['expert_state']['execution_profiles'] = project_record['context']['execution_profiles']
        from ._expert_consultation import review_history
        manifest['expert_packet'] = {'prior_review': (previous_review or {}).get('prior_outcome'),
            'review_history': review_history(previous_review),
            'tier_escalation': (execution_decision or {}).get('tier_escalation')}
        manifest['manager_start'] = {'executable': str(executable), 'coding_session': coding_session,
                                    'options': execution_options}
    if migrate_recovered_manager:
        manifest['worker_recovery_migration'] = True
    if manager_state is not None:
        from ._goal_intervention import input_root
        manifest['intervention'] = {'schema_version': 1,
            'root': str(input_root(evidence_dir, manifest))}
    continued_coding = None
    if (continuation or {}).get('manager_input') and retained is None:
        previous = json.loads(goal_usage._reference(continuation['manager_input']))
        packet, _ = owner.order_revision.manager_input(owner, previous, previous['manager_packet'])
        manifest['manager_packet'] = {**packet, 'operator_answer': continuation['answer'], 'run_id': run_id,
                                      'order': manifest['order']}
        if coding_backend != "agy":
            manifest['manager_packet'].pop('agy_command_guidance', None)
        if previous.get('coding_checkpoint'):
            continued_coding = CodingCheckpoint.from_dict({
                **json.loads(goal_usage._reference(previous['coding_checkpoint'])),
                'run_id': run_id,
                'order': manifest['order'],
                'options': {**execution_options, 'manager_state': manager_state, 'execution_decision': execution_decision},
            }).to_dict()
            owner._publish_coding_checkpoint(evidence_dir, manifest, continued_coding, publish=False)
            transition_manager_phase(manifest, ManagerPhase.FEEDBACK_PENDING)
    project_plan_prompt = plan_prompt
    def plan_prompt(body, decision):
        return _goal_scratch.prompt(project_plan_prompt(body, decision), manifest)
    _write_manifest(evidence_dir, manifest)
    if retained is not None or follow_up_goal is None:
        announce(evidence_dir, manifest)

    policy = {"launcher": coding_launcher, **team_kwargs(native_team),
              **({'launch_context': launch_context} if launch_context is not None else {}),
              **({"project": project} if project is not None else {})}
    if coding_launcher == "app-server" and app_server_policy is not None:
        policy["app_server_policy"] = app_server_policy
    coding = goal_usage._unknown("dispatch did not return a receipt path")
    native, outcome = None, None
    migrated_manager = False
    def capture_live_events(events):
        from ._goal_intervention import retain_events
        manifest.pop('undelivered_live_decision', None)
        retain_events(manifest, events)
        _write(evidence_dir / 'manifest.json', manifest)

    def retain_live_decision(unchanged):
        guidance = manifest.get('live_manager_decision') or {}
        if not unchanged or guidance.get('action') != 'delegate':
            return False
        manifest['undelivered_live_decision'] = {
            'guidance': guidance, 'observed_head': manifest['live_manager_packet']['observed_head'],
            'manager_call_id': manager_state.get('last_call_id')}
        _write(evidence_dir / 'manifest.json', manifest)
        return True

    def live_decision(events):
        from ._foundry_manager import live_budget
        with live_budget() as policy:
            return bounded_live_decision(events, policy)

    def bounded_live_decision(events, live_policy):
        nonlocal manifest, manager_state, manager_packet, reviewers, migrated_manager
        from time import time, monotonic
        from . import _foundry_manager
        from ._goal_intervention import incorporate, carry_events, answer_events, live_execution
        from ._foundry_goal_transitions import manager as transfer_manager, restore_opus
        from contextlib import nullcontext
        started = monotonic()
        observation = {'started_at': time(), 'state': 'running', 'stage_seconds': {},
            'automatic_timeout_seconds': live_policy['total_seconds'],
            'ordinary_timeout_seconds': live_policy['ordinary_seconds'],
            'expert_timeout_seconds': live_policy['expert_seconds'],
            'soft_warning_seconds': live_policy['soft_warning_seconds']}
        manifest['live_manager_call'] = observation
        def measured(stage, invoke):
            observation['stage'] = stage
            _write(evidence_dir / 'manifest.json', manifest)
            begin = monotonic()
            try:
                return invoke()
            finally:
                observation['stage_seconds'][stage] = observation['stage_seconds'].get(stage, 0) + monotonic() - begin
        capture_live_events(events)
        from ._context_signals import CONTEXT_RENEWAL_GUIDANCE
        packet = {'stage': 'worker_running', 'run_id': run_id, 'order': manifest['order'],
                  'observed_head': _git(tree, 'rev-parse', 'HEAD').decode().strip(),
                  'events': events, 'ownership': 'Manager decides design/readiness; current dispatch still owns worker execution.',
                  'context_renewal': CONTEXT_RENEWAL_GUIDANCE}
        if live_execution.get():
            packet['execution'] = live_execution.get()
        packet = carry_events(manifest, packet)
        packet['unanswered_instruction'] = 'Address every unanswered_live_events entry, or explicitly request the required commander ruling.'
        manifest['live_manager_packet'] = packet
        _write(evidence_dir / 'manifest.json', manifest)
        try:
            packet, queued = incorporate(manifest['intervention']['root'], packet)
            manifest['live_manager_packet'] = packet
            manifest = measured('restore_opus', lambda: restore_opus(owner, evidence_dir, manifest, live=True))
            manager_state = manifest['manager_state']
            while True:
                try:
                    with owner._run_lock(manager_state['native_dir'], reuse_owned=True, bind_goal=False) if manager_state.get('handoff') else nullcontext():
                        response = measured('coordinate', lambda: _foundry_manager.turn(manager_state, tree, packet, operator_update=queued))
                    guidance, manager_state, usage, packet = response
                    packet, queued = incorporate(manifest['intervention']['root'], packet)
                    if queued:
                        manifest.update(manager_state=manager_state, live_manager_packet=packet)
                        _write(evidence_dir / 'manager-usage.json', usage)
                        _write(evidence_dir / 'manifest.json', manifest)
                        continue
                    break
                except _foundry_manager.ManagerQuotaUnavailable as exc:
                    manifest = measured('transfer_manager', lambda: transfer_manager(owner, evidence_dir, manifest, provider='codex', migrate=False,
                        answer=None, source_locked=True, quota_receipt=exc.receipt, live=True, worker_feedback=packet))
                    manager_state = manifest['manager_state']
                    reviewers = manifest['reviewers']
                    execution_options['reviewers'] = reviewers
                    migrated_manager = True
            guidance, manager_state, usage, manager_packet = response
            manifest.update(manager_state=manager_state, manager_packet=manager_packet,
                live_manager_decision=guidance)
            transition_manager_phase(manifest, ManagerPhase.DISPATCH_PENDING)
            manifest['coordination_models'] = list(dict.fromkeys(m for m in [*manifest.get('coordination_models', []), manager_state.get('model')] if m))
            manifest['coordination'] = {**manifest.get('coordination', {}), 'status': _foundry_manager.coordination_status(manager_state),
                'last_decision': guidance['evidence'], 'during_worker_turn': True}
            if guidance['action'] == 'await_input':
                manifest['coordination']['commander_question'] = guidance['instruction']
            _write(evidence_dir / 'manager-usage.json', usage)
            answer_events(manifest, manager_packet, guidance)
            observation['state'] = 'decision_available'
            _write(evidence_dir / 'manifest.json', manifest)
            return guidance
        except Exception as exc:
            observation['state'] = 'failed'
            manifest['live_manager_error'] = {'message': str(exc), 'events': events}
            _write(evidence_dir / 'manifest.json', manifest)
            raise
        finally:
            observation['elapsed_seconds'] = monotonic() - started
            manifest['live_manager_call'] = observation
            _write(evidence_dir / 'manifest.json', manifest)

    phase = "coding"
    project_review = None
    review_base = base
    window = None
    integration_base = None
    def select_review_base(head):
        nonlocal review_base, integration_base
        from ._foundry_goal_delivery import integration_review_base
        integration_base = integration_review_base(owner, project, tree, base, head)
        review_base = integration_base['base_commit'] if integration_base else base

    def observe_project_review(head):
        nonlocal project_review, window
        from ._foundry_goal_delivery import review_window
        window = review_window(owner, tree, base, review_base, head, previous_review, manifest.get('review_scope'))
        if project is not None:
            project_review = project.review_context(evidence_dir,
                task={"tag": tag, "order": manifest["order"], "run_id": run_id},
                subject={"base_commit": window['base_commit'], "candidate_commit": head,
                         "working_changes": _git(tree, "status", "--porcelain=v1").decode("utf-8", errors="replace")},
                env=dispatch._utf8_env())
            if project_review["status"] != "ready":
                raise GoalBlocked("project review context requires owner action", "coding_incomplete",
                                  workspace={"project_review": project_review})

    def candidate_for_review():
        # Project delivery/handoff is observed before requiring an executor commit.
        if project is None:
            return _candidate(tree, base)
        observed_head = _git(tree, "rev-parse", "HEAD").decode().strip()
        select_review_base(observed_head)
        observe_project_review(observed_head)
        candidate = _candidate(tree, review_base)
        if candidate != observed_head:
            raise GoalBlocked("candidate changed during project observation; review the owner's final candidate",
                              "coding_incomplete", workspace={"project_review": project_review,
                              "observed_head": observed_head, "current_head": candidate})
        return candidate

    def progress_snapshot():
        from ._repository_observation import snapshot
        try:
            return snapshot(tree)
        except (OSError, ValueError, RuntimeError):
            return None

    def repeated_work_question(question, source):
        nonlocal phase
        phase = 'coding'
        transition_manager_phase(manifest, ManagerPhase.AWAITING_INPUT)
        manifest['assignment_refusal_question'] = {'question': question, 'source': source}
        _write_manifest(evidence_dir, manifest)
        raise GoalBlocked(question, 'awaiting_input')

    # An explicit answer starts a new attempt; prior observations remain in the
    # predecessor's immutable evidence, not as a reason to reject that answer.
    if manager_answer is not None or (continuation or {}).get('answer') is not None:
        manifest.pop('review_refusal_observation', None)
        manifest.pop('worker_progress_observation', None)

    def review_or_feedback(*, artifact_handoff=False):
        nonlocal manager_packet
        try:
            remaining = (execution_decision or {}).get('manager', {}).get('remaining_work')
            if remaining:
                raise GoalBlocked('whole-goal handback still has unfinished ordered work',
                                  'coding_incomplete', workspace={'remaining_work': remaining})
            return True if artifact_handoff else candidate_for_review()
        except GoalBlocked as exc:
            workspace = exc.workspace or {}
            unfinished = workspace.get('remaining_work')
            if not manager_state or not (unfinished or workspace.get('status_porcelain', '').strip()):
                raise
            source = progress_snapshot()
            observation = {'reason': str(exc), 'source': source,
                **({'remaining_work': unfinished} if unfinished else {}),
                'operator_answer': (execution_decision or {}).get('manager', {}).get('operator_answer')}
            previous = manifest.pop('review_refusal_observation', None)
            if source is not None:
                manifest['review_refusal_observation'] = observation
                if previous == observation:
                    repeated_work_question(
                        ('The same incomplete handoff was requested again without new evidence. Commander ruling required.' if unfinished else
                         'Review was requested again for the same dirty candidate without new evidence. Commander ruling required.'),
                        'repeated_review_refusal')
            manager_packet = {**manager_packet, 'stage': 'worker_returned',
                'review_refusal': {'reason': str(exc), 'workspace': exc.workspace,
                    'instruction': ('Delegate the remaining ordered work, including intermediate independent review through the existing worker; retain its evidence and continue toward the whole-goal handback.' if unfinished else
                        'Review requires a committed, clean candidate. Resolve the project handoff/commit prerequisites through the worker, or request an operator decision; then route again.')}}
            manifest['manager_packet'] = manager_packet
            transition_manager_phase(manifest, ManagerPhase.FEEDBACK_PENDING)
            _write_manifest(evidence_dir, manifest)
            return None

    try:
        rc, coding_evidence, coding_turns = None, [], []
        if review_range is None:
            if manager_state is None and manifest.get('expert_state'):
                from . import _expert_consultation as experts, _foundry_manager
                question = experts.review_request(manifest['expert_packet'])
                if question:
                    if manager_answer is not None:
                        execution_decision = {**(execution_decision or {}), 'operator_answer': manager_answer}
                    answer = (execution_decision or {}).get('expert_consultation')
                    if not answer or answer.get('question') != question:
                        transition_manager_phase(manifest, ManagerPhase.EXPERT_PENDING)
                        _write_manifest(evidence_dir, manifest)
                        answer = experts.consult(_foundry_manager._turn, manifest['expert_state'], tree,
                                                 question, manifest['expert_packet']['prior_review'])
                    execution_decision = {**(execution_decision or {}), 'expert_consultation': answer}
                    manifest['execution_decision'] = execution_decision
                    transition_manager_phase(manifest, ManagerPhase.DELEGATION_READY)
                    _write_manifest(evidence_dir, manifest)
            manager_repeat = False
            manager_packet = {"stage": "assign", "run_id": run_id, "order": manifest["order"],
                'tier_escalation': (execution_decision or {}).get('tier_escalation'),
                "prior_review": (previous_review or {}).get('prior_outcome'),
                "operator_answer": continuation["answer"] if continuation else (amendment or {}).get('operator_additions'),
                **({'question_checkpoint': continuation['checkpoint']} if continuation else {}),
                "coding_session": coding_session}
            if (manager_state or {}).get('review_convergence') in (1, 2):
                from ._expert_consultation import review_history
                manager_packet['review_history'] = review_history(previous_review)
            if manager_state is not None and not manager_state.get('last_call_id'):
                manager_packet['original_order'] = project.prompt(order.read_text(encoding='utf-8-sig')) if project else order.read_text(encoding='utf-8-sig')
            if (continuation or {}).get('manager_input'):
                manager_packet = manifest['manager_packet']
                if continued_coding:
                    rc, coding_evidence = continued_coding['returncode'], list(continued_coding['evidence'])
                    coding = continued_coding['coding_usage']
                    coding_turns = list(coding.get('managed_turns', []))
                    manager_repeat = True
            if retained is None and coding_backend == "agy" and launch_context is not None:
                from ._dispatch_agy import command_guidance
                manager_packet["agy_command_guidance"] = command_guidance(launch_context["settings"])
            if retained is not None:
                rc, coding_evidence = retained['returncode'], list(retained['evidence'])
                coding = retained['coding_usage']
                coding_turns = list(coding.get('managed_turns', []))
                manager_repeat = rc is not None
                manager_packet = manifest.get('manager_packet', manager_packet)
                if manager_answer is not None:
                    manager_packet = {**manager_packet, 'operator_answer': manager_answer}
            if migrate_recovered_manager and (continuation or {}).get('manager_input'):
                from ._foundry_goal_transitions import manager as transfer_manager
                manifest = transfer_manager(owner, evidence_dir, manifest, provider=None,
                    migrate=True, answer=continuation['answer'], source_locked=True, worker_feedback=manager_packet)
                manager_state, manager_packet = manifest['manager_state'], manifest['manager_packet']
                migrate_recovered_manager = False
                migrated_manager = True
            while True:
                if manifest.get('manager_phase') == 'artifacts_pending' and not owner.order_revision.pending(manifest):
                    if review_or_feedback(artifact_handoff=True) is not None:
                        phase = 'artifacts'
                        break
                if manager_state is not None and not ((recovery_file or migrate_recovered_manager) and not manager_repeat):
                    if manifest.get('manager_phase') == 'awaiting_input' and not owner.order_revision.pending(manifest):
                        raise GoalBlocked(manifest['execution_decision']['manager']['instruction'], 'awaiting_input')
                    if manifest.get('manager_phase') == 'review_pending' and not owner.order_revision.pending(manifest):
                        phase = 'candidate'
                        candidate = review_or_feedback()
                        if candidate is not None:
                            break
                        phase = 'coding'
                    from . import _foundry_manager
                    if ((compute_assignment or {}).get('profile_version', 0) >= 5 or coding_backend == 'agy') and manifest.get('manager_phase') != 'delegation_ready':
                        from ._compute_selection import execution_evidence, escalation
                        tier = escalation((coding_compute or {}).get('model'), execution_evidence(coding),
                            reserved_models=reserved_review_models(task_staffing, compute_assignment, reviewers, manager_state))
                        if tier and tier['action'] == 'expert_consultation_required' and manager_state.get('expert'):
                            key = [tier['from_model'], tier['signals']]
                            if key not in manager_state.get('tier_consultations', []):
                                manager_packet = {**manager_packet, 'tier_escalation': tier}
                    from ._foundry_goal_transitions import restore_opus
                    manifest = restore_opus(owner, evidence_dir, manifest)
                    if manager_state != manifest['manager_state']:
                        manager_state = manifest['manager_state']
                        migrated_manager = True
                    try:
                        # Launch metadata is not manager input: changing the latter
                        # would turn a retained decision replay into a new paid turn.
                        manager_state = {**manager_state, 'recorded_coding_model': (coding_compute or {}).get('model')}
                        from ._goal_intervention import incorporate, carry_events, answer_events
                        manager_packet = carry_events(manifest, manager_packet)
                        manager_packet, queued_update = incorporate(manifest['intervention']['root'], manager_packet)
                        manager_packet, revision_update = owner.order_revision.manager_input(owner, manifest, manager_packet)
                        from contextlib import nullcontext
                        with owner._run_lock(manager_state['native_dir'], reuse_owned=True, bind_goal=False) if migrated_manager else nullcontext():
                            retained_live = manifest.pop('undelivered_live_decision', None)
                            if (retained_live and not manager_answer and not queued_update and not revision_update
                                    and not manager_packet.get('unanswered_live_events')
                                    and retained_live['manager_call_id'] == manager_state.get('last_call_id')
                                    and retained_live.get('observed_head') == manager_packet.get('observed_head')
                                    and retained_live.get('observed_head') is not None
                                    and not manager_packet.get('tier_escalation')
                                    and not any(row.get('status') == 'manager_answer_required'
                                                for row in manager_packet.get('member_tier_decisions', []))):
                                manager_result = (retained_live['guidance'], manager_state,
                                    json.loads((evidence_dir / 'manager-usage.json').read_bytes()), manager_packet)
                            else:
                                manager_result = _foundry_manager.turn(manager_state, tree, manager_packet,
                                    operator_update=manager_answer is not None or queued_update or revision_update or bool(manager_packet.get('unanswered_live_events')),
                                    pending_only=manifest.get('manager_phase') == 'delegation_ready' and manager_answer is None
                                        and not queued_update and not revision_update and not manager_packet.get('unanswered_live_events'))
                    except BaseException as exc:
                        if getattr(exc, 'manager_packet', None) is not None:
                            manifest['manager_packet'] = exc.manager_packet
                            if manifest.get('manager_phase') == ManagerPhase.DELEGATION_READY:
                                transition_manager_phase(manifest, ManagerPhase.FEEDBACK_PENDING)
                            _write_manifest(evidence_dir, manifest)
                        if getattr(exc, 'manager_usage', None) is not None:
                            _write(evidence_dir / 'manager-usage.json', exc.manager_usage)
                        elif getattr(exc, 'analyst', None) is not None:
                            _write(evidence_dir / 'manager-usage.json', exc.analyst.evidence_snapshot())
                        if isinstance(exc, _foundry_manager.ManagerQuotaUnavailable) and coding_backend == 'codex':
                            from ._foundry_goal_transitions import manager as transfer_manager
                            manifest = transfer_manager(owner, evidence_dir, manifest, provider='codex',
                                migrate=False, answer=None, source_locked=True, quota_receipt=exc.receipt)
                            manager_state, manager_packet = manifest['manager_state'], manifest['manager_packet']
                            reviewers = manifest['reviewers']
                            execution_options['reviewers'] = reviewers
                            migrated_manager = True
                            continue
                        raise
                    manager_answer = None
                    if manager_result is not None:
                        guidance, manager_state, manager_usage, manager_packet = manager_result
                        if revision_update:
                            manifest['manager_order_revision'] = manager_packet['order_revision']['evidence']
                        answer_events(manifest, manager_packet, guidance)
                        manager_packet, late_update = incorporate(manifest['intervention']['root'], manager_packet)
                        manifest['coordination_models'] = list(dict.fromkeys(m for m in [*manifest.get('coordination_models', []), manager_state.get('model')] if m))
                        tier = manager_packet.get('tier_escalation') or {}
                        if tier and guidance.get('expert_consultation'):
                            key = [tier['from_model'], tier['signals']]
                            manager_state['tier_consultations'] = [*manager_state.get('tier_consultations', []), key]
                        execution_decision = {**(execution_decision or {}), 'manager': guidance}
                        if manager_state.get('live_coordination') == 1:
                            manifest['coordination'] = {**manifest.get('coordination', {}),
                                'status': _foundry_manager.coordination_status(manager_state),
                                'last_decision': guidance['evidence']}
                        manifest.update(manager_state=manager_state, manager_packet=manager_packet, execution_decision=execution_decision)
                        transition_manager_phase(manifest, phase_for_manager_action(guidance['action'], late_update=bool(late_update)))
                        _write(evidence_dir / 'manager-usage.json', manager_usage)
                        _write_manifest(evidence_dir, manifest)
                        if late_update:
                            continue
                        if guidance['action'] == 'await_input':
                            raise GoalBlocked(guidance['instruction'], 'awaiting_input')
                        if guidance['action'] == 'deliver_artifacts':
                            if review_or_feedback(artifact_handoff=True) is not None:
                                phase = 'artifacts'
                                break
                            continue
                        if guidance['action'] == 'review':
                            phase = 'candidate'
                            candidate = review_or_feedback()
                            if candidate is not None:
                                break
                            phase = 'coding'
                            continue
                if manager_repeat:
                    if not coding_session:
                        phase = 'coding'
                        raise GoalBlocked('manager continuation needs the original coding session', 'coding_incomplete')
                    # Observe the dispatcher's existing task status before marking
                    # a launch uncertain. If the owner must update that status,
                    # the exact completed manager decision remains resumable.
                    authority.require_task(tag, tree, mode='resume')
                reserved = reserved_review_models(task_staffing, compute_assignment, reviewers, manager_state)
                if coding and manager_state is not None and ((compute_assignment or {}).get('profile_version', 0) >= 5 or coding_backend == 'agy'):
                    from ._compute_selection import execution_evidence, escalation, tier_state
                    observed = execution_evidence(coding)
                    decision = escalation((coding_compute or {}).get('model'), observed, reserved_models=reserved)
                    execution_decision = tier_state(execution_decision, coding_compute or {}, decision, evidence=observed)
                    manifest['execution_decision'] = execution_decision
                    decision = decision or execution_decision.get('tier_reset')
                    if decision:
                        if decision['action'] in ('escalate', 'return_to_baseline'):
                            coding_compute = {'model': decision['model'], 'effort': decision['effort']}
                            manifest['requested_compute']['coding'] = {**(manifest['requested_compute'].get('coding') or {}), **coding_compute}
                            if role_policy:
                                role_policy = {**role_policy, 'roles': {**role_policy['roles'],
                                    'coding': {**role_policy['roles']['coding'], **coding_compute}}}
                                execution_options['role_compute'] = role_policy
                            else:
                                execution_options.update(coding_model=decision['model'], coding_effort=decision['effort'])
                            if manifest.get('manager_start'):
                                manifest['manager_start']['options'].update({k: execution_options[k] for k in
                                    ('role_compute', 'coding_model', 'coding_effort') if k in execution_options})
                assignment = (execution_decision or {}).get('manager')
                if worker_recovery and not manager_repeat:
                    assignment = (retained or {}).get('worker_assignment', assignment)
                if reserved:
                    from ._compute_selection import coding_review_conflict, review_model_id
                    from ._launch_context import capture
                    selected = (coding_compute or {}).get('model')
                    conflict = coding_review_conflict(selected, reserved)
                    if conflict:
                        raise GoalBlocked(conflict)
                    if coding_backend == 'claude' or (native_team or {}).get('profile') == 'adaptive':
                        if launch_context is None:
                            launch_context = capture(tree, root_role=(native_team or {}).get('lead_role', 'executor'),
                                                     backend=coding_backend, coding_model=selected)
                        hooks = launch_context.get('tool_discipline')
                        if hooks:
                            from ._model_catalogue import tier_for_model
                            names = {review_model_id(m) for m in reserved}
                            aliases = {tier for m in names if (tier := tier_for_model(m))}
                            from ._compute_selection import execution_evidence
                            authors = set((previous_review or {}).get('review_exclusion_models') or ())
                            if coding:
                                authors.update(execution_evidence(coding)['review_exclusion_models'])
                            policy['launch_context'] = {**launch_context, 'tool_discipline': {
                                **hooks, 'reserved_review_models': sorted(names | aliases),
                                **({'review_exclusion_models': sorted(authors)} if authors else {})}}
                elif launch_context is not None:
                    policy['launch_context'] = launch_context
                resume_policy = {**policy, **({'execution_decision': {'manager': assignment}} if assignment else {})}
                if manager_state is not None or manifest.get('expert_state'):
                    transition_manager_phase(manifest, ManagerPhase.DISPATCH_PENDING)
                    manifest['dispatch_assignment'] = (assignment or {}).get('evidence')
                    manifest.pop('live_manager_decision', None)
                    _write_manifest(evidence_dir, manifest)
                from ._goal_intervention import live_scope
                try:
                    with live_scope(live_decision if (manager_state or {}).get('live_coordination') == 1 else None,
                                    capture=capture_live_events, undelivered=retain_live_decision,
                                    claude=(manager_state or {}).get('claude_live_events') == 1,
                                    observe_source=progress_snapshot,
                                    input_root=(manifest.get('intervention') or {}).get('root')):
                        if worker_recovery and not manager_repeat:
                            result = dispatch.resume_order(coding_session, tree, tag, manager_answer,
                                recovery_file=recovery_file, **resume_policy, **(coding_compute or {}))
                        elif handover is not None:
                            message = (continuation["answer"] if continuation is not None else
                                       amendment_prompt(order, amendment, execution_decision, project=project))
                            result = goal_continuation.dispatch_handoff(owner, order, handover,
                                plan_prompt(message, execution_decision), execution_decision, policy, coding_compute)
                        elif manager_repeat:
                            result = dispatch.resume_order(coding_session, tree, tag,
                                plan_prompt("Continue the same task from the retained worker result.", execution_decision),
                                **resume_policy, **(coding_compute or {}))
                        elif continuation is not None and coding_session:
                            # Dispatch deduplicates resume text. Bind the answer to its
                            # predecessor so identical replies to different questions are
                            # distinct turns, while retrying the same reply stays stable.
                            message = ("Foundry answer to coding checkpoint "
                                       + continuation["checkpoint"]["sha256"] + "\n\n"
                                       + continuation["answer"])
                            if "team_override" in continuation:
                                # The dispatcher freezes compute against resume text. Bind
                                # an explicit update even for older runs without a plan.
                                message += "\n\nExplicit team configuration for this continuation:\n" + _json_bytes(
                                    continuation["team_override"]).decode("utf-8")
                            result = dispatch.resume_order(coding_session, tree, tag,
                                                           plan_prompt(message, execution_decision),
                                                           **resume_policy, **(coding_compute or {}))
                        elif amendment is None:
                            dispatch_decision = {**(execution_decision or {}),
                                **({'disposable_scratch': manifest['disposable_scratch']}
                                   if manifest.get('disposable_scratch') else {})}
                            result = dispatch.dispatch_order(order, predispatch_receipt=receipt_path,
                                                             goal_run_id=run_id,
                                                             **({"execution_decision": dispatch_decision} if dispatch_decision else {}),
                                                             **policy, **(coding_compute or {}))
                        else:
                            result = dispatch.resume_order(coding_session, tree, tag,
                                                           amendment_prompt(order, amendment, execution_decision,
                                                               recovery.data['predecessor']['intent_id'] if recovery_file else None, project=project),
                                                           **({'recovery_file': recovery_file} if recovery_file else {}),
                                                           **resume_policy, **(coding_compute or {}))
                except AdmissionRefused as exc:
                    if manager_state is None:
                        raise
                    from ._goal_intervention import retain_events, carry_events, refusal_signature
                    event = exc.feedback
                    import hashlib
                    event['assignment_sha256'] = hashlib.sha256(
                        execution_decision['manager']['instruction'].encode('utf-8')).hexdigest()
                    history = manifest.setdefault('refused_assignments', [])
                    event['refusal_signature'] = refusal_signature(event, tree)
                    repeated = any(
                        row['refusal_signature'] == event['refusal_signature']
                        if row.get('refusal_signature') and event['refusal_signature'] else
                        row['assignment_sha256'] == event['assignment_sha256'] for row in history)
                    history.append(event)
                    retain_events(manifest, [event])
                    manager_packet = carry_events(manifest, {**manager_packet, 'stage': 'worker_returned',
                        'admission_refused': event, 'worker_started': False})
                    manifest['manager_packet'] = manager_packet
                    transition_manager_phase(manifest, ManagerPhase.FEEDBACK_PENDING)
                    if repeated:
                        question = ('Manager repeated an identical refused assignment or the same objection without new evidence. Commander ruling required. '
                                    + event['judgement'])
                        transition_manager_phase(manifest, ManagerPhase.AWAITING_INPUT)
                        manifest['assignment_refusal_question'] = {'question': question,
                            'source': 'repeated_admission_refusal', 'receipt': event['receipt']}
                        _write_manifest(evidence_dir, manifest)
                        raise GoalBlocked(question, 'awaiting_input')
                    _write_manifest(evidence_dir, manifest)
                    continue
                rc, log, output = result
                if rc:
                    manifest.pop('undelivered_live_decision', None)
                executions = getattr(result, 'capacity_executions', [result])
                coding_turns.extend(goal_usage.capture(row[1], tag) for row in executions)
                coding = {'managed_turns': coding_turns} if manager_state is not None or len(coding_turns) > 1 else coding_turns[-1]
                coding_session = _session_from_log(log) if handover else coding_session or _session_from_log(log)
                # The checkpoint now owns the replacement session. Retain the
                # transfer packet as history, not as another dispatch request.
                handover = None
                execution_options.pop('handover', None)
                turn_evidence = [fact for row in executions for fact in
                    (_fact(row[1]), _fact(row[2]), _fact(Path(row[1]).with_suffix('.cleanup.json')))]
                coding_evidence.extend(turn_evidence)
                messages = Path(log).with_suffix('.messages.jsonl')
                if messages.is_file():
                    turn_evidence.append(_fact(messages))
                    coding_evidence.append(turn_evidence[-1])
                terminal_path = Path(log).with_suffix(".terminal.json")
                terminal = json.loads(terminal_path.read_bytes()) if terminal_path.exists() else {}
                # A returned dispatch is a continuation point, not acceptance. The
                # dispatcher still owns session identity, admission and execution.
                checkpoint_options = {
                    **execution_options,
                    "execution_decision": execution_decision,
                    **({"manager_state": manager_state} if manager_state is not None else {}),
                }
                if rc == 0:
                    checkpoint_options.pop('migrate_recovered_manager', None)
                checkpoint = CodingCheckpoint.create(
                    run_id=run_id,
                    order=manifest["order"],
                    worktree=str(tree),
                    base_commit=base,
                    coding_session=coding_session,
                    returncode=rc,
                    expiration_cause=stop_cause(terminal),
                    evidence=coding_evidence + ([_fact(terminal_path)] if terminal else []),
                    executable=str(executable),
                    options=checkpoint_options,
                    coding_usage=coding if manager_state is not None else None,
                ).to_dict()
                if manager_state is not None:
                    manager_packet = {"stage": "worker_returned", "coding_session": coding_session,
                        "worker_evidence": turn_evidence, "returncode": rc,
                        "observed_head": _git(tree, 'rev-parse', 'HEAD').decode().strip(), "run_id": run_id}
                    if manager_state.get('goal_completion') == 1:
                        manager_packet['order'] = manifest['order']
                    last_turn = coding_turns[-1]
                    if last_turn.get('execution_intent_id') and last_turn.get('attempt_id'):
                        manager_packet['execution'] = {'intent_id': last_turn['execution_intent_id'],
                                                       'attempt_id': last_turn['attempt_id']}
                    from ._goal_intervention import carry_events
                    manager_packet = carry_events(manifest, manager_packet)
                    if (compute_assignment or {}).get('profile_version', 0) >= 5:
                        from ._compute_selection import execution_evidence, escalation
                        observed = execution_evidence(coding)
                        models = sorted({f['model'] for f in observed['test_failures'] if f.get('model')})
                        manager_packet['execution_observation'] = observed
                        reserved = reserved_review_models(task_staffing, compute_assignment, reviewers, manager_state)
                        member_decisions = [decision for m in models
                            if m != (coding_compute or {}).get('model')
                            if (decision := escalation(m, observed, reserved_models=reserved)) is not None]
                        if member_decisions:
                            import hashlib
                            manager_packet['member_tier_decisions'] = [{**decision,
                                'decision_id': hashlib.sha256(json.dumps(decision, sort_keys=True).encode()).hexdigest()[:16],
                                'status': 'manager_answer_required'} for decision in member_decisions]
                    manifest['manager_packet'] = manager_packet
                    transition_manager_phase(manifest, ManagerPhase.FEEDBACK_PENDING)
                    execution_decision = apply_live_readiness(manifest, checkpoint) or execution_decision
                    if manager_answer is not None:
                        manager_packet['operator_answer'] = manager_answer
                owner._publish_coding_checkpoint(evidence_dir, manifest, checkpoint)
                if manager_state is not None and rc == 0:
                    guidance = (execution_decision or {}).get('manager') or {}
                    source = progress_snapshot()
                    previous = manifest.pop('worker_progress_observation', None)
                    try:
                        import hashlib
                        report = hashlib.sha256(Path(output).read_bytes()).hexdigest()
                    except OSError:
                        report = None
                    if guidance.get('action') == 'delegate' and source is not None and report is not None:
                        observation = {'assignment': {key: guidance.get(key) for key in
                            ('action', 'instruction', 'artifacts', 'operator_answer')},
                            'source': source, 'report_sha256': report}
                        manifest['worker_progress_observation'] = observation
                        if previous == observation:
                            repeated_work_question(
                                'The same worker assignment returned the same result with unchanged source. Commander ruling required.',
                                'repeated_worker_result')
                    _write(evidence_dir / 'manifest.json', manifest)
                if migrate_recovered_manager and rc == 0:
                    from ._foundry_goal_transitions import manager as transfer_manager
                    manifest = transfer_manager(owner, evidence_dir, manifest, provider=None,
                        migrate=True, answer=manager_answer, source_locked=True, worker_feedback=manager_packet)
                    manager_state = manifest['manager_state']
                    manager_packet = manifest['manager_packet']
                    migrate_recovered_manager = False
                    migrated_manager = True
                if rc:
                    if getattr(result, 'outcome', None) == 'provider_capacity_exhausted':
                        raise GoalBlocked('provider capacity retries exhausted; continue the same session '
                                          'after capacity returns', 'provider_capacity_exhausted')
                    if not checkpoint['expiration_cause']:
                        from ._recovery_reconciliation import completed_coding
                        from ._execution_intent import IntentConflict
                        try:
                            completed_coding(checkpoint)
                        except (OSError, ValueError, KeyError, TypeError, IntentConflict) as exc:
                            raise GoalBlocked('coding executor returned nonzero; completion evidence is unresolved: ' + str(exc)) from exc
                    raise GoalBlocked(*STOP_OUTCOMES.get(checkpoint["expiration_cause"],
                        ('coding execution failed; inspect the original error, then explicitly continue with operator instructions',
                         'coding_incomplete')))
                if manager_state is None:
                    phase = "candidate"
                    candidate = candidate_for_review()
                    break
                manager_repeat = True
        else:
            prior_coding = retained or continued_coding or {}
            coding = prior_coding.get('coding_usage') or goal_usage._unknown("coding not run: existing candidate review")
            coding_evidence = list(prior_coding.get('evidence', []))
            rc = prior_coding.get('returncode')
        if phase == 'artifacts':
            outcome = artifacts(owner, execution_decision['manager'], tree, rc, coding_session, coding_evidence)
            return outcome
        if window is None:
            phase = "candidate"
            if retained is not None and project is not None:
                # Retrying candidate closure creates its first review checkpoint.
                select_review_base(candidate)
                if integration_base:
                    _review_range(tree, review_base, candidate)
            observe_project_review(candidate)
        phase = "context"

        previous = window['previous_candidate']
        review_base = window['base_commit']
        if integration_base:
            print(f"Foundry review base: {review_base} (goal started at {base}; "
                  f"integration {integration_base['integration_commit']})", file=sys.stderr)
        changed_files = [item for item in _git(tree, "diff", "--name-only", "-z", review_base, candidate)
                         .decode("utf-8").split("\0") if item]
        context = {"original_order": project.prompt(order.read_text(encoding="utf-8-sig")) if project else order.read_text(encoding="utf-8-sig"),
                   "base_commit": review_base, "candidate_commit": candidate, **({"project_record": project_record} if project else adapter.review_facts(tree, review_base, candidate)),
                   "changed_files": changed_files, "coding_evidence": coding_evidence, "review_evidence_policy": 1}
        context['goal_completion'] = 1
        context['review_range'] = window
        if manifest.get('operator_rulings'):
            context['operator_rulings'] = manifest['operator_rulings']
        if integration_base:
            context['integration_base'] = integration_base
        if review_author_models:
            context['review_authorship'] = {'models': list(review_author_models), 'basis': 'operator-supplied design authors; not native model observation'}
        if project_review is not None:
            context["project_review"] = project_review
        if ((compute_assignment or {}).get("correction_policy") == "review-guided"
                or (manager_state or {}).get('expert') or manifest.get('expert_state')):
            context["correction_routing"] = True
        if execution_decision is not None:
            context["execution_decision"] = execution_decision

        from ._candidate_closure import verify as verify_closure
        closure = verify_closure(owner, adapter, tree, candidate, evidence_dir, dispatch._utf8_env())
        context['candidate_closure'] = closure
        manifest['candidate_closure'] = closure
        _write(evidence_dir / 'manifest.json', manifest)
        if closure['status'] not in ('passed', 'not_configured'):
            phase = 'candidate'
            raise GoalBlocked('fresh candidate closure failed; inspect its retained receipt',
                              'coding_incomplete', workspace={'candidate_closure': closure})

        if previous_review:
            # Historical continuation receipts may only retain findings and a
            # reference, without the candidate needed to calculate a delta.
            complete = {"prior_outcome", "prior_manifest", "candidate_commit", "base_commit", "reviews"} <= previous_review.keys()
            context["prior_review"] = _review_focus(previous_review) if complete else previous_review
            if previous and window['scope'] == 'full':
                context["review_delta"] = {"base_commit": previous, "candidate_commit": candidate,
                    "changed_files": [p for p in _git(tree, "diff", "--name-only", "-z", previous, candidate)
                                      .decode("utf-8").split("\0") if p],
                    "scope": "Focus for follow-up; acceptance covers the checkpoint base-to-candidate range."}

        if owner._referenced_fields(context):
            context['review_field_reads'] = True
            context['review_field_reader'] = 1

        implementation_evidence = None
        review_selection_gap = None
        model_independence = None
        if (compute_assignment or {}).get('profile_version', 0) >= 5:
            from ._compute_selection import execution_evidence
            from ._foundry_goal_transitions import select_reviewers
            implementation_evidence = execution_evidence(coding)
            if not implementation_evidence['review_exclusion_models'] and (coding_compute or {}).get('model'):
                implementation_evidence['review_exclusion_models'] = [coding_compute['model']]
                implementation_evidence['review_exclusion_basis'] = 'recorded coding assignment fallback; editing authorship unverified'
            implementation_evidence['review_exclusion_models'] = list(dict.fromkeys([
                *((previous_review or {}).get('review_exclusion_models') or []),
                *implementation_evidence.get('review_exclusion_models', implementation_evidence['implementation_models']),
                *(manifest.get('coordination_models', [])
                  if (compute_assignment or {}).get('profile_version', 0) < 6 else [])]))
            current_reviews = reviewers or [{'backend': backend, **(analyst_compute or {})}] * 2
            try:
                reviewers = select_reviewers(current_reviews,
                    implementation_evidence.get('review_exclusion_models', implementation_evidence['implementation_models']),
                    manifest, compute_assignment, resolve=resolve_executable)
            except ValueError as exc:
                reviewers = current_reviews
                review_selection_gap = str(exc)
            reviewers = [{**r, 'executable': r.get('executable') or str(executable)} for r in reviewers]
            model_independence = ('observed_coding_participants_excluded' if
                implementation_evidence['coding_participant_models'] else 'observed_editing_participants_excluded' if
                implementation_evidence['implementation_models'] else
                'recorded_coding_assignment_excluded' if implementation_evidence.get('review_exclusion_models') else 'unverified_missing_participant_evidence')
            manifest['reviewers'] = reviewers
            manifest['requested_compute']['reviews'] = reviewers
        checkpoint = ReviewCheckpoint.create(
            run_id=run_id,
            order=manifest["order"],
            task_deadline_at=task_deadline_at,
            worktree=str(tree),
            context=context,
            coding={"returncode": rc, "evidence": coding_evidence},
            coding_usage=coding,
            coding_session=coding_session,
            delivery_context=manifest["delivery_context"],
            analyst={"executable": str(executable), "backend": backend,
                     "role_compute": role_policy, **(analyst_compute or {})},
            implementation_evidence=implementation_evidence,
            review_selection_gap=review_selection_gap,
            model_independence=model_independence,
            reviewers=reviewers,
            compute_assignment=compute_assignment,
            native_team=native_team,
        ).to_dict()
        checkpoint_path = evidence_dir / "review-checkpoint.json"
        _write(checkpoint_path, checkpoint)
        manifest["review_checkpoint"] = _fact(checkpoint_path)
        _write(evidence_dir / "manifest.json", manifest)
        phase = "review"
        return _finish_review(checkpoint, evidence_dir)
    except GoalBlocked as exc:
        if not ((phase in {"coding", "candidate", "artifacts"} and exc.status == "coding_incomplete")
                or (phase == "coding" and exc.status in ("awaiting_input", "provider_capacity_exhausted"))):
            raise
        outcome = incomplete(exc, rc, coding_evidence, coding_session, manager_state, manifest)
        if project and phase == "candidate" and not (exc.workspace or {}).get('candidate_closure'):
            outcome.update(project_action="prepare_candidate", project_acceptance={"status": "not_evaluated"},
                next_action="Project owner completes its handoff and commit under project rules, then uses --foundry-review on that candidate; no new coding turn is required.")
            if rc == 0 and (exc.workspace or {}).get('status_porcelain', '').strip():
                outcome['status'] = 'project_handoff'
    except (Exception, SystemExit) as exc:
        from ._dispatch_package import DispatchNotStarted
        if getattr(exc, 'dispatch_package', None) and manifest.get('manager_phase') == 'dispatch_pending':
            manifest['pending_dispatch'] = _fact(exc.dispatch_package)
            _write(evidence_dir / 'manifest.json', manifest)
        elif ((manager_state is not None or manifest.get('expert_state')) and manifest.get('manager_phase') == ManagerPhase.DISPATCH_PENDING
                and isinstance(getattr(exc, 'dispatch_stop', None), DispatchNotStarted)):
            # The dispatcher owns proof that no worker turn started. Preserve
            # the same decision for an explicit retry after resolving its refusal.
            transition_manager_phase(manifest, ManagerPhase.DELEGATION_READY)
            _write_manifest(evidence_dir, manifest)
        raise
    finally:
        if phase != "review":
            _record_usage(evidence_dir, coding, native, outcome, native_team=native_team,
                          context=manifest["delivery_context"])
            if phase == "artifacts" and outcome is not None:
                owner._publish_outcome(evidence_dir, outcome)
    _write(evidence_dir / "outcome.json", outcome)
    return outcome
