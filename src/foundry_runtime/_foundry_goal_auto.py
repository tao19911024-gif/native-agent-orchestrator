"""Automatic correction controller for a Foundry goal's recorded rounds.

The goal runner owns one native round; this controller sequences those rounds.
The owner parameter supplies the runner's persistence and dispatch seams.
"""
from __future__ import annotations
from ._compute_selection import backend_for_launcher

import json
import re
import subprocess
import uuid
from pathlib import Path

from ._foundry_response_contract import _BLOCKING_SEVERITIES
from . import _foundry_goal_usage as goal_usage


def active_round(root, manifest, *, consumed=False):
    """Resolve the existing round hierarchy, including explicit upgraded rounds."""
    root = Path(root).resolve()
    while manifest.get('active_round'):
        child = Path(manifest['active_round']).resolve(strict=True)
        if child.parent != root:
            raise ValueError('active round must be a direct child of its goal: ' + str(child))
        root, manifest = child, json.loads((child/'manifest.json').read_bytes())
    if consumed:
        from . import foundry_goal as owner
        from ._foundry_goal_continuation import consumed_continuation
        root, manifest = consumed_continuation(owner, root, manifest)
    return root, manifest


def outcome_path(root, manifest):
    """The round pointer selects new outcomes; legacy root outcomes stay intact."""
    root = Path(root)
    return (Path(manifest['active_round']) if manifest.get('runtime_upgrades') else root)/'outcome.json'


def block_identity(owner, outcome, worktree):
    findings = {owner._json_bytes(f).decode("utf-8") for r in [*outcome["reviews"], {"findings": outcome.get("host_findings", [])}]
                for f in r["findings"] if f["severity"] in _BLOCKING_SEVERITIES}
    candidate = outcome['candidate_commit']
    try:
        tree = owner._git(worktree, 'rev-parse', candidate + '^{tree}').decode().strip()
        if re.fullmatch(r'[0-9a-f]{40,64}', tree):
            candidate = tree
    except (OSError, ValueError, RuntimeError, subprocess.SubprocessError):
        pass  # Historical/unavailable trees retain the recorded commit identity.
    measured = sorted({failure['test_id'] for failure in
        (outcome.get('implementation_evidence') or {}).get('active_test_failures', []) if failure.get('test_id')})
    closure = outcome.get('candidate_closure') or {}
    observed = {key: closure.get(key) for key in ('status', 'returncode')}
    observed.update({key: (closure.get(key) or {}).get('sha256') for key in ('stdout', 'stderr')})
    evidence = owner._json_bytes({'tests': measured, 'closure': observed}).decode('utf-8')
    return candidate, tuple(sorted(findings)), evidence



