"""Typed domain contracts for Foundry goal configuration and persisted JSON records.

All on-disk JSON formats (`manifest.json`, `coding-checkpoint.json`,
`review-checkpoint.json`, `outcome.json`, and manager state snapshots) preserve
byte-identical serialization and round-trip unknown or legacy fields without loss.
"""
from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, field, fields
import hashlib
from pathlib import Path
import re
from typing import Any

_SHA256_RE = re.compile(r"^[0-9a-f]{64}$")
VALID_REVIEW_SCOPES = frozenset({"delta", "full"})
VALID_BACKENDS = frozenset({"codex", "claude"})
VALID_CODING_LAUNCHERS = frozenset({"exec", "app-server", "claude", "agy"})
VALID_MANAGER_PHASES = frozenset(
    {
        "assignment_pending",
        "feedback_pending",
        "review_pending",
        "delegation_ready",
        "artifacts_pending",
        "expert_pending",
        "awaiting_input",
        "dispatch_pending",
    }
)


def _require_str(value: Any, name: str, *, allow_empty: bool = False) -> str:
    if not isinstance(value, str) or (not allow_empty and not value):
        raise ValueError(f"{name} must be a {'string' if allow_empty else 'non-empty string'}")
    return value


def _require_int(value: Any, name: str) -> int:
    if isinstance(value, bool) or not isinstance(value, int):
        raise ValueError(f"{name} must be an integer")
    return value


def _require_fact_dict(value: Any, name: str) -> dict[str, str]:
    return FileFact.from_dict(value, label=name).to_dict()


@dataclass(frozen=True, slots=True)
class FileFact:
    """Immutable `{path, sha256}` pointer to an on-disk evidence file."""

    path: str
    sha256: str

    def __post_init__(self) -> None:
        _require_str(self.path, "FileFact.path")
        if not isinstance(self.sha256, str) or not _SHA256_RE.match(self.sha256):
            raise ValueError(f"FileFact.sha256 must be 64 lowercase hex chars, got {self.sha256!r}")

    @classmethod
    def from_path(cls, path: str | Path) -> FileFact:
        resolved = Path(path).resolve(strict=True)
        with resolved.open("rb") as stream:
            digest = hashlib.file_digest(stream, "sha256").hexdigest()
        return cls(path=str(resolved), sha256=digest)

    @classmethod
    def from_dict(cls, value: Mapping[str, Any], *, label: str = "FileFact") -> FileFact:
        if not isinstance(value, Mapping) or set(value.keys()) != {"path", "sha256"}:
            raise ValueError(f"{label} must be a {{'path', 'sha256'}} mapping")
        return cls(path=value["path"], sha256=value["sha256"])

    def to_dict(self) -> dict[str, str]:
        return {"path": self.path, "sha256": self.sha256}

    def matches_disk(self) -> bool:
        target = Path(self.path)
        if not target.is_file():
            return False
        return FileFact.from_path(target) == self


@dataclass(frozen=True, slots=True)
class ManagerCapabilities:
    """Frozen protocol capability versions persisted in `manager_state`.

    Historical retained sessions replay prompts against the exact capability flags
    recorded when the session started; omitted flags on legacy records stay `None`,
    and explicit `null` flags are preserved via `_present`.
    """

    design_convergence: int | None = 1
    review_convergence: int | None = 2
    goal_completion: int | None = 1
    quota_recovery: int | None = 1
    context_reuse: int | None = 1
    effective_coordination: int | None = 1
    claude_live_events: int | None = 1
    live_coordination: int | None = 1
    scope_question_policy: int | None = 1
    _present: frozenset[str] | None = field(default=None, repr=False, compare=False)

    @classmethod
    def from_mapping(cls, data: Mapping[str, Any]) -> ManagerCapabilities:
        cap_names = [item.name for item in fields(cls) if not item.name.startswith("_")]
        kwargs: dict[str, int | None] = {}
        present: set[str] = set()
        for name in cap_names:
            if name in data:
                present.add(name)
                val = data[name]
                if val is not None:
                    _require_int(val, f"ManagerCapabilities.{name}")
                kwargs[name] = val
            else:
                kwargs[name] = None
        return cls(**kwargs, _present=frozenset(present))

    def to_dict(self) -> dict[str, int | None]:
        out: dict[str, int | None] = {}
        for item in fields(self):
            if item.name.startswith("_"):
                continue
            val = getattr(self, item.name)
            if self._present is not None:
                if item.name in self._present or val is not None:
                    out[item.name] = val
            elif val is not None:
                out[item.name] = val
        return out


