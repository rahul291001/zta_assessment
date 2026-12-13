"""Correlation engine: evidenced vs potential groups, corroboration, no double counting."""
from __future__ import annotations

import pytest

from oreta.correlation import config_object, correlate, load_rules
from oreta.normalise import normalise_test

RULES = load_rules()


@pytest.mark.parametrize("resource,obj", [
    ("policies/authorizationpolicy", "authorizationpolicy"),
    ("authenticationmethodspolicy/authenticationmethodconfigurations/fido2", "authenticationmethodspolicy"),
    ("policies/authenticationmethodspolicy/authenticationmethodconfigurations/temporaryaccesspass", "authenticationmethodspolicy"),
    ("policies/crosstenantaccesspolicy/default", "crosstenantaccesspolicy"),
    ("legacy/policies", "legacy/policies"),
    ("settings", "directorysettings"),
    ("users", None), ("subscribedskus", None), ("serviceprincipals", None), ("directory/recommendations", None),
])
def test_configuration_objects_exclude_inventory_reads(resource, obj):
    assert config_object(resource, RULES) == obj


def control(cid, tests, result="Baseline deviation", outcome="deviation"):
    return {"id": cid, "name": cid, "control_result": result, "evidence":
            [{"test_id": t, "role": "direct", "outcome": outcome} for t in tests]}


def test_shared_object_groups_need_two_controls_and_are_evidenced():
    a = {"controls": [control("A", ["1"]), control("B", ["2"]), control("C", ["3"]), control("D", ["4"], "Baseline compliant", "compliant_verified")]}
    src = {"1": ["policies/authorizationpolicy"], "2": ["policies/authorizationpolicy"],
           "3": ["policies/deviceregistrationpolicy"], "4": ["policies/authorizationpolicy"]}
    r = correlate(a, [], src, RULES)
    sc = [g for g in r["groups"] if g["kind"] == "shared_configuration"]
    assert [(g["configuration_object"], g["controls"]) for g in sc] == [("authorizationpolicy", ["A", "B"])]
    assert sc[0]["label"] == "evidenced_shared_configuration" and sc[0]["root_cause_status"] == "potential"
    assert "4" not in sc[0]["tests"]                          # compliant test is not part of a weakness group
    assert r["scoring_groups"][0]["controls"] == ["A", "B"]


def test_a_control_sits_in_only_one_scoring_group():
    a = {"controls": [control("A", ["1", "2"]), control("B", ["3"]), control("C", ["4"]), control("D", ["5"])]}
    src = {"1": ["policies/authorizationpolicy"], "3": ["policies/authorizationpolicy"], "5": ["policies/authorizationpolicy"],
           "2": ["policies/deviceregistrationpolicy"], "4": ["policies/deviceregistrationpolicy"]}
    r = correlate(a, [], src, RULES)
    claimed = [c for g in r["scoring_groups"] for c in g["controls"]]
    assert len(claimed) == len(set(claimed))
    assert {g["configuration_object"] for g in r["scoring_groups"]} == {"authorizationpolicy"}  # devreg left with 1 free control


def test_thematic_groups_are_potential_and_never_scored():
    a = {"controls": [control("X", ["21848"]), control("Y", ["21811"])]}
    r = correlate(a, [], {}, RULES)
    th = [g for g in r["groups"] if g["kind"] == "thematic_hypothesis"]
    assert th and all(g["label"] == "potential_common_weakness" for g in th)
    assert not r["scoring_groups"]


def recs_finding(rows):
    body = "\r\nFound unaddressed Entra recommendations.\n\n| Display Name | Status |\n| :-- | :-- |\n" + "".join(f"| {r} | active |\n" for r in rows)
    return normalise_test({"TestId": "21866", "TestStatus": "Failed", "TestSkipped": "", "TestResult": body}, 0, "s")


def test_corroboration_and_redundancy():
    a = {"controls": [control("ORB-D03-03", ["21813"]), control("ORB-D06-01", ["21776"]), control("ORB-D10-01", ["21866"])]}
    full = recs_finding(["Designate more than one global admin", "Do not allow users to grant consent to unreliable applications"])
    r = correlate(a, [full], {}, RULES)
    assert {c["control"] for c in r["corroborations"]} == {"ORB-D03-03", "ORB-D06-01"}
    assert r["redundant_controls"] == {"ORB-D10-01": {"explained_by_controls": ["ORB-D03-03", "ORB-D06-01"], "source_tests": ["21866"]}}
    # an unmapped recommendation means the control carries its own weakness: not redundant
    partial = recs_finding(["Designate more than one global admin", "Remove unused applications"])
    assert correlate(a, [partial], {}, RULES)["redundant_controls"] == {}


@pytest.mark.realdata
def test_real_correlation(real_run):
    _, out = real_run
    c = out["correlation.json"]
    sc = {g["configuration_object"]: g["controls"] for g in c["scoring_groups"]}
    assert sc["authorizationpolicy"] == ["ORB-D01-01", "ORB-D05-02", "ORB-D06-01", "ORB-D06-02",
                                         "ORB-D07-04", "ORB-D07-05", "ORB-D09-01"]
    assert set(sc) == {"authorizationpolicy", "authenticationmethodspolicy", "deviceregistrationpolicy"}
    assert set(c["redundant_controls"]) == {"ORB-D10-01"}
    for g in c["groups"]:
        assert g["rationale"] and g["tests"] and g["controls"]          # every group explains itself
    p = out["prioritisation.json"]
    assert p["primary_view"] == "correlated"
    w = p["views"]["correlated"]
    assert w["buckets"]["reconciles"]
    assert len(w["top"]) == 9 and "not padded" in w["top_statement"]
    ranked_controls = {x for i in w["top"] + w["backup"] for x in i["controls"]}
    deviations = {x["id"] for x in out["baseline_assessment.json"]["controls"] if x["control_result"] == "Baseline deviation"}
    assert ranked_controls == deviations                                # nothing dropped by grouping


@pytest.mark.realdata
def test_g3_grouped_issues_preserve_every_finding_reference(real_run):
    res, out = real_run
    d = __import__("json").loads((res.out_dir / "report" / "dashboard.json").read_text(encoding="utf-8"))
    tests = {t["test_id"]: t for t in d["tests"]}
    for view in d["prioritisation"].values():
        for i in view["top"] + view["backup"]:
            assert set(i["control_tests"]) == set(i["controls"])                 # every member control listed
            assert sorted({t for ts in i["control_tests"].values() for t in ts}) == i["test_ids"]
            for t in i["test_ids"]:                                                # traceable to original evidence
                assert tests[t]["source"]["file"].endswith("ZeroTrustAssessmentReport.json")
                assert isinstance(tests[t]["source"]["index"], int)
            if i["correlation"]:
                assert i["correlation"]["label"] == "evidenced_shared_configuration"   # only evidenced groups merge
                assert i["correlation"]["root_cause_status"] == "potential"
    th = [g for g in d["correlation"]["groups"] if g["kind"] == "thematic_hypothesis"]
    assert th and all(g["label"] == "potential_common_weakness" for g in th)
