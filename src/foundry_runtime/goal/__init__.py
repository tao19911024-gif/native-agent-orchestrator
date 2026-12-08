"""Layer 4 — Goal Lifecycle Orchestration, Contracts, and Explicit State Machine.

Coordinates coding worker turns, manager delegation, independent review panels,
amendment loops, and crash-safe recovery on top of `custody`, `staffing`, and
`transports`.
"""
from __future__ import annotations

from typing import Any

from .._execution_stop import cancel_goal
from .contracts import (
    CodingCheckpoint,
    FileFact,
    GoalManifest,
    GoalOutcome,
    GoalRunConfig,
    ManagerCapabilities,
    ManagerStateConfig,
    ReviewCheckpoint,
)
from .primitives import (
    GoalBlocked,
    InvalidFieldRead,
    InvalidReview,
    InvalidReviewAcknowledgement,
)
from .state_machine import (
    ALLOWED_MANAGER_TRANSITIONS,
    COORDINATOR_TURN_PHASES,
    LIVE_SETTLEMENT_ACTION_PHASES,
    MANAGER_ACTION_TO_PHASE,
    RESUMABLE_MANAGER_PHASES,
    SCRATCH_RECLAIMABLE_STATUSES,
    UNMANAGED_EXPERT_PHASES,
    VALID_MANAGER_PHASES,
    GoalStatus,
    ManagerPhase,
    phase_for_manager_action,
    transition_manager_phase,
    validate_manager_transition,
)

_ORCHESTRATOR_EXPORTS = frozenset(
    {"prepare_goal", "recover_goal", "run_goal", "run_prepared", "run_review"}
)

__all__ = [
    "ALLOWED_MANAGER_TRANSITIONS",
    "COORDINATOR_TURN_PHASES",
    "CodingCheckpoint",
    "FileFact",
    "GoalBlocked",
    "GoalManifest",
    "GoalOutcome",
    "GoalRunConfig",
    "GoalStatus",
    "InvalidFieldRead",
    "InvalidReview",
    "InvalidReviewAcknowledgement",
    "LIVE_SETTLEMENT_ACTION_PHASES",
    "MANAGER_ACTION_TO_PHASE",
    "ManagerCapabilities",
    "ManagerPhase",
    "ManagerStateConfig",
    "RESUMABLE_MANAGER_PHASES",
    "ReviewCheckpoint",
    "SCRATCH_RECLAIMABLE_STATUSES",
    "UNMANAGED_EXPERT_PHASES",
    "VALID_MANAGER_PHASES",
    "cancel_goal",
    "phase_for_manager_action",
    "prepare_goal",
    "recover_goal",
    "run_goal",
    "run_prepared",
    "run_review",
    "transition_manager_phase",
    "validate_manager_transition",
]


def __getattr__(name: str) -> Any:
    if name in _ORCHESTRATOR_EXPORTS:
        from .. import foundry_goal
        return getattr(foundry_goal, name)
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")
