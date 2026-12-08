"""Tests for Phase 3 five-layer package architecture, state machine, and transport registry."""
from __future__ import annotations

import ast
from pathlib import Path

import pytest

# `offline` activates the autouse snapshot-catalogue fixture.
from test_installed_runtime import offline  # noqa: F401
import foundry_runtime
from foundry_runtime import custody, goal, observation, staffing, transports
from foundry_runtime.goal.state_machine import (
    ALLOWED_MANAGER_TRANSITIONS,
    COORDINATOR_TURN_PHASES,
    LIVE_SETTLEMENT_ACTION_PHASES,
    RESUMABLE_MANAGER_PHASES,
    UNMANAGED_EXPERT_PHASES,
    VALID_MANAGER_PHASES,
    GoalStatus,
    ManagerPhase,
    phase_for_manager_action,
    transition_manager_phase,
    validate_manager_transition,
)
from foundry_runtime.transports.protocol import TRANSPORT_REGISTRY, get_transport_spec


def test_five_layer_subpackages_expose_cohesive_apis():
    assert custody.OwnedProcess is not None
    assert custody.ExecutionIntent is not None
    assert custody.sha256_hex(b"foundry") == "dfb316701857783dac69a14d1fe3fd60cff21d56e830baf7f0e3871bd73eee39"

    assert staffing.model("opus").startswith("claude-")
    assert staffing.backend_for_launcher("app-server") == "codex"
    assert staffing.backend_for_launcher("agy") == "agy"

    assert transports.AppServer is not None
    assert transports.NativeAnalyst is not None

    assert callable(goal.run_goal)
    assert callable(goal.recover_goal)
    assert goal.GoalManifest is not None

    assert callable(observation.goal_status)
    assert callable(observation.task_report)
    assert callable(observation.review_feedback)


def test_subpackage_upward_import_boundaries_are_acyclic():
    """Verify lower subpackages (`custody`, `staffing`, `transports`) never import `goal` or `cli`."""
    pkg_root = Path(foundry_runtime.__file__).resolve().parent
    forbidden_by_layer = {
        "custody": {"goal", "observation", "cli", "foundry_entry", "foundry_goal", "_foundry_goal_execution"},
        "staffing": {"goal", "observation", "transports", "custody", "cli", "foundry_entry", "foundry_goal"},
        "transports": {"goal", "observation", "cli", "foundry_entry", "foundry_goal", "_foundry_goal_execution"},
        "observation": {"cli", "foundry_entry"},
    }
    for layer_name, forbidden in forbidden_by_layer.items():
        layer_dir = pkg_root / layer_name
        assert layer_dir.is_dir(), f"missing subpackage directory: {layer_name}"
        for py_file in layer_dir.rglob("*.py"):
            tree = ast.parse(py_file.read_text(encoding="utf-8"), filename=str(py_file))
            for node in ast.walk(tree):
                if isinstance(node, ast.ImportFrom) and node.module:
                    parts = set(node.module.split("."))
                    overlap = parts & forbidden
                    assert not overlap, (
                        f"Layer violation in {py_file.name}: imports {node.module!r} "
                        f"(forbidden upward target: {overlap})"
                    )


def test_manager_state_machine_transitions_and_invariants():
    assert ManagerPhase.DISPATCH_PENDING.value not in RESUMABLE_MANAGER_PHASES
    assert RESUMABLE_MANAGER_PHASES | {ManagerPhase.DISPATCH_PENDING.value} == VALID_MANAGER_PHASES
    assert COORDINATOR_TURN_PHASES <= RESUMABLE_MANAGER_PHASES
    assert UNMANAGED_EXPERT_PHASES <= RESUMABLE_MANAGER_PHASES
    assert set(LIVE_SETTLEMENT_ACTION_PHASES.values()) <= RESUMABLE_MANAGER_PHASES

    # Walk a complete realistic managed lifecycle through transition_manager_phase.
    manifest: dict = {}
    assert transition_manager_phase(manifest, ManagerPhase.ASSIGNMENT_PENDING) == "assignment_pending"
    assert transition_manager_phase(manifest, phase_for_manager_action("delegate")) == "delegation_ready"
    assert transition_manager_phase(manifest, ManagerPhase.DISPATCH_PENDING) == "dispatch_pending"
    assert transition_manager_phase(manifest, ManagerPhase.FEEDBACK_PENDING) == "feedback_pending"
    assert transition_manager_phase(manifest, phase_for_manager_action("review", late_update=True)) == "feedback_pending"
    assert transition_manager_phase(manifest, phase_for_manager_action("review")) == "review_pending"
    assert transition_manager_phase(manifest, ManagerPhase.FEEDBACK_PENDING) == "feedback_pending"
    assert transition_manager_phase(manifest, phase_for_manager_action("await_input")) == "awaiting_input"
    assert transition_manager_phase(manifest, ManagerPhase.DELEGATION_READY) == "delegation_ready"

    # Unmanaged continuation reusing a cached expert consultation enters delegation_ready directly from None.
    assert validate_manager_transition(None, ManagerPhase.DELEGATION_READY) == "delegation_ready"

    # Illegal transitions and invalid phases must be rejected deterministically.
    with pytest.raises(ValueError, match="illegal manager_phase transition"):
        validate_manager_transition(None, ManagerPhase.REVIEW_PENDING)
    with pytest.raises(ValueError, match="illegal manager_phase transition"):
        validate_manager_transition(ManagerPhase.EXPERT_PENDING, ManagerPhase.ARTIFACTS_PENDING)
    with pytest.raises(ValueError, match="unknown manager_phase"):
        validate_manager_transition(ManagerPhase.FEEDBACK_PENDING, "nonexistent_phase")

    assert GoalStatus.CANDIDATE_VERIFIED.value == "candidate_verified"
    assert set(ALLOWED_MANAGER_TRANSITIONS.keys()) == {None, *VALID_MANAGER_PHASES}


def test_transport_protocol_registry_covers_all_launchers():
    assert set(TRANSPORT_REGISTRY.keys()) == {"exec", "app-server", "claude", "agy"}
    app_spec = get_transport_spec("app-server")
    assert app_spec.backend == "codex" and app_spec.supports_live_steering is True
    claude_spec = get_transport_spec("claude")
    assert claude_spec.backend == "claude" and claude_spec.terminal_schema == "pdcl-claude-terminal-1"

    with pytest.raises(ValueError, match="unknown coding transport"):
        get_transport_spec("telnet")


def test_active_turn_handle_atomic_exclusive_publication(tmp_path):
    from foundry_runtime.app_server_transport import _write_handle

    handle_path = tmp_path / "active_turn.json"
    payload = {
        "attempt_id": "att-1",
        "root_pid": 100,
        "root_creation_time": 200,
        "thread_id": "th-1",
        "turn_id": "tu-1",
    }
    _write_handle(handle_path, payload)
    assert handle_path.is_file() and handle_path.stat().st_size > 20
    assert not list(tmp_path.glob("*.tmp"))

    with pytest.raises(FileExistsError):
        _write_handle(handle_path, payload)
    assert not list(tmp_path.glob("*.tmp"))
