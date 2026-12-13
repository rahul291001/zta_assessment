"""Active catalogue v0.2 (G1/G4 approved with conditions, 2026-11-28).

Each approval condition that can be checked mechanically has a test here.
"""
from __future__ import annotations

import re

import pytest

from baseline.author.coverage_v02 import NEW_CONTROLS, build
from oreta.catalogue import assess
from oreta.coverage import coverage
from oreta.evidence import annotations

from .conftest import REPO, load

ACTIVE = REPO / "baseline/catalogue.json"
# The approved 0.3.0 content is frozen here; the live catalogue changes only through oreta.baseline_edit
# (owner decision 2026-12-09). Tests of what G1/G4 approved therefore read the snapshot.
SNAPSHOT = REPO / "baseline/history/catalogue-0.3.0.json"
V01 = REPO / "tests/golden/catalogue_v0.1.json"
TENANT_WORDING = re.compile(r"this export|ZTA reports|this tenant|in the tenant's|business|user impact", re.I)


def test_approved_snapshot_is_regenerated_from_author_source(monkeypatch):
    monkeypatch.chdir(REPO)
    assert build() == load(SNAPSHOT)


def test_approved_snapshot_is_v02_approved():
    c = load(SNAPSHOT)
    assert c["catalogue_version"] == "0.3.0" and c["status"].startswith("APPROVED WITH CONDITIONS")
    assert len(c["approval_conditions"]) == 6
    assert "test_annotations" not in c                                    # no tenant-specific annotations
    ids = [x["id"] for x in c["controls"]]
    assert len(ids) == len(set(ids)) == 69


def test_condition6_no_tenant_specific_wording():
    leaks = [(x["id"], k) for x in load(ACTIVE)["controls"]
             for k in ("name", "objective", "expected_state", "applicability_rule", "rationale")
             if TENANT_WORDING.search(x.get(k) or "")]
    assert not leaks, leaks


def test_architecture_d14_rollup_d15_network_ai_deferred():
    c = load(SNAPSHOT)                    # the approved 0.3.0 architecture; 0.4.0 opened AI (see below)
    assert "roll-up" in c["domains"]["D14"].lower() and c["domains"]["D15"] == "Network Security"
    assert not any(x["domain"] == "D14" for x in c["controls"])            # D14 owns no controls
    assert not any("AI" in name.split() for name in c["domains"].values())  # no standalone AI domain
    assert all(v["closest_domain"] in c["domains"] for v in c["future_ai_domain"].values())


def test_v03_zero_trust_pillars():
    """0.3.0 (owner decision G1/G4, 2026-12-02): every control sits in exactly one ZTA pillar, derived from its
    sub-area; Infrastructure has no control yet and AI stays deferred; no control, mapping or tier changed."""
    c = load(SNAPSHOT)
    assert list(c["pillars"]) == ["identity", "devices", "network", "infrastructure", "data", "security_operations", "ai"]
    assert c["pillars"]["ai"]["status"] == "deferred" and c["pillars"]["infrastructure"]["status"] == "not_covered"
    dp = load(REPO / "baseline/domains.json")["domain_pillar"]
    assert "D14" not in dp                                                  # the roll-up owns no controls
    for x in c["controls"]:
        assert x["pillar"] == dp[x["domain"]] and c["pillars"][x["pillar"]]["status"] == "baseline", x["id"]
    counts = {p: sum(x["pillar"] == p for x in c["controls"]) for p in c["pillars"]}
    assert counts == {"identity": 43, "devices": 9, "network": 4, "infrastructure": 0, "data": 4,
                      "security_operations": 9, "ai": 0}


def test_v03_changes_nothing_but_the_grouping():
    """The pillar field is the only per-control change between 0.2.0 and 0.3.0 (G1/G4 2026-12-02)."""
    v01 = {x["id"]: x for x in load(V01)["controls"]}
    for x in load(SNAPSHOT)["controls"]:
        assert x["id"].startswith("ORB-" + x["domain"] + "-")                # IDs unchanged
        if x["id"] in v01:
            assert x["tier"] == v01[x["id"]]["tier"] and x["domain"] == v01[x["id"]]["domain"], x["id"]