_CAPABILITY_KEYS = frozenset(
    item.name for item in fields(ManagerCapabilities) if not item.name.startswith("_")
)


@dataclass(slots=True)
class ManagerStateConfig:
    """Typed configuration for persistent native manager coordination state."""

    backend: str
    profile: str | None = None
    native_dir: str | None = None
    expert: dict[str, Any] | None = None
    model: str | None = None
    effort: str | None = None
    executable: str | None = None
    last_call_id: str | None = None
    artifact_delivery: bool | None = None
    capabilities: ManagerCapabilities = field(default_factory=ManagerCapabilities)
    quota_fallback_policy: str | None = None
    execution_profiles: dict[str, Any] | None = None
    _extra: dict[str, Any] = field(default_factory=dict, repr=False)
    _present: set[str] = field(default_factory=set, repr=False)

    @classmethod
    def create(
        cls,
        *,
        profile: str,
        selected_compute: Mapping[str, Any],
        native_dir: str | Path,
        expert: Mapping[str, Any],
    ) -> ManagerStateConfig:
        compute = dict(selected_compute)
        if "backend" not in compute:
            raise ValueError("manager.backend is required")
        backend = _require_str(compute.pop("backend"), "manager.backend")
        present = {"profile", "backend", "native_dir", "last_call_id", "artifact_delivery", "expert"}
        for opt_key in ("model", "effort", "executable"):
            if opt_key in compute:
                present.add(opt_key)
        model = compute.pop("model", None)
        effort = compute.pop("effort", None)
        executable = compute.pop("executable", None)
        return cls(
            profile=_require_str(profile, "manager.profile"),
            backend=backend,
            model=model,
            effort=effort,
            executable=executable,
            native_dir=str(Path(native_dir).resolve()),
            expert=dict(expert),
            last_call_id=None,
            artifact_delivery=True,
            capabilities=ManagerCapabilities(),
            _extra=compute,
            _present=present,
        )

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> ManagerStateConfig:
        if not isinstance(data, Mapping):
            raise ValueError("manager_state must be a mapping")
        if "backend" not in data:
            raise ValueError("manager_state.backend is required")
        backend = _require_str(data["backend"], "manager_state.backend")
        non_cap_known = {
            "profile",
            "backend",
            "native_dir",
            "expert",
            "model",
            "effort",
            "executable",
            "last_call_id",
            "artifact_delivery",
            "quota_fallback_policy",
            "execution_profiles",
        }
        known = non_cap_known | _CAPABILITY_KEYS
        present = set(non_cap_known & data.keys())
        expert_raw = data.get("expert")
        if expert_raw is not None and not isinstance(expert_raw, Mapping):
            raise ValueError("manager_state.expert must be a mapping")
        extra = {k: v for k, v in data.items() if k not in known}
        return cls(
            backend=backend,
            profile=data.get("profile"),
            native_dir=data.get("native_dir"),
            expert=dict(expert_raw) if isinstance(expert_raw, Mapping) else None,
            model=data.get("model"),
            effort=data.get("effort"),
            executable=data.get("executable"),
            last_call_id=data.get("last_call_id"),
            artifact_delivery=data.get("artifact_delivery"),
            capabilities=ManagerCapabilities.from_mapping(data),
            quota_fallback_policy=data.get("quota_fallback_policy"),
            execution_profiles=data.get("execution_profiles"),
            _extra=extra,
            _present=present,
        )

    def to_dict(self) -> dict[str, Any]:
        ordered_fields = (
            "profile",
            "backend",
            "model",
            "effort",
            "executable",
            "native_dir",
            "last_call_id",
            "artifact_delivery",
        )
        out: dict[str, Any] = {}
        for key in ordered_fields:
            val = getattr(self, key)
            if key in self._present or val is not None:
                out[key] = val
        out.update(self.capabilities.to_dict())
        for tail_key in ("expert", "quota_fallback_policy", "execution_profiles"):
            val = getattr(self, tail_key)
            if tail_key in self._present or val is not None:
                out[tail_key] = val
        out.update(self._extra)
        return out


