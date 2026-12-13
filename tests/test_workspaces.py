"""P6: assessment workspaces, source immutability, isolation between runs."""
from __future__ import annotations

import json

import pytest

from oreta import cli, pipeline
from oreta.pipeline import PipelineError, run
from oreta.workspace import WorkspaceError, assert_outside, bind, fingerprint, slug, workspace_dir

from .fixtures.synthetic.make_export import write


def test_folder_fingerprint_detects_any_change(tmp_path):
    src = write(tmp_path / "a")
    before = fingerprint(src)
    assert before["kind"] == "folder" and before["files"] > 3
    assert fingerprint(src) == before                                   # stable
    f = next(p for p in src.rglob("*.json"))
    f.write_bytes(f.read_bytes() + b" ")
    assert fingerprint(src)["sha256"] != before["sha256"]


def test_source_is_untouched_by_a_run(tmp_path):
    src = write(tmp_path / "in")
    before = fingerprint(src)
    files_before = sorted(p.relative_to(src).as_posix() for p in src.rglob("*"))
    run(src, tmp_path / "out")
    assert fingerprint(src) == before
    assert sorted(p.relative_to(src).as_posix() for p in src.rglob("*")) == files_before
    s = json.loads((tmp_path / "out" / "run_summary.json").read_text(encoding="utf-8"))
    assert s["source_integrity"]["unchanged"]


def test_output_inside_source_is_refused(tmp_path):
    src = write(tmp_path / "in")
    with pytest.raises(WorkspaceError):
        assert_outside(src, src / "out")
    with pytest.raises(WorkspaceError):
        run(src, src / "zt-export" / "out")


def test_source_change_during_run_aborts(tmp_path, monkeypatch):
    src = write(tmp_path / "in")
    real = fingerprint
    calls = {"n": 0}

    def changing(p):
        calls["n"] += 1
        fp = real(p)
        return fp if calls["n"] == 1 else {**fp, "sha256": "0" * 64}
    monkeypatch.setattr(pipeline, "fingerprint", changing)
    with pytest.raises(PipelineError, match="source export changed"):
        run(src, tmp_path / "out")


def test_labels_validated_and_slugged():
    assert slug("Contoso Ltd") == "contoso-ltd" and slug("ZTA 2026.11_v2") == "zta-2026-11-v2"
    for bad in ("", "../etc", "a/b", "x" * 65, ".hidden"):
        with pytest.raises(WorkspaceError):
            slug(bad)


def test_workspace_bound_to_one_source(tmp_path):
    a, b = write(tmp_path / "a"), write(tmp_path / "b", include_unknown=True)
    ws = workspace_dir("synthetic", "Org A", "Q1", base=tmp_path / "ws")
    bind(ws, "Org A", "Q1", a, fingerprint(a), "synthetic")
    bind(ws, "Org A", "Q1", a, fingerprint(a), "synthetic")            # same export again: fine
    with pytest.raises(WorkspaceError, match="different source"):
        bind(ws, "Org A", "Q1", b, fingerprint(b), "synthetic")


def test_cli_workspaces_are_isolated(tmp_path, monkeypatch):
    monkeypatch.setattr("oreta.workspace.WORKSPACES", tmp_path / "ws")
    a, b = write(tmp_path / "a"), write(tmp_path / "b", include_unknown=True)
    syn = ["--data-class", "synthetic"]
    assert cli.main(["run", "--input", str(a), "--org", "Org A", "--assessment", "Q1", *syn]) == 0
    assert cli.main(["run", "--input", str(b), "--org", "Org B", "--assessment", "Q1", *syn]) == 0
    assert cli.main(["run", "--input", str(b), "--org", "Org A", "--assessment", "Q1", *syn]) == 1   # refused: mixing
    sa = json.loads((tmp_path / "ws/synthetic/org-a/q1/output/run_summary.json").read_text(encoding="utf-8"))
    sb = json.loads((tmp_path / "ws/synthetic/org-b/q1/output/run_summary.json").read_text(encoding="utf-8"))
    assert sa["data_class"] == sb["data_class"] == "synthetic"
    assert sa["source_integrity"]["before"]["sha256"] != sb["source_integrity"]["before"]["sha256"]
    assert sa["catalogue_drift"]["export_tests_unknown_to_catalogue"]["evaluated"] == []
    assert sb["catalogue_drift"]["export_tests_unknown_to_catalogue"]["evaluated"] == ["99901"]


def test_data_classes_are_separated_and_customer_needs_authorisation(tmp_path, monkeypatch):
    """Owner clarification 2026-11-28: test-tenant, synthetic and customer data stay apart."""
    monkeypatch.setattr("oreta.workspace.WORKSPACES", tmp_path / "ws")
    a = write(tmp_path / "a")
    base = ["run", "--input", str(a), "--org", "Org", "--assessment", "Q1"]
    with pytest.raises(SystemExit):                                    # data class is mandatory (argparse)
        cli.main(base)
    assert cli.main([*base, "--data-class", "customer"]) == 1          # customer without authorisation: refused
    assert not (tmp_path / "ws" / "customer").exists()
    assert cli.main([*base, "--data-class", "customer", "--authorisation-ref", "DO-2026-001"]) == 0
    meta = json.loads((tmp_path / "ws/customer/org/q1/metadata.json").read_text(encoding="utf-8"))
    assert meta["data_class"] == "customer" and meta["authorisation_ref"] == "DO-2026-001"
    assert cli.main([*base, "--data-class", "synthetic"]) == 0          # same labels, other class: separate folder
    assert (tmp_path / "ws/synthetic/org/q1/metadata.json").is_file()
    with pytest.raises(WorkspaceError):
        workspace_dir("production", "Org", "Q1")
