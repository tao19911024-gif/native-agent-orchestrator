"""Unit tests for Phase 2 typed goal contracts, validation, and lossless round-trips."""
from __future__ import annotations

from pathlib import Path
import typing

import pytest

# `offline` is imported to activate its autouse=True snapshot-catalogue fixture.
from test_installed_runtime import offline  # noqa: F401
from foundry_runtime import _foundry_manager as manager
from foundry_runtime import _goal_contracts as contracts
from foundry_runtime._goal_contracts import (
    CodingCheckpoint,
    FileFact,
    GoalManifest,
    GoalOutcome,
    GoalRunConfig,
    ManagerCapabilities,
    ManagerStateConfig,
    ReviewCheckpoint,
)


def test_all_contract_type_annotations_resolve_cleanly():
    """Verify static type annotations across all domain dataclasses resolve without NameError."""
    for cls in (
        FileFact,
        ManagerCapabilities,
        ManagerStateConfig,
        GoalRunConfig,
        GoalManifest,
        CodingCheckpoint,
        ReviewCheckpoint,
        GoalOutcome,
    ):
        hints = typing.get_type_hints(cls)
        assert hints, f"missing type hints on {cls.__name__}"


def test_file_fact_validation_and_disk_check(tmp_path):
    target = tmp_path / "artifact.txt"
    target.write_text("foundry contract payload\n", encoding="utf-8")
    fact = FileFact.from_path(target)
    assert fact.matches_disk() is True
    assert FileFact.from_dict(fact.to_dict()) == fact

    target.write_text("tampered\n", encoding="utf-8")
    assert fact.matches_disk() is False

    with pytest.raises(ValueError, match="64 lowercase hex"):
        FileFact(path=str(target), sha256="not-a-sha256")
    with pytest.raises(ValueError, match="mapping"):
        FileFact.from_dict({"path": str(target)})


def test_manager_state_config_round_trip_preserves_legacy_omissions(tmp_path):
    generated = manager.configuration("opus", tmp_path / "mgr")
    parsed = ManagerStateConfig.from_dict(generated)
    assert parsed.to_dict() == generated
    assert parsed.capabilities.review_convergence == 2
    assert parsed.capabilities.live_coordination == 1

    # Legacy manager_state without newer capability flags, without artifact_delivery
    # or last_call_id, with empty expert={}, and with an explicit null capability flag
    # must round-trip with exact key fidelity (no invented defaults, no dropped nulls).
    legacy = {
        "backend": "claude",
        "model": "claude-opus-5-5",
        "goal_completion": 1,
        "design_convergence": None,
        "expert": {},
        "custom_runtime_note": "retained",
    }
    legacy_parsed = ManagerStateConfig.from_dict(legacy)
    assert legacy_parsed.capabilities.goal_completion == 1
    assert legacy_parsed.capabilities.design_convergence is None
    assert legacy_parsed.capabilities.scope_question_policy is None
    assert legacy_parsed.artifact_delivery is None
    assert legacy_parsed.to_dict() == legacy

    with pytest.raises(ValueError, match="backend is required"):
        ManagerStateConfig.from_dict({"profile": "opus"})


def test_goal_run_config_validation_and_options_projection(tmp_path):
    order = tmp_path / "ORDER.md"
    order.write_text("Implement feature.\n", encoding="utf-8")
    cfg = GoalRunConfig.from_kwargs(
        order,
        tmp_path / "goal",
        Path("python.exe"),
        backend="codex",
        coding_launcher="exec",
        review_scope="delta",
        time_budget={"started_at": 1.0, "minutes": 30},
        obsolete_legacy_kwarg="ignored_safely",
    )
    cfg.validate_mode_and_pairing()
    cfg.validate_transports()
    assert cfg.legacy_options == {"obsolete_legacy_kwarg": "ignored_safely"}
    opts = cfg.build_execution_options(
        role_policy=None,
        reviewers=[{"backend": "claude", "model": "claude-opus-5-5", "effort": "high"}] * 2,
        launch_context=None,
        handover=None,
        migrate_recovered_manager=False,
    )
    assert opts["coding_launcher"] == "exec"
    assert opts["time_budget"] == {"started_at": 1.0, "minutes": 30}
    assert "migrate_recovered_manager" not in opts

    bad_scope = GoalRunConfig.from_kwargs(order, tmp_path, Path("python.exe"), review_scope="invalid")
    with pytest.raises(ValueError, match="delta or full"):
        bad_scope.validate_mode_and_pairing()

    unpaired_amend = GoalRunConfig.from_kwargs(order, tmp_path, Path("python.exe"), amend_from="out.json")
    with pytest.raises(ValueError, match="amend-from and coding-session"):
        unpaired_amend.validate_mode_and_pairing()

    bad_transport = GoalRunConfig.from_kwargs(order, tmp_path, Path("python.exe"), coding_launcher="ssh")
    with pytest.raises(ValueError, match="unknown Foundry backend"):
        bad_transport.validate_transports()


