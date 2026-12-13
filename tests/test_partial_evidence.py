"""P4 partial evidence (owner-approved with conditions, 2026-11-28)."""
from __future__ import annotations

import pytest

from oreta.mapping import enrich, evidence_completeness


def ev(t, role="direct", outcome=None, state="evaluated_pass"):
    return {"test_id": t, "role": role, "outcome": outcome, "evidence_state": state}


def control(result, assurance, evidence):
    return {"id": "C", "domain": "D01", "tier": "recommended", "control_result": result, "assurance": assurance,
            "applicability": "Applicable", "applicability_reason": "", "licence_flag": None,
            "result_reason": "Direct tests passed on verified configuration.", "evidence": evidence}


def run_enrich(c, mapped):
    a = {"controls": [c]}
    cat = {"domains": {"D01": "x"}, "controls": [{"id": "C", "direct": mapped, "unassessed": [], "related": []}]}
    return enrich(a, {"tests": {}, "rules_version": "t"}, cat)["controls"][0]


def test_counts_exclude_not_applicable_and_include_absent():
    c = control("Baseline compliant", "verified", [
        ev("1", outcome="compliant_verified"), ev("2", outcome="not_applicable"),
        ev("3", role="unassessed", state="not_assessed_licence"), ev("4", outcome="unable")])
    e = evidence_completeness(c, ["1", "2", "3", "4", "5"])            # 5 absent from the export
    assert (e["mapped_tests"], e["not_applicable"], e["applicable_tests"]) == (5, 1, 4)
    assert (e["evaluated_tests"], e["unable_tests"], e["not_evaluated_tests"], e["absent_from_export"]) == (1, 1, 2, 1)
    assert not e["complete"] and e["label"] == "1 of 4 applicable tests evaluated"


def test_compliant_with_incomplete_evidence_is_partial():
    c = run_enrich(control("Baseline compliant", "verified",
                           [ev("1", outcome="compliant_verified"), ev("2", role="unassessed", state="not_assessed_licence")]),
                   ["1", "2"])
    assert c["assurance"] == "partial" and "cannot be presented as fully compliant" in c["result_reason"]


def test_fully_compliant_only_when_complete():
    c = run_enrich(control("Baseline compliant", "verified",
                           [ev("1", outcome="compliant_verified"), ev("2", outcome="not_applicable")]), ["1", "2"])
    assert c["assurance"] == "verified" and c["evidence_completeness"]["complete"]


@pytest.mark.parametrize("result,assurance", [("Baseline deviation", "confirmed"), ("Baseline deviation", "low_confidence")])
def test_deviations_are_never_altered_by_partial_evidence(result, assurance):
    c = run_enrich(control(result, assurance, [ev("1", outcome="deviation"),
                                               ev("2", role="unassessed", state="not_assessed_licence")]), ["1", "2"])
    assert (c["control_result"], c["assurance"]) == (result, assurance)
    assert c["evidence_completeness"]["label"] == "1 of 2 applicable tests evaluated"   # still shown


@pytest.mark.realdata
def test_reference_export_p4_effect_is_exactly_the_approved_change(real_run):
    _, o = real_run
    a = o["baseline_assessment.json"]
    partial = sorted(c["id"] for c in a["controls"] if c["assurance"] == "partial")
    assert partial == ["ORB-D02-01", "ORB-D03-01", "ORB-D03-04", "ORB-D06-04", "ORB-D07-07"]
    assert a["results_summary"] == {"Baseline deviation": 21, "Baseline compliant": 11, "Insufficient evidence": 34,
                                    "Not applicable": 1, "Unable to determine": 2}           # results unchanged
    assert a["rollup"]["D14"]["compliance_breakdown"] == {"fully_compliant": 4, "compliant_partial_evidence": 5,
                                                          "compliant_no_objects_in_scope": 2}
    for c in a["controls"]:
        if c["assurance"] == "verified" and c["control_result"] == "Baseline compliant":
            assert c["evidence_completeness"]["complete"]
