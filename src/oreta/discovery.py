"""Input discovery: accept a ZTA export folder or zip, locate the report by CONTENT.

The report is the JSON document whose top level holds a ``Tests`` list of objects with a
``TestId``. File names are never trusted.
"""
from __future__ import annotations

import shutil
import zipfile
import zlib
from dataclasses import dataclass, field
from pathlib import Path, PurePosixPath

from .fsutil import walk_files
from .jsonio import read_json, sha256_file

JUNK_PARTS = {"__MACOSX", ".DS_Store"}
MAX_CANDIDATE_BYTES = 200 * 1024 * 1024
# M1: archive expansion limits (first reference export: 259 entries, 9.4 MB expanded, max ratio 14.6:1)
MAX_TOTAL_UNCOMPRESSED = 2 * 1024 ** 3          # 2 GiB expanded in total
MAX_ENTRIES = 200_000
MAX_RATIO = 250                                 # per entry, for entries of at least RATIO_MIN_BYTES
RATIO_MIN_BYTES = 1024 * 1024


class DiscoveryError(RuntimeError):
    pass


@dataclass
class ExportBundle:
    """A located ZTA export. ``root`` is the directory paths are reported relative to."""

    input_path: Path
    input_kind: str  # "zip" | "folder"
    root: Path
    report_path: Path
    report: dict
    junk: list[str] = field(default_factory=list)
    symlinks: list[str] = field(default_factory=list)

    @property
    def export_dir(self) -> Path:
        return self.report_path.parent

    def rel(self, p: Path) -> str:
        return PurePosixPath(Path(p).resolve().relative_to(self.root.resolve())).as_posix()


def is_junk(rel_parts: tuple[str, ...]) -> bool:
    return any(p in JUNK_PARTS or p.startswith("._") for p in rel_parts)


class ArchiveRejected(DiscoveryError):
    """The archive is refused before or during extraction (limits, duplicates, unsafe paths)."""


def _entry_key(name: str) -> str:
    """Normalised entry identity: separators unified, case-folded (NTFS/APFS are case-insensitive)."""
    return PurePosixPath(name.replace("\\", "/")).as_posix().rstrip("/").casefold()


def check_archive(infos: list[zipfile.ZipInfo]) -> None:
    """M1/M2: refuse oversized, over-compressed, over-populated or ambiguous archives BEFORE extracting."""
    if len(infos) > MAX_ENTRIES:
        raise ArchiveRejected(f"archive rejected: {len(infos)} entries exceeds the limit of {MAX_ENTRIES}")
    total = sum(i.file_size for i in infos)
    if total > MAX_TOTAL_UNCOMPRESSED:
        raise ArchiveRejected(f"archive rejected: declared expanded size {total} bytes exceeds the limit of "
                              f"{MAX_TOTAL_UNCOMPRESSED} bytes")
    for i in infos:
        if i.file_size >= RATIO_MIN_BYTES and i.file_size > MAX_RATIO * max(i.compress_size, 1):
            raise ArchiveRejected(f"archive rejected: entry {i.filename!r} expands {i.file_size} bytes from "
                                  f"{i.compress_size} (ratio above {MAX_RATIO}:1)")
    seen: dict[str, str] = {}
    for i in infos:
        if i.is_dir():
            continue
        key = _entry_key(i.filename)
        if key in seen:
            raise ArchiveRejected(f"archive rejected: ambiguous duplicate entries {seen[key]!r} and {i.filename!r}")
        seen[key] = i.filename


def _copy_limited(src, dst, budget: list[int]) -> None:
    """Stream-copy while enforcing the total expanded size (declared sizes in headers can lie)."""
    while chunk := src.read(1 << 20):
        budget[0] -= len(chunk)
        if budget[0] < 0:
            raise ArchiveRejected(f"archive rejected: actual expanded size exceeds {MAX_TOTAL_UNCOMPRESSED} bytes")
        dst.write(chunk)


def _safe_extract(zip_path: Path, dest: Path) -> list[str]:
    """Extract a zip, refusing path traversal, bombs and ambiguous duplicates; junk entries are skipped and listed."""
    if dest.exists():
        shutil.rmtree(dest)
    dest.mkdir(parents=True)
    junk: list[str] = []
    root = dest.resolve()
    budget = [MAX_TOTAL_UNCOMPRESSED]
    links: list[str] = []
    try:
        zf = zipfile.ZipFile(zip_path)
    except (zipfile.BadZipFile, OSError) as e:
        raise ArchiveRejected(f"archive is corrupt or truncated: {e}") from e
    with zf:
        check_archive(zf.infolist())
        try:
            _extract_all(zf, dest, root, junk, links, budget)
        except DiscoveryError:                             # includes ArchiveRejected and unsafe paths: keep the reason
            raise
        except RuntimeError as e:                          # zipfile raises RuntimeError for encrypted entries
            raise ArchiveRejected(f"archive is encrypted or password-protected: {e}") from e
        except (zipfile.BadZipFile, zlib.error, EOFError, OSError, NotImplementedError, ValueError) as e:
            raise ArchiveRejected(f"archive is corrupt or uses an unsupported format: {type(e).__name__}: {e}") from e
    return junk + [f"symlink:{n}" for n in links]


def _extract_all(zf: zipfile.ZipFile, dest: Path, root: Path, junk: list[str], links: list[str],
                 budget: list[int]) -> None:
    for info in sorted(zf.infolist(), key=lambda i: i.filename):
        name = info.filename
        parts = PurePosixPath(name).parts
        if is_junk(parts):
            junk.append(name)
            continue
        if (info.external_attr >> 16) & 0o170000 == 0o120000:    # symlink entry: never materialised (L4)
            links.append(name)
            continue
        target = (dest / name).resolve()
        if root not in target.parents and target != root:
            raise DiscoveryError(f"unsafe path in zip: {name!r}")
        if info.is_dir():
            target.mkdir(parents=True, exist_ok=True)
            continue
        target.parent.mkdir(parents=True, exist_ok=True)
        with zf.open(info) as src, open(target, "xb") as dst:      # "x": never overwrite an extracted file
            _copy_limited(src, dst, budget)