def test_new_controls_meet_the_no_padding_rule():
    for c in NEW_CONTROLS:
        tests = c["direct"] + c["related"] + c["unassessed"]
        assert len(tests) >= 2, f"{c['id']} has fewer than 2 tests"
        assert c["rationale"] and c["objective"] and c["expected_state"], c["id"]
        assert c["tier"] in ("mandatory", "recommended", "advanced")


def test_v01_mappings_preserved_in_v02():
    v01 = {c["id"]: c for c in load(V01)["controls"]}
    for c in load(SNAPSHOT)["controls"]:
        if c["id"] in v01:
            assert c["direct"] == v01[c["id"]]["direct"] and c["related"] == v01[c["id"]]["related"], c["id"]
            assert c["unassessed"][: len(v01[c["id"]]["unassessed"])] == v01[c["id"]]["unassessed"]
        else:
            assert not c["direct"] and not c["related"], f"new control {c['id']} must not decide results yet"


@pytest.mark.realdata
def test_conditions1_2_full_coverage_and_dispositions(real_run):
    _, out = real_run
    cv = out["coverage.json"]
    assert cv["catalogue_version"] == "0.3.0"
    assert cv["total_tests"] == 362 and cv["complete"] and cv["consistent"], cv["problems"]
    assert cv["by_home"] == {"FUT-AI": 10, "control": 340, "uncatalogued": 12}
    assert {e["parked"]["reason_code"] for e in cv["tests"].values() if e["home"] == "uncatalogued"} == \
        {"not_a_security_control", "out_of_scope", "deferred_candidate"}
    parked_ai = [t for t, e in cv["tests"].items() if e["home"] == "FUT-AI"]
    assert all(cv["tests"][t]["future_ai_domain"] for t in parked_ai)     # only AI tests parked in FUT-AI
    evaluated = {f["original_id"] for f in out["findings_normalised.json"]
                 if f["evidence_state"] in ("evaluated_pass", "evaluated_fail", "unable_to_determine")}
    assert all(any(h["role"] == "direct" for h in cv["tests"][t]["controls"]) for t in evaluated)


@pytest.mark.realdata
def test_v02_does_not_move_any_v01_control_result(real_run):
    _, out = real_run
    ann = annotations(out["evidence_quality.json"])
    f, lo = out["findings_normalised.json"], out["log_only_tests.json"]
    v01 = {c["id"]: c for c in assess(load(V01), f, lo, ann)["controls"]}
    v02 = out["baseline_assessment.json"]
    assert v02["validation"]["all_passed"]
    keys = ("control_result", "applicability")
    for c in v02["controls"]:
        if c["id"] in v01:
            assert {k: c[k] for k in keys} == {k: v01[c["id"]][k] for k in keys}, c["id"]
            # the only approved assurance change is P4: verified -> partial (incomplete evidence)
            old = v01[c["id"]]["assurance"]
            assert c["assurance"] == old or (old, c["assurance"]) == ("verified", "partial"), c["id"]
        else:
            assert c["control_result"] == "Insufficient evidence"


def test_v04_areas_only_infrastructure_and_ai_open():
    """0.4.0 (owner decision 2026-12-09): the seven security areas are the only grouping; Infrastructure holds the
    cloud posture control (ID unchanged) and AI holds four controls built from the ten parked AI checks."""
    c, old = load(ACTIVE), load(SNAPSHOT)
    assert c["catalogue_version"] >= "0.4.0"
    assert all(p["status"] == "baseline" for p in c["pillars"].values())
    by_id = {x["id"]: x for x in c["controls"]}
    assert by_id["ORB-D12-05"]["pillar"] == "infrastructure"
    ai = [x for x in c["controls"] if x["pillar"] == "ai"]
    assert len(ai) >= 4 and {t for x in ai for t in x["direct"]} >= set(old["future_ai_domain"])
    assert not c.get("future_ai_domain")
    for x in load(SNAPSHOT)["controls"]:                                   # nothing else moved or changed ID
        if x["id"] != "ORB-D12-05" and x["id"] in by_id:
            assert by_id[x["id"]]["pillar"] == x["pillar"] and by_id[x["id"]]["direct"] == x["direct"], x["id"]
