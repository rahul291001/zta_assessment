"""Review R1 / M4: incomplete or failed runs can never appear as valid completed assessments."""
from __future__ import annotations

import json

import pytest

from oreta import exports, pipeline
from oreta.pipeline import PipelineError, run

from .fixtures.synthetic.make_export import write


def summary(out):
    return json.loads((out / "run_summary.json").read_text(encoding="utf-8"))


def no_staging_left(parent):
    return not [p for p in parent.iterdir() if ".staging-" in p.name or ".old-" in p.name]


def test_successful_run_is_published_complete(tmp_path):
    out = tmp_path / "out"
    res = run(write(tmp_path / "in"), out)
    assert res.out_dir == out and summary(out)["status"] == "ok"
    assert (out / "report" / "dashboard.json").is_file() and (out / pipeline.OUTPUT_MARKER).is_file()
    assert no_staging_left(tmp_path)


def test_rerun_replaces_stale_files(tmp_path):
    out = tmp_path / "out"
    run(write(tmp_path / "in"), out)
    (out / "prioritisation_preview.json").write_text("{}")          # file from an older pipeline version
    run(write(tmp_path / "in2"), out)
    assert not (out / "prioritisation_preview.json").exists()


def test_integrity_failure_leaves_only_diagnostics(tmp_path, monkeypatch):
    out = tmp_path / "out"
    run(write(tmp_path / "in"), out)                                # an earlier valid run exists
    real, calls = pipeline.fingerprint, {"n": 0}

    def changing(p):
        calls["n"] += 1
        fp = real(p)
        return fp if calls["n"] == 1 else {**fp, "sha256": "0" * 64}
    monkeypatch.setattr(pipeline, "fingerprint", changing)
    with pytest.raises(PipelineError, match="source export changed"):
        run(write(tmp_path / "in3"), out)
    s = summary(out)
    assert s["status"] == "failed" and "source export changed" in s["error"]
    assert not (out / "report").exists() and not (out / "prioritisation.json").exists()
    assert no_staging_left(tmp_path)


def test_crash_mid_run_leaves_no_mixed_outputs(tmp_path, monkeypatch):
    out = tmp_path / "out"
    run(write(tmp_path / "in"), out)
    monkeypatch.setattr(exports, "build_all", lambda *a, **k: (_ for _ in ()).throw(RuntimeError("disk full")))
    with pytest.raises(RuntimeError):
        run(write(tmp_path / "in2"), out)
    assert summary(out)["status"] == "failed"
    remaining = {p.name for p in out.iterdir()}
    assert remaining <= {"run_summary.json", "compatibility.json", pipeline.OUTPUT_MARKER}
    assert no_staging_left(tmp_path)


def test_failed_run_not_served_by_api(tmp_path, monkeypatch):
    fastapi = pytest.importorskip("fastapi")  # noqa: F841
    from fastapi.testclient import TestClient

    from oreta import api
    out = tmp_path / "default"
    with pytest.raises(PipelineError):
        _fail_run(tmp_path, out, monkeypatch)                       # integrity mismatch -> failed run
    monkeypatch.setattr(api, "DEFAULT_OUT", out)
    monkeypatch.setattr(api, "WORKSPACES", tmp_path / "ws")
    c = TestClient(api.create_app(port=8765, token="x" * 40), base_url="http://127.0.0.1:8765")
    assert c.get("/api/runs", headers={"X-Oreta-Session": "x" * 40}).json() == []
    assert c.get("/api/runs/default/dashboard", headers={"X-Oreta-Session": "x" * 40}).status_code == 404


def _fail_run(tmp_path, out, monkeypatch):
    monkeypatch.setattr(pipeline, "fingerprint", lambda p, n={"c": 0}: (n.update(c=n["c"] + 1) or {"sha256": str(n["c"])}))
    run(write(tmp_path / "in"), out, data_class="test_tenant")


@pytest.mark.parametrize("setup", ["file_in_folder", "plain_file"])
def test_destination_guard_protects_unrelated_folders(tmp_path, setup):
    dest = tmp_path / "Documents"
    if setup == "file_in_folder":
        dest.mkdir()
        (dest / "thesis.docx").write_text("precious")
    else:
        dest.write_text("precious")
    with pytest.raises(PipelineError, match="not an Oreta output folder"):
        run(write(tmp_path / "in"), dest)
    assert (dest / "thesis.docx").read_text() == "precious" if setup == "file_in_folder" else dest.read_text() == "precious"


def test_publish_survives_windows_folder_lock(tmp_path, monkeypatch):
    """Managed Windows machines block renames while antivirus scans fresh files (WinError 5): publishing
    must not rename anything at all, and must replace an earlier run's outputs completely."""
    import os
    stage, final = tmp_path / ".out.staging-x", tmp_path / "out"
    (stage / "report").mkdir(parents=True)
    (stage / "run_summary.json").write_text('{"status": "ok"}', encoding="utf-8")
    (stage / "report" / "dashboard.json").write_text("{}", encoding="utf-8")
    final.mkdir()
    (final / "stale.json").write_text("{}", encoding="utf-8")

    def blocked(*a, **k):
        raise PermissionError(5, "Access is denied")
    monkeypatch.setattr(os, "replace", blocked)
    monkeypatch.setattr(os, "rename", blocked)
    pipeline._publish(stage, final)
    assert (final / "run_summary.json").read_text(encoding="utf-8") == '{"status": "ok"}'
    assert (final / "report" / "dashboard.json").is_file()
    assert not (final / "stale.json").exists() and not stage.exists()
