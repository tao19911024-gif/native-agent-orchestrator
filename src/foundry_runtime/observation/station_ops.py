"""Read-only multi-worktree station dashboard (`foundry board`) and health check (`foundry doctor`).

Designed for multi-station descriptor catalogs (such as `anxinban-s1..s5` and
`pdcl2-b..h`), grouping shared `git_common_dir` intent scans once per repository
and bounding goal directory checks so historical archives are never crawled.
"""
from __future__ import annotations

import json
import os
from pathlib import Path
import shutil
import sqlite3
from typing import Any, Sequence

from .._dry_run import _probe_backend_readonly
from .._execution_intent import ExecutionIntent
from .._executor_lifecycle import process_identity_exited
from .._followup import status as goal_followup_status
from .._foundry_project import _git as project_git, inspect as inspect_descriptor, load as load_descriptor
from .._repository_observation import git as raw_git


def _norm_path(value: str | Path) -> str:
    try:
        return os.path.normcase(str(Path(value).resolve()))
    except OSError:
        return os.path.normcase(str(Path(value)))


def _discover_descriptor_paths(
    *,
    catalog: str | Path | None = None,
    project_configs: Sequence[str | Path] = (),
) -> list[Path]:
    paths: list[Path] = []
    seen: set[str] = set()
    for cfg in project_configs:
        target = Path(cfg)
        key = _norm_path(target)
        if key not in seen:
            seen.add(key)
            paths.append(target)
    if catalog is not None:
        cat_dir = Path(catalog)
        if not cat_dir.is_dir():
            raise ValueError(f"descriptor catalog directory does not exist: {cat_dir}")
        for entry in sorted(cat_dir.glob("*.json")):
            key = _norm_path(entry)
            if key not in seen:
                seen.add(key)
                paths.append(entry)
    if not paths:
        raise ValueError("supply --catalog DIRECTORY or at least one --project-config FILE")
    return paths


def _collect_unresolved_intents_by_common_dir(common_dir: Path) -> dict[str, list[dict[str, Any]]]:
    """Scan `<common_dir>/pdcl-dispatch/task-*/intents/*` once for unresolved attempts."""
    by_worktree: dict[str, list[dict[str, Any]]] = {}
    dispatch_root = common_dir / "pdcl-dispatch"
    if not dispatch_root.is_dir():
        return by_worktree
    from ..recovery import blocker_advice

    for task_dir in sorted(dispatch_root.glob("task-*")):
        task_key = task_dir.name.removeprefix("task-")
        intents_dir = task_dir / "intents"
        if not intents_dir.is_dir():
            continue
        for intent_path in sorted(intents_dir.iterdir()):
            if not intent_path.is_dir():
                continue
            try:
                if not any(intent_path.iterdir()):
                    continue
                record, _, _ = ExecutionIntent.read_history(intent_path, task_key=task_key)
                if record.get("state") not in {"starting", "active", "unknown"}:
                    continue
                frozen = record.get("frozen") or {}
                wt = frozen.get("worktree")
                if not wt:
                    continue
                owner = ExecutionIntent(common_dir, task_key, frozen, intent_id=record["intent_id"])
                if owner._completed_recovery(intent_path, record):
                    continue
                advice = None
                try:
                    advice = blocker_advice(intent_path, record)
                except Exception:
                    advice = None
                by_worktree.setdefault(_norm_path(wt), []).append(
                    {
                        "task": task_key,
                        "intent_id": record["intent_id"],
                        "attempt_id": record.get("attempt_id"),
                        "state": record["state"],
                        "launcher": record.get("launcher"),
                        "advice": advice,
                    }
                )
            except Exception as exc:
                by_worktree.setdefault("__errors__", []).append(
                    {"path": str(intent_path), "error": str(exc)}
                )
    return by_worktree


