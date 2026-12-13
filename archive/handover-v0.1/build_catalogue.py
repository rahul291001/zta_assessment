"""Assemble baseline/catalogue.json  (run: python -m baseline.author.build_catalogue from repo root)."""
import json
from pathlib import Path
from baseline.author.controls_a import C, CONTROLS_A

CONTROLS_B = [
 # ---------------- D08 Identity Protection and Risk ----------------
 C("ORB-D08-01","D08","Risk-based Conditional Access for user and sign-in risk",
   "Automatically contain compromised accounts and risky sign-ins.",
   "Policies restrict or require remediation for high-risk users and high-risk sign-ins.",
   "mandatory",["Entra ID Protection","Conditional Access"],unassessed=["21797","21799","21893"],
   applicability_rule="Requires Microsoft Entra ID P2."),
 C("ORB-D08-02","D08","Risk detections triaged",
   "Ensure detections are reviewed and acted on.",
   "Risky users, risky sign-ins and risky workload identities are triaged.",
   "recommended",["Entra ID Protection"],unassessed=["21864","21861","21863","21862","22659","21883"],
   applicability_rule="Requires Microsoft Entra ID P2 (workload identity tests require Workload ID licensing)."),

 # ---------------- D09 Self-Service Password Reset ----------------
 C("ORB-D09-01","D09","Administrators blocked from self-service password reset",
   "Prevent privileged accounts being reset through weaker self-service flows.",
   "SSPR is not available to administrator accounts.",
   "recommended",["Microsoft Entra ID","SSPR"],direct=["21842"],related=["21803"],
   related_controls=["ORB-D02-08","ORB-D03-01"]),

 # ---------------- D10 Logging, Monitoring and Audit ----------------
 C("ORB-D10-01","D10","Microsoft Entra recommendations reviewed and addressed",
   "Use Microsoft's own tenant posture signals to drive remediation.",
   "High-priority and all active Entra recommendations are addressed.",
   "recommended",["Microsoft Entra recommendations"],direct=["22124","21866"],
   related_controls=["ORB-D03-03","ORB-D06-01"]),
 C("ORB-D10-02","D10","Entra logs routed to a monitoring platform",
   "Retain and analyse identity logs for detection and investigation.",
   "Diagnostic settings export all Microsoft Entra logs to a workspace/archive.",
   "mandatory",["Azure Monitor","Microsoft Entra ID"],unassessed=["21860"],
   applicability_rule="Requires a connected Azure subscription/workspace; ZTA reports not connected."),

 # ---------------- D11 Token Protection and Session Security ----------------
 C("ORB-D11-01","D11","Guest sign-in sessions limited",
   "Reduce the lifetime of external access sessions.",
   "Conditional Access applies sign-in frequency to guests and external users.",
   "recommended",["Conditional Access"],direct=["21824"],
   applicability_rule="Requires Conditional Access (Microsoft Entra ID P1)."),
 C("ORB-D11-02","D11","Token protection enforced",
   "Mitigate token theft and replay.",
   "Token protection Conditional Access policies are configured for sign-in activity.",
   "advanced",["Conditional Access"],unassessed=["21941","21786"],
   applicability_rule="Requires Microsoft Entra ID P1."),
 C("ORB-D11-03","D11","Privileged users have short-lived sign-in sessions",
   "Limit the exposure window of privileged sessions.",
   "Privileged users are subject to short sign-in frequency via Conditional Access.",
   "recommended",["Conditional Access"],unassessed=["21825"],
   applicability_rule="Requires Microsoft Entra ID P1."),

 # ---------------- D12 Defender and Security Operations ----------------
 C("ORB-D12-01","D12","Endpoint threat protection deployed",
   "Detect and block malware and endpoint compromise.",
   "Defender for Endpoint enrolment is enforced and Defender Antivirus policies (cloud protection, EDR block mode) are deployed.",
   "recommended",["Microsoft Defender for Endpoint","Microsoft Defender Antivirus"],
   unassessed=["24871","41060","24575","41059","41119"],
   applicability_rule="Requires Defender for Endpoint / Intune licensing."),
 C("ORB-D12-02","D12","Email and collaboration threat protection configured",
   "Reduce phishing and malware delivery through email.",
   "Anti-phishing, Safe Links, anti-malware, anti-spam and ZAP are configured per recommended settings.",
   "recommended",["Microsoft Defender for Office 365","Exchange Online"],
   unassessed=["41033","41032","41029","41034","41039"],
   applicability_rule="Requires Exchange Online / Defender for Office 365; ZTA reports some checks not connected."),

 # ---------------- D13 Information Protection and Data Security ----------------
 C("ORB-D13-01","D13","Sensitivity labels deployed and enforced",
   "Classify and protect sensitive information.",
   "Sensitivity labels are enabled for SharePoint/OneDrive, a default label is configured and label downgrades require justification.",
   "recommended",["Microsoft Purview Information Protection"],unassessed=["35005","35017","35018"],
   applicability_rule="Requires Microsoft Purview Information Protection licensing."),
 C("ORB-D13-02","D13","Data loss prevention policies enabled",
   "Prevent exfiltration of sensitive data.",
   "DLP policies are enabled (with Adaptive Protection where licensed).",
   "recommended",["Microsoft Purview DLP"],unassessed=["35030","35032"],
   applicability_rule="Requires Microsoft Purview DLP licensing."),

 # ---------------- D15 Network Security (proposed domain) ----------------
 C("ORB-D15-01","D15","Secure remote access through Entra Private Access configured",
   "Replace broad network access with identity-aware, least-privilege access to private resources.",
   "Quick Access is bound to a connector, private DNS/port 53 is handled for Private Access apps, Intelligent Local Access is configured, and connectors are healthy and redundant.",
   "advanced",["Microsoft Entra Private Access (Global Secure Access)"],direct=["25393","25400","25405"],
   unassessed=["25466","25391","25392","25395","25481"],  # 25395 = application segments (least-privilege segmentation)
   
   applicability_rule="Optional product; applies only if the organisation uses Entra Private Access."),
 C("ORB-D15-02","D15","Secure Internet Access traffic protection configured",
   "Inspect and filter outbound web traffic and prevent data exfiltration.",
   "Web content filtering blocks high-risk categories, TLS inspection certificates are valid, and file-transfer policies are defined.",
   "advanced",["Microsoft Entra Internet Access (Global Secure Access)"],direct=["27000","27002","25413"],
   unassessed=["25407"],
   applicability_rule="Optional product; applies only if the organisation uses Entra Internet Access."),
 C("ORB-D15-03","D15","Perimeter protection for Azure workloads (firewall, WAF, DDoS)",
   "Protect internet-facing and outbound workload traffic.",
   "Azure Firewall IDPS in deny mode, WAF in prevention mode with managed rule sets, DDoS protection and diagnostic logging are enabled.",
   "recommended",["Azure Firewall","Azure WAF","Azure DDoS Protection"],
   unassessed=["25533","25539","25541","25543","26883","26884","25535"],
   applicability_rule="Applies only to organisations running Azure network workloads; ZTA reports Azure not connected."),
]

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

if __name__ == "__main__":
    out = {
        "catalogue_version": "0.1.0-draft",
        "status": "DRAFT - pending review; no scoring defined yet",
        "domain_architecture": {
            "D01-D13": "Individual security domains",
            "D14": "Roll-up: overall Zero Trust architecture / security posture, computed from D01-D13 and D15; owns no controls and duplicates none",
            "D15": "Network Security (added domain)",
            "future": "AI / Agent Security - deferred; relevant ZTA tests are captured under the closest existing domain and flagged 'future_ai_domain'",
        },
        "domains": json.loads((Path("baseline") / "domains.json").read_text())["domains"],
        "tier_definitions": {
            "mandatory": "Fundamental protections whose absence commonly enables account or tenant compromise.",
            "recommended": "Standard hardening expected in a reasonably secured tenant.",
            "advanced": "Defence-in-depth, optional-product or add-on controls.",
        },
        "controls": CONTROLS_A + CONTROLS_B,
        "test_annotations": ANNOT,
    }
    Path("baseline/catalogue.json").write_text(json.dumps(out, indent=1, ensure_ascii=False))
    print("controls:", len(out["controls"]), " annotated tests:", len(ANNOT))
