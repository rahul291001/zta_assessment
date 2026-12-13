"""Deterministic recommendation assembly (no generated prose about Microsoft behaviour).

Every recommendation is built from:
  * the baseline expected state (catalogue),
  * the observed state = ZTA verdict lines of the deviating tests (redacted),
  * Microsoft's own remediation actions and learn.microsoft.com references from the test text,
  * portal deep links found in the ZTA result (settings blades only; object-specific links dropped),
  * licence prerequisites as labelled by ZTA (TestMinimumLicense) and the control's applicability rule,
  * caveats from evidence quality, applicability, conflicts and corroboration.
URLs are never written from memory: each one is copied from the export and cites its test.
"""
from __future__ import annotations

import operator
import re
from pathlib import Path

from .fsutil import host_allowed
from .jsonio import read_json
from .redact import Redactor

CONTEXT_RULES_PATH = Path(__file__).resolve().parents[2] / "rules" / "recommendation_context.json"
OPS = {"<": operator.lt, "<=": operator.le, ">": operator.gt, ">=": operator.ge, "==": operator.eq}

MD_LINK = re.compile(r"\[([^\]]*)\]\((https?://[^)\s]+)\)")
GUID = re.compile(r"[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}", re.I)
PORTAL_HOSTS = ("entra.microsoft.com", "portal.azure.com", "intune.microsoft.com", "admin.microsoft.com",
                "security.microsoft.com", "purview.microsoft.com", "compliance.microsoft.com")
LICENCE_LABELS = {
    "Free": "Microsoft Entra ID Free (included with any Microsoft cloud subscription)",
    "P1": "Microsoft Entra ID P1", "P2": "Microsoft Entra ID P2", "Intune": "Microsoft Intune",
    "Workload": "Microsoft Entra Workload ID",
}
DEVIATING = ("deviation", "deviation_weak")


def plain(md: str) -> str:
    """Markdown -> plain text: links become their text, emphasis and code markers are removed."""
    s = MD_LINK.sub(r"\1", md or "")
    s = re.sub(r"\*\*|__|`", "", s)
    return re.sub(r"\s+", " ", s).strip(" -")


def licence_label(label: str) -> str:
    return LICENCE_LABELS.get(label, f"Service plan / product '{label}' (as named by ZTA)")


def _portal_links(f: dict, red: Redactor) -> list[dict]:
    out = []
    for l in f["technical_evidence"]["parsed"]["links"]:
        url, text = l["url"], l["text"]
        if not host_allowed(url, PORTAL_HOSTS) or GUID.search(url):
            continue
        if red.text(text) != text or red.text(url) != url:      # names a user/tenant object: not a settings link
            continue
        label = plain(text)
        if len(label) < 4 or label.lower() in ("yes", "no", "true", "false", "link"):
            label = f"{f['title']} (portal)"
        out.append({"text": label, "url": url, "from_test": f["original_id"]})
    return out


def _actions(f: dict) -> list[dict]:
    out = []
    for a in f["description"]["remediation_actions"]:
        out.append({"step": plain(a["text"]), "from_test": f["original_id"],
                    "references": [{"text": plain(l["text"]), "url": l["url"]} for l in a["links"]
                                   if host_allowed(l["url"], ("learn.microsoft.com",))]})
    return out


def context_caveats(test_ids: list[str], findings: dict, rules: dict) -> list[dict]:
    out = []
    for r in rules.get("rules", []):
        hit = sorted(set(r["applies_to_tests"]) & set(test_ids))
        if not hit:
            continue
        src = findings.get(r["fact"]["from_test"])
        if not src or src["evidence_state"] not in ("evaluated_pass", "evaluated_fail"):
            continue
        m = re.search(r["fact"]["regex"], src["technical_evidence"]["raw"] or "")
        if not m:
            continue
        value = int(m.group(1))
        if OPS[r["condition"]["op"]](value, r["condition"]["value"]):
            out.append({"type": "context", "rule": r["id"], "test_id": hit[0],
                        "fact": {r["fact"]["name"]: value, "source_test": r["fact"]["from_test"]},
                        "text": r["caveat"].format(value=value)})
    return out