@dataclass(slots=True)
class GoalRunConfig:
    """Structured execution configuration replacing the 35 loose kwargs of `run_owned`."""

    order: Path
    evidence_dir: Path
    executable: Path
    target_worktree: str | Path | None = None
    backend: str = "codex"
    analyst_model: str | None = None
    analyst_effort: str | None = None
    coding_model: str | None = None
    coding_effort: str | None = None
    role_compute: dict[str, Any] | None = None
    coding_launcher: str = "app-server"
    app_server_policy: dict[str, Any] | None = None
    predispatch_receipt: str | Path | None = None
    review_range: tuple[str, str] | list[str] | None = None
    amend_from: str | Path | None = None
    coding_session: str | None = None
    amend_prompt: str | None = None
    compute_assignment: dict[str, Any] | None = None
    native_team: dict[str, Any] | None = None
    continuation: dict[str, Any] | None = None
    execution_decision: dict[str, Any] | None = None
    launch_context: dict[str, Any] | None = None
    reviewers: list[dict[str, Any]] | None = None
    recovery_file: str | Path | None = None
    manager_state: dict[str, Any] | None = None
    retained: dict[str, Any] | None = None
    task_staffing: dict[str, Any] | None = None
    handover: dict[str, Any] | None = None
    project_record: dict[str, Any] | None = None
    manager_answer: str | None = None
    follow_up_goal: str | Path | None = None
    migrate_recovered_manager: bool = False
    worker_recovery: bool = False
    task_deadline_at: float | str | None = None
    review_author_models: list[str] | tuple[str, ...] | None = None
    review_scope: str = "delta"
    initializing: bool = False
    disposable_scratch: bool = False
    disposable_scratch_root: str | Path | None = None
    time_budget: dict[str, Any] | None = None
    legacy_options: dict[str, Any] = field(default_factory=dict, repr=False)

    @classmethod
    def from_kwargs(
        cls,
        order: str | Path,
        evidence_dir: str | Path,
        executable: str | Path,
        **kwargs: Any,
    ) -> GoalRunConfig:
        known_names = {
            item.name
            for item in fields(cls)
            if item.name not in {"order", "evidence_dir", "executable", "legacy_options"}
        }
        recognized = {k: v for k, v in kwargs.items() if k in known_names}
        legacy = {k: v for k, v in kwargs.items() if k not in known_names}
        return cls(
            order=Path(order),
            evidence_dir=Path(evidence_dir),
            executable=Path(executable),
            legacy_options=legacy,
            **recognized,
        )

    def validate_mode_and_pairing(self) -> None:
        if self.review_scope not in VALID_REVIEW_SCOPES:
            raise ValueError("review_scope must be delta or full")
        if (
            not self.continuation
            and self.retained is None
            and bool(self.amend_from) != bool(self.coding_session)
        ) or (self.amend_from and self.review_range is not None):
            raise ValueError("amend-from and coding-session belong together in goal mode")

    def validate_transports(self) -> None:
        if self.backend not in VALID_BACKENDS or self.coding_launcher not in VALID_CODING_LAUNCHERS:
            raise ValueError("unknown Foundry backend or coding transport")

    def build_execution_options(
        self,
        *,
        role_policy: Any,
        reviewers: list[dict[str, Any]] | None,
        launch_context: dict[str, Any] | None,
        handover: dict[str, Any] | None,
        migrate_recovered_manager: bool,
    ) -> dict[str, Any]:
        opts: dict[str, Any] = {"review_scope": self.review_scope}
        if self.time_budget is not None:
            opts["time_budget"] = self.time_budget
        if self.task_deadline_at is not None:
            opts["task_deadline_at"] = self.task_deadline_at
        if self.amend_from is not None:
            opts["amend_from"] = str(self.amend_from)
        if self.amend_prompt is not None:
            opts["amend_prompt"] = self.amend_prompt
        opts.update(
            backend=self.backend,
            analyst_model=self.analyst_model,
            analyst_effort=self.analyst_effort,
        )
        if reviewers is not None:
            opts["reviewers"] = reviewers
        opts.update(
            coding_model=self.coding_model,
            coding_effort=self.coding_effort,
            role_compute=role_policy,
            coding_launcher=self.coding_launcher,
            app_server_policy=self.app_server_policy,
            compute_assignment=self.compute_assignment,
            native_team=self.native_team,
        )
        if handover is not None:
            opts["handover"] = handover
        if launch_context is not None:
            opts["launch_context"] = launch_context
        if migrate_recovered_manager:
            opts["migrate_recovered_manager"] = True
        if self.project_record is not None:
            opts["project_record"] = self.project_record
        return opts


