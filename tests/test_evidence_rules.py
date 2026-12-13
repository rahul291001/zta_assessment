"""Evidence-quality rule engine on SYNTHETIC findings (never presented as real findings)."""
from __future__ import annotations

import re

import pytest

from oreta.catalogue import test_outcome as outcome_of
from oreta.evidence import Context, assess_finding, detect_conflicts, load_rules
from oreta.normalise import normalise_test

RULES = load_rules()


def finding(tid="9001", status="Failed", result="", title="Synthetic control is configured"):
    return normalise_test({"TestId": tid, "TestStatus": status, "TestSkipped": "", "TestTitle": title,
                           "TestResult": result}, 0, "synthetic.json")


def facts(**kv):
    return {k.replace("__", "."): {"value": v, "source": "synthetic"} for k, v in kv.items()}


def ctx(index=None, **kv):
    return Context(facts(**kv), index or {})


def basis(f, c=None):
    return assess_finding(f, RULES, c or ctx())


def test_rules_file_is_sane():
    seen = set()
    for r in RULES["text_rules"]:
        assert r["id"] not in seen
        seen.add(r["id"])
        for p in r["patterns"]:
            re.compile(p)
            assert not any(ord(ch) < 32 for ch in p), f"control character in {r['id']} pattern (JSON \\b?)"
    for r in RULES["population_title_rules"]:
        re.compile(r["pattern"])
        assert not any(ord(ch) < 32 for ch in r["pattern"])
        assert r["population"] in RULES["populations"]


@pytest.mark.parametrize("status,result,expected,rule", [
    ("Failed", "\r\n%TestResult%\r\n", "no_evidence_captured", "EQ-PLACEHOLDER"),
    ("Failed", "\r\n❌ Unable to retrieve X due to error:\nGET https://x\r\nHTTP/2.0 403 Forbidden", "retrieval_error", "EQ-RETRIEVAL-ERROR"),
    ("Failed", "\r\nPolicy has gaps.\n\nDetail: HTTP/1.1 500 Internal Server Error", "retrieval_error", "EQ-HTTP-ERROR"),
    ("Investigate", "\r\n⚠️ Could not read X due to API error.\n", "retrieval_error", "EQ-RETRIEVAL-ERROR"),
    ("Error", "\r\n❌  Test 1 failed due to an unexpected error.\r\n", "retrieval_error", "EQ-RETRIEVAL-ERROR"),
    ("Failed", "\r\n❌ Not protected - the tenant does not have an active Contoso Suite license.\r\n", "licence_limitation", "EQ-LICENCE-MESSAGE"),
    ("Failed", "\r\nPassword rule settings template not found.\r\n", "no_value_captured", "EQ-VALUE-NOT-CAPTURED"),
    ("Failed", "\r\nSummary\n\n- Widget (Enterprise App not found in tenant)\n", "weak_evidence", "EQ-TARGET-ABSENT"),
    ("Failed", "\r\nSetting X is disabled.\r\n", "verified_config", "EQ-DEFAULT"),
])
def test_text_rules(status, result, expected, rule):
    d = basis(finding(status=status, result=result))
    assert (d["basis"], d["rule"]) == (expected, rule)
    assert d["signals"] or rule == "EQ-DEFAULT"


def test_not_hybrid_requires_no_contradicting_fact():
    f = finding(status="Passed", result="\r\n✅ **Pass**: This tenant is not synchronized to an on-premises environment.\r\n")
    assert basis(f, ctx(users__on_premises_synced=0))["basis"] == "not_applicable_environment"
    assert basis(f, ctx())["basis"] == "not_applicable_environment"      # fact unknown: rule still applies, flagged
    # Facts contradict the wording (synced users exist): the rule must not apply.
    assert basis(f, ctx(users__on_premises_synced=3))["basis"] == "verified_config"


def test_empty_population_makes_pass_vacuous_only_when_count_is_zero():
    f = finding(status="Passed", result="\r\nNo unsafe redirect URIs found\r\n",
                title="App registrations use safe redirect URIs")
    assert basis(f, ctx(applications__total=0))["basis"] == "no_objects_in_scope"
    assert basis(f, ctx(applications__total=12))["basis"] == "verified_config"
    assert basis(f, ctx())["basis"] == "verified_config"                  # unknown count: no inference


def test_population_scope_is_by_object_family():
    f = finding(status="Passed", result="\r\nNo unsafe redirect URIs found\r\n",
                title="Service principals use safe redirect URIs")
    # zero app registrations does not make a service-principal test vacuous
    assert basis(f, ctx(applications__total=0, service_principals__total=40))["basis"] == "verified_config"


def test_population_override_wins():
    f = finding(tid="21824", status="Passed", result="\r\nPolicies target guests.\r\n",
                title="Guests don't have long lived sign-in sessions")
    assert basis(f, ctx(users__guests=0))["basis"] == "verified_config"


def test_failed_test_is_never_made_vacuous():
    f = finding(status="Failed", result="\r\nSome apps have secrets.\r\n", title="Applications don't have secrets configured")
    assert basis(f, ctx(applications__total=0))["basis"] == "verified_config"


def test_flagged_objects_all_external_is_weak():
    table = ("\r\nNot all apps have owners\n\n| App name | Owner count |\n| :-- | :-- |\n"
             "| [Vendor Tool](https://x) | 0 |\n")
    f = finding(result=table, title="Enterprise applications have owners")
    assert basis(f, ctx({"vendor tool": {"external"}}))["basis"] == "weak_evidence"
    assert basis(f, ctx({"vendor tool": {"customer"}}))["basis"] == "verified_config"
    assert basis(f, ctx({}))["basis"] == "verified_config"                # no index: no inference


def test_conflicts_detected_by_topic_not_tenant():
    a = finding(tid="1", status="Passed", title="Enterprise applications have owners")
    b = finding(tid="2", status="Failed", title="Enterprise applications with high privilege permissions have owners")
    c = finding(tid="3", status="Failed", title="Users have strong authentication methods configured")
    conflicts = detect_conflicts([a, b, c], RULES)
    assert [(x["passed_tests"], x["failed_tests"]) for x in conflicts] == [(["1"], ["2"])]


@pytest.mark.parametrize("b", ["retrieval_error", "access_limited", "no_evidence_captured", "no_value_captured"])
def test_pass_with_error_evidence_is_unable(b):
    assert outcome_of({"evidence_state": "evaluated_pass", "original_id": "x"}, {"basis": b}) == "unable"
