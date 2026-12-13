"""Catalogue v0.2 - APPROVED WITH CONDITIONS (Gate G1/G4, owner decision 2026-11-28).

Builds the approved 0.3.0 baseline (now the frozen snapshot ``baseline/history/catalogue-0.3.0.json``; the live
``baseline/catalogue.json`` started from it and is changed only through ``oreta.baseline_edit``) from the v0.1
catalogue plus:
  * LINKS of non-evaluated ZTA tests to existing v0.1 controls (role: unassessed),
  * NEW CONTROLS (approved; only where >=2 tests share one objective no v0.1 control covers),
  * FUTURE_AI: AI tests with no fitting control, parked with their closest domain (FUT-AI),
  * UNCATALOGUED: tests deliberately not in the baseline, each with a reason code.

Run from repo root:  python -m baseline.author.coverage_v02
Tenant-independent: mappings are by ZTA test semantics only. v0.1 direct/related mappings of
evaluated tests are NOT changed, so control results for evaluated tests cannot move.
"""
from __future__ import annotations

import json
from pathlib import Path

from baseline.author.controls_a import C
from baseline.author.structure import (BASE_VERSION, DOMAIN_ARCHITECTURE, TIER_DEFINITIONS,
                                       base_controls, domain_pillar, domains, pillars)

# Since 2026-12-09 this script only (re)builds the FROZEN approved 0.3.0 snapshot. The live baseline
# (baseline/catalogue.json) is edited through oreta.baseline_edit (Baseline page / API), never regenerated here,
# so later approved changes cannot be overwritten by re-running this script.
OUT = Path("baseline/history/catalogue-0.3.0.json")
APPROVAL = ("APPROVED WITH CONDITIONS - G1/G4 owner decision 2026-11-28 (see APPROVALS.md); "
            "pillar grouping 0.3.0 approved by the owner 2026-12-02")
CATALOGUE_VERSION = "0.3.0"
CHANGELOG = [
    {"version": "0.3.0", "date": "2026-12-02", "approval": "G1/G4 owner decision 2026-12-02",
     "change": "Controls grouped by the Zero Trust Assessment pillars (Identity, Devices, Network, Infrastructure, "
               "Data, Security Operations, AI) via a 'pillar' field on every control. No control, test mapping, "
               "tier or ID changed; the D-codes remain as sub-area identifiers."},
    {"version": "0.2.0", "date": "2026-11-28", "approval": "G1/G4 owner decision 2026-11-28",
     "change": "Full test coverage and dispositions, D15 Network Security, new controls, FUT-AI parking."},
]

# Wording-only fixes (G1/G4 condition 6 + non-negotiable "baseline is customer-independent").
# v0.1 applicability rules carried observations about the first tenant ("ZTA reports ... in this
# export"). The universal prerequisite is kept; the tenant observation is removed. Mappings unchanged.
APPLICABILITY_TEXT_FIXES = {
    "ORB-D05-01": "Relevant where Windows devices are Microsoft Entra joined.",
    "ORB-D05-04": "Requires the Microsoft Intune Suite add-on licence (Endpoint Privilege Management).",
    "ORB-D10-02": "Requires a connected Azure subscription / Log Analytics workspace.",
    "ORB-D12-02": "Requires Exchange Online / Microsoft Defender for Office 365.",
    "ORB-D15-03": "Applies only to organisations running Azure network workloads.",
}

