"""Modern subcommand CLI router with lossless translation to Foundry's execution core.

Provides ergonomic subcommands (`run`, `recover`, `amend`, `review`, `analyze`,
`status`, `usage`, `cancel`) with focused per-subcommand `--help` and strict
option isolation, while keeping all legacy flat `--flag` invocations 100% intact.
"""
from __future__ import annotations

import argparse
import json
import sys
from typing import Sequence

from ._app_server_policy import add_policy_arguments
from ._compute_selection import GOAL_PROFILES, MANAGER_PROFILES, REVIEW_PROFILES, TASK_KINDS

CORE_SUBCOMMANDS = frozenset(
    {"run", "recover", "amend", "review", "analyze", "status", "usage", "cancel"}
)
DIRECT_SUBCOMMANDS = frozenset({"board", "doctor"})

SUBCOMMAND_EPILOG = """Subcommands (run `foundry <subcommand> --help` for focused options):
  run       Execute a new goal through coding, checks, and dual independent review
  recover   Recover or answer an unfinished/interrupted goal in its recorded session
  amend     Continue a completed BLOCK/PASS review outcome with corrections
  review    Run dual independent review on an existing committed Git range
  analyze   Inspect a target repository and propose structured work packages
  status    Inspect read-only status of a goal, dispatch package, hosted launch, or project
  usage     Read reconciled token usage and delivery baseline reports
  cancel    Stop and close an active goal-bound execution while retaining evidence
  board     Aggregate live multi-worktree station status across a descriptor catalog
  doctor    Run non-destructive station health, binary, lock, and CodeGraph checks
"""


def _print_json_safe(payload: dict) -> None:
    encoding = getattr(sys.stdout, "encoding", None)
    ensure_ascii = bool(encoding and not encoding.lower().replace("-", "").startswith("utf"))
    print(json.dumps(payload, ensure_ascii=ensure_ascii, indent=2, sort_keys=True))


def is_subcommand_invocation(argv: Sequence[str]) -> bool:
    return bool(argv) and argv[0] in CORE_SUBCOMMANDS


def is_direct_subcommand_invocation(argv: Sequence[str]) -> bool:
    return bool(argv) and argv[0] in DIRECT_SUBCOMMANDS


def handle_direct_subcommand(argv: Sequence[str]) -> int | None:
    """Execute read-only multi-station subcommands (`board` / `doctor`) directly."""
    if not is_direct_subcommand_invocation(argv):
        return None
    subcmd = argv[0]
    rest = list(argv[1:])

    if subcmd == "board":
        ap = argparse.ArgumentParser(
            prog="foundry board",
            description="Aggregate live multi-worktree station status across a descriptor catalog.",
        )
        ap.add_argument("--catalog", help="directory of foundry-project-1 *.json descriptors")
        ap.add_argument(
            "--project-config",
            action="append",
            default=[],
            help="individual foundry-project-1 descriptor file (repeatable)",
        )
        ap.add_argument(
            "--max-recent-goals",
            type=int,
            default=20,
            help="maximum recent goal directories inspected per evidence root (default: 20)",
        )
        ap.add_argument("--table", action="store_true", help="render human-readable aligned terminal table")
        ns = ap.parse_args(rest)
        if not ns.catalog and not ns.project_config:
            ap.error("supply --catalog DIRECTORY and/or --project-config FILE")
        from .observation.station_ops import format_board_table, inspect_station_board

        try:
            report = inspect_station_board(
                catalog=ns.catalog,
                project_configs=ns.project_config,
                max_recent_goals=ns.max_recent_goals,
            )
        except (OSError, ValueError) as exc:
            ap.error(str(exc))
        if ns.table:
            print(format_board_table(report))
        else:
            _print_json_safe(report)
        return 0

    if subcmd == "doctor":
        ap = argparse.ArgumentParser(
            prog="foundry doctor",
            description="Run non-destructive station health, binary, lock, CodeGraph, and storage checks.",
        )
        ap.add_argument("--catalog", help="directory of foundry-project-1 *.json descriptors")
        ap.add_argument(
            "--project-config",
            action="append",
            default=[],
            help="individual foundry-project-1 descriptor file (repeatable)",
        )
        ap.add_argument("--table", action="store_true", help="render human-readable aligned terminal table")
        ns = ap.parse_args(rest)
        if not ns.catalog and not ns.project_config:
            ap.error("supply --catalog DIRECTORY and/or --project-config FILE")
        from .observation.station_ops import format_doctor_table, run_station_doctor

        try:
            report = run_station_doctor(
                catalog=ns.catalog,
                project_configs=ns.project_config,
            )
        except (OSError, ValueError) as exc:
            ap.error(str(exc))
        if ns.table:
            print(format_doctor_table(report))
        else:
            _print_json_safe(report)
        return 2 if report["status"] == "unhealthy" else 0

    return None