def _serialize_record(instance: Any) -> dict[str, Any]:
    """Emit every field explicitly present at creation/deserialization or subsequently set to non-None."""
    out: dict[str, Any] = {}
    present: set[str] = getattr(instance, "_present", set())
    for item in fields(instance):
        if item.name.startswith("_"):
            continue
        val = getattr(instance, item.name)
        if item.name in present or val is not None:
            out[item.name] = val
    out.update(getattr(instance, "_extra", {}))
    return out


def _deserialize_record(cls: type[Any], data: Mapping[str, Any], label: str) -> Any:
    if not isinstance(data, Mapping):
        raise ValueError(f"{label} must be a JSON object mapping")
    known = {item.name for item in fields(cls) if not item.name.startswith("_")}
    kwargs: dict[str, Any] = {}
    present: set[str] = set()
    for name in known:
        if name in data:
            kwargs[name] = data[name]
            present.add(name)
    extra = {k: v for k, v in data.items() if k not in known}
    obj = cls(**kwargs, _extra=extra, _present=present)
    obj.validate()
    return obj


@dataclass(slots=True)
class GoalManifest:
    """Typed schema for `<goal>/manifest.json` with lossless historical round-trip."""

    schema_version: int | None = None
    run_id: str | None = None
    order: dict[str, str] | None = None
    predispatch: dict[str, str] | None = None
    worktree: str | None = None
    base_commit: str | None = None
    review_scope: str | None = None
    tag: str | None = None
    runtime_provenance: dict[str, Any] | None = None
    dispatch_evidence_root: str | None = None
    coding_launcher: str | None = None
    requested_compute: dict[str, Any] | None = None
    disposable_scratch: dict[str, Any] | None = None
    originating_session: dict[str, Any] | None = None
    task_deadline_at: float | str | None = None
    time_budget: dict[str, Any] | None = None
    follow_up_goal: str | None = None
    project_record: dict[str, Any] | None = None
    compute_assignment: dict[str, Any] | None = None
    task_staffing: dict[str, Any] | None = None
    handover: dict[str, Any] | None = None
    reviewers: list[dict[str, Any]] | None = None
    native_team: dict[str, Any] | None = None
    launch_context: dict[str, Any] | None = None
    execution_decision: dict[str, Any] | None = None
    manager_state: dict[str, Any] | None = None
    manager_phase: str | None = None
    manager_start: dict[str, Any] | None = None
    candidate_commit: str | None = None
    amendment: dict[str, Any] | None = None
    execution_recovery: dict[str, str] | None = None
    continuation: dict[str, Any] | None = None
    continuation_start: dict[str, Any] | None = None
    delivery_context: dict[str, Any] | None = None
    coding_checkpoint: dict[str, str] | None = None
    review_checkpoint: dict[str, str] | None = None
    operator_rulings: list[str] | None = None
    expert_state: dict[str, Any] | None = None
    expert_packet: dict[str, Any] | None = None
    worker_recovery_migration: bool | None = None
    intervention: dict[str, Any] | None = None
    manager_packet: dict[str, Any] | None = None
    candidate_closure: dict[str, Any] | None = None
    pending_dispatch: dict[str, str] | None = None
    review_transfers: dict[str, list[dict[str, Any]]] | None = None
    review_transport_retries: list[dict[str, Any]] | None = None
    review_tier_decisions: list[dict[str, Any]] | None = None
    _extra: dict[str, Any] = field(default_factory=dict, repr=False)
    _present: set[str] = field(default_factory=set, repr=False)

    def validate(self) -> None:
        if self.schema_version is not None:
            _require_int(self.schema_version, "GoalManifest.schema_version")
        if self.run_id is not None:
            _require_str(self.run_id, "GoalManifest.run_id")
        if self.order is not None:
            _require_fact_dict(self.order, "GoalManifest.order")
        if self.predispatch is not None:
            _require_fact_dict(self.predispatch, "GoalManifest.predispatch")
        if self.coding_checkpoint is not None:
            _require_fact_dict(self.coding_checkpoint, "GoalManifest.coding_checkpoint")
        if self.review_checkpoint is not None:
            _require_fact_dict(self.review_checkpoint, "GoalManifest.review_checkpoint")
        if self.execution_recovery is not None:
            _require_fact_dict(self.execution_recovery, "GoalManifest.execution_recovery")
        if self.pending_dispatch is not None:
            _require_fact_dict(self.pending_dispatch, "GoalManifest.pending_dispatch")
        if self.review_scope is not None and self.review_scope not in VALID_REVIEW_SCOPES:
            raise ValueError(f"invalid GoalManifest.review_scope: {self.review_scope!r}")
        if self.manager_phase is not None and self.manager_phase not in VALID_MANAGER_PHASES:
            raise ValueError(f"invalid GoalManifest.manager_phase: {self.manager_phase!r}")

    @classmethod
    def create_initial(
        cls,
        *,
        run_id: str,
        order_fact: dict[str, str],
        predispatch_fact: dict[str, str] | None,
        worktree: str,
        base_commit: str,
        review_scope: str,
        tag: str,
        runtime_provenance: dict[str, Any],
        dispatch_evidence_root: str,
        coding_launcher: str | None,
        requested_compute: dict[str, Any],
        originating_session: dict[str, Any] | None,
        delivery_context: dict[str, Any],
        task_deadline_at: float | str | None = None,
        time_budget: dict[str, Any] | None = None,
        follow_up_goal: str | None = None,
        project_record: dict[str, Any] | None = None,
        compute_assignment: dict[str, Any] | None = None,
        task_staffing: dict[str, Any] | None = None,
        handover: dict[str, Any] | None = None,
        reviewers: list[dict[str, Any]] | None = None,
        native_team: dict[str, Any] | None = None,
        launch_context: dict[str, Any] | None = None,
        execution_decision: dict[str, Any] | None = None,
        manager_state: dict[str, Any] | None = None,
        manager_phase: str | None = None,
        manager_start: dict[str, Any] | None = None,
        candidate_commit: str | None = None,
        amendment: dict[str, Any] | None = None,
        execution_recovery: dict[str, str] | None = None,
        continuation: dict[str, Any] | None = None,
        continuation_start: dict[str, Any] | None = None,
        disposable_scratch: dict[str, Any] | None = None,
    ) -> GoalManifest:
        _require_str(run_id, "GoalManifest.run_id")
        _require_str(worktree, "GoalManifest.worktree")
        _require_str(base_commit, "GoalManifest.base_commit")
        _require_str(tag, "GoalManifest.tag")
        obj = cls(
            schema_version=1,
            run_id=run_id,
            order=_require_fact_dict(order_fact, "GoalManifest.order"),
            predispatch=predispatch_fact,
            worktree=worktree,
            base_commit=base_commit,
            review_scope=review_scope,
            tag=tag,
            runtime_provenance=runtime_provenance,
            dispatch_evidence_root=dispatch_evidence_root,
            coding_launcher=coding_launcher,
            requested_compute=requested_compute,
            disposable_scratch=disposable_scratch,
            originating_session=originating_session,
            task_deadline_at=task_deadline_at,
            time_budget=time_budget,
            follow_up_goal=follow_up_goal,
            project_record=project_record,
            compute_assignment=compute_assignment,
            task_staffing=task_staffing,
            handover=handover,
            reviewers=reviewers,
            native_team=native_team,
            launch_context=launch_context,
            execution_decision=execution_decision,
            manager_state=manager_state,
            manager_phase=manager_phase,
            manager_start=manager_start,
            candidate_commit=candidate_commit,
            amendment=amendment,
            execution_recovery=execution_recovery,
            continuation=continuation,
            continuation_start=continuation_start,
            delivery_context=delivery_context,
            _present={"schema_version", "predispatch", "originating_session"},
        )
        obj.validate()
        return obj

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> GoalManifest:
        return _deserialize_record(cls, data, "GoalManifest")

    def to_dict(self) -> dict[str, Any]:
        self.validate()
        return _serialize_record(self)


