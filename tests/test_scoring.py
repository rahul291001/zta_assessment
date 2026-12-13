"""Prioritisation engine (G2 approved with conditions): structure, honesty rules, reconciliation."""
from __future__ import annotations

import copy

import pytest

from oreta.scoring import aggregate, load_config, rank, score_control

CFG = load_config()


def ev(tid, outcome, role="direct"):
    return {"test_id": tid, "role": role, "outcome": outcome}


def ctrl(cid, tier="recommended", assurance="confirmed", code="direct_evidence", evidence=(), result="Baseline deviation"):
    return {"id": cid, "name": f"Control {cid}", "tier": tier, "assurance": assurance, "domain": "D01",
            "applicability_reason_code": code, "control_result": result, "evidence": list(evidence)}


def finding(tid, risk="High"):
    return {"original_id": tid, "original_severity": risk, "original_impact": "Low", "implementation_cost": "Low"}


def test_aggregate_diminishing_returns():
    assert aggregate([0.8], CFG) == 0.8
    assert aggregate([0.8, 0.8], CFG) == pytest.approx(0.8 + 0.15 * 0.8)
    many = aggregate([0.8] * 20, CFG)
    assert many <= 0.8 * (1 + 2 * CFG["issue_aggregation"]["beta"])         # bounded: no summing of a root cause
    assert aggregate([0.5, 0.9], CFG) == aggregate([0.9, 0.5], CFG)         # order-independent


def test_degree_excludes_vacuous_na_and_unable():
    c = ctrl("C", evidence=[ev("1", "deviation"), ev("2", "compliant_vacuous"), ev("3", "not_applicable"),
                            ev("4", "unable"), ev("5", "compliant_verified")])
    s = score_control(c, {t: finding(t) for t in "12345"}, CFG)
    assert s["factors"]["degree_of_deviation"]["value"] == 0.5
    assert s["factors"]["degree_of_deviation"]["inputs"]["excluded"] == 3


def test_unknown_risk_is_reported_not_guessed():
    c = ctrl("C", evidence=[ev("1", "deviation")])
    s = score_control(c, {"1": finding("1", risk=None)}, CFG)
    assert s["factors"]["zta_risk"]["value"] is None and s["missing_factors"] == ["zta_risk"]


def test_breakdown_sums_to_priority():
    c = ctrl("C", tier="mandatory", code="licence", evidence=[ev("1", "deviation")])
    s = score_control(c, {"1": finding("1", "Medium")}, CFG)
    assert sum(s["contributions"].values()) == pytest.approx(s["severity"])
    assert s["priority"] == pytest.approx(s["severity"] * s["confidence"]["value"])


def _assessment(n_confirmed, n_weak=0):
    cs = [ctrl(f"C{i:02d}", evidence=[ev(f"t{i}", "deviation")]) for i in range(n_confirmed)]
    cs += [ctrl(f"W{i:02d}", assurance="low_confidence", code="weak_evidence",
                evidence=[ev(f"w{i}", "deviation_weak")]) for i in range(n_weak)]
    fs = [finding(e["test_id"]) for c in cs for e in c["evidence"]]
    return {"controls": cs}, fs


def test_no_padding_when_fewer_than_n_issues():
    a, fs = _assessment(3, n_weak=2)
    r = rank(a, fs, CFG)
    assert len(r["top"]) == 3 and "not padded" in r["top_statement"]
    assert all(i["issue_id"].startswith("W") for i in r["backup"])            # weak-only never fills the gap
    assert all("low-confidence" in i["why_not_top"] for i in r["backup"])


def test_ties_are_declared_as_ties():
    a, fs = _assessment(12)
    r = rank(a, fs, CFG)
    assert len(r["top"]) == 10
    assert all(i.get("tied_with_top") for i in r["backup"])
    assert all("Treat as equal priority" in i["why_not_top"] for i in r["backup"])


def test_correlation_group_scored_once_with_diminishing_bonus():
    a, fs = _assessment(3)
    groups = [{"id": "G1", "title": "Shared root cause", "controls": ["C00", "C01"], "label": "potential", "rationale": "x"}]
    r = rank(a, fs, CFG, groups)
    ids = [i["issue_id"] for i in r["top"]]
    assert ids.count("G1") == 1 and "C00" not in ids and "C01" not in ids
    g = next(i for i in r["top"] if i["issue_id"] == "G1")
    single = next(i for i in r["top"] if i["issue_id"] == "C02")
    assert single["priority"] < g["priority"] < 2 * single["priority"]


def test_g2_approved_formula_is_unchanged():
    """G2 condition 1, 3, 4: the approved formula and exclusions must not drift silently."""
    assert CFG["status"].startswith("APPROVED WITH CONDITIONS") and CFG["version"] == "1.0.0"
    assert CFG["severity_weights"] == {"zta_risk": 0.40, "baseline_tier": 0.35, "degree_of_deviation": 0.25}
    assert set(CFG["not_scored_factors"]) == {"zta_user_impact", "zta_implementation_effort", "exposure_exploitability"}
    assert CFG["confidence_multipliers"] == {"assurance": {"confirmed": 1.0, "low_confidence": 0.5},
                                             "applicability": {"licence": 0.8, "default": 1.0}}
    assert CFG["issue_aggregation"] == {"method": "max_plus_diminishing", "beta": 0.15, "decay": 0.5}


def test_g2_confidence_reported_separately_from_severity():
    c = ctrl("C", code="licence", evidence=[ev("1", "deviation")])
    s = score_control(c, {"1": finding("1")}, CFG)
    assert s["severity"] == pytest.approx(0.86) and s["confidence"]["value"] == 0.8
    assert "zta_user_impact" not in s["factors"] and "user_impact" not in s["factors"]


def test_g2_unconfirmed_never_ranked_among_confirmed():
    """Weak-evidence deviations come after every confirmed one, even with a higher priority."""
    a, fs = _assessment(12)
    weak = ctrl("W99", tier="mandatory", assurance="low_confidence", code="weak_evidence",
                evidence=[ev("w", "deviation_weak")])
    a["controls"].append(weak)
    fs.append(finding("w"))
    r = rank(a, fs, CFG)
    sections = [i["backup_section"] for i in r["backup"]]
    assert sections[-1] == "unconfirmed_weak_evidence"
    assert sections == sorted(sections, key=lambda s: s != "confirmed_deviation")
    assert all(i["evidence_status"] == "confirmed" for i in r["top"])


@pytest.mark.realdata
def test_real_prioritisation_reconciles_and_is_stable(real_run):
    _, out = real_run
    p = out["prioritisation.json"]["views"]["individual"]
    b = p["buckets"]
    assert b["reconciles"] and sum(b["counts"].values()) == 362
    assert "UNRANKED_DEVIATION" not in b["counts"]
    ranked = {i["issue_id"] for i in p["top"] + p["backup"]}
    deviations = {c["id"] for c in out["baseline_assessment.json"]["controls"] if c["control_result"] == "Baseline deviation"}
    assert ranked == deviations                                              # every deviation ranked exactly once
    assert len(p["top"]) == 10
    assert p["sensitivity"]["min_top_jaccard"] >= 0.7
    for i in p["top"] + p["backup"]:
        assert i["test_ids"] and i["control_scores"]                         # traceable to ZTA tests
