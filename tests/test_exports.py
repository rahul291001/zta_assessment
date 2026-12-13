"""Exports and the executive report: reconcile with the dashboard, carry no tenant identifiers."""
from __future__ import annotations

import csv
import io
import json
import zipfile

import pytest

from .test_recommendations_redaction import identifiers  # noqa: F401  (fixture)

pytestmark = pytest.mark.realdata


def _csv(path):
    return list(csv.DictReader(io.StringIO(path.read_text(encoding="utf-8-sig"))))


def test_exports_reconcile_with_dashboard(real_run):
    res, _ = real_run
    ex = res.out_dir / "report" / "exports"
    d = json.loads((res.out_dir / "report" / "dashboard.json").read_text(encoding="utf-8"))
    assert len(_csv(ex / "findings_all.csv")) == 362
    top = _csv(ex / "top10.csv")
    primary = d["meta"]["primary_view"]
    assert primary == "correlated"
    assert [r["issue_id"] for r in top] == [i["issue_id"] for i in d["prioritisation"][primary]["top"]]
    assert all(r["severity_max"] and r["confidence_min"] and r["control_tests"] for r in top)
    backup = _csv(ex / "backup.csv")
    assert backup and all(r["why_not_top"] for r in backup)
    assert len(_csv(ex / "baseline_assessment.csv")) == len(d["controls"])
    assert len(_csv(ex / "top10_individual_controls.csv")) == len(d["prioritisation"]["individual"]["top"])
    sections = [r["section"] for r in backup]
    assert sections == sorted(sections, key=lambda s: s != "confirmed_deviation")   # confirmed first
    assert (ex / "executive_report.docx").is_file() and (ex / "oreta_assessment.xlsx").is_file()
    assert set(res.report_outputs) >= {"report/exports/top10.csv", "report/exports/assessment.json"}


def test_no_identifiers_in_any_export(real_run, identifiers):  # noqa: F811
    res, _ = real_run
    ex = res.out_dir / "report" / "exports"
    leaks = []
    for p in sorted(ex.iterdir()):
        if p.suffix in (".docx", ".xlsx"):
            with zipfile.ZipFile(p) as zf:
                text = " ".join(zf.read(n).decode("utf-8", "ignore") for n in zf.namelist() if n.endswith(".xml"))
        else:
            text = p.read_text(encoding="utf-8-sig")
        low = text.casefold()
        leaks += [f"{p.name}: {i[:3]}..." for i in identifiers if i.casefold() in low]
    assert not leaks, leaks


def test_report_has_no_raw_markdown(real_run):
    docx = pytest.importorskip("docx")
    res, _ = real_run
    t = "\n".join(p.text for p in docx.Document(res.out_dir / "report" / "exports" / "executive_report.docx").paragraphs)
    assert "](" not in t and "**" not in t
    assert "approved with conditions" in t.lower()     # method status is stated
    assert "not presented as confirmed security failures" in t