@dataclass(slots=True)
class CodingCheckpoint:
    """Typed schema for `<goal>/coding-checkpoint.json`."""

    schema_version: int | None = None
    run_id: str | None = None
    order: dict[str, str] | None = None
    worktree: str | None = None
    base_commit: str | None = None
    coding_session: str | None = None
    returncode: int | None = None
    expiration_cause: str | None = None
    evidence: list[dict[str, str]] | None = None
    executable: str | None = None
    options: dict[str, Any] | None = None
    coding_usage: dict[str, Any] | None = None
    _extra: dict[str, Any] = field(default_factory=dict, repr=False)
    _present: set[str] = field(default_factory=set, repr=False)

    def validate(self) -> None:
        if self.schema_version is not None:
            _require_int(self.schema_version, "CodingCheckpoint.schema_version")
        _require_str(self.run_id, "CodingCheckpoint.run_id")
        _require_fact_dict(self.order, "CodingCheckpoint.order")
        _require_str(self.worktree, "CodingCheckpoint.worktree")
        _require_str(self.base_commit, "CodingCheckpoint.base_commit")
        if self.returncode is not None:
            _require_int(self.returncode, "CodingCheckpoint.returncode")
        if self.evidence is None or not isinstance(self.evidence, list):
            raise ValueError("CodingCheckpoint.evidence must be a list")
        for idx, item in enumerate(self.evidence):
            _require_fact_dict(item, f"CodingCheckpoint.evidence[{idx}]")
        _require_str(self.executable, "CodingCheckpoint.executable")
        if self.options is None or not isinstance(self.options, dict):
            raise ValueError("CodingCheckpoint.options must be a dict")

    @classmethod
    def create(
        cls,
        *,
        run_id: str,
        order: dict[str, str],
        worktree: str,
        base_commit: str,
        coding_session: str | None,
        returncode: int | None,
        expiration_cause: str | None,
        evidence: list[dict[str, str]],
        executable: str,
        options: dict[str, Any],
        coding_usage: dict[str, Any] | None = None,
    ) -> CodingCheckpoint:
        obj = cls(
            schema_version=1,
            run_id=run_id,
            order=order,
            worktree=worktree,
            base_commit=base_commit,
            coding_session=coding_session,
            returncode=returncode,
            expiration_cause=expiration_cause,
            evidence=list(evidence),
            executable=executable,
            options=options,
            coding_usage=coding_usage,
            _present={
                "schema_version",
                "coding_session",
                "returncode",
                "expiration_cause",
                "evidence",
                "options",
            },
        )
        obj.validate()
        return obj

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> CodingCheckpoint:
        return _deserialize_record(cls, data, "CodingCheckpoint")

    def to_dict(self) -> dict[str, Any]:
        self.validate()
        return _serialize_record(self)


