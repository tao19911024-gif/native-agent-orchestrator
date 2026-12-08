"""Tests for AGY three-tier model hierarchy, automatic escalation, prompt discipline, and shared launch defaults."""
from __future__ import annotations

import json
from pathlib import Path

import pytest

# `offline` activates the autouse snapshot-catalogue fixture.
from test_installed_runtime import external, offline  # noqa: F401
from foundry_runtime import cli, staffing
from foundry_runtime._foundry_goal_auto import correction_options
from foundry_runtime._project_execution import from_record, goal_defaults, open_project


def test_agy_three_tier_aliases_member_roles_and_prompt_discipline():
    assert staffing.AGY_TIERS == {
        "hydrogen": "gemini-4-hydrogen-high",
        "carbon": "gemini-4-carbon-high",
        "neon": "gemini-4-neon-high",
    }
    assert staffing.AGY_ESCALATION_LADDER == ("hydrogen", "carbon", "neon")
    assert staffing.resolve_agy_model("carbon") == "gemini-4-carbon-high"
    assert staffing.resolve_agy_model("hydrogen") == "gemini-4-hydrogen-high"
    assert staffing.resolve_agy_model("neon") == "gemini-4-neon-high"
    assert staffing.resolve_agy_model("gemini-4-carbon-medium") == "gemini-4-carbon-medium"
    assert staffing.agy_tier_for_model("gemini-4-carbon-low") == "carbon"
    assert staffing.agy_tier_for_model("hydrogen") == "hydrogen"
    assert staffing.agy_tier_for_model("gpt-6-astra") is None

    team = staffing.resolve_native_team("none", backend="agy", managed=True)
    assert team["member_roles"] == {
        "worker": {"model": "gemini-4-carbon-high", "effort": "high"},
        "investigator": {"model": "gemini-4-hydrogen-high", "effort": "high"},
        "mechanical": {"model": "gemini-4-hydrogen-high", "effort": "high"},
        "expert": {"model": "gemini-4-neon-high", "effort": "high"},
    }
    prompt = staffing.team_prompt("Fix station form.", team)
    assert "invoke_subagent" in prompt
    assert "flash_lite" in prompt
    assert "Edits list" in prompt


def test_agy_automatic_tier_escalation_and_reset_to_baseline():
    repeated_failures = {
        "active_test_failures": [
            {"session_id": "s1", "call_id": "c1", "test_id": "tests/form.spec.ts::validates", "model": "gemini-4-hydrogen-high"},
            {"session_id": "s1", "call_id": "c2", "test_id": "tests/form.spec.ts::validates", "model": "gemini-4-hydrogen-high"},
        ]
    }
    step1 = staffing.escalation("gemini-4-hydrogen-high", repeated_failures)
    assert step1 is not None
    assert step1["action"] == "escalate"
    assert step1["model"] == "gemini-4-carbon-high"
    assert step1["effort"] == "high"

    carbon_failures = {
        "active_test_failures": [
            {"session_id": "s1", "call_id": "c3", "test_id": "tests/form.spec.ts::validates", "model": "gemini-4-carbon-high"},
            {"session_id": "s1", "call_id": "c4", "test_id": "tests/form.spec.ts::validates", "model": "gemini-4-carbon-high"},
        ]
    }
    step2 = staffing.escalation("gemini-4-carbon-high", carbon_failures)
    assert step2 is not None
    assert step2["action"] == "escalate"
    assert step2["model"] == "gemini-4-neon-high"

    # If the next AGY tier is reserved for independent review, consult expert and retain encoded AGY effort (`low`).
    low_failures = {
        "active_test_failures": [
            {"session_id": "s1", "call_id": "c3", "test_id": "tests/form.spec.ts::validates", "model": "gemini-4-carbon-low"},
            {"session_id": "s1", "call_id": "c4", "test_id": "tests/form.spec.ts::validates", "model": "gemini-4-carbon-low"},
        ]
    }
    blocked_by_reviewer = staffing.escalation(
        "gemini-4-carbon-low",
        low_failures,
        reserved_models=("gemini-4-neon-low",),
    )
    assert blocked_by_reviewer is not None
    assert blocked_by_reviewer["action"] == "expert_consultation_required"
    assert blocked_by_reviewer["model"] == "gemini-4-carbon-low"
    assert blocked_by_reviewer["effort"] == "low"
    assert staffing.compute_kwargs(blocked_by_reviewer["model"], blocked_by_reviewer["effort"], backend="agy") == {
        "model": "gemini-4-carbon-low",
        "effort": "low",
    }

    # At top tier (`neon`), escalation requests expert consultation.
    neon_failures = {
        "active_test_failures": [
            {"session_id": "s1", "call_id": "c5", "test_id": "tests/form.spec.ts::validates", "model": "gemini-4-neon-high"},
            {"session_id": "s1", "call_id": "c6", "test_id": "tests/form.spec.ts::validates", "model": "gemini-4-neon-high"},
        ]
    }
    top = staffing.escalation("gemini-4-neon-high", neon_failures)
    assert top is not None
    assert top["action"] == "expert_consultation_required"

    # Verify auto-amend `correction_options` applies AGY tier escalation and later resets to baseline.
    state = staffing.tier_state(None, {"model": "gemini-4-carbon-high", "effort": "high"}, step2)
    upgraded_opts = correction_options(
        {"coding_launcher": "agy", "coding_model": "gemini-4-carbon-high", "execution_decision": state},
        {"model": "gemini-4-carbon-high"},
    )
    assert upgraded_opts["coding_model"] == "gemini-4-neon-high"
    assert upgraded_opts["coding_effort"] == "high"

    reset_state = staffing.tier_state(state, {"model": "gemini-4-neon-high", "effort": "high"}, None, evidence={"active_test_failures": []})
    assert reset_state["tier_reset"]["action"] == "return_to_baseline"
    assert reset_state["tier_reset"]["model"] == "gemini-4-carbon-high"
    reset_opts = correction_options(
        {"coding_launcher": "agy", "coding_model": "gemini-4-neon-high", "execution_decision": reset_state},
        {"model": "gemini-4-carbon-high"},
    )
    assert reset_opts["coding_model"] == "gemini-4-carbon-high"


