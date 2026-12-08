# Repository rules

Follow [CONTRIBUTING.md](CONTRIBUTING.md) for changes, installed-package checks
and public pull requests. Keep private task data out of this repository.

This repository is the sole runtime source authority. Follow
[docs/SOURCE_AUTHORITY.md](docs/SOURCE_AUTHORITY.md) and
[docs/RELEASING.md](docs/RELEASING.md) for source lineage, tagged builds,
acceptance and runtime selection. Preserve historical release tags.

## Engineering and architecture rules

Keep changes modular, stdlib-only, and strictly aligned with
[docs/ARCHITECTURE.md](docs/ARCHITECTURE.md). Do not erode module boundaries or
re-introduce monolithic procedural patterns:

- **Five-layer acyclic dependency boundary**: Runtime code is organized in
  unidirectional layers: `custody` -> `staffing` -> `transports` -> `goal` ->
  `observation` -> `cli` / `foundry_entry`. Lower subpackages (`custody`,
  `staffing`, `transports`) must never import upward from `goal`, `observation`,
  `cli`, or `foundry_entry`; `observation` must never import `cli` or
  `foundry_entry`. Place new logic in its owning subpackage rather than adding
  flat top-level modules or expanding large procedural files. Never pass
  `sys.modules[__name__]` across modules or hide cyclic dependencies inside
  function-local import blocks. Keep the AST boundary checks in
  `tests/test_layer_architecture.py` intact and passing.
- **Typed domain contracts and lossless record compatibility**: Cross-module
  goal configurations and persisted JSON schemas (`manifest.json`,
  `coding-checkpoint.json`, `review-checkpoint.json`, `outcome.json`) live in
  `foundry_runtime.goal.contracts` (`GoalRunConfig`, `GoalManifest`,
  `CodingCheckpoint`, `ReviewCheckpoint`, `GoalOutcome`). Extend these
  dataclasses rather than adding long keyword-argument lists or passing raw
  untyped `dict` payloads across layers. Maintain 100% lossless round-trip
  compatibility for historical task records by preserving `_present` key
  tracking (never fabricate default keys absent from legacy records) and
  `_extra` unknown-field passthrough.
- **Explicit state machine ownership**: All `manager_phase` and `outcome.status`
  values, phase sets, and legal transitions belong in
  `foundry_runtime.goal.state_machine` (`ManagerPhase`, `GoalStatus`,
  `ALLOWED_MANAGER_TRANSITIONS`). Mutate `manifest["manager_phase"]` through
  `transition_manager_phase()` / `validate_manager_transition()`; do not scatter
  ad-hoc phase string literals or inline set checks across execution loops.
- **Zero third-party runtime dependencies and crash-safe persistence**: Keep
  `[project].dependencies = []` in `pyproject.toml` (pure Python standard
  library at runtime). Every persisted JSON record or lock handle must stage
  complete UTF-8 bytes to a sibling temporary file, call `os.fsync()`, and
  publish atomically via `os.replace()` (or `os.link()` for exclusive creation)
  using `custody.atomic_io` — never open a target path directly with `"w"` or
  `"x"` before its full payload is flushed.
- **CLI compatibility and single parser truth**: Preserve 100% backward
  compatibility for legacy `--flag` invocations alongside ergonomic subcommands
  (`_subcommands.py`) and read-only preflight (`--dry-run` in `_dry_run.py`,
  which must never spawn processes, acquire locks, or write files). Normalize
  subcommands onto `build_parser()` rather than duplicating diverging `argparse`
  option trees.
- **Test hygiene and pragmatic scope discipline**: Offline tests are
  auto-discovered via `pytest tests -m "not native_client"` (do not hardcode
  test file subsets in CI). Mark probes requiring live `codex`, `claude`, or
  `agy` binaries with `@pytest.mark.native_client`, and share synthetic native
  harnesses through `tests/_mock_app_server.py` rather than pasting inline
  server scripts. Solve real, reproducible lifecycle requirements with minimal
  cohesive code; avoid speculative abstractions or hypothetical branches
  unsupported by an actual contract and regression test.

## Storage lifecycle

Follow [docs/STORAGE_RETENTION.md](docs/STORAGE_RETENTION.md) when creating
environments, running experiments, publishing releases or cleaning artifacts.
Storage disposition is part of completing that work, not a separate future task.
Read [skills/foundry-release-rotation/SKILL.md](skills/foundry-release-rotation/SKILL.md)
when publishing, adopting or cleaning runtime versions.

- Reuse a compatible idle test environment when possible. Do not install into a
  runtime owned by an active task. Give temporary outputs an identifiable owner
  and destination; retain the operation handle until completion.
- Keep the selected production runtime, one qualified rollback runtime and
  every environment still required by active or explicitly retained recovery
  work. Use the release-rotation skill and the existing directory rotation command.
- Preserve source changes and primary evidence. After verification, remove
  reproducible scratch, duplicate build outputs and completed disposable test
  environments; retain compact results, commands, provenance and failure logs.
- Record created output roots with the existing operation evidence. Close those
  outputs before release rotation. Use current task holds and combine unused
  version directories in one operation. Do not scan historical archives during
  routine cleanup. Stop rotation after ten minutes and retain its native handle.
- Measure large output trees before expanding them. If space is constrained,
  use a suitable scratch/archive volume rather than silently adding copies to
  the execution volume. Do not stop another task to recover space.
- Record retained exceptions with their owner, reason and removal condition.
  Historical uncertainty requires a scoped investigation, not indefinite
  retention of every old environment.
- Report before/after bytes, deleted paths, archive location and verification,
  and unresolved dependencies. Do not call an inventory a completed cleanup.
