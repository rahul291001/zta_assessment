"""Review R1 / M7: installed packages match the pinned lock (reproducible environment)."""
from __future__ import annotations

import re
from importlib.metadata import PackageNotFoundError, version

from .conftest import REPO


def test_installed_versions_match_lock():
    pins = {}
    for line in (REPO / "requirements.lock").read_text(encoding="utf-8").splitlines():
        m = re.match(r"^([A-Za-z0-9_.\-]+)==([^\s;]+)", line.strip())
        if m:
            pins[m.group(1)] = m.group(2)
    assert {"fastapi", "starlette", "uvicorn", "openpyxl", "python-docx", "pytest"} <= set(pins)
    drift = {}
    for name, pinned in pins.items():
        try:
            installed = version(name)
        except PackageNotFoundError:
            drift[name] = (pinned, None)
            continue
        if installed != pinned:
            drift[name] = (pinned, installed)
    assert not drift, f"installed packages differ from requirements.lock: {drift}"


def test_environment_documented():
    text = (REPO / "docs" / "environment.md").read_text(encoding="utf-8")
    assert "requirements.lock" in text and "only verified version" in text and "not verified" in text
