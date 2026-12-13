"""Recommendations are traceable to the export; shareable text carries no tenant identifiers."""
from __future__ import annotations

import json

import pytest

from oreta.discovery import open_export
from oreta.normalise import normalise_test
from oreta.recommendations import context_caveats, plain
from oreta.redact import Redactor, _records, is_identifying

CTX = {"rules": [{"id": "R", "applies_to_tests": ["A"],
                  "fact": {"name": "n", "from_test": "B", "regex": "Total: (\\d+)"},
                  "condition": {"op": "<", "value": 2}, "caveat": "only {value}"}]}


def test_redactor_tokens_and_generic_patterns():
    r = Redactor({"Jane Doe": "[user-1]", "contoso.example": "[domain-1]", "Jane": "[user-2]"})
    out = r.text("Jane Doe (jane@contoso.example) owns contoso.example and fab.onmicrosoft.com; Jane too")
    assert "Jane" not in out and "contoso" not in out and "onmicrosoft" not in out
    assert "[user-1]" in out and "[email]" in out and "[tenant-domain]" in out
    assert r.obj({"a": ["Jane Doe"], "n": 3}) == {"a": ["[user-1]"], "n": 3}


def test_plain_strips_markdown_links():
    assert plain("- [Do X](https://learn.microsoft.com/x) now") == "Do X now"


def _f(tid, status, result):
    return normalise_test({"TestId": tid, "TestStatus": status, "TestSkipped": "", "TestResult": result}, 0, "s")


def test_context_caveat_only_when_fact_supports_it():
    fs = {"B": _f("B", "Passed", "Total: 1")}
    assert context_caveats(["A"], fs, CTX)[0]["text"] == "only 1"
    assert context_caveats(["A"], {"B": _f("B", "Passed", "Total: 4")}, CTX) == []
    assert context_caveats(["A"], {"B": _f("B", "Failed", "no number here")}, CTX) == []
    assert context_caveats(["Z"], fs, CTX) == []


@pytest.fixture(scope="module")
def identifiers(real_zip, tmp_path_factory):
    b = open_export(real_zip, tmp_path_factory.mktemp("stage"))
    ids = {str(b.report[k]) for k in ("TenantId", "TenantName", "Domain", "Account") if b.report.get(k)}
    for u in _records(b, "User"):
        ids |= {str(u.get("displayName") or ""), str(u.get("userPrincipalName") or "")}
    return {i for i in ids if is_identifying(i)}


def test_generic_single_word_names_are_not_treated_as_identifiers():
    assert not is_identifying("accounts") and not is_identifying("ab")
    assert is_identifying("Jane Doe") and is_identifying("svc-backup01") and is_identifying("Admin")
    r = Redactor({"Ana Li": "[user-1]"})
    assert r.text("Analysis by Ana Li") == "Analysis by [user-1]"


@pytest.mark.realdata
def test_shareable_recommendations_have_no_identifiers(real_run, identifiers):
    _, out = real_run
    text = json.dumps(out["recommendations.json"], ensure_ascii=False).casefold()
    leaks = sorted(i[:3] + "..." for i in identifiers if i.casefold() in text)
    assert not leaks, leaks


@pytest.mark.realdata
def test_every_url_is_copied_from_its_cited_test(real_run):
    _, out = real_run
    fs = {f["original_id"]: f for f in out["findings_normalised.json"]}
    recs = out["recommendations.json"]["controls"]
    assert len(recs) == 21
    for r in recs.values():
        assert r["observed_state"] and r["trace"] and r["expected_state"]
        for a in r["actions"]:
            src = fs[a["from_test"]]["description"]["remediation_actions"]
            urls = {l["url"] for x in src for l in x["links"]}
            assert all(ref["url"] in urls for ref in a["references"])
        for p in r["where_to_configure"]:
            assert p["url"] in {l["url"] for l in fs[p["from_test"]]["technical_evidence"]["parsed"]["links"]}


@pytest.mark.realdata
def test_ga_context_caveat_present(real_run):
    _, out = real_run
    cav = out["recommendations.json"]["controls"]["ORB-D03-03"]["caveats"]
    assert any(c["type"] == "context" and c["fact"]["global_admin_count"] == 1 for c in cav)


@pytest.mark.realdata
def test_dashboard_has_no_identifiers_and_matches_pipeline(real_run, identifiers):
    res, out = real_run
    d = json.loads((res.out_dir / "report" / "dashboard.json").read_text(encoding="utf-8"))
    text = json.dumps(d, ensure_ascii=False).casefold()
    leaks = sorted(i[:3] + "..." for i in identifiers if i.casefold() in text)
    assert not leaks, leaks
    assert len(d["tests"]) == 362 and len({t["test_id"] for t in d["tests"]}) == 362
    assert d["overview"]["control_results"] == out["baseline_assessment.json"]["results_summary"]
    assert d["output_hash"] == res.output_hash
    assert all(t["disposition"] for t in d["tests"])
