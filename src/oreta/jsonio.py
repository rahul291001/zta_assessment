"""Deterministic JSON reading/writing.

Every output file is written with sorted keys, LF newlines and UTF-8 so that the same
input always produces byte-identical output (determinism).
"""
from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any


def dumps(obj: Any) -> str:
    return json.dumps(obj, indent=1, ensure_ascii=False, sort_keys=True) + "\n"


def write_json(path: Path, obj: Any) -> str:
    """Write ``obj`` deterministically; return the SHA-256 of the written bytes."""
    data = dumps(obj).encode("utf-8")
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(data)
    return hashlib.sha256(data).hexdigest()


def read_json(path: Path) -> Any:
    # ZTA files are written by PowerShell and often carry a UTF-8 BOM.
    return json.loads(Path(path).read_text(encoding="utf-8-sig"))


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def canonical(obj: Any) -> str:
    """Canonical form used to prove raw records were preserved unaltered."""
    return json.dumps(obj, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