@dataclass(slots=True)
class ReviewCheckpoint:
    """Typed schema for `<goal>/review-checkpoint.json`."""

    schema_version: int | None = None
    context_delivery: str | None = None
    review_read_policy: int | None = None
    run_id: str | None = None
    order: dict[str, str] | None = None
    task_deadline_at: float | str | None = None
    worktree: str | None = None
    context: dict[str, Any] | None = None
    coding: dict[str, Any] | None = None
    coding_usage: dict[str, Any] | None = None
    coding_session: str | None = None
    delivery_context: dict[str, Any] | None = None
    analyst: dict[str, Any] | None = None
    implementation_evidence: dict[str, Any] | None = None
    review_selection_gap: str | None = None
    model_independence: str | None = None
    reviewers: list[dict[str, Any]] | None = None
    compute_assignment: dict[str, Any] | None = None
    native_team: dict[str, Any] | None = None
    _extra: dict[str, Any] = field(default_factory=dict, repr=False)
    _present: set[str] = field(default_factory=set, repr=False)

    def validate(self) -> None:
        if self.schema_version is not None:
            _require_int(self.schema_version, "ReviewCheckpoint.schema_version")
        _require_str(self.run_id, "ReviewCheckpoint.run_id")
        _require_fact_dict(self.order, "ReviewCheckpoint.order")
        _require_str(self.worktree, "ReviewCheckpoint.worktree")
        if self.context is None or not isinstance(self.context, dict):
            raise ValueError("ReviewCheckpoint.context must be a dict")
        if self.coding is None or not isinstance(self.coding, dict):
            raise ValueError("ReviewCheckpoint.coding must be a dict")
        if self.analyst is None or not isinstance(self.analyst, dict):
            raise ValueError("ReviewCheckpoint.analyst must be a dict")

    @classmethod
    def create(
        cls,
        *,
        run_id: str,
        order: dict[str, str],
        worktree: str,
        context: dict[str, Any],
        coding: dict[str, Any],
        coding_usage: dict[str, Any],
        coding_session: str | None,
        delivery_context: dict[str, Any],
        analyst: dict[str, Any],
        task_deadline_at: float | str | None = None,
        implementation_evidence: dict[str, Any] | None = None,
        review_selection_gap: str | None = None,
        model_independence: str | None = None,
        reviewers: list[dict[str, Any]] | None = None,
        compute_assignment: dict[str, Any] | None = None,
        native_team: dict[str, Any] | None = None,
    ) -> ReviewCheckpoint:
        obj = cls(
            schema_version=1,
            context_delivery="reference-v1",
            review_read_policy=1,
            run_id=run_id,
            order=order,
            task_deadline_at=task_deadline_at,
            worktree=worktree,
            context=context,
            coding=coding,
            coding_usage=coding_usage,
            coding_session=coding_session,
            delivery_context=delivery_context,
            analyst=analyst,
            implementation_evidence=implementation_evidence,
            review_selection_gap=review_selection_gap,
            model_independence=model_independence,
            reviewers=reviewers,
            compute_assignment=compute_assignment,
            native_team=native_team,
            _present={
                "schema_version",
                "context_delivery",
                "review_read_policy",
                "context",
                "coding",
                "coding_usage",
                "coding_session",
                "delivery_context",
                "analyst",
            },
        )
        obj.validate()
        return obj

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> ReviewCheckpoint:
        return _deserialize_record(cls, data, "ReviewCheckpoint")

    def to_dict(self) -> dict[str, Any]:
        self.validate()
        return _serialize_record(self)


