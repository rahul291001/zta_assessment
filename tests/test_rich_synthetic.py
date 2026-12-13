"""Generalisation on a SYNTHETIC licensed-like export (fictitious): behaviour the small unlicensed
test tenant cannot exercise. Asserts properties of the engine, not tuned values."""
from __future__ import annotations

import json
import time
import zipfile

import pytest

from oreta.pipeline import run

from .fixtures.synthetic.make_rich_export import write


@pytest.fixture(scope="module")
def rich(tmp_path_factory):
    d = tmp_path_factory.mktemp("rich")
    res = run(write(d / "in"), d / "out")
    return res, {p.name: json.loads(p.read_text(encoding="utf-8")) for p in (d / "out").glob("*.json")}


def test_runs_clean_and_reconciles(rich):
    res, o = rich
    # the generator emits no Group/Device inventory: the only warning is the disclosed redaction limitation
    assert res.ok and o["compatibility.json"]["compatible"]
    assert [w["code"] for w in o["compatibility.json"]["warnings"]] == ["redaction_incomplete"]
    for v in o["prioritisation.json"]["views"].values():
        assert v["buckets"]["reconciles"]


def test_d025_promotion_evaluates_previously_unassessed_tests(rich):
    _, o = rich
    drift = o["run_summary.json"]["catalogue_drift"]
    assert len(drift["promoted_to_direct"]) > 100                       # baseline 'unassessed' tests decided status
    a = o["baseline_assessment.json"]
    assert a["rollup"]["D14"]["assessed_controls"] > 60                  # vs 32 on the test tenant
    new_controls_assessed = [c for c in a["controls"] if c["control_result"] != "Insufficient evidence"
                             and c["id"] in {"ORB-D05-06", "ORB-D05-07", "ORB-D10-03", "ORB-D13-04"}]
    assert new_controls_assessed                                         # v0.2 controls now carry evidence


def test_full_top10_of_confirmed_issues_and_mandatory_first_class(rich):
    _, o = rich
    for v in o["prioritisation.json"]["views"].values():
        assert len(v["top"]) == 10 and v["top_statement"] == "Top 10: 10 issues."
        assert all(i["evidence_status"] == "confirmed" for i in v["top"])
        sections = [i["backup_section"] for i in v["backup"]]
        assert sections == sorted(sections, key=lambda s: s != "confirmed_deviation")
    assert o["baseline_assessment.json"]["rollup"]["D14"]["mandatory_deviations"] > 0


def test_vacuity_not_inferred_when_objects_exist(rich):
    _, o = rich
    bases = o["evidence_quality.json"]["summary"]["by_basis"]
    assert "no_objects_in_scope" not in bases                            # apps/guests exist in this tenant
    assert bases.get("retrieval_error", 0) > 0 and bases.get("no_evidence_captured") == 1


def test_shared_configuration_groups_only_on_deviating_controls(rich):
    _, o = rich
    dev = {c["id"] for c in o["baseline_assessment.json"]["controls"] if c["control_result"] == "Baseline deviation"}
    sc = [g for g in o["correlation.json"]["scoring_groups"]]
    assert sc and all(set(g["controls"]) <= dev and len(g["controls"]) >= 2 for g in sc)
    claimed = [c for g in sc for c in g["controls"]]
    assert len(claimed) == len(set(claimed))


def test_partial_evidence_where_licence_skips_tests(rich):
    _, o = rich
    a = o["baseline_assessment.json"]
    for c in a["controls"]:
        if c["control_result"] == "Baseline compliant":
            assert (c["assurance"] == "partial") == (not c["evidence_completeness"]["complete"])


def test_identifiers_redacted(rich):
    res, _ = rich
    report = res.out_dir / "report"
    blob = (report / "dashboard.json").read_text(encoding="utf-8")
    for p in (report / "exports").iterdir():
        if p.suffix in (".docx", ".xlsx"):
            with zipfile.ZipFile(p) as zf:
                blob += " ".join(zf.read(n).decode("utf-8", "ignore") for n in zf.namelist() if n.endswith(".xml"))
        else:
            blob += p.read_text(encoding="utf-8-sig")
    for s in ("Northwind Person", "northwind-synthetic.example", "Northwind Synthetic", "Northwind App"):
        assert s.casefold() not in blob.casefold(), s


def test_scale_3000_future_tests_and_5000_users(tmp_path):
    """Scale and forward compatibility: thousands of tests unknown to the catalogue are preserved
    with an explicit disposition, the run stays within budget."""
    t0 = time.perf_counter()
    res = run(write(tmp_path / "in", extra_unknown_tests=3000, users=5000), tmp_path / "out")
    elapsed = time.perf_counter() - t0
    o = {p.name: json.loads(p.read_text(encoding="utf-8")) for p in (tmp_path / "out").glob("*.json")}
    assert res.ok and elapsed < 120, f"{elapsed:.1f}s"
    counts = o["prioritisation.json"]["views"]["correlated"]["buckets"]["counts"]
    assert counts["unmapped_evaluated_new_test"] == 3000
    assert sum(counts.values()) == o["run_summary.json"]["counts"]["report_tests"] == 3340
    assert any(w["code"] == "unknown_test_evaluated" for w in o["compatibility.json"]["warnings"])