def _inspect_worktree_lock(workspace: Path) -> dict[str, Any]:
    lock_path = workspace / ".pdcl-executor.lock"
    if not lock_path.exists():
        return {"present": False, "state": "clear"}
    try:
        payload = json.loads(lock_path.read_text(encoding="utf-8"))
        if not isinstance(payload, dict):
            return {"present": True, "state": "unreadable_lock", "error": "lock file is not a JSON object"}
        owner_pid = payload.get("owner_pid") or payload.get("pid")
        owner_ct = payload.get("owner_creation_time")
        exited = None
        if isinstance(owner_pid, int) and owner_ct is not None:
            try:
                exited = process_identity_exited(owner_pid, owner_ct)
            except OSError:
                exited = None
        return {
            "present": True,
            "state": "stale_lock" if exited is True else "running" if exited is False else "unverified_lock",
            "tag": payload.get("tag"),
            "launcher": payload.get("launcher"),
            "attempt_id": payload.get("attempt_id"),
            "owner_pid": owner_pid,
        }
    except (OSError, ValueError, TypeError) as exc:
        return {"present": True, "state": "unreadable_lock", "error": str(exc)}


def _index_unfinished_goals_by_evidence_root(
    evidence_root: Path,
    *,
    scan_limit: int = 200,
) -> dict[str, list[dict[str, Any]]]:
    """Scan a shared or per-station `evidence_root` once and bucket unfinished goals by worktree."""
    by_worktree: dict[str, list[dict[str, Any]]] = {}
    if scan_limit <= 0 or not evidence_root.is_dir():
        return by_worktree
    from .._foundry_goal_auto import active_round

    candidates: list[tuple[float, Path]] = []
    try:
        for child in evidence_root.iterdir():
            if not child.is_dir():
                continue
            if child.name.startswith("goal-") and (child / "manifest.json").is_file():
                candidates.append((child.stat().st_mtime, child))
            else:
                for sub in child.glob("goal-*"):
                    if sub.is_dir() and (sub / "manifest.json").is_file():
                        candidates.append((sub.stat().st_mtime, sub))
    except OSError:
        return by_worktree

    candidates.sort(key=lambda pair: pair[0], reverse=True)
    for _, goal_dir in candidates[:scan_limit]:
        try:
            manifest = json.loads((goal_dir / "manifest.json").read_bytes())
            active_dir, active_manifest = (
                active_round(goal_dir, manifest)
                if manifest.get("mode") == "auto-amend"
                else (goal_dir, manifest)
            )
            wt = manifest.get("worktree") or active_manifest.get("worktree")
            if not wt:
                continue
            outcome_path = active_dir / "outcome.json"
            if not outcome_path.is_file() and (goal_dir / "outcome.json").is_file():
                outcome_path = goal_dir / "outcome.json"
            outcome = json.loads(outcome_path.read_bytes()) if outcome_path.is_file() else None
            outcome_status = outcome.get("status") if isinstance(outcome, dict) else None
            if outcome_status in {"candidate_verified", "artifacts_delivered", "review_recorded"}:
                continue
            next_action = None
            next_invocation = None
            waiting_for = None
            try:
                summary = goal_followup_status(goal_dir)["summary"]
                next_action = summary.get("next_action")
                next_invocation = summary.get("next_invocation")
                waiting_for = summary.get("waiting_for")
            except Exception:
                pass
            by_worktree.setdefault(_norm_path(wt), []).append(
                {
                    "goal": str(goal_dir.resolve()),
                    "tag": manifest.get("tag") or active_manifest.get("tag"),
                    "run_id": manifest.get("run_id") or active_manifest.get("run_id"),
                    "manager_phase": active_manifest.get("manager_phase"),
                    "outcome_status": outcome_status or "in_progress",
                    "waiting_for": waiting_for,
                    "next_action": next_action,
                    "next_invocation": next_invocation,
                }
            )
        except Exception:
            continue
    return by_worktree


