"""Tests for Phase 4 subcommand CLI routing, legacy flag parity, and `--dry-run` preflight."""
from __future__ import annotations

import json

import pytest

# `offline` activates the autouse snapshot-catalogue fixture.
from test_installed_runtime import external, offline  # noqa: F401
from foundry_runtime._subcommands import is_subcommand_invocation, translate_subcommand
from foundry_runtime.cli import main


def test_subcommand_detection_and_strict_option_isolation():
    assert is_subcommand_invocation(["run", "--order", "TASK1.md"]) is True
    assert is_subcommand_invocation(["--foundry-goal", "--order", "TASK1.md"]) is False
    assert is_subcommand_invocation([]) is False

    translated = translate_subcommand(
        [
            "run",
            "--project-config",
            "proj.json",
            "--order",
            "TASK1.md",
            "--task-kind",
            "small",
            "--no-disposable-scratch",
            "--dry-run",
        ]
    )
    assert "--foundry-goal" in translated
    assert "--no-disposable-scratch" in translated
    assert "--dry-run" in translated

    # Passing recovery-only flags to `foundry run` must be rejected by `foundry run`'s parser.
    with pytest.raises(SystemExit) as exc_info:
        translate_subcommand(["run", "--order", "TASK1.md", "--recover-goal", "some-dir"])
    assert exc_info.value.code == 2

    # `foundry cancel` translates cleanly to `--cancel-goal` and `--cancel-reason`.
    assert translate_subcommand(["cancel", "--goal", "gdir", "--reason", "operator stop"]) == [
        "--cancel-goal",
        "gdir",
        "--cancel-reason",
        "operator stop",
    ]

    # App-server policy flags (including empty retry list) forward losslessly on `run` and `amend`.
    run_with_policy = translate_subcommand(
        [
            "run",
            "--order",
            "TASK1.md",
            "--launcher",
            "app-server",
            "--app-server-overall-seconds",
            "30",
            "--app-server-capacity-retry-seconds",
        ]
    )
    assert "--app-server-overall-seconds" in run_with_policy
    assert "30.0" in run_with_policy
    assert run_with_policy[-1] == "--app-server-capacity-retry-seconds"


def test_foundry_run_dry_run_inspects_without_creating_files_or_locks(
    external, tmp_path, capsys, monkeypatch  # noqa: F811
):
    tree, scope, order, launches = external
    predicted_goal = tmp_path / "uncreated-goal-dir"
    # Even if FOUNDRY_HOSTED_DIRECTORY is set in the shell, --dry-run must NOT submit hosted work.
    monkeypatch.setenv("FOUNDRY_HOSTED_DIRECTORY", str(tmp_path / "hosted-should-not-exist"))

    rc = main(
        [
            "run",
            "--project-config",
            str(scope.path),
            "--order",
            str(order),
            "--task-kind",
            "small",
            "--launcher",
            "exec",
            "--goal-evidence",
            str(predicted_goal),
            "--dry-run",
        ]
    )
    captured = capsys.readouterr()
    assert rc == 0, captured.err
    report = json.loads(captured.out)
    assert report["dry_run"] is True
    assert report["ready"] is True
    assert report["mode"] == "goal"
    assert report["order"]["tag"] == "TASK1"
    assert report["workspace"]["clean"] is True
    assert report["occupancy"]["status"] == "clear"
    assert report["staffing"]["task_kind"] == "small"
    assert report["predicted_evidence"] == str(predicted_goal.resolve())
    assert launches == []
    assert not predicted_goal.exists()
    assert not (tree / ".pdcl-executor.lock").exists()
    assert not (tmp_path / "hosted-should-not-exist").exists()


def test_dry_run_detects_worktree_lock_occupancy_and_returns_blocked(
    external, capsys  # noqa: F811
):
    tree, scope, order, _ = external
    lock_file = tree / ".pdcl-executor.lock"
    lock_file.write_text('{"tag": "TASK1"}', encoding="utf-8")
    try:
        rc = main(
            [
                "--project-config",
                str(scope.path),
                "--order",
                str(order),
                "--foundry-goal",
                "--dry-run",
            ]
        )
        captured = capsys.readouterr()
        assert rc == 2
        report = json.loads(captured.out)
        assert report["ready"] is False
        assert report["status"] == "blocked"
        assert report["occupancy"]["status"] == "occupied"
        assert any("occupancy conflict" in b for b in report["blockers"])
    finally:
        lock_file.unlink(missing_ok=True)


def test_status_and_usage_subcommands_parity_with_legacy_flags(
    external, capsys  # noqa: F811
):
    _, scope, _, _ = external
    rc = main(["status", "--project-config", str(scope.path)])
    out_sub = json.loads(capsys.readouterr().out)
    assert rc == 0

    rc_legacy = main(["--foundry-project", "status", "--project-config", str(scope.path)])
    out_legacy = json.loads(capsys.readouterr().out)
    assert rc_legacy == 0
    assert out_sub == out_legacy


def test_dry_run_rejects_explicit_hosted_or_cancel_combinations(external):  # noqa: F811
    _, scope, order, _ = external
    with pytest.raises(SystemExit) as exc1:
        main(["run", "--project-config", str(scope.path), "--order", str(order), "--hosted", "hdir", "--dry-run"])
    assert exc1.value.code == 2

    with pytest.raises(SystemExit) as exc2:
        main(["--cancel-goal", "gdir", "--cancel-reason", "stop", "--dry-run"])
    assert exc2.value.code == 2
