"""Discovery and reconciliation on SYNTHETIC exports under tmp_path."""
from __future__ import annotations

import copy
import json
import zipfile

import pytest

from oreta.discovery import DiscoveryError, open_export
from oreta.normalise import normalise_report
from oreta.reconcile import reconcile


def synthetic_report() -> dict:
    return {"TestResultSummary": {"IdentityPassed": 1, "IdentityTotal": 2},
            "Tests": [{"TestId": "1", "TestStatus": "Passed", "TestSkipped": "", "TestPillar": "Identity"},
                      {"TestId": 2, "TestStatus": "Failed", "TestSkipped": "", "TestPillar": "Identity"},
                      {"TestId": "3", "TestStatus": "Skipped", "TestSkipped": "NotLicensedIntune",
                       "TestPillar": "Devices"}]}


def write_export(root, name="odd-name.json"):
    exp = root / "Export" / "zt-export"
    exp.mkdir(parents=True)
    (exp / name).write_text(json.dumps(synthetic_report()), encoding="utf-8")
    (exp / "other.json").write_text(json.dumps({"value": []}), encoding="utf-8")
    return root / "Export"


def test_report_found_by_content_not_name(tmp_path):
    b = open_export(write_export(tmp_path), tmp_path / "stage")
    assert b.report_path.name == "odd-name.json"
    assert b.rel(b.report_path) == "Export/zt-export/odd-name.json"


def test_zip_input_and_junk_skipped(tmp_path):
    folder = write_export(tmp_path / "src")
    z = tmp_path / "e.zip"
    with zipfile.ZipFile(z, "w") as zf:
        for p in folder.rglob("*"):
            zf.write(p, p.relative_to(folder.parent).as_posix())
        zf.writestr("__MACOSX/Export/._odd-name.json", "junk")
    b = open_export(z, tmp_path / "stage")
    assert b.rel(b.report_path) == "Export/zt-export/odd-name.json"
    assert b.junk == ["__MACOSX/Export/._odd-name.json"]


def test_zip_path_traversal_rejected(tmp_path):
    z = tmp_path / "evil.zip"
    with zipfile.ZipFile(z, "w") as zf:
        zf.writestr("../escape.json", "{}")
    with pytest.raises(DiscoveryError):
        open_export(z, tmp_path / "stage")


def test_no_report_is_an_error(tmp_path):
    (tmp_path / "x").mkdir()
    (tmp_path / "x" / "a.json").write_text('{"Tests": []}')
    with pytest.raises(DiscoveryError):
        open_export(tmp_path / "x", tmp_path / "stage")


def test_reconcile_passes_on_clean_input():
    rep = synthetic_report()
    r = reconcile(rep, normalise_report(rep, "s.json"), [])
    assert r["all_passed"], r["checks"]


def test_reconcile_detects_dropped_altered_and_summary_mismatch():
    rep = synthetic_report()
    findings = normalise_report(copy.deepcopy(rep), "s.json")
    assert not reconcile(rep, findings[:-1], [])["all_passed"]          # dropped
    findings[1]["raw"]["TestStatus"] = "Passed"                          # altered
    assert not reconcile(rep, findings, [])["all_passed"]
    bad = synthetic_report()
    bad["TestResultSummary"]["IdentityTotal"] = 5                        # totals disagree
    assert not reconcile(bad, normalise_report(bad, "s.json"), [])["all_passed"]
    dup = normalise_report(rep, "s.json")
    assert not reconcile(rep, dup, [{"original_id": "1"}])["all_passed"]  # log-only overlap
