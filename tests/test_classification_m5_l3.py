"""Review R1 / M5 (no unclassified or mixed default output) and L3 (classification on every export)."""
from __future__ import annotations

import csv
import io
import json

import pytest

from oreta import cli
from oreta.pipeline import DEFAULT_OUT

from .fixtures.synthetic.make_export import write


def test_data_class_is_mandatory_for_every_run(tmp_path):
    with pytest.raises(SystemExit) as e:
        cli.main(["run", "--input", str(write(tmp_path / "a")), "--out", str(tmp_path / "o")])
    assert e.value.code == 2


def test_customer_data_must_use_a_workspace(tmp_path):
    assert cli.main(["run", "--input", str(write(tmp_path / "a")), "--data-class", "customer",
                     "--authorisation-ref", "DO-1", "--out", str(tmp_path / "o")]) == 1
    assert not (tmp_path / "o").exists()


@pytest.mark.parametrize("data_class", ["synthetic", "test_tenant"])
def test_shared_default_folder_only_for_default_test_tenant_export(tmp_path, data_class):
    before = (DEFAULT_OUT / "run_summary.json").read_bytes() if (DEFAULT_OUT / "run_summary.json").exists() else None
    rc = cli.main(["run", "--input", str(write(tmp_path / "a")), "--data-class", data_class, "--out", str(DEFAULT_OUT)])
    assert rc == 1                                                   # non-default input never lands in out/
    after = (DEFAULT_OUT / "run_summary.json").read_bytes() if (DEFAULT_OUT / "run_summary.json").exists() else None
    assert before == after


def test_dedicated_output_folder_records_class(tmp_path):
    assert cli.main(["run", "--input", str(write(tmp_path / "a")), "--data-class", "synthetic",
                     "--out", str(tmp_path / "o")]) == 0
    assert json.loads((tmp_path / "o" / "run_summary.json").read_text())["data_class"] == "synthetic"


def test_exports_carry_data_class_and_method_status(tmp_path):
    cli.main(["run", "--input", str(write(tmp_path / "a")), "--data-class", "synthetic", "--out", str(tmp_path / "o")])
    ex = tmp_path / "o" / "report" / "exports"
    about = {r["key"]: r["value"] for r in csv.DictReader(io.StringIO((ex / "about.csv").read_text(encoding="utf-8-sig")))}
    assert about["data_class"] == "synthetic" and about["approval_G2"].startswith("Scoring methodology")
    docx = pytest.importorskip("docx")
    text = "\n".join(p.text for p in docx.Document(ex / "executive_report.docx").paragraphs)
    assert "Data class: SYNTHETIC - not a customer deliverable" in text
    openpyxl = pytest.importorskip("openpyxl")
    wb = openpyxl.load_workbook(ex / "oreta_assessment.xlsx")
    rows = {r[0].value: r[1].value for r in wb["about"].iter_rows() if r[0].value}
    assert rows["Data class"] == "synthetic" and "G3" in rows["Method status"]


@pytest.mark.realdata
def test_partial_evidence_visible_in_csv_result_column(real_run):
    res, _ = real_run
    rows = list(csv.DictReader(io.StringIO((res.out_dir / "report" / "exports" / "baseline_assessment.csv")
                                           .read_text(encoding="utf-8-sig"))))
    partial = sorted(r["control_id"] for r in rows if r["result"] == "Compliant (partial evidence)")
    assert partial == ["ORB-D02-01", "ORB-D03-01", "ORB-D03-04", "ORB-D06-04", "ORB-D07-07"]
