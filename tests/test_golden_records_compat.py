"""Zero-dependency packaging and golden on-disk JSON record compatibility tests."""
from __future__ import annotations

import importlib.metadata
import json
from pathlib import Path

# `offline` is imported to activate its autouse=True snapshot-catalogue fixture.
from test_installed_runtime import Analyst, external, offline  # noqa: F401
from foundry_runtime import foundry_goal as goal
from foundry_runtime.resources import result_receipt_schema


def test_zero_third_party_runtime_dependencies():
    """Runtime wheel declares zero unconditional third-party dependencies."""
    declared = importlib.metadata.requires("foundry-runtime") or []
    runtime_only = [req for req in declared if "extra ==" not in req and "extra==" not in req]
    assert runtime_only == [], f"unexpected runtime dependencies: {runtime_only}"


def test_golden_json_serialization_digest_stability():
    """Canonical _json_bytes and _sha digests remain byte-identical for disk pointers."""
    sample = {
        "schema_version": 1,
        "run_id": "0123456789abcdef0123456789abcdef",
        "tag": "TASK1",
        "review_scope": "delta",
        "unicode_note": "中文与符号保真校验",
        "nested": {"b": 2, "a": [True, None, 1]},
    }
    raw = goal._json_bytes(sample)
    assert raw == (
        b'{"nested":{"a":[true,null,1],"b":2},"review_scope":"delta",'
        b'"run_id":"0123456789abcdef0123456789abcdef","schema_version":1,'
        b'"tag":"TASK1","unicode_note":"\xe4\xb8\xad\xe6\x96\x87\xe4\xb8\x8e\xe7\xac\xa6\xe5\x8f\xb7\xe4\xbf\x9d\xe7\x9c\x9f\xe6\xa0\xa1\xe9\xaa\x8c"}'
    )
    assert goal._sha(raw) == "7bfe0c31ce7d03b843c367522d0d0bb473a773ba221ee21527f6642ac49f3ceb"
    # Re-parsing and re-encoding must yield identical bytes and sha256.
    round_tripped = json.loads(raw.decode("utf-8"))
    assert goal._json_bytes(round_tripped) == raw
    assert goal._sha(goal._json_bytes(round_tripped)) == goal._sha(raw)


def test_golden_goal_records_on_disk_contract(external, tmp_path, monkeypatch):  # noqa: F811
    """Verify end-to-end manifest, checkpoints, usage and outcome keys remain backward-compatible."""
    from foundry_runtime import _foundry_dispatch as dispatch

    tree, scope, order, _ = external
    original = dispatch.coding_argv

    def coding(*args, **kwargs):
        argv = original(*args, **kwargs)
        argv[-1] += (
            "; import subprocess; Path('deliverable.txt').write_text('verified output\\n'); "
            "subprocess.run(['git','add','deliverable.txt'],check=True); "
            "subprocess.run(['git','commit','-qm','implement deliverable'],check=True); "
            "print('session id: sid-golden-1')"
        )
        return argv

    monkeypatch.setattr(dispatch, "coding_argv", coding)
    monkeypatch.setattr(goal, "NativeAnalyst", Analyst)
    evidence_dir = tmp_path / "golden-goal"
    outcome = goal.run_goal(
        order,
        evidence_dir,
        Path(goal.sys.executable),
        coding_launcher="exec",
        project_record=scope.record(),
    )

    assert outcome["status"] == "candidate_verified"
    for required_file in ("manifest.json", "coding-checkpoint.json", "review-checkpoint.json", "outcome.json", "usage.json"):
        assert (evidence_dir / required_file).is_file(), f"missing {required_file}"

    manifest = json.loads((evidence_dir / "manifest.json").read_bytes())
    assert {
        "schema_version",
        "run_id",
        "order",
        "worktree",
        "base_commit",
        "review_scope",
        "tag",
        "runtime_provenance",
        "requested_compute",
        "delivery_context",
        "coding_checkpoint",
        "review_checkpoint",
    } <= manifest.keys()
    assert manifest["schema_version"] == 1

    # Verify hash pointers in manifest match exact disk bytes.
    for ptr_key in ("coding_checkpoint", "review_checkpoint"):
        ref = manifest[ptr_key]
        assert set(ref.keys()) == {"path", "sha256"}
        assert goal._fact(ref["path"]) == ref

    # Verify idempotent recovery leaves manifest byte-identical.
    manifest_bytes = (evidence_dir / "manifest.json").read_bytes()
    assert goal.recover_goal(order, evidence_dir)["status"] == "candidate_verified"
    assert (evidence_dir / "manifest.json").read_bytes() == manifest_bytes

    schema = result_receipt_schema()
    assert schema["type"] == "object"
    assert "coding_usage" in schema["properties"]
