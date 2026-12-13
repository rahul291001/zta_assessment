"""MVP presentation (2026-12-02): the executive report reads in plain language and contains no scoring
values or formula (owner decision); machine-readable exports keep every existing column and gain a trailing
``pillar`` column. Scores themselves are untouched (see test_scoring / reference datasets)."""
from __future__ import annotations

import csv
import io
import json
import re

import pytest

from oreta import cli

from .fixtures.synthetic.make_rich_export import write as write_rich

OLD_BASELINE_COLUMNS = ["control_id", "domain", "name", "tier", "result", "assurance", "evidence_completeness",
                        "evaluated_tests", "applicable_tests", "applicability", "applicability_reason",
                        "direct_tests", "result_reason"]


@pytest.fixture(scope="module")
def rich_out(tmp_path_factory):
    t = tmp_path_factory.mktemp("mvp")
    assert cli.main(["run", "--input", str(write_rich(t / "in")), "--data-class", "synthetic", "--out", str(t / "o")]) == 0
    return t / "o"


def test_report_contains_no_scoring_values_or_formula(rich_out):
    """Owner decision 2026-12-02: the scoring calculation is removed from the report completely."""
    docx = pytest.importorskip("docx")
    doc = docx.Document(rich_out / "report" / "exports" / "executive_report.docx")
    text = "\n".join(p.text for p in doc.paragraphs)
    cells = [c.text for t in doc.tables for row in t.rows for c in row.cells]
    for heading in ("1. Executive summary", "2. Findings at a glance", "3. Detailed findings",
                    "4. Results needing confirmation", "5. What could not be assessed", "6. About this report"):
        assert heading in text
    # owner request 2026-12-07: consultant layout per finding
    assert "What we found" in text and "What we recommend" in text and "Effort:" in text and "User impact:" in text
    assert "What the assessment found:" not in text and "How to fix:" not in text
    # Owner decision 2026-12-07: fixes are in the report; the internal website is never mentioned
    assert "oreta website" not in text.lower() and not any("oreta website" in c.lower() for c in cells)
    assert "Fix together with:" not in text and "Target configuration:" not in text
    assert "ORB-" not in text and not any("ORB-" in c for c in cells)       # no internal baseline control IDs
    assert "security settings" in text and "Top-priority findings" in text
    assert not re.search(r"0\.40|0\.35|0\.25|×|\bseverity\b|\bconfidence \d|Priority \d\.\d", text, re.I)
    assert not any(re.fullmatch(r"\d\.\d{2,3}", c.strip()) for c in cells)     # no score cells in any table
    assert not any("cut-off" in c or "shortfall" in c for c in cells)        # numeric why_not_top text absent


def test_report_holds_only_the_top10_findings(rich_out):
    """Owner request 2026-12-07: the report holds only the Top 10 priority findings as the website lists them,
    each with its ZTA checks, Microsoft's risk level, the recommendation level and the user impact."""
    docx = pytest.importorskip("docx")
    from oreta.report import display_title, top_findings
    d = json.loads((rich_out / "report" / "dashboard.json").read_text(encoding="utf-8"))
    top = top_findings(d)
    assert len(top) == len(d["prioritisation"][d["meta"]["primary_view"]]["top"]) and 0 < len(top) <= 10
    doc = docx.Document(rich_out / "report" / "exports" / "executive_report.docx")
    h3 = [p.text for p in doc.paragraphs if p.style.name == "Heading 3"]
    assert h3 == [f"{n}. {display_title(f['issue'])}" for n, f in enumerate(top, 1)]
    text = "\n".join(p.text for p in doc.paragraphs)
    assert "Further findings" not in text
    trace = [p.text for p in doc.paragraphs if "ZTA checks:" in p.text]
    footers = [p.text for p in doc.paragraphs if p.text.startswith("Risk:")]
    assert len(trace) == len(footers) == len(top)
    for t, ft, e in zip(trace, footers, top):
        assert all(c["test"]["test_id"] in t for c in e["checks"])          # traceability to ZTA test IDs
        assert t.split(" · ")[0] in ("Required", "Recommended", "Optional")
        assert re.match(r"Risk: (High|Medium|Low|Not rated)\s+Effort: \S+\s+User impact: \S+", ft)
    # exactly one guidance link per finding at most
    guidance = [p for p in doc.paragraphs if p.text.startswith("Microsoft guidance:")]
    assert len(guidance) <= len(top)
    assert all(len(p._p.findall(".//{http://schemas.openxmlformats.org/wordprocessingml/2006/main}hyperlink")) == 1
               for p in guidance)
    assert all(t.get("zta_description") is not None for t in d["tests"] if t["evidence_state"] == "evaluated_fail")


def test_exports_keep_existing_columns_and_add_pillar(rich_out):
    rows = list(csv.DictReader(io.StringIO((rich_out / "report" / "exports" / "baseline_assessment.csv")
                                           .read_text(encoding="utf-8-sig"))))
    assert list(rows[0])[:len(OLD_BASELINE_COLUMNS)] == OLD_BASELINE_COLUMNS and list(rows[0])[-1] == "pillar"
    assert {r["pillar"] for r in rows} == {"Identity", "Devices", "Network", "Infrastructure", "Data", "Security Operations", "AI"}   # 0.4.0: all seven areas
    top = list(csv.DictReader(io.StringIO((rich_out / "report" / "exports" / "top10.csv").read_text(encoding="utf-8-sig"))))
    assert top and all(r["priority"] and r["severity_max"] and r["confidence_min"] for r in top)   # unchanged format


def test_dashboard_dataset_carries_pillars(rich_out):
    d = json.loads((rich_out / "report" / "dashboard.json").read_text(encoding="utf-8"))
    order = sorted(d["pillars"], key=lambda p: d["pillars"][p]["order"])     # JSON keys are sorted on write
    assert order == ["identity", "devices", "network", "infrastructure", "data", "security_operations", "ai"]
    assert all(c["pillar"] in d["pillars"] for c in d["controls"])
    assert sum(p["controls"] for p in d["pillars"].values()) == len(d["controls"])