def inspect_station_board(
    *,
    catalog: str | Path | None = None,
    project_configs: Sequence[str | Path] = (),
    max_recent_goals: int = 20,
) -> dict[str, Any]:
    """Build a multi-worktree operational status board across selected descriptors."""
    descriptor_paths = _discover_descriptor_paths(catalog=catalog, project_configs=project_configs)
    intent_cache: dict[str, dict[str, list[dict[str, Any]]]] = {}
    goals_cache: dict[str, dict[str, list[dict[str, Any]]]] = {}
    scan_limit = max(max_recent_goals * max(1, len(descriptor_paths)), max_recent_goals)
    stations: list[dict[str, Any]] = []

    for desc_path in descriptor_paths:
        station_name = desc_path.stem
        try:
            project = load_descriptor(desc_path)
        except (OSError, ValueError) as exc:
            stations.append(
                {
                    "station": station_name,
                    "descriptor": str(desc_path),
                    "station_state": "invalid_descriptor",
                    "error": str(exc),
                }
            )
            continue

        workspace = Path(project["workspace"])
        common_dir = Path(project["git_common_dir"])
        evidence_root = Path(project["evidence_root"])
        ws_norm = _norm_path(workspace)

        if not workspace.is_dir():
            stations.append(
                {
                    "station": station_name,
                    "descriptor": str(desc_path.resolve()),
                    "project_id": project["project_id"],
                    "workspace": str(workspace),
                    "station_state": "workspace_missing",
                }
            )
            continue

        common_key = _norm_path(common_dir)
        if common_key not in intent_cache:
            intent_cache[common_key] = _collect_unresolved_intents_by_common_dir(common_dir)
        unresolved_intents = intent_cache[common_key].get(ws_norm, [])
        journal_errors = intent_cache[common_key].get("__errors__", [])

        try:
            branch = project_git(workspace, "branch", "--show-current")
            head = project_git(workspace, "rev-parse", "--short=12", "HEAD")
            porcelain = project_git(
                workspace,
                "-c",
                "core.quotePath=false",
                "status",
                "--porcelain=v1",
                "--untracked-files=all",
            )
            clean = not bool(porcelain.strip())
        except (OSError, ValueError) as exc:
            branch, head, clean = None, None, None
            git_error = str(exc)
        else:
            git_error = None

        lock_info = _inspect_worktree_lock(workspace)
        ev_key = _norm_path(evidence_root)
        if ev_key not in goals_cache:
            goals_cache[ev_key] = _index_unfinished_goals_by_evidence_root(
                evidence_root,
                scan_limit=scan_limit,
            )
        active_goals = goals_cache[ev_key].get(ws_norm, [])[: max(0, max_recent_goals)]

        if git_error or journal_errors:
            station_state = "attention_required"
        elif lock_info["state"] == "running" or any(
            g["outcome_status"] == "in_progress" and g.get("waiting_for") in {"worker", "coordinator", "controller", "provider_capacity"}
            for g in active_goals
        ):
            station_state = (
                "quota_blocked"
                if any(g.get("waiting_for") == "provider_capacity" for g in active_goals)
                else "running"
            )
        elif any(g["outcome_status"] == "awaiting_input" or g["manager_phase"] == "awaiting_input" for g in active_goals):
            station_state = "awaiting_input"
        elif lock_info["state"] in {"stale_lock", "unreadable_lock", "unverified_lock"} or unresolved_intents or active_goals:
            station_state = "attention_required"
        else:
            station_state = "idle"

        stations.append(
            {
                "station": station_name,
                "descriptor": str(desc_path.resolve()),
                "project_id": project["project_id"],
                "workspace": str(workspace),
                "branch": branch,
                "head": head,
                "clean": clean,
                **({"git_error": git_error} if git_error else {}),
                **({"journal_errors": journal_errors} if journal_errors else {}),
                "default_provider": project.get("default_provider"),
                "station_state": station_state,
                "lock": lock_info,
                "unresolved_intents": unresolved_intents,
                "unfinished_goals": active_goals,
            }
        )

    counts: dict[str, int] = {}
    for row in stations:
        state = row["station_state"]
        counts[state] = counts.get(state, 0) + 1

    return {
        "status": "board_ready",
        "catalog": str(Path(catalog).resolve()) if catalog is not None else None,
        "station_count": len(stations),
        "state_counts": counts,
        "stations": stations,
        "read_only": True,
    }


