"""Tests for configurable AGY tier policies, reviewer-guided sticky escalation, task-kind baselines, and usage telemetry."""
from __future__ import annotations

import hashlib
import json
from pathlib import Path
from types import SimpleNamespace

import pytest

# `offline` activates the autouse snapshot-catalogue fixture.
from test_installed_runtime import external, offline  # noqa: F401
from foundry_runtime import _foundry_goal_auto as goal_auto
from foundry_runtime import _foundry_goal_usage as goal_usage
from foundry_runtime import cli, foundry_goal, staffing
from foundry_runtime._foundry_goal_auto import correction_options
from foundry_runtime._project_execution import from_record, goal_defaults, open_project

SAMPLE_GOOGLE_POLICY = {
    "ladder": ["hydrogen", "neon", "carbon"],
    "ranking_source": (
        "Google Antigravity / Gemini 4 official model documentation: "
        "Hydrogen (rapid execution) < Neon (coding sweet-spot) < Carbon (frontier heavy-reasoning)"
    ),
    "roles": {
        "investigator": "hydrogen",
        "mechanical": "hydrogen",
        "worker": "neon",
        "expert": "carbon",
    },
    "baseline_by_task_kind": {
        "small": "neon",
        "cross-module": "carbon",
        "ui-live": "carbon",
    },
}


def test_no_hardcoded_agy_tier_order_in_runtime_shipped_defaults():
    # Short aliases exist purely as unordered model-ID shorthands.
    assert staffing.AGY_TIERS == {
        "hydrogen": "gemini-4-hydrogen-high",
        "neon": "gemini-4-neon-high",
        "carbon": "gemini-4-carbon-high",
        "argon": "gemini-4-argon-high",
    }
    assert not hasattr(staffing, "AGY_ESCALATION_LADDER")
    assert "agy" not in staffing.ESCALATION_TIERS
    assert "agy" not in staffing.MEMBER_TIERS

    assert staffing.resolve_agy_model("carbon") == "gemini-4-carbon-high"
    assert staffing.resolve_agy_model("hydrogen") == "gemini-4-hydrogen-high"
    assert staffing.resolve_agy_model("neon") == "gemini-4-neon-high"
    assert staffing.resolve_agy_model("argon") == "gemini-4-argon-high"
    assert staffing.resolve_agy_model("gemini-4-carbon-medium") == "gemini-4-carbon-medium"
    assert staffing.agy_tier_for_model("gemini-4-argon-low") == "argon"
    assert staffing.agy_tier_for_model("gpt-6-astra") is None

    # Without a configured policy, built-in escalation() never escalates AGY models, even on test failures or quota limits.
    repeated_failures = {
        "active_test_failures": [
            {"session_id": "s1", "call_id": "c1", "test_id": "tests/form.spec.ts::validates", "model": "gemini-4-neon-high"},
            {"session_id": "s1", "call_id": "c2", "test_id": "tests/form.spec.ts::validates", "model": "gemini-4-neon-high"},
        ]
    }
    assert staffing.escalation("gemini-4-neon-high", repeated_failures) is None
    assert staffing.escalation("gemini-4-neon-high", {}, provider_limit=True) is None

    # Unconfigured native team ships empty member_roles rather than an unverified role ranking.
    unconfigured_team = staffing.resolve_native_team("none", backend="agy", managed=True)
    assert unconfigured_team["member_roles"] == {}
    prompt = staffing.team_prompt("Fix station form.", unconfigured_team)
    assert "invoke_subagent" in prompt
    assert "flash_lite" in prompt
    assert "Edits list" in prompt

    # Configured policy populates member_roles and requires ranking_source whenever ladder has 2+ tiers.
    with pytest.raises(ValueError, match="ranking_source"):
        staffing.validate_agy_tier_policy({"ladder": ["neon", "carbon"]})
    with pytest.raises(ValueError, match="repeat"):
        staffing.validate_agy_tier_policy(
            {"ladder": ["neon", "gemini-4-neon-low"], "ranking_source": "doc"}
        )

    configured_team = staffing.resolve_native_team(
        "none", backend="agy", managed=True, agy_tier_policy=SAMPLE_GOOGLE_POLICY
    )
    assert configured_team["member_roles"] == {
        "investigator": {"model": "gemini-4-hydrogen-high", "effort": "high"},
        "mechanical": {"model": "gemini-4-hydrogen-high", "effort": "high"},
        "worker": {"model": "gemini-4-neon-high", "effort": "high"},
        "expert": {"model": "gemini-4-carbon-high", "effort": "high"},
    }


