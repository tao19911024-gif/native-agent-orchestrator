"""Shared Goal lifecycle exception hierarchy with zero upward module imports."""
from __future__ import annotations

from typing import Any


class GoalBlocked(ValueError):
    """Raised when execution or review halts cleanly at a recorded lifecycle boundary."""

    def __init__(self, message: str, status: str = "execution_unknown", *, workspace: Any = None) -> None:
        super().__init__(message)
        self.status = status
        self.workspace = workspace


class InvalidReview(GoalBlocked):
    """The reviewer response needs replacement; the candidate commit remains usable."""


class InvalidReviewAcknowledgement(InvalidReview):
    """The selected reviewer must acknowledge the frozen packet and required fields."""


class InvalidFieldRead(InvalidReviewAcknowledgement):
    """A required checkpoint value lacks a matching read acknowledgement."""