def format_board_table(board: dict[str, Any]) -> str:
    """Render a compact terminal table for `foundry board --table`."""
    headers = ("STATION", "STATE", "BRANCH", "CLEAN", "LOCK", "INTENTS", "GOALS", "WORKSPACE")
    rows: list[tuple[str, ...]] = []
    for item in board.get("stations", []):
        rows.append(
            (
                str(item.get("station", "")),
                str(item.get("station_state", "")),
                str(item.get("branch") or "-"),
                "yes" if item.get("clean") is True else "no" if item.get("clean") is False else "-",
                str((item.get("lock") or {}).get("state", "-")),
                str(len(item.get("unresolved_intents") or ())),
                str(len(item.get("unfinished_goals") or ())),
                str(item.get("workspace") or item.get("descriptor", "")),
            )
        )
    widths = [max(len(headers[i]), *(len(r[i]) for r in rows)) if rows else len(headers[i]) for i in range(len(headers))]
    lines = [
        "  ".join(headers[i].ljust(widths[i]) for i in range(len(headers))),
        "  ".join("-" * widths[i] for i in range(len(headers))),
    ]
    for r in rows:
        lines.append("  ".join(r[i].ljust(widths[i]) for i in range(len(headers))))
    lines.append(
        f"\nTotal stations: {board.get('station_count', 0)} | Summary: {json.dumps(board.get('state_counts', {}), sort_keys=True)}"
    )
    return "\n".join(lines)


def _disk_free_info(target_path: Path) -> dict[str, Any]:
    probe = target_path
    while not probe.exists() and probe.parent != probe:
        probe = probe.parent
    if not probe.exists():
        return {"path": str(target_path), "reachable": False}
    try:
        usage = shutil.disk_usage(probe)
        return {
            "path": str(target_path),
            "reachable": True,
            "free_bytes": usage.free,
            "free_gib": round(usage.free / (1024**3), 2),
        }
    except OSError as exc:
        return {"path": str(target_path), "reachable": False, "error": str(exc)}


def _check_station_codegraph(workspace: Path, project: dict[str, Any]) -> dict[str, Any]:
    launch = project.get("launch") or {}
    argv = launch.get("FOUNDRY_CODEGRAPH_ARGV")
    if not argv and project.get("git_common_dir"):
        defaults_path = Path(project["git_common_dir"]) / "pdcl-dispatch" / "launch-defaults.json"
        if defaults_path.is_file():
            try:
                shared = json.loads(defaults_path.read_bytes())
                if isinstance(shared, dict) and isinstance(shared.get("launch"), dict):
                    argv = shared["launch"].get("FOUNDRY_CODEGRAPH_ARGV")
            except (OSError, ValueError):
                argv = None
    if not argv:
        env_raw = os.environ.get("FOUNDRY_CODEGRAPH_ARGV")
        if env_raw:
            try:
                argv = json.loads(env_raw)
            except ValueError:
                argv = None
    if not argv or not isinstance(argv, list):
        return {"status": "not_configured", "severity": "info"}

    exe_path = Path(argv[0])
    exe_exists = exe_path.is_file() or bool(shutil.which(str(argv[0])))
    if not exe_exists:
        return {
            "status": "binary_missing",
            "severity": "warning",
            "executable": str(argv[0]),
        }

    ignore_run = raw_git(["check-ignore", "-q", "--", ".codegraph/codegraph.db"], workspace, timeout=5)
    gitignored = ignore_run.returncode == 0

    db_path = workspace / ".codegraph" / "codegraph.db"
    if not db_path.is_file():
        return {
            "status": "not_built",
            "severity": "warning",
            "gitignored": gitignored,
            "database_path": str(db_path),
        }

    try:
        uri = db_path.as_uri() + "?mode=ro"
        with sqlite3.connect(uri, uri=True, timeout=2) as conn:
            row = conn.execute(
                "SELECT count(*) FROM sqlite_master WHERE type='table' AND name='files'"
            ).fetchone()
            valid_schema = bool(row and row[0])
    except sqlite3.Error as exc:
        return {
            "status": "corrupt_database",
            "severity": "warning",
            "gitignored": gitignored,
            "database_path": str(db_path),
            "error": str(exc),
        }

    if not valid_schema:
        return {"status": "schema_missing", "severity": "warning", "gitignored": gitignored}
    if not gitignored:
        return {"status": "not_gitignored", "severity": "warning", "database_path": str(db_path)}
    return {"status": "healthy", "severity": "ok", "gitignored": True, "database_path": str(db_path)}