def test_persisted_records_lossless_round_trip_and_validation(tmp_path):
    order_file = tmp_path / "ORDER.md"
    order_file.write_text("order bytes\n", encoding="utf-8")
    order_fact = FileFact.from_path(order_file).to_dict()

    manifest = GoalManifest.create_initial(
        run_id="run-001",
        order_fact=order_fact,
        predispatch_fact=None,
        worktree=str(tmp_path),
        base_commit="a" * 40,
        review_scope="delta",
        tag="TASK1",
        runtime_provenance={"version": "0.1.0a134"},
        dispatch_evidence_root=str(tmp_path / "evidence"),
        coding_launcher="app-server",
        requested_compute={"coding": None, "review": {}, "scope": "test"},
        originating_session=None,
        delivery_context={"mode": "goal"},
    )
    manifest_dict = manifest.to_dict()
    assert "predispatch" in manifest_dict and manifest_dict["predispatch"] is None
    assert "originating_session" in manifest_dict and manifest_dict["originating_session"] is None
    assert GoalManifest.from_dict(manifest_dict).to_dict() == manifest_dict

    # Historical auto-amend root manifest (no schema_version/run_id, custom extra keys) round-trips losslessly.
    historical_auto = {"mode": "auto-amend", "order": order_fact, "rounds": []}
    assert GoalManifest.from_dict(historical_auto).to_dict() == historical_auto
    assert "schema_version" not in GoalManifest.from_dict(historical_auto).to_dict()

    with pytest.raises(ValueError, match="manager_phase"):
        GoalManifest.from_dict({**manifest_dict, "manager_phase": "invented_phase"})

    coding_cp = CodingCheckpoint.create(
        run_id="run-001",
        order=order_fact,
        worktree=str(tmp_path),
        base_commit="a" * 40,
        coding_session=None,
        returncode=1,
        expiration_cause=None,
        evidence=[order_fact],
        executable="python.exe",
        options={"review_scope": "delta"},
    ).to_dict()
    assert "expiration_cause" in coding_cp and coding_cp["expiration_cause"] is None
    assert CodingCheckpoint.from_dict(coding_cp).to_dict() == coding_cp

    # Restored checkpoint shape (from restore_completed_feedback) lacks expiration_cause;
    # round-trip must NOT fabricate `"expiration_cause": null`.
    restored_cp = {k: v for k, v in coding_cp.items() if k != "expiration_cause"}
    assert CodingCheckpoint.from_dict(restored_cp).to_dict() == restored_cp
    assert "expiration_cause" not in CodingCheckpoint.from_dict(restored_cp).to_dict()

    review_cp = ReviewCheckpoint.create(
        run_id="run-001",
        order=order_fact,
        worktree=str(tmp_path),
        context={"candidate_commit": "b" * 40},
        coding={"returncode": 0, "evidence": [order_fact]},
        coding_usage={"coverage": "none"},
        coding_session=None,
        delivery_context={"mode": "goal"},
        analyst={"backend": "codex", "executable": "codex"},
    ).to_dict()
    assert "coding_session" in review_cp and review_cp["coding_session"] is None
    assert ReviewCheckpoint.from_dict(review_cp).to_dict() == review_cp

    # Legacy inline review checkpoint lacking context_delivery / review_read_policy must stay inline.
    legacy_review_cp = {
        k: v for k, v in review_cp.items() if k not in {"context_delivery", "review_read_policy"}
    }
    assert ReviewCheckpoint.from_dict(legacy_review_cp).to_dict() == legacy_review_cp
    assert "context_delivery" not in ReviewCheckpoint.from_dict(legacy_review_cp).to_dict()

    outcome = GoalOutcome.from_incomplete(
        status="coding_incomplete",
        reason="dirty tree",
        workspace=None,
        returncode=0,
        evidence=[],
        coding_session=None,
        next_action="recover",
    ).to_dict()
    assert "workspace" in outcome and outcome["workspace"] is None
    assert GoalOutcome.from_dict(outcome).to_dict() == outcome

    artifacts_outcome = GoalOutcome.from_artifacts(
        artifacts=[order_fact],
        reason="delivered",
        coding_session=None,
        returncode=0,
        evidence=[],
        next_action="inspect",
    ).to_dict()
    assert "coding_session" in artifacts_outcome and artifacts_outcome["coding_session"] is None
    assert GoalOutcome.from_dict(artifacts_outcome).to_dict() == artifacts_outcome
    assert hasattr(contracts, "VALID_MANAGER_PHASES")
