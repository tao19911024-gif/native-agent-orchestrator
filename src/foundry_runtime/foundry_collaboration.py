"""Shared Foundry response contracts.

Foundry agents inspect the target repository directly; this module re-exports
the response contracts and schema validators shared across native execution
and goal review.
"""
from __future__ import annotations

from ._foundry_response_contract import (
    CollaborationBusyError,
    CollaborationError,
    SchemaResponseError,
    BudgetPaused,
    apply_correction,
    response_contract,
    response_contract_for_request,
    validate_response_shape,
)

__all__ = [
    "BudgetPaused",
    "CollaborationBusyError",
    "CollaborationError",
    "SchemaResponseError",
    "apply_correction",
    "response_contract",
    "response_contract_for_request",
    "validate_response_shape",
]
