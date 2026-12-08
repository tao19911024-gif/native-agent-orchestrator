"""Unified transport descriptors and terminal-proof dispatch protocol across native clients."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Callable, Protocol


class TerminalVerifier(Protocol):
    """Callable verifying a provider session's persisted terminal proof JSON."""

    def __call__(
        self,
        proof: dict[str, Any],
        *,
        session: str,
        returncode: int,
        attempt_id: str,
    ) -> dict[str, Any]: ...


@dataclass(frozen=True, slots=True)
class TransportSpec:
    """Static capability & protocol contract for a registered coding launcher."""

    launcher: str
    backend: str
    supports_live_steering: bool
    supports_session_resume: bool
    terminal_schema: str | None


TRANSPORT_REGISTRY: dict[str, TransportSpec] = {
    "exec": TransportSpec(
        launcher="exec",
        backend="codex",
        supports_live_steering=False,
        supports_session_resume=True,
        terminal_schema=None,
    ),
    "app-server": TransportSpec(
        launcher="app-server",
        backend="codex",
        supports_live_steering=True,
        supports_session_resume=True,
        terminal_schema="pdcl-app-server-terminal-1",
    ),
    "claude": TransportSpec(
        launcher="claude",
        backend="claude",
        supports_live_steering=False,
        supports_session_resume=True,
        terminal_schema="pdcl-claude-terminal-1",
    ),
    "agy": TransportSpec(
        launcher="agy",
        backend="agy",
        supports_live_steering=False,
        supports_session_resume=True,
        terminal_schema="foundry-agy-terminal-1",
    ),
}


def get_transport_spec(launcher: str) -> TransportSpec:
    spec = TRANSPORT_REGISTRY.get(launcher)
    if spec is None:
        raise ValueError(f"unknown coding transport launcher: {launcher!r}")
    return spec


def session_terminal_verifier(launcher: str) -> Callable[..., Any]:
    """Return the session-terminal proof verifier for non-app-server session transports."""
    if launcher == "agy":
        from .._dispatch_agy import verify_terminal
        return verify_terminal
    if launcher == "claude":
        from .._dispatch_claude import verify_terminal
        return verify_terminal
    raise ValueError(f"launcher {launcher!r} does not use session terminal proof verification")


def verify_transport_terminal(
    launcher: str,
    proof: dict[str, Any],
    *,
    session: str,
    returncode: int,
    attempt_id: str,
) -> dict[str, Any]:
    verifier = session_terminal_verifier(launcher)
    return verifier(proof, session=session, returncode=returncode, attempt_id=attempt_id)
