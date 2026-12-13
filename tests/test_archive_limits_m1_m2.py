"""Review R1 / M1 (expansion limits, fail safely) and M2 (ambiguous duplicate entries rejected)."""
from __future__ import annotations

import io
import json
import zipfile

import pytest

from oreta import discovery
from oreta.discovery import ArchiveRejected, _copy_limited, open_export
from oreta.pipeline import PipelineError, run

from .fixtures.synthetic.make_export import write


def zip_export(tmp_path, extra=None, dup=None, name="e.zip"):
    folder = write(tmp_path / f"src_{name}")
    z = tmp_path / name
    with zipfile.ZipFile(z, "w", zipfile.ZIP_DEFLATED) as zf:
        for p in folder.rglob("*"):
            if p.is_file():
                zf.write(p, p.relative_to(folder.parent).as_posix())
        for n, data in (extra or {}).items():
            zf.writestr(n, data)
        import warnings
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            for n, data in (dup or {}).items():
                zf.writestr(n, data)
    return z


def test_compression_bomb_rejected_before_extraction(tmp_path):
    z = zip_export(tmp_path, extra={"SyntheticExport/pad.bin": b"\0" * (8 * 1024 * 1024)})   # ~1000:1
    with pytest.raises(ArchiveRejected, match="ratio above"):
        open_export(z, tmp_path / "stage")
    assert not (tmp_path / "stage" / "SyntheticExport" / "pad.bin").exists()


def test_total_size_limit(tmp_path, monkeypatch):
    monkeypatch.setattr(discovery, "MAX_TOTAL_UNCOMPRESSED", 1_000)
    with pytest.raises(ArchiveRejected, match="expanded size"):
        open_export(zip_export(tmp_path), tmp_path / "stage")


def test_entry_count_limit(tmp_path, monkeypatch):
    monkeypatch.setattr(discovery, "MAX_ENTRIES", 3)
    with pytest.raises(ArchiveRejected, match="entries exceeds"):
        open_export(zip_export(tmp_path), tmp_path / "stage")


def test_streaming_limit_catches_lying_headers():
    budget = [10]
    with pytest.raises(ArchiveRejected, match="actual expanded size"):
        _copy_limited(io.BytesIO(b"x" * 100), io.BytesIO(), budget)


@pytest.mark.parametrize("dup_name", [
    "SyntheticExport/zt-export/assessment-output.json",          # exact duplicate
    "SyntheticExport/zt-export/Assessment-Output.JSON",          # case variant (same file on NTFS)
    "SyntheticExport\\zt-export\\assessment-output.json",        # separator variant
])
def test_ambiguous_duplicate_entries_rejected(tmp_path, dup_name):
    z = zip_export(tmp_path, dup={dup_name: json.dumps({"Tests": [{"TestId": "1", "TestStatus": "Passed"}]})})
    with pytest.raises(ArchiveRejected, match="duplicate"):
        open_export(z, tmp_path / "stage")


def test_rejected_archive_fails_safely_through_pipeline(tmp_path):
    z = zip_export(tmp_path, extra={"SyntheticExport/pad.bin": b"\0" * (8 * 1024 * 1024)})
    out = tmp_path / "out"
    with pytest.raises(ArchiveRejected):
        run(z, out)
    s = json.loads((out / "run_summary.json").read_text(encoding="utf-8"))
    assert s["status"] == "failed" and "archive rejected" in s["error"]
    assert not (out / "report").exists()


@pytest.mark.realdata
def test_real_export_within_limits(real_zip):
    with zipfile.ZipFile(real_zip) as zf:
        discovery.check_archive(zf.infolist())          # must not raise
