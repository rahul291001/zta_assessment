"""Baseline 0.4.0 - owner decision 2026-12-09 (approved in the session by the product owner).

1. The seven security areas are the only grouping. A control's area is set on the control; the D-codes stay only
   as stable prefixes inside control IDs (no ID changes).
2. Infrastructure opens: ORB-D12-05 "Cloud workload posture management" (Defender for Cloud / CSPM) moves from
   Security Operations to Infrastructure. ID, checks and tier unchanged.
3. AI opens with four new controls built from the ten checks that were parked for the future AI area
   (all Recommended, except "risky use of AI is monitored", which is Optional because it needs Purview add-ons).

Applied once to the live baseline (0.3.0 -> 0.4.0) as one recorded version; 0.3.0 stays in baseline/history.
Run from the repo root:  python -m baseline.author.release_0_4_0
"""
from __future__ import annotations

import copy
from datetime import date

from oreta import baseline_edit as b

VERSION = "0.4.0"
APPROVED_BY = "Product owner"
TODAY = date(2026, 12, 9).isoformat()
REASON = ("Owner decision 2026-12-09: group the baseline only by the seven security areas and give Infrastructure "
          "and AI their own coverage.")

MOVE_TO_INFRASTRUCTURE = ["ORB-D12-05"]

AI_CONTROLS = [
    {"name": "AI agents are inventoried and have accountable owners", "tier": "recommended",
     "technologies": ["Microsoft Entra ID", "Microsoft 365 Copilot"],
     "objective": "Make sure every AI agent is known, owned and governed through its whole life, so no agent "
                  "keeps access unnoticed or without someone accountable.",
     "expected_state": "Agents published to Microsoft 365 Copilot appear in the Agent Registry; every agent "
                       "identity and blueprint principal has a sponsor and a technical owner, carries lifecycle "
                       "attributes and is reviewed, and access for agents is granted through entitlement management.",
     "rationale": "Unknown or unowned agents can keep access to data long after anyone remembers them, the same "
                  "risk as forgotten service accounts.",
     "direct": ["61005", "61008", "61013", "61014"]},
    {"name": "Sign-in to and by AI agents is controlled", "tier": "recommended",
     "technologies": ["Microsoft Entra ID"],
     "objective": "Apply the same sign-in protections to AI agents as to people.",
     "expected_state": "Conditional Access policies include agent identities and agent users, and people must sign "
                       "in with Microsoft Entra ID to interact with agents.",
     "rationale": "Agents act for people and can reach the same data; agents left outside Conditional Access are "
                  "an unguarded way in.",
     "direct": ["61009", "61011"]},
    {"name": "AI administrator roles are assigned deliberately", "tier": "recommended",
     "technologies": ["Microsoft Entra ID", "Microsoft 365 Copilot"],
     "objective": "Have AI settings managed by named administrators in dedicated, limited roles.",
     "expected_state": "The dedicated AI administrator roles are assigned to named administrators, so AI settings "
                       "are not managed through broad roles such as Global Administrator.",
     "rationale": "Without dedicated AI roles, AI settings are run from broad administrator roles, which widens "
                  "the damage a single compromised account can do.",
     "direct": ["61006"]},
    {"name": "Risky use of AI is monitored", "tier": "advanced",
     "technologies": ["Microsoft Purview"],
     "objective": "Notice and investigate misuse of AI tools, including sensitive data shared through prompts.",
     "expected_state": "Insider Risk Management has policies for risky AI usage, and communication compliance "
                       "monitors interactions with Microsoft Copilot and other enterprise AI tools.",
     "rationale": "Sensitive information can leave through prompts and AI answers; monitoring is how misuse is "
                  "spotted and investigated.",
     "applicability_rule": "Requires Microsoft Purview Insider Risk Management and Communication Compliance "
                           "(for example Microsoft 365 E5 Compliance).",
     "direct": ["35038", "35039", "35040"]},
]


def release(cat: dict) -> tuple[dict, dict]:
    if cat["catalogue_version"] != "0.3.0":
        raise SystemExit(f"expected the live baseline at 0.3.0, found {cat['catalogue_version']}")
    dp = b.domain_pillar()
    new = copy.deepcopy(cat)
    areas = b.json.loads(b.DOMAINS.read_text(encoding="utf-8"))
    new["pillars"] = areas["pillars"]
    new["domains"] = areas["domains"]
    new["domain_architecture"] = {
        "areas": "The only grouping (owner decisions 2026-12-02 and 2026-12-09): the seven Microsoft Zero Trust "
                 "Assessment security areas Identity, Devices, Network, Infrastructure, Data, Security Operations "
                 "and AI. Each control records its area.",
        "id_prefixes": "D01-D13, D15-D17 are stable prefixes inside control IDs only; a control's area does not "
                       "have to follow its prefix (ORB-D12-05 sits in Infrastructure).",
        "D14": "Roll-up: overall Zero Trust security posture, computed from every control; owns no controls",
    }
    moved = []
    for c in new["controls"]:
        if c["id"] in MOVE_TO_INFRASTRUCTURE:
            c["pillar"] = "infrastructure"
            c.setdefault("change_log", []).append(f"{VERSION}: moved to the Infrastructure area. {REASON}")
            moved.append(f"{c['id']} {c['name']}")
    added = []
    for i, spec in enumerate(AI_CONTROLS, 1):
        cid = f"ORB-D17-{i:02d}"
        ctl = {"id": cid, "domain": "D17", "name": spec["name"], "objective": spec["objective"],
               "expected_state": spec["expected_state"], "tier": spec["tier"], "technologies": spec["technologies"],
               "direct": spec["direct"], "related": [], "unassessed": [],
               "applicability_rule": spec.get("applicability_rule", ""), "related_controls": [],
               "rationale": spec["rationale"], "change_log": [f"{VERSION}: new control. {REASON}"],
               "introduced_in": VERSION, "pillar": "ai"}
        new["controls"].append(ctl)
        added.append(f"{cid} {spec['name']}")
        for t in spec["direct"]:
            new["future_ai_domain"].pop(t)
    new["controls"].sort(key=lambda c: c["id"])          # future_ai_domain is now empty; kept for older readers
    entry = {"version": VERSION, "date": TODAY, "approval": f"Approved by {APPROVED_BY}",
             "change": (f"Grouped only by the seven security areas. Infrastructure opened: moved {', '.join(moved)}. "
                        f"AI opened with {len(added)} controls built from the parked AI checks: {'; '.join(added)}. "
                        f"Reason: {REASON}")}
    new["catalogue_version"] = VERSION
    new["changelog"] = [entry] + list(new.get("changelog") or [])
    new["status"] = (f"APPROVED - version {VERSION} approved by {APPROVED_BY} on {TODAY}; earlier approvals in the "
                     "changelog")
    problems = b.validate(new, previous=cat, dp=dp)
    if problems:
        raise b.BaselineError(problems)
    return new, entry


if __name__ == "__main__":
    old = b.load()
    new, entry = release(old)
    snap = b.save(new, old)
    print(f"baseline {old['catalogue_version']} -> {VERSION}; previous version kept at {snap}")
    print(entry["change"])