# ---------------------------------------------------------------- links to existing controls
LINKS: dict[str, list[str]] = {
    "ORB-D01-01": ["21789"],                                   # tenant creation events triaged
    "ORB-D02-01": ["24551", "24568", "21801"],                 # WHfB, macOS Platform SSO, strong methods registered
    "ORB-D02-05": ["21845"],                                   # TAP enabled (configuration of the same method)
    "ORB-D03-01": ["21781"],                                   # privileged users sign in phishing-resistant
    "ORB-D03-03": ["21835"],                                   # emergency access accounts (GA resilience)
    "ORB-D03-04": ["21770", "21854"],                          # inactive apps with Graph privileges; stale identities
    "ORB-D03-05": ["21815", "21788", "51016"],                 # JIT activation; GA standing Azure access; PIM for Intune admin
    "ORB-D04-02": ["21784", "21851"],                          # phishing-resistant for all users; guests strong auth
    "ORB-D05-01": ["24560", "24561", "24564"],                 # Windows/macOS LAPS; local account usage
    "ORB-D05-03": ["21872"],                                   # MFA for device join/registration
    "ORB-D05-05": ["24546"],                                   # automatic enrollment (prerequisite of compliance)
    "ORB-D06-03": ["21894", "21895"],                          # approved CA; HSM-managed certificates
    "ORB-D06-04": ["21887"],                                   # redirect URI DNS ownership
    "ORB-D06-05": ["21843"],                                   # legacy MSOnline PowerShell blocked
    "ORB-D07-05": ["21821"],                                   # guest access restricted
    "ORB-D07-06": ["25377"],                                   # universal tenant restrictions
    "ORB-D07-07": ["21857", "21858", "21875", "21879", "21929"],  # guest reviews, inactive guests, EM for externals
    "ORB-D08-01": ["61012"],                                   # risk-based CA for agent identities (AI-flagged)
    "ORB-D08-02": ["21798"],                                   # ID Protection notifications
    "ORB-D10-01": ["21983", "21984"],                          # medium / low priority recommendations
    "ORB-D10-02": ["25419", "25420", "25422"],                 # network access logs to SecOps, retention, review
    "ORB-D12-01": ["41045", "41049", "41053", "41054", "41055", "24784"],
    "ORB-D12-02": ["41031", "41035", "41036", "41040", "41041", "41114"],
    "ORB-D13-01": ["35003", "35004", "35006", "35008", "35009", "35012", "35013", "35014", "35015", "35016"],
    "ORB-D13-02": ["35041"],
    "ORB-D15-01": ["25394", "25396", "25398", "25399", "25401", "25403", "25480"],
    "ORB-D15-02": ["25406", "25408", "25409", "25410", "25411", "25412", "25415", "25416",
                   "27001", "27003", "27004", "27028"],
    "ORB-D15-03": ["25537", "25550", "26879", "26880", "26881", "26882", "26885", "26886", "26887",
                   "26888", "26889", "27015", "27016", "27017", "27018", "27019", "27020", "27024"],
}

