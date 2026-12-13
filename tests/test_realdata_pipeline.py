"""Real-data tests on the first ZTA export (skipped when data/ is absent).

Expected numbers are the verified facts of the reference test-tenant export (docs/data-quality.md).
"""
from __future__ import annotations

import collections
import zipfile

import pytest

from oreta.catalogue import assess
from oreta.evidence import annotations
from oreta.pipeline import DEFAULT_CATALOGUE, run

from .conftest import GOLDEN, REPO, load

V01 = REPO / "tests" / "golden" / "catalogue_v0.1.json"

pytestmark = pytest.mark.realdata


def test_reconciliation_all_checks_pass(real_run):
    res, out = real_run
    recon = out["reconciliation.json"]
    failed = [c for c in recon["checks"] if not c["passed"]]
    assert not failed, failed
    assert res.ok


def test_counts_match_verified_facts(real_run):
    _, out = real_run
    c = out["reconciliation.json"]["counts"]
    assert c["report_tests"] == 359
    assert c["by_status"] == {"Passed": 32, "Failed": 34, "Investigate": 1, "Error": 1,
                              "Skipped": 257, "Planned": 34}
    assert c["evaluated_by_pillar"] == {"Identity": 61, "Network": 6, "Devices": 1}
    codes = c["by_skip_code"]
    for code, n in {"NoCompatibleLicenseFound": 132, "NotConnectedToService": 53,
                    "NotLicensedIntune": 32, "NotLicensedEntraIDP1": 23, "NotLicensedEntraIDP2": 10,
                    "NotApplicable": 3, "NotLicensedEntraWorkloadID": 3, "NotConnectedAzure": 1,
                    "UnderConstruction": 34}.items():
        assert codes.get(code) == n, code
    assert c["id_types"] == {"int": 73, "str": 286}


def test_log_only_tests(real_run):
    _, out = real_run
    lo = out["log_only_tests.json"]
    assert [t["original_id"] for t in lo] == ["21817", "21861", "21863"]
    assert all(t["evidence_state"] == "not_assessed_licence" for t in lo)
    report_ids = {f["original_id"] for f in out["findings_normalised.json"]}
    assert not report_ids & {t["original_id"] for t in lo}


def test_reproduces_handover_v01_assessment_exactly(real_run):
    """Rebuilt Phase 2 + v0.1 catalogue + HAND annotations reproduce the handed-over draft verbatim."""
    _, out = real_run
    cat = load(V01)
    hand = assess(cat, out["findings_normalised.json"], out["log_only_tests.json"])
    assert hand == load(GOLDEN / "baseline_assessment_draft_v0.1.json")


def test_evidence_engine_reproduces_hand_annotations(real_run):
    """Golden expectations: the rule engine derives the same basis as the v0.1 hand annotations."""
    _, out = real_run
    hand = load(V01)["test_annotations"]
    engine = out["evidence_quality.json"]["tests"]
    assert set(engine) == set(hand)
    mismatches = {t: (hand[t]["basis"], engine[t]["basis"]) for t in hand if hand[t]["basis"] != engine[t]["basis"]}
    assert not mismatches
    assert all(engine[t]["rule"] and engine[t]["note"] for t in engine)


def test_engine_assessment_matches_golden_at_control_level(real_run):
    _, out = real_run
    gold = load(GOLDEN / "baseline_assessment_draft_v0.1.json")["controls"]
    ours = assess(load(V01), out["findings_normalised.json"], out["log_only_tests.json"],
                  annotations(out["evidence_quality.json"]))["controls"]
    keys = ("id", "control_result", "assurance", "result_reason", "applicability",
            "applicability_reason", "licence_flag", "test_status")
    assert [{k: c[k] for k in keys} for c in ours] == [{k: c[k] for k in keys} for c in gold]


def test_known_conflict_surfaced(real_run):
    _, out = real_run
    conflicts = out["evidence_quality.json"]["conflicts"]
    assert any(c["passed_tests"] == ["24518"] and c["failed_tests"] == ["21867"] for c in conflicts)
    assert "enterprise_app_owners" in out["evidence_quality.json"]["tests"]["24518"]["conflicts"]


def test_raw_inventory_has_no_identifiers(real_run):
    _, out = real_run
    inv = out["raw_inventory.json"]
    facts = inv["tenant_facts"]
    assert facts["service_principals.total"]["value"] == 205
    assert facts["service_principals.customer_owned"]["value"] == 0
    assert facts["tenant_overview.UserCount"]["value"] == 8
    assert facts["tenant_overview.ApplicationCount"]["value"] == 0
    assert facts["tenant_overview.GuestCount"]["value"] == 0


def test_deterministic_and_zip_equals_folder(real_zip, real_run, tmp_path):
    first, _ = real_run
    second = run(real_zip, tmp_path / "again", DEFAULT_CATALOGUE)
    assert second.outputs == first.outputs
    assert second.output_hash == first.output_hash
    assert second.report_outputs == first.report_outputs          # shareable report is deterministic too

    folder_root = tmp_path / "unzipped"
    with zipfile.ZipFile(real_zip) as zf:
        zf.extractall(folder_root)
    top = sorted(p for p in folder_root.iterdir() if p.is_dir() and p.name != "__MACOSX")
    assert len(top) == 1
    from_folder = run(top[0], tmp_path / "folder", DEFAULT_CATALOGUE)
    differing = {k for k in first.outputs if first.outputs[k] != from_folder.outputs.get(k)}
    # Only the manifest legitimately differs (input kind/name/hash of the container).
    assert differing == {"manifest.json"}


def test_every_test_reconcilable_to_an_output(real_run):
    """359 report tests + log-only tests each appear exactly once in the normalised outputs."""
    _, out = real_run
    ids = [f["original_id"] for f in out["findings_normalised.json"]]
    ids += [t["original_id"] for t in out["log_only_tests.json"]]
    assert len(ids) == len(set(ids)) == 362
    states = collections.Counter(f["evidence_state"] for f in out["findings_normalised.json"])
    assert states["evaluated_pass"] + states["evaluated_fail"] + states["unable_to_determine"] == 68
