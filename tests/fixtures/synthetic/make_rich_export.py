"""SYNTHETIC "licensed-like" ZTA export generator - tests only, fictitious organisation.

Purpose: exercise what the small unlicensed test tenant cannot - most catalogue tests evaluated
(including tests the baseline lists as 'unassessed', i.e. D-025 runtime resolution), mandatory-control
deviations, a full Top 10, partial evidence, retrieval errors, shared-configuration correlation, and
scale. Deterministic (seeded). Reads ONLY the universal baseline catalogue (test IDs, control domains);
never the test-tenant export. Titles are generic, so no population-scope rule fires except where a
known ZTA title is used deliberately.
"""
from __future__ import annotations

import json
import random
from pathlib import Path

from .make_export import TENANT_ID

REPO = Path(__file__).resolve().parents[3]
DOMAIN_OBJECT = {  # which Graph configuration object a test in this domain "reads" (for correlation)
    "D01": "policies/authorizationPolicy", "D06": "policies/authorizationPolicy", "D07": "policies/authorizationPolicy",
    "D02": "policies/authenticationMethodsPolicy", "D04": "identity/conditionalAccess/policies",
    "D05": "policies/deviceRegistrationPolicy",
}
KNOWN_TITLES = {"21885": "App registrations use safe redirect URIs", "21877": "All guests have a sponsor"}
PILLAR = {"D05": "Devices", "D12": "SecOps", "D13": "Data", "D15": "Network"}


def write(root: Path, seed: int = 42, extra_unknown_tests: int = 0, users: int = 250) -> Path:
    rnd = random.Random(seed)
    cat = json.loads((REPO / "baseline" / "catalogue.json").read_text(encoding="utf-8"))
    domain_of: dict[str, str] = {}
    tier_of: dict[str, str] = {}
    for c in cat["controls"]:
        for t in c["direct"] + c["unassessed"] + c["related"]:
            domain_of.setdefault(t, c["domain"])
            tier_of.setdefault(t, c["tier"])
    tests, logs = [], {}
    for i, tid in enumerate(sorted(domain_of)):
        dom = domain_of[tid]
        r = rnd.random()
        fail_p = 0.55 if tier_of[tid] == "mandatory" else 0.35
        if r < 0.12:
            status, skip, result = "Skipped", rnd.choice(["NotLicensedEntraIDP2", "NoCompatibleLicenseFound",
                                                          "NotConnectedToService"]), ""
        elif r < 0.14:
            status, skip, result = "Failed", "", ("\r\n❌ Failed to retrieve necessary data for assessment.\n\n"
                                                  "HTTP/2.0 403 Forbidden\r\n")
        elif r < 0.14 + fail_p * 0.86:
            status, skip, result = "Failed", "", f"\r\nSynthetic setting for check {tid} deviates from guidance.\r\n"
        else:
            status, skip, result = "Passed", "", f"\r\nSynthetic setting for check {tid} is configured.\r\n"
        if tid == "21874":
            status, skip, result = "Failed", "", "\r\n%TestResult%\r\n"
        if tid in KNOWN_TITLES and status != "Skipped":
            status, skip = "Passed", ""
            result = "\r\nNo unsafe redirect URIs found\r\n" if tid == "21885" else "\r\nAll guests have a sponsor.\r\n"
        tests.append({
            "TestId": int(tid) if i % 5 == 0 else tid, "TestTitle": KNOWN_TITLES.get(tid, f"Synthetic check {tid}"),
            "TestStatus": status, "TestSkipped": skip, "SkippedReason": f"Synthetic {skip}" if skip else None,
            "TestResult": result,
            "TestDescription": "Why it matters.\r\n\r\n**Remediation action**\r\n\r\n- [Synthetic guidance]"
                               "(https://learn.microsoft.com/entra/fundamentals/whatis?wt.mc_id=zerotrust)\r\n",
            "TestRisk": rnd.choice(["High", "High", "Medium", "Low"]), "TestImpact": rnd.choice(["High", "Medium", "Low"]),
            "TestImplementationCost": rnd.choice(["High", "Medium", "Low"]),
            "TestMinimumLicense": rnd.choice(["Free", "P1", "P2"]), "TestPillar": PILLAR.get(dom, "Identity"),
            "TestCategory": "Synthetic", "TestSfiPillar": "Synthetic", "TestTags": [PILLAR.get(dom, "Identity")],
            "TestAppliesTo": [PILLAR.get(dom, "Identity")],
        })
        if dom in DOMAIN_OBJECT:
            logs[str(tid)] = DOMAIN_OBJECT[dom]
    for k in range(extra_unknown_tests):                      # scale: tests a future ZTA version might add
        tests.append({"TestId": f"9{k:05d}", "TestTitle": f"Future check {k}", "TestStatus": rnd.choice(["Passed", "Failed"]),
                      "TestSkipped": "", "TestResult": "\r\nFuture result.\r\n", "TestRisk": "Medium",
                      "TestPillar": "Identity", "TestDescription": "x"})
    summary = {}
    for p in ("Identity", "Devices", "Network", "Data", "Infrastructure", "SecOps", "AI"):
        ev = [t for t in tests if t["TestPillar"] == p and t["TestStatus"] in ("Passed", "Failed", "Error", "Investigate")]
        summary[f"{p}Passed"] = sum(t["TestStatus"] == "Passed" for t in ev)
        summary[f"{p}Total"] = len(ev)
    exp = root / "RichSyntheticExport" / "zt-export"
    exp.mkdir(parents=True)
    report = {"ExecutedAt": "2026-02-03T04:05:06", "TenantId": TENANT_ID, "TenantName": "Northwind Synthetic",
              "Domain": "northwind-synthetic.example", "Account": "ops.admin@northwind-synthetic.example",
              "CurrentVersion": "3.1.0", "TestResultSummary": summary, "Tests": tests,
              "TenantInfo": {"TenantOverview": {"UserCount": users, "GuestCount": 40, "GroupCount": 90,
                                                "ApplicationCount": 60, "DeviceCount": 300, "ManagedDeviceCount": 280},
                             "AgentOverview": {"TotalAgents": 3}},
              "EndOfJson": True}
    (exp / "ZeroTrustAssessmentReport.json").write_text("﻿" + json.dumps(report), encoding="utf-8")
    (exp / "User").mkdir()
    (exp / "User" / "User-0.json").write_text(json.dumps({"value": [
        {"displayName": f"Northwind Person {n:04d}", "userPrincipalName": f"person{n:04d}@northwind-synthetic.example",
         "userType": "Guest" if n < 40 else "Member", "onPremisesSyncEnabled": None} for n in range(users)]}))
    (exp / "ServicePrincipal").mkdir()
    (exp / "ServicePrincipal" / "ServicePrincipal-0.json").write_text(json.dumps({"value": [
        {"displayName": f"Northwind App {n:03d}", "appOwnerOrganizationId": TENANT_ID} for n in range(60)]}))
    log_dir = exp / "logs" / "26-02-03-040506" / "2-Tests"
    log_dir.mkdir(parents=True)
    for t in tests:
        tid = str(t["TestId"])
        res = logs.get(tid)
        body = f"2026-02-03 [Debug] Invoking Graph: https://graph.microsoft.com/beta/{res}\n" if res else ""
        (log_dir / f"{tid}.md").write_text(f"# Test: {tid} - {t['TestTitle']}\n# Status: Pass\n# ---\n{body}",
                                           encoding="utf-8")
    return root / "RichSyntheticExport"
