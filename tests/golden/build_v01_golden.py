"""Regenerate tests/golden/catalogue_v0.1.json - the handover v0.1 catalogue WITH its tenant-specific
hand annotations of the first reference export (P5: these annotations are golden test expectations
only and must never enter the universal baseline). Run: python -m tests.golden.build_v01_golden
"""
import json
from pathlib import Path

from baseline.author.structure import DOMAIN_ARCHITECTURE, TIER_DEFINITIONS, base_controls, domains

# ---- evidence-quality annotation for the 68 evaluated tests -------------------------
# basis: verified_config | no_objects_in_scope | not_applicable_environment | weak_evidence |
#        retrieval_error | no_evidence_captured | no_value_captured | licence_limitation
A = lambda basis, note="": {"basis": basis, "note": note}
V = A("verified_config")
ANNOT = {
 # failed
 "21775":V,"21776":V,"21787":V,"21790":V,"21791":V,"21792":V,"21793":V,"21802":V,"21807":V,
 "21809":V,"21810":V,"21811":V,"21822":V,"21837":V,"21840":V,"21841":V,"21842":V,"21846":V,
 "21848":V,"21866":V,"21953":V,"21954":V,"21955":V,
 "21813":A("verified_config","Tenant has a single admin user holding 3 privileged roles; the ratio rule is distorted by a one-admin tenant. Corroborated by Entra recommendation 'only 1 global admin' (21866)."),
 "21824":A("verified_config","No Conditional Access policy targets guests. ZTA skipped 23 other P1 tests as NotLicensedEntraIDP1, so Conditional Access may be unavailable in this tenant."),
 "21844":A("weak_evidence","The Azure AD PowerShell enterprise app is not present in the tenant, so there is nothing to block; deviation is nominal."),
 "21867":A("weak_evidence","Only flagged app is 'Microsoft Graph Command Line Tools' (owned by another tenant); all listed permissions are read-only (*.Read.All) plus sign-in scopes. Conflicts with 24518 (all enterprise apps have owners)."),
 "21850":A("no_value_captured","Result states only 'Password rule settings template not found'; the lockout threshold value was not captured, so compliance cannot be judged."),
 "21874":A("no_evidence_captured","TestResult is the unfilled placeholder '%TestResult%'; ZTA captured no evidence."),
 "25393":A("retrieval_error","HTTP 403 retrieving Private Access forwarding profile; configuration not read."),
 "25413":A("retrieval_error","Global Secure Access API returned Forbidden; configuration not read."),
 "27000":A("retrieval_error","HTTP 403 retrieving filtering policies; configuration not read."),
 "27002":A("retrieval_error","HTTP 403 retrieving TLS inspection policies; configuration not read."),
 "51001":A("licence_limitation","ZTA states the tenant has no Intune Suite licence (EPM is an add-on); the failure reflects licensing, not misconfiguration."),
 "25400":A("retrieval_error","Unable to retrieve Private Access forwarding profile (API error or permissions)."),
 "25405":A("retrieval_error","HTTP 403 retrieving private networks; configuration not read."),
 # passed
 "21774":V,"21782":V,"21803":V,"21804":V,"21812":V,"21814":V,"21823":V,"21829":V,"21838":V,
 "21839":V,"21849":A("verified_config","Value is the Microsoft default (60)."),"21889":V,"22124":V,
 "21836":A("verified_config","Raw export: 2 service-principal role assignments exist but neither maps to a privileged role definition."),
 "21896":A("verified_config","All 205 service principals in the raw export are externally owned (Microsoft first-party); none are customer-owned."),
 "23183":A("verified_config","Evaluated over service principals that are all externally owned."),
 "21771":A("no_objects_in_scope","Result text: no inactive applications with privileged roles; tenant ApplicationCount = 0."),
 "21772":A("no_objects_in_scope","Inferred: TenantOverview.ApplicationCount = 0 (result text does not say so)."),
 "21773":A("no_objects_in_scope","Inferred: TenantOverview.ApplicationCount = 0."),
 "21992":A("no_objects_in_scope","Inferred: TenantOverview.ApplicationCount = 0."),
 "21885":A("no_objects_in_scope","Inferred: TenantOverview.ApplicationCount = 0."),
 "21888":A("no_objects_in_scope","Inferred: TenantOverview.ApplicationCount = 0."),
 "21777":A("no_objects_in_scope","Result text: no multi-tenant apps found."),
 "21780":A("no_objects_in_scope","Result text: no ADAL applications found; tenant ApplicationCount = 0."),
 "21868":A("no_objects_in_scope","TenantOverview.GuestCount = 0."),
 "21877":A("no_objects_in_scope","Result text: no guest accounts found."),
 "22128":A("no_objects_in_scope","No guests exist (GuestCount = 0)."),
 "21869":A("no_objects_in_scope","Inferred: raw export has 0 customer-owned service principals (204 externally owned, 1 without owner)."),
 "21886":A("no_objects_in_scope","Inferred: raw export has 0 customer-owned service principals."),
 "24518":A("no_objects_in_scope","Inferred: 0 customer-owned service principals; result conflicts with 21867 which lists an ownerless enterprise app."),
 "21847":A("not_applicable_environment","Result text: tenant is not synchronised to an on-premises environment."),
 "24570":A("not_applicable_environment","Result text: Hybrid Identity Status = False."),
}


# Historical v0.1 applicability wording (contained observations about the first tenant; removed from
# the universal author sources by D-023/P5 and re-applied here ONLY to reproduce the golden file).
V01_ORIGINAL_APPLICABILITY = {'ORB-D05-01': 'Relevant where Windows devices are Entra-joined; tenant device count is 0 in this export.', 'ORB-D05-04': 'Requires the Intune Suite add-on licence; ZTA reports the licence absent.', 'ORB-D10-02': 'Requires a connected Azure subscription/workspace; ZTA reports not connected.', 'ORB-D12-02': 'Requires Exchange Online / Defender for Office 365; ZTA reports some checks not connected.', 'ORB-D15-03': 'Applies only to organisations running Azure network workloads; ZTA reports Azure not connected.'}

if __name__ == "__main__":
    out = {
        "catalogue_version": "0.1.0-draft",
        "status": "DRAFT - pending review; no scoring defined yet",
        "domain_architecture": DOMAIN_ARCHITECTURE,
        "domains": domains(),
        "tier_definitions": TIER_DEFINITIONS,
        "controls": [dict(c, applicability_rule=V01_ORIGINAL_APPLICABILITY.get(c["id"], c["applicability_rule"]))
                     for c in base_controls()],
        "test_annotations": ANNOT,
    }
    Path("tests/golden/catalogue_v0.1.json").write_bytes(json.dumps(out, indent=1, ensure_ascii=False).encode("utf-8"))
    print("controls:", len(out["controls"]), " annotated tests:", len(ANNOT))