def test_reviewer_diagnosis_driven_escalation_and_sticky_retention():
    finding = {"severity": "P1", "file": "src/auth.py", "summary": "Race condition in refresh lock"}
    retain_impl_review = [
        {
            "verdict": "BLOCK",
            "findings": [finding],
            "correction_guidance": {"cause": "implementation", "model": "retain", "reason": "Local guard missing"},
        }
    ]
    expert_reasoning_review = [
        {
            "verdict": "BLOCK",
            "findings": [finding],
            "correction_guidance": {"cause": "reasoning", "model": "expert", "reason": "State invariant broken"},
        }
    ]
    delivery_review = [
        {
            "verdict": "BLOCK",
            "findings": [finding],
            "correction_guidance": {"cause": "delivery", "model": "retain", "reason": "Missing generated lockfile"},
        }
    ]
    spec_review = [
        {
            "verdict": "BLOCK",
            "findings": [finding],
            "correction_guidance": {"cause": "specification", "model": "escalate", "reason": "Order ambiguous"},
        }
    ]

    # 1. Without a configured policy, never escalate even when reviewer requests expert.
    assert staffing.agy_reviewer_escalation("gemini-4-neon-high", expert_reasoning_review, None) is None

    # 2. Provider quota limits never escalate AGY tiers.
    assert (
        staffing.agy_reviewer_escalation(
            "gemini-4-neon-high", expert_reasoning_review, SAMPLE_GOOGLE_POLICY, provider_limit=True
        )
        is None
    )

    # 3. First-round routine implementation bug with model='retain' keeps current worker (no premature escalation).
    assert (
        staffing.agy_reviewer_escalation("gemini-4-neon-high", retain_impl_review, SAMPLE_GOOGLE_POLICY)
        is None
    )

    # 4. Recurring finding attributed to delivery or specification ambiguity never escalates.
    assert (
        staffing.agy_reviewer_escalation(
            "gemini-4-neon-high",
            delivery_review,
            SAMPLE_GOOGLE_POLICY,
            prior_reviews=delivery_review,
        )
        is None
    )
    assert (
        staffing.agy_reviewer_escalation(
            "gemini-4-neon-high",
            spec_review,
            SAMPLE_GOOGLE_POLICY,
            prior_reviews=spec_review,
        )
        is None
    )

    # 4b. A recurring delivery finding paired with a brand-new implementation finding (retain) must NOT escalate.
    mixed_non_recurring_impl = [
        delivery_review[0],
        {
            "verdict": "BLOCK",
            "findings": [{"severity": "P1", "file": "src/other.py", "summary": "New off-by-one check"}],
            "correction_guidance": {"cause": "implementation", "model": "retain", "reason": "Local fix"},
        },
    ]
    assert (
        staffing.agy_reviewer_escalation(
            "gemini-4-neon-high",
            mixed_non_recurring_impl,
            SAMPLE_GOOGLE_POLICY,
            prior_reviews=delivery_review,
        )
        is None
    )

    # 5. Explicit reviewer reasoning/expert signal escalates one step up configured ladder (neon -> carbon).
    step = staffing.agy_reviewer_escalation(
        "gemini-4-neon-high", expert_reasoning_review, SAMPLE_GOOGLE_POLICY
    )
    assert step is not None
    assert step["action"] == "escalate"
    assert step["from_model"] == "gemini-4-neon-high"
    assert step["model"] == "gemini-4-carbon-high"
    assert step["trigger"] == "reviewer_guidance"
    assert step["ranking_source"] == SAMPLE_GOOGLE_POLICY["ranking_source"]

    # 6. Recurring finding where reviewers still diagnose implementation/reasoning escalates one step (hydrogen -> neon).
    recur_step = staffing.agy_reviewer_escalation(
        "gemini-4-hydrogen-high",
        retain_impl_review,
        SAMPLE_GOOGLE_POLICY,
        prior_reviews=retain_impl_review,
    )
    assert recur_step is not None
    assert recur_step["action"] == "escalate"
    assert recur_step["model"] == "gemini-4-neon-high"
    assert recur_step["trigger"] == "recurring_finding_with_reviewer_diagnosis"

    # 7. Reserved independent reviewer conflict retains current model + effort and requests expert consultation.
    blocked_by_reviewer = staffing.agy_reviewer_escalation(
        "gemini-4-neon-low",
        expert_reasoning_review,
        SAMPLE_GOOGLE_POLICY,
        reserved_models=("gemini-4-carbon-high",),
    )
    assert blocked_by_reviewer is not None
    assert blocked_by_reviewer["action"] == "expert_consultation_required"
    assert blocked_by_reviewer["model"] == "gemini-4-neon-low"
    assert blocked_by_reviewer["effort"] == "low"

    # 8. Sticky escalation: once escalated to carbon, subsequent rounds without escalation signals NEVER reset to neon.
    state = staffing.agy_tier_state(None, {"model": "gemini-4-neon-high", "effort": "high"}, step)
    assert "tier_reset" not in state
    upgraded_opts = correction_options(
        {"coding_launcher": "agy", "coding_model": "gemini-4-neon-high", "execution_decision": state},
        {"model": "gemini-4-neon-high"},
    )
    assert upgraded_opts["coding_model"] == "gemini-4-carbon-high"

    after_quiet_round = staffing.agy_tier_state(state, {"model": "gemini-4-carbon-high", "effort": "high"}, None)
    assert "tier_reset" not in after_quiet_round
    assert after_quiet_round["tier_escalation"]["model"] == "gemini-4-carbon-high"
    sticky_opts = correction_options(
        {"coding_launcher": "agy", "coding_model": "gemini-4-carbon-high", "execution_decision": after_quiet_round},
        {"model": "gemini-4-neon-high"},
    )
    assert sticky_opts["coding_model"] == "gemini-4-carbon-high"

    # 9. Direct API callers without task_staffing that pass an explicit distinct correction model still honor it.
    direct_override_opts = correction_options(
        {"coding_launcher": "agy", "coding_model": "gemini-4-neon-high"},
        {"model": "gemini-4-carbon-high"},
    )
    assert direct_override_opts["coding_model"] == "gemini-4-carbon-high"


