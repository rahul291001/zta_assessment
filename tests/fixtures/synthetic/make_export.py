"""SYNTHETIC ZTA export generator - for tests only. Never presented as findings, never in outputs.

Produces a small export whose SHAPE matches ZTA 3.x (report JSON + entity exports + per-test logs)
but whose content differs from the real tenant, to prove the pipeline generalises:
apps and guests exist (no vacuous passes), int and str TestIds, an unknown skip code, a log-only
test, junk files, optionally no logs at all, and optionally a test ID unknown to the catalogue.
All names/IDs are fictitious.
"""
from __future__ import annotations

import json
from pathlib import Path

TENANT_ID = "00000000-1111-2222-3333-444444444444"
USERS = [("Synthetic Alice Admin", "alice.admin@fabrikam-synthetic.example", "Member"),
         ("Synthetic Bob", "bob@fabrikam-synthetic.example", "Member"),
         ("Guest Carol", "carol_ext#EXT#@fabrikam-synthetic.example", "Guest")]

DESC = ("Why this matters.\r\n\r\n**Remediation action**\r\n\r\n"
        "- [Synthetic guidance](https://learn.microsoft.com/entra/fundamentals/whatis?wt.mc_id=zerotrust)\r\n")


def T(tid, status, result, title, pillar="Identity", skipped="", risk="High", lic="Free"):
    return {"TestId": tid, "TestTitle": title, "TestStatus": status, "TestSkipped": skipped,
            "SkippedReason": None if not skipped else f"Synthetic reason for {skipped}",
            "TestResult": result, "TestDescription": DESC, "TestRisk": risk, "TestImpact": "Low",
            "TestImplementationCost": "Low", "TestMinimumLicense": lic, "TestPillar": pillar,
            "TestCategory": "Synthetic", "TestSfiPillar": "Synthetic", "TestTags": [pillar], "TestAppliesTo": [pillar]}


def tests(include_unknown: bool) -> list[dict]:
    t = [
        T("21787", "Failed", "\r\nNon-privileged users are allowed to create tenants.\r\n", "Permissions to create new tenants is limited to the Tenant Creator role"),
        T(21776, "Failed", "\r\n❌ **Fail**: User consent settings are not restricted (Synthetic Alice Admin approved).\r\n", "User consent settings are restricted"),
        T("21885", "Passed", "\r\nNo unsafe redirect URIs found\r\n", "App registrations use safe redirect URIs"),
        T("21877", "Passed", "\r\nAll guests have a sponsor.\r\n", "All guests have a sponsor"),
        T("27000", "Failed", "\r\n❌ Failed to retrieve necessary data for assessment.\n\nHTTP/2.0 403 Forbidden\r\n",
          "Web content filtering blocks high-risk categories", pillar="Network", lic="Entra_Premium_Internet_Access"),
        T("21874", "Failed", "\r\n%TestResult%\r\n", "Allow/Deny lists of domains to restrict external collaboration are configured"),
        T("21816", "Skipped", "", "All Microsoft Entra privileged role assignments are managed with PIM", skipped="NotLicensedEntraIDP2", lic="P2"),
        T(24546, "Skipped", "", "Windows automatic device enrollment", pillar="Devices", skipped="SomeFutureSkipCode"),
        T("21798", "Planned", "", "ID Protection notifications enabled", skipped="UnderConstruction"),
    ]
    if include_unknown:
        t.append(T("99901", "Failed", "\r\nA brand-new ZTA check failed.\r\n", "Synthetic check introduced by a newer ZTA version"))
    return t


def summary(ts: list[dict]) -> dict:
    out: dict[str, int] = {}
    for p in ("Identity", "Devices", "Network", "Data", "Infrastructure", "SecOps", "AI"):
        ev = [t for t in ts if t["TestPillar"] == p
              and str(t["TestStatus"]).capitalize() in ("Passed", "Failed", "Error", "Investigate")]
        out[f"{p}Passed"] = sum(str(t["TestStatus"]).capitalize() == "Passed" for t in ev)
        out[f"{p}Total"] = len(ev)
    return out


def write(root: Path, *, with_logs: bool = True, include_unknown: bool = False) -> Path:
    exp = root / "SyntheticExport" / "zt-export"
    exp.mkdir(parents=True)
    ts = tests(include_unknown)
    report = {"ExecutedAt": "2026-01-02T03:04:05", "TenantId": TENANT_ID, "TenantName": "Fabrikam Synthetic",
              "Domain": "fabrikam-synthetic.example", "Account": "alice.admin@fabrikam-synthetic.example",
              "CurrentVersion": "3.9.0", "TestResultSummary": summary(ts), "Tests": ts,
              "TenantInfo": {"TenantOverview": {"UserCount": 3, "GuestCount": 1, "GroupCount": 2,
                                                "ApplicationCount": 5, "DeviceCount": 4, "ManagedDeviceCount": 0},
                             "AgentOverview": {"TotalAgents": 0}},
              "EndOfJson": True}
    # PowerShell writes a BOM; the file name is deliberately unusual (identified by content)
    (exp / "assessment-output.json").write_text("﻿" + json.dumps(report), encoding="utf-8")
    (exp / "User").mkdir()
    (exp / "User" / "User-0.json").write_text(json.dumps({"value": [
        {"displayName": n, "userPrincipalName": u, "userType": ty, "onPremisesSyncEnabled": None} for n, u, ty in USERS]}))
    (exp / "ServicePrincipal").mkdir()
    (exp / "ServicePrincipal" / "ServicePrincipal-0.json").write_text(json.dumps({"value": [
        {"displayName": "Fabrikam Payroll Connector", "appOwnerOrganizationId": TENANT_ID},
        {"displayName": "Microsoft Graph", "appOwnerOrganizationId": "f8cdef31-a31e-4b4a-93e4-5f571e91255a"}]}))
    (exp / ".DS_Store").write_bytes(b"junk")
    if with_logs:
        logs = exp / "logs" / "26-01-02-030405" / "2-Tests"
        logs.mkdir(parents=True)
        for t in ts:
            (logs / f"{t['TestId']}.md").write_text(
                f"# Test: {t['TestId']} - {t['TestTitle']}\n# Status: Pass\n# ---\n"
                "2026-01-02 [Debug] Invoking Graph: https://graph.microsoft.com/v1.0/policies/authorizationPolicy\n",
                encoding="utf-8")
        (logs / "21861.md").write_text("# Test: 21861 - All high-risk users are triaged\n# Status: Pass\n"
                                       "2026-01-02 [VeryVerbose] Skipping test: Requires P2 or Governance plan\n", encoding="utf-8")
    return root / "SyntheticExport"
