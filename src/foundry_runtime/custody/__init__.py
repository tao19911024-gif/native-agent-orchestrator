"""Layer 1 — OS Process Custody, Job Objects, Locks, and Durable Intent Journals.

This lowest architectural layer owns Win32 Job Object process lifecycles,
file-system leases, atomic JSON persistence, and append-only execution intent
journals. It must never import from higher orchestration (`goal`, `cli`) layers.
"""
from __future__ import annotations

from .._execution_intent import ExecutionIntent, IntentBusy, IntentConflict, reconciliation_identity
from .._execution_stop import cancel_goal
from .._executor_lifecycle import (
    CleanupReceipt,
    ExecutorLease,
    OwnedProcess,
    SpawnFailure,
    process_identity_exited,
)
from .._recovery_authorization import RecoveryAuthorization
from .atomic_io import atomic_write_json, canonical_json_bytes, sha256_hex

__all__ = [
    "CleanupReceipt",
    "ExecutionIntent",
    "ExecutorLease",
    "IntentBusy",
    "IntentConflict",
    "OwnedProcess",
    "RecoveryAuthorization",
    "SpawnFailure",
    "atomic_write_json",
    "cancel_goal",
    "canonical_json_bytes",
    "process_identity_exited",
    "reconciliation_identity",
    "sha256_hex",
]
