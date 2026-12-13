"""M3 (owner-approved 2026-11-28, new evidence category): access, privilege and throttling limitations.

Recognised access limitations get the basis ``access_limited``: never compliant, never a deviation, never in the
Top 10. Ambiguous cases stay "unable to determine". Genuine configuration failures that merely contain
near-miss words must stay ``verified_config``. All findings here are SYNTHETIC.
"""
from __future__ import annotations

import json

import pytest

from oreta.catalogue import test_outcome as outcome_of
from oreta.evidence import Context, assess_finding, load_rules
from oreta.normalise import normalise_test
from oreta.pipeline import run

from .fixtures.synthetic.make_rich_export import write as write_rich

RULES = load_rules()
CTX = Context({}, {})


def finding(result: str, status: str = "Failed", title: str = "Synthetic control is configured", tid: str = "9001"):
    return normalise_test({"TestId": tid, "TestStatus": status, "TestSkipped": "", "TestTitle": title,
                           "TestResult": result}, 0, "synthetic.json")


def decide(result: str, status: str = "Failed") -> dict:
    return assess_finding(finding(result, status), RULES, CTX)


def test_rules_versioned_and_changelogged():
    assert RULES["version"] == "0.2.0"
    assert RULES["changelog"][0]["version"] == RULES["version"] and "M3" in RULES["changelog"][0]["approval"]
    ids = [r["id"] for r in RULES["text_rules"]]
    # existing ZTA 3.1 rules keep precedence: their classifications cannot change
    assert ids[:3] == ["EQ-PLACEHOLDER", "EQ-RETRIEVAL-ERROR", "EQ-HTTP-ERROR"]


# 1. Positive: clear access limitations in the verdict or as structured Graph errors
@pytest.mark.parametrize("result", [
    "\r\nAccess denied when reading the policy.\r\n",
    "\r\n❌ Access is denied.\r\n",
    "\r\nInsufficient privileges to complete the operation.\r\n",
    "\r\nError: Insufficient privileges\r\n",
    "\r\nError: Authorization_RequestDenied\r\n",
    "\r\nForbidden.\r\n",
    "\r\n(401) Unauthorized\r\n",
    "\r\nThe caller is not authorized to perform this action.\r\n",
    "\r\nExpired authentication token.\r\n",
    "\r\nThe request was throttled by Microsoft Graph.\r\n",
    "\r\nToo many requests, retry later.\r\n",
    "\r\nThrottling limit exceeded.\r\n",
])
@pytest.mark.parametrize("status", ["Failed", "Passed", "Investigate"])
def test_clear_access_limitation_in_verdict(result, status):
    d = decide(result, status)
    assert (d["basis"], d["rule"], d["certainty"]) == ("access_limited", "EQ-ACCESS-LIMITED", "clear")
    f = finding(result, status)
    assert outcome_of(f, d) == "unable"                       # never compliant, never a deviation


@pytest.mark.parametrize("code", ["Authorization_RequestDenied", "Forbidden", "Unauthorized", "AccessDenied",
                                  "InvalidAuthenticationToken", "ExpiredAuthenticationToken", "TooManyRequests"])
def test_structured_graph_access_error(code):
    raw = f'\r\nPolicy evaluation incomplete.\r\n\r\n```\r\n{{"error": {{"code": "{code}", "message": "x"}}}}\r\n```\r\n'
    d = decide(raw)
    assert (d["basis"], d["rule"]) == ("access_limited", "EQ-ACCESS-ERROR-CODE")


@pytest.mark.parametrize("result,code", [
    ("\r\nThe request timed out.\r\n", None),
    ("\r\nService is temporarily unavailable.\r\n", None),
    ("\r\nThe request could not be completed.\r\n", None),
    ("\r\nNo result.\r\n\r\n{\"error\": {\"code\": \"GatewayTimeout\"}}\r\n", "EQ-SERVICE-ERROR-CODE"),
])
def test_timeouts_and_service_errors_are_retrieval_errors(result, code):
    d = decide(result)
    assert d["basis"] == "retrieval_error" and d["rule"] == (code or "EQ-RETRIEVAL-LIMIT")


def test_existing_zta31_retrieval_wording_unchanged():
    d = decide("\r\n❌ Unable to retrieve X due to error:\nGET https://x\r\nHTTP/2.0 403 Forbidden")
    assert (d["basis"], d["rule"]) == ("retrieval_error", "EQ-RETRIEVAL-ERROR")
    assert decide("\r\nPolicy has gaps.\n\nDetail: HTTP/1.1 429 Too Many Requests")["rule"] == "EQ-HTTP-ERROR"


# 2. Adversarial negatives: genuine configuration failures must NOT become access limitations
GENUINE = [
    "Guest access is not restricted.",
    "Administrators have access to Self-Service Password Reset.",
    "Access reviews are not configured.",
    "Token protection is not enforced.",
    "Session timeout is set to 24 hours.",
    "Unauthorized users can register applications.",
    "Users can consent to apps from unverified publishers.",
    "Access is denied by Conditional Access only for some users; legacy authentication remains allowed.",
    "Access denied for guests is not enforced in all policies.",
    "Forbidden app list is empty.",
    "Sign-in throttling is disabled for the tenant.",
    "Users with insufficient privileges can still read the directory.",
    "Users are not authorized to create tenants, but can create security groups.",
    "Privileged role assignments are permanent instead of eligible.",
]


@pytest.mark.parametrize("verdict", GENUINE)
def test_genuine_failures_stay_verified_config(verdict):
    d = decide(f"\r\n❌ {verdict}\r\n")
    assert d["basis"] == "verified_config", (verdict, d)
    assert outcome_of(finding(verdict), d) == "deviation"


