from __future__ import annotations

import json
from pathlib import Path

import pytest

from oreta.pipeline import DEFAULT_CATALOGUE, run

REPO = Path(__file__).resolve().parents[1]
DATA_ZIP = REPO / "data" / "test_tenant" / "ZeroTrustReport.zip"
GOLDEN = REPO / "tests" / "golden"


def load(p: Path):
    return json.loads(Path(p).read_text(encoding="utf-8"))


def require_or_skip(path: Path, what: str) -> None:
    """L6: under ``oreta validate`` (ORETA_REQUIRE_REFERENCE_DATA=1) missing reference data FAILS the suite;
    otherwise the test is skipped (e.g. a clean checkout without data/)."""
    import os
    if path.is_file():
        return
    if os.environ.get("ORETA_REQUIRE_REFERENCE_DATA") == "1":
        pytest.fail(f"required reference data missing: {what} ({path})")
    pytest.skip(f"{what} not present")


@pytest.fixture(scope="session")
def real_zip() -> Path:
    require_or_skip(DATA_ZIP, "test-tenant ZTA export")
    return DATA_ZIP


@pytest.fixture(scope="session")
def real_run(real_zip, tmp_path_factory):
    out = tmp_path_factory.mktemp("out")
    res = run(real_zip, out, DEFAULT_CATALOGUE)
    return res, {name: load(out / name) for name in res.outputs}


def _baseline_state() -> dict[str, str]:
    import hashlib
    root = REPO / "baseline"
    files = [root / "catalogue.json", root / "domains.json", root / "baselines.json", root / "check_names.json",
             *sorted((root / "history").glob("*")), *sorted((root / "library").rglob("*.json"))]
    return {str(p): hashlib.sha256(p.read_bytes()).hexdigest() for p in files if p.is_file()}


@pytest.fixture(autouse=True)
def _live_baseline_untouched():
    """No test may change the real baselines (an API test once saved into the live file): every test works on
    a copy. Fails the test that wrote to baseline/."""
    before = _baseline_state()
    yield
    assert _baseline_state() == before, "a test changed the live baseline files in baseline/"
