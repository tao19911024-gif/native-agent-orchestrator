"""Low-level atomic JSON persistence and SHA-256 hashing primitives."""
from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path
from typing import Any
import uuid


def sha256_hex(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()


def canonical_json_bytes(value: Any) -> bytes:
    return json.dumps(
        value,
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
        allow_nan=False,
    ).encode("utf-8")


def atomic_write_json(path: str | Path, value: Any) -> None:
    target = Path(path)
    temporary = target.with_name(target.name + ".tmp-" + uuid.uuid4().hex)
    with temporary.open("xb") as stream:
        stream.write(canonical_json_bytes(value))
        stream.flush()
        os.fsync(stream.fileno())
    os.replace(temporary, target)