def correction_options(options, correction):
    options = dict(options)
    assignment = options.get("compute_assignment") or {}
    decisions = options.get('execution_decision') or {}
    is_agy = backend_for_launcher(options.get("coding_launcher")) == "agy"
    if is_agy:
        decision = decisions.get('tier_escalation')
        if decision:
            pair = {'model': decision['model'], 'effort': decision.get('effort')}
            if options.get('role_compute'):
                policy = options['role_compute']
                options['role_compute'] = {**policy, 'roles': {**policy['roles'],
                    'coding': {**policy['roles']['coding'], **pair}}}
                return options
            return {**options, 'coding_model': pair['model'], 'coding_effort': pair['effort']}
        current_coding = (
            ((options.get('role_compute') or {}).get('roles') or {}).get('coding', {}).get('model')
            or options.get('coding_model')
        )
        explicit_auto = (
            ((options.get('task_staffing') or {}).get('sources') or {}).get('correction') == 'explicit'
            or (
                options.get('task_staffing') is None
                and isinstance(correction, dict)
                and bool(correction.get('model'))
                and correction.get('model') != current_coding
            )
        )
        if not explicit_auto:
            options['execution_decision'] = {
                **decisions,
                'correction': {
                    'model_action': 'retain',
                    'reason': 'Retain current AGY coding tier; no reviewer-diagnosed tier escalation triggered.',
                },
            }
            return options
    decision = decisions.get('tier_escalation') or decisions.get('tier_reset')
    if assignment.get('profile_version', 0) >= 5 and decision:
        pair = {'model': decision['model'], 'effort': decision['effort']}
        if options.get('role_compute'):
            policy = options['role_compute']
            options['role_compute'] = {**policy, 'roles': {**policy['roles'],
                'coding': {**policy['roles']['coding'], **pair}}}
            return options
        return {**options, 'coding_model': pair['model'], 'coding_effort': pair['effort']}
    choice, reason, guidance = "expert", "Explicit or legacy correction model assignment.", []
    if assignment.get("correction_policy") == "fixed":
        reason = "The frozen task route selects its correction model."
    elif assignment.get("correction_policy") == "review-guided":
        prior = json.loads(Path(options["amend_from"]).read_bytes())
        guidance = [r.get("correction_guidance") for r in prior.get("reviews", []) if r.get("findings")]
        # No text classification: the independent reviewers already examined the
        # defect. Historical outcomes without advice retain their old routing.
        if guidance and all(isinstance(g, dict) and g.get("model") == "retain" for g in guidance):
            choice, reason = "retain", "Independent reviewers recommend the existing worker for the remaining work."
        elif not guidance and prior.get("host_findings"):
            choice, reason = "retain", "Only host-recorded mechanical findings; the existing worker applies them."
        else:
            reason = "Expert requested by a reviewer, or historical correction advice unavailable."
    if (assignment.get('correction_policy') == 'review-guided'
            and ((options.get('manager_state') or {}).get('expert')
                 or (options.get('native_team') or {}).get('expert_consultation'))
            and any(isinstance(g, dict) and g.get('model') == 'expert' for g in guidance)):
        choice, reason = 'retain', 'Recorded expert consultation precedes correction by the original worker.'
    decision = {"model_action": choice, "reason": reason, "review_guidance": guidance}
    if assignment.get('correction_policy') == 'fixed':
        current = (options.get('role_compute') or {}).get('roles', {}).get('coding') or {}
        if (current.get('model') or options.get('coding_model')) == correction['model']:
            decision['model_action'] = 'retain'
    options["execution_decision"] = {**(options.get("execution_decision") or {}), "correction": decision}
    if choice == "retain":
        return options
    if options.get("compute_assignment") is not None:
        options["compute_assignment"] = {**options["compute_assignment"], "coding_role": "correction"}
    if options.get("role_compute") is not None:
        policy = options["role_compute"]
        options["role_compute"] = {**policy, "roles": {**policy["roles"],
            "coding": {"backend": backend_for_launcher(options.get("coding_launcher")),
                       "effort": correction.get("effort"), **correction}}}
    else:
        options.update(coding_model=correction["model"], coding_effort=correction.get("effort"))
    return options


def run(owner, order, evidence_dir, executable, correction, options):
    """Sequence the existing rounds; dispatch still owns every native continuation."""
    with owner._run_lock(evidence_dir):
        return run_owned(owner, order, evidence_dir, executable, correction, options)


def round_record(owner, folder):
    record = {"outcome": owner._fact(folder / "outcome.json")}
    if (folder / "usage.json").exists():
        record["usage"] = owner._fact(folder / "usage.json")
    return record


