"""Compatibility re-export shim for `foundry_runtime.goal.contracts`."""
from __future__ import annotations

from .goal.contracts import (
    VALID_BACKENDS,
    VALID_CODING_LAUNCHERS,
    VALID_MANAGER_PHASES,
    VALID_REVIEW_SCOPES,
    CodingCheckpoint,
    FileFact,
    GoalManifest,
    GoalOutcome,
    GoalRunConfig,
    ManagerCapabilities,
    ManagerStateConfig,
    ReviewCheckpoint,
)

__all__ = [
    "CodingCheckpoint",
    "FileFact",
    "GoalManifest",
    "GoalOutcome",
    "GoalRunConfig",
    "ManagerCapabilities",
    "ManagerStateConfig",
    "ReviewCheckpoint",
    "VALID_BACKENDS",
    "VALID_CODING_LAUNCHERS",
    "VALID_MANAGER_PHASES",
    "VALID_REVIEW_SCOPES",
]