def control_recommendation(control: dict, findings: dict, evidence: dict, correlation: dict,
                           red: Redactor, context_rules: dict | None = None) -> dict:
    direct = [e for e in control["evidence"] if e["role"] == "direct"]
    dev = [e for e in direct if e.get("outcome") in DEVIATING]
    dev_f = [findings[e["test_id"]] for e in dev]
    actions, seen = [], set()
    for f in dev_f:
        for a in _actions(f):
            key = a["step"].casefold()
            if key not in seen:
                seen.add(key)
                actions.append(a)
    portal, seen_u = [], set()
    for f in dev_f:
        for p in _portal_links(f, red):
            if p["url"] not in seen_u:
                seen_u.add(p["url"])
                portal.append(p)
    lic = [{"test_id": f["original_id"], "zta_label": lab, "product": licence_label(lab)}
           for f in dev_f for lab in f["minimum_license"]]
    caveats = []
    for e in dev:
        q = evidence["tests"].get(e["test_id"], {})
        if q.get("basis") not in (None, "verified_config"):
            caveats.append({"type": "evidence_quality", "test_id": e["test_id"], "text": red.text(q.get("note"))})
        for topic in q.get("conflicts", []):
            caveats.append({"type": "conflicting_results", "test_id": e["test_id"],
                            "text": f"ZTA results conflict on topic '{topic}'; see the evidence quality view."})
    caveats += context_caveats([e["test_id"] for e in dev], findings, context_rules or {})
    if control.get("licence_flag") == "licence_dependent":
        caveats.append({"type": "licence_uncertain", "text": red.text(control["applicability_reason"])})
    for x in correlation.get("corroborations", []):
        if x["control"] == control["id"]:
            caveats.append({"type": "corroborated", "test_id": x["source_test"],
                            "text": "Independently reported by ZTA test " + x["source_test"] + ": "
                                    + "; ".join(red.evidence(r) for r in x["evidence_rows"])})
    return {
        "control_id": control["id"], "control_name": control["name"], "domain": control["domain"],
        "tier": control["tier"], "assurance": control["assurance"],
        "expected_state": control["expected_state"],
        "observed_state": [{"test_id": f["original_id"], "title": f["title"],
                            # redact BEFORE stripping markdown, so object links are recognised (H3)
                            "result": plain(red.evidence(f["technical_evidence"]["parsed"]["verdict_text"])),
                            "zta_status": f["assessment_status"]} for f in dev_f],
        "actions": actions,
        "where_to_configure": portal,
        "licence_prerequisites": lic,
        "applicability_rule": control.get("applicability_rule") or None,
        "remediation_planning": {f["original_id"]: {"user_impact": f["original_impact"],
                                                    "implementation_effort": f["implementation_cost"]}
                                 for f in dev_f},
        "caveats": caveats,
        "trace": [{"test_id": f["original_id"], "source_file": f["source_file"], "source_index": f["source_index"]}
                  for f in dev_f],
    }


def gap_next_steps(control: dict, findings: dict, red: Redactor) -> dict:
    """For controls that could not be assessed: what would make them assessable (ZTA's own words)."""
    reasons: dict[str, list[str]] = {}
    for e in control["evidence"]:
        if e["role"] == "unassessed" and e["test_id"] in findings:
            txt = findings[e["test_id"]].get("skip_reason_text")
            if txt:
                reasons.setdefault(plain(txt), []).append(e["test_id"])
        elif e["role"] == "direct" and e.get("outcome") == "unable":
            reasons.setdefault("ZTA could not read the configuration (see evidence notes); re-run with sufficient permissions.",
                               []).append(e["test_id"])
    return {"control_id": control["id"], "control_name": control["name"], "domain": control["domain"],
            "tier": control["tier"], "result": control["control_result"],
            "how_to_assess": [{"zta_reason": red.text(k), "tests": sorted(v)} for k, v in sorted(reasons.items())]}


def build(assessment: dict, findings_list: list[dict], evidence: dict, correlation: dict, red: Redactor,
          context_rules: dict | None = None) -> dict:
    findings = {f["original_id"]: f for f in findings_list}
    ctx = context_rules if context_rules is not None else read_json(CONTEXT_RULES_PATH)
    recs = {c["id"]: control_recommendation(c, findings, evidence, correlation, red, ctx)
            for c in assessment["controls"] if c["control_result"] == "Baseline deviation"}
    gaps = {c["id"]: gap_next_steps(c, findings, red) for c in assessment["controls"]
            if c["control_result"] in ("Insufficient evidence", "Unable to determine")}
    groups = {}
    for g in correlation.get("scoring_groups", []):
        members = [recs[c] for c in g["controls"] if c in recs]
        portal = []
        for m in members:
            portal += [p for p in m["where_to_configure"] if p["url"] not in {x["url"] for x in portal}]
        groups[g["id"]] = {
            "issue_id": g["id"], "title": g["title"], "configuration_object": g["configuration_object"],
            "summary": (f"{len(members)} baseline controls deviate on the same configuration object "
                        f"('{g['configuration_object']}'). Review and change these settings together: "
                        + "; ".join(m["control_name"] for m in members) + "."),
            "controls": [m["control_id"] for m in members], "where_to_configure": portal,
            "root_cause_status": g["root_cause_status"],
        }
    return {"controls": recs, "groups": groups, "evidence_gaps": gaps,
            "provenance": "Actions, references and portal links are copied from the ZTA export; each cites its test."}