# ---------------------------------------------------------------- proposed new controls (G4)
NEW_CONTROLS = [
    C("ORB-D01-03", "D01", "Hybrid identity infrastructure hardened",
      "Prevent on-premises identity infrastructure from becoming a path to cloud compromise.",
      "Directory synchronisation accounts are restricted and rotated, hold no unnecessary replication rights; Seamless SSO is off when unused; on-premises privileged accounts are protected from delegation, dormant membership and DC-Sync abuse.",
      "recommended", ["Microsoft Entra Connect", "Active Directory Domain Services", "Microsoft Defender for Identity"],
      unassessed=["21833", "21834", "21985", "41012", "41004", "41008", "41009", "41011"],
      applicability_rule="Applies only to tenants that synchronise an on-premises directory; several checks require Microsoft Defender for Identity.",
      related_controls=["ORB-D01-02"],
      rationale="8 ZTA tests address hybrid sync accounts and on-premises tier-0 hygiene; v0.1 has only the cloud-authentication control (D01-02)."),
    C("ORB-D01-04", "D01", "Access governed through reviews and entitlement management",
      "Ensure access, including privileged access, is granted through governed packages and periodically recertified.",
      "Privileged roles have access reviews; application assignments and group memberships are governed; entitlement-management policies expire.",
      "recommended", ["Microsoft Entra ID Governance"],
      unassessed=["21855", "21897", "21898", "21878"],
      applicability_rule="Requires Microsoft Entra ID P2 or Entra ID Governance.",
      rationale="Access lifecycle governance for members is not covered by any v0.1 control (guest governance is D07-07)."),
    C("ORB-D03-06", "D03", "Sensitive administrative changes protected",
      "Stop a single compromised admin session from silently changing security policy.",
      "Protected actions guard Conditional Access changes; groups used by Conditional Access sit in restricted management administrative units; Intune Multi Admin Approval is enabled.",
      "recommended", ["Microsoft Entra ID", "Conditional Access", "Microsoft Intune"],
      unassessed=["21831", "21964", "21832", "51015"],
      applicability_rule="Protected actions require Entra ID P1; Multi Admin Approval requires Intune.",
      rationale="Four tests share one objective (tamper protection for security configuration); no v0.1 control addresses it."),
    C("ORB-D03-07", "D03", "Administrative scope limited by least privilege",
      "Contain the blast radius of delegated and scoped administrators.",
      "Delegated (GDAP), Intune (scope tags), Global Secure Access and Azure-resource administration are scoped to the minimum required.",
      "recommended", ["Microsoft Entra ID", "Microsoft Intune", "Global Secure Access", "Azure RBAC"],
      unassessed=["24555", "25383", "25384", "21859", "21881", "21912"],
      rationale="v0.1 controls cover privileged authentication and PIM, not the scope of delegated administration."),
    C("ORB-D04-03", "D04", "High-risk authentication flows restricted",
      "Remove authentication flows commonly abused for token phishing.",
      "Conditional Access blocks device code flow and authentication transfer except for documented exceptions.",
      "recommended", ["Conditional Access"], unassessed=["21808", "21828"],
      applicability_rule="Requires Microsoft Entra ID P1.",
      rationale="Device-code phishing is distinct from legacy authentication (D04-01) and from MFA enforcement (D04-02)."),
    C("ORB-D04-04", "D04", "Conditional Access uses device and network signals",
      "Base access decisions on device trust and network context, not on credentials alone.",
      "Sign-ins come from managed devices; privileged access uses privileged access workstations; named locations exist and workload identities are restricted to known networks.",
      "recommended", ["Conditional Access", "Microsoft Intune"], unassessed=["21892", "21830", "21865", "21884"],
      applicability_rule="Requires Microsoft Entra ID P1; workload identity policies require Workload ID licensing.",
      rationale="Device and location conditions are core Zero Trust signals not represented by v0.1 D04 controls."),
    C("ORB-D05-06", "D05", "Device storage encrypted",
      "Protect data at rest on lost or stolen devices.",
      "BitLocker (Windows) and FileVault (macOS) are enforced through device management.",
      "recommended", ["Microsoft Intune", "BitLocker", "FileVault"], unassessed=["24550", "24569"],
      applicability_rule="Requires Microsoft Intune.",
      rationale="D05-02 covers who may read BitLocker keys, not whether disks are encrypted."),
    C("ORB-D05-07", "D05", "Operating system updates enforced",
      "Reduce exposure to known, patched vulnerabilities.",
      "Update policies are enforced for Windows, iOS/iPadOS and macOS.",
      "recommended", ["Microsoft Intune"], unassessed=["24553", "24554", "24690"],
      applicability_rule="Requires Microsoft Intune.",
      rationale="Patch enforcement is a baseline endpoint control with no v0.1 equivalent."),
    C("ORB-D05-08", "D05", "Endpoint attack surface hardened",
      "Reduce exploitable surface on managed endpoints.",
      "Security baselines, host firewalls, attack surface reduction rules (block mode), removable-storage control and application control are enforced.",
      "recommended", ["Microsoft Intune", "Microsoft Defender for Endpoint", "App Control for Business"],
      unassessed=["24573", "24540", "24552", "24574", "41050", "41051", "41052", "51018"],
      applicability_rule="Requires Microsoft Intune; some checks require Defender for Endpoint.",
      rationale="Configuration hardening is distinct from threat protection (D12-01) and compliance evaluation (D05-05)."),
    C("ORB-D05-09", "D05", "Mobile application data protected",
      "Keep corporate data inside managed apps on mobile devices, including unenrolled ones.",
      "App protection policies apply to iOS and Android, block jailbroken/rooted devices, enforce re-authentication and idle timeout, and Conditional Access blocks unmanaged apps.",
      "recommended", ["Microsoft Intune (MAM)", "Conditional Access"],
      unassessed=["24548", "24549", "51013", "51014", "51019", "24827"],
      applicability_rule="Requires Microsoft Intune; the Conditional Access check requires Entra ID P1.",
      rationale="Six tests on app-level data protection; no v0.1 control."),
    C("ORB-D09-02", "D09", "Self-service password reset configured securely",
      "Make self-service reset available without introducing a weaker recovery path.",
      "SSPR is enabled, does not use security questions, and notifies users and administrators of resets.",
      "recommended", ["Microsoft Entra ID", "SSPR"], unassessed=["21870", "22072", "21890", "21891"],
      related_controls=["ORB-D09-01"],
      rationale="D09-01 only removes administrators from SSPR; secure SSPR configuration for users is uncovered."),
    C("ORB-D10-03", "D10", "Security telemetry centralised in a SIEM",
      "Collect identity, endpoint, data, network and AI signals where they can be correlated and retained.",
      "Microsoft Sentinel is onboarded; first-party, third-party and custom connectors cover in-scope sources (including ID Protection, Purview, Defender XDR, Copilot and agent telemetry); retention and ingestion controls meet the baseline; workspace health auditing is on.",
      "advanced", ["Microsoft Sentinel", "Log Analytics"],
      unassessed=["61002", "41201", "41202", "41203", "41204", "41205", "41206", "41210", "41211", "41217",
                  "61016", "61017", "61018", "61021", "61023", "61024"],
      applicability_rule="Applies when Microsoft Sentinel / Azure is in use.",
      related_controls=["ORB-D10-02"],
      rationale="16 tests on SIEM onboarding and data connectors. D10-02 covers only Entra diagnostic settings."),
    C("ORB-D10-04", "D10", "Privileged role activity alerted",
      "Detect privileged role activation and assignment changes promptly.",
      "Activation alerts exist for Global Administrator and all privileged roles; every privileged assignment has a notification recipient; activations are monitored.",
      "recommended", ["Privileged Identity Management"], unassessed=["21818", "21819", "21820", "21899"],
      applicability_rule="Requires Microsoft Entra ID P2.",
      related_controls=["ORB-D03-05"],
      rationale="Detection of privileged activity is distinct from just-in-time activation (D03-05)."),
    C("ORB-D11-04", "D11", "Session controls for sensitive cloud apps",
      "Control and step up sessions to sensitive apps in real time.",
      "Conditional Access App Control session policies apply to sensitive apps; risky in-session actions require step-up authentication.",
      "advanced", ["Microsoft Defender for Cloud Apps", "Conditional Access"], unassessed=["41080", "41083"],
      applicability_rule="Requires Microsoft Defender for Cloud Apps and Entra ID P1.",
      rationale="In-session controls are not covered by v0.1 D11 controls (sign-in frequency, token protection)."),
    C("ORB-D12-03", "D12", "Threat detection and incident response operationalised",
      "Turn telemetry into triaged, investigated and automated responses.",
      "Defender XDR incidents and alerts are triaged within the triage window; analytics rules, watchlists, UEBA, hunting and automation rules with playbooks are active; identity alerts are tuned and compromised identities remediated.",
      "advanced", ["Microsoft Defender XDR", "Microsoft Sentinel", "Microsoft Defender for Identity", "Microsoft Defender for Cloud Apps"],
      unassessed=["41061", "41062", "41121", "41207", "41208", "41209", "41212", "41213", "41214", "41116",
                  "41081", "41019", "41022"],
      applicability_rule="Requires Microsoft Defender XDR workloads and/or Microsoft Sentinel.",
      rationale="Operational detection and response is a distinct objective from deploying protection products."),
    C("ORB-D12-04", "D12", "Identity threat detection deployed on identity infrastructure",
      "Detect attacks against on-premises identity systems.",
      "Defender for Identity sensors are installed and healthy on domain controllers, AD FS, AD CS and Entra Connect servers; health issues are resolved.",
      "advanced", ["Microsoft Defender for Identity"], unassessed=["41002", "41003", "41018", "41020"],
      applicability_rule="Applies to hybrid environments licensed for Defender for Identity.",
      related_controls=["ORB-D01-03"],
      rationale="Four sensor-coverage tests; no v0.1 control."),
    C("ORB-D12-05", "D12", "Cloud workload posture management enabled",
      "Continuously assess Azure resources, including AI services, for misconfiguration and threats.",
      "Defender for Cloud CSPM and Defender for AI Services are enabled on in-scope subscriptions and recommendations are addressed.",
      "advanced", ["Microsoft Defender for Cloud"], unassessed=["61004", "50001", "61022"],
      applicability_rule="Applies only to organisations with Azure subscriptions.",
      rationale="Azure posture management is uncovered; kept advanced because it is outside the core M365 / Entra estate."),
    C("ORB-D13-03", "D13", "Automatic classification and labelling",
      "Classify sensitive data at scale without relying on users.",
      "Auto-labelling policies run in enforcement mode across Microsoft 365 workloads, using custom, EDM, named-entity and trainable classifiers; on-demand scans and OCR are enabled.",
      "advanced", ["Microsoft Purview Information Protection"],
      unassessed=["35019", "35020", "35021", "35022", "35023", "35033", "35034", "35035", "35036"],
      applicability_rule="Requires Microsoft Purview auto-labelling licensing (e.g. E5 compliance).",
      related_controls=["ORB-D13-01"],
      rationale="Automatic classification is a separate capability from publishing labels (D13-01)."),
    C("ORB-D13-04", "D13", "Rights management and message encryption enabled",
      "Ensure protection travels with sensitive content and email.",
      "Azure Rights Management is active; IRM is enabled in SharePoint; message encryption is configured; mail flow rules apply protection; Conditional Access does not exclude rights-management workloads; super-user and double-key encryption are governed.",
      "recommended", ["Azure Rights Management", "Microsoft Purview Message Encryption", "Exchange Online"],
      unassessed=["35001", "35007", "35010", "35011", "35024", "35025", "35026", "35027", "35029"],
      applicability_rule="Requires Azure Information Protection / Microsoft Purview licensing.",
      related_controls=["ORB-D13-01"],
      rationale="Nine tests on encryption/rights management; v0.1 D13 controls cover labels and DLP only."),
    C("ORB-D15-04", "D15", "Global Secure Access deployed and integrated with Conditional Access",
      "Route traffic through the Security Service Edge so network context can drive access decisions.",
      "The GSA client is deployed to managed endpoints; Microsoft 365 and other traffic is forwarded through scoped profiles; source IP restoration, GSA signalling, compliant-network and universal CAE controls are enabled.",
      "advanced", ["Global Secure Access", "Conditional Access"],
      unassessed=["25370", "25371", "25372", "25376", "25379", "25380", "25381", "25382"],
      applicability_rule="Requires Microsoft Entra Internet Access and/or Private Access licensing.",
      related_controls=["ORB-D15-01", "ORB-D15-02"],
      rationale="Platform deployment and CA integration underpin both D15-01 and D15-02 but are not part of either."),
]

