"""P1-P3: schema profiles, compatibility report, unrecognised statuses (owner-approved 2026-11-28).

Each case mutates a SYNTHETIC export the way a different ZTA version or schema might, and checks
that the outcome is either an explicit, reported adaptation or a hard stop - never silent.
"""
from __future__ import annotations

import copy
import json

import pytest

from oreta.pipeline import PipelineError, run
from oreta.schema import default_profile, load_profiles, select_profile

from .fixtures.synthetic.make_export import summary, write


def export_with(tmp_path, mutate, fix_summary=True):
    root = write(tmp_path / "in")
    rp = root / "zt-export" / "assessment-output.json"
    rep = json.loads(rp.read_text(encoding="utf-8-sig"))
    mutate(rep)
    if fix_summary and "TestResultSummary" in rep:
        rep["TestResultSummary"] = summary([t for t in rep["Tests"] if "TestStatus" in t])
    rp.write_text(json.dumps(rep), encoding="utf-8")
    return root


def outputs(out):
    return {p.name: json.loads(p.read_text(encoding="utf-8")) for p in out.glob("*.json")}


def codes(compat):
    return {w["code"] for w in compat["warnings"]}


# ------------------------------------------------------------------ profiles (P1)
def test_profile_files_are_complete():
    for p in load_profiles():
        d = p.data
        assert d["validated_zta_versions"] and d["required_fields"]
        assert set(d["required_fields"]) | set(d["recommended_fields"]) <= set(d["fields"])
        for status in d["status_to_state"]:
            assert status in d["status_vocabulary"].values()


def test_profile_selection_by_version_and_signature():
    p, sel = select_profile({"CurrentVersion": "3.1.0", "Tests": [{"TestId": "1", "TestStatus": "Passed"}]})
    assert p.id == "zta-3.x" and sel == {"method": "version_range", "zta_version": "3.1.0", "version_supported": True}
    p, sel = select_profile({"CurrentVersion": "9.0", "Tests": [{"TestId": "1", "TestStatus": "Passed"}]})
    assert sel["method"] == "closest_signature" and not sel["version_supported"]


def test_vocabularies_are_case_insensitive_and_strict():
    p = default_profile()
    assert p.status("passed") == "Passed" and p.status("Warning") is None
    assert p.value("risk", "HIGH") == "High" and p.value("risk", "Severe") is None
    assert p.evidence_state({"TestStatus": "Warning"}) == "unrecognised_status"


# ------------------------------------------------------------------ fatal incompatibilities (P2)
@pytest.mark.parametrize("name,mutate", [
    ("renamed status field", lambda r: [t.__setitem__("Status", t.pop("TestStatus")) for t in r["Tests"]]),
    ("empty status", lambda r: r["Tests"][0].__setitem__("TestStatus", "")),
    ("duplicate test id", lambda r: r["Tests"].append(copy.deepcopy(r["Tests"][0]))),
])
def test_critical_incompatibility_stops_the_run_with_a_report(tmp_path, name, mutate):
    out = tmp_path / "out"
    (out / "report").mkdir(parents=True)
    (out / "prioritisation.json").write_text("{}")          # stale output from an earlier run
    (out / "run_summary.json").write_text(json.dumps({"status": "ok"}))   # ...that looked valid
    with pytest.raises(PipelineError, match="schema incompatible"):
        run(export_with(tmp_path, mutate, fix_summary=False), out)
    compat = json.loads((out / "compatibility.json").read_text(encoding="utf-8"))
    assert compat["fatal"] and not compat["compatible"]
    assert not (out / "prioritisation.json").exists() and not (out / "report").exists()   # nothing misleading left
    assert json.loads((out / "run_summary.json").read_text())["status"] == "incompatible"


# ------------------------------------------------------------------ reported adaptations (P2)
def test_missing_summary_section_is_reported_not_fatal(tmp_path):
    res = run(export_with(tmp_path, lambda r: r.pop("TestResultSummary")), tmp_path / "out")
    o = outputs(tmp_path / "out")
    assert res.ok and "TestResultSummary" in o["compatibility.json"]["missing_optional_sections"]
    assert any("section absent: not reconciled" in c["check"] for c in o["reconciliation.json"]["checks"])


