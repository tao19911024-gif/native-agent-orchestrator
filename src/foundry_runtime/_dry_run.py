"""Read-only full-pipeline dispatch preflight (`--dry-run`).

Performs zero paid model calls, zero lock acquisitions, zero intent journal writes,
and zero directory creations. Inspects order identity, workspace Git state,
executor/intent occupancy, CodeGraph index readiness, resolved staffing, and
native executable availability.
"""
from __future__ import annotations

import os
from pathlib import Path
import shutil
import sqlite3
from typing import Any

from ._codex_command import resolve_codex
from ._execution_intent import ExecutionIntent, IntentConflict
from ._foundry_project import _git as project_git
from ._task_identity import normalized_line
from .goal.contracts import FileFact


def _inspect_order(order_arg: str | None) -> tuple[dict[str, Any], list[str]]:
    if not order_arg:
        return {"path": None, "exists": False, "tag": None, "sha256": None}, ["missing --order"]
    candidate = Path(order_arg)
    if not candidate.is_file():
        return (
            {"path": str(candidate), "exists": False, "tag": None, "sha256": None},
            [f"order file does not exist: {candidate}"],
        )
    resolved = candidate.resolve(strict=True)
    fact = FileFact.from_path(resolved)
    tag = normalized_line(resolved)
    return (
        {"path": fact.path, "exists": True, "tag": tag, "sha256": fact.sha256},
        [],
    )


def _inspect_workspace(workspace: Path | None) -> tuple[dict[str, Any], list[str]]:
    if workspace is None:
        return {"path": None, "valid_git": False}, ["no target workspace resolved"]
    target = Path(workspace)
    if not target.is_dir():
        return {"path": str(target), "valid_git": False}, [f"workspace directory missing: {target}"]
    try:
        resolved = target.resolve(strict=True)
        head = project_git(resolved, "rev-parse", "HEAD")
        branch = project_git(resolved, "branch", "--show-current")
        porcelain = project_git(
            resolved,
            "-c",
            "core.quotePath=false",
            "status",
            "--porcelain=v1",
            "--untracked-files=all",
        )
        return (
            {
                "path": str(resolved),
                "valid_git": True,
                "head": head,
                "branch": branch,
                "clean": not bool(porcelain.strip()),
                "dirty_entry_count": len([line for line in porcelain.splitlines() if line.strip()]),
            },
            [],
        )
    except (OSError, ValueError) as exc:
        return {"path": str(target), "valid_git": False, "error": str(exc)}, [f"workspace git error: {exc}"]


def _inspect_occupancy(
    *,
    mode: str,
    workspace: Path | None,
    common_dir: Path | None,
    tag: str | None,
    recover_goal_dir: Path | None = None,
    source_verifier: Any = None,
) -> tuple[dict[str, Any], list[str]]:
    blockers: list[str] = []
    if workspace is None or not Path(workspace).is_dir():
        return {"status": "not_checked", "reason": "workspace unavailable"}, blockers
    wt = Path(workspace).resolve()
    lock_file = wt / ".pdcl-executor.lock"
    lock_present = lock_file.exists()

    if mode == "recovery" and recover_goal_dir is not None:
        goal_path = Path(recover_goal_dir)
        if not (goal_path / "manifest.json").is_file():
            blockers.append(f"recovery goal manifest missing: {goal_path / 'manifest.json'}")
            return {"status": "invalid_goal", "worktree_lock_present": lock_present}, blockers
        return {
            "status": "worktree_lock_present" if lock_present else "clear",
            "worktree_lock_present": lock_present,
            "goal_directory": str(goal_path.resolve()),
        }, blockers

    if mode in {"review", "analyze"}:
        return {
            "status": "clear",
            "worktree_lock_present": lock_present,
            "scope": f"{mode} does not acquire coding executor lease",
        }, blockers

    if common_dir is not None and tag:
        try:
            ExecutionIntent.check_goal_occupancy(
                common_dir,
                tag,
                wt,
                source_verifier=source_verifier,
            )
            return {"status": "clear", "worktree_lock_present": False}, blockers
        except IntentConflict as exc:
            blockers.append(f"occupancy conflict: {exc.args[0].splitlines()[0]}")
            return {
                "status": "occupied",
                "worktree_lock_present": lock_present,
                "reason": exc.args[0].splitlines()[0],
                "blocker": getattr(exc, "blocker", None),
            }, blockers

    if lock_present:
        blockers.append(f"worktree executor lock exists: {lock_file}")
        return {"status": "occupied", "worktree_lock_present": True}, blockers
    return {"status": "clear", "worktree_lock_present": False}, blockers


def _inspect_code_index(workspace: Path | None, project: Any) -> dict[str, Any]:
    raw_argv = os.environ.get("FOUNDRY_CODEGRAPH_ARGV")
    if not raw_argv and project is not None:
        launch_cfg = (getattr(project, "project", None) or {}).get("launch") or {}
        if "FOUNDRY_CODEGRAPH_ARGV" in launch_cfg:
            raw_argv = launch_cfg["FOUNDRY_CODEGRAPH_ARGV"]
    configured = bool(raw_argv)
    if workspace is None or not Path(workspace).is_dir():
        return {"configured": configured, "status": "workspace_unavailable"}
    db_path = Path(workspace).resolve() / ".codegraph" / "codegraph.db"
    if not db_path.is_file():
        return {
            "configured": configured,
            "status": "not_built" if configured else "not_configured",
            "database_path": str(db_path),
            "fallback": "scoped-direct-reads",
        }
    try:
        uri = db_path.as_uri() + "?mode=ro"
        with sqlite3.connect(uri, uri=True, timeout=2) as conn:
            row = conn.execute(
                "SELECT count(*) FROM sqlite_master WHERE type='table' AND name='files'"
            ).fetchone()
            has_files_table = bool(row and row[0])
        return {
            "configured": configured,
            "status": "database_present" if (configured and has_files_table) else "database_present_unconfigured" if has_files_table else "schema_missing",
            "database_path": str(db_path),
        }
    except sqlite3.Error as exc:
        return {
            "configured": configured,
            "status": "corrupt_or_locked",
            "database_path": str(db_path),
            "error": str(exc),
        }


