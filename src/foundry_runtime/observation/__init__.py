"""Layer 5 — Read-Only Task Observation, Usage Reconciliation, and Delivery Projections.

This layer reads persisted manifests, checkpoints, outcomes, and dispatch packages
to report status, incremental token usage, and continuation advice without
starting processes or mutating task records.
"""
from __future__ import annotations

from .._followup import status as goal_status
from .._foundry_goal_delivery import coding_recovery, review_feedback
from .._foundry_goal_usage import delivery_context, delivery_report, task_report, task_usage
from .._hosted import status as hosted_status
from .._project_status import status as project_status
from .station_ops import (
    format_board_table,
    format_doctor_table,
    inspect_station_board,
    run_station_doctor,
)

__all__ = [
    "coding_recovery",
    "delivery_context",
    "delivery_report",
    "format_board_table",
    "format_doctor_table",
    "goal_status",
    "hosted_status",
    "inspect_station_board",
    "project_status",
    "review_feedback",
    "run_station_doctor",
    "task_report",
    "task_usage",
]
