"""End-to-end generalisation on SYNTHETIC exports (Phase 8). Proves the pipeline is driven by rules,
not by facts of the first tenant: different tenant scale, other ZTA version, missing logs, tests
unknown to the catalogue, int IDs, BOM, unusual file names, junk files."""
from __future__ import annotations

import json
import time
import zipfile

import pytest

from oreta.pipeline import run

from .fixtures.synthetic.make_export import USERS, write


def outputs(out):
    return {p.name: json.loads(p.read_text(encoding="utf-8")) for p in out.glob("*.json")}


@pytest.fixture(scope="module", params=[(True, False), (True, True), (False, True)],
                ids=["logs", "logs+new-test", "no-logs+new-test"])
def synth(request, tmp_path_factory):
    with_logs, unknown = request.param
    d = tmp_path_factory.mktemp("synth")
    res = run(write(d / "in", with_logs=with_logs, include_unknown=unknown), d / "out")
    return res, outputs(d / "out"), with_logs, unknown


def test_runs_and_reconciles(synth):
    res, o, _, unknown = synth
    assert res.ok
    assert o["reconciliation.json"]["all_passed"]
    total = len(o["findings_normalised.json"]) + len(o["log_only_tests.json"])
    v = o["prioritisation.json"]["views"]["correlated"]["buckets"]
    assert v["reconciles"] and sum(v["counts"].values()) == total
    assert ("unmapped_evaluated_new_test" in v["counts"]) == unknown


def test_version_drift_is_reported_not_fatal(synth):
    _, o, _, unknown = synth
    drift = o["run_summary.json"]["catalogue_drift"]
    assert drift["has_version_drift"] and drift["catalogue_tests_missing_from_export"]
    assert drift["export_tests_unknown_to_catalogue"]["evaluated"] == (["99901"] if unknown else [])
    assert o["run_summary.json"]["baseline_validation_fatal_failures"] == []


def test_vacuity_follows_this_tenants_facts(synth):
    _, o, _, _ = synth
    basis = {t: v["basis"] for t, v in o["evidence_quality.json"]["tests"].items()}
    assert basis["21885"] == "verified_config"           # apps exist here: a real pass, not vacuous
    assert basis["21877"] == "verified_config"           # a guest exists here
    assert basis["27000"] == "retrieval_error" and basis["21874"] == "no_evidence_captured"


def test_correlation_needs_log_evidence(synth):
    _, o, with_logs, _ = synth
    groups = {g["configuration_object"] for g in o["correlation.json"]["scoring_groups"]}
    assert (groups == {"authorizationpolicy"}) if with_logs else (groups == set())
    top = o["prioritisation.json"]["views"]["correlated"]["top"]
    assert len(top) < 10 and "not padded" in o["prioritisation.json"]["views"]["correlated"]["top_statement"]


def test_log_only_and_id_types(synth):
    _, o, with_logs, _ = synth
    assert [t["original_id"] for t in o["log_only_tests.json"]] == (["21861"] if with_logs else [])
    assert {"int", "str"} <= set(o["reconciliation.json"]["counts"]["id_types"])


def test_synthetic_identifiers_redacted_in_shareable_outputs(synth):
    res, _, _, _ = synth
    report = res.out_dir / "report"
    blob = (report / "dashboard.json").read_text(encoding="utf-8")
    for p in (report / "exports").iterdir():
        if p.suffix in (".docx", ".xlsx"):
            with zipfile.ZipFile(p) as zf:
                blob += " ".join(zf.read(n).decode("utf-8", "ignore") for n in zf.namelist() if n.endswith(".xml"))
        else:
            blob += p.read_text(encoding="utf-8-sig")
    secrets = [n for n, _, _ in USERS] + [u for _, u, _ in USERS] + [
        "Fabrikam Synthetic", "fabrikam-synthetic.example", "Fabrikam Payroll Connector",
        "00000000-1111-2222-3333-444444444444"]
    leaks = [s for s in secrets if s.casefold() in blob.casefold()]
    assert not leaks, leaks


@pytest.mark.realdata
def test_performance_budget_real_export(real_zip, tmp_path):
    t0 = time.perf_counter()
    run(real_zip, tmp_path / "perf")
    assert time.perf_counter() - t0 < 30, "full pipeline incl. exports must stay well under 30 s"


def test_licensed_tenant_case_unassessed_test_that_was_evaluated_decides_status():
    """On a richer tenant, tests the catalogue lists as 'unassessed' get evaluated: they must decide
    the control (catalogue file unchanged; resolution happens per export)."""
    from oreta.catalogue import assess
    from oreta.catalogue_runtime import resolve
    from oreta.normalise import normalise_test

    cat = {"catalogue_version": "t", "status": "t", "controls": [{
        "id": "C1", "domain": "D03", "name": "PIM", "objective": "o", "expected_state": "e", "tier": "mandatory",
        "technologies": [], "rationale": "", "applicability_rule": "", "related_controls": [],
        "direct": [], "related": [], "unassessed": ["21816", "21817"]}]}
    f = [normalise_test({"TestId": "21816", "TestStatus": "Failed", "TestSkipped": "", "TestRisk": "High",
                         "TestMinimumLicense": "P2", "TestResult": "\r\nNot managed with PIM.\r\n"}, 0, "s")]
    eff, drift = resolve(cat, f, [])
    assert eff["controls"][0]["direct"] == ["21816"] and drift["promoted_to_direct"] == [{"control": "C1", "test": "21816"}]
    assert drift["catalogue_tests_missing_from_export"] == ["21817"]
    a = assess(eff, f, [], {"21816": {"basis": "verified_config", "note": ""}})
    assert a["controls"][0]["control_result"] == "Baseline deviation"
    assert cat["controls"][0]["direct"] == []                                   # catalogue object untouched


@pytest.mark.realdata
def test_resolution_is_identity_on_first_tenant(real_run):
    from oreta.catalogue_runtime import resolve
    from .conftest import REPO, load
    _, o = real_run
    cat = load(REPO / "baseline" / "catalogue.json")
    eff, drift = resolve(cat, o["findings_normalised.json"], o["log_only_tests.json"])
    assert eff["controls"] == cat["controls"] and not drift["has_version_drift"]
