import json
import os
from pathlib import Path
import subprocess
import sys

import pytest

from foundry_runtime import _launch_context as launch
from foundry_runtime._project_execution import open_project
from test_installed_runtime import external


def configured(external, values):
    tree, selected, order, calls = external
    project = selected.project
    project["launch"] = values
    selected.path.write_text(json.dumps(project))
    return open_project(selected.path)


def test_descriptor_launch_capture_and_restore(external, monkeypatch):
    monkeypatch.setenv("FOUNDRY_TOOL_TOKENS", "111")
    monkeypatch.delenv("FOUNDRY_CODEGRAPH_ARGV", raising=False)
    selected = configured(external, {"FOUNDRY_TOOL_TOKENS": 4321,
        "FOUNDRY_CONTEXT_TOKENS": 250000, "FOUNDRY_CODEGRAPH_ARGV": []})
    with selected.launch_scope():
        frozen = launch.capture(enable_index=False)
        assert frozen["settings"]["tool_tokens"] == 4321
        assert frozen["settings"]["context_tokens"] == 250000
        assert os.environ["FOUNDRY_CODEGRAPH_ARGV"] == "[]"
        captured_settings = launch.codex_settings(launch=frozen)
        assert 'tool_output_token_limit=4321' in captured_settings
    assert os.environ["FOUNDRY_TOOL_TOKENS"] == "111"
    assert "FOUNDRY_CODEGRAPH_ARGV" not in os.environ
    assert launch.codex_settings(launch=frozen) == captured_settings


def test_cli_uses_descriptor_scope(external, monkeypatch):
    from foundry_runtime import cli
    selected = configured(external, {"FOUNDRY_TOOL_TOKENS": 4321})
    def run(*args):
        assert launch.settings()["tool_tokens"] == 4321
        raise RuntimeError("fixture stops before provider launch")
    monkeypatch.setenv("FOUNDRY_TOOL_TOKENS", "111")
    monkeypatch.setattr(cli, "_selected_main", run)
    with pytest.raises(RuntimeError, match="fixture stops"):
        cli.main(["--project-config", str(selected.path), "--order", str(external[2])])
    assert os.environ["FOUNDRY_TOOL_TOKENS"] == "111"


def test_old_descriptor_keeps_environment(external, monkeypatch):
    monkeypatch.setenv("FOUNDRY_TOOL_TOKENS", "222")
    with external[1].launch_scope():
        assert launch.settings()["tool_tokens"] == 222


@pytest.mark.parametrize("backend,tier,effort", [("codex", "astra", None), ("claude", "sonnet", "medium")])
def test_descriptor_analysis_reports_scratch_investigation(external, monkeypatch, capsys, backend, tier, effort):
    from foundry_runtime import cli, foundry_native, _model_catalogue

    tree, project, order, launches = external
    monkeypatch.setenv("PDCL_MODEL_CATALOGUE", "snapshot")
    monkeypatch.setattr(type(project), "preflight", lambda *a, **kw: pytest.fail("dispatch preflight"))
    # Substitute only the provider process. Use the real native admission, prompt,
    # stream parser and receipt writer. All project reads and script writes are real.
    entry = Path(__file__).parent / "fixtures" / "analysis_provider.py"
    binary = project.path.parent / "provider.exe"
    binary.write_bytes(b"fixture")
    spawn = foundry_native.OwnedProcess.spawn
    def fixture_spawn(argv, **kwargs):
        assert argv[0] == str(binary)
        return spawn([sys.executable, "-B", str(entry), backend], **kwargs)
    monkeypatch.setattr(foundry_native.OwnedProcess, "spawn", fixture_spawn)
    source = tree / "AGENTS.md"
    source.write_text("Uncommitted project instructions.")
    status = ["git", "-C", str(tree), "status", "--porcelain"]
    before = subprocess.check_output(status)
    args = ["--project-config", str(project.path), "--order", str(order), "--foundry-analyze",
            "--analyst-backend", backend, "--analyst-model", tier, "--analyst-exe", str(binary)]
    if effort:
        args.extend(["--analyst-effort", effort, "--analysis-evidence", str(project.evidence(order) / "audit")])
    rc = cli.main(args)
    out = capsys.readouterr()
    assert rc == 0, out.err
    report = json.loads(out.out)
    folder = Path(report["evidence_dir"])
    assert folder.parent == project.evidence(order)
    if effort:
        assert folder.name == "audit"
    assert folder.joinpath("scratch", "inspect.py").is_file()
    assert json.loads((folder / "analysis.json").read_bytes()) == report
    assert report["result"]["architecture"] == source.read_text() == "Uncommitted project instructions."
    compute = json.loads(out.err.split("FOUNDRY COMPUTE: ", 1)[1].splitlines()[0])
    assert compute["roles"]["analysis"] == {
        "backend": backend, "model": _model_catalogue.SNAPSHOT[backend][tier], "effort": effort or "high"}
    assert json.loads(next(folder.rglob("receipt.json")).read_bytes())["outcome"] == "success"
    assert subprocess.check_output(status) == before
    assert not launches
    assert report["result"]["work_packages"] == []
    # A published receipt survives loss of the summary, scratch files and CLI.
    (folder / "analysis.json").unlink()
    (folder / "scratch" / "inspect.py").unlink()
    binary.unlink()
    monkeypatch.setattr(foundry_native.OwnedProcess, "spawn", lambda *a, **kw: pytest.fail("replay spawned"))
    monkeypatch.setenv("FOUNDRY_HOSTED_DIRECTORY", str(folder / "unexpected-host"))
    read = ["--project-config", str(project.path), "--order", str(order), "--foundry-analyze",
            "--analysis-evidence", str(folder), "--retained-only"]
    assert cli.main(read) == 0
    restored = json.loads(capsys.readouterr().out)
    assert restored["result"] == report["result"]
    assert restored["native"]["calls"][0]["usage"] == report["native"]["calls"][0]["usage"]
    assert not (folder / "analysis.json").exists()
    original = order.read_bytes()
    order.write_bytes(original + b"changed")
    assert cli.main(read) == 2
    assert not capsys.readouterr().out
    order.write_bytes(original)
    stream = next(folder.rglob("stdout.jsonl"))
    with stream.open("ab") as out:
        out.write(b"changed")
    assert cli.main(read) == 2
    assert not capsys.readouterr().out