def test_cross_vendor_review_profiles_and_short_agy_cli_aliases(external, capsys):
    _, scope, order, _ = external
    assert cli.main(
        [
            "--project-config",
            str(scope.path),
            "--order",
            str(order),
            "--foundry-goal",
            "--launcher",
            "agy",
            "--coding-model",
            "carbon",
            "--review-profile",
            "sonnet-astra",
            "--print-staffing",
        ]
    ) == 0
    line = next(l for l in capsys.readouterr().err.splitlines() if l.startswith("FOUNDRY COMPUTE: "))
    staff = json.loads(line.removeprefix("FOUNDRY COMPUTE: "))
    assert staff["roles"]["coding"]["model"] == "gemini-4-carbon-high"
    assert [r["backend"] for r in staff["reviewers"]] == ["claude", "codex"]
    assert staff["reviewers"][0]["model"].startswith("claude-sonnet-")
    assert staff["reviewers"][1]["model"].endswith("-astra")

    # Short AGY reviewer alias (`hydrogen`) also resolves cleanly and conflicts if matching coding tier.
    rev = staffing.named_reviewer("hydrogen")
    assert rev == {"backend": "agy", "model": "gemini-4-hydrogen-high"}
    assert staffing.coding_review_conflict("carbon", ["gemini-4-carbon-low"]) is not None


def test_shared_git_common_dir_launch_defaults_preserve_frozen_descriptor_sha256(external, capsys, monkeypatch):
    _, scope, order, _ = external
    frozen_record = scope.record()
    frozen_sha = frozen_record["context"]["descriptor_sha256"]

    # Write shared repository defaults under `<git_common_dir>/pdcl-dispatch/launch-defaults.json`
    # WITHOUT touching `scope.path` bytes!
    defaults_file = scope.common_dir / "pdcl-dispatch" / "launch-defaults.json"
    defaults_file.parent.mkdir(parents=True, exist_ok=True)
    defaults_file.write_text(
        json.dumps(
            {
                "default_disposable_scratch": True,
                "default_staffing": {
                    "agy_coding_model": "carbon",
                    "review_profile": "opus-astra",
                },
                "launch": {
                    "FOUNDRY_CODEGRAPH_ARGV": ["fake-node", "fake-codegraph.js"],
                    "FOUNDRY_CODEGRAPH_STATE_DIR": str(scope.workspace),
                },
            }
        ),
        encoding="utf-8",
    )

    # 1. Existing running/paused tasks verifying `from_record()` pass 100% unchanged!
    reopened = open_project(scope.path)
    assert reopened.sha256 == frozen_sha
    verified = from_record(frozen_record)
    assert verified.sha256 == frozen_sha

    # 2. New goals inherit CodeGraph launch env, disposable_scratch, and default AGY carbon staffing!
    defaults = goal_defaults(reopened)
    assert defaults["disposable_scratch"] is True
    assert defaults["staffing"]["agy_coding_model"] == "gemini-4-carbon-high"
    assert defaults["staffing"]["review_profile"] == "opus-astra"

    monkeypatch.delenv("FOUNDRY_CODEGRAPH_ARGV", raising=False)
    with reopened.launch_scope():
        import os
        assert json.loads(os.environ["FOUNDRY_CODEGRAPH_ARGV"]) == ["fake-node", "fake-codegraph.js"]
    assert "FOUNDRY_CODEGRAPH_ARGV" not in os.environ

    assert cli.main(
        [
            "--project-config",
            str(scope.path),
            "--order",
            str(order),
            "--foundry-goal",
            "--launcher",
            "agy",
            "--print-staffing",
        ]
    ) == 0
    line = next(l for l in capsys.readouterr().err.splitlines() if l.startswith("FOUNDRY COMPUTE: "))
    staff = json.loads(line.removeprefix("FOUNDRY COMPUTE: "))
    assert staff["roles"]["coding"]["model"] == "gemini-4-carbon-high"
    assert staff["staffing_sources"]["coding"] == "project"
    assert [r["backend"] for r in staff["reviewers"]] == ["claude", "codex"]

    # 3. Explicit descriptor keys always override shared launch-defaults.json!
    desc = json.loads(scope.path.read_bytes())
    desc["default_disposable_scratch"] = False
    desc["default_staffing"] = {"agy_coding_model": "neon"}
    desc["launch"] = {"FOUNDRY_CODEGRAPH_ARGV": ["override-node"]}
    scope.path.write_text(json.dumps(desc), encoding="utf-8")
    overridden = open_project(scope.path)
    assert goal_defaults(overridden)["disposable_scratch"] is False
    assert goal_defaults(overridden)["staffing"]["agy_coding_model"] == "gemini-4-neon-high"
    with overridden.launch_scope():
        assert json.loads(os.environ["FOUNDRY_CODEGRAPH_ARGV"]) == ["override-node"]
