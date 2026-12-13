"""Guard: tracked repository files must never contain the real tenant's identifiers."""
from __future__ import annotations

import subprocess

import pytest

from oreta.discovery import open_export

from .conftest import REPO


def test_tracked_files_hold_no_tenant_identifiers(real_zip, tmp_path):
    b = open_export(real_zip, tmp_path / "stage")
    rep = b.report
    secrets = {str(rep.get(k)) for k in ("TenantId", "TenantName", "Domain", "Account") if rep.get(k)}
    try:
        tracked = subprocess.run(["git", "ls-files", "-z"], cwd=REPO, capture_output=True,
                                 check=True).stdout.decode().split("\0")
    except (OSError, subprocess.CalledProcessError):
        pytest.skip("not a git checkout")
    leaks = []
    for rel in filter(None, tracked):
        p = REPO / rel
        if not p.is_file() or p.suffix in (".xlsx", ".zip", ".png"):
            continue
        text = p.read_text(encoding="utf-8", errors="ignore")
        leaks += [f"{rel}: {s[:4]}..." for s in secrets if s in text]
    assert not leaks, leaks
