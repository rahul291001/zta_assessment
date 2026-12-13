"""P8: regression across all reference datasets. Existing outputs must not change unexpectedly.

On failure the message lists each changed field. If the change is intended and approved, regenerate
with: python scripts/update_reference.py --dataset <id> --reason "<approval + what changed>"
"""
from __future__ import annotations

import json

import pytest

from oreta.jsonio import read_json, sha256_file
from oreta.pipeline import run
from oreta.regression import REGISTRY, diff, summary

from .conftest import REPO, require_or_skip
from .fixtures.synthetic.make_export import write
from .fixtures.synthetic.make_rich_export import write as write_rich

REG = read_json(REGISTRY)
DATASETS = [d for d in REG["datasets"] if d.get("expected")]


@pytest.mark.parametrize("ds", DATASETS, ids=[d["id"] for d in DATASETS])
def test_reference_dataset_unchanged(ds, tmp_path):
    if ds.get("generator") is not None:
        gen = dict(ds["generator"])
        src = (write_rich if gen.pop("kind", "basic") == "rich" else write)(tmp_path / "in", **gen)
    else:
        src = REPO / ds["source"]
        require_or_skip(src, f"reference dataset {ds['id']}")
        assert sha256_file(src) == ds["source_sha256"], "reference source itself changed"
    run(src, tmp_path / "out")
    changes = diff(read_json(REGISTRY.parent / ds["expected"]), summary(tmp_path / "out"))
    assert not changes, f"{ds['id']} changed unexpectedly ({len(changes)}):\n" + "\n".join(changes[:30])


def test_registry_consistent():
    ids = [d["id"] for d in REG["datasets"]]
    assert len(ids) == len(set(ids))
    for d in DATASETS:
        assert (REGISTRY.parent / d["expected"]).is_file(), d["id"]
    pending = [d for d in REG["datasets"] if not d.get("expected")]
    assert all("PENDING" in d.get("status", "") for d in pending)       # e.g. licensed export awaiting authorisation


def test_expected_summaries_hold_no_tenant_identifiers():
    """Expected files are committed: they must carry counts/IDs/hashes only (also covered by the
    tracked-files guard for the real tenant's identifiers)."""
    for d in DATASETS:
        text = (REGISTRY.parent / d["expected"]).read_text(encoding="utf-8")
        assert "@" not in text
        for word in ("Synthetic Alice", "Fabrikam", "fabrikam-synthetic", "Northwind"):
            assert word not in text
        json.loads(text)


def test_registry_data_classes():
    """Every dataset declares its data class; customer data is only processed with an authorisation ref."""
    for d in REG["datasets"]:
        assert d["data_class"] in ("test_tenant", "synthetic", "customer"), d["id"]
        if d["data_class"] == "customer" and d.get("expected"):
            assert d.get("authorisation_ref"), f"{d['id']}: customer dataset without authorisation"
        if d["data_class"] == "synthetic":
            assert d.get("generator") is not None and not d.get("source")


def test_required_reference_data_fails_instead_of_skipping(tmp_path, monkeypatch):
    """L6: with ORETA_REQUIRE_REFERENCE_DATA=1 a missing dataset is a failure, not a silent skip."""
    monkeypatch.setenv("ORETA_REQUIRE_REFERENCE_DATA", "1")
    with pytest.raises(pytest.fail.Exception):
        require_or_skip(tmp_path / "missing.zip", "x")
    monkeypatch.delenv("ORETA_REQUIRE_REFERENCE_DATA")
    with pytest.raises(pytest.skip.Exception):
        require_or_skip(tmp_path / "missing.zip", "x")