def run_station_doctor(
    *,
    catalog: str | Path | None = None,
    project_configs: Sequence[str | Path] = (),
) -> dict[str, Any]:
    """Run non-destructive health diagnostics across one or more station descriptors."""
    descriptor_paths = _discover_descriptor_paths(catalog=catalog, project_configs=project_configs)
    native_clients = {
        "codex": _probe_backend_readonly("codex"),
        "claude": _probe_backend_readonly("claude"),
    }
    intent_cache: dict[str, dict[str, list[dict[str, Any]]]] = {}
    reports: list[dict[str, Any]] = []

    for desc_path in descriptor_paths:
        station_name = desc_path.stem
        errors: list[str] = []
        warnings: list[str] = []
        try:
            project = load_descriptor(desc_path)
        except (OSError, ValueError) as exc:
            reports.append(
                {
                    "station": station_name,
                    "descriptor": str(desc_path),
                    "verdict": "unhealthy",
                    "errors": [f"invalid descriptor: {exc}"],
                    "warnings": [],
                }
            )
            continue

        workspace = Path(project["workspace"])
        if not workspace.is_dir():
            reports.append(
                {
                    "station": station_name,
                    "descriptor": str(desc_path.resolve()),
                    "workspace": str(workspace),
                    "verdict": "unhealthy",
                    "errors": [f"workspace directory does not exist: {workspace}"],
                    "warnings": [],
                }
            )
            continue

        try:
            inspected = inspect_descriptor(project)
        except (OSError, ValueError) as exc:
            reports.append(
                {
                    "station": station_name,
                    "descriptor": str(desc_path.resolve()),
                    "workspace": str(workspace),
                    "verdict": "unhealthy",
                    "errors": [f"git inspection failed: {exc}"],
                    "warnings": [],
                }
            )
            continue

        if not inspected["identity_matches"]:
            errors.append(f"git identity mismatch on fields: {', '.join(inspected['identity_mismatches'])}")

        missing_rules = [r["reference"] for r in inspected["rule_sources"] if not r["exists"]]
        if missing_rules:
            errors.append(f"missing rule_sources: {', '.join(missing_rules)}")

        preflight_argv = (project.get("execution") or {}).get("preflight_argv") or []
        preflight_check: dict[str, Any] = {"configured": bool(preflight_argv), "status": "not_configured"}
        if preflight_argv:
            exe = Path(preflight_argv[0])
            if exe.is_file() or shutil.which(str(preflight_argv[0])):
                preflight_check["status"] = "ok"
            else:
                preflight_check["status"] = "missing_executable"
                errors.append(f"preflight executable missing: {preflight_argv[0]}")

        cg_check = _check_station_codegraph(workspace, project)
        if cg_check["severity"] == "warning":
            warnings.append(f"codegraph: {cg_check['status']}")

        default_provider = project.get("default_provider")
        if default_provider and not native_clients.get(default_provider, {}).get("available"):
            warnings.append(f"default_provider '{default_provider}' binary is not available on PATH")

        lock_info = _inspect_worktree_lock(workspace)
        if lock_info["state"] in {"stale_lock", "unreadable_lock"}:
            errors.append(f"worktree lock requires cleanup: {lock_info['state']}")
        elif lock_info["state"] == "running":
            warnings.append("worktree currently holds a running executor lock")

        common_dir = Path(project["git_common_dir"])
        common_key = _norm_path(common_dir)
        if common_key not in intent_cache:
            intent_cache[common_key] = _collect_unresolved_intents_by_common_dir(common_dir)
        unresolved = intent_cache[common_key].get(_norm_path(workspace), [])
        journal_errs = intent_cache[common_key].get("__errors__", [])
        if unresolved:
            warnings.append(f"{len(unresolved)} unresolved execution intent(s) recorded for this worktree")
        if journal_errs:
            errors.append(f"{len(journal_errs)} unreadable execution intent journal(s) in git_common_dir")

        storage = {
            "workspace": _disk_free_info(workspace),
            "evidence_root": _disk_free_info(Path(project["evidence_root"])),
        }
        if project.get("default_disposable_scratch_root"):
            storage["scratch_root"] = _disk_free_info(Path(project["default_disposable_scratch_root"]))
        for label, vol in storage.items():
            if not vol["reachable"]:
                warnings.append(f"{label} volume is currently unreachable: {vol['path']}")
            elif vol.get("free_bytes", 10**12) < 512 * 1024 * 1024:
                warnings.append(f"{label} volume has less than 512 MiB free ({vol.get('free_gib')} GiB)")

        verdict = "unhealthy" if errors else "degraded" if warnings else "healthy"
        reports.append(
            {
                "station": station_name,
                "descriptor": str(desc_path.resolve()),
                "workspace": str(workspace),
                "verdict": verdict,
                "identity_matches": inspected["identity_matches"],
                "preflight": preflight_check,
                "codegraph": cg_check,
                "lock": lock_info,
                "unresolved_intent_count": len(unresolved),
                "storage": storage,
                "errors": errors,
                "warnings": warnings,
            }
        )

    overall = (
        "unhealthy"
        if any(r["verdict"] == "unhealthy" for r in reports)
        else "degraded"
        if any(r["verdict"] == "degraded" for r in reports)
        else "healthy"
    )
    return {
        "status": overall,
        "station_count": len(reports),
        "native_clients": native_clients,
        "stations": reports,
        "read_only": True,
    }