def finish(owner, root, manifest, result):
    """Publish the same terminal view after normal execution or review recovery."""
    esc_by_round = {}
    for esc in manifest.get("tier_escalations", []):
        if isinstance(esc, dict) and isinstance(esc.get("after_round"), int):
            esc_by_round[esc["after_round"]] = {k: v for k, v in esc.items() if k != "after_round"}
    tier_decisions = []
    for idx, round_ref in enumerate(manifest["rounds"]):
        entry = {"round": idx}
        if "usage" in round_ref:
            try:
                round_usage = json.loads(goal_usage._reference(round_ref["usage"]))
                if isinstance(round_usage.get("tier_observation"), dict):
                    entry.update(round_usage["tier_observation"])
            except Exception:
                pass
        if idx in esc_by_round:
            entry["escalation_after_round"] = esc_by_round[idx]
        if len(entry) > 1:
            tier_decisions.append(entry)
    usage = {"schema_version": 1, "mode": "auto-amend", "rounds": manifest["rounds"],
             **({"tier_decisions": tier_decisions} if tier_decisions else {}),
             **({"tier_escalations": list(manifest["tier_escalations"])} if manifest.get("tier_escalations") else {}),
             "usage_scope": "per-round references, not a cumulative or full-account total"}
    owner._write(root / "usage.json", usage)
    result = {**result, "rounds": manifest["rounds"], "task_usage": owner._fact(root / "usage.json")}
    if manifest.get('review_tier_decisions'):
        decisions = list(manifest['review_tier_decisions'])
        for row in result.get('review_tier_decisions', []):
            # Keep distinct parent rounds; omit only their un-enriched child copy.
            if not any(all(saved.get(key) == value for key, value in row.items()) for saved in decisions):
                decisions.append(row)
        result['review_tier_decisions'] = decisions
    try:
        report = {"delivery": goal_usage.delivery(result, manifest.get("delivery_context")),
                  "usage_reference": result["task_usage"], "actual_account_charge": "unknown"}
        rows = goal_usage.round_reports(manifest["rounds"])
        report["round_reports"] = rows
        modes = [row.get("delivery", {}).get("context", {}).get("mode") for row in rows]
        report["round_count"] = len(rows)
        report["correction_round_count"] = modes.count("amendment") if all(modes) else None
        result["delivery_report"] = report
    except Exception as exc:
        result["delivery_report"] = goal_usage._unknown(exc)
    owner._write(root / "outcome.json", result)
    manifest["state"] = "completed"
    manifest.pop("error", None)
    return result