def _probe_backend_readonly(backend: str) -> dict[str, Any]:
    """Read-only native client binary lookup (never copies or retains into sys.prefix)."""
    if backend == "codex":
        try:
            return {"available": True, "executable": resolve_codex()}
        except (OSError, ValueError) as exc:
            return {"available": False, "error": str(exc)}
    candidates = ("claude", "claude.cmd") if backend == "claude" else ("agy", "agy.cmd") if backend == "agy" else (backend,)
    for name in candidates:
        found = shutil.which(name)
        if found:
            return {"available": True, "executable": str(Path(found).resolve())}
    return {"available": False, "error": f"{backend} executable not found on PATH"}


def _inspect_executables(backends: set[str], explicit_analyst_exe: str | None = None) -> dict[str, dict[str, Any]]:
    results: dict[str, dict[str, Any]] = {}
    for backend in sorted(b for b in backends if b):
        results[backend] = _probe_backend_readonly(backend)
    if explicit_analyst_exe:
        exe_path = Path(explicit_analyst_exe)
        results["explicit_analyst_exe"] = {
            "available": exe_path.is_file(),
            "executable": str(exe_path.resolve()) if exe_path.is_file() else str(exe_path),
            **({} if exe_path.is_file() else {"error": f"analyst executable not found: {exe_path}"}),
        }
    return results


def build_dry_run_report(
    *,
    mode: str,
    order_arg: str | None,
    workspace: Path | None,
    project: Any = None,
    project_adapter: Any = None,
    launcher: str | None = None,
    staffing: dict[str, Any] | None = None,
    predicted_evidence: str | Path | None = None,
    recover_goal_dir: str | Path | None = None,
    recovery_plan: dict[str, Any] | None = None,
    explicit_analyst_exe: str | None = None,
    extra_blockers: list[str] | None = None,
    extra_checks: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Assemble a complete read-only preflight report without side effects."""
    blockers: list[str] = []
    order_info, order_blockers = _inspect_order(order_arg)
    blockers.extend(order_blockers)

    ws_info, ws_blockers = _inspect_workspace(workspace)
    blockers.extend(ws_blockers)
    if mode == "goal" and ws_info.get("valid_git") and not ws_info.get("clean"):
        blockers.append("new goal requires a clean worktree (uncommitted or untracked changes present)")
    if extra_blockers:
        blockers.extend(extra_blockers)

    common_dir: Path | None = None
    source_verifier = None
    if project is not None:
        common_dir = getattr(project, "common_dir", None)
        source_verifier = getattr(project, "recovery_source_verifier", None)
    elif project_adapter is not None and hasattr(project_adapter, "goal_authority"):
        try:
            authority = project_adapter.goal_authority()
            common_dir = getattr(authority, "common_dir", None)
            source_verifier = getattr(project_adapter, "recovery_source_verifier", None)
        except Exception:
            common_dir = None

    occ_info, occ_blockers = _inspect_occupancy(
        mode=mode,
        workspace=workspace,
        common_dir=common_dir,
        tag=order_info.get("tag"),
        recover_goal_dir=Path(recover_goal_dir) if recover_goal_dir else None,
        source_verifier=source_verifier,
    )
    blockers.extend(occ_blockers)

    if recovery_plan and recovery_plan.get("status") == "attention_required":
        blockers.append("recovery preflight reported attention_required")

    backends: set[str] = set()
    if launcher:
        from ._compute_selection import backend_for_launcher
        backends.add(backend_for_launcher(launcher))
    if staffing:
        for role_info in (staffing.get("roles") or {}).values():
            if isinstance(role_info, dict) and role_info.get("backend"):
                backends.add(role_info["backend"])
        for rev in staffing.get("reviewers") or []:
            if isinstance(rev, dict) and rev.get("backend"):
                backends.add(rev["backend"])
        mgr = staffing.get("manager")
        if isinstance(mgr, dict) and mgr.get("backend"):
            backends.add(mgr["backend"])

    executables = _inspect_executables(backends, explicit_analyst_exe=explicit_analyst_exe)
    if explicit_analyst_exe and not executables["explicit_analyst_exe"]["available"]:
        blockers.append(executables["explicit_analyst_exe"]["error"])

    return {
        "dry_run": True,
        "ready": len(blockers) == 0,
        "status": "ready" if not blockers else "blocked",
        "mode": mode,
        "launcher": launcher,
        "order": order_info,
        "workspace": ws_info,
        "occupancy": occ_info,
        "code_index": _inspect_code_index(workspace, project),
        "staffing": staffing,
        "native_executables": executables,
        "predicted_evidence": str(predicted_evidence) if predicted_evidence else None,
        **({"recovery_preflight": recovery_plan} if recovery_plan is not None else {}),
        **(extra_checks or {}),
        "blockers": blockers,
        "scope": "Read-only preflight inspection; no model calls, locks, intents, or files were created.",
    }