def looks_like_report(obj: object) -> bool:
    """True if ``obj`` matches any schema profile: a non-empty list of test records carrying an ID field."""
    if not isinstance(obj, dict):
        return False
    from .schema import load_profiles
    for p in load_profiles():
        tests = obj.get(p.data["report"]["tests_section"])
        if (isinstance(tests, list) and len(tests) > 0
                and all(isinstance(t, dict) and p.key(t, "id") is not None for t in tests)):
            return True
    return False


def _has_empty_test_list(obj: object) -> bool:
    if not isinstance(obj, dict):
        return False
    from .schema import load_profiles
    return any(obj.get(p.data["report"]["tests_section"]) == [] for p in load_profiles())


def find_report(root: Path) -> Path:
    candidates: list[Path] = []
    empty: list[Path] = []
    files, _links = walk_files(root)
    for p in [f for f in files if f.suffix.lower() == ".json"]:
        rel_parts = p.relative_to(root).parts
        if is_junk(rel_parts) or p.stat().st_size > MAX_CANDIDATE_BYTES:
            continue
        try:
            obj = read_json(p)
        except (ValueError, UnicodeDecodeError):
            continue
        if looks_like_report(obj):
            candidates.append(p)
        elif _has_empty_test_list(obj):
            empty.append(p)
    if not candidates and empty:
        raise DiscoveryError(f"a ZTA report was found ({empty[0].name}) but it contains no tests; "
                             "the assessment is empty or was interrupted")
    if not candidates:
        raise DiscoveryError("no ZTA report found: no JSON file with a test list carrying test IDs "
                             "(is this a Zero Trust Assessment export?)")
    if len(candidates) > 1:
        hashes = {sha256_file(c) for c in candidates}
        if len(hashes) > 1:
            raise DiscoveryError("multiple different ZTA reports found: "
                                 + ", ".join(str(c.relative_to(root)) for c in candidates))
    return candidates[0]


def open_export(input_path: Path, staging: Path) -> ExportBundle:
    """Open a folder or zip. Zips are extracted to ``staging`` (wiped first)."""
    input_path = Path(input_path)
    if not input_path.exists():
        raise DiscoveryError(f"input not found: {input_path}")
    junk: list[str] = []
    links: list[str] = []
    if input_path.is_file():
        with open(input_path, "rb") as fh:
            magic = fh.read(4)
        if not zipfile.is_zipfile(input_path):
            if magic.startswith(b"PK"):
                raise ArchiveRejected("archive is corrupt or truncated (zip signature present, structure invalid)")
            raise DiscoveryError("input is neither a ZTA export folder nor a zip archive")
        extracted = _safe_extract(input_path, staging)
        junk = [j for j in extracted if not j.startswith("symlink:")]
        links = [j[len("symlink:"):] for j in extracted if j.startswith("symlink:")]
        root, kind = staging, "zip"
    elif input_path.is_dir():
        # Paths are reported relative to the folder's parent so that a folder and the zip of
        # that folder yield identical source_file values.
        root, kind = input_path.parent, "folder"
        files, link_paths = walk_files(input_path)
        junk = sorted(p.relative_to(root).as_posix() for p in files if is_junk(p.relative_to(root).parts))
        links = sorted(p.relative_to(root).as_posix() for p in link_paths)
    else:
        raise DiscoveryError(f"input must be a folder or a zip file: {input_path}")
    search_root = root if kind == "zip" else input_path
    report_path = find_report(search_root)
    return ExportBundle(input_path=input_path, input_kind=kind, root=root,
                        report_path=report_path, report=read_json(report_path), junk=junk, symlinks=links)


def classify_file(rel_path: str, report_rel: str) -> str:
    p = PurePosixPath(rel_path)
    if rel_path == report_rel:
        return "report_json"
    parts = p.parts
    if "logs" in parts:
        return "log"
    if p.suffix == ".db":
        return "database_duckdb"
    if p.suffix == ".html":
        return "report_html"
    if p.name == "ztConfig.json":
        return "config"
    if p.name.endswith("-model.json"):
        return "entity_model"
    if p.suffix == ".json" and len(parts) >= 2 and p.name.startswith(parts[-2] + "-"):
        return "entity_data"
    if p.suffix == ".json":
        return "other_json"
    return "other"


def manifest(bundle: ExportBundle) -> dict:
    scan_root = bundle.root if bundle.input_kind == "zip" else bundle.input_path
    report_rel = bundle.rel(bundle.report_path)
    files = []
    for p in walk_files(scan_root)[0]:
        rel = bundle.rel(p)
        if is_junk(PurePosixPath(rel).parts):
            continue
        files.append({"path": rel, "bytes": p.stat().st_size, "sha256": sha256_file(p),
                      "kind": classify_file(rel, report_rel)})
    kinds: dict[str, int] = {}
    for f in files:
        kinds[f["kind"]] = kinds.get(f["kind"], 0) + 1
    return {
        "input_kind": bundle.input_kind,
        "input_name": bundle.input_path.name,
        "input_sha256": sha256_file(bundle.input_path) if bundle.input_path.is_file() else None,
        "report_file": report_rel,
        "report_identified_by": "content: top-level 'Tests' list whose items carry 'TestId'",
        "junk_skipped": bundle.junk,
        "file_kinds": dict(sorted(kinds.items())),
        "files": files,
    }