def test_read_legacy_solution_receipt(external, monkeypatch):
    import hashlib
    from foundry_runtime import _foundry_analysis, foundry_native
    from foundry_runtime.foundry_collaboration import response_contract
    tree, project, order, _ = external
    raw = b"\xef\xbb\xbfCheck the rule.\r\nKeep the evidence.\r\n"
    order.write_bytes(raw)
    request = {"kind": "solution", "packet": {"original_order": order.read_text(encoding="utf-8-sig")},
               "response_contract": response_contract("solution"), "call_id": hashlib.sha256(raw).hexdigest()}
    result = {"architecture": "Existing report", "source_refs": [], "unresolved": [],
              "work_packages": [{"id": "A", "objective": "Check", "depends_on": [], "acceptance": "Verified"}]}
    events = [{"type": "thread.started", "thread_id": "00000000-0000-0000-0000-000000000001"},
              {"type": "turn.started"},
              {"type": "item.completed", "item": {"type": "agent_message", "id": "1", "text": json.dumps(result)}},
              {"type": "turn.completed", "usage": {"input_tokens": 5, "cached_input_tokens": 0, "output_tokens": 3}}]
    spawn = foundry_native.OwnedProcess.spawn
    payload = "\n".join(map(json.dumps, events))
    monkeypatch.setattr(foundry_native.OwnedProcess, "spawn", lambda argv, **kw: spawn(
        [sys.executable, "-B", "-c", "import sys; sys.stdin.buffer.read(); print(" + repr(payload) + ")"], **kw))
    folder = project.evidence(order) / "old"
    analyst = foundry_native.NativeAnalyst(Path(sys.executable), folder, workspace=tree)
    assert analyst(request) == result
    assert _foundry_analysis.retained_report(order, folder, tree)["result"] == result


def test_investigation_inherits_frozen_investigation_role():
    from foundry_runtime._compute_selection import compute_for_kind, ROLES
    roles = (("investigation", "selected-model", "high"),)
    assert compute_for_kind(roles, "investigation", {}) == compute_for_kind(roles, "analyse", {})
    assert ROLES.count("investigation") == 1


def test_descriptor_analysis_scope(external, capsys):
    from foundry_runtime import cli
    tree, project, order, _ = external
    args = ["--project-config", str(project.path), "--order", str(order)]
    for options, message in [
            (["--analyst-backend", "codex"], "direct execution"),
            (["--foundry-analyze", "--worktree", str(tree.parent)], "--worktree differs"),
            (["--foundry-analyze", "--analysis-evidence", str(tree.parent)], "evidence_root"),
            (["--foundry-analyze", "--foundry-goal"], "choose one Foundry operation")]:
        with pytest.raises(SystemExit) as error:
            cli.main(args + options)
        assert error.value.code == 2 and message in capsys.readouterr().err


@pytest.mark.parametrize("values", [[], {"FOUNDRY_TOOL_TOKENS": "3000"},
    {"FOUNDRY_CODEGRAPH_ARGV": "node"}, {"FOUNDRY_CODEGRAPH_STATE_DIR": []},
    {"HOME": "elsewhere"}])
def test_descriptor_launch_json_boundary(external, values):
    with pytest.raises(ValueError, match="launch"):
        configured(external, values)