def test_task_kind_baselines_per_order_override_and_frozen_descriptor_sha256(external, capsys, monkeypatch):
    _, scope, order, _ = external
    frozen_record = scope.record()
    frozen_sha = frozen_record["context"]["descriptor_sha256"]

    defaults_file = scope.common_dir / "pdcl-dispatch" / "launch-defaults.json"
    defaults_file.parent.mkdir(parents=True, exist_ok=True)
    defaults_file.write_text(
        json.dumps(
            {
                "default_disposable_scratch": True,
                "default_staffing": {
                    "review_profile": "sonnet-astra",
                },
                "agy_tier_policy": SAMPLE_GOOGLE_POLICY,
                "launch": {
                    "FOUNDRY_CODEGRAPH_ARGV": ["fake-node", "fake-codegraph.js"],
                    "FOUNDRY_CODEGRAPH_STATE_DIR": str(scope.workspace),
                },
            }
        ),
        encoding="utf-8",
    )

    # Frozen descriptor sha256 and historical from_record() checks stay 100% intact.
    reopened = open_project(scope.path)
    assert reopened.sha256 == frozen_sha
    assert from_record(frozen_record).sha256 == frozen_sha

    defaults = goal_defaults(reopened)
    assert defaults["agy_tier_policy"]["ladder"] == [
        "gemini-4-hydrogen-high",
        "gemini-4-neon-high",
        "gemini-4-carbon-high",
    ]

    monkeypatch.delenv("FOUNDRY_CODEGRAPH_ARGV", raising=False)
    with reopened.launch_scope():
        import os
        assert json.loads(os.environ["FOUNDRY_CODEGRAPH_ARGV"]) == ["fake-node", "fake-codegraph.js"]

    def _staffing_for(*extra_args: str) -> dict:
        assert (
            cli.main(
                [
                    "--project-config",
                    str(scope.path),
                    "--order",
                    str(order),
                    "--foundry-goal",
                    "--launcher",
                    "agy",
                    "--print-staffing",
                    *extra_args,
                ]
            )
            == 0
        )
        line = next(l for l in capsys.readouterr().err.splitlines() if l.startswith("FOUNDRY COMPUTE: "))
        return json.loads(line.removeprefix("FOUNDRY COMPUTE: "))

    # Default small task -> gemini-4-neon-high via baseline_by_task_kind.
    small_staff = _staffing_for("--task-kind", "small")
    assert small_staff["roles"]["coding"]["model"] == "gemini-4-neon-high"
    assert small_staff["agy_baseline_selection"]["source"] == "task_kind_policy"
    assert small_staff["agy_baseline_selection"]["trigger"] == "baseline_by_task_kind:small"
    assert small_staff["staffing_sources"]["coding"] == "project"

    # cross-module task -> gemini-4-carbon-high via baseline_by_task_kind.
    cross_staff = _staffing_for("--task-kind", "cross-module")
    assert cross_staff["roles"]["coding"]["model"] == "gemini-4-carbon-high"
    assert cross_staff["agy_baseline_selection"]["trigger"] == "baseline_by_task_kind:cross-module"

    # Explicit per-order --coding-model always overrides task-kind baseline.
    override_staff = _staffing_for("--task-kind", "small", "--coding-model", "carbon")
    assert override_staff["roles"]["coding"]["model"] == "gemini-4-carbon-high"
    assert override_staff["agy_baseline_selection"]["source"] == "explicit"
    assert override_staff["staffing_sources"]["coding"] == "explicit"