@dataclass(slots=True)
class GoalOutcome:
    """Typed schema for `<goal>/outcome.json` across review, artifact, and blocked states."""

    status: str | None = None
    predispatch: dict[str, str] | None = None
    candidate_commit: str | None = None
    acceptance_pending: bool | None = None
    integration_pending: bool | None = None
    artifacts: list[dict[str, Any]] | None = None
    coding: dict[str, Any] | None = None
    reviews: list[dict[str, Any]] | None = None
    host_findings: list[dict[str, Any]] | None = None
    review_sessions: list[str] | None = None
    native: dict[str, Any] | None = None
    retained_recovery: dict[str, Any] | None = None
    implementation_evidence: dict[str, Any] | None = None
    model_independence: str | None = None
    project_acceptance: dict[str, Any] | None = None
    project_action: str | None = None
    coding_session: str | None = None
    review_tier_decisions: list[dict[str, Any]] | None = None
    review_execution_evidence: Any = None
    reason: str | None = None
    next_action: str | None = None
    input_request: dict[str, Any] | None = None
    review_completion_required: bool | None = None
    workspace: Any = None
    review_range: dict[str, Any] | None = None
    integration_base: dict[str, Any] | None = None
    unanswered_live_events: list[dict[str, Any]] | None = None
    live_manager_call: dict[str, Any] | None = None
    coordination: dict[str, Any] | None = None
    candidate_closure: dict[str, Any] | None = None
    task_usage: dict[str, Any] | None = None
    delivery_report: dict[str, Any] | None = None
    _extra: dict[str, Any] = field(default_factory=dict, repr=False)
    _present: set[str] = field(default_factory=set, repr=False)

    def validate(self) -> None:
        _require_str(self.status, "GoalOutcome.status")
        if self.predispatch is not None:
            _require_fact_dict(self.predispatch, "GoalOutcome.predispatch")
        if self.reviews is not None and not isinstance(self.reviews, list):
            raise ValueError("GoalOutcome.reviews must be a list")

    @classmethod
    def admission_blocked(cls, predispatch: dict[str, str]) -> GoalOutcome:
        obj = cls(
            status="admission_blocked",
            predispatch=predispatch,
            _present={"status", "predispatch"},
        )
        obj.validate()
        return obj

    @classmethod
    def from_review(
        cls,
        *,
        status: str,
        candidate_commit: str,
        integration_pending: bool,
        coding: dict[str, Any],
        reviews: list[dict[str, Any]],
        review_sessions: list[str],
        native: dict[str, Any] | None,
        host_findings: list[dict[str, Any]] | None = None,
        retained_recovery: dict[str, Any] | None = None,
        implementation_evidence: dict[str, Any] | None = None,
        model_independence: str | None = None,
        project_acceptance: dict[str, Any] | None = None,
        coding_session: str | None = None,
        review_tier_decisions: list[dict[str, Any]] | None = None,
        review_execution_evidence: Any = None,
    ) -> GoalOutcome:
        obj = cls(
            status=status,
            candidate_commit=candidate_commit,
            integration_pending=integration_pending,
            coding=coding,
            reviews=reviews,
            host_findings=host_findings if host_findings else None,
            review_sessions=review_sessions,
            native=native,
            retained_recovery=retained_recovery,
            implementation_evidence=implementation_evidence,
            model_independence=model_independence,
            project_acceptance=project_acceptance,
            coding_session=coding_session if coding_session else None,
            review_tier_decisions=review_tier_decisions if review_tier_decisions else None,
            review_execution_evidence=review_execution_evidence if review_execution_evidence else None,
            _present={"status", "reviews", "review_sessions", "native"},
        )
        obj.validate()
        return obj

    @classmethod
    def review_refused(
        cls,
        *,
        candidate_commit: str,
        coding: dict[str, Any],
        reviews: list[dict[str, Any]],
        reason: str,
        workspace: Any = None,
        review_tier_decisions: list[dict[str, Any]] | None = None,
    ) -> GoalOutcome:
        obj = cls(
            status="review_blocked",
            candidate_commit=candidate_commit,
            coding=coding,
            reviews=reviews,
            reason=reason,
            review_completion_required=True,
            workspace=workspace,
            review_tier_decisions=review_tier_decisions if review_tier_decisions else None,
            _present={"status", "reviews", "review_completion_required"},
        )
        obj.validate()
        return obj

    @classmethod
    def from_artifacts(
        cls,
        *,
        artifacts: list[dict[str, Any]],
        reason: str,
        coding_session: str | None,
        returncode: int,
        evidence: list[dict[str, str]],
        next_action: str,
    ) -> GoalOutcome:
        obj = cls(
            status="artifacts_delivered",
            acceptance_pending=True,
            integration_pending=False,
            artifacts=artifacts,
            reason=reason,
            reviews=[],
            coding_session=coding_session,
            coding={"returncode": returncode, "evidence": evidence},
            next_action=next_action,
            _present={"status", "reviews", "coding_session"},
        )
        obj.validate()
        return obj

    @classmethod
    def from_incomplete(
        cls,
        *,
        status: str,
        reason: str,
        workspace: Any,
        returncode: int | None,
        evidence: list[dict[str, str]],
        coding_session: str | None,
        next_action: str,
        input_request: dict[str, Any] | None = None,
    ) -> GoalOutcome:
        obj = cls(
            status=status,
            integration_pending=False,
            reason=reason,
            workspace=workspace,
            coding={"returncode": returncode, "evidence": evidence},
            reviews=[],
            coding_session=coding_session,
            next_action=next_action,
            input_request=input_request,
            _present={"status", "workspace", "coding_session", "reviews"},
        )
        obj.validate()
        return obj

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> GoalOutcome:
        return _deserialize_record(cls, data, "GoalOutcome")

    def to_dict(self) -> dict[str, Any]:
        self.validate()
        return _serialize_record(self)
