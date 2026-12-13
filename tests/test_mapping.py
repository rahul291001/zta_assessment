"""Phase 4 mapping engine: applicability codes, evidence gaps, domain and D14 roll-ups."""
from __future__ import annotations

import pytest

from oreta.mapping import applicability_code, domain_rollup

EMPTY_EVIDENCE = {"tests": {}}


def control(cid="C1", domain="D01", result="Insufficient evidence", appl="Unknown", assurance="none",
            tier="recommended", evidence=(), licence_flag=None):
    return {"id": cid, "domain": domain, "control_result": result, "applicability": appl,
            "assurance": assurance, "tier": tier, "evidence": list(evidence), "licence_flag": licence_flag}


def unassessed(state, **kw):
    return {"role": "unassessed", "test_id": "x", "evidence_state": state, **kw}


@pytest.mark.parametrize("gaps,expected", [
    ([unassessed("not_assessed_licence")], "licence"),
    ([unassessed("not_assessed_service_not_connected")] * 2 + [unassessed("not_assessed_licence")], "service_not_connected"),
    ([unassessed("not_assessed_licence"), unassessed("not_assessed_not_implemented")], "licence"),   # tie -> priority
    ([unassessed("log_only", log_skip_reason="Requires P2 or Governance plan")], "licence"),
    ([unassessed("not_assessed_not_implemented")], "not_implemented_by_zta"),
    ([], "not_assessed"),
])
def test_gap_reason_codes(gaps, expected):
    assert applicability_code(control(evidence=gaps), EMPTY_EVIDENCE) == expected


def test_codes_for_evaluated_controls():
    direct = {"role": "direct", "test_id": "t1", "evidence_state": "evaluated_fail"}
    ev = {"tests": {"t1": {"basis": "retrieval_error"}}}
    assert applicability_code(control(appl="Applicable", result="Baseline deviation", evidence=[direct]), ev) == "direct_evidence"
    assert applicability_code(control(result="Unable to determine", evidence=[direct]), ev) == "retrieval_error"
    assert applicability_code(control(result="Baseline deviation", licence_flag="licence_dependent", evidence=[direct]), ev) == "licence"
    assert applicability_code(control(result="Baseline deviation", assurance="low_confidence", evidence=[direct]), ev) == "weak_evidence"
    lic = {"tests": {"t1": {"basis": "licence_limitation"}}}
    assert applicability_code(control(appl="N/A", result="Not applicable", evidence=[direct]), lic) == "licence_limitation"


def test_rollup_counts_and_d14_owns_nothing():
    domains = {"D01": "A", "D02": "B", "D14": "Roll-up"}
    cs = [control("C1", "D01", "Baseline deviation", tier="mandatory"),
          control("C2", "D01", "Baseline compliant", assurance="verified"),
          control("C3", "D02", "Insufficient evidence", tier="mandatory")]
    r = domain_rollup(cs, domains)
    assert set(r["domains"]) == {"D01", "D02"}
    assert r["domains"]["D01"]["assessment_coverage"] == 1.0
    assert r["domains"]["D01"]["deviation_rate_of_assessed"] == 0.5
    assert r["domains"]["D02"]["deviation_rate_of_assessed"] is None       # nothing assessed: no ratio, not 0
    d14 = r["D14"]
    assert d14["owns_controls"] is False and d14["controls_total"] == 3
    assert d14["mandatory_deviations"] == 1 and d14["mandatory_not_assessed"] == 1
    assert d14["domains_with_no_assessed_control"] == ["D02"]


def test_pillar_rollup_lists_every_pillar_and_reconciles():
    domains = {"D01": "A", "D05": "B", "D14": "Roll-up"}
    pillars = {"identity": {"name": "Identity", "status": "baseline"}, "devices": {"name": "Devices", "status": "baseline"},
               "ai": {"name": "AI", "status": "deferred"}}
    cs = [dict(control("C1", "D01", "Baseline deviation", tier="mandatory"), pillar="identity"),
          dict(control("C2", "D05", "Insufficient evidence"), pillar="devices")]
    r = domain_rollup(cs, domains, pillars)
    p = r["pillars"]
    assert list(p) == ["identity", "devices", "ai"]                         # empty pillars are never hidden
    assert p["identity"]["results"] == {"Baseline deviation": 1} and p["identity"]["sub_areas"] == ["D01"]
    assert p["ai"]["controls"] == 0 and p["ai"]["status"] == "deferred"
    assert sum(v["controls"] for v in p.values()) == r["D14"]["controls_total"]
    assert r["D14"]["pillars_with_no_assessed_control"] == ["devices"]
    assert "pillars" not in domain_rollup(cs, domains)                      # older catalogues: unchanged shape


@pytest.mark.realdata
def test_real_rollup_reconciles(real_run):
    _, out = real_run
    a = out["baseline_assessment.json"]
    r = a["rollup"]
    assert sum(v["controls"] for v in r["domains"].values()) == len(a["controls"]) == r["D14"]["controls_total"]
    assert r["D14"]["results"] == a["results_summary"]
    assert not any(c["domain"] == "D14" for c in a["controls"])
    assert sum(a["applicability_reason_summary"].values()) == len(a["controls"])
    assert a["applicability_reason_summary"]["direct_evidence"] == a["applicability_summary"]["Applicable"]
    owners = next(c for c in a["controls"] if c["id"] == "ORB-D07-01")
    assert owners["conflicts"] == ["enterprise_app_owners"]