def test_multi_round_agy_sticky_escalation_and_usage_json_tier_decisions(tmp_path):
    worktree = tmp_path / "wt"
    worktree.mkdir()
    order = tmp_path / "order.md"
    order.write_text("# Fix auth lock\n", encoding="utf-8")
    evidence_dir = tmp_path / "goal-agy-tiers"

    policy = staffing.validate_agy_tier_policy(SAMPLE_GOOGLE_POLICY)
    task_staffing = {
        "kind": "small",
        "sources": {"coding": "project", "correction": "project", "reviewers": "project", "team": "kind", "manager": "kind"},
        "agy_tier_policy": policy,
        "agy_baseline_selection": {
            "model": "gemini-4-neon-high",
            "tier": "neon",
            "task_kind": "small",
            "source": "task_kind_policy",
            "trigger": "baseline_by_task_kind:small",
            "ranking_source": policy["ranking_source"],
        },
    }

    observed_round_models: list[str] = []

    def _fact(path: Path) -> dict[str, str]:
        raw = Path(path).read_bytes()
        return {"path": str(Path(path).resolve()), "sha256": hashlib.sha256(raw).hexdigest()}

    def _fake_run(order_path, folder: Path, executable, **opts):
        round_idx = len(observed_round_models)
        folder.mkdir(parents=True, exist_ok=True)
        chosen_model = opts["coding_model"]
        observed_round_models.append(chosen_model)
        mode = "amendment" if opts.get("amend_from") else "goal"
        round_manifest = {
            "schema_version": 1,
            "run_id": f"run-{round_idx}",
            "order": _fact(order_path),
            "worktree": str(worktree),
            "base_commit": "0" * 40,
            "coding_launcher": "agy",
            "requested_compute": {
                "coding": {"backend": "agy", "model": chosen_model, "effort": opts.get("coding_effort")},
            },
            "task_staffing": opts.get("task_staffing"),
            "execution_decision": opts.get("execution_decision") or {},
            "delivery_context": {"mode": mode, "order": _fact(order_path), "run_id": f"run-{round_idx}"},
        }
        foundry_goal._write(folder / "manifest.json", round_manifest)

        if round_idx == 0:
            # Round 0 on neon fails with reviewer explicit reasoning/expert escalation guidance -> escalates to carbon.
            reviews = [
                {
                    "verdict": "BLOCK",
                    "candidate_commit": "1" * 40,
                    "packet_sha256": "a" * 64,
                    "findings": [{"severity": "P1", "file": "auth.py", "summary": "Broken lock ordering"}],
                    "correction_guidance": {"cause": "reasoning", "model": "expert", "reason": "Deadlock under contention"},
                },
                {
                    "verdict": "PASS",
                    "candidate_commit": "1" * 40,
                    "packet_sha256": "a" * 64,
                    "findings": [],
                    "correction_guidance": {"cause": "none", "model": "retain", "reason": "Clean"},
                },
            ]
            status = "review_blocked"
            commit = "1" * 40
        elif round_idx == 1:
            # Round 1 on carbon fixes the deadlock, hits a minor delivery block (cause='delivery', model='retain') ->
            # must NOT reset back to neon on Round 2!
            reviews = [
                {
                    "verdict": "BLOCK",
                    "candidate_commit": "2" * 40,
                    "packet_sha256": "b" * 64,
                    "findings": [{"severity": "P1", "file": "CHANGELOG.md", "summary": "Missing entry"}],
                    "correction_guidance": {"cause": "delivery", "model": "retain", "reason": "Update changelog"},
                },
                {
                    "verdict": "PASS",
                    "candidate_commit": "2" * 40,
                    "packet_sha256": "b" * 64,
                    "findings": [],
                    "correction_guidance": {"cause": "none", "model": "retain", "reason": "Clean"},
                },
            ]
            status = "review_blocked"
            commit = "2" * 40
        else:
            # Round 2 stays sticky on carbon and passes dual review.
            reviews = [
                {
                    "verdict": "PASS",
                    "candidate_commit": "3" * 40,
                    "packet_sha256": "c" * 64,
                    "findings": [],
                    "correction_guidance": {"cause": "none", "model": "retain", "reason": "Verified"},
                },
                {
                    "verdict": "PASS",
                    "candidate_commit": "3" * 40,
                    "packet_sha256": "c" * 64,
                    "findings": [],
                    "correction_guidance": {"cause": "none", "model": "retain", "reason": "Verified"},
                },
            ]
            status = "candidate_verified"
            commit = "3" * 40

        outcome = {
            "status": status,
            "candidate_commit": commit,
            "coding_session": "agy-sess-1",
            "coding": {"evidence": []},
            "reviews": reviews,
        }
        foundry_goal._record_usage(
            folder,
            {"coverage": "uncovered", "reason": "synthetic"},
            {"calls": []},
            outcome,
            context=round_manifest["delivery_context"],
        )
        foundry_goal._write(folder / "outcome.json", outcome)
        return outcome

    def _no_git(tree, *args):
        raise OSError("synthetic non-git tree")

    fake_owner = SimpleNamespace(
        _fact=_fact,
        _write=foundry_goal._write,
        _json_bytes=foundry_goal._json_bytes,
        _run=_fake_run,
        _git=_no_git,
    )

    result = goal_auto.run_owned(
        fake_owner,
        order,
        evidence_dir,
        Path("fake-codex"),
        {"model": "gemini-4-neon-high"},
        {
            "coding_launcher": "agy",
            "coding_model": "gemini-4-neon-high",
            "task_staffing": task_staffing,
        },
    )

    assert result["status"] == "candidate_verified"
    # Round 0: neon -> escalated after Round 0 -> Round 1: carbon -> sticky after Round 1 -> Round 2: carbon!
    assert observed_round_models == [
        "gemini-4-neon-high",
        "gemini-4-carbon-high",
        "gemini-4-carbon-high",
    ]

    r0_usage = json.loads((evidence_dir / "round-0" / "usage.json").read_bytes())
    assert r0_usage["tier_observation"]["tier"] == "neon"
    assert r0_usage["tier_observation"]["mode"] == "goal"
    assert r0_usage["tier_observation"]["trigger"] == "baseline_by_task_kind:small"
    assert r0_usage["tier_observation"]["round_outcome"]["status"] == "review_blocked"

    r1_usage = json.loads((evidence_dir / "round-1" / "usage.json").read_bytes())
    assert r1_usage["tier_observation"]["tier"] == "carbon"
    assert r1_usage["tier_observation"]["selection_source"] == "tier_escalation"
    assert r1_usage["tier_observation"]["from_model"] == "gemini-4-neon-high"
    assert r1_usage["tier_observation"]["trigger"] == "reviewer_guidance"

    r2_usage = json.loads((evidence_dir / "round-2" / "usage.json").read_bytes())
    assert r2_usage["tier_observation"]["tier"] == "carbon"
    assert r2_usage["tier_observation"]["round_outcome"]["status"] == "candidate_verified"

    root_usage = json.loads((evidence_dir / "usage.json").read_bytes())
    assert [row["tier"] for row in root_usage["tier_decisions"]] == ["neon", "carbon", "carbon"]
    assert root_usage["tier_decisions"][0]["escalation_after_round"]["model"] == "gemini-4-carbon-high"
    assert "escalation_after_round" not in root_usage["tier_decisions"][1]

    # round_reports and task_report (--foundry-usage) surface the tier telemetry cleanly.
    round_rows = result["delivery_report"]["round_reports"]
    assert [r["tier_observation"]["tier"] for r in round_rows] == ["neon", "carbon", "carbon"]

    full_report = goal_usage.task_report([evidence_dir])
    root_rec = next(r for r in full_report["records"] if r["kind"] == "automatic_root")
    assert [d["tier"] for d in root_rec["tier_decisions"]] == ["neon", "carbon", "carbon"]
