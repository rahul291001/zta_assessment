"""P6: assessment workspaces and source immutability.

* ``fingerprint(path)``: sha256 of a zip/file, or of every file (relative path + content hash) in a
  folder. Taken before and after each run; any change aborts the run (sources are immutable).
* ``workspace_dir(data_class, org, assessment)``: isolated output folder
  ``workspaces/<data_class>/<org>/<assessment>/`` with a ``metadata.json``. Data classes keep test-tenant,
  synthetic and customer data physically apart; ``customer`` requires an authorisation reference. A workspace is bound to one source export: re-running the SAME export refreshes
  it; a DIFFERENT export into the same workspace is refused (no mixing of assessments).
Labels are the operator's own text, validated and never derived from tenant data.
"""
from __future__ import annotations

import contextlib
import hashlib
import os
import re
from pathlib import Path

from .jsonio import read_json, sha256_file, write_json

REPO_ROOT = Path(__file__).resolve().parents[2]
WORKSPACES = REPO_ROOT / "workspaces"
LABEL = re.compile(r"^[A-Za-z0-9][A-Za-z0-9 ._-]{0,63}$")
DATA_CLASSES = ("test_tenant", "synthetic", "customer")


class WorkspaceError(RuntimeError):
    pass


def fingerprint(path: Path) -> dict:
    path = Path(path)
    if path.is_file():
        return {"kind": "file", "files": 1, "sha256": sha256_file(path)}
    from .fsutil import walk_files
    h, n = hashlib.sha256(), 0
    for p in walk_files(path)[0]:                       # L4: symbolic links are never followed
        h.update(p.relative_to(path).as_posix().encode("utf-8") + b"\0" + sha256_file(p).encode() + b"\n")
        n += 1
    return {"kind": "folder", "files": n, "sha256": h.hexdigest()}


def assert_outside(source: Path, out_dir: Path) -> None:
    """Refuse to write outputs inside the source export (it must stay untouched)."""
    src, out = Path(source).resolve(), Path(out_dir).resolve()
    root = src if src.is_dir() else src.parent
    if src.is_dir() and (out == root or root in out.parents):
        raise WorkspaceError(f"output folder {out} is inside the source export {root}; choose another location")


def slug(label: str) -> str:
    if not LABEL.match(label or ""):
        raise WorkspaceError(f"invalid label {label!r}: use 1-64 letters, digits, space, dot, dash or underscore")
    return re.sub(r"[^a-z0-9]+", "-", label.lower()).strip("-")


def check_data_class(data_class: str | None, authorisation_ref: str | None = None) -> None:
    if data_class not in DATA_CLASSES:
        raise WorkspaceError(f"data class must be one of {DATA_CLASSES}, got {data_class!r}")
    if data_class == "customer" and len((authorisation_ref or "").strip()) < 3:
        raise WorkspaceError("customer data requires --authorisation-ref (the data owner's approval reference)")


def workspace_dir(data_class: str, org: str, assessment: str, base: Path | None = None) -> Path:
    check_data_class(data_class, "n/a")
    return Path(base if base is not None else WORKSPACES) / data_class / slug(org) / slug(assessment)


@contextlib.contextmanager
def workspace_lock(ws: Path):
    """Exclusive per-workspace lock (M6): a second concurrent run into the same workspace is refused."""
    ws.mkdir(parents=True, exist_ok=True)
    lock = ws / ".lock"
    try:
        fd = os.open(lock, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
    except FileExistsError as e:
        raise WorkspaceError(f"workspace {ws.name} is busy (another run is in progress)") from e
    try:
        os.write(fd, str(os.getpid()).encode())
        os.close(fd)
        yield
    finally:
        lock.unlink(missing_ok=True)


def bind(ws: Path, org: str, assessment: str, source: Path, fp: dict, data_class: str,
         authorisation_ref: str | None = None) -> None:
    """Create or re-use a workspace for exactly one source export."""
    check_data_class(data_class, authorisation_ref)
    meta_path = ws / "metadata.json"
    if meta_path.is_file():
        meta = read_json(meta_path)
        if meta["source_fingerprint"]["sha256"] != fp["sha256"]:
            raise WorkspaceError(f"workspace {ws} already holds a different source export "
                                 f"({meta['source_name']}); use a new assessment label")
    ws.mkdir(parents=True, exist_ok=True)
    write_json(meta_path, {"data_class": data_class, "authorisation_ref": authorisation_ref,
                           "organisation": org, "assessment": assessment,
                           "source_name": Path(str(source).replace("\\", "/")).name,
                           "source_fingerprint": fp, "outputs": "this folder (internal) and report/ (shareable)"})
