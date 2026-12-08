"""Explicit Goal & Manager coordination state machine and legal phase transitions.

Consolidates all `manager_phase` and `outcome.status` enumerations, phase groupings,
and transition rules that were previously scattered as inline string/set literals.
"""
from __future__ import annotations

from collections.abc import MutableMapping
from enum import StrEnum
from typing import Any


class ManagerPhase(StrEnum):
    """Durable coordination phase persisted in `<goal>/manifest.json` (`manager_phase`)."""

    ASSIGNMENT_PENDING = "assignment_pending"
    EXPERT_PENDING = "expert_pending"
    DELEGATION_READY = "delegation_ready"
    DISPATCH_PENDING = "dispatch_pending"
    FEEDBACK_PENDING = "feedback_pending"
    REVIEW_PENDING = "review_pending"
    ARTIFACTS_PENDING = "artifacts_pending"
    AWAITING_INPUT = "awaiting_input"


class GoalStatus(StrEnum):
    """Terminal or paused goal outcome statuses persisted in `<goal>/outcome.json`."""

    CANDIDATE_VERIFIED = "candidate_verified"
    REVIEW_BLOCKED = "review_blocked"
    REVIEW_RECORDED = "review_recorded"
    ARTIFACTS_DELIVERED = "artifacts_delivered"
    CODING_INCOMPLETE = "coding_incomplete"
    AWAITING_INPUT = "awaiting_input"
    PROVIDER_CAPACITY_EXHAUSTED = "provider_capacity_exhausted"
    ADMISSION_BLOCKED = "admission_blocked"
    PROJECT_HANDOFF = "project_handoff"
    EXECUTION_UNKNOWN = "execution_unknown"
    EXECUTION_STOPPED = "execution_stopped"


VALID_MANAGER_PHASES: frozenset[str] = frozenset(phase.value for phase in ManagerPhase)

# Phases where no worker turn is in-flight (`dispatch_pending` requires dispatch reconciliation first).
RESUMABLE_MANAGER_PHASES: frozenset[str] = VALID_MANAGER_PHASES - {ManagerPhase.DISPATCH_PENDING.value}

# Phases where the manager coordinator is about to take or hand off an assignment/feedback turn.
COORDINATOR_TURN_PHASES: frozenset[str] = frozenset(
    {
        ManagerPhase.ASSIGNMENT_PENDING.value,
        ManagerPhase.FEEDBACK_PENDING.value,
        ManagerPhase.DELEGATION_READY.value,
    }
)

# Phases owned by unmanaged pre-dispatch expert consultation.
UNMANAGED_EXPERT_PHASES: frozenset[str] = frozenset(
    {
        ManagerPhase.EXPERT_PENDING.value,
        ManagerPhase.DELEGATION_READY.value,
    }
)

# Terminal success statuses eligible for disposable scratch reclamation.
SCRATCH_RECLAIMABLE_STATUSES: frozenset[str] = frozenset(
    {
        GoalStatus.CANDIDATE_VERIFIED.value,
        GoalStatus.ARTIFACTS_DELIVERED.value,
    }
)

# Live manager action -> settled post-worker phase mapping (`apply_live_readiness`).
LIVE_SETTLEMENT_ACTION_PHASES: dict[str, str] = {
    "await_input": ManagerPhase.AWAITING_INPUT.value,
    "review": ManagerPhase.REVIEW_PENDING.value,
    "deliver_artifacts": ManagerPhase.ARTIFACTS_PENDING.value,
}

# Normal manager turn action -> next manager phase mapping.
MANAGER_ACTION_TO_PHASE: dict[str, str] = {
    "review": ManagerPhase.REVIEW_PENDING.value,
    "deliver_artifacts": ManagerPhase.ARTIFACTS_PENDING.value,
    "await_input": ManagerPhase.AWAITING_INPUT.value,
    "delegate": ManagerPhase.DELEGATION_READY.value,
}

_ALL_TARGETS = VALID_MANAGER_PHASES