# ---------------------------------------------------------------- future AI domain (FUT-AI)
FUTURE_AI = {
    "61005": ("D06", "Agent registry discoverability - no agent inventory control exists yet."),
    "61006": ("D03", "AI administrative role assignments - agent/AI-specific privileged roles."),
    "61008": ("D06", "Agent identity lifecycle tagging."),
    "61009": ("D04", "Conditional Access coverage of agent identities and agent users."),
    "61011": ("D04", "Entra ID authentication for interacting with agents."),
    "61013": ("D01", "Governance for agents: sponsors, entitlement management, lifecycle automation."),
    "61014": ("D06", "Technical owners for agent identities / blueprint principals."),
    "35038": ("D13", "Insider risk policies for risky AI usage."),
    "35039": ("D13", "Communication compliance for Microsoft Copilot."),
    "35040": ("D13", "Communication compliance for enterprise AI tools."),
}

# ---------------------------------------------------------------- deliberately uncatalogued
UNCATALOGUED = {
    "41215": ("not_a_security_control", "Security Copilot capacity provisioning is a capacity/cost matter."),
    "41216": ("not_a_security_control", "Security Copilot SCU cost monitoring is cost management."),
    "24823": ("not_a_security_control", "Company Portal branding is user experience."),
    "24576": ("not_a_security_control", "Endpoint Analytics primarily measures device performance/experience."),
    "24572": ("not_a_security_control", "Enrollment notifications inform users; they do not restrict anything."),
    "25375": ("not_a_security_control", "Licence inventory check; licensing is handled as applicability, not as a control."),
    "35028": ("out_of_scope", "Email retention is records management / compliance, not Zero Trust protection."),
    "24794": ("out_of_scope", "Terms and Conditions acceptance is a legal/compliance step."),
    "24839": ("deferred_candidate", "Secure Wi-Fi profiles (iOS): candidate for a device network-profile control if the owner wants it."),
    "24840": ("deferred_candidate", "Secure Wi-Fi profiles (Android): as 24839."),
    "24870": ("deferred_candidate", "Secure Wi-Fi profiles (macOS): as 24839."),
    "24802": ("deferred_candidate", "Device cleanup rules (inventory hygiene): candidate to join D05-05 if the owner wants hygiene in scope."),
}