def _add_project_inputs(parser: argparse.ArgumentParser, *, include_worktree: bool = False) -> None:
    parser.add_argument("--project-config", help="path to foundry-project-1 JSON descriptor")
    if include_worktree:
        parser.add_argument("--worktree", help="target Git worktree path")
    parser.add_argument("--project-preflight-input", metavar="JSON_FILE", help="project preflight JSON input")
    parser.add_argument(
        "--project-resume-preflight-input",
        metavar="JSON_FILE",
        help="project resume preflight JSON input",
    )


def _forward_project_inputs(ns: argparse.Namespace, out: list[str]) -> None:
    if getattr(ns, "project_config", None):
        out += ["--project-config", ns.project_config]
    if getattr(ns, "worktree", None):
        out += ["--worktree", ns.worktree]
    if getattr(ns, "project_preflight_input", None):
        out += ["--project-preflight-input", ns.project_preflight_input]
    if getattr(ns, "project_resume_preflight_input", None):
        out += ["--project-resume-preflight-input", ns.project_resume_preflight_input]


def _forward_policy_inputs(ns: argparse.Namespace, out: list[str]) -> None:
    for attr, flag in (
        ("app_server_inactivity_seconds", "--app-server-inactivity-seconds"),
        ("app_server_overall_seconds", "--app-server-overall-seconds"),
        ("app_server_rpc_seconds", "--app-server-rpc-seconds"),
        ("app_server_interrupt_grace_seconds", "--app-server-interrupt-grace-seconds"),
    ):
        val = getattr(ns, attr, None)
        if val is not None:
            out += [flag, str(val)]
    retries = getattr(ns, "app_server_capacity_retry_seconds", None)
    if retries is not None:
        out.append("--app-server-capacity-retry-seconds")
        out.extend(str(item) for item in retries)