# Explicit state transition graph: `current_phase (or None) -> allowed_next_phases`.
ALLOWED_MANAGER_TRANSITIONS: dict[str | None, frozenset[str]] = {
    None: frozenset(
        {
            ManagerPhase.ASSIGNMENT_PENDING.value,
            ManagerPhase.EXPERT_PENDING.value,
            ManagerPhase.DELEGATION_READY.value,
            ManagerPhase.FEEDBACK_PENDING.value,
            ManagerPhase.DISPATCH_PENDING.value,
            ManagerPhase.AWAITING_INPUT.value,
        }
    ),
    ManagerPhase.ASSIGNMENT_PENDING.value: frozenset(
        {
            ManagerPhase.ASSIGNMENT_PENDING.value,
            ManagerPhase.DELEGATION_READY.value,
            ManagerPhase.DISPATCH_PENDING.value,
            ManagerPhase.FEEDBACK_PENDING.value,
            ManagerPhase.REVIEW_PENDING.value,
            ManagerPhase.ARTIFACTS_PENDING.value,
            ManagerPhase.AWAITING_INPUT.value,
        }
    ),
    ManagerPhase.EXPERT_PENDING.value: frozenset(
        {
            ManagerPhase.EXPERT_PENDING.value,
            ManagerPhase.DELEGATION_READY.value,
            ManagerPhase.AWAITING_INPUT.value,
        }
    ),
    ManagerPhase.DELEGATION_READY.value: frozenset(
        {
            ManagerPhase.ASSIGNMENT_PENDING.value,
            ManagerPhase.EXPERT_PENDING.value,
            ManagerPhase.DELEGATION_READY.value,
            ManagerPhase.DISPATCH_PENDING.value,
            ManagerPhase.FEEDBACK_PENDING.value,
            ManagerPhase.REVIEW_PENDING.value,
            ManagerPhase.ARTIFACTS_PENDING.value,
            ManagerPhase.AWAITING_INPUT.value,
        }
    ),
    ManagerPhase.DISPATCH_PENDING.value: frozenset(
        {
            ManagerPhase.DISPATCH_PENDING.value,
            ManagerPhase.DELEGATION_READY.value,
            ManagerPhase.FEEDBACK_PENDING.value,
            ManagerPhase.REVIEW_PENDING.value,
            ManagerPhase.ARTIFACTS_PENDING.value,
            ManagerPhase.AWAITING_INPUT.value,
        }
    ),
    ManagerPhase.FEEDBACK_PENDING.value: frozenset(
        {
            ManagerPhase.ASSIGNMENT_PENDING.value,
            ManagerPhase.DELEGATION_READY.value,
            ManagerPhase.DISPATCH_PENDING.value,
            ManagerPhase.FEEDBACK_PENDING.value,
            ManagerPhase.REVIEW_PENDING.value,
            ManagerPhase.ARTIFACTS_PENDING.value,
            ManagerPhase.AWAITING_INPUT.value,
        }
    ),
    ManagerPhase.REVIEW_PENDING.value: frozenset(
        {
            ManagerPhase.REVIEW_PENDING.value,
            ManagerPhase.FEEDBACK_PENDING.value,
            ManagerPhase.DELEGATION_READY.value,
            ManagerPhase.ARTIFACTS_PENDING.value,
            ManagerPhase.AWAITING_INPUT.value,
        }
    ),
    ManagerPhase.ARTIFACTS_PENDING.value: frozenset(
        {
            ManagerPhase.ARTIFACTS_PENDING.value,
            ManagerPhase.FEEDBACK_PENDING.value,
            ManagerPhase.DELEGATION_READY.value,
            ManagerPhase.REVIEW_PENDING.value,
            ManagerPhase.AWAITING_INPUT.value,
        }
    ),
    ManagerPhase.AWAITING_INPUT.value: _ALL_TARGETS - {ManagerPhase.EXPERT_PENDING.value},
}


def phase_for_manager_action(action: str, *, late_update: bool = False) -> str:
    """Resolve the next `manager_phase` after a manager turn decision."""
    if late_update:
        return ManagerPhase.FEEDBACK_PENDING.value
    return MANAGER_ACTION_TO_PHASE.get(action, ManagerPhase.DELEGATION_READY.value)


def validate_manager_transition(current: str | None, target: str) -> str:
    """Validate that `current -> target` is a legal transition in the manager state machine."""
    target_val = str(target)
    if target_val not in VALID_MANAGER_PHASES:
        raise ValueError(f"unknown manager_phase: {target!r}")
    if current is not None and current not in VALID_MANAGER_PHASES:
        raise ValueError(f"manifest holds invalid current manager_phase: {current!r}")
    allowed = ALLOWED_MANAGER_TRANSITIONS.get(current, frozenset())
    if target_val not in allowed:
        raise ValueError(f"illegal manager_phase transition: {current!r} -> {target_val!r}")
    return target_val


def transition_manager_phase(manifest: MutableMapping[str, Any], target: str | ManagerPhase) -> str:
    """Validate and apply a `manager_phase` transition in-place on `manifest`."""
    resolved = validate_manager_transition(manifest.get("manager_phase"), str(target))
    manifest["manager_phase"] = resolved
    return resolved