def build() -> dict:
    # P5: built from the universal control definitions only - never from a file holding tenant annotations
    cat = {"catalogue_version": BASE_VERSION, "domain_architecture": DOMAIN_ARCHITECTURE,
           "domains": domains(), "tier_definitions": TIER_DEFINITIONS}
    controls = base_controls()
    by_id = {c["id"]: c for c in controls}
    for cid, text in APPLICABILITY_TEXT_FIXES.items():
        by_id[cid]["applicability_rule"] = text
        by_id[cid].setdefault("change_log", []).append("0.2.0: applicability wording made tenant-independent")
    for cid, tests in LINKS.items():
        c = by_id[cid]
        c["unassessed"] = list(c["unassessed"]) + [t for t in tests if t not in c["unassessed"]]
        c.setdefault("change_log", []).append("0.2.0: unassessed links added: " + ", ".join(tests))
        c["links_added_in_0_2_0"] = list(tests)
    for nc in NEW_CONTROLS:
        nc = dict(nc)
        nc["change_log"] = ["0.2.0: new control (G4 approved with conditions)"]
        nc["introduced_in"] = "0.2.0"
        controls.append(nc)
    controls.sort(key=lambda c: c["id"])
    # 0.3.0: every control belongs to exactly one Zero Trust Assessment pillar (via its D-code sub-area)
    dp = domain_pillar()
    controls = [{**{k: v for k, v in c.items() if k != "pillar"}, "pillar": dp[c["domain"]]} for c in controls]
    return {
        "catalogue_version": CATALOGUE_VERSION,
        "changelog": CHANGELOG,
        "status": APPROVAL,
        # P7: the ZTA versions whose test IDs/titles this mapping was validated against
        "validated_zta_versions": ["3.1.0"],
        "approval_conditions": [
            "Preserve explicit coverage and disposition for all assessment tests plus log-only entries.",
            "Maintain the distinction between evaluated, non-evaluated, future AI, out-of-scope and deferred entries.",
            "Do not force unrelated tests into existing controls.",
            "Preserve traceability to original ZTA test IDs and evidence.",
            "Keep AI/Agent Security deferred as a standalone domain.",
            "Do not introduce tenant-specific business context or user-impact requirements.",
        ],
        "based_on": cat["catalogue_version"],
        "domain_architecture": cat["domain_architecture"],
        "pillars": pillars(),
        "domains": cat["domains"],
        "tier_definitions": cat["tier_definitions"],
        "controls": controls,
        "future_ai_domain": {t: {"closest_domain": d, "reason": r} for t, (d, r) in sorted(FUTURE_AI.items())},
        "uncatalogued": {t: {"reason_code": c, "reason": r} for t, (c, r) in sorted(UNCATALOGUED.items())},
        "note": "No tenant-specific evidence annotations: evidence basis is derived by the rule engine (rules/evidence_quality.json).",
    }


if __name__ == "__main__":
    out = build()
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_bytes((json.dumps(out, indent=1, ensure_ascii=False) + "\n").encode("utf-8"))
    print("controls:", len(out["controls"]), "| new:", len(NEW_CONTROLS),
          "| future_ai:", len(FUTURE_AI), "| uncatalogued:", len(UNCATALOGUED))
