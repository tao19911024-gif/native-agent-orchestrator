"""Repository analysis execution; project admission belongs to the calling entry."""
from pathlib import Path
import hashlib
import json
from ._compute_selection import compute_kwargs
from .foundry_native_support import resolve_executable


def _order_input(order):
    raw = order.read_bytes()
    # Historical packets used read_text() with universal newlines.
    return hashlib.sha256(raw).hexdigest(), raw.decode("utf-8-sig").replace("\r\n", "\n").replace("\r", "\n")


def _report(evidence_dir, result, snapshot):
    return {"status": "ready", "mode": "analysis", "result": result,
            "evidence_dir": str(evidence_dir.resolve()), "native": snapshot}


def retained_report(order, evidence_dir, workspace):
    """Reconstruct a settled investigation from its verified native receipt."""
    from ._foundry_native_request import captured_envelope
    from .foundry_native import NativeAnalyst, _call_folder
    call_id, text = _order_input(order)
    packet = captured_envelope((_call_folder(evidence_dir, call_id) / "stdin.txt").read_bytes())
    if (packet.get("kind") not in ("solution", "investigation")
            or packet.get("packet", {}).get("original_order") != text):
        raise ValueError("retained investigation differs from the order")
    policy = json.loads((evidence_dir / "native-manifest.json").read_bytes())
    settings = {"backend": policy["backend"], **(policy["requested_compute"] or {})}
    archived = NativeAnalyst.inspect_call(evidence_dir, {**packet, "call_id": call_id}, workspace, settings)
    if archived["value"] is None:
        raise ValueError("the retained investigation has no verified completed report")
    return _report(evidence_dir, archived["value"], archived["snapshot"])


def analyze_order(order: Path, evidence_dir: Path, workspace: Path, executable: Path | None = None,
                  *, backend="codex", model=None, effort=None, resume=False) -> dict:
    """Let one native agent inspect the repository and propose the work."""
    from .foundry_collaboration import response_contract
    from .foundry_native import NativeAnalyst, _call_folder
    from .foundry_goal import _write
    scratch = evidence_dir.resolve() / "scratch"
    call_id, text = _order_input(order)
    kind = "investigation"
    if resume:
        reservation = _call_folder(evidence_dir, call_id) / "reservation.json"
        if reservation.is_file():
            kind = json.loads(reservation.read_bytes())["kind"]
    request = {
        "kind": kind,
        "packet": {"original_order": text},
        "response_contract": response_contract(kind),
        "call_id": call_id,
    }
    analyst = NativeAnalyst(executable or resolve_executable(backend), evidence_dir,
                            backend=backend, resume=resume, workspace=workspace,
                            timeout_seconds=900,
                            **compute_kwargs(model, effort, backend=backend))
    try:
        if not resume:
            scratch.mkdir()
        if scratch.is_dir():
            request["packet"]["investigation"] = {
                "scratch": str(scratch),
                "instructions": "Inspect the target project without changing its source or Git state. "
                                "Write and run investigation scripts in scratch. Direct generated files, "
                                "test outputs and caches there. Report findings with their evidence.",
            }
        result = analyst(request)
        snapshot = analyst.drain()
    except BaseException as exc:
        analyst.cancel(str(exc))
        analyst.drain()
        raise
    report = _report(evidence_dir, result, snapshot)
    _write(evidence_dir / "analysis.json", report)
    return report