def format_doctor_table(report: dict[str, Any]) -> str:
    """Render a compact terminal summary table for `foundry doctor --table`."""
    headers = ("STATION", "VERDICT", "CODEGRAPH", "LOCK", "ERRORS", "WARNINGS", "WORKSPACE")
    rows: list[tuple[str, ...]] = []
    for item in report.get("stations", []):
        rows.append(
            (
                str(item.get("station", "")),
                str(item.get("verdict", "")),
                str((item.get("codegraph") or {}).get("status", "-")),
                str((item.get("lock") or {}).get("state", "-")),
                str(len(item.get("errors") or ())),
                str(len(item.get("warnings") or ())),
                str(item.get("workspace") or item.get("descriptor", "")),
            )
        )
    widths = [max(len(headers[i]), *(len(r[i]) for r in rows)) if rows else len(headers[i]) for i in range(len(headers))]
    lines = [
        "  ".join(headers[i].ljust(widths[i]) for i in range(len(headers))),
        "  ".join("-" * widths[i] for i in range(len(headers))),
    ]
    for r in rows:
        lines.append("  ".join(r[i].ljust(widths[i]) for i in range(len(headers))))
    lines.append(f"\nOverall doctor status: {report.get('status')} ({report.get('station_count', 0)} station(s))")
    return "\n".join(lines)