def test_unknown_values_sections_versions_are_reported(tmp_path):
    def mutate(r):
        r["CurrentVersion"] = "5.2.0"
        r["NewSection"] = {"x": 1}
        r["Tests"][2]["TestRisk"] = "Severe"
        r["Tests"][2]["BrandNewField"] = 1
        r["Tests"][7]["TestSkipped"] = "SomeFutureSkipCode"
    res = run(export_with(tmp_path, mutate), tmp_path / "out")
    c = outputs(tmp_path / "out")["compatibility.json"]
    assert res.ok
    assert {"unsupported_zta_version", "unknown_report_sections", "unrecognised_risk_value",
            "unknown_test_field", "unrecognised_skip_code"} <= codes(c)
    f = {x["original_id"]: x for x in outputs(tmp_path / "out")["findings_normalised.json"]}
    assert f["21885"]["original_severity"] is None              # unknown risk is unknown, not guessed


def test_lowercase_vocabulary_is_canonicalised_without_warning(tmp_path):
    run(export_with(tmp_path, lambda r: (r["Tests"][0].update(TestRisk="high", TestStatus="failed"))), tmp_path / "out")
    o = outputs(tmp_path / "out")
    f = {x["original_id"]: x for x in o["findings_normalised.json"]}
    assert f["21787"]["original_severity"] == "High" and f["21787"]["evidence_state"] == "evaluated_fail"
    assert not ({"unrecognised_risk_value", "unrecognised_status"} & codes(o["compatibility.json"]))


# ------------------------------------------------------------------ unrecognised statuses (P3)
def test_unrecognised_status_has_own_disposition_and_is_never_compliant(tmp_path):
    def mutate(r):
        r["Tests"][2]["TestStatus"] = "Warning"                  # 21885, a test that would otherwise pass
    res = run(export_with(tmp_path, mutate), tmp_path / "out")
    o = outputs(tmp_path / "out")
    assert res.ok
    assert {x["original_id"]: x["evidence_state"] for x in o["findings_normalised.json"]}["21885"] == "unrecognised_status"
    w = next(x for x in o["compatibility.json"]["warnings"] if x["code"] == "unrecognised_status")
    assert w["test_ids"] == ["21885"]
    for view in o["prioritisation.json"]["views"].values():
        assert view["buckets"]["per_test"]["21885"] == "unrecognised_status"
    ctl = next(c for c in o["baseline_assessment.json"]["controls"] if c["id"] == "ORB-D06-04")
    assert ctl["control_result"] != "Baseline compliant"         # cannot be made compliant by an unknown status
    d = json.loads((tmp_path / "out" / "report" / "dashboard.json").read_text(encoding="utf-8"))
    row = next(t for t in d["tests"] if t["test_id"] == "21885")
    assert row["disposition"] == "unrecognised_status"           # visible in All Findings


@pytest.mark.realdata
def test_reference_export_is_fully_compatible(real_run):
    _, o = real_run
    c = o["compatibility.json"]
    assert c["compatible"] and c["profile"] == "zta-3.x"
    # owner decision 2026-11-28: the missing Group inventory is disclosed (no Device objects, so no Device gap)
    assert [(w["code"], w.get("entities")) for w in c["warnings"]] == [("redaction_incomplete", ["Group"])]
    assert c["logs"]["log_files_parsed"] == c["logs"]["log_files_found"] == 177


# ------------------------------------------------------------------ rule-version checks (P7)
RULE_FILES = ["baseline/catalogue.json", "config/scoring.json", "config/zta_profiles/zta-3.x.json",
              "rules/correlation.json", "rules/evidence_quality.json", "rules/recommendation_context.json"]


def test_every_rule_file_declares_validated_versions():
    from .conftest import REPO
    for f in RULE_FILES:
        doc = json.loads((REPO / f).read_text(encoding="utf-8"))
        assert doc.get("validated_zta_versions"), f


def test_unvalidated_version_warns_for_every_rule_file(tmp_path):
    run(write(tmp_path / "in"), tmp_path / "out")                    # synthetic export is ZTA 3.9.0
    c = outputs(tmp_path / "out")["compatibility.json"]
    assert sorted(r["file"] for r in c["rule_versions"]) == RULE_FILES
    assert not any(r["validated_for_this_export"] for r in c["rule_versions"])
    warned = [w for w in c["warnings"] if w["code"] == "rules_not_validated_for_version"]
    assert len(warned) == len(RULE_FILES)
    assert "unvalidated_zta_version" in codes(c)


@pytest.mark.realdata
def test_reference_export_rules_all_validated(real_run):
    _, o = real_run
    assert all(r["validated_for_this_export"] for r in o["compatibility.json"]["rule_versions"])