def translate_subcommand(argv: Sequence[str], *, allow_adapter_flags: bool = False) -> list[str]:
    """Validate a subcommand invocation and return canonical `cli.main` arguments."""
    subcmd = argv[0]
    rest = list(argv[1:])

    if subcmd == "run":
        ap = argparse.ArgumentParser(
            prog="foundry run",
            description="Execute a new development order through coding and dual independent review.",
        )
        _add_project_inputs(ap, include_worktree=True)
        ap.add_argument("--order", required=True, help="path to task order Markdown file")
        ap.add_argument("--task-kind", choices=tuple(TASK_KINDS), help="staffing tier: small, cross-module, or ui-live")
        ap.add_argument("--provider", choices=("codex", "claude"), help="coding provider")
        ap.add_argument("--launcher", choices=("exec", "app-server", "claude", "agy"), help="coding transport launcher")
        ap.add_argument("--coding-model", help="explicit coding model override")
        ap.add_argument("--coding-effort", help="explicit coding reasoning effort")
        ap.add_argument("--compute-profile", choices=tuple(GOAL_PROFILES), help="named goal compute profile")
        ap.add_argument("--review-profile", choices=tuple(REVIEW_PROFILES), help="named independent reviewer pair")
        ap.add_argument("--review-model", nargs=2, metavar=("MODEL_1", "MODEL_2"), help="two independent reviewer models")
        ap.add_argument("--manager-profile", choices=tuple(MANAGER_PROFILES), help="persistent manager profile")
        ap.add_argument("--team-profile", choices=("adaptive", "none"), help="native team delegation mode")
        ap.add_argument("--auto-amend-model", help="enable automatic BLOCK correction rounds with this model")
        ap.add_argument("--auto-amend-effort", help="reasoning effort for --auto-amend-model")
        ap.add_argument("--review-scope", choices=("delta", "full"), help="correction review range policy")
        ap.add_argument("--time-budget-minutes", type=int, metavar="MINUTES", help="wall-clock reporting budget")
        ap.add_argument("--task-deadline", help="absolute ISO-8601 deadline with timezone")
        ap.add_argument(
            "--disposable-scratch",
            action=argparse.BooleanOptionalAction,
            default=None,
            help="register disposable task scratch directory",
        )
        ap.add_argument("--goal-evidence", help="explicit output directory for goal records")
        ap.add_argument("--predispatch-receipt", help="pre-approved continuation receipt")
        ap.add_argument("--hosted", help="submit via Windows hosted service launch directory")
        ap.add_argument("--print-staffing", action="store_true", help="print resolved staffing only")
        ap.add_argument("--dry-run", action="store_true", help="run read-only preflight checks without launching")
        add_policy_arguments(ap)
        ns, extra = ap.parse_known_args(rest) if allow_adapter_flags else (ap.parse_args(rest), [])
        out = ["--foundry-goal", "--order", ns.order]
        _forward_project_inputs(ns, out)
        for attr, flag in (
            ("task_kind", "--task-kind"),
            ("provider", "--provider"),
            ("launcher", "--launcher"),
            ("coding_model", "--coding-model"),
            ("coding_effort", "--coding-effort"),
            ("compute_profile", "--compute-profile"),
            ("review_profile", "--review-profile"),
            ("manager_profile", "--manager-profile"),
            ("team_profile", "--team-profile"),
            ("auto_amend_model", "--auto-amend-model"),
            ("auto_amend_effort", "--auto-amend-effort"),
            ("review_scope", "--review-scope"),
            ("task_deadline", "--task-deadline"),
            ("goal_evidence", "--goal-evidence"),
            ("predispatch_receipt", "--predispatch-receipt"),
            ("hosted", "--hosted"),
        ):
            val = getattr(ns, attr, None)
            if val is not None:
                out += [flag, str(val)]
        if ns.time_budget_minutes is not None:
            out += ["--time-budget-minutes", str(ns.time_budget_minutes)]
        if ns.review_model:
            out += ["--review-model", *ns.review_model]
        if ns.disposable_scratch is True:
            out.append("--disposable-scratch")
        elif ns.disposable_scratch is False:
            out.append("--no-disposable-scratch")
        if ns.print_staffing:
            out.append("--print-staffing")
        if ns.dry_run:
            out.append("--dry-run")
        _forward_policy_inputs(ns, out)
        return out + extra

    if subcmd == "recover":
        ap = argparse.ArgumentParser(
            prog="foundry recover",
            description="Recover review or continue unfinished coding in an interrupted goal.",
        )
        _add_project_inputs(ap)
        ap.add_argument("--order", required=True, help="original task order Markdown file")
        ap.add_argument("--goal", "--recover-goal", dest="goal", required=True, help="goal evidence directory to recover")
        ap.add_argument("--prompt-file", help="operator answer or recovery instructions file")
        ap.add_argument("--recovery-file", help="explicit operator recovery authorization JSON")
        ap.add_argument("--handoff-provider", choices=("codex", "claude", "agy"), help="transfer unfinished role to provider")
        ap.add_argument("--handoff-role", choices=("coding", "manager", "review-0", "review-1"), help="role to transfer")
        ap.add_argument("--migrate-runtime", action="store_true", help="migrate settled phase to current runtime")
        ap.add_argument("--upgrade-runtime", help="start next settled round on selected runtime/interpreter")
        ap.add_argument("--order-revision", help="operator contract revision JSON")
        ap.add_argument("--retained-only", action="store_true", help="read completed historical reviews without model calls")
        ap.add_argument("--recovery-preflight", action="store_true", help="inspect recovery readiness without execution")
        ap.add_argument("--team-profile", choices=("adaptive", "none"), help="explicit team override with --prompt-file")
        ap.add_argument("--task-deadline", help="absolute ISO-8601 deadline with timezone")
        ap.add_argument("--hosted", help="submit via Windows hosted service launch directory")
        ap.add_argument("--dry-run", action="store_true", help="run read-only preflight checks without launching")
        ns, extra = ap.parse_known_args(rest) if allow_adapter_flags else (ap.parse_args(rest), [])
        out = ["--foundry-goal", "--order", ns.order, "--recover-goal", ns.goal]
        _forward_project_inputs(ns, out)
        for attr, flag in (
            ("prompt_file", "--prompt-file"),
            ("recovery_file", "--recovery-file"),
            ("handoff_provider", "--handoff-provider"),
            ("handoff_role", "--handoff-role"),
            ("upgrade_runtime", "--upgrade-runtime"),
            ("order_revision", "--order-revision"),
            ("team_profile", "--team-profile"),
            ("task_deadline", "--task-deadline"),
            ("hosted", "--hosted"),
        ):
            val = getattr(ns, attr, None)
            if val:
                out += [flag, str(val)]
        for bool_attr, flag in (
            ("migrate_runtime", "--migrate-runtime"),
            ("retained_only", "--retained-only"),
            ("recovery_preflight", "--recovery-preflight"),
            ("dry_run", "--dry-run"),
        ):
            if getattr(ns, bool_attr, False):
                out.append(flag)
        return out + extra

    if subcmd == "amend":
        ap = argparse.ArgumentParser(
            prog="foundry amend",
            description="Continue a completed BLOCK or PASS review outcome with corrections.",
        )
        _add_project_inputs(ap, include_worktree=True)
        ap.add_argument("--order", required=True, help="original task order Markdown file")
        ap.add_argument("--from", "--amend-from", dest="amend_from", required=True, help="completed outcome.json path")
        ap.add_argument("--coding-session", help="coding session ID to resume (omit for cross-provider transfer)")
        ap.add_argument("--prompt-file", help="optional operator additions file")
        ap.add_argument("--recovery-file", help="optional recovery authorization file")
        ap.add_argument("--provider", choices=("codex", "claude"), help="target provider for explicit transfer")
        ap.add_argument("--launcher", choices=("exec", "app-server", "claude", "agy"), help="target coding launcher")
        ap.add_argument("--coding-model", help="explicit coding model override")
        ap.add_argument("--coding-effort", help="explicit coding effort override")
        ap.add_argument("--review-profile", choices=tuple(REVIEW_PROFILES), help="explicit reviewer pair override")
        ap.add_argument("--review-model", nargs=2, metavar=("MODEL_1", "MODEL_2"), help="two independent reviewer models")
        ap.add_argument("--review-scope", choices=("delta", "full"), help="amendment review range (default: delta)")
        ap.add_argument("--goal-evidence", help="explicit output directory for amendment records")
        ap.add_argument("--task-deadline", help="absolute ISO-8601 deadline with timezone")
        ap.add_argument("--hosted", help="submit via Windows hosted service launch directory")
        ap.add_argument("--dry-run", action="store_true", help="run read-only preflight checks without launching")
        add_policy_arguments(ap)
        ns, extra = ap.parse_known_args(rest) if allow_adapter_flags else (ap.parse_args(rest), [])
        out = ["--foundry-goal", "--order", ns.order, "--amend-from", ns.amend_from]
        _forward_project_inputs(ns, out)
        for attr, flag in (
            ("coding_session", "--coding-session"),
            ("prompt_file", "--prompt-file"),
            ("recovery_file", "--recovery-file"),
            ("provider", "--provider"),
            ("launcher", "--launcher"),
            ("coding_model", "--coding-model"),
            ("coding_effort", "--coding-effort"),
            ("review_profile", "--review-profile"),
            ("review_scope", "--review-scope"),
            ("goal_evidence", "--goal-evidence"),
            ("task_deadline", "--task-deadline"),
            ("hosted", "--hosted"),
        ):
            val = getattr(ns, attr, None)
            if val:
                out += [flag, str(val)]
        if ns.review_model:
            out += ["--review-model", *ns.review_model]
        if ns.dry_run:
            out.append("--dry-run")
        _forward_policy_inputs(ns, out)
        return out + extra

    if subcmd == "review":
        ap = argparse.ArgumentParser(
            prog="foundry review",
            description="Run dual independent review on an existing committed Git range.",
        )
        ap.add_argument("--project-config", help="optional foundry-project-1 JSON descriptor")
        ap.add_argument("--order", required=True, help="task order Markdown file")
        ap.add_argument("--worktree", required=True, help="target Git worktree")
        ap.add_argument("--base", "--review-base", dest="review_base", required=True, help="base commit SHA/ref")
        ap.add_argument("--head", "--review-head", dest="review_head", required=True, help="candidate commit SHA/ref")
        ap.add_argument("--provider", choices=("codex", "claude"), help="reviewer provider")
        ap.add_argument("--review-profile", choices=tuple(REVIEW_PROFILES), help="named reviewer profile")
        ap.add_argument("--review-model", nargs=2, metavar=("MODEL_1", "MODEL_2"), help="two independent reviewer models")
        ap.add_argument("--analyst-backend", choices=("codex", "claude"), help="shared analyst backend")
        ap.add_argument("--analyst-model", help="shared analyst model")
        ap.add_argument("--analyst-effort", help="shared analyst effort")
        ap.add_argument("--analyst-exe", help="explicit analyst executable")
        ap.add_argument("--review-author-model", action="append", default=[], help="declared author model to exclude")
        ap.add_argument("--goal-evidence", help="explicit output directory for review records")
        ap.add_argument("--dry-run", action="store_true", help="run read-only preflight checks without launching")
        ns, extra = ap.parse_known_args(rest) if allow_adapter_flags else (ap.parse_args(rest), [])
        out = [
            "--foundry-review",
            "--order",
            ns.order,
            "--worktree",
            ns.worktree,
            "--review-base",
            ns.review_base,
            "--review-head",
            ns.review_head,
        ]
        if ns.project_config:
            out += ["--project-config", ns.project_config]
        for attr, flag in (
            ("provider", "--provider"),
            ("review_profile", "--review-profile"),
            ("analyst_backend", "--analyst-backend"),
            ("analyst_model", "--analyst-model"),
            ("analyst_effort", "--analyst-effort"),
            ("analyst_exe", "--analyst-exe"),
            ("goal_evidence", "--goal-evidence"),
        ):
            val = getattr(ns, attr, None)
            if val:
                out += [flag, str(val)]
        if ns.review_model:
            out += ["--review-model", *ns.review_model]
        for author in ns.review_author_model:
            out += ["--review-author-model", author]
        if ns.dry_run:
            out.append("--dry-run")
        return out + extra

    if subcmd == "analyze":
        ap = argparse.ArgumentParser(
            prog="foundry analyze",
            description="Inspect a target repository and propose structured work packages.",
        )
        ap.add_argument("--project-config", help="foundry-project-1 JSON descriptor")
        ap.add_argument("--order", required=True, help="investigation order Markdown file")
        ap.add_argument("--provider", choices=("codex", "claude"), help="analyst provider")
        ap.add_argument("--analyst-backend", choices=("codex", "claude"), help="analyst backend")
        ap.add_argument("--analyst-model", help="analyst model or catalogue tier")
        ap.add_argument("--analyst-effort", help="analyst reasoning effort")
        ap.add_argument("--analyst-exe", help="explicit analyst executable")
        ap.add_argument("--analysis-evidence", help="analysis evidence output/read directory")
        ap.add_argument("--retained-only", action="store_true", help="read settled historical analysis without model calls")
        ap.add_argument("--dry-run", action="store_true", help="run read-only preflight checks without launching")
        ns, extra = ap.parse_known_args(rest) if allow_adapter_flags else (ap.parse_args(rest), [])
        out = ["--foundry-analyze", "--order", ns.order]
        if ns.project_config:
            out += ["--project-config", ns.project_config]
        for attr, flag in (
            ("provider", "--provider"),
            ("analyst_backend", "--analyst-backend"),
            ("analyst_model", "--analyst-model"),
            ("analyst_effort", "--analyst-effort"),
            ("analyst_exe", "--analyst-exe"),
            ("analysis_evidence", "--analysis-evidence"),
        ):
            val = getattr(ns, attr, None)
            if val:
                out += [flag, str(val)]
        if ns.retained_only:
            out.append("--retained-only")
        if ns.dry_run:
            out.append("--dry-run")
        return out + extra

    if subcmd == "status":
        ap = argparse.ArgumentParser(
            prog="foundry status",
            description="Read-only status inspection for a goal, dispatch receipt, hosted launch, or project.",
        )
        group = ap.add_mutually_exclusive_group(required=True)
        group.add_argument("--goal", "--status-goal", dest="status_goal", help="exact goal directory")
        group.add_argument("--dispatch", "--status-dispatch", dest="status_dispatch", help="exact dispatch package JSON")
        group.add_argument("--hosted", "--hosted-status", dest="hosted_status", help="exact hosted launch directory")
        group.add_argument("--project-config", help="project descriptor JSON for project task history")
        ap.add_argument("--tag", help="filter project status to one task key")
        ap.add_argument("--summary", action="store_true", help="print concise summary for --goal")
        ap.add_argument("--runtime-selection", help="release-selection JSON for --goal comparison")
        ap.add_argument("--follow-up-plan", action="store_true", help="include optional heartbeat polling plan")
        ns = ap.parse_args(rest)
        if ns.hosted_status:
            if ns.tag or ns.summary or ns.runtime_selection:
                ap.error("--hosted status accepts only --follow-up-plan")
            out = ["--hosted-status", ns.hosted_status]
            if ns.follow_up_plan:
                out.append("--follow-up-plan")
            return out
        out = ["--foundry-project", "status"]
        if ns.status_goal:
            if ns.tag:
                ap.error("--tag applies only to --project-config status")
            out += ["--status-goal", ns.status_goal]
            if ns.summary:
                out.append("--summary")
            if ns.runtime_selection:
                out += ["--runtime-selection", ns.runtime_selection]
            if ns.follow_up_plan:
                out.append("--follow-up-plan")
            return out
        if ns.status_dispatch:
            if ns.tag or ns.summary or ns.runtime_selection:
                ap.error("--dispatch status accepts only --follow-up-plan")
            out += ["--status-dispatch", ns.status_dispatch]
            if ns.follow_up_plan:
                out.append("--follow-up-plan")
            return out
        if ns.summary or ns.runtime_selection or ns.follow_up_plan:
            ap.error("--summary/--runtime-selection/--follow-up-plan require --goal")
        out += ["--project-config", ns.project_config]
        if ns.tag:
            out += ["--tag", ns.tag]
        return out

    if subcmd == "usage":
        ap = argparse.ArgumentParser(
            prog="foundry usage",
            description="Read reconciled token usage and delivery baseline reports without model calls.",
        )
        ap.add_argument("records", nargs="+", metavar="RECORD", help="goal directories, manifests, outcomes, or receipts")
        ap.add_argument("--since", "--usage-since", dest="usage_since", metavar="REPORT_JSON", help="baseline report JSON")
        ap.add_argument("--summary", action="store_true", help="print concise usage summary")
        ns = ap.parse_args(rest)
        out = ["--foundry-usage", *ns.records]
        if ns.usage_since:
            out += ["--usage-since", ns.usage_since]
        if ns.summary:
            out.append("--summary")
        return out

    if subcmd == "cancel":
        ap = argparse.ArgumentParser(
            prog="foundry cancel",
            description="Stop and close an active goal-bound execution while retaining work and evidence.",
        )
        ap.add_argument("--goal", "--cancel-goal", dest="cancel_goal", required=True, metavar="DIRECTORY", help="goal directory")
        ap.add_argument("--reason", "--cancel-reason", dest="cancel_reason", required=True, help="cancellation reason")
        ns = ap.parse_args(rest)
        return ["--cancel-goal", ns.cancel_goal, "--cancel-reason", ns.cancel_reason]

    raise ValueError(f"unsupported subcommand: {subcmd!r}")
