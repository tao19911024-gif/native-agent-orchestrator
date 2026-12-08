"""Layer 3 — Native Client Transports (Codex exec/app-server, Claude Code, AGY).

This layer adapts provider CLIs, stdio JSON-RPC streams, structured response
schemas, and terminal receipts. It depends on `custody` and `staffing` and must
never import upward into `goal` or `cli`.
"""
from __future__ import annotations

from .._codex_command import codex_env, coding_argv, resolve_codex
from ..app_server_transport import AppServer, RpcError, TransportCleanupError, UncertainExecution
from ..foundry_native import (
    NativeAnalyst,
    NativeBusyError,
    NativeError,
    NativeProviderError,
    NativeSchemaError,
)
from ..foundry_native_support import resolve_executable
from .protocol import (
    TRANSPORT_REGISTRY,
    TerminalVerifier,
    TransportSpec,
    get_transport_spec,
    session_terminal_verifier,
    verify_transport_terminal,
)

__all__ = [
    "AppServer",
    "NativeAnalyst",
    "NativeBusyError",
    "NativeError",
    "NativeProviderError",
    "NativeSchemaError",
    "RpcError",
    "TRANSPORT_REGISTRY",
    "TerminalVerifier",
    "TransportCleanupError",
    "TransportSpec",
    "UncertainExecution",
    "codex_env",
    "coding_argv",
    "get_transport_spec",
    "resolve_codex",
    "resolve_executable",
    "session_terminal_verifier",
    "verify_transport_terminal",
]
