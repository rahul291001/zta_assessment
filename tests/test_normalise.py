"""Unit tests for normalisation, on SYNTHETIC records (never presented as findings)."""
from __future__ import annotations

import pytest

from oreta.normalise import (clean_url, evidence_state, normalise_test, parse_description,
                             parse_tables, verdict_text)


@pytest.mark.parametrize("raw,expected", [
    ("\r\nPlain verdict.\n\nmore", "Plain verdict."),
    ("\r\n✅ **Pass**: Not synced.\r\n", "Not synced."),
    ("\r\n❌ **Fail**: Too open.\n", "Too open."),
    ("\r\n⚠️ Unable to retrieve.\n", "Unable to retrieve."),
    ("\r\n❌  Test 1 failed.\r\n", "Test 1 failed."),
    ("\r\n✅ **Nothing found.**\n", "**Nothing found.**"),  # bold verdict is not a label
    ("", None), (None, None), ("\r\n\r\n", None),
])
def test_verdict_text(raw, expected):
    assert verdict_text(raw) == expected


@pytest.mark.parametrize("status,code,state", [
    ("Passed", "", "evaluated_pass"), ("Failed", "", "evaluated_fail"),
    ("Investigate", "", "unable_to_determine"), ("Error", "", "unable_to_determine"),
    ("Skipped", "NoCompatibleLicenseFound", "not_assessed_licence"),
    ("Skipped", "NotLicensedEntraIDP1", "not_assessed_licence"),
    ("Skipped", "NotConnectedToService", "not_assessed_service_not_connected"),
    ("Skipped", "NotConnectedAzure", "not_assessed_service_not_connected"),
    ("Skipped", "NotApplicable", "not_applicable"),
    ("Planned", "UnderConstruction", "not_assessed_not_implemented"),
    ("Skipped", "SomethingNew", "not_assessed_other"),
])
def test_evidence_state(status, code, state):
    assert evidence_state({"TestStatus": status, "TestSkipped": code}) == state


def test_clean_url_strips_tracking_only():
    base = "https://learn.microsoft.com/a/b"
    assert clean_url(base + "?wt.mc_id=x_y#frag") == base
    kept = base + "?tabs=default&wt.mc_id=x#frag"
    assert clean_url(kept) == kept


def test_remediation_parsing():
    d = parse_description("Why it matters.\r\n\r\n**Remediation action**\r\n\r\nDo the thing.\r\n"
                          "- [Doc A](https://learn.microsoft.com/a?wt.mc_id=z#s)\r\n")
    assert d["rationale"] == "Why it matters."
    assert d["has_remediation_section"]
    assert d["remediation_actions"][1]["links"] == [{"text": "Doc A", "url": "https://learn.microsoft.com/a"}]
    assert parse_description("No section here")["remediation_actions"] == []


def test_tables():
    t = parse_tables("x\n| A | B |\n| :- | :- |\n| 1 | 2 |\n| 3 | 4 |\ntail")
    assert t == [{"headers": ["A", "B"], "rows": [["1", "2"], ["3", "4"]]}]


def test_int_id_normalised_and_type_kept():
    rec = {"TestId": 123, "TestStatus": "Passed", "TestSkipped": "", "TestMinimumLicense": "P1",
           "TestPillar": ["Data", "AI"], "TestResult": "ok"}
    f = normalise_test(rec, 7, "synthetic.json")
    assert (f["original_id"], f["original_id_type"]) == ("123", "int")
    assert f["minimum_license"] == ["P1"] and f["source_pillar"] == ["Data", "AI"]
    assert f["raw"] is rec and f["source_index"] == 7
