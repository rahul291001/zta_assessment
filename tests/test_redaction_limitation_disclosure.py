"""Owner decision 2026-11-28 (R1-residual deferred): when the Group or Device inventory is missing, result text
is NOT withheld, but the limitation is disclosed in the compatibility report, the dashboard dataset and every
shareable export, and complete redaction is never claimed. SYNTHETIC data only."""
from __future__ import annotations

import csv
import io
import json

import pytest

from oreta.pipeline import run
from oreta.redact import disclosure

from .fixtures.synthetic.make_rich_export import write as write_rich


def test_disclosure_text_never_claims_completeness_with_gaps():
    full = disclosure({"zta_result_text_withheld": False, "free_text_limitations": []})
    assert "LIMITATION" not in full and "not complete" not in full
    gap = disclosure({"zta_result_text_withheld": False,
                      "free_text_limitations": [{"entity": "Group", "objects_in_tenant": 3}]})
    assert "LIMITATION" in gap and "group names" in gap and "Redaction is not complete" in gap


@pytest.fixture(scope="module")
def no_group_inventory(tmp_path_factory):
    d = tmp_path_factory.mktemp("nogroup")
    src = write_rich(d / "in")
    for sub in list(src.rglob("Group")) + list(src.rglob("Device")):
        if sub.is_dir():
            for f in sub.iterdir():
                f.unlink()
            sub.rmdir()
    run(src, d / "out")
    return d / "out"


def test_compatibility_warns_and_coverage_records_gap(no_group_inventory):
    compat = json.loads((no_group_inventory / "compatibility.json").read_text(encoding="utf-8"))
    w = [x for x in compat["warnings"] if x["code"] == "redaction_incomplete"]
    assert w and set(w[0]["entities"]) == {"Group", "Device"}
    assert compat["redaction"]["complete"] is False
    assert compat["redaction"]["zta_result_text_withheld"] is False        # text is not hidden (owner decision)


def test_dashboard_and_exports_disclose(no_group_inventory):
    dash = json.loads((no_group_inventory / "report" / "dashboard.json").read_text(encoding="utf-8"))
    assert "Redaction is not complete" in dash["meta"]["redaction"]
    assert [g["entity"] for g in dash["meta"]["redaction_coverage"]["free_text_limitations"]] == ["Group", "Device"]
    ex = no_group_inventory / "report" / "exports"
    about = {r["key"]: r["value"] for r in csv.DictReader(io.StringIO((ex / "about.csv").read_text(encoding="utf-8-sig")))}
    assert "Redaction is not complete" in about["redaction"]
    from openpyxl import load_workbook
    vals = [c.value for row in load_workbook(ex / "oreta_assessment.xlsx")["about"].iter_rows() for c in row]
    assert any(isinstance(v, str) and "Redaction is not complete" in v for v in vals)
    from docx import Document
    text = "\n".join(p.text for p in Document(str(ex / "executive_report.docx")).paragraphs)
    assert "Redaction is not complete" in text


def test_complete_inventories_make_no_limitation_claim(tmp_path):
    src = write_rich(tmp_path / "in")
    exp = next(src.rglob("ZeroTrustAssessmentReport.json")).parent
    for entity in ("Group", "Device"):
        (exp / entity).mkdir()
        (exp / entity / f"{entity}-0.json").write_text(json.dumps({"value": [
            {"displayName": f"Synthetic {entity} {n:03d}"} for n in range(5)]}), encoding="utf-8")
    run(src, tmp_path / "out")
    compat = json.loads((tmp_path / "out" / "compatibility.json").read_text(encoding="utf-8"))
    assert not [x for x in compat["warnings"] if x["code"] == "redaction_incomplete"]
    assert compat["redaction"]["free_text_limitations"] == [] and compat["redaction"]["complete"] is True