def test_access_words_in_tables_do_not_reclassify_a_deviation():
    table = ("\r\n❌ Sign-in risk policy is not configured.\r\n\r\n| User | Sign-in result |\r\n| --- | --- |\r\n"
             "| [user-1] | Access denied |\r\n| [user-2] | Insufficient privileges to complete the operation |\r\n"
             "| [user-3] | Request was throttled |\r\n")
    assert decide(table)["basis"] == "verified_config"


# 3. Ambiguous: configuration verdict + an explicit error line -> unable to determine, flagged ambiguous
@pytest.mark.parametrize("line", ["Error: Access denied when reading the second policy set.",
                                  "Exception: Insufficient privileges to complete the operation.",
                                  "Message: The request was throttled."])
def test_ambiguous_error_line_is_unable_not_deviation(line):
    raw = f"\r\n❌ Some Conditional Access policies are missing MFA.\r\n\r\n{line}\r\n"
    d = decide(raw)
    assert (d["basis"], d["rule"], d["certainty"]) == ("access_limited", "EQ-ACCESS-AMBIGUOUS", "ambiguous")
    assert outcome_of(finding(raw), d) == "unable"
    assert any("error_lines matches" in s for s in d["signals"])          # matched text is preserved


def test_ambiguous_rule_never_turns_a_pass_into_a_gap():
    raw = "\r\n✅ All policies require MFA.\r\n\r\nMessage: Access denied when reading audit logs.\r\n"
    assert decide(raw, "Passed")["basis"] != "access_limited"


# 4. End to end on the rich SYNTHETIC export: only injected tests move; nothing else changes; never Top 10
@pytest.fixture(scope="module")
def injected(tmp_path_factory):
    base_dir = tmp_path_factory.mktemp("m3base")
    src = write_rich(base_dir / "in")
    run(src, base_dir / "out")
    base = {p.name: json.loads(p.read_text(encoding="utf-8")) for p in (base_dir / "out").glob("*.json")}
    top = base["prioritisation.json"]["views"]["correlated"]["top"]
    targets = sorted({t for i in top for t in i["test_ids"]})[:3]
    assert targets
    inj_dir = tmp_path_factory.mktemp("m3inj")
    src2 = write_rich(inj_dir / "in")
    rp = next(src2.rglob("ZeroTrustAssessmentReport.json"))
    rep = json.loads(rp.read_text(encoding="utf-8-sig"))
    messages = ["Access denied when reading the policy.", "Error: Authorization_RequestDenied",
                "The request was throttled by Microsoft Graph."]
    originals = {}
    for t in rep["Tests"]:
        if str(t["TestId"]) in targets:
            msg = messages[targets.index(str(t["TestId"]))]
            t["TestResult"] = f"\r\n{msg}\r\n"
            originals[str(t["TestId"])] = t["TestResult"]
    rp.write_text("﻿" + json.dumps(rep), encoding="utf-8")
    run(src2, inj_dir / "out")
    after = {p.name: json.loads(p.read_text(encoding="utf-8")) for p in (inj_dir / "out").glob("*.json")}
    return base, after, targets, originals


def test_injected_access_errors_become_access_limited_and_unable(injected):
    base, after, targets, originals = injected
    ev = after["evidence_quality.json"]["tests"]
    for t in targets:
        assert ev[t]["basis"] == "access_limited" and base["evidence_quality.json"]["tests"][t]["basis"] != "access_limited"
    for c in after["baseline_assessment.json"]["controls"]:
        for e in c["evidence"]:
            if e["test_id"] in targets and e["role"] == "direct":
                assert e["outcome"] == "unable"


def test_access_limited_never_ranked(injected):
    _, after, targets, _ = injected
    for v in after["prioritisation.json"]["views"].values():
        for section in ("top", "backup"):
            for i in v[section]:
                assert not set(targets) & set(i["test_ids"])
        assert v["buckets"]["reconciles"]


def test_no_other_test_changes(injected):
    base, after, targets, _ = injected
    b, a = base["evidence_quality.json"]["tests"], after["evidence_quality.json"]["tests"]
    assert b.keys() == a.keys()
    assert {t: d["basis"] for t, d in b.items() if t not in targets} == \
           {t: d["basis"] for t, d in a.items() if t not in targets}
    touched = {c["id"] for c in base["baseline_assessment.json"]["controls"]
               if any(e["test_id"] in targets for e in c["evidence"])}
    bc = {c["id"]: (c["control_result"], c["assurance"]) for c in base["baseline_assessment.json"]["controls"]}
    ac = {c["id"]: (c["control_result"], c["assurance"]) for c in after["baseline_assessment.json"]["controls"]}
    assert {k: v for k, v in bc.items() if k not in touched} == {k: v for k, v in ac.items() if k not in touched}


def test_original_message_test_id_and_log_evidence_preserved(injected):
    _, after, targets, originals = injected
    f = {x["original_id"]: x for x in after["findings_normalised.json"]}
    for t in targets:
        assert f[t]["technical_evidence"]["raw"] == originals[t]              # raw ZTA text untouched
        assert any("matches" in s for s in after["evidence_quality.json"]["tests"][t]["signals"])
    assert after["evidence_quality.json"]["summary"]["by_basis"]["access_limited"] == len(targets)
    # supporting log evidence (L5) is independent of the classification and stays identical
    assert after["test_data_source_evidence.json"] == base_logs(injected)
    assert all(t in after["test_data_source_evidence.json"] for t in targets)


def base_logs(injected):
    return injected[0]["test_data_source_evidence.json"]
