"""Tests for Phase 5 `foundry board` multi-worktree dashboard and `foundry doctor` diagnostics."""
from __future__ import annotations

import json
import sqlite3
import subprocess

# `offline` activates the autouse snapshot-catalogue fixture.
from test_installed_runtime import git, offline  # noqa: F401
from foundry_runtime import _foundry_project as project
from foundry_runtime.cli import main


def _create_multi_worktree_catalog(tmp_path):
    """Create a main Git repo + secondary worktree sharing one git_common_dir & evidence_root."""
    repo_main = tmp_path / "repo-main"
    repo_main.mkdir()
    git(repo_main, "init", "-q")
    git(repo_main, "config", "user.name", "fixture")
    git(repo_main, "config", "user.email", "fixture@example.invalid")
    (repo_main / "AGENTS.md").write_text("Repository rules.\n", encoding="utf-8")
    (repo_main / ".gitignore").write_text("/.codegraph/\n", encoding="utf-8")
    git(repo_main, "add", ".")
    git(repo_main, "commit", "-qm", "initial")

    wt_b = tmp_path / "repo-wt-b"
    subprocess.run(
        ["git", "-C", str(repo_main), "worktree", "add", "-q", "-b", "feat/station-b", str(wt_b)],
        check=True,
    )

    shared_evidence = tmp_path / "shared-evidence"
    catalog_dir = tmp_path / "catalog"
    catalog_dir.mkdir()

    for name, tree in (("proj-main", repo_main), ("proj-b", wt_b)):
        cfg_path = catalog_dir / f"{name}.json"
        reg = project.register(tree, cfg_path)["project"]
        reg["evidence_root"] = str(shared_evidence)
        reg["execution"] = {"owner": "foundry", "preflight_argv": []}
        cfg_path.write_text(json.dumps(reg, indent=2), encoding="utf-8")

    return catalog_dir, repo_main, wt_b, shared_evidence


def test_foundry_board_aggregates_shared_worktree_stations_and_paused_goals(tmp_path, capsys):
    catalog_dir, repo_main, wt_b, shared_evidence = _create_multi_worktree_catalog(tmp_path)

    # Put an awaiting_input goal bound ONLY to `wt_b` inside `shared_evidence`.
    goal_dir = shared_evidence / "TASK9" / "goal-001"
    goal_dir.mkdir(parents=True)
    order_file = tmp_path / "TASK9.md"
    order_file.write_text("Task 9\n", encoding="utf-8")
    (goal_dir / "manifest.json").write_text(
        json.dumps(
            {
                "schema_version": 1,
                "run_id": "run-task9",
                "tag": "TASK9",
                "worktree": str(wt_b.resolve()),
                "manager_phase": "awaiting_input",
                "order": {"path": str(order_file), "sha256": "a" * 64},
            }
        ),
        encoding="utf-8",
    )
    (goal_dir / "outcome.json").write_text(
        json.dumps({"status": "awaiting_input", "reason": "Need operator decision"}),
        encoding="utf-8",
    )

    rc = main(["board", "--catalog", str(catalog_dir)])
    assert rc == 0
    board = json.loads(capsys.readouterr().out)
    assert board["station_count"] == 2
    by_name = {row["station"]: row for row in board["stations"]}

    # Main station must stay `idle` (not polluted by wt_b's goal in shared_evidence!).
    assert by_name["proj-main"]["station_state"] == "idle"
    assert by_name["proj-main"]["unfinished_goals"] == []

    # Station B must surface `awaiting_input` and exactly 1 unfinished goal.
    assert by_name["proj-b"]["station_state"] == "awaiting_input"
    assert len(by_name["proj-b"]["unfinished_goals"]) == 1
    assert by_name["proj-b"]["unfinished_goals"][0]["tag"] == "TASK9"

    # Verify `--table` human-readable rendering.
    rc_table = main(["board", "--catalog", str(catalog_dir), "--table"])
    table_text = capsys.readouterr().out
    assert rc_table == 0
    assert "STATION" in table_text and "proj-main" in table_text and "awaiting_input" in table_text

    # Malformed non-object JSON lock on `proj-main` must report `attention_required` cleanly without crashing.
    bad_lock = repo_main / ".pdcl-executor.lock"
    bad_lock.write_text('["not", "an", "object"]', encoding="utf-8")
    try:
        assert main(["board", "--catalog", str(catalog_dir)]) == 0
        board_bad_lock = json.loads(capsys.readouterr().out)
        main_row = next(r for r in board_bad_lock["stations"] if r["station"] == "proj-main")
        assert main_row["lock"]["state"] == "unreadable_lock"
        assert main_row["station_state"] == "attention_required"
    finally:
        bad_lock.unlink(missing_ok=True)


def test_foundry_doctor_verifies_healthy_codegraph_and_detects_missing_rules(tmp_path, capsys):
    import sys

    catalog_dir, repo_main, wt_b, _ = _create_multi_worktree_catalog(tmp_path)

    # Configure valid CodeGraph SQLite DB on `proj-main`.
    cg_dir = repo_main / ".codegraph"
    cg_dir.mkdir()
    with sqlite3.connect(cg_dir / "codegraph.db") as conn:
        conn.execute("CREATE TABLE files (path TEXT, content_hash TEXT)")
    main_cfg = catalog_dir / "proj-main.json"
    main_data = json.loads(main_cfg.read_text(encoding="utf-8"))
    main_data["launch"] = {"FOUNDRY_CODEGRAPH_ARGV": [sys.executable, "-V"]}
    main_cfg.write_text(json.dumps(main_data, indent=2), encoding="utf-8")

    rc = main(["doctor", "--project-config", str(main_cfg)])
    assert rc == 0
    report = json.loads(capsys.readouterr().out)
    assert report["status"] == "healthy"
    assert report["stations"][0]["codegraph"]["status"] == "healthy"

    # Break rule_sources on `wt_b` -> doctor must report `unhealthy` and return exit code 2.
    (wt_b / "AGENTS.md").unlink()
    rc_bad = main(["doctor", "--catalog", str(catalog_dir)])
    bad_report = json.loads(capsys.readouterr().out)
    assert rc_bad == 2
    assert bad_report["status"] == "unhealthy"
    by_name = {r["station"]: r for r in bad_report["stations"]}
    assert by_name["proj-main"]["verdict"] == "healthy"
    assert by_name["proj-b"]["verdict"] == "unhealthy"
    assert any("AGENTS.md" in err for err in by_name["proj-b"]["errors"])