def run_owned(owner, order, evidence_dir, executable, correction, options):
    root = Path(evidence_dir).resolve()
    root.mkdir(parents=True, exist_ok=False)
    rounds, seen = [], set()
    block_window = []
    if options.get("amend_from"):
        predecessor = Path(options["amend_from"])
        prior_result = json.loads(predecessor.read_bytes())
        if options.get("task_staffing") and prior_result.get("status") == "review_blocked":
            block_window.append({"round": "predecessor", "outcome": owner._fact(predecessor),
                "result": prior_result})
        options = correction_options(options, correction)
    from ._runtime_provenance import observe
    context = (options.get("project_record") or {}).get("context")
    manifest = {"schema_version": 1, "mode": "auto-amend", "order": owner._fact(order),
                "run_id": uuid.uuid4().hex,
                "runtime_provenance": observe(project_context=context),
                "correction_compute": correction, "rounds": rounds, "state": "running",
                "review_scope": options.get('review_scope', 'delta')}
    if options.get('time_budget') is not None:
        manifest['time_budget'] = options['time_budget']
    upgrade_goal = ((options.get('continuation') or {}).get('runtime_upgrade') or {}).get('goal')
    if upgrade_goal:
        manifest['follow_up_goal'] = upgrade_goal
    if options.get("project_record") is not None:
        manifest["project_record"] = options["project_record"]
    manifest["delivery_context"] = goal_usage.delivery_context("auto-amend", order=manifest["order"])
    if options.get("compute_assignment") is not None:
        manifest["compute_assignment"] = options["compute_assignment"]
    if options.get("native_team") is not None:
        manifest["native_team"] = options["native_team"]
    if options.get("execution_decision") is not None:
        manifest["execution_decision"] = options["execution_decision"]
    if options.get("task_staffing") is not None:
        manifest["task_staffing"] = options["task_staffing"]
    from ._followup import origin, announce
    manifest['originating_session'] = origin()
    owner._write(root / 'manifest.json', manifest)
    announce(root, manifest)
    options = {**options, 'follow_up_goal': upgrade_goal or str(root)}
    result = None
    try:
        while True:
            folder = root / ("round-" + str(len(rounds)))
            manifest["active_round"] = str(folder)
            manifest['round_start'] = {'executable': str(executable),
                'options': json.loads(json.dumps(options, default=str))}
            owner._write(root / "manifest.json", manifest)
            result = owner._run(order, folder, executable, **options)
            options.pop('continuation', None)
            options = {k: v for k, v in options.items() if k != 'recovery_file'}
            child_manifest = json.loads((folder / "manifest.json").read_bytes()) if (folder / "manifest.json").exists() else {}
            if child_manifest.get('manager_state') is not None:
                options['manager_state'] = child_manifest['manager_state']
                # The completed round may have made a measured quota transfer.
                # Its retained manager now owns continuation, not the initial default.
                options.pop('manager_profile', None)
            if child_manifest.get("reviewers") is not None:
                from ._foundry_goal_transitions import effective_reviewers
                options = {**options, "reviewers": effective_reviewers(child_manifest)}
            if child_manifest.get('review_tier_decisions'):
                manifest.setdefault('review_tier_decisions', []).extend(
                    {'after_round': len(rounds), **decision} for decision in child_manifest['review_tier_decisions'])
            manifest.update({k: child_manifest[k] for k in ("worktree", "base_commit", "tag") if k in child_manifest})
            rounds.append(round_record(owner, folder))
            if result["status"] != "review_blocked":
                break
            block_window = (block_window + [{"round": len(rounds)-1,
                "outcome": rounds[-1]["outcome"], "result": result}])[-2:]
            promoted = False
            is_agy = backend_for_launcher(options.get('coding_launcher')) == 'agy'
            if is_agy:
                from ._compute_selection import agy_effort_for_model, agy_reviewer_escalation, agy_tier_state
                from ._foundry_goal_transitions import reserved_review_models
                agy_policy = (child_manifest.get('task_staffing') or options.get('task_staffing') or {}).get('agy_tier_policy')
                current = (
                    (child_manifest.get('requested_compute', {}).get('coding') or {}).get('model')
                    or options.get('coding_model')
                    or (options.get('role_compute') or {}).get('roles', {}).get('coding', {}).get('model')
                )
                previous_reviews = block_window[0]['result'].get('reviews', ()) if len(block_window) == 2 else ()
                decision = agy_reviewer_escalation(
                    current,
                    result.get('reviews', ()),
                    agy_policy,
                    prior_reviews=previous_reviews,
                    reserved_models=reserved_review_models(
                        options.get('task_staffing'), options.get('compute_assignment'),
                        options.get('reviewers'), options.get('manager_state'),
                    ),
                )
                if decision:
                    baseline = {
                        'model': current,
                        'effort': (
                            (child_manifest.get('requested_compute', {}).get('coding') or {}).get('effort')
                            or options.get('coding_effort')
                            or agy_effort_for_model(current)
                        ),
                    }
                    options['execution_decision'] = agy_tier_state(options.get('execution_decision'), baseline, decision)
                    previous_decisions = manifest.setdefault('tier_escalations', [])
                    fresh_consultation = not any(
                        d['action'] == decision['action'] and d['from_model'] == decision['from_model']
                        and d['signals'] == decision['signals'] for d in previous_decisions
                    )
                    manifest.setdefault('tier_escalations', []).append({'after_round': len(rounds) - 1, **decision})
                    promoted = True if decision['action'] == 'escalate' else fresh_consultation
                elif (options.get('execution_decision') or {}).get('tier_escalation'):
                    options['execution_decision'] = agy_tier_state(options['execution_decision'], {}, None)
            elif (options.get('compute_assignment') or {}).get('profile_version', 0) >= 5:
                from ._compute_selection import escalation, tier_state
                from ._foundry_goal_transitions import reserved_review_models
                current = (child_manifest.get('requested_compute', {}).get('coding') or {}).get('model') or options.get('coding_model') or (options.get('role_compute') or {}).get('roles', {}).get('coding', {}).get('model')
                findings = [f for r in result['reviews'] for f in r['findings']]
                previous = [f for r in block_window[0]['result']['reviews'] for f in r['findings']] if len(block_window) == 2 else []
                # The manager compares recurring findings in the retained candidate history for native team delegates.
                manager_assesses_recurrence = (options.get('manager_state') or {}).get('review_convergence') == 2
                decision = escalation(current, result.get('implementation_evidence', {}),
                                      prior_findings=() if manager_assesses_recurrence else previous,
                                      findings=findings, reserved_models=reserved_review_models(
                                          options.get('task_staffing'), options.get('compute_assignment'),
                                          options.get('reviewers'), options.get('manager_state')))
                if decision:
                    baseline = {'model': current,
                        'effort': (child_manifest.get('requested_compute', {}).get('coding') or {}).get('effort') or options.get('coding_effort') or 'high'}
                    options['execution_decision'] = tier_state(options.get('execution_decision'), baseline, decision)
                    previous_decisions = manifest.setdefault('tier_escalations', [])
                    fresh_consultation = not any(d['action'] == decision['action'] and d['from_model'] == decision['from_model']
                        and d['signals'] == decision['signals'] for d in previous_decisions)
                    manifest.setdefault('tier_escalations', []).append({'after_round': len(rounds)-1, **decision})
                    if decision['action'] == 'escalate':
                        promoted = True
                    else:
                        # One expert-assisted attempt before the existing unchanged
                        # candidate loop rule applies again; no new retry scheduler.
                        promoted = fresh_consultation
                elif (options.get('execution_decision') or {}).get('tier_escalation'):
                    saved = tier_state(options['execution_decision'], {}, None,
                        evidence=result.get('implementation_evidence', {}), findings=findings)
                    options['execution_decision'] = saved
                    if saved.get('tier_reset'):
                        manifest.setdefault('tier_escalations', []).append({'after_round': len(rounds)-1, **saved['tier_reset']})
                review_source = (options.get('task_staffing') or {}).get('review_source_detail') or {}
                if (options.get('compute_assignment') or {}).get('profile_version', 0) >= 6 and review_source.get('model') in ('kind', 'project', 'provider-default'):
                    states = dict((options.get('execution_decision') or {}).get('review_tiers') or {})
                    reviewers = [dict(row) for row in options.get('reviewers', [])]
                    for index, reviewer in enumerate(reviewers):
                        if reviewer['backend'] != 'codex':
                            continue
                        name = 'review-' + str(index)
                        evidence = (result.get('review_execution_evidence') or {}).get(name) or {}
                        current_failures = evidence.get('test_failures', [])
                        prior_evidence = ((block_window[0]['result'].get('review_execution_evidence') or {}).get(name) or {}
                                          if len(block_window) == 2 else {})
                        active = {row.get('test_id') for row in current_failures}
                        evidence = {**evidence, 'active_test_failures': [
                            *[row for row in prior_evidence.get('test_failures', []) if row.get('test_id') in active],
                            *current_failures]}
                        decision = escalation(reviewer['model'], evidence,
                                              prior_findings=previous, findings=findings)
                        saved = tier_state(states.get(name), reviewer, decision,
                                           evidence=evidence, findings=findings)
                        change = decision if decision and decision['action'] == 'escalate' else saved.get('tier_reset')
                        if change and change['model'] != reviewer['model']:
                            reviewer.update(model=change['model'], effort=change['effort'])
                            promoted = True
                            manifest.setdefault('review_tier_decisions', []).append({
                                'after_round': len(rounds)-1, 'slot': name, **change})
                        states[name] = saved
                    options['reviewers'] = reviewers
                    options['execution_decision'] = {**(options.get('execution_decision') or {}), 'review_tiers': states}
            identity = block_identity(owner, result, manifest['worktree'])
            if options.get("amend_from"):
                prior = json.loads(Path(options["amend_from"]).read_bytes())
                if prior["status"] == "review_blocked":
                    seen.add(block_identity(owner, prior, manifest['worktree']))
            if identity in seen and not promoted:
                result = {**result, "auto_amend_stop": "unchanged candidate and blocking findings repeated"}
                break
            seen.add(identity)
            session = result.get("coding_session") or options.get("coding_session")
            if not session:
                result = {**result, "auto_amend_stop": "coding session unavailable; continue explicitly with its session ID"}
                break
            options = {**options, "amend_from": folder / "outcome.json", "coding_session": session,
                       "predispatch_receipt": None}
            # A recorded explicit handoff starts one session. Amendments resume it.
            options.pop("handover", None)
            options = correction_options(options, correction)
        return finish(owner, root, manifest, result)
    except BaseException as exc:
        manifest.update(state="interrupted", error=str(exc))
        raise
    finally:
        owner._write(root / "manifest.json", manifest)
