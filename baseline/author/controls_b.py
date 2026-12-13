"""Control definitions, part B (D08-D15). Universal: no tenant-specific content (P5)."""
from baseline.author.controls_a import C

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
   applicability_rule="Requires a connected Azure subscription / Log Analytics workspace."),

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
   applicability_rule="Requires Exchange Online / Microsoft Defender for Office 365."),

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
   applicability_rule="Applies only to organisations running Azure network workloads."),
]
